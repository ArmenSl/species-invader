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


@router.get("/occurrence/", response_model=None, tags=["Occurrence"])
def get_all_occurrence(detailed: bool = False, database: Session = Depends(get_db)) -> list:
    # Use detailed=true to get entities with eagerly loaded relationships (for tables with lookup columns)
    if detailed:
        # Eagerly load all relationships to avoid N+1 queries
        query = database.query(Occurrence)
        query = query.options(joinedload(Occurrence.dataset))
        query = query.options(joinedload(Occurrence.event))
        query = query.options(joinedload(Occurrence.location))
        query = query.options(joinedload(Occurrence.taxon))
        occurrence_list = query.all()

        # Serialize with relationships included
        result = []
        for db_occurrence in occurrence_list:
            item_dict = db_occurrence.__dict__.copy()
            item_dict.pop('_sa_instance_state', None)

            # Add many-to-one relationships (foreign keys for lookup columns)
            if db_occurrence.dataset:
                related_obj = db_occurrence.dataset
                related_dict = related_obj.__dict__.copy()
                related_dict.pop('_sa_instance_state', None)
                item_dict['dataset'] = related_dict
            else:
                item_dict['dataset'] = None
            if db_occurrence.event:
                related_obj = db_occurrence.event
                related_dict = related_obj.__dict__.copy()
                related_dict.pop('_sa_instance_state', None)
                item_dict['event'] = related_dict
            else:
                item_dict['event'] = None
            if db_occurrence.location:
                related_obj = db_occurrence.location
                related_dict = related_obj.__dict__.copy()
                related_dict.pop('_sa_instance_state', None)
                item_dict['location'] = related_dict
            else:
                item_dict['location'] = None
            if db_occurrence.taxon:
                related_obj = db_occurrence.taxon
                related_dict = related_obj.__dict__.copy()
                related_dict.pop('_sa_instance_state', None)
                item_dict['taxon'] = related_dict
            else:
                item_dict['taxon'] = None

            # Add many-to-many and one-to-many relationship objects (full details)
            related_multimedia_list = database.query(Multimedia).filter(Multimedia.occurrence_id == db_occurrence.id).all()
            item_dict['multimedias'] = []
            for related_multimedia_obj in related_multimedia_list:
                related_multimedia_dict = related_multimedia_obj.__dict__.copy()
                related_multimedia_dict.pop('_sa_instance_state', None)
                item_dict['multimedias'].append(related_multimedia_dict)

            result.append(item_dict)
        return result
    else:
        # Default: return flat entities (faster for charts/widgets without lookup columns)
        return database.query(Occurrence).all()


@router.get("/occurrence/count/", response_model=None, tags=["Occurrence"])
def get_count_occurrence(database: Session = Depends(get_db)) -> dict:
    """Get the total count of Occurrence entities"""
    count = database.query(Occurrence).count()
    return {"count": count}


@router.get("/occurrence/paginated/", response_model=None, tags=["Occurrence"])
def get_paginated_occurrence(skip: int = 0, limit: int = 100, detailed: bool = False, database: Session = Depends(get_db)) -> dict:
    """Get paginated list of Occurrence entities"""
    total = database.query(Occurrence).count()
    occurrence_list = database.query(Occurrence).offset(skip).limit(limit).all()
    # By default, return flat entities (for charts/widgets)
    # Use detailed=true to get entities with relationships
    if not detailed:
        return {
            "total": total,
            "skip": skip,
            "limit": limit,
            "data": occurrence_list
        }

    result = []
    for db_occurrence in occurrence_list:
        multimedias_ids = database.query(Multimedia.id).filter(Multimedia.occurrence_id == db_occurrence.id).all()
        item_data = {
            "occurrence": db_occurrence,
            "multimedias_ids": [x[0] for x in multimedias_ids]        }
        result.append(item_data)
    return {
        "total": total,
        "skip": skip,
        "limit": limit,
        "data": result
    }
