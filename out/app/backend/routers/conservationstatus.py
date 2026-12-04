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


@router.get("/conservationstatus/", response_model=None, tags=["ConservationStatus"])
def get_all_conservationstatus(detailed: bool = False, database: Session = Depends(get_db)) -> list:
    # Use detailed=true to get entities with eagerly loaded relationships (for tables with lookup columns)
    if detailed:
        # Eagerly load all relationships to avoid N+1 queries
        query = database.query(ConservationStatus)
        conservationstatus_list = query.all()

        # Serialize with relationships included
        result = []
        for db_conservationstatus in conservationstatus_list:
            item_dict = db_conservationstatus.__dict__.copy()
            item_dict.pop('_sa_instance_state', None)

            # Add many-to-one relationships (foreign keys for lookup columns)

            # Add many-to-many and one-to-many relationship objects (full details)
            related_taxon_list = database.query(Taxon).join(taxon_conservationstatus, Taxon.id == taxon_conservationstatus.c["taxa"]).filter(taxon_conservationstatus.c["conservation_statuses"] == db_conservationstatus.id).all()
            item_dict['taxa'] = []
            for related_taxon_obj in related_taxon_list:
                related_taxon_dict = related_taxon_obj.__dict__.copy()
                related_taxon_dict.pop('_sa_instance_state', None)
                item_dict['taxa'].append(related_taxon_dict)

            result.append(item_dict)
        return result
    else:
        # Default: return flat entities (faster for charts/widgets without lookup columns)
        return database.query(ConservationStatus).all()


@router.get("/conservationstatus/count/", response_model=None, tags=["ConservationStatus"])
def get_count_conservationstatus(database: Session = Depends(get_db)) -> dict:
    """Get the total count of ConservationStatus entities"""
    count = database.query(ConservationStatus).count()
    return {"count": count}


@router.get("/conservationstatus/paginated/", response_model=None, tags=["ConservationStatus"])
def get_paginated_conservationstatus(skip: int = 0, limit: int = 100, detailed: bool = False, database: Session = Depends(get_db)) -> dict:
    """Get paginated list of ConservationStatus entities"""
    total = database.query(ConservationStatus).count()
    conservationstatus_list = database.query(ConservationStatus).offset(skip).limit(limit).all()
    # By default, return flat entities (for charts/widgets)
    # Use detailed=true to get entities with relationships
    if not detailed:
        return {
            "total": total,
            "skip": skip,
            "limit": limit,
            "data": conservationstatus_list
        }

    result = []
    for db_conservationstatus in conservationstatus_list:
        related_taxon_ids = database.query(taxon_conservationstatus.c["taxa"]).filter(taxon_conservationstatus.c["conservation_statuses"] == db_conservationstatus.id).all()
        item_data = {
            "conservationstatus": db_conservationstatus,
            "taxon_ids": [x[0] for x in related_taxon_ids],
        }
        result.append(item_data)
    return {
        "total": total,
        "skip": skip,
        "limit": limit,
        "data": result
    }
@router.get("/conservationstatus/search/", response_model=None, tags=["ConservationStatus"])
def search_conservationstatus(
    label: str = None,
    database: Session = Depends(get_db)
) -> list:
    """Search ConservationStatus entities by attributes"""
    query = database.query(ConservationStatus)

    if label is not None:
        query = query.filter(ConservationStatus.label.ilike(f"%{label}%"))

    results = query.all()
    return results


@router.get("/conservationstatus/{conservationstatus_id}/", response_model=None, tags=["ConservationStatus"])
async def get_conservationstatus(conservationstatus_id: int, database: Session = Depends(get_db)) -> ConservationStatus:
    db_conservationstatus = database.query(ConservationStatus).filter(ConservationStatus.id == conservationstatus_id).first()
    if db_conservationstatus is None:
        raise HTTPException(status_code=404, detail="ConservationStatus not found")

    related_taxon_ids = database.query(taxon_conservationstatus.c["taxa"]).filter(taxon_conservationstatus.c["conservation_statuses"] == db_conservationstatus.id).all()
    response_data = {
        "conservationstatus": db_conservationstatus,
        "taxon_ids": [x[0] for x in related_taxon_ids],
}
    return response_data



