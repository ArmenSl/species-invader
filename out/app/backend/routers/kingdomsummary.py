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


@router.get("/kingdomsummary/", response_model=None, tags=["KingdomSummary"])
def get_all_kingdomsummary(detailed: bool = False, database: Session = Depends(get_db)) -> list:
    return database.query(KingdomSummary).all()


@router.get("/kingdomsummary/count/", response_model=None, tags=["KingdomSummary"])
def get_count_kingdomsummary(database: Session = Depends(get_db)) -> dict:
    """Get the total count of KingdomSummary entities"""
    count = database.query(KingdomSummary).count()
    return {"count": count}


@router.get("/kingdomsummary/paginated/", response_model=None, tags=["KingdomSummary"])
def get_paginated_kingdomsummary(skip: int = 0, limit: int = 100, detailed: bool = False, database: Session = Depends(get_db)) -> dict:
    """Get paginated list of KingdomSummary entities"""
    total = database.query(KingdomSummary).count()
    kingdomsummary_list = database.query(KingdomSummary).offset(skip).limit(limit).all()
    return {
        "total": total,
        "skip": skip,
        "limit": limit,
        "data": kingdomsummary_list
    }
@router.get("/kingdomsummary/search/", response_model=None, tags=["KingdomSummary"])
def search_kingdomsummary(
    kingdom: str = None,
    records: int = None,
    taxa: int = None,
    database: Session = Depends(get_db)
) -> list:
    """Search KingdomSummary entities by attributes"""
    query = database.query(KingdomSummary)

    if kingdom is not None:
        query = query.filter(KingdomSummary.kingdom.ilike(f"%{kingdom}%"))
    if records is not None:
        query = query.filter(KingdomSummary.records == records)
    if taxa is not None:
        query = query.filter(KingdomSummary.taxa == taxa)

    results = query.all()
    return results


@router.get("/kingdomsummary/{kingdomsummary_id}/", response_model=None, tags=["KingdomSummary"])
async def get_kingdomsummary(kingdomsummary_id: int, database: Session = Depends(get_db)) -> KingdomSummary:
    db_kingdomsummary = database.query(KingdomSummary).filter(KingdomSummary.id == kingdomsummary_id).first()
    if db_kingdomsummary is None:
        raise HTTPException(status_code=404, detail="KingdomSummary not found")

    response_data = {
        "kingdomsummary": db_kingdomsummary,
}
    return response_data



@router.post("/kingdomsummary/", response_model=None, tags=["KingdomSummary"])
async def create_kingdomsummary(kingdomsummary_data: KingdomSummaryCreate, database: Session = Depends(get_db)) -> KingdomSummary:


    db_kingdomsummary = KingdomSummary(
        kingdom=kingdomsummary_data.kingdom,        records=kingdomsummary_data.records,        taxa=kingdomsummary_data.taxa        )

    database.add(db_kingdomsummary)
    database.flush()
    database.refresh(db_kingdomsummary)





    database.commit()
    database.refresh(db_kingdomsummary)
    return db_kingdomsummary


@router.post("/kingdomsummary/bulk/", response_model=None, tags=["KingdomSummary"])
async def bulk_create_kingdomsummary(items: list[KingdomSummaryCreate], database: Session = Depends(get_db)) -> dict:
    """Create multiple KingdomSummary entities at once"""
    created_items = []
    errors = []

    for idx, item_data in enumerate(items):
        try:
            # Basic validation for each item

            db_kingdomsummary = KingdomSummary(
                kingdom=item_data.kingdom,                records=item_data.records,                taxa=item_data.taxa            )
            database.add(db_kingdomsummary)
            database.flush()  # Get ID without committing
            created_items.append(db_kingdomsummary.id)
        except ValueError as e:
            errors.append({"index": idx, "error": str(e)})
        except IntegrityError as e:
            # The driver's text goes to the log; a failed flush ends the session's work.
            logger.error("Bulk creation of KingdomSummary failed at item %s: %s", idx, e)
            errors.append({"index": idx, "error": integrity_error_detail(e)})
            break

    if errors:
        database.rollback()
        raise HTTPException(status_code=400, detail={"message": "Bulk creation failed", "errors": errors})

    database.commit()
    return {
        "created_count": len(created_items),
        "created_ids": created_items,
        "message": f"Successfully created {len(created_items)} KingdomSummary entities"
    }