@router.get("/occurrence/search/", response_model=None, tags=["Occurrence"])
def search_occurrence(
    associated_sequences: str = None,
    catalog_number: str = None,
    collection_id: str = None,
    dynamic_properties: str = None,
    identification_remarks: str = None,
    identified_by: str = None,
    identified_by_id: str = None,
    material_sample_id: str = None,
    occurrence_id: str = None,
    occurrence_remarks: str = None,
    organism_quantity: str = None,
    organism_quantity_type: str = None,
    other_catalog_numbers: str = None,
    preparations: str = None,
    record_number: str = None,
    recorded_by: str = None,
    recorded_by_id: str = None,
    type_status: str = None,
    database: Session = Depends(get_db)
) -> list:
    """Search Occurrence entities by attributes"""
    query = database.query(Occurrence)

    if associated_sequences is not None:
        query = query.filter(Occurrence.associated_sequences.ilike(f"%{associated_sequences}%"))
    if catalog_number is not None:
        query = query.filter(Occurrence.catalog_number.ilike(f"%{catalog_number}%"))
    if collection_id is not None:
        query = query.filter(Occurrence.collection_id.ilike(f"%{collection_id}%"))
    if dynamic_properties is not None:
        query = query.filter(Occurrence.dynamic_properties.ilike(f"%{dynamic_properties}%"))
    if identification_remarks is not None:
        query = query.filter(Occurrence.identification_remarks.ilike(f"%{identification_remarks}%"))
    if identified_by is not None:
        query = query.filter(Occurrence.identified_by.ilike(f"%{identified_by}%"))
    if identified_by_id is not None:
        query = query.filter(Occurrence.identified_by_id.ilike(f"%{identified_by_id}%"))
    if material_sample_id is not None:
        query = query.filter(Occurrence.material_sample_id.ilike(f"%{material_sample_id}%"))
    if occurrence_id is not None:
        query = query.filter(Occurrence.occurrence_id.ilike(f"%{occurrence_id}%"))
    if occurrence_remarks is not None:
        query = query.filter(Occurrence.occurrence_remarks.ilike(f"%{occurrence_remarks}%"))
    if organism_quantity is not None:
        query = query.filter(Occurrence.organism_quantity.ilike(f"%{organism_quantity}%"))
    if organism_quantity_type is not None:
        query = query.filter(Occurrence.organism_quantity_type.ilike(f"%{organism_quantity_type}%"))
    if other_catalog_numbers is not None:
        query = query.filter(Occurrence.other_catalog_numbers.ilike(f"%{other_catalog_numbers}%"))
    if preparations is not None:
        query = query.filter(Occurrence.preparations.ilike(f"%{preparations}%"))
    if record_number is not None:
        query = query.filter(Occurrence.record_number.ilike(f"%{record_number}%"))
    if recorded_by is not None:
        query = query.filter(Occurrence.recorded_by.ilike(f"%{recorded_by}%"))
    if recorded_by_id is not None:
        query = query.filter(Occurrence.recorded_by_id.ilike(f"%{recorded_by_id}%"))
    if type_status is not None:
        query = query.filter(Occurrence.type_status.ilike(f"%{type_status}%"))

    results = query.all()
    return results


@router.get("/occurrence/{occurrence_id}/", response_model=None, tags=["Occurrence"])
async def get_occurrence(occurrence_id: int, database: Session = Depends(get_db)) -> Occurrence:
    db_occurrence = database.query(Occurrence).filter(Occurrence.id == occurrence_id).first()
    if db_occurrence is None:
        raise HTTPException(status_code=404, detail="Occurrence not found")

    multimedias_ids = database.query(Multimedia.id).filter(Multimedia.occurrence_id == db_occurrence.id).all()
    response_data = {
        "occurrence": db_occurrence,
        "multimedias_ids": [x[0] for x in multimedias_ids]}
    return response_data



