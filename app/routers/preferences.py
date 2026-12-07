from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas import PreferencesIn, PreferencesOut
from app.services.recipes import get_preferences

router = APIRouter(prefix="/preferences", tags=["preferences"])


@router.get("", response_model=PreferencesOut)
def read_preferences(db: Session = Depends(get_db)):
    return get_preferences(db)


@router.put("", response_model=PreferencesOut)
def update_preferences(payload: PreferencesIn, db: Session = Depends(get_db)):
    prefs = get_preferences(db)
    prefs.diet = payload.diet
    prefs.allergies = payload.allergies
    prefs.dislikes = payload.dislikes
    prefs.household_size = payload.household_size
    db.commit()
    db.refresh(prefs)
    return prefs
