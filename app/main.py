from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.db import Base, engine
from app.routers import mealplan, pantry, preferences, recipes


@asynccontextmanager
async def lifespan(_: FastAPI):
    # For a real deployment, swap this for Alembic migrations.
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="PantryChef",
    description="Cook with what you have: pantry tracking, LLM recipe suggestions, meal plans and grocery lists.",
    lifespan=lifespan,
)
app.include_router(pantry.router)
app.include_router(preferences.router)
app.include_router(recipes.router)
app.include_router(mealplan.router)


@app.get("/health")
def health():
    return {"status": "ok"}
