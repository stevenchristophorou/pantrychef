import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.main import app
from app.services import cache
from app.services.llm import get_llm

EGGS = {
    "title": "Tomato Egg Scramble",
    "description": "Quick weeknight dinner.",
    "servings": 2,
    "cook_minutes": 15,
    "ingredients": [
        {"name": "eggs", "quantity": 4, "unit": None},
        {"name": "tomato", "quantity": 2, "unit": None},
        {"name": "olive oil", "quantity": 1, "unit": "tbsp"},
    ],
    "steps": ["Chop tomatoes.", "Fry them.", "Add beaten eggs and stir."],
    "tags": ["quick", "vegetarian"],
}
CURRY = {
    "title": "Chickpea Curry",
    "description": "",
    "servings": 4,
    "cook_minutes": 30,
    "ingredients": [
        {"name": "chickpeas", "quantity": 400, "unit": "g"},
        {"name": "coconut milk", "quantity": 200, "unit": "ml"},
        {"name": "onion", "quantity": 1, "unit": None},
    ],
    "steps": ["Saute onion.", "Add the rest and simmer."],
    "tags": ["vegan"],
}
PEANUT = {
    "title": "Peanut Noodles",
    "description": "",
    "servings": 2,
    "cook_minutes": 20,
    "ingredients": [
        {"name": "peanut butter", "quantity": 3, "unit": "tbsp"},
        {"name": "noodles", "quantity": 200, "unit": "g"},
    ],
    "steps": ["Boil noodles.", "Toss with sauce."],
    "tags": [],
}


class FakeLLM:
    """Stands in for the real API: no network, no cost, deterministic."""

    def __init__(self) -> None:
        self.calls = 0
        self.recipes = [EGGS, CURRY, PEANUT]
        self.queue: list[str] = []  # raw responses to return first (to simulate bad output)

    def complete(self, system: str, user: str, max_tokens: int = 1500) -> str:
        self.calls += 1
        if self.queue:
            return self.queue.pop(0)
        return json.dumps({"recipes": self.recipes})


@pytest.fixture
def fake_llm():
    return FakeLLM()


@pytest.fixture
def client(fake_llm):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_db():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    cache._store = cache.MemoryStore()  # fresh cache and rate-limit counters per test
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_llm] = lambda: fake_llm
    yield TestClient(app)
    app.dependency_overrides.clear()
