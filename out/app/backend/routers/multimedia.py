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


@router.get("/multimedia/", response_model=None, tags=["Multimedia"])
def get_all_multimedia(detailed: bool = False, database: Session = Depends(get_db)) -> list:
    # Use detailed=true to get entities with eagerly loaded relationships (for tables with lookup columns)
    if detailed:
        # Eagerly load all relationships to avoid N+1 queries
        query = database.query(Multimedia)
        query = query.options(joinedload(Multimedia.occurrence))
        multimedia_list = query.all()

        # Serialize with relationships included
        result = []
        for db_multimedia in multimedia_list:
            item_dict = db_multimedia.__dict__.copy()
            item_dict.pop('_sa_instance_state', None)

            # Add many-to-one relationships (foreign keys for lookup columns)
            if db_multimedia.occurrence:
                related_obj = db_multimedia.occurrence
                related_dict = related_obj.__dict__.copy()
                related_dict.pop('_sa_instance_state', None)
                item_dict['occurrence'] = related_dict
            else:
                item_dict['occurrence'] = None


            result.append(item_dict)
        return result
    else:
        # Default: return flat entities (faster for charts/widgets without lookup columns)
        return database.query(Multimedia).all()


@router.get("/multimedia/count/", response_model=None, tags=["Multimedia"])
def get_count_multimedia(database: Session = Depends(get_db)) -> dict:
    """Get the total count of Multimedia entities"""
    count = database.query(Multimedia).count()
    return {"count": count}


@router.get("/multimedia/paginated/", response_model=None, tags=["Multimedia"])
def get_paginated_multimedia(skip: int = 0, limit: int = 100, detailed: bool = False, database: Session = Depends(get_db)) -> dict:
    """Get paginated list of Multimedia entities"""
    total = database.query(Multimedia).count()
    multimedia_list = database.query(Multimedia).offset(skip).limit(limit).all()
    return {
        "total": total,
        "skip": skip,
        "limit": limit,
        "data": multimedia_list
    }
@router.get("/multimedia/search/", response_model=None, tags=["Multimedia"])
def search_multimedia(
    creator: str = None,
    identifier: str = None,
    multimedia_license: str = None,
    multimedia_type: str = None,
    publisher: str = None,
    references: str = None,
    rights_holder: str = None,
    title: str = None,
    database: Session = Depends(get_db)
) -> list:
    """Search Multimedia entities by attributes"""
    query = database.query(Multimedia)

    if creator is not None:
        query = query.filter(Multimedia.creator.ilike(f"%{creator}%"))
    if identifier is not None:
        query = query.filter(Multimedia.identifier.ilike(f"%{identifier}%"))
    if multimedia_license is not None:
        query = query.filter(Multimedia.multimedia_license.ilike(f"%{multimedia_license}%"))
    if multimedia_type is not None:
        query = query.filter(Multimedia.multimedia_type.ilike(f"%{multimedia_type}%"))
    if publisher is not None:
        query = query.filter(Multimedia.publisher.ilike(f"%{publisher}%"))
    if references is not None:
        query = query.filter(Multimedia.references.ilike(f"%{references}%"))
    if rights_holder is not None:
        query = query.filter(Multimedia.rights_holder.ilike(f"%{rights_holder}%"))
    if title is not None:
        query = query.filter(Multimedia.title.ilike(f"%{title}%"))

    results = query.all()
    return results


@router.get("/multimedia/{multimedia_id}/", response_model=None, tags=["Multimedia"])
async def get_multimedia(multimedia_id: int, database: Session = Depends(get_db)) -> Multimedia:
    db_multimedia = database.query(Multimedia).filter(Multimedia.id == multimedia_id).first()
    if db_multimedia is None:
        raise HTTPException(status_code=404, detail="Multimedia not found")

    response_data = {
        "multimedia": db_multimedia,
}
    return response_data



@router.post("/multimedia/", response_model=None, tags=["Multimedia"])
async def create_multimedia(multimedia_data: MultimediaCreate, database: Session = Depends(get_db)) -> Multimedia:

    if multimedia_data.occurrence is not None:
        related_occurrence = database.query(Occurrence).filter(Occurrence.id == multimedia_data.occurrence).first()
        if not related_occurrence:
            raise HTTPException(status_code=400, detail="Occurrence not found")
    else:
        raise HTTPException(status_code=400, detail="Occurrence ID is required")

    db_multimedia = Multimedia(
        creator=multimedia_data.creator,        identifier=multimedia_data.identifier,        multimedia_format=multimedia_data.multimedia_format.name,        multimedia_license=multimedia_data.multimedia_license,        multimedia_type=multimedia_data.multimedia_type,        publisher=multimedia_data.publisher,        references=multimedia_data.references,        rights_holder=multimedia_data.rights_holder,        title=multimedia_data.title,        occurrence_id=multimedia_data.occurrence        )

    database.add(db_multimedia)
    database.flush()
    database.refresh(db_multimedia)





    database.commit()
    database.refresh(db_multimedia)
    return db_multimedia


