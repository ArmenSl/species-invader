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


@router.get("/dataset/", response_model=None, tags=["Dataset"])
def get_all_dataset(detailed: bool = False, database: Session = Depends(get_db)) -> list:
    # Use detailed=true to get entities with eagerly loaded relationships (for tables with lookup columns)
    if detailed:
        # Eagerly load all relationships to avoid N+1 queries
        query = database.query(Dataset)
        dataset_list = query.all()

        # Serialize with relationships included
        result = []
        for db_dataset in dataset_list:
            item_dict = db_dataset.__dict__.copy()
            item_dict.pop('_sa_instance_state', None)

            # Add many-to-one relationships (foreign keys for lookup columns)

            # Add many-to-many and one-to-many relationship objects (full details)
            related_occurrence_list = database.query(Occurrence).filter(Occurrence.dataset_id == db_dataset.id).all()
            item_dict['occurrences'] = []
            for related_occurrence_obj in related_occurrence_list:
                related_occurrence_dict = related_occurrence_obj.__dict__.copy()
                related_occurrence_dict.pop('_sa_instance_state', None)
                item_dict['occurrences'].append(related_occurrence_dict)

            result.append(item_dict)
        return result
    else:
        # Default: return flat entities (faster for charts/widgets without lookup columns)
        return database.query(Dataset).all()


@router.get("/dataset/count/", response_model=None, tags=["Dataset"])
def get_count_dataset(database: Session = Depends(get_db)) -> dict:
    """Get the total count of Dataset entities"""
    count = database.query(Dataset).count()
    return {"count": count}


@router.get("/dataset/paginated/", response_model=None, tags=["Dataset"])
def get_paginated_dataset(skip: int = 0, limit: int = 100, detailed: bool = False, database: Session = Depends(get_db)) -> dict:
    """Get paginated list of Dataset entities"""
    total = database.query(Dataset).count()
    dataset_list = database.query(Dataset).offset(skip).limit(limit).all()
    # By default, return flat entities (for charts/widgets)
    # Use detailed=true to get entities with relationships
    if not detailed:
        return {
            "total": total,
            "skip": skip,
            "limit": limit,
            "data": dataset_list
        }

    result = []
    for db_dataset in dataset_list:
        occurrences_ids = database.query(Occurrence.id).filter(Occurrence.dataset_id == db_dataset.id).all()
        item_data = {
            "dataset": db_dataset,
            "occurrences_ids": [x[0] for x in occurrences_ids]        }
        result.append(item_data)
    return {
        "total": total,
        "skip": skip,
        "limit": limit,
        "data": result
    }
@router.get("/dataset/search/", response_model=None, tags=["Dataset"])
def search_dataset(
    dataset_id: str = None,
    dataset_name: str = None,
    database: Session = Depends(get_db)
) -> list:
    """Search Dataset entities by attributes"""
    query = database.query(Dataset)

    if dataset_id is not None:
        query = query.filter(Dataset.dataset_id.ilike(f"%{dataset_id}%"))
    if dataset_name is not None:
        query = query.filter(Dataset.dataset_name.ilike(f"%{dataset_name}%"))

    results = query.all()
    return results


@router.get("/dataset/{dataset_id}/", response_model=None, tags=["Dataset"])
async def get_dataset(dataset_id: int, database: Session = Depends(get_db)) -> Dataset:
    db_dataset = database.query(Dataset).filter(Dataset.id == dataset_id).first()
    if db_dataset is None:
        raise HTTPException(status_code=404, detail="Dataset not found")

    occurrences_ids = database.query(Occurrence.id).filter(Occurrence.dataset_id == db_dataset.id).all()
    response_data = {
        "dataset": db_dataset,
        "occurrences_ids": [x[0] for x in occurrences_ids]}
    return response_data



@router.post("/dataset/", response_model=None, tags=["Dataset"])
async def create_dataset(dataset_data: DatasetCreate, database: Session = Depends(get_db)) -> Dataset:


    db_dataset = Dataset(
        dataset_id=dataset_data.dataset_id,        dataset_name=dataset_data.dataset_name        )

    database.add(db_dataset)
    database.flush()
    database.refresh(db_dataset)

    if dataset_data.occurrences:
        # Validate that all Occurrence IDs exist
        for related_occurrence_id in dataset_data.occurrences:
            related_occurrence = database.query(Occurrence).filter(Occurrence.id == related_occurrence_id).first()
            if not related_occurrence:
                raise HTTPException(status_code=400, detail=f"Occurrence with id {related_occurrence_id} not found")

        # Update the related entities with the new foreign key
        database.query(Occurrence).filter(Occurrence.id.in_(dataset_data.occurrences)).update(
            {Occurrence.dataset_id: db_dataset.id}, synchronize_session=False
        )
        database.flush()




    occurrences_ids = database.query(Occurrence.id).filter(Occurrence.dataset_id == db_dataset.id).all()
    response_data = {
        "dataset": db_dataset,
        "occurrences_ids": [x[0] for x in occurrences_ids]    }
    database.commit()
    database.refresh(db_dataset)
    return response_data


