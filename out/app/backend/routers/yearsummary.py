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


@router.get("/yearsummary/", response_model=None, tags=["YearSummary"])
def get_all_yearsummary(detailed: bool = False, database: Session = Depends(get_db)) -> list:
    return database.query(YearSummary).all()


@router.get("/yearsummary/count/", response_model=None, tags=["YearSummary"])
def get_count_yearsummary(database: Session = Depends(get_db)) -> dict:
    """Get the total count of YearSummary entities"""
    count = database.query(YearSummary).count()
    return {"count": count}


@router.get("/yearsummary/paginated/", response_model=None, tags=["YearSummary"])
def get_paginated_yearsummary(skip: int = 0, limit: int = 100, detailed: bool = False, database: Session = Depends(get_db)) -> dict:
    """Get paginated list of YearSummary entities"""
    total = database.query(YearSummary).count()
    yearsummary_list = database.query(YearSummary).offset(skip).limit(limit).all()
    return {
        "total": total,
        "skip": skip,
        "limit": limit,
        "data": yearsummary_list
    }
@router.get("/yearsummary/search/", response_model=None, tags=["YearSummary"])
def search_yearsummary(
    invasive_records: int = None,
    records: int = None,
    threatened_records: int = None,
    year: str = None,
    database: Session = Depends(get_db)
) -> list:
    """Search YearSummary entities by attributes"""
    query = database.query(YearSummary)

    if invasive_records is not None:
        query = query.filter(YearSummary.invasive_records == invasive_records)
    if records is not None:
        query = query.filter(YearSummary.records == records)
    if threatened_records is not None:
        query = query.filter(YearSummary.threatened_records == threatened_records)
    if year is not None:
        query = query.filter(YearSummary.year.ilike(f"%{year}%"))

    results = query.all()
    return results


@router.get("/yearsummary/{yearsummary_id}/", response_model=None, tags=["YearSummary"])
async def get_yearsummary(yearsummary_id: int, database: Session = Depends(get_db)) -> YearSummary:
    db_yearsummary = database.query(YearSummary).filter(YearSummary.id == yearsummary_id).first()
    if db_yearsummary is None:
        raise HTTPException(status_code=404, detail="YearSummary not found")

    response_data = {
        "yearsummary": db_yearsummary,
}
    return response_data



@router.post("/yearsummary/", response_model=None, tags=["YearSummary"])
async def create_yearsummary(yearsummary_data: YearSummaryCreate, database: Session = Depends(get_db)) -> YearSummary:


    db_yearsummary = YearSummary(
        invasive_records=yearsummary_data.invasive_records,        records=yearsummary_data.records,        threatened_records=yearsummary_data.threatened_records,        year=yearsummary_data.year        )

    database.add(db_yearsummary)
    database.flush()
    database.refresh(db_yearsummary)





    database.commit()
    database.refresh(db_yearsummary)
    return db_yearsummary


@router.post("/yearsummary/bulk/", response_model=None, tags=["YearSummary"])
async def bulk_create_yearsummary(items: list[YearSummaryCreate], database: Session = Depends(get_db)) -> dict:
    """Create multiple YearSummary entities at once"""
    created_items = []
    errors = []

    for idx, item_data in enumerate(items):
        try:
            # Basic validation for each item

            db_yearsummary = YearSummary(
                invasive_records=item_data.invasive_records,                records=item_data.records,                threatened_records=item_data.threatened_records,                year=item_data.year            )
            database.add(db_yearsummary)
            database.flush()  # Get ID without committing
            created_items.append(db_yearsummary.id)
        except ValueError as e:
            errors.append({"index": idx, "error": str(e)})
        except IntegrityError as e:
            # The driver's text goes to the log; a failed flush ends the session's work.
            logger.error("Bulk creation of YearSummary failed at item %s: %s", idx, e)
            errors.append({"index": idx, "error": integrity_error_detail(e)})
            break

    if errors:
        database.rollback()
        raise HTTPException(status_code=400, detail={"message": "Bulk creation failed", "errors": errors})

    database.commit()
    return {
        "created_count": len(created_items),
        "created_ids": created_items,
        "message": f"Successfully created {len(created_items)} YearSummary entities"
    }


@router.delete("/yearsummary/bulk/", response_model=None, tags=["YearSummary"])
async def bulk_delete_yearsummary(ids: list[int], database: Session = Depends(get_db)) -> dict:
    """Delete multiple YearSummary entities at once"""
    deleted_count = 0
    not_found = []

    for item_id in ids:
        db_yearsummary = database.query(YearSummary).filter(YearSummary.id == item_id).first()
        if db_yearsummary:
            conflict = yearsummary_delete_conflict(db_yearsummary)
            if conflict:
                raise HTTPException(status_code=409, detail="Cannot delete YearSummary " + str(item_id) + ": " + conflict)
            database.delete(db_yearsummary)
            deleted_count += 1
        else:
            not_found.append(item_id)

    database.commit()

    return {
        "deleted_count": deleted_count,
        "not_found": not_found,
        "message": f"Successfully deleted {deleted_count} YearSummary entities"
    }

@router.put("/yearsummary/{yearsummary_id}/", response_model=None, tags=["YearSummary"])
async def update_yearsummary(yearsummary_id: int, yearsummary_data: YearSummaryCreate, database: Session = Depends(get_db)) -> YearSummary:
    db_yearsummary = database.query(YearSummary).filter(YearSummary.id == yearsummary_id).first()
    if db_yearsummary is None:
        raise HTTPException(status_code=404, detail="YearSummary not found")

    setattr(db_yearsummary, 'invasive_records', yearsummary_data.invasive_records)
    setattr(db_yearsummary, 'records', yearsummary_data.records)
    setattr(db_yearsummary, 'threatened_records', yearsummary_data.threatened_records)
    setattr(db_yearsummary, 'year', yearsummary_data.year)
    database.commit()
    database.refresh(db_yearsummary)

    return db_yearsummary


def yearsummary_delete_conflict(db_yearsummary, deleting=None, wholes=()):
    """Why this YearSummary cannot be deleted (None when it can): a related record
    would be left without a link it requires. Covers the parts deleted with it;
    ``deleting`` holds every record of the delete, since none of them can block it,
    and ``wholes`` the records on the way down to this part."""
    if deleting is None:
        state = sa_inspect(db_yearsummary)
        deleting = [db_yearsummary] + [item[0] for item in state.mapper.cascade_iterator("delete", state)]
    return None


@router.delete("/yearsummary/{yearsummary_id}/", response_model=None, tags=["YearSummary"])
async def delete_yearsummary(yearsummary_id: int, database: Session = Depends(get_db)):
    db_yearsummary = database.query(YearSummary).filter(YearSummary.id == yearsummary_id).first()
    if db_yearsummary is None:
        raise HTTPException(status_code=404, detail="YearSummary not found")
    conflict = yearsummary_delete_conflict(db_yearsummary)
    if conflict:
        raise HTTPException(status_code=409, detail="Cannot delete YearSummary " + str(yearsummary_id) + ": " + conflict)
    # Snapshot the columns before deleting: cascading the association-class
    # links loads relationship collections whose back-references would make
    # the JSON encoder recurse endlessly on the live object.
    deleted_yearsummary = {
        attr.key: getattr(db_yearsummary, attr.key)
        for attr in db_yearsummary.__mapper__.column_attrs
    }
    database.delete(db_yearsummary)
    database.commit()
    return deleted_yearsummary



