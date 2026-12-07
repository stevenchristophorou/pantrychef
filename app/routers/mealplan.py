from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import MealPlanEntry, PantryItem
from app.schemas import (
    MEAL_ORDER,
    GeneratePlanRequest,
    GroceryItem,
    GroceryList,
    MealPlanEntryOut,
)
from app.services.cache import Store, get_store
from app.services.grocery import build_grocery_list
from app.services.llm import LLMClient, LLMError, get_llm
from app.services.ratelimit import rate_limit
from app.services.recipes import generate_recipes, get_preferences, save_recipe

router = APIRouter(prefix="/mealplan", tags=["meal plan"])


def date_range(start: date = Query(...), end: date = Query(...)) -> tuple[date, date]:
    if end < start:
        raise HTTPException(422, "end must be on or after start")
    if (end - start).days > 31:
        raise HTTPException(422, "date range is limited to 32 days")
    return start, end


def _entries_between(db: Session, start: date, end: date) -> list[MealPlanEntry]:
    rows = db.scalars(
        select(MealPlanEntry).where(MealPlanEntry.plan_date >= start, MealPlanEntry.plan_date <= end)
    ).unique().all()
    return sorted(rows, key=lambda e: (e.plan_date, MEAL_ORDER[e.meal], e.id))


@router.post("/generate", response_model=list[MealPlanEntryOut], dependencies=[Depends(rate_limit)])
def generate_plan(
    body: GeneratePlanRequest,
    db: Session = Depends(get_db),
    llm: LLMClient = Depends(get_llm),
    store: Store = Depends(get_store),
):
    """Plan meals for the coming days from your pantry and preferences, and save them to your recipe book."""
    meals = list(dict.fromkeys(body.meals))
    slots = [(body.start_date + timedelta(days=i), m) for i in range(body.days) for m in meals]
    end = body.start_date + timedelta(days=body.days - 1)
    extras = {"meals": [m.value for m in meals], "days": body.days, "note": "one recipe per meal slot"}
    try:
        drafts, _ = generate_recipes(db, llm, store, count=len(slots), extras=extras, use_cache=False)
    except LLMError as exc:
        raise HTTPException(502, str(exc)) from exc

    recipes = [save_recipe(db, d) for d in drafts]
    if body.replace:
        db.execute(
            delete(MealPlanEntry).where(
                MealPlanEntry.plan_date >= body.start_date,
                MealPlanEntry.plan_date <= end,
                MealPlanEntry.meal.in_([m.value for m in meals]),
            )
        )
    new_entries = []
    for i, (plan_date, meal) in enumerate(slots):
        entry = MealPlanEntry(plan_date=plan_date, meal=meal.value, recipe_id=recipes[i % len(recipes)].id)
        db.add(entry)
        new_entries.append(entry)
    db.flush()
    ids = {e.id for e in new_entries}
    db.commit()
    return [e for e in _entries_between(db, body.start_date, end) if e.id in ids]


@router.get("", response_model=list[MealPlanEntryOut])
def get_plan(window: tuple[date, date] = Depends(date_range), db: Session = Depends(get_db)):
    return _entries_between(db, *window)


@router.delete("/{entry_id}", status_code=204)
def delete_entry(entry_id: int, db: Session = Depends(get_db)):
    entry = db.get(MealPlanEntry, entry_id)
    if not entry:
        raise HTTPException(404, "Meal plan entry not found")
    db.delete(entry)
    db.commit()


@router.get("/grocery-list", response_model=GroceryList, tags=["grocery"])
def grocery_list(window: tuple[date, date] = Depends(date_range), db: Session = Depends(get_db)):
    """Everything you still need to buy for the planned meals, minus what's already in the pantry."""
    start, end = window
    entries = _entries_between(db, start, end)
    pantry = db.scalars(select(PantryItem)).all()
    household = get_preferences(db).household_size
    items = build_grocery_list([e.recipe for e in entries], pantry, household)
    return GroceryList(
        start=start, end=end, household_size=household, items=[GroceryItem(**i) for i in items]
    )