@router.post("/dataset/bulk/", response_model=None, tags=["Dataset"])
async def bulk_create_dataset(items: list[DatasetCreate], database: Session = Depends(get_db)) -> dict:
    """Create multiple Dataset entities at once"""
    if any(getattr(item, field, None) for item in items for field in ['occurrences']):
        raise HTTPException(status_code=422, detail="Bulk creation of Dataset with relationships is not supported; use POST /dataset/ to validate and persist its relationships")
    created_items = []
    errors = []

    for idx, item_data in enumerate(items):
        try:
            # Basic validation for each item

            db_dataset = Dataset(
                dataset_id=item_data.dataset_id,                dataset_name=item_data.dataset_name            )
            database.add(db_dataset)
            database.flush()  # Get ID without committing
            created_items.append(db_dataset.id)
        except ValueError as e:
            errors.append({"index": idx, "error": str(e)})
        except IntegrityError as e:
            # The driver's text goes to the log; a failed flush ends the session's work.
            logger.error("Bulk creation of Dataset failed at item %s: %s", idx, e)
            errors.append({"index": idx, "error": integrity_error_detail(e)})
            break

    if errors:
        database.rollback()
        raise HTTPException(status_code=400, detail={"message": "Bulk creation failed", "errors": errors})

    database.commit()
    return {
        "created_count": len(created_items),
        "created_ids": created_items,
        "message": f"Successfully created {len(created_items)} Dataset entities"
    }


@router.delete("/dataset/bulk/", response_model=None, tags=["Dataset"])
async def bulk_delete_dataset(ids: list[int], database: Session = Depends(get_db)) -> dict:
    """Delete multiple Dataset entities at once"""
    deleted_count = 0
    not_found = []

    for item_id in ids:
        db_dataset = database.query(Dataset).filter(Dataset.id == item_id).first()
        if db_dataset:
            conflict = dataset_delete_conflict(db_dataset)
            if conflict:
                raise HTTPException(status_code=409, detail="Cannot delete Dataset " + str(item_id) + ": " + conflict)
            database.delete(db_dataset)
            deleted_count += 1
        else:
            not_found.append(item_id)

    database.commit()

    return {
        "deleted_count": deleted_count,
        "not_found": not_found,
        "message": f"Successfully deleted {deleted_count} Dataset entities"
    }

@router.put("/dataset/{dataset_id}/", response_model=None, tags=["Dataset"])
async def update_dataset(dataset_id: int, dataset_data: DatasetCreate, database: Session = Depends(get_db)) -> Dataset:
    db_dataset = database.query(Dataset).filter(Dataset.id == dataset_id).first()
    if db_dataset is None:
        raise HTTPException(status_code=404, detail="Dataset not found")

    setattr(db_dataset, 'dataset_id', dataset_data.dataset_id)
    setattr(db_dataset, 'dataset_name', dataset_data.dataset_name)
    if dataset_data.occurrences is not None:
        requested_occurrences = set(dataset_data.occurrences)
        current_occurrences = {
            getattr(item, 'id')
            for item in database.query(Occurrence).filter(Occurrence.dataset_id == db_dataset.id).all()
        }
        occurrences_to_detach = current_occurrences - requested_occurrences
        if occurrences_to_detach:
            database.query(Occurrence).filter(Occurrence.id.in_(occurrences_to_detach)).update(
                {Occurrence.dataset_id: None}, synchronize_session=False
            )
        occurrences_to_attach = requested_occurrences - current_occurrences
        for related_occurrence_id in occurrences_to_attach:
            related_occurrence = database.query(Occurrence).filter(Occurrence.id == related_occurrence_id).first()
            if not related_occurrence:
                raise HTTPException(status_code=400, detail="Occurrence with id " + str(related_occurrence_id) + " not found")
        if occurrences_to_attach:
            database.query(Occurrence).filter(Occurrence.id.in_(occurrences_to_attach)).update(
                {Occurrence.dataset_id: db_dataset.id}, synchronize_session=False
            )
    database.commit()
    database.refresh(db_dataset)

    occurrences_ids = database.query(Occurrence.id).filter(Occurrence.dataset_id == db_dataset.id).all()
    response_data = {
        "dataset": db_dataset,
        "occurrences_ids": [x[0] for x in occurrences_ids]    }
    return response_data


def dataset_delete_conflict(db_dataset, deleting=None, wholes=()):
    """Why this Dataset cannot be deleted (None when it can): a related record
    would be left without a link it requires. Covers the parts deleted with it;
    ``deleting`` holds every record of the delete, since none of them can block it,
    and ``wholes`` the records on the way down to this part."""
    if deleting is None:
        state = sa_inspect(db_dataset)
        deleting = [db_dataset] + [item[0] for item in state.mapper.cascade_iterator("delete", state)]
    return None


@router.delete("/dataset/{dataset_id}/", response_model=None, tags=["Dataset"])
async def delete_dataset(dataset_id: int, database: Session = Depends(get_db)):
    db_dataset = database.query(Dataset).filter(Dataset.id == dataset_id).first()
    if db_dataset is None:
        raise HTTPException(status_code=404, detail="Dataset not found")
    conflict = dataset_delete_conflict(db_dataset)
    if conflict:
        raise HTTPException(status_code=409, detail="Cannot delete Dataset " + str(dataset_id) + ": " + conflict)
    # Snapshot the columns before deleting: cascading the association-class
    # links loads relationship collections whose back-references would make
    # the JSON encoder recurse endlessly on the live object.
    deleted_dataset = {
        attr.key: getattr(db_dataset, attr.key)
        for attr in db_dataset.__mapper__.column_attrs
    }
    database.delete(db_dataset)
    database.commit()
    return deleted_dataset


@router.get("/dataset/{dataset_id}/occurrences/", response_model=None, tags=["Dataset Relationships"])
async def get_occurrences_of_dataset(dataset_id: int, database: Session = Depends(get_db)):
    """Get all Occurrence entities related to this Dataset through occurrences"""
    db_dataset = database.query(Dataset).filter(Dataset.id == dataset_id).first()
    if db_dataset is None:
        raise HTTPException(status_code=404, detail="Dataset not found")

    occurrences_list = database.query(Occurrence).filter(Occurrence.dataset_id == dataset_id).all()

    return {
        "dataset_id": dataset_id,
        "occurrences_count": len(occurrences_list),
        "occurrences": occurrences_list
    }


