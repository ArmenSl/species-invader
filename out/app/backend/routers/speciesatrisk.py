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


@router.get("/speciesatrisk/", response_model=None, tags=["SpeciesAtRisk"])
def get_all_speciesatrisk(detailed: bool = False, database: Session = Depends(get_db)) -> list:
    return database.query(SpeciesAtRisk).all()


@router.get("/speciesatrisk/count/", response_model=None, tags=["SpeciesAtRisk"])
def get_count_speciesatrisk(database: Session = Depends(get_db)) -> dict:
    """Get the total count of SpeciesAtRisk entities"""
    count = database.query(SpeciesAtRisk).count()
    return {"count": count}


@router.get("/speciesatrisk/paginated/", response_model=None, tags=["SpeciesAtRisk"])
def get_paginated_speciesatrisk(skip: int = 0, limit: int = 100, detailed: bool = False, database: Session = Depends(get_db)) -> dict:
    """Get paginated list of SpeciesAtRisk entities"""
    total = database.query(SpeciesAtRisk).count()
    speciesatrisk_list = database.query(SpeciesAtRisk).offset(skip).limit(limit).all()
    return {
        "total": total,
        "skip": skip,
        "limit": limit,
        "data": speciesatrisk_list
    }
@router.get("/speciesatrisk/search/", response_model=None, tags=["SpeciesAtRisk"])
def search_speciesatrisk(
    individuals_counted: int = None,
    invasive: str = None,
    kingdom: str = None,
    last_year: int = None,
    legally_protected: str = None,
    records: int = None,
    records_with_count: int = None,
    red_list_category: str = None,
    scientific_name: str = None,
    squares_occupied: int = None,
    status: str = None,
    threatened: str = None,
    database: Session = Depends(get_db)
) -> list:
    """Search SpeciesAtRisk entities by attributes"""
    query = database.query(SpeciesAtRisk)

    if individuals_counted is not None:
        query = query.filter(SpeciesAtRisk.individuals_counted == individuals_counted)
    if invasive is not None:
        query = query.filter(SpeciesAtRisk.invasive.ilike(f"%{invasive}%"))
    if kingdom is not None:
        query = query.filter(SpeciesAtRisk.kingdom.ilike(f"%{kingdom}%"))
    if last_year is not None:
        query = query.filter(SpeciesAtRisk.last_year == last_year)
    if legally_protected is not None:
        query = query.filter(SpeciesAtRisk.legally_protected.ilike(f"%{legally_protected}%"))
    if records is not None:
        query = query.filter(SpeciesAtRisk.records == records)
    if records_with_count is not None:
        query = query.filter(SpeciesAtRisk.records_with_count == records_with_count)
    if red_list_category is not None:
        query = query.filter(SpeciesAtRisk.red_list_category.ilike(f"%{red_list_category}%"))
    if scientific_name is not None:
        query = query.filter(SpeciesAtRisk.scientific_name.ilike(f"%{scientific_name}%"))
    if squares_occupied is not None:
        query = query.filter(SpeciesAtRisk.squares_occupied == squares_occupied)
    if status is not None:
        query = query.filter(SpeciesAtRisk.status.ilike(f"%{status}%"))
    if threatened is not None:
        query = query.filter(SpeciesAtRisk.threatened.ilike(f"%{threatened}%"))

    results = query.all()
    return results


@router.get("/speciesatrisk/{speciesatrisk_id}/", response_model=None, tags=["SpeciesAtRisk"])
async def get_speciesatrisk(speciesatrisk_id: int, database: Session = Depends(get_db)) -> SpeciesAtRisk:
    db_speciesatrisk = database.query(SpeciesAtRisk).filter(SpeciesAtRisk.id == speciesatrisk_id).first()
    if db_speciesatrisk is None:
        raise HTTPException(status_code=404, detail="SpeciesAtRisk not found")

    response_data = {
        "speciesatrisk": db_speciesatrisk,
}
    return response_data



@router.post("/speciesatrisk/", response_model=None, tags=["SpeciesAtRisk"])
async def create_speciesatrisk(speciesatrisk_data: SpeciesAtRiskCreate, database: Session = Depends(get_db)) -> SpeciesAtRisk:


    db_speciesatrisk = SpeciesAtRisk(
        individuals_counted=speciesatrisk_data.individuals_counted,        invasive=speciesatrisk_data.invasive,        kingdom=speciesatrisk_data.kingdom,        last_year=speciesatrisk_data.last_year,        legally_protected=speciesatrisk_data.legally_protected,        records=speciesatrisk_data.records,        records_with_count=speciesatrisk_data.records_with_count,        red_list_category=speciesatrisk_data.red_list_category,        scientific_name=speciesatrisk_data.scientific_name,        squares_occupied=speciesatrisk_data.squares_occupied,        status=speciesatrisk_data.status,        threatened=speciesatrisk_data.threatened        )

    database.add(db_speciesatrisk)
    database.flush()
    database.refresh(db_speciesatrisk)





    database.commit()
    database.refresh(db_speciesatrisk)
    return db_speciesatrisk