@router.post("/multimedia/bulk/", response_model=None, tags=["Multimedia"])
async def bulk_create_multimedia(items: list[MultimediaCreate], database: Session = Depends(get_db)) -> dict:
    """Create multiple Multimedia entities at once"""
    created_items = []
    errors = []

    for idx, item_data in enumerate(items):
        try:
            # Basic validation for each item
            if not item_data.occurrence:
                raise ValueError("Occurrence ID is required")

            db_multimedia = Multimedia(
                creator=item_data.creator,                identifier=item_data.identifier,                multimedia_format=item_data.multimedia_format.name,                multimedia_license=item_data.multimedia_license,                multimedia_type=item_data.multimedia_type,                publisher=item_data.publisher,                references=item_data.references,                rights_holder=item_data.rights_holder,                title=item_data.title,                occurrence_id=item_data.occurrence            )
            database.add(db_multimedia)
            database.flush()  # Get ID without committing
            created_items.append(db_multimedia.id)
        except ValueError as e:
            errors.append({"index": idx, "error": str(e)})
        except IntegrityError as e:
            # The driver's text goes to the log; a failed flush ends the session's work.
            logger.error("Bulk creation of Multimedia failed at item %s: %s", idx, e)
            errors.append({"index": idx, "error": integrity_error_detail(e)})
            break

    if errors:
        database.rollback()
        raise HTTPException(status_code=400, detail={"message": "Bulk creation failed", "errors": errors})

    database.commit()
    return {
        "created_count": len(created_items),
        "created_ids": created_items,
        "message": f"Successfully created {len(created_items)} Multimedia entities"
    }


@router.delete("/multimedia/bulk/", response_model=None, tags=["Multimedia"])
async def bulk_delete_multimedia(ids: list[int], database: Session = Depends(get_db)) -> dict:
    """Delete multiple Multimedia entities at once"""
    deleted_count = 0
    not_found = []

    for item_id in ids:
        db_multimedia = database.query(Multimedia).filter(Multimedia.id == item_id).first()
        if db_multimedia:
            conflict = multimedia_delete_conflict(db_multimedia)
            if conflict:
                raise HTTPException(status_code=409, detail="Cannot delete Multimedia " + str(item_id) + ": " + conflict)
            database.delete(db_multimedia)
            deleted_count += 1
        else:
            not_found.append(item_id)

    database.commit()

    return {
        "deleted_count": deleted_count,
        "not_found": not_found,
        "message": f"Successfully deleted {deleted_count} Multimedia entities"
    }

@router.put("/multimedia/{multimedia_id}/", response_model=None, tags=["Multimedia"])
async def update_multimedia(multimedia_id: int, multimedia_data: MultimediaCreate, database: Session = Depends(get_db)) -> Multimedia:
    db_multimedia = database.query(Multimedia).filter(Multimedia.id == multimedia_id).first()
    if db_multimedia is None:
        raise HTTPException(status_code=404, detail="Multimedia not found")

    setattr(db_multimedia, 'creator', multimedia_data.creator)
    setattr(db_multimedia, 'identifier', multimedia_data.identifier)
    setattr(db_multimedia, 'multimedia_format', multimedia_data.multimedia_format.name)
    setattr(db_multimedia, 'multimedia_license', multimedia_data.multimedia_license)
    setattr(db_multimedia, 'multimedia_type', multimedia_data.multimedia_type)
    setattr(db_multimedia, 'publisher', multimedia_data.publisher)
    setattr(db_multimedia, 'references', multimedia_data.references)
    setattr(db_multimedia, 'rights_holder', multimedia_data.rights_holder)
    setattr(db_multimedia, 'title', multimedia_data.title)
    if multimedia_data.occurrence is not None:
        related_occurrence = database.query(Occurrence).filter(Occurrence.id == multimedia_data.occurrence).first()
        if not related_occurrence:
            raise HTTPException(status_code=400, detail="Occurrence not found")
        setattr(db_multimedia, 'occurrence_id', multimedia_data.occurrence)
    database.commit()
    database.refresh(db_multimedia)

    return db_multimedia


def multimedia_delete_conflict(db_multimedia, deleting=None, wholes=()):
    """Why this Multimedia cannot be deleted (None when it can): a related record
    would be left without a link it requires. Covers the parts deleted with it;
    ``deleting`` holds every record of the delete, since none of them can block it,
    and ``wholes`` the records on the way down to this part."""
    if deleting is None:
        state = sa_inspect(db_multimedia)
        deleting = [db_multimedia] + [item[0] for item in state.mapper.cascade_iterator("delete", state)]
    return None


@router.delete("/multimedia/{multimedia_id}/", response_model=None, tags=["Multimedia"])
async def delete_multimedia(multimedia_id: int, database: Session = Depends(get_db)):
    db_multimedia = database.query(Multimedia).filter(Multimedia.id == multimedia_id).first()
    if db_multimedia is None:
        raise HTTPException(status_code=404, detail="Multimedia not found")
    conflict = multimedia_delete_conflict(db_multimedia)
    if conflict:
        raise HTTPException(status_code=409, detail="Cannot delete Multimedia " + str(multimedia_id) + ": " + conflict)
    # Snapshot the columns before deleting: cascading the association-class
    # links loads relationship collections whose back-references would make
    # the JSON encoder recurse endlessly on the live object.
    deleted_multimedia = {
        attr.key: getattr(db_multimedia, attr.key)
        for attr in db_multimedia.__mapper__.column_attrs
    }
    database.delete(db_multimedia)
    database.commit()
    return deleted_multimedia



