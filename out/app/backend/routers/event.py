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


@router.get("/event/", response_model=None, tags=["Event"])
def get_all_event(detailed: bool = False, database: Session = Depends(get_db)) -> list:
    # Use detailed=true to get entities with eagerly loaded relationships (for tables with lookup columns)
    if detailed:
        # Eagerly load all relationships to avoid N+1 queries
        query = database.query(Event)
        event_list = query.all()

        # Serialize with relationships included
        result = []
        for db_event in event_list:
            item_dict = db_event.__dict__.copy()
            item_dict.pop('_sa_instance_state', None)

            # Add many-to-one relationships (foreign keys for lookup columns)

            # Add many-to-many and one-to-many relationship objects (full details)
            related_occurrence_list = database.query(Occurrence).filter(Occurrence.event_id == db_event.id).all()
            item_dict['occurrences'] = []
            for related_occurrence_obj in related_occurrence_list:
                related_occurrence_dict = related_occurrence_obj.__dict__.copy()
                related_occurrence_dict.pop('_sa_instance_state', None)
                item_dict['occurrences'].append(related_occurrence_dict)

            result.append(item_dict)
        return result
    else:
        # Default: return flat entities (faster for charts/widgets without lookup columns)
        return database.query(Event).all()


@router.get("/event/count/", response_model=None, tags=["Event"])
def get_count_event(database: Session = Depends(get_db)) -> dict:
    """Get the total count of Event entities"""
    count = database.query(Event).count()
    return {"count": count}


@router.get("/event/paginated/", response_model=None, tags=["Event"])
def get_paginated_event(skip: int = 0, limit: int = 100, detailed: bool = False, database: Session = Depends(get_db)) -> dict:
    """Get paginated list of Event entities"""
    total = database.query(Event).count()
    event_list = database.query(Event).offset(skip).limit(limit).all()
    # By default, return flat entities (for charts/widgets)
    # Use detailed=true to get entities with relationships
    if not detailed:
        return {
            "total": total,
            "skip": skip,
            "limit": limit,
            "data": event_list
        }

    result = []
    for db_event in event_list:
        occurrences_ids = database.query(Occurrence.id).filter(Occurrence.event_id == db_event.id).all()
        item_data = {
            "event": db_event,
            "occurrences_ids": [x[0] for x in occurrences_ids]        }
        result.append(item_data)
    return {
        "total": total,
        "skip": skip,
        "limit": limit,
        "data": result
    }
@router.get("/event/search/", response_model=None, tags=["Event"])
def search_event(
    event_id: str = None,
    event_remarks: str = None,
    habitat: str = None,
    parent_event_id: str = None,
    sampling_protocol: str = None,
    verbatim_event_date: str = None,
    database: Session = Depends(get_db)
) -> list:
    """Search Event entities by attributes"""
    query = database.query(Event)

    if event_id is not None:
        query = query.filter(Event.event_id.ilike(f"%{event_id}%"))
    if event_remarks is not None:
        query = query.filter(Event.event_remarks.ilike(f"%{event_remarks}%"))
    if habitat is not None:
        query = query.filter(Event.habitat.ilike(f"%{habitat}%"))
    if parent_event_id is not None:
        query = query.filter(Event.parent_event_id.ilike(f"%{parent_event_id}%"))
    if sampling_protocol is not None:
        query = query.filter(Event.sampling_protocol.ilike(f"%{sampling_protocol}%"))
    if verbatim_event_date is not None:
        query = query.filter(Event.verbatim_event_date.ilike(f"%{verbatim_event_date}%"))

    results = query.all()
    return results


@router.get("/event/{event_id}/", response_model=None, tags=["Event"])
async def get_event(event_id: int, database: Session = Depends(get_db)) -> Event:
    db_event = database.query(Event).filter(Event.id == event_id).first()
    if db_event is None:
        raise HTTPException(status_code=404, detail="Event not found")

    occurrences_ids = database.query(Occurrence.id).filter(Occurrence.event_id == db_event.id).all()
    response_data = {
        "event": db_event,
        "occurrences_ids": [x[0] for x in occurrences_ids]}
    return response_data



