from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import MealPlanEntry, Recipe
from app.schemas import (
    RecipeDraft,
    RecipeOut,
    RecipePage,
    RecipeUpdate,
    SuggestRequest,
    SuggestResponse,
)
from app.services.cache import Store, get_store
from app.services.llm import LLMClient, LLMError, get_llm
from app.services.ratelimit import rate_limit
from app.services.recipes import generate_recipes, save_recipe

router = APIRouter(prefix="/recipes", tags=["recipes"])


@router.post("/suggest", response_model=SuggestResponse, dependencies=[Depends(rate_limit)])
def suggest(
    body: SuggestRequest,
    db: Session = Depends(get_db),
    llm: LLMClient = Depends(get_llm),
    store: Store = Depends(get_store),
):
    """What can I cook with what I have? Uses your pantry (expiring items first) and dietary preferences."""
    extras = body.model_dump(exclude={"count", "refresh"}, exclude_none=True, mode="json")
    try:
        recipes, cached = generate_recipes(
            db, llm, store, count=body.count, extras=extras, use_cache=True, refresh=body.refresh
        )
    except LLMError as exc:
        raise HTTPException(502, str(exc)) from exc
    return SuggestResponse(recipes=recipes, cached=cached)


@router.post("", response_model=RecipeOut, status_code=201)
def save(draft: RecipeDraft, db: Session = Depends(get_db)):
    recipe = save_recipe(db, draft)
    db.commit()
    db.refresh(recipe)
    return recipe


@router.get("", response_model=RecipePage)
def list_recipes(
    q: str | None = Query(None, max_length=100),
    favorite: bool | None = None,
    max_minutes: int | None = Query(None, ge=1),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    query = select(Recipe)
    if q:
        query = query.where(Recipe.title.ilike(f"%{q}%"))
    if favorite is not None:
        query = query.where(Recipe.favorite == favorite)
    if max_minutes is not None:
        query = query.where(Recipe.cook_minutes <= max_minutes)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    items = db.scalars(
        query.order_by(Recipe.created_at.desc(), Recipe.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return RecipePage(items=items, total=total, page=page, page_size=page_size)


@router.get("/{recipe_id}", response_model=RecipeOut)
def get_recipe(recipe_id: int, db: Session = Depends(get_db)):
    recipe = db.get(Recipe, recipe_id)
    if not recipe:
        raise HTTPException(404, "Recipe not found")
    return recipe


@router.patch("/{recipe_id}", response_model=RecipeOut)
def update_recipe(recipe_id: int, body: RecipeUpdate, db: Session = Depends(get_db)):
    recipe = db.get(Recipe, recipe_id)
    if not recipe:
        raise HTTPException(404, "Recipe not found")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(recipe, field, value)
    db.commit()
    db.refresh(recipe)
    return recipe


@router.delete("/{recipe_id}", status_code=204)
def delete_recipe(recipe_id: int, db: Session = Depends(get_db)):
    recipe = db.get(Recipe, recipe_id)
    if not recipe:
        raise HTTPException(404, "Recipe not found")
    db.execute(delete(MealPlanEntry).where(MealPlanEntry.recipe_id == recipe_id))
    db.delete(recipe)
    db.commit()
