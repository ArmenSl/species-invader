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


@router.get("/location/", response_model=None, tags=["Location"])
def get_all_location(detailed: bool = False, database: Session = Depends(get_db)) -> list:
    # Use detailed=true to get entities with eagerly loaded relationships (for tables with lookup columns)
    if detailed:
        # Eagerly load all relationships to avoid N+1 queries
        query = database.query(Location)
        location_list = query.all()

        # Serialize with relationships included
        result = []
        for db_location in location_list:
            item_dict = db_location.__dict__.copy()
            item_dict.pop('_sa_instance_state', None)

            # Add many-to-one relationships (foreign keys for lookup columns)

            # Add many-to-many and one-to-many relationship objects (full details)
            related_occurrence_list = database.query(Occurrence).filter(Occurrence.location_id == db_location.id).all()
            item_dict['occurrences'] = []
            for related_occurrence_obj in related_occurrence_list:
                related_occurrence_dict = related_occurrence_obj.__dict__.copy()
                related_occurrence_dict.pop('_sa_instance_state', None)
                item_dict['occurrences'].append(related_occurrence_dict)

            result.append(item_dict)
        return result
    else:
        # Default: return flat entities (faster for charts/widgets without lookup columns)
        return database.query(Location).all()


@router.get("/location/count/", response_model=None, tags=["Location"])
def get_count_location(database: Session = Depends(get_db)) -> dict:
    """Get the total count of Location entities"""
    count = database.query(Location).count()
    return {"count": count}


@router.get("/location/paginated/", response_model=None, tags=["Location"])
def get_paginated_location(skip: int = 0, limit: int = 100, detailed: bool = False, database: Session = Depends(get_db)) -> dict:
    """Get paginated list of Location entities"""
    total = database.query(Location).count()
    location_list = database.query(Location).offset(skip).limit(limit).all()
    # By default, return flat entities (for charts/widgets)
    # Use detailed=true to get entities with relationships
    if not detailed:
        return {
            "total": total,
            "skip": skip,
            "limit": limit,
            "data": location_list
        }

    result = []
    for db_location in location_list:
        occurrences_ids = database.query(Occurrence.id).filter(Occurrence.location_id == db_location.id).all()
        item_data = {
            "location": db_location,
            "occurrences_ids": [x[0] for x in occurrences_ids]        }
        result.append(item_data)
    return {
        "total": total,
        "skip": skip,
        "limit": limit,
        "data": result
    }
@router.get("/location/search/", response_model=None, tags=["Location"])
def search_location(
    decimal_latitude: float = None,
    decimal_longitude: float = None,
    geodetic_datum: str = None,
    locality: str = None,
    verbatim_coordinates: str = None,
    verbatim_locality: str = None,
    database: Session = Depends(get_db)
) -> list:
    """Search Location entities by attributes"""
    query = database.query(Location)

    if decimal_latitude is not None:
        query = query.filter(Location.decimal_latitude == decimal_latitude)
    if decimal_longitude is not None:
        query = query.filter(Location.decimal_longitude == decimal_longitude)
    if geodetic_datum is not None:
        query = query.filter(Location.geodetic_datum.ilike(f"%{geodetic_datum}%"))
    if locality is not None:
        query = query.filter(Location.locality.ilike(f"%{locality}%"))
    if verbatim_coordinates is not None:
        query = query.filter(Location.verbatim_coordinates.ilike(f"%{verbatim_coordinates}%"))
    if verbatim_locality is not None:
        query = query.filter(Location.verbatim_locality.ilike(f"%{verbatim_locality}%"))

    results = query.all()
    return results


@router.get("/location/{location_id}/", response_model=None, tags=["Location"])
async def get_location(location_id: int, database: Session = Depends(get_db)) -> Location:
    db_location = database.query(Location).filter(Location.id == location_id).first()
    if db_location is None:
        raise HTTPException(status_code=404, detail="Location not found")

    occurrences_ids = database.query(Occurrence.id).filter(Occurrence.location_id == db_location.id).all()
    response_data = {
        "location": db_location,
        "occurrences_ids": [x[0] for x in occurrences_ids]}
    return response_data