@router.post("/event/", response_model=None, tags=["Event"])
async def create_event(event_data: EventCreate, database: Session = Depends(get_db)) -> Event:


    db_event = Event(
        event_date=event_data.event_date,        event_id=event_data.event_id,        event_remarks=event_data.event_remarks,        habitat=event_data.habitat,        parent_event_id=event_data.parent_event_id,        sampling_protocol=event_data.sampling_protocol,        verbatim_event_date=event_data.verbatim_event_date        )

    database.add(db_event)
    database.flush()
    database.refresh(db_event)

    if event_data.occurrences:
        # Validate that all Occurrence IDs exist
        for related_occurrence_id in event_data.occurrences:
            related_occurrence = database.query(Occurrence).filter(Occurrence.id == related_occurrence_id).first()
            if not related_occurrence:
                raise HTTPException(status_code=400, detail=f"Occurrence with id {related_occurrence_id} not found")

        # Update the related entities with the new foreign key
        database.query(Occurrence).filter(Occurrence.id.in_(event_data.occurrences)).update(
            {Occurrence.event_id: db_event.id}, synchronize_session=False
        )
        database.flush()




    occurrences_ids = database.query(Occurrence.id).filter(Occurrence.event_id == db_event.id).all()
    response_data = {
        "event": db_event,
        "occurrences_ids": [x[0] for x in occurrences_ids]    }
    database.commit()
    database.refresh(db_event)
    return response_data


@router.post("/event/bulk/", response_model=None, tags=["Event"])
async def bulk_create_event(items: list[EventCreate], database: Session = Depends(get_db)) -> dict:
    """Create multiple Event entities at once"""
    if any(getattr(item, field, None) for item in items for field in ['occurrences']):
        raise HTTPException(status_code=422, detail="Bulk creation of Event with relationships is not supported; use POST /event/ to validate and persist its relationships")
    created_items = []
    errors = []

    for idx, item_data in enumerate(items):
        try:
            # Basic validation for each item

            db_event = Event(
                event_date=item_data.event_date,                event_id=item_data.event_id,                event_remarks=item_data.event_remarks,                habitat=item_data.habitat,                parent_event_id=item_data.parent_event_id,                sampling_protocol=item_data.sampling_protocol,                verbatim_event_date=item_data.verbatim_event_date            )
            database.add(db_event)
            database.flush()  # Get ID without committing
            created_items.append(db_event.id)
        except ValueError as e:
            errors.append({"index": idx, "error": str(e)})
        except IntegrityError as e:
            # The driver's text goes to the log; a failed flush ends the session's work.
            logger.error("Bulk creation of Event failed at item %s: %s", idx, e)
            errors.append({"index": idx, "error": integrity_error_detail(e)})
            break

    if errors:
        database.rollback()
        raise HTTPException(status_code=400, detail={"message": "Bulk creation failed", "errors": errors})

    database.commit()
    return {
        "created_count": len(created_items),
        "created_ids": created_items,
        "message": f"Successfully created {len(created_items)} Event entities"
    }


@router.delete("/event/bulk/", response_model=None, tags=["Event"])
async def bulk_delete_event(ids: list[int], database: Session = Depends(get_db)) -> dict:
    """Delete multiple Event entities at once"""
    deleted_count = 0
    not_found = []

    for item_id in ids:
        db_event = database.query(Event).filter(Event.id == item_id).first()
        if db_event:
            conflict = event_delete_conflict(db_event)
            if conflict:
                raise HTTPException(status_code=409, detail="Cannot delete Event " + str(item_id) + ": " + conflict)
            database.delete(db_event)
            deleted_count += 1
        else:
            not_found.append(item_id)

    database.commit()

    return {
        "deleted_count": deleted_count,
        "not_found": not_found,
        "message": f"Successfully deleted {deleted_count} Event entities"
    }

