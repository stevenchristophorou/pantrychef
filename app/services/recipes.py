import hashlib
import json
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import PantryItem, Preferences, Recipe
from app.schemas import RecipeBatch, RecipeDraft
from app.services.cache import Store
from app.services.llm import LLMClient, LLMError, request_recipes

EXPIRING_SOON_DAYS = 3


def get_preferences(db: Session) -> Preferences:
    prefs = db.get(Preferences, 1)
    if prefs is None:
        prefs = Preferences(id=1, diet=None, allergies=[], dislikes=[], household_size=1)
        db.add(prefs)
        db.commit()
        db.refresh(prefs)
    return prefs


def build_context(db: Session, today: date) -> dict:
    prefs = get_preferences(db)
    soon = today + timedelta(days=EXPIRING_SOON_DAYS)
    pantry = db.scalars(select(PantryItem).order_by(PantryItem.name)).all()
    return {
        "today": today.isoformat(),
        "pantry": [
            {
                "name": p.name,
                "quantity": p.quantity,
                "unit": p.unit,
                "expiring_soon": bool(p.expires_on and p.expires_on <= soon),
            }
            for p in pantry
        ],
        "preferences": {
            "diet": prefs.diet,
            "allergies": list(prefs.allergies or []),
            "dislikes": list(prefs.dislikes or []),
            "household_size": prefs.household_size,
        },
    }


def is_safe(recipe: RecipeDraft, allergies: list[str]) -> bool:
    """Deterministic allergy guardrail: never rely on the model alone for safety."""
    terms = [a.strip().lower() for a in allergies if a.strip()]
    if not terms:
        return True
    haystacks = [recipe.title.lower()] + [i.name.lower() for i in recipe.ingredients]
    return not any(term in text for term in terms for text in haystacks)


def generate_recipes(
    db: Session,
    llm: LLMClient,
    store: Store,
    *,
    count: int,
    extras: dict,
    use_cache: bool,
    refresh: bool = False,
) -> tuple[list[RecipeDraft], bool]:
    """Ask the LLM for recipes based on the pantry + preferences. Returns (recipes, cache_hit)."""
    context = build_context(db, date.today())
    user_msg = json.dumps({**context, "request": {"count": count, **extras}}, sort_keys=True)
    key = "recipes:" + hashlib.sha256(user_msg.encode()).hexdigest()

    batch: RecipeBatch | None = None
    cached = False
    if use_cache and not refresh:
        hit = store.get(key)
        if hit:
            batch = RecipeBatch.model_validate_json(hit)
            cached = True
    if batch is None:
        batch = request_recipes(llm, user_msg, max_tokens=min(6000, 600 * count + 400))
        if use_cache:
            store.set(key, batch.model_dump_json(), settings.cache_ttl_seconds)

    allergies = context["preferences"]["allergies"]
    safe = [r for r in batch.recipes if is_safe(r, allergies)]
    if not safe:
        raise LLMError("No recipes passed the allergy check; please try again")
    return safe[:count], cached


def save_recipe(db: Session, draft: RecipeDraft) -> Recipe:
    """Insert a recipe, or reuse the existing one with the same title (case-insensitive)."""
    existing = db.scalar(select(Recipe).where(func.lower(Recipe.title) == draft.title.lower()))
    if existing:
        return existing
    recipe = Recipe(
        title=draft.title,
        description=draft.description,
        servings=draft.servings,
        cook_minutes=draft.cook_minutes,
        ingredients=[i.model_dump() for i in draft.ingredients],
        steps=list(draft.steps),
        tags=list(draft.tags),
    )
    db.add(recipe)
    db.flush()
    return recipe
