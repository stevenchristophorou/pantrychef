"""Load a demo pantry so you can try /recipes/suggest right away.
Usage: python scripts/seed_demo.py [http://localhost:8000]
"""
import sys
from datetime import date, timedelta

import httpx

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
today = date.today()

PANTRY = [
    {"name": "chicken thighs", "quantity": 600, "unit": "g", "expires_on": str(today + timedelta(days=2))},
    {"name": "spinach", "quantity": 1, "unit": "bag", "expires_on": str(today + timedelta(days=1))},
    {"name": "rice", "quantity": 1000, "unit": "g"},
    {"name": "eggs", "quantity": 6},
    {"name": "tomatoes", "quantity": 4},
    {"name": "garlic", "quantity": 1, "unit": "head"},
    {"name": "yogurt", "quantity": 500, "unit": "g", "expires_on": str(today + timedelta(days=5))},
]

with httpx.Client(base_url=BASE, timeout=30) as http:
    http.put("/preferences", json={"allergies": [], "dislikes": [], "household_size": 2}).raise_for_status()
    for item in PANTRY:
        http.post("/pantry", json=item).raise_for_status()
print(f"Seeded {len(PANTRY)} pantry items. Try POST {BASE}/recipes/suggest at {BASE}/docs")
