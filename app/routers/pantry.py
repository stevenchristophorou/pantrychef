from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import PantryItem
from app.schemas import PantryItemCreate, PantryItemOut

router = APIRouter(prefix="/pantry", tags=["pantry"])


@router.post("", response_model=PantryItemOut, status_code=201)
def add_item(payload: PantryItemCreate, db: Session = Depends(get_db)):
    item = PantryItem(**payload.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.get("", response_model=list[PantryItemOut])
def list_items(
    expiring_within_days: int | None = Query(None, ge=0, le=365),
    db: Session = Depends(get_db),
):
    query = select(PantryItem).order_by(
        PantryItem.expires_on.is_(None), PantryItem.expires_on, PantryItem.name
    )
    if expiring_within_days is not None:
        cutoff = date.today() + timedelta(days=expiring_within_days)
        query = query.where(PantryItem.expires_on.is_not(None), PantryItem.expires_on <= cutoff)
    return db.scalars(query).all()


@router.delete("/{item_id}", status_code=204)
def delete_item(item_id: int, db: Session = Depends(get_db)):
    item = db.get(PantryItem, item_id)
    if not item:
        raise HTTPException(404, "Pantry item not found")
    db.delete(item)
    db.commit()