@router.post("/location/", response_model=None, tags=["Location"])
async def create_location(location_data: LocationCreate, database: Session = Depends(get_db)) -> Location:


    db_location = Location(
        decimal_latitude=location_data.decimal_latitude,        decimal_longitude=location_data.decimal_longitude,        geodetic_datum=location_data.geodetic_datum,        locality=location_data.locality,        verbatim_coordinate_system=(location_data.verbatim_coordinate_system.name if location_data.verbatim_coordinate_system is not None else None),        verbatim_coordinates=location_data.verbatim_coordinates,        verbatim_locality=location_data.verbatim_locality        )

    database.add(db_location)
    database.flush()
    database.refresh(db_location)

    if location_data.occurrences:
        # Validate that all Occurrence IDs exist
        for related_occurrence_id in location_data.occurrences:
            related_occurrence = database.query(Occurrence).filter(Occurrence.id == related_occurrence_id).first()
            if not related_occurrence:
                raise HTTPException(status_code=400, detail=f"Occurrence with id {related_occurrence_id} not found")

        # Update the related entities with the new foreign key
        database.query(Occurrence).filter(Occurrence.id.in_(location_data.occurrences)).update(
            {Occurrence.location_id: db_location.id}, synchronize_session=False
        )
        database.flush()




    occurrences_ids = database.query(Occurrence.id).filter(Occurrence.location_id == db_location.id).all()
    response_data = {
        "location": db_location,
        "occurrences_ids": [x[0] for x in occurrences_ids]    }
    database.commit()
    database.refresh(db_location)
    return response_data


@router.post("/location/bulk/", response_model=None, tags=["Location"])
async def bulk_create_location(items: list[LocationCreate], database: Session = Depends(get_db)) -> dict:
    """Create multiple Location entities at once"""
    if any(getattr(item, field, None) for item in items for field in ['occurrences']):
        raise HTTPException(status_code=422, detail="Bulk creation of Location with relationships is not supported; use POST /location/ to validate and persist its relationships")
    created_items = []
    errors = []

    for idx, item_data in enumerate(items):
        try:
            # Basic validation for each item

            db_location = Location(
                decimal_latitude=item_data.decimal_latitude,                decimal_longitude=item_data.decimal_longitude,                geodetic_datum=item_data.geodetic_datum,                locality=item_data.locality,                verbatim_coordinate_system=(item_data.verbatim_coordinate_system.name if item_data.verbatim_coordinate_system is not None else None),                verbatim_coordinates=item_data.verbatim_coordinates,                verbatim_locality=item_data.verbatim_locality            )
            database.add(db_location)
            database.flush()  # Get ID without committing
            created_items.append(db_location.id)
        except ValueError as e:
            errors.append({"index": idx, "error": str(e)})
        except IntegrityError as e:
            # The driver's text goes to the log; a failed flush ends the session's work.
            logger.error("Bulk creation of Location failed at item %s: %s", idx, e)
            errors.append({"index": idx, "error": integrity_error_detail(e)})
            break

    if errors:
        database.rollback()
        raise HTTPException(status_code=400, detail={"message": "Bulk creation failed", "errors": errors})

    database.commit()
    return {
        "created_count": len(created_items),
        "created_ids": created_items,
        "message": f"Successfully created {len(created_items)} Location entities"
    }


@router.delete("/location/bulk/", response_model=None, tags=["Location"])
async def bulk_delete_location(ids: list[int], database: Session = Depends(get_db)) -> dict:
    """Delete multiple Location entities at once"""
    deleted_count = 0
    not_found = []

    for item_id in ids:
        db_location = database.query(Location).filter(Location.id == item_id).first()
        if db_location:
            conflict = location_delete_conflict(db_location)
            if conflict:
                raise HTTPException(status_code=409, detail="Cannot delete Location " + str(item_id) + ": " + conflict)
            database.delete(db_location)
            deleted_count += 1
        else:
            not_found.append(item_id)

    database.commit()

    return {
        "deleted_count": deleted_count,
        "not_found": not_found,
        "message": f"Successfully deleted {deleted_count} Location entities"
    }