@router.post("/occurrence/", response_model=None, tags=["Occurrence"])
async def create_occurrence(occurrence_data: OccurrenceCreate, database: Session = Depends(get_db)) -> Occurrence:

    if occurrence_data.dataset :
        related_dataset = database.query(Dataset).filter(Dataset.id == occurrence_data.dataset).first()
        if not related_dataset:
            raise HTTPException(status_code=400, detail="Dataset not found")
    if occurrence_data.event :
        related_event = database.query(Event).filter(Event.id == occurrence_data.event).first()
        if not related_event:
            raise HTTPException(status_code=400, detail="Event not found")
    if occurrence_data.location :
        related_location = database.query(Location).filter(Location.id == occurrence_data.location).first()
        if not related_location:
            raise HTTPException(status_code=400, detail="Location not found")
    if occurrence_data.taxon :
        related_taxon = database.query(Taxon).filter(Taxon.id == occurrence_data.taxon).first()
        if not related_taxon:
            raise HTTPException(status_code=400, detail="Taxon not found")

    db_occurrence = Occurrence(
        associated_sequences=occurrence_data.associated_sequences,        basis_of_record=occurrence_data.basis_of_record.name,        catalog_number=occurrence_data.catalog_number,        collection_id=occurrence_data.collection_id,        dynamic_properties=occurrence_data.dynamic_properties,        identification_qualifier=(occurrence_data.identification_qualifier.name if occurrence_data.identification_qualifier is not None else None),        identification_remarks=occurrence_data.identification_remarks,        identified_by=occurrence_data.identified_by,        identified_by_id=occurrence_data.identified_by_id,        material_sample_id=occurrence_data.material_sample_id,        occurrence_id=occurrence_data.occurrence_id,        occurrence_remarks=occurrence_data.occurrence_remarks,        organism_quantity=occurrence_data.organism_quantity,        organism_quantity_type=occurrence_data.organism_quantity_type,        other_catalog_numbers=occurrence_data.other_catalog_numbers,        preparations=occurrence_data.preparations,        record_number=occurrence_data.record_number,        recorded_by=occurrence_data.recorded_by,        recorded_by_id=occurrence_data.recorded_by_id,        type_status=occurrence_data.type_status,        dataset_id=occurrence_data.dataset,        event_id=occurrence_data.event,        location_id=occurrence_data.location,        taxon_id=occurrence_data.taxon        )

    database.add(db_occurrence)
    database.flush()
    database.refresh(db_occurrence)

    if occurrence_data.multimedias:
        # Validate that all Multimedia IDs exist
        for related_multimedia_id in occurrence_data.multimedias:
            related_multimedia = database.query(Multimedia).filter(Multimedia.id == related_multimedia_id).first()
            if not related_multimedia:
                raise HTTPException(status_code=400, detail=f"Multimedia with id {related_multimedia_id} not found")

        # Update the related entities with the new foreign key
        database.query(Multimedia).filter(Multimedia.id.in_(occurrence_data.multimedias)).update(
            {Multimedia.occurrence_id: db_occurrence.id}, synchronize_session=False
        )
        database.flush()




    multimedias_ids = database.query(Multimedia.id).filter(Multimedia.occurrence_id == db_occurrence.id).all()
    response_data = {
        "occurrence": db_occurrence,
        "multimedias_ids": [x[0] for x in multimedias_ids]    }
    database.commit()
    database.refresh(db_occurrence)
    return response_data


@router.post("/occurrence/bulk/", response_model=None, tags=["Occurrence"])
async def bulk_create_occurrence(items: list[OccurrenceCreate], database: Session = Depends(get_db)) -> dict:
    """Create multiple Occurrence entities at once"""
    if any(getattr(item, field, None) for item in items for field in ['multimedias']):
        raise HTTPException(status_code=422, detail="Bulk creation of Occurrence with relationships is not supported; use POST /occurrence/ to validate and persist its relationships")
    created_items = []
    errors = []

    for idx, item_data in enumerate(items):
        try:
            # Basic validation for each item

            db_occurrence = Occurrence(
                associated_sequences=item_data.associated_sequences,                basis_of_record=item_data.basis_of_record.name,                catalog_number=item_data.catalog_number,                collection_id=item_data.collection_id,                dynamic_properties=item_data.dynamic_properties,                identification_qualifier=(item_data.identification_qualifier.name if item_data.identification_qualifier is not None else None),                identification_remarks=item_data.identification_remarks,                identified_by=item_data.identified_by,                identified_by_id=item_data.identified_by_id,                material_sample_id=item_data.material_sample_id,                occurrence_id=item_data.occurrence_id,                occurrence_remarks=item_data.occurrence_remarks,                organism_quantity=item_data.organism_quantity,                organism_quantity_type=item_data.organism_quantity_type,                other_catalog_numbers=item_data.other_catalog_numbers,                preparations=item_data.preparations,                record_number=item_data.record_number,                recorded_by=item_data.recorded_by,                recorded_by_id=item_data.recorded_by_id,                type_status=item_data.type_status,                dataset_id=item_data.dataset,                event_id=item_data.event,                location_id=item_data.location,                taxon_id=item_data.taxon            )
            database.add(db_occurrence)
            database.flush()  # Get ID without committing
            created_items.append(db_occurrence.id)
        except ValueError as e:
            errors.append({"index": idx, "error": str(e)})
        except IntegrityError as e:
            # The driver's text goes to the log; a failed flush ends the session's work.
            logger.error("Bulk creation of Occurrence failed at item %s: %s", idx, e)
            errors.append({"index": idx, "error": integrity_error_detail(e)})
            break

    if errors:
        database.rollback()
        raise HTTPException(status_code=400, detail={"message": "Bulk creation failed", "errors": errors})

    database.commit()
    return {
        "created_count": len(created_items),
        "created_ids": created_items,
        "message": f"Successfully created {len(created_items)} Occurrence entities"
    }


