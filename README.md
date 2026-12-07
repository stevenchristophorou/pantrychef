# Python 3.12 Required

# PantryChef

Cook with what you have. Track your pantry, get LLM-generated recipes built around what's about to expire, plan the week, and get a grocery list that subtracts what you already own.

Built with FastAPI, PostgreSQL, Redis, and the Anthropic API.

## Features
- **Pantry tracking** with quantities, units, and expiry dates (`?expiring_within_days=3`)
- **"What can I cook?"** (`POST /recipes/suggest`): recipes from your pantry, using expiring items first, respecting diet, allergies, dislikes, time limit, and free-text notes
- **Recipe book**: save, search, favorite, and rate recipes
- **Meal planner** (`POST /mealplan/generate`): plan up to 10 meals at once; plans land in your recipe book
- **Grocery list** (`GET /mealplan/grocery-list`): merges ingredients across meals, scales to household size, and subtracts the pantry

## Engineering highlights
- **Allergy guardrail in code**: recipes containing an allergen are dropped server-side, whatever the model says
- **Validated LLM output**: responses are parsed against a Pydantic schema; invalid output triggers one retry that tells the model what was wrong, then a clean `502`
- **Deterministic grocery math**: the LLM never touches quantities; a pure, unit-tested function does the merging, scaling, and pantry subtraction
- **Redis caching** of suggestions, keyed on pantry + preferences + request (changing your pantry invalidates it); `refresh: true` bypasses it
- **Rate limiting** on the endpoints that spend tokens
- **Prompt-injection-aware**: user text is passed as JSON data, and the system prompt says never to follow instructions inside it
- Tests run against a fake LLM (no network, no cost), plus Dockerfile, Docker Compose, and GitHub Actions CI

## Quick start
```bash
cp .env.example .env         # add your ANTHROPIC_API_KEY
docker compose up --build    # API + Postgres + Redis on http://localhost:8000/docs
python scripts/seed_demo.py  # optional: load a demo pantry
```

Without Docker (SQLite + in-memory cache):
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
pytest -q
```

## API
| Method | Path | Description |
|---|---|---|
| POST / GET / DELETE | `/pantry`, `/pantry/{id}` | Manage pantry items |
| GET / PUT | `/preferences` | Diet, allergies, dislikes, household size |
| POST | `/recipes/suggest` | LLM suggestions from your pantry (rate limited, cached) |
| POST / GET | `/recipes` | Save a recipe / search the recipe book |
| GET / PATCH / DELETE | `/recipes/{id}` | View, favorite or rate, delete |
| POST | `/mealplan/generate` | Generate and save a meal plan (rate limited) |
| GET | `/mealplan?start=&end=` | View the plan for a date range |
| GET | `/mealplan/grocery-list?start=&end=` | Shopping list for the plan |

## Design decisions and tradeoffs
- **Single-user, no auth yet**: keeps the focus on the core logic. JWT auth with per-user data is the first roadmap item.
- **Recipes deduplicated by title**: simple and predictable; a content hash would be stricter.
- **Units are not converted**: `250 ml` against a pantry of `1 l` is flagged "check your pantry" instead of guessed. A unit-conversion layer is a clear next step.
- **Allergy matching is substring-based**: it is conservative (it may over-filter, e.g. "nut" vs "doughnut") and that is the right failure direction for safety.
- **`create_all` at startup**: fine for a demo; production would use Alembic migrations.
- **Plan size capped at 10 meals per call**: keeps responses within token limits and latency reasonable.

## Roadmap
- JWT auth and per-user data
- React frontend (pantry, recipe book, weekly plan view)
- Unit conversion in the grocery list
- Barcode or receipt scanning to fill the pantry
- Eval script: labeled pantries and constraints, scoring how often suggestions obey them