@router.post("/speciesatrisk/bulk/", response_model=None, tags=["SpeciesAtRisk"])
async def bulk_create_speciesatrisk(items: list[SpeciesAtRiskCreate], database: Session = Depends(get_db)) -> dict:
    """Create multiple SpeciesAtRisk entities at once"""
    created_items = []
    errors = []

    for idx, item_data in enumerate(items):
        try:
            # Basic validation for each item

            db_speciesatrisk = SpeciesAtRisk(
                individuals_counted=item_data.individuals_counted,                invasive=item_data.invasive,                kingdom=item_data.kingdom,                last_year=item_data.last_year,                legally_protected=item_data.legally_protected,                records=item_data.records,                records_with_count=item_data.records_with_count,                red_list_category=item_data.red_list_category,                scientific_name=item_data.scientific_name,                squares_occupied=item_data.squares_occupied,                status=item_data.status,                threatened=item_data.threatened            )
            database.add(db_speciesatrisk)
            database.flush()  # Get ID without committing
            created_items.append(db_speciesatrisk.id)
        except ValueError as e:
            errors.append({"index": idx, "error": str(e)})
        except IntegrityError as e:
            # The driver's text goes to the log; a failed flush ends the session's work.
            logger.error("Bulk creation of SpeciesAtRisk failed at item %s: %s", idx, e)
            errors.append({"index": idx, "error": integrity_error_detail(e)})
            break

    if errors:
        database.rollback()
        raise HTTPException(status_code=400, detail={"message": "Bulk creation failed", "errors": errors})

    database.commit()
    return {
        "created_count": len(created_items),
        "created_ids": created_items,
        "message": f"Successfully created {len(created_items)} SpeciesAtRisk entities"
    }


@router.delete("/speciesatrisk/bulk/", response_model=None, tags=["SpeciesAtRisk"])
async def bulk_delete_speciesatrisk(ids: list[int], database: Session = Depends(get_db)) -> dict:
    """Delete multiple SpeciesAtRisk entities at once"""
    deleted_count = 0
    not_found = []

    for item_id in ids:
        db_speciesatrisk = database.query(SpeciesAtRisk).filter(SpeciesAtRisk.id == item_id).first()
        if db_speciesatrisk:
            conflict = speciesatrisk_delete_conflict(db_speciesatrisk)
            if conflict:
                raise HTTPException(status_code=409, detail="Cannot delete SpeciesAtRisk " + str(item_id) + ": " + conflict)
            database.delete(db_speciesatrisk)
            deleted_count += 1
        else:
            not_found.append(item_id)

    database.commit()

    return {
        "deleted_count": deleted_count,
        "not_found": not_found,
        "message": f"Successfully deleted {deleted_count} SpeciesAtRisk entities"
    }

@router.put("/speciesatrisk/{speciesatrisk_id}/", response_model=None, tags=["SpeciesAtRisk"])
async def update_speciesatrisk(speciesatrisk_id: int, speciesatrisk_data: SpeciesAtRiskCreate, database: Session = Depends(get_db)) -> SpeciesAtRisk:
    db_speciesatrisk = database.query(SpeciesAtRisk).filter(SpeciesAtRisk.id == speciesatrisk_id).first()
    if db_speciesatrisk is None:
        raise HTTPException(status_code=404, detail="SpeciesAtRisk not found")

    setattr(db_speciesatrisk, 'individuals_counted', speciesatrisk_data.individuals_counted)
    setattr(db_speciesatrisk, 'invasive', speciesatrisk_data.invasive)
    setattr(db_speciesatrisk, 'kingdom', speciesatrisk_data.kingdom)
    setattr(db_speciesatrisk, 'last_year', speciesatrisk_data.last_year)
    setattr(db_speciesatrisk, 'legally_protected', speciesatrisk_data.legally_protected)
    setattr(db_speciesatrisk, 'records', speciesatrisk_data.records)
    setattr(db_speciesatrisk, 'records_with_count', speciesatrisk_data.records_with_count)
    setattr(db_speciesatrisk, 'red_list_category', speciesatrisk_data.red_list_category)
    setattr(db_speciesatrisk, 'scientific_name', speciesatrisk_data.scientific_name)
    setattr(db_speciesatrisk, 'squares_occupied', speciesatrisk_data.squares_occupied)
    setattr(db_speciesatrisk, 'status', speciesatrisk_data.status)
    setattr(db_speciesatrisk, 'threatened', speciesatrisk_data.threatened)
    database.commit()
    database.refresh(db_speciesatrisk)

    return db_speciesatrisk


def speciesatrisk_delete_conflict(db_speciesatrisk, deleting=None, wholes=()):
    """Why this SpeciesAtRisk cannot be deleted (None when it can): a related record
    would be left without a link it requires. Covers the parts deleted with it;
    ``deleting`` holds every record of the delete, since none of them can block it,
    and ``wholes`` the records on the way down to this part."""
    if deleting is None:
        state = sa_inspect(db_speciesatrisk)
        deleting = [db_speciesatrisk] + [item[0] for item in state.mapper.cascade_iterator("delete", state)]
    return None


@router.delete("/speciesatrisk/{speciesatrisk_id}/", response_model=None, tags=["SpeciesAtRisk"])
async def delete_speciesatrisk(speciesatrisk_id: int, database: Session = Depends(get_db)):
    db_speciesatrisk = database.query(SpeciesAtRisk).filter(SpeciesAtRisk.id == speciesatrisk_id).first()
    if db_speciesatrisk is None:
        raise HTTPException(status_code=404, detail="SpeciesAtRisk not found")
    conflict = speciesatrisk_delete_conflict(db_speciesatrisk)
    if conflict:
        raise HTTPException(status_code=409, detail="Cannot delete SpeciesAtRisk " + str(speciesatrisk_id) + ": " + conflict)
    # Snapshot the columns before deleting: cascading the association-class
    # links loads relationship collections whose back-references would make
    # the JSON encoder recurse endlessly on the live object.
    deleted_speciesatrisk = {
        attr.key: getattr(db_speciesatrisk, attr.key)
        for attr in db_speciesatrisk.__mapper__.column_attrs
    }
    database.delete(db_speciesatrisk)
    database.commit()
    return deleted_speciesatrisk