@router.put("/event/{event_id}/", response_model=None, tags=["Event"])
async def update_event(event_id: int, event_data: EventCreate, database: Session = Depends(get_db)) -> Event:
    db_event = database.query(Event).filter(Event.id == event_id).first()
    if db_event is None:
        raise HTTPException(status_code=404, detail="Event not found")

    setattr(db_event, 'event_date', event_data.event_date)
    setattr(db_event, 'event_id', event_data.event_id)
    setattr(db_event, 'event_remarks', event_data.event_remarks)
    setattr(db_event, 'habitat', event_data.habitat)
    setattr(db_event, 'parent_event_id', event_data.parent_event_id)
    setattr(db_event, 'sampling_protocol', event_data.sampling_protocol)
    setattr(db_event, 'verbatim_event_date', event_data.verbatim_event_date)
    if event_data.occurrences is not None:
        requested_occurrences = set(event_data.occurrences)
        current_occurrences = {
            getattr(item, 'id')
            for item in database.query(Occurrence).filter(Occurrence.event_id == db_event.id).all()
        }
        occurrences_to_detach = current_occurrences - requested_occurrences
        if occurrences_to_detach:
            database.query(Occurrence).filter(Occurrence.id.in_(occurrences_to_detach)).update(
                {Occurrence.event_id: None}, synchronize_session=False
            )
        occurrences_to_attach = requested_occurrences - current_occurrences
        for related_occurrence_id in occurrences_to_attach:
            related_occurrence = database.query(Occurrence).filter(Occurrence.id == related_occurrence_id).first()
            if not related_occurrence:
                raise HTTPException(status_code=400, detail="Occurrence with id " + str(related_occurrence_id) + " not found")
        if occurrences_to_attach:
            database.query(Occurrence).filter(Occurrence.id.in_(occurrences_to_attach)).update(
                {Occurrence.event_id: db_event.id}, synchronize_session=False
            )
    database.commit()
    database.refresh(db_event)

    occurrences_ids = database.query(Occurrence.id).filter(Occurrence.event_id == db_event.id).all()
    response_data = {
        "event": db_event,
        "occurrences_ids": [x[0] for x in occurrences_ids]    }
    return response_data


def event_delete_conflict(db_event, deleting=None, wholes=()):
    """Why this Event cannot be deleted (None when it can): a related record
    would be left without a link it requires. Covers the parts deleted with it;
    ``deleting`` holds every record of the delete, since none of them can block it,
    and ``wholes`` the records on the way down to this part."""
    if deleting is None:
        state = sa_inspect(db_event)
        deleting = [db_event] + [item[0] for item in state.mapper.cascade_iterator("delete", state)]
    return None


@router.delete("/event/{event_id}/", response_model=None, tags=["Event"])
async def delete_event(event_id: int, database: Session = Depends(get_db)):
    db_event = database.query(Event).filter(Event.id == event_id).first()
    if db_event is None:
        raise HTTPException(status_code=404, detail="Event not found")
    conflict = event_delete_conflict(db_event)
    if conflict:
        raise HTTPException(status_code=409, detail="Cannot delete Event " + str(event_id) + ": " + conflict)
    # Snapshot the columns before deleting: cascading the association-class
    # links loads relationship collections whose back-references would make
    # the JSON encoder recurse endlessly on the live object.
    deleted_event = {
        attr.key: getattr(db_event, attr.key)
        for attr in db_event.__mapper__.column_attrs
    }
    database.delete(db_event)
    database.commit()
    return deleted_event


@router.get("/event/{event_id}/occurrences/", response_model=None, tags=["Event Relationships"])
async def get_occurrences_of_event(event_id: int, database: Session = Depends(get_db)):
    """Get all Occurrence entities related to this Event through occurrences"""
    db_event = database.query(Event).filter(Event.id == event_id).first()
    if db_event is None:
        raise HTTPException(status_code=404, detail="Event not found")

    occurrences_list = database.query(Occurrence).filter(Occurrence.event_id == event_id).all()

    return {
        "event_id": event_id,
        "occurrences_count": len(occurrences_list),
        "occurrences": occurrences_list
    }


