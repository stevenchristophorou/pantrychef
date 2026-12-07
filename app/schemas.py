from datetime import date, datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Meal(str, Enum):
    breakfast = "breakfast"
    lunch = "lunch"
    dinner = "dinner"


MEAL_ORDER = {"breakfast": 0, "lunch": 1, "dinner": 2}
MAX_PLAN_SLOTS = 10


# ---- Pantry -----------------------------------------------------------------
class PantryItemCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    quantity: float | None = Field(default=None, ge=0)
    unit: str | None = Field(default=None, max_length=20)
    expires_on: date | None = None


class PantryItemOut(PantryItemCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int


# ---- Preferences -------------------------------------------------------------
class PreferencesIn(BaseModel):
    diet: str | None = Field(default=None, max_length=50)  # e.g. "vegetarian"
    allergies: list[str] = Field(default_factory=list, max_length=20)
    dislikes: list[str] = Field(default_factory=list, max_length=30)
    household_size: int = Field(default=1, ge=1, le=20)


class PreferencesOut(PreferencesIn):
    model_config = ConfigDict(from_attributes=True)


# ---- Recipes -----------------------------------------------------------------
class Ingredient(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    quantity: float | None = Field(default=None, ge=0)
    unit: str | None = Field(default=None, max_length=20)


class RecipeDraft(BaseModel):
    """A recipe that is not stored yet: what the LLM returns and what POST /recipes accepts."""

    title: str = Field(min_length=1, max_length=150)
    description: str = Field(default="", max_length=500)
    servings: int = Field(ge=1, le=50)
    cook_minutes: int = Field(ge=1, le=600)
    ingredients: list[Ingredient] = Field(min_length=1, max_length=40)
    steps: list[str] = Field(min_length=1, max_length=30)
    tags: list[str] = Field(default_factory=list, max_length=10)


class RecipeBatch(BaseModel):
    recipes: list[RecipeDraft] = Field(min_length=1, max_length=MAX_PLAN_SLOTS)


class RecipeOut(RecipeDraft):
    model_config = ConfigDict(from_attributes=True)
    id: int
    favorite: bool
    rating: int | None
    created_at: datetime


class RecipePage(BaseModel):
    items: list[RecipeOut]
    total: int
    page: int
    page_size: int


class RecipeUpdate(BaseModel):
    favorite: bool | None = None
    rating: int | None = Field(default=None, ge=1, le=5)


class SuggestRequest(BaseModel):
    count: int = Field(default=3, ge=1, le=5)
    meal: Meal | None = None
    max_minutes: int | None = Field(default=None, ge=5, le=600)
    notes: str | None = Field(default=None, max_length=300)  # e.g. "something spicy"
    refresh: bool = False  # bypass the cache


class SuggestResponse(BaseModel):
    recipes: list[RecipeDraft]
    cached: bool


# ---- Meal plan ---------------------------------------------------------------
class GeneratePlanRequest(BaseModel):
    start_date: date
    days: int = Field(default=5, ge=1, le=7)
    meals: list[Meal] = Field(default_factory=lambda: [Meal.dinner], min_length=1, max_length=3)
    replace: bool = True  # overwrite existing entries for these dates and meals

    @model_validator(mode="after")
    def check_slot_count(self):
        if self.days * len(set(self.meals)) > MAX_PLAN_SLOTS:
            raise ValueError(f"days x meals must be at most {MAX_PLAN_SLOTS}")
        return self


class MealPlanEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    plan_date: date
    meal: Meal
    recipe: RecipeOut


class GroceryItem(BaseModel):
    name: str
    quantity: float | None
    unit: str | None
    in_pantry: bool  # you already have some, so double-check before buying


class GroceryList(BaseModel):
    start: date
    end: date
    household_size: int
    items: list[GroceryItem]