@router.post("/conservationstatus/", response_model=None, tags=["ConservationStatus"])
async def create_conservationstatus(conservationstatus_data: ConservationStatusCreate, database: Session = Depends(get_db)) -> ConservationStatus:

    if conservationstatus_data.taxa:
        for id in conservationstatus_data.taxa:
            # Entity already validated before creation
            related_taxon = database.query(Taxon).filter(Taxon.id == id).first()
            if not related_taxon:
                raise HTTPException(status_code=404, detail=f"Taxon with ID {id} not found")

    db_conservationstatus = ConservationStatus(
        category=(conservationstatus_data.category.name if conservationstatus_data.category is not None else None),        label=conservationstatus_data.label,        scheme=conservationstatus_data.scheme.name        )

    database.add(db_conservationstatus)
    database.flush()
    database.refresh(db_conservationstatus)



    if conservationstatus_data.taxa:
        for id in conservationstatus_data.taxa:
            # Entity already validated before creation
            related_taxon = database.query(Taxon).filter(Taxon.id == id).first()
            # Create the association
            association = taxon_conservationstatus.insert().values(conservation_statuses=db_conservationstatus.id, taxa=related_taxon.id)
            database.execute(association)
            database.flush()


    related_taxon_ids = database.query(taxon_conservationstatus.c["taxa"]).filter(taxon_conservationstatus.c["conservation_statuses"] == db_conservationstatus.id).all()
    response_data = {
        "conservationstatus": db_conservationstatus,
        "taxon_ids": [x[0] for x in related_taxon_ids],
    }
    database.commit()
    database.refresh(db_conservationstatus)
    return response_data


@router.post("/conservationstatus/bulk/", response_model=None, tags=["ConservationStatus"])
async def bulk_create_conservationstatus(items: list[ConservationStatusCreate], database: Session = Depends(get_db)) -> dict:
    """Create multiple ConservationStatus entities at once"""
    if any(getattr(item, field, None) for item in items for field in ['taxa']):
        raise HTTPException(status_code=422, detail="Bulk creation of ConservationStatus with relationships is not supported; use POST /conservationstatus/ to validate and persist its relationships")
    created_items = []
    errors = []

    for idx, item_data in enumerate(items):
        try:
            # Basic validation for each item

            db_conservationstatus = ConservationStatus(
                category=(item_data.category.name if item_data.category is not None else None),                label=item_data.label,                scheme=item_data.scheme.name            )
            database.add(db_conservationstatus)
            database.flush()  # Get ID without committing
            created_items.append(db_conservationstatus.id)
        except ValueError as e:
            errors.append({"index": idx, "error": str(e)})
        except IntegrityError as e:
            # The driver's text goes to the log; a failed flush ends the session's work.
            logger.error("Bulk creation of ConservationStatus failed at item %s: %s", idx, e)
            errors.append({"index": idx, "error": integrity_error_detail(e)})
            break

    if errors:
        database.rollback()
        raise HTTPException(status_code=400, detail={"message": "Bulk creation failed", "errors": errors})

    database.commit()
    return {
        "created_count": len(created_items),
        "created_ids": created_items,
        "message": f"Successfully created {len(created_items)} ConservationStatus entities"
    }


@router.delete("/conservationstatus/bulk/", response_model=None, tags=["ConservationStatus"])
async def bulk_delete_conservationstatus(ids: list[int], database: Session = Depends(get_db)) -> dict:
    """Delete multiple ConservationStatus entities at once"""
    deleted_count = 0
    not_found = []

    for item_id in ids:
        db_conservationstatus = database.query(ConservationStatus).filter(ConservationStatus.id == item_id).first()
        if db_conservationstatus:
            conflict = conservationstatus_delete_conflict(db_conservationstatus)
            if conflict:
                raise HTTPException(status_code=409, detail="Cannot delete ConservationStatus " + str(item_id) + ": " + conflict)
            database.delete(db_conservationstatus)
            deleted_count += 1
        else:
            not_found.append(item_id)

    database.commit()

    return {
        "deleted_count": deleted_count,
        "not_found": not_found,
        "message": f"Successfully deleted {deleted_count} ConservationStatus entities"
    }

