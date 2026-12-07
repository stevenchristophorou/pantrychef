from types import SimpleNamespace as NS

import pytest

from app.services.grocery import build_grocery_list


def recipe(servings, *ingredients):
    return NS(servings=servings, ingredients=[dict(i) for i in ingredients])


def by_name(items):
    return {i["name"]: i for i in items}


def test_merges_and_scales_to_household():
    a = recipe(2, {"name": "Flour", "quantity": 200, "unit": "g"})
    b = recipe(4, {"name": "flour", "quantity": 100, "unit": "G"})
    items = by_name(build_grocery_list([a, b], [], household_size=2))
    assert items["flour"]["quantity"] == pytest.approx(250.0)
    assert items["flour"]["unit"] == "g"
    assert items["flour"]["in_pantry"] is False


def test_subtracts_pantry_when_units_match():
    r = recipe(1, {"name": "rice", "quantity": 300, "unit": "g"})
    pantry = [NS(name="Rice", quantity=100, unit="g")]
    items = by_name(build_grocery_list([r], pantry, household_size=1))
    assert items["rice"]["quantity"] == pytest.approx(200.0)
    assert items["rice"]["in_pantry"] is True


def test_fully_covered_item_is_skipped():
    r = recipe(1, {"name": "rice", "quantity": 100, "unit": "g"})
    pantry = [NS(name="rice", quantity=500, unit="g")]
    assert build_grocery_list([r], pantry, household_size=1) == []


def test_unit_mismatch_keeps_full_amount_and_flags_pantry():
    r = recipe(1, {"name": "milk", "quantity": 250, "unit": "ml"})
    pantry = [NS(name="milk", quantity=1, unit="l")]
    items = by_name(build_grocery_list([r], pantry, household_size=1))
    assert items["milk"]["quantity"] == pytest.approx(250.0)
    assert items["milk"]["in_pantry"] is True


def test_unmeasured_ingredient_we_own_is_skipped():
    r = recipe(1, {"name": "salt", "quantity": None, "unit": None})
    pantry = [NS(name="salt", quantity=None, unit=None)]
    assert build_grocery_list([r], pantry, household_size=1) == []


def test_unmeasured_ingredient_we_lack_is_listed_without_quantity():
    r = recipe(1, {"name": "basil", "quantity": None, "unit": None})
    items = by_name(build_grocery_list([r], [], household_size=1))
    assert items["basil"]["quantity"] is None