@router.put("/location/{location_id}/", response_model=None, tags=["Location"])
async def update_location(location_id: int, location_data: LocationCreate, database: Session = Depends(get_db)) -> Location:
    db_location = database.query(Location).filter(Location.id == location_id).first()
    if db_location is None:
        raise HTTPException(status_code=404, detail="Location not found")

    setattr(db_location, 'decimal_latitude', location_data.decimal_latitude)
    setattr(db_location, 'decimal_longitude', location_data.decimal_longitude)
    setattr(db_location, 'geodetic_datum', location_data.geodetic_datum)
    setattr(db_location, 'locality', location_data.locality)
    setattr(db_location, 'verbatim_coordinate_system', (location_data.verbatim_coordinate_system.name if location_data.verbatim_coordinate_system is not None else None))
    setattr(db_location, 'verbatim_coordinates', location_data.verbatim_coordinates)
    setattr(db_location, 'verbatim_locality', location_data.verbatim_locality)
    if location_data.occurrences is not None:
        requested_occurrences = set(location_data.occurrences)
        current_occurrences = {
            getattr(item, 'id')
            for item in database.query(Occurrence).filter(Occurrence.location_id == db_location.id).all()
        }
        occurrences_to_detach = current_occurrences - requested_occurrences
        if occurrences_to_detach:
            database.query(Occurrence).filter(Occurrence.id.in_(occurrences_to_detach)).update(
                {Occurrence.location_id: None}, synchronize_session=False
            )
        occurrences_to_attach = requested_occurrences - current_occurrences
        for related_occurrence_id in occurrences_to_attach:
            related_occurrence = database.query(Occurrence).filter(Occurrence.id == related_occurrence_id).first()
            if not related_occurrence:
                raise HTTPException(status_code=400, detail="Occurrence with id " + str(related_occurrence_id) + " not found")
        if occurrences_to_attach:
            database.query(Occurrence).filter(Occurrence.id.in_(occurrences_to_attach)).update(
                {Occurrence.location_id: db_location.id}, synchronize_session=False
            )
    database.commit()
    database.refresh(db_location)

    occurrences_ids = database.query(Occurrence.id).filter(Occurrence.location_id == db_location.id).all()
    response_data = {
        "location": db_location,
        "occurrences_ids": [x[0] for x in occurrences_ids]    }
    return response_data


def location_delete_conflict(db_location, deleting=None, wholes=()):
    """Why this Location cannot be deleted (None when it can): a related record
    would be left without a link it requires. Covers the parts deleted with it;
    ``deleting`` holds every record of the delete, since none of them can block it,
    and ``wholes`` the records on the way down to this part."""
    if deleting is None:
        state = sa_inspect(db_location)
        deleting = [db_location] + [item[0] for item in state.mapper.cascade_iterator("delete", state)]
    return None


@router.delete("/location/{location_id}/", response_model=None, tags=["Location"])
async def delete_location(location_id: int, database: Session = Depends(get_db)):
    db_location = database.query(Location).filter(Location.id == location_id).first()
    if db_location is None:
        raise HTTPException(status_code=404, detail="Location not found")
    conflict = location_delete_conflict(db_location)
    if conflict:
        raise HTTPException(status_code=409, detail="Cannot delete Location " + str(location_id) + ": " + conflict)
    # Snapshot the columns before deleting: cascading the association-class
    # links loads relationship collections whose back-references would make
    # the JSON encoder recurse endlessly on the live object.
    deleted_location = {
        attr.key: getattr(db_location, attr.key)
        for attr in db_location.__mapper__.column_attrs
    }
    database.delete(db_location)
    database.commit()
    return deleted_location


@router.get("/location/{location_id}/occurrences/", response_model=None, tags=["Location Relationships"])
async def get_occurrences_of_location(location_id: int, database: Session = Depends(get_db)):
    """Get all Occurrence entities related to this Location through occurrences"""
    db_location = database.query(Location).filter(Location.id == location_id).first()
    if db_location is None:
        raise HTTPException(status_code=404, detail="Location not found")

    occurrences_list = database.query(Occurrence).filter(Occurrence.location_id == location_id).all()

    return {
        "location_id": location_id,
        "occurrences_count": len(occurrences_list),
        "occurrences": occurrences_list
    }


