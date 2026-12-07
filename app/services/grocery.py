"""Deterministic grocery-list builder. Pure functions, no LLM: easy to test and always consistent."""


def _name(value: str) -> str:
    return " ".join(value.lower().split())


def _unit(value: str | None) -> str | None:
    return value.strip().lower() if value and value.strip() else None


def build_grocery_list(recipes, pantry, household_size: int) -> list[dict]:
    """
    recipes: one Recipe per planned meal (repeats allowed); each has .servings and .ingredients (list of dicts)
    pantry:  items with .name, .quantity, .unit
    Quantities are scaled to the household size, merged per (name, unit), then reduced by the pantry.
    """
    totals: dict[tuple[str, str | None], float | None] = {}
    for recipe in recipes:
        scale = household_size / recipe.servings
        for ing in recipe.ingredients:
            key = (_name(ing["name"]), _unit(ing.get("unit")))
            qty = ing.get("quantity")
            if qty is None:
                totals.setdefault(key, None)
            else:
                totals[key] = (totals.get(key) or 0.0) + qty * scale

    pantry_by_name: dict[str, list] = {}
    for item in pantry:
        pantry_by_name.setdefault(_name(item.name), []).append(item)

    result = []
    for (name, unit), total in sorted(totals.items(), key=lambda kv: (kv[0][0], kv[0][1] or "")):
        have = pantry_by_name.get(name, [])
        need = total
        if have and total is None:
            continue  # unmeasured ingredient we already own (salt, spices): assume it's enough
        if have and total is not None:
            comparable = [p for p in have if p.quantity is not None and _unit(p.unit) == unit]
            if comparable:
                need = total - sum(p.quantity for p in comparable)
                if need <= 0:
                    continue  # fully covered by the pantry
        result.append(
            {
                "name": name,
                "quantity": round(need, 2) if need is not None else None,
                "unit": unit,
                "in_pantry": bool(have),
            }
        )
    return result