@router.delete("/kingdomsummary/bulk/", response_model=None, tags=["KingdomSummary"])
async def bulk_delete_kingdomsummary(ids: list[int], database: Session = Depends(get_db)) -> dict:
    """Delete multiple KingdomSummary entities at once"""
    deleted_count = 0
    not_found = []

    for item_id in ids:
        db_kingdomsummary = database.query(KingdomSummary).filter(KingdomSummary.id == item_id).first()
        if db_kingdomsummary:
            conflict = kingdomsummary_delete_conflict(db_kingdomsummary)
            if conflict:
                raise HTTPException(status_code=409, detail="Cannot delete KingdomSummary " + str(item_id) + ": " + conflict)
            database.delete(db_kingdomsummary)
            deleted_count += 1
        else:
            not_found.append(item_id)

    database.commit()

    return {
        "deleted_count": deleted_count,
        "not_found": not_found,
        "message": f"Successfully deleted {deleted_count} KingdomSummary entities"
    }

@router.put("/kingdomsummary/{kingdomsummary_id}/", response_model=None, tags=["KingdomSummary"])
async def update_kingdomsummary(kingdomsummary_id: int, kingdomsummary_data: KingdomSummaryCreate, database: Session = Depends(get_db)) -> KingdomSummary:
    db_kingdomsummary = database.query(KingdomSummary).filter(KingdomSummary.id == kingdomsummary_id).first()
    if db_kingdomsummary is None:
        raise HTTPException(status_code=404, detail="KingdomSummary not found")

    setattr(db_kingdomsummary, 'kingdom', kingdomsummary_data.kingdom)
    setattr(db_kingdomsummary, 'records', kingdomsummary_data.records)
    setattr(db_kingdomsummary, 'taxa', kingdomsummary_data.taxa)
    database.commit()
    database.refresh(db_kingdomsummary)

    return db_kingdomsummary


def kingdomsummary_delete_conflict(db_kingdomsummary, deleting=None, wholes=()):
    """Why this KingdomSummary cannot be deleted (None when it can): a related record
    would be left without a link it requires. Covers the parts deleted with it;
    ``deleting`` holds every record of the delete, since none of them can block it,
    and ``wholes`` the records on the way down to this part."""
    if deleting is None:
        state = sa_inspect(db_kingdomsummary)
        deleting = [db_kingdomsummary] + [item[0] for item in state.mapper.cascade_iterator("delete", state)]
    return None


@router.delete("/kingdomsummary/{kingdomsummary_id}/", response_model=None, tags=["KingdomSummary"])
async def delete_kingdomsummary(kingdomsummary_id: int, database: Session = Depends(get_db)):
    db_kingdomsummary = database.query(KingdomSummary).filter(KingdomSummary.id == kingdomsummary_id).first()
    if db_kingdomsummary is None:
        raise HTTPException(status_code=404, detail="KingdomSummary not found")
    conflict = kingdomsummary_delete_conflict(db_kingdomsummary)
    if conflict:
        raise HTTPException(status_code=409, detail="Cannot delete KingdomSummary " + str(kingdomsummary_id) + ": " + conflict)
    # Snapshot the columns before deleting: cascading the association-class
    # links loads relationship collections whose back-references would make
    # the JSON encoder recurse endlessly on the live object.
    deleted_kingdomsummary = {
        attr.key: getattr(db_kingdomsummary, attr.key)
        for attr in db_kingdomsummary.__mapper__.column_attrs
    }
    database.delete(db_kingdomsummary)
    database.commit()
    return deleted_kingdomsummary