@router.delete("/occurrence/bulk/", response_model=None, tags=["Occurrence"])
async def bulk_delete_occurrence(ids: list[int], database: Session = Depends(get_db)) -> dict:
    """Delete multiple Occurrence entities at once"""
    # Aggregate deletion must account for every related lower bound. Until it
    # shares that validation, use the guarded individual delete endpoint.
    if ids:
        raise HTTPException(status_code=409, detail="Bulk deletion of Occurrence can violate required relationships and is not supported; use the individual DELETE /occurrence/ endpoint")
    deleted_count = 0
    not_found = []

    for item_id in ids:
        db_occurrence = database.query(Occurrence).filter(Occurrence.id == item_id).first()
        if db_occurrence:
            conflict = occurrence_delete_conflict(db_occurrence)
            if conflict:
                raise HTTPException(status_code=409, detail="Cannot delete Occurrence " + str(item_id) + ": " + conflict)
            database.delete(db_occurrence)
            deleted_count += 1
        else:
            not_found.append(item_id)

    database.commit()

    return {
        "deleted_count": deleted_count,
        "not_found": not_found,
        "message": f"Successfully deleted {deleted_count} Occurrence entities"
    }

@router.put("/occurrence/{occurrence_id}/", response_model=None, tags=["Occurrence"])
async def update_occurrence(occurrence_id: int, occurrence_data: OccurrenceCreate, database: Session = Depends(get_db)) -> Occurrence:
    db_occurrence = database.query(Occurrence).filter(Occurrence.id == occurrence_id).first()
    if db_occurrence is None:
        raise HTTPException(status_code=404, detail="Occurrence not found")

    setattr(db_occurrence, 'associated_sequences', occurrence_data.associated_sequences)
    setattr(db_occurrence, 'basis_of_record', occurrence_data.basis_of_record.name)
    setattr(db_occurrence, 'catalog_number', occurrence_data.catalog_number)
    setattr(db_occurrence, 'collection_id', occurrence_data.collection_id)
    setattr(db_occurrence, 'dynamic_properties', occurrence_data.dynamic_properties)
    setattr(db_occurrence, 'identification_qualifier', (occurrence_data.identification_qualifier.name if occurrence_data.identification_qualifier is not None else None))
    setattr(db_occurrence, 'identification_remarks', occurrence_data.identification_remarks)
    setattr(db_occurrence, 'identified_by', occurrence_data.identified_by)
    setattr(db_occurrence, 'identified_by_id', occurrence_data.identified_by_id)
    setattr(db_occurrence, 'material_sample_id', occurrence_data.material_sample_id)
    setattr(db_occurrence, 'occurrence_id', occurrence_data.occurrence_id)
    setattr(db_occurrence, 'occurrence_remarks', occurrence_data.occurrence_remarks)
    setattr(db_occurrence, 'organism_quantity', occurrence_data.organism_quantity)
    setattr(db_occurrence, 'organism_quantity_type', occurrence_data.organism_quantity_type)
    setattr(db_occurrence, 'other_catalog_numbers', occurrence_data.other_catalog_numbers)
    setattr(db_occurrence, 'preparations', occurrence_data.preparations)
    setattr(db_occurrence, 'record_number', occurrence_data.record_number)
    setattr(db_occurrence, 'recorded_by', occurrence_data.recorded_by)
    setattr(db_occurrence, 'recorded_by_id', occurrence_data.recorded_by_id)
    setattr(db_occurrence, 'type_status', occurrence_data.type_status)
    if occurrence_data.dataset is not None:
        related_dataset = database.query(Dataset).filter(Dataset.id == occurrence_data.dataset).first()
        if not related_dataset:
            raise HTTPException(status_code=400, detail="Dataset not found")
        setattr(db_occurrence, 'dataset_id', occurrence_data.dataset)
    else:
        setattr(db_occurrence, 'dataset_id', None)
    if occurrence_data.event is not None:
        related_event = database.query(Event).filter(Event.id == occurrence_data.event).first()
        if not related_event:
            raise HTTPException(status_code=400, detail="Event not found")
        setattr(db_occurrence, 'event_id', occurrence_data.event)
    else:
        setattr(db_occurrence, 'event_id', None)
    if occurrence_data.location is not None:
        related_location = database.query(Location).filter(Location.id == occurrence_data.location).first()
        if not related_location:
            raise HTTPException(status_code=400, detail="Location not found")
        setattr(db_occurrence, 'location_id', occurrence_data.location)
    else:
        setattr(db_occurrence, 'location_id', None)
    if occurrence_data.taxon is not None:
        related_taxon = database.query(Taxon).filter(Taxon.id == occurrence_data.taxon).first()
        if not related_taxon:
            raise HTTPException(status_code=400, detail="Taxon not found")
        setattr(db_occurrence, 'taxon_id', occurrence_data.taxon)
    else:
        setattr(db_occurrence, 'taxon_id', None)
    if occurrence_data.multimedias is not None:
        requested_multimedias = set(occurrence_data.multimedias)
        current_multimedias = {
            getattr(item, 'id')
            for item in database.query(Multimedia).filter(Multimedia.occurrence_id == db_occurrence.id).all()
        }
        multimedias_to_detach = current_multimedias - requested_multimedias
        if multimedias_to_detach:
            raise HTTPException(status_code=409, detail="Multimedia " + ", ".join(str(item) for item in sorted(multimedias_to_detach)) + " requires a occurrence: reassign it instead of removing it")
        multimedias_to_attach = requested_multimedias - current_multimedias
        for related_multimedia_id in multimedias_to_attach:
            related_multimedia = database.query(Multimedia).filter(Multimedia.id == related_multimedia_id).first()
            if not related_multimedia:
                raise HTTPException(status_code=400, detail="Multimedia with id " + str(related_multimedia_id) + " not found")
        if multimedias_to_attach:
            database.query(Multimedia).filter(Multimedia.id.in_(multimedias_to_attach)).update(
                {Multimedia.occurrence_id: db_occurrence.id}, synchronize_session=False
            )
    database.commit()
    database.refresh(db_occurrence)

    multimedias_ids = database.query(Multimedia.id).filter(Multimedia.occurrence_id == db_occurrence.id).all()
    response_data = {
        "occurrence": db_occurrence,
        "multimedias_ids": [x[0] for x in multimedias_ids]    }
    return response_data