@router.put("/conservationstatus/{conservationstatus_id}/", response_model=None, tags=["ConservationStatus"])
async def update_conservationstatus(conservationstatus_id: int, conservationstatus_data: ConservationStatusCreate, database: Session = Depends(get_db)) -> ConservationStatus:
    db_conservationstatus = database.query(ConservationStatus).filter(ConservationStatus.id == conservationstatus_id).first()
    if db_conservationstatus is None:
        raise HTTPException(status_code=404, detail="ConservationStatus not found")

    setattr(db_conservationstatus, 'category', (conservationstatus_data.category.name if conservationstatus_data.category is not None else None))
    setattr(db_conservationstatus, 'label', conservationstatus_data.label)
    setattr(db_conservationstatus, 'scheme', conservationstatus_data.scheme.name)
    if conservationstatus_data.taxa is not None:
        existing_related_taxon_ids = [assoc._mapping["taxa"] for assoc in database.execute(
            taxon_conservationstatus.select().where(taxon_conservationstatus.c["conservation_statuses"] == db_conservationstatus.id))]

        related_taxons_to_remove = set(existing_related_taxon_ids) - set(conservationstatus_data.taxa)
        for related_taxon_id in related_taxons_to_remove:
            association = taxon_conservationstatus.delete().where(
                (taxon_conservationstatus.c["conservation_statuses"] == db_conservationstatus.id) & (taxon_conservationstatus.c["taxa"] == related_taxon_id))
            database.execute(association)

        new_related_taxon_ids = set(conservationstatus_data.taxa) - set(existing_related_taxon_ids)
        for related_taxon_id in new_related_taxon_ids:
            related_taxon = database.query(Taxon).filter(Taxon.id == related_taxon_id).first()
            if related_taxon is None:
                raise HTTPException(status_code=404, detail="Taxon with ID " + str(related_taxon_id) + " not found")
            association = taxon_conservationstatus.insert().values(taxa=related_taxon.id, conservation_statuses=db_conservationstatus.id)
            database.execute(association)
    database.commit()
    database.refresh(db_conservationstatus)

    related_taxon_ids = database.query(taxon_conservationstatus.c["taxa"]).filter(taxon_conservationstatus.c["conservation_statuses"] == db_conservationstatus.id).all()
    response_data = {
        "conservationstatus": db_conservationstatus,
        "taxon_ids": [x[0] for x in related_taxon_ids],
    }
    return response_data


def conservationstatus_delete_conflict(db_conservationstatus, deleting=None, wholes=()):
    """Why this ConservationStatus cannot be deleted (None when it can): a related record
    would be left without a link it requires. Covers the parts deleted with it;
    ``deleting`` holds every record of the delete, since none of them can block it,
    and ``wholes`` the records on the way down to this part."""
    if deleting is None:
        state = sa_inspect(db_conservationstatus)
        deleting = [db_conservationstatus] + [item[0] for item in state.mapper.cascade_iterator("delete", state)]
    return None


@router.delete("/conservationstatus/{conservationstatus_id}/", response_model=None, tags=["ConservationStatus"])
async def delete_conservationstatus(conservationstatus_id: int, database: Session = Depends(get_db)):
    db_conservationstatus = database.query(ConservationStatus).filter(ConservationStatus.id == conservationstatus_id).first()
    if db_conservationstatus is None:
        raise HTTPException(status_code=404, detail="ConservationStatus not found")
    conflict = conservationstatus_delete_conflict(db_conservationstatus)
    if conflict:
        raise HTTPException(status_code=409, detail="Cannot delete ConservationStatus " + str(conservationstatus_id) + ": " + conflict)
    # Snapshot the columns before deleting: cascading the association-class
    # links loads relationship collections whose back-references would make
    # the JSON encoder recurse endlessly on the live object.
    deleted_conservationstatus = {
        attr.key: getattr(db_conservationstatus, attr.key)
        for attr in db_conservationstatus.__mapper__.column_attrs
    }
    database.delete(db_conservationstatus)
    database.commit()
    return deleted_conservationstatus

