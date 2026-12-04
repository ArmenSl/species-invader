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


@router.get("/datasetsummary/", response_model=None, tags=["DatasetSummary"])
def get_all_datasetsummary(detailed: bool = False, database: Session = Depends(get_db)) -> list:
    return database.query(DatasetSummary).all()


@router.get("/datasetsummary/count/", response_model=None, tags=["DatasetSummary"])
def get_count_datasetsummary(database: Session = Depends(get_db)) -> dict:
    """Get the total count of DatasetSummary entities"""
    count = database.query(DatasetSummary).count()
    return {"count": count}


@router.get("/datasetsummary/paginated/", response_model=None, tags=["DatasetSummary"])
def get_paginated_datasetsummary(skip: int = 0, limit: int = 100, detailed: bool = False, database: Session = Depends(get_db)) -> dict:
    """Get paginated list of DatasetSummary entities"""
    total = database.query(DatasetSummary).count()
    datasetsummary_list = database.query(DatasetSummary).offset(skip).limit(limit).all()
    return {
        "total": total,
        "skip": skip,
        "limit": limit,
        "data": datasetsummary_list
    }
@router.get("/datasetsummary/search/", response_model=None, tags=["DatasetSummary"])
def search_datasetsummary(
    dataset_name: str = None,
    first_year: int = None,
    last_year: int = None,
    records: int = None,
    database: Session = Depends(get_db)
) -> list:
    """Search DatasetSummary entities by attributes"""
    query = database.query(DatasetSummary)

    if dataset_name is not None:
        query = query.filter(DatasetSummary.dataset_name.ilike(f"%{dataset_name}%"))
    if first_year is not None:
        query = query.filter(DatasetSummary.first_year == first_year)
    if last_year is not None:
        query = query.filter(DatasetSummary.last_year == last_year)
    if records is not None:
        query = query.filter(DatasetSummary.records == records)

    results = query.all()
    return results


@router.get("/datasetsummary/{datasetsummary_id}/", response_model=None, tags=["DatasetSummary"])
async def get_datasetsummary(datasetsummary_id: int, database: Session = Depends(get_db)) -> DatasetSummary:
    db_datasetsummary = database.query(DatasetSummary).filter(DatasetSummary.id == datasetsummary_id).first()
    if db_datasetsummary is None:
        raise HTTPException(status_code=404, detail="DatasetSummary not found")

    response_data = {
        "datasetsummary": db_datasetsummary,
}
    return response_data



@router.post("/datasetsummary/", response_model=None, tags=["DatasetSummary"])
async def create_datasetsummary(datasetsummary_data: DatasetSummaryCreate, database: Session = Depends(get_db)) -> DatasetSummary:


    db_datasetsummary = DatasetSummary(
        dataset_name=datasetsummary_data.dataset_name,        first_year=datasetsummary_data.first_year,        last_year=datasetsummary_data.last_year,        records=datasetsummary_data.records        )

    database.add(db_datasetsummary)
    database.flush()
    database.refresh(db_datasetsummary)





    database.commit()
    database.refresh(db_datasetsummary)
    return db_datasetsummary


@router.post("/datasetsummary/bulk/", response_model=None, tags=["DatasetSummary"])
async def bulk_create_datasetsummary(items: list[DatasetSummaryCreate], database: Session = Depends(get_db)) -> dict:
    """Create multiple DatasetSummary entities at once"""
    created_items = []
    errors = []

    for idx, item_data in enumerate(items):
        try:
            # Basic validation for each item

            db_datasetsummary = DatasetSummary(
                dataset_name=item_data.dataset_name,                first_year=item_data.first_year,                last_year=item_data.last_year,                records=item_data.records            )
            database.add(db_datasetsummary)
            database.flush()  # Get ID without committing
            created_items.append(db_datasetsummary.id)
        except ValueError as e:
            errors.append({"index": idx, "error": str(e)})
        except IntegrityError as e:
            # The driver's text goes to the log; a failed flush ends the session's work.
            logger.error("Bulk creation of DatasetSummary failed at item %s: %s", idx, e)
            errors.append({"index": idx, "error": integrity_error_detail(e)})
            break

    if errors:
        database.rollback()
        raise HTTPException(status_code=400, detail={"message": "Bulk creation failed", "errors": errors})

    database.commit()
    return {
        "created_count": len(created_items),
        "created_ids": created_items,
        "message": f"Successfully created {len(created_items)} DatasetSummary entities"
    }