def occurrence_delete_conflict(db_occurrence, deleting=None, wholes=()):
    """Why this Occurrence cannot be deleted (None when it can): a related record
    would be left without a link it requires. Covers the parts deleted with it;
    ``deleting`` holds every record of the delete, since none of them can block it,
    and ``wholes`` the records on the way down to this part."""
    if deleting is None:
        state = sa_inspect(db_occurrence)
        deleting = [db_occurrence] + [item[0] for item in state.mapper.cascade_iterator("delete", state)]
    related_multimedias = db_occurrence.multimedias
    for related in (list(related_multimedias) if isinstance(related_multimedias, list) else [item for item in [related_multimedias] if item is not None]):
        remaining = 0
        if related not in deleting and remaining < 1:
            return "Multimedia " + str(getattr(related, 'id')) + " requires at least 1 occurrence"
    return None


@router.delete("/occurrence/{occurrence_id}/", response_model=None, tags=["Occurrence"])
async def delete_occurrence(occurrence_id: int, database: Session = Depends(get_db)):
    db_occurrence = database.query(Occurrence).filter(Occurrence.id == occurrence_id).first()
    if db_occurrence is None:
        raise HTTPException(status_code=404, detail="Occurrence not found")
    conflict = occurrence_delete_conflict(db_occurrence)
    if conflict:
        raise HTTPException(status_code=409, detail="Cannot delete Occurrence " + str(occurrence_id) + ": " + conflict)
    # Snapshot the columns before deleting: cascading the association-class
    # links loads relationship collections whose back-references would make
    # the JSON encoder recurse endlessly on the live object.
    deleted_occurrence = {
        attr.key: getattr(db_occurrence, attr.key)
        for attr in db_occurrence.__mapper__.column_attrs
    }
    database.delete(db_occurrence)
    database.commit()
    return deleted_occurrence


@router.get("/occurrence/{occurrence_id}/multimedias/", response_model=None, tags=["Occurrence Relationships"])
async def get_multimedias_of_occurrence(occurrence_id: int, database: Session = Depends(get_db)):
    """Get all Multimedia entities related to this Occurrence through multimedias"""
    db_occurrence = database.query(Occurrence).filter(Occurrence.id == occurrence_id).first()
    if db_occurrence is None:
        raise HTTPException(status_code=404, detail="Occurrence not found")

    multimedias_list = database.query(Multimedia).filter(Multimedia.occurrence_id == occurrence_id).all()

    return {
        "occurrence_id": occurrence_id,
        "multimedias_count": len(multimedias_list),
        "multimedias": multimedias_list
    }


