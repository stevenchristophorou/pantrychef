import json
from datetime import date, timedelta

import pytest

from app.config import settings
from tests.conftest import CURRY, EGGS, PEANUT


# ---- pantry & preferences ------------------------------------------------------
def test_pantry_crud_and_expiring_filter(client):
    soon = (date.today() + timedelta(days=1)).isoformat()
    later = (date.today() + timedelta(days=30)).isoformat()
    a = client.post("/pantry", json={"name": "spinach", "quantity": 1, "unit": "bag", "expires_on": soon})
    assert a.status_code == 201
    client.post("/pantry", json={"name": "rice", "quantity": 1000, "unit": "g", "expires_on": later})
    client.post("/pantry", json={"name": "salt"})

    assert len(client.get("/pantry").json()) == 3
    expiring = client.get("/pantry", params={"expiring_within_days": 3}).json()
    assert [i["name"] for i in expiring] == ["spinach"]

    assert client.delete(f"/pantry/{a.json()['id']}").status_code == 204
    assert client.delete("/pantry/9999").status_code == 404


def test_pantry_validation(client):
    assert client.post("/pantry", json={"name": "", "quantity": 1}).status_code == 422
    assert client.post("/pantry", json={"name": "rice", "quantity": -5}).status_code == 422


def test_preferences_default_and_update(client):
    default = client.get("/preferences").json()
    assert default["household_size"] == 1 and default["allergies"] == []
    res = client.put(
        "/preferences",
        json={"diet": "vegetarian", "allergies": ["peanut"], "dislikes": ["olives"], "household_size": 3},
    )
    assert res.status_code == 200
    assert client.get("/preferences").json()["household_size"] == 3


# ---- suggestions ---------------------------------------------------------------
def test_suggest_returns_requested_count(client):
    res = client.post("/recipes/suggest", json={"count": 2})
    assert res.status_code == 200
    data = res.json()
    assert len(data["recipes"]) == 2
    assert data["cached"] is False


def test_suggest_uses_cache_and_refresh_bypasses_it(client, fake_llm):
    client.post("/recipes/suggest", json={"count": 2})
    second = client.post("/recipes/suggest", json={"count": 2}).json()
    assert second["cached"] is True
    assert fake_llm.calls == 1
    client.post("/recipes/suggest", json={"count": 2, "refresh": True})
    assert fake_llm.calls == 2


def test_pantry_change_invalidates_cache(client, fake_llm):
    client.post("/recipes/suggest", json={"count": 1})
    client.post("/pantry", json={"name": "spinach", "quantity": 1})
    client.post("/recipes/suggest", json={"count": 1})
    assert fake_llm.calls == 2


def test_allergen_recipes_are_filtered_out(client):
    client.put("/preferences", json={"allergies": ["Peanut"], "household_size": 1})
    recipes = client.post("/recipes/suggest", json={"count": 3}).json()["recipes"]
    titles = [r["title"] for r in recipes]
    assert "Peanut Noodles" not in titles
    assert len(titles) == 2


def test_all_unsafe_recipes_return_502(client, fake_llm):
    client.put("/preferences", json={"allergies": ["peanut"], "household_size": 1})
    fake_llm.recipes = [PEANUT]
    assert client.post("/recipes/suggest", json={"count": 1}).status_code == 502


def test_retries_once_on_invalid_output(client, fake_llm):
    fake_llm.queue = ["Sorry, I can't do that."]
    res = client.post("/recipes/suggest", json={"count": 1})
    assert res.status_code == 200
    assert fake_llm.calls == 2


def test_two_invalid_outputs_return_502(client, fake_llm):
    fake_llm.queue = ["nope", "still nope"]
    assert client.post("/recipes/suggest", json={"count": 1}).status_code == 502
    assert fake_llm.calls == 2


def test_fenced_json_is_accepted(client, fake_llm):
    fake_llm.queue = ["```json\n" + json.dumps({"recipes": [EGGS]}) + "\n```"]
    assert client.post("/recipes/suggest", json={"count": 1}).status_code == 200