@router.delete("/datasetsummary/bulk/", response_model=None, tags=["DatasetSummary"])
async def bulk_delete_datasetsummary(ids: list[int], database: Session = Depends(get_db)) -> dict:
    """Delete multiple DatasetSummary entities at once"""
    deleted_count = 0
    not_found = []

    for item_id in ids:
        db_datasetsummary = database.query(DatasetSummary).filter(DatasetSummary.id == item_id).first()
        if db_datasetsummary:
            conflict = datasetsummary_delete_conflict(db_datasetsummary)
            if conflict:
                raise HTTPException(status_code=409, detail="Cannot delete DatasetSummary " + str(item_id) + ": " + conflict)
            database.delete(db_datasetsummary)
            deleted_count += 1
        else:
            not_found.append(item_id)

    database.commit()

    return {
        "deleted_count": deleted_count,
        "not_found": not_found,
        "message": f"Successfully deleted {deleted_count} DatasetSummary entities"
    }

@router.put("/datasetsummary/{datasetsummary_id}/", response_model=None, tags=["DatasetSummary"])
async def update_datasetsummary(datasetsummary_id: int, datasetsummary_data: DatasetSummaryCreate, database: Session = Depends(get_db)) -> DatasetSummary:
    db_datasetsummary = database.query(DatasetSummary).filter(DatasetSummary.id == datasetsummary_id).first()
    if db_datasetsummary is None:
        raise HTTPException(status_code=404, detail="DatasetSummary not found")

    setattr(db_datasetsummary, 'dataset_name', datasetsummary_data.dataset_name)
    setattr(db_datasetsummary, 'first_year', datasetsummary_data.first_year)
    setattr(db_datasetsummary, 'last_year', datasetsummary_data.last_year)
    setattr(db_datasetsummary, 'records', datasetsummary_data.records)
    database.commit()
    database.refresh(db_datasetsummary)

    return db_datasetsummary


def datasetsummary_delete_conflict(db_datasetsummary, deleting=None, wholes=()):
    """Why this DatasetSummary cannot be deleted (None when it can): a related record
    would be left without a link it requires. Covers the parts deleted with it;
    ``deleting`` holds every record of the delete, since none of them can block it,
    and ``wholes`` the records on the way down to this part."""
    if deleting is None:
        state = sa_inspect(db_datasetsummary)
        deleting = [db_datasetsummary] + [item[0] for item in state.mapper.cascade_iterator("delete", state)]
    return None


@router.delete("/datasetsummary/{datasetsummary_id}/", response_model=None, tags=["DatasetSummary"])
async def delete_datasetsummary(datasetsummary_id: int, database: Session = Depends(get_db)):
    db_datasetsummary = database.query(DatasetSummary).filter(DatasetSummary.id == datasetsummary_id).first()
    if db_datasetsummary is None:
        raise HTTPException(status_code=404, detail="DatasetSummary not found")
    conflict = datasetsummary_delete_conflict(db_datasetsummary)
    if conflict:
        raise HTTPException(status_code=409, detail="Cannot delete DatasetSummary " + str(datasetsummary_id) + ": " + conflict)
    # Snapshot the columns before deleting: cascading the association-class
    # links loads relationship collections whose back-references would make
    # the JSON encoder recurse endlessly on the live object.
    deleted_datasetsummary = {
        attr.key: getattr(db_datasetsummary, attr.key)
        for attr in db_datasetsummary.__mapper__.column_attrs
    }
    database.delete(db_datasetsummary)
    database.commit()
    return deleted_datasetsummary



