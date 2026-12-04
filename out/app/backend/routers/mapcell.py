import logging
from fastapi import APIRouter, Depends, HTTPException, Body
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm import joinedload
from pydantic_classes import *
from sql_alchemy import *
from database import get_db, integrity_error_detail
from bal_stdlib import *

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/mapcell/", response_model=None, tags=["MapCell"])
def get_all_mapcell(detailed: bool = False, database: Session = Depends(get_db)) -> list:
    return database.query(MapCell).all()


@router.get("/mapcell/count/", response_model=None, tags=["MapCell"])
def get_count_mapcell(database: Session = Depends(get_db)) -> dict:
    """Get the total count of MapCell entities"""
    count = database.query(MapCell).count()
    return {"count": count}


@router.get("/mapcell/paginated/", response_model=None, tags=["MapCell"])
def get_paginated_mapcell(skip: int = 0, limit: int = 100, detailed: bool = False, database: Session = Depends(get_db)) -> dict:
    """Get paginated list of MapCell entities"""
    total = database.query(MapCell).count()
    mapcell_list = database.query(MapCell).offset(skip).limit(limit).all()
    return {
        "total": total,
        "skip": skip,
        "limit": limit,
        "data": mapcell_list
    }
@router.get("/mapcell/search/", response_model=None, tags=["MapCell"])
def search_mapcell(
    invasive_records: int = None,
    label: str = None,
    latitude: float = None,
    longitude: float = None,
    records: int = None,
    threatened_records: int = None,
    database: Session = Depends(get_db)
) -> list:
    """Search MapCell entities by attributes"""
    query = database.query(MapCell)

    if invasive_records is not None:
        query = query.filter(MapCell.invasive_records == invasive_records)
    if label is not None:
        query = query.filter(MapCell.label.ilike(f"%{label}%"))
    if latitude is not None:
        query = query.filter(MapCell.latitude == latitude)
    if longitude is not None:
        query = query.filter(MapCell.longitude == longitude)
    if records is not None:
        query = query.filter(MapCell.records == records)
    if threatened_records is not None:
        query = query.filter(MapCell.threatened_records == threatened_records)

    results = query.all()
    return results


@router.get("/mapcell/{mapcell_id}/", response_model=None, tags=["MapCell"])
async def get_mapcell(mapcell_id: int, database: Session = Depends(get_db)) -> MapCell:
    db_mapcell = database.query(MapCell).filter(MapCell.id == mapcell_id).first()
    if db_mapcell is None:
        raise HTTPException(status_code=404, detail="MapCell not found")

    response_data = {
        "mapcell": db_mapcell,
}
    return response_data



@router.post("/mapcell/", response_model=None, tags=["MapCell"])
async def create_mapcell(mapcell_data: MapCellCreate, database: Session = Depends(get_db)) -> MapCell:


    db_mapcell = MapCell(
        invasive_records=mapcell_data.invasive_records,        label=mapcell_data.label,        latitude=mapcell_data.latitude,        longitude=mapcell_data.longitude,        records=mapcell_data.records,        threatened_records=mapcell_data.threatened_records        )

    database.add(db_mapcell)
    database.flush()
    database.refresh(db_mapcell)





    database.commit()
    database.refresh(db_mapcell)
    return db_mapcell


@router.post("/mapcell/bulk/", response_model=None, tags=["MapCell"])
async def bulk_create_mapcell(items: list[MapCellCreate], database: Session = Depends(get_db)) -> dict:
    """Create multiple MapCell entities at once"""
    created_items = []
    errors = []

    for idx, item_data in enumerate(items):
        try:
            # Basic validation for each item

            db_mapcell = MapCell(
                invasive_records=item_data.invasive_records,                label=item_data.label,                latitude=item_data.latitude,                longitude=item_data.longitude,                records=item_data.records,                threatened_records=item_data.threatened_records            )
            database.add(db_mapcell)
            database.flush()  # Get ID without committing
            created_items.append(db_mapcell.id)
        except ValueError as e:
            errors.append({"index": idx, "error": str(e)})
        except IntegrityError as e:
            # The driver's text goes to the log; a failed flush ends the session's work.
            logger.error("Bulk creation of MapCell failed at item %s: %s", idx, e)
            errors.append({"index": idx, "error": integrity_error_detail(e)})
            break

    if errors:
        database.rollback()
        raise HTTPException(status_code=400, detail={"message": "Bulk creation failed", "errors": errors})

    database.commit()
    return {
        "created_count": len(created_items),
        "created_ids": created_items,
        "message": f"Successfully created {len(created_items)} MapCell entities"
    }