def test_suggest_rate_limit(client, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_per_minute", 2)
    codes = [client.post("/recipes/suggest", json={"count": 1}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


# ---- recipe book ---------------------------------------------------------------
def test_recipe_book_flow(client):
    saved = client.post("/recipes", json=EGGS)
    assert saved.status_code == 201
    rid = saved.json()["id"]
    client.post("/recipes", json=CURRY)

    assert client.post("/recipes", json=EGGS).json()["id"] == rid  # same title is not duplicated
    assert client.get("/recipes").json()["total"] == 2
    assert client.get("/recipes", params={"q": "tomato"}).json()["total"] == 1
    assert client.get("/recipes", params={"max_minutes": 20}).json()["total"] == 1
    assert client.get("/recipes", params={"favorite": True}).json()["total"] == 0

    patched = client.patch(f"/recipes/{rid}", json={"favorite": True, "rating": 5})
    assert patched.json()["favorite"] is True and patched.json()["rating"] == 5
    assert client.get("/recipes", params={"favorite": True}).json()["total"] == 1
    assert client.patch(f"/recipes/{rid}", json={"rating": 9}).status_code == 422

    assert client.delete(f"/recipes/{rid}").status_code == 204
    assert client.get(f"/recipes/{rid}").status_code == 404


def test_invalid_recipe_is_rejected(client):
    bad = {**EGGS, "ingredients": []}
    assert client.post("/recipes", json=bad).status_code == 422


# ---- meal plan & grocery list ----------------------------------------------------
START = "2026-12-14"


def test_generate_and_fetch_plan(client):
    res = client.post("/mealplan/generate", json={"start_date": START, "days": 3})
    assert res.status_code == 200
    entries = res.json()
    assert [e["plan_date"] for e in entries] == ["2026-12-14", "2026-12-15", "2026-12-16"]
    assert all(e["meal"] == "dinner" for e in entries)
    assert client.get("/recipes").json()["total"] == 3  # plan recipes land in the recipe book

    window = client.get("/mealplan", params={"start": START, "end": "2026-12-15"}).json()
    assert len(window) == 2


def test_regenerating_replaces_existing_entries(client):
    client.post("/mealplan/generate", json={"start_date": START, "days": 2})
    client.post("/mealplan/generate", json={"start_date": START, "days": 2})
    window = client.get("/mealplan", params={"start": START, "end": "2026-12-15"}).json()
    assert len(window) == 2


def test_plan_slot_limit(client):
    res = client.post(
        "/mealplan/generate", json={"start_date": START, "days": 7, "meals": ["breakfast", "lunch"]}
    )
    assert res.status_code == 422


def test_date_range_validation(client):
    res = client.get("/mealplan", params={"start": "2026-12-20", "end": "2026-12-10"})
    assert res.status_code == 422


def test_deleting_recipe_removes_its_plan_entries(client):
    entries = client.post("/mealplan/generate", json={"start_date": START, "days": 1}).json()
    rid = entries[0]["recipe"]["id"]
    client.delete(f"/recipes/{rid}")
    assert client.get("/mealplan", params={"start": START, "end": START}).json() == []


def test_grocery_list_subtracts_pantry(client, fake_llm):
    fake_llm.recipes = [EGGS]  # same recipe both nights: 4 eggs x 0.5 (servings 2 -> household 1) x 2
    client.post("/pantry", json={"name": "eggs", "quantity": 1})
    client.post("/pantry", json={"name": "tomato", "quantity": 1, "unit": "kg"})
    client.post("/pantry", json={"name": "olive oil"})
    client.post("/mealplan/generate", json={"start_date": START, "days": 2})

    res = client.get("/mealplan/grocery-list", params={"start": START, "end": "2026-12-15"})
    assert res.status_code == 200
    items = {i["name"]: i for i in res.json()["items"]}
    assert items["eggs"]["quantity"] == pytest.approx(3.0)  # 4 needed - 1 in pantry
    assert items["tomato"]["quantity"] == pytest.approx(2.0)  # unit mismatch: keep full amount
    assert items["tomato"]["in_pantry"] is True
    assert items["olive oil"]["quantity"] == pytest.approx(1.0)
    assert items["olive oil"]["unit"] == "tbsp"


def test_grocery_list_scales_to_household_size(client, fake_llm):
    fake_llm.recipes = [EGGS]
    client.put("/preferences", json={"household_size": 4})
    client.post("/mealplan/generate", json={"start_date": START, "days": 1})
    res = client.get("/mealplan/grocery-list", params={"start": START, "end": START}).json()
    items = {i["name"]: i for i in res["items"]}
    assert items["eggs"]["quantity"] == pytest.approx(8.0)  # 4 eggs for 2 servings -> 8 for 4