@router.post("/conservationstatus/{conservationstatus_id}/taxa/{taxon_id}/", response_model=None, tags=["ConservationStatus Relationships"])
async def add_taxa_to_conservationstatus(conservationstatus_id: int, taxon_id: int, database: Session = Depends(get_db)):
    """Add a Taxon to this ConservationStatus's taxa relationship"""
    db_conservationstatus = database.query(ConservationStatus).filter(ConservationStatus.id == conservationstatus_id).first()
    if db_conservationstatus is None:
        raise HTTPException(status_code=404, detail="ConservationStatus not found")

    related_taxon = database.query(Taxon).filter(Taxon.id == taxon_id).first()
    if related_taxon is None:
        raise HTTPException(status_code=404, detail="Taxon not found")

    # Check if relationship already exists
    existing = database.query(taxon_conservationstatus).filter(
        (taxon_conservationstatus.c["conservation_statuses"] == conservationstatus_id) &
        (taxon_conservationstatus.c["taxa"] == taxon_id)
    ).first()

    if existing:
        raise HTTPException(status_code=400, detail="Relationship already exists")

    # Create the association
    association = taxon_conservationstatus.insert().values(conservation_statuses=conservationstatus_id, taxa=taxon_id)
    database.execute(association)
    database.commit()

    return {"message": "Taxon added to taxa successfully"}


@router.delete("/conservationstatus/{conservationstatus_id}/taxa/{taxon_id}/", response_model=None, tags=["ConservationStatus Relationships"])
async def remove_taxa_from_conservationstatus(conservationstatus_id: int, taxon_id: int, database: Session = Depends(get_db)):
    """Remove a Taxon from this ConservationStatus's taxa relationship"""
    db_conservationstatus = database.query(ConservationStatus).filter(ConservationStatus.id == conservationstatus_id).first()
    if db_conservationstatus is None:
        raise HTTPException(status_code=404, detail="ConservationStatus not found")

    # Check if relationship exists
    existing = database.query(taxon_conservationstatus).filter(
        (taxon_conservationstatus.c["conservation_statuses"] == conservationstatus_id) &
        (taxon_conservationstatus.c["taxa"] == taxon_id)
    ).first()

    if not existing:
        raise HTTPException(status_code=404, detail="Relationship not found")


    # Delete the association
    association = taxon_conservationstatus.delete().where(
        (taxon_conservationstatus.c["conservation_statuses"] == conservationstatus_id) &
        (taxon_conservationstatus.c["taxa"] == taxon_id)
    )
    database.execute(association)
    database.commit()

    return {"message": "Taxon removed from taxa successfully"}


@router.get("/conservationstatus/{conservationstatus_id}/taxa/", response_model=None, tags=["ConservationStatus Relationships"])
async def get_taxa_of_conservationstatus(conservationstatus_id: int, database: Session = Depends(get_db)):
    """Get all Taxon entities related to this ConservationStatus through taxa"""
    db_conservationstatus = database.query(ConservationStatus).filter(ConservationStatus.id == conservationstatus_id).first()
    if db_conservationstatus is None:
        raise HTTPException(status_code=404, detail="ConservationStatus not found")

    related_taxon_ids = database.query(taxon_conservationstatus.c["taxa"]).filter(taxon_conservationstatus.c["conservation_statuses"] == conservationstatus_id).all()
    related_taxon_list = database.query(Taxon).filter(Taxon.id.in_([id[0] for id in related_taxon_ids])).all()

    return {
        "conservationstatus_id": conservationstatus_id,
        "taxa_count": len(related_taxon_list),
        "taxa": related_taxon_list
    }