@router.delete("/mapcell/bulk/", response_model=None, tags=["MapCell"])
async def bulk_delete_mapcell(ids: list[int], database: Session = Depends(get_db)) -> dict:
    """Delete multiple MapCell entities at once"""
    deleted_count = 0
    not_found = []

    for item_id in ids:
        db_mapcell = database.query(MapCell).filter(MapCell.id == item_id).first()
        if db_mapcell:
            conflict = mapcell_delete_conflict(db_mapcell)
            if conflict:
                raise HTTPException(status_code=409, detail="Cannot delete MapCell " + str(item_id) + ": " + conflict)
            database.delete(db_mapcell)
            deleted_count += 1
        else:
            not_found.append(item_id)

    database.commit()

    return {
        "deleted_count": deleted_count,
        "not_found": not_found,
        "message": f"Successfully deleted {deleted_count} MapCell entities"
    }

@router.put("/mapcell/{mapcell_id}/", response_model=None, tags=["MapCell"])
async def update_mapcell(mapcell_id: int, mapcell_data: MapCellCreate, database: Session = Depends(get_db)) -> MapCell:
    db_mapcell = database.query(MapCell).filter(MapCell.id == mapcell_id).first()
    if db_mapcell is None:
        raise HTTPException(status_code=404, detail="MapCell not found")

    setattr(db_mapcell, 'invasive_records', mapcell_data.invasive_records)
    setattr(db_mapcell, 'label', mapcell_data.label)
    setattr(db_mapcell, 'latitude', mapcell_data.latitude)
    setattr(db_mapcell, 'longitude', mapcell_data.longitude)
    setattr(db_mapcell, 'records', mapcell_data.records)
    setattr(db_mapcell, 'threatened_records', mapcell_data.threatened_records)
    database.commit()
    database.refresh(db_mapcell)

    return db_mapcell


def mapcell_delete_conflict(db_mapcell, deleting=None, wholes=()):
    """Why this MapCell cannot be deleted (None when it can): a related record
    would be left without a link it requires. Covers the parts deleted with it;
    ``deleting`` holds every record of the delete, since none of them can block it,
    and ``wholes`` the records on the way down to this part."""
    if deleting is None:
        state = sa_inspect(db_mapcell)
        deleting = [db_mapcell] + [item[0] for item in state.mapper.cascade_iterator("delete", state)]
    return None


@router.delete("/mapcell/{mapcell_id}/", response_model=None, tags=["MapCell"])
async def delete_mapcell(mapcell_id: int, database: Session = Depends(get_db)):
    db_mapcell = database.query(MapCell).filter(MapCell.id == mapcell_id).first()
    if db_mapcell is None:
        raise HTTPException(status_code=404, detail="MapCell not found")
    conflict = mapcell_delete_conflict(db_mapcell)
    if conflict:
        raise HTTPException(status_code=409, detail="Cannot delete MapCell " + str(mapcell_id) + ": " + conflict)
    # Snapshot the columns before deleting: cascading the association-class
    # links loads relationship collections whose back-references would make
    # the JSON encoder recurse endlessly on the live object.
    deleted_mapcell = {
        attr.key: getattr(db_mapcell, attr.key)
        for attr in db_mapcell.__mapper__.column_attrs
    }
    database.delete(db_mapcell)
    database.commit()
    return deleted_mapcell



