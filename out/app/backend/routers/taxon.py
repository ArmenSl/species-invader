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


@router.get("/taxon/", response_model=None, tags=["Taxon"])
def get_all_taxon(detailed: bool = False, database: Session = Depends(get_db)) -> list:
    # Use detailed=true to get entities with eagerly loaded relationships (for tables with lookup columns)
    if detailed:
        # Eagerly load all relationships to avoid N+1 queries
        query = database.query(Taxon)
        taxon_list = query.all()

        # Serialize with relationships included
        result = []
        for db_taxon in taxon_list:
            item_dict = db_taxon.__dict__.copy()
            item_dict.pop('_sa_instance_state', None)

            # Add many-to-one relationships (foreign keys for lookup columns)

            # Add many-to-many and one-to-many relationship objects (full details)
            related_conservationstatus_list = database.query(ConservationStatus).join(taxon_conservationstatus, ConservationStatus.id == taxon_conservationstatus.c["conservation_statuses"]).filter(taxon_conservationstatus.c["taxa"] == db_taxon.id).all()
            item_dict['conservation_statuses'] = []
            for related_conservationstatus_obj in related_conservationstatus_list:
                related_conservationstatus_dict = related_conservationstatus_obj.__dict__.copy()
                related_conservationstatus_dict.pop('_sa_instance_state', None)
                item_dict['conservation_statuses'].append(related_conservationstatus_dict)
            related_occurrence_list = database.query(Occurrence).filter(Occurrence.taxon_id == db_taxon.id).all()
            item_dict['occurrences'] = []
            for related_occurrence_obj in related_occurrence_list:
                related_occurrence_dict = related_occurrence_obj.__dict__.copy()
                related_occurrence_dict.pop('_sa_instance_state', None)
                item_dict['occurrences'].append(related_occurrence_dict)

            result.append(item_dict)
        return result
    else:
        # Default: return flat entities (faster for charts/widgets without lookup columns)
        return database.query(Taxon).all()


@router.get("/taxon/count/", response_model=None, tags=["Taxon"])
def get_count_taxon(database: Session = Depends(get_db)) -> dict:
    """Get the total count of Taxon entities"""
    count = database.query(Taxon).count()
    return {"count": count}


@router.get("/taxon/paginated/", response_model=None, tags=["Taxon"])
def get_paginated_taxon(skip: int = 0, limit: int = 100, detailed: bool = False, database: Session = Depends(get_db)) -> dict:
    """Get paginated list of Taxon entities"""
    total = database.query(Taxon).count()
    taxon_list = database.query(Taxon).offset(skip).limit(limit).all()
    # By default, return flat entities (for charts/widgets)
    # Use detailed=true to get entities with relationships
    if not detailed:
        return {
            "total": total,
            "skip": skip,
            "limit": limit,
            "data": taxon_list
        }

    result = []
    for db_taxon in taxon_list:
        related_conservationstatus_ids = database.query(taxon_conservationstatus.c["conservation_statuses"]).filter(taxon_conservationstatus.c["taxa"] == db_taxon.id).all()
        occurrences_ids = database.query(Occurrence.id).filter(Occurrence.taxon_id == db_taxon.id).all()
        item_data = {
            "taxon": db_taxon,
            "conservationstatus_ids": [x[0] for x in related_conservationstatus_ids],
            "occurrences_ids": [x[0] for x in occurrences_ids]        }
        result.append(item_data)
    return {
        "total": total,
        "skip": skip,
        "limit": limit,
        "data": result
    }
@router.get("/taxon/search/", response_model=None, tags=["Taxon"])
def search_taxon(
    phylum: str = None,
    scientific_name: str = None,
    database: Session = Depends(get_db)
) -> list:
    """Search Taxon entities by attributes"""
    query = database.query(Taxon)

    if phylum is not None:
        query = query.filter(Taxon.phylum.ilike(f"%{phylum}%"))
    if scientific_name is not None:
        query = query.filter(Taxon.scientific_name.ilike(f"%{scientific_name}%"))

    results = query.all()
    return results


@router.get("/taxon/{taxon_id}/", response_model=None, tags=["Taxon"])
async def get_taxon(taxon_id: int, database: Session = Depends(get_db)) -> Taxon:
    db_taxon = database.query(Taxon).filter(Taxon.id == taxon_id).first()
    if db_taxon is None:
        raise HTTPException(status_code=404, detail="Taxon not found")

    related_conservationstatus_ids = database.query(taxon_conservationstatus.c["conservation_statuses"]).filter(taxon_conservationstatus.c["taxa"] == db_taxon.id).all()
    occurrences_ids = database.query(Occurrence.id).filter(Occurrence.taxon_id == db_taxon.id).all()
    response_data = {
        "taxon": db_taxon,
        "conservationstatus_ids": [x[0] for x in related_conservationstatus_ids],
        "occurrences_ids": [x[0] for x in occurrences_ids]}
    return response_data



@router.post("/taxon/", response_model=None, tags=["Taxon"])
async def create_taxon(taxon_data: TaxonCreate, database: Session = Depends(get_db)) -> Taxon:

    if taxon_data.conservation_statuses:
        for id in taxon_data.conservation_statuses:
            # Entity already validated before creation
            related_conservationstatus = database.query(ConservationStatus).filter(ConservationStatus.id == id).first()
            if not related_conservationstatus:
                raise HTTPException(status_code=404, detail=f"ConservationStatus with ID {id} not found")

    db_taxon = Taxon(
        kingdom=(taxon_data.kingdom.name if taxon_data.kingdom is not None else None),        phylum=taxon_data.phylum,        scientific_name=taxon_data.scientific_name,        taxon_rank=(taxon_data.taxon_rank.name if taxon_data.taxon_rank is not None else None)        )

    database.add(db_taxon)
    database.flush()
    database.refresh(db_taxon)

    if taxon_data.occurrences:
        # Validate that all Occurrence IDs exist
        for related_occurrence_id in taxon_data.occurrences:
            related_occurrence = database.query(Occurrence).filter(Occurrence.id == related_occurrence_id).first()
            if not related_occurrence:
                raise HTTPException(status_code=400, detail=f"Occurrence with id {related_occurrence_id} not found")

        # Update the related entities with the new foreign key
        database.query(Occurrence).filter(Occurrence.id.in_(taxon_data.occurrences)).update(
            {Occurrence.taxon_id: db_taxon.id}, synchronize_session=False
        )
        database.flush()


    if taxon_data.conservation_statuses:
        for id in taxon_data.conservation_statuses:
            # Entity already validated before creation
            related_conservationstatus = database.query(ConservationStatus).filter(ConservationStatus.id == id).first()
            # Create the association
            association = taxon_conservationstatus.insert().values(taxa=db_taxon.id, conservation_statuses=related_conservationstatus.id)
            database.execute(association)
            database.flush()


    related_conservationstatus_ids = database.query(taxon_conservationstatus.c["conservation_statuses"]).filter(taxon_conservationstatus.c["taxa"] == db_taxon.id).all()
    occurrences_ids = database.query(Occurrence.id).filter(Occurrence.taxon_id == db_taxon.id).all()
    response_data = {
        "taxon": db_taxon,
        "conservationstatus_ids": [x[0] for x in related_conservationstatus_ids],
        "occurrences_ids": [x[0] for x in occurrences_ids]    }
    database.commit()
    database.refresh(db_taxon)
    return response_data


@router.post("/taxon/bulk/", response_model=None, tags=["Taxon"])
async def bulk_create_taxon(items: list[TaxonCreate], database: Session = Depends(get_db)) -> dict:
    """Create multiple Taxon entities at once"""
    if any(getattr(item, field, None) for item in items for field in ['conservation_statuses', 'occurrences']):
        raise HTTPException(status_code=422, detail="Bulk creation of Taxon with relationships is not supported; use POST /taxon/ to validate and persist its relationships")
    created_items = []
    errors = []

    for idx, item_data in enumerate(items):
        try:
            # Basic validation for each item

            db_taxon = Taxon(
                kingdom=(item_data.kingdom.name if item_data.kingdom is not None else None),                phylum=item_data.phylum,                scientific_name=item_data.scientific_name,                taxon_rank=(item_data.taxon_rank.name if item_data.taxon_rank is not None else None)            )
            database.add(db_taxon)
            database.flush()  # Get ID without committing
            created_items.append(db_taxon.id)
        except ValueError as e:
            errors.append({"index": idx, "error": str(e)})
        except IntegrityError as e:
            # The driver's text goes to the log; a failed flush ends the session's work.
            logger.error("Bulk creation of Taxon failed at item %s: %s", idx, e)
            errors.append({"index": idx, "error": integrity_error_detail(e)})
            break

    if errors:
        database.rollback()
        raise HTTPException(status_code=400, detail={"message": "Bulk creation failed", "errors": errors})

    database.commit()
    return {
        "created_count": len(created_items),
        "created_ids": created_items,
        "message": f"Successfully created {len(created_items)} Taxon entities"
    }


@router.delete("/taxon/bulk/", response_model=None, tags=["Taxon"])
async def bulk_delete_taxon(ids: list[int], database: Session = Depends(get_db)) -> dict:
    """Delete multiple Taxon entities at once"""
    deleted_count = 0
    not_found = []

    for item_id in ids:
        db_taxon = database.query(Taxon).filter(Taxon.id == item_id).first()
        if db_taxon:
            conflict = taxon_delete_conflict(db_taxon)
            if conflict:
                raise HTTPException(status_code=409, detail="Cannot delete Taxon " + str(item_id) + ": " + conflict)
            database.delete(db_taxon)
            deleted_count += 1
        else:
            not_found.append(item_id)

    database.commit()

    return {
        "deleted_count": deleted_count,
        "not_found": not_found,
        "message": f"Successfully deleted {deleted_count} Taxon entities"
    }

@router.put("/taxon/{taxon_id}/", response_model=None, tags=["Taxon"])
async def update_taxon(taxon_id: int, taxon_data: TaxonCreate, database: Session = Depends(get_db)) -> Taxon:
    db_taxon = database.query(Taxon).filter(Taxon.id == taxon_id).first()
    if db_taxon is None:
        raise HTTPException(status_code=404, detail="Taxon not found")

    setattr(db_taxon, 'kingdom', (taxon_data.kingdom.name if taxon_data.kingdom is not None else None))
    setattr(db_taxon, 'phylum', taxon_data.phylum)
    setattr(db_taxon, 'scientific_name', taxon_data.scientific_name)
    setattr(db_taxon, 'taxon_rank', (taxon_data.taxon_rank.name if taxon_data.taxon_rank is not None else None))
    if taxon_data.occurrences is not None:
        requested_occurrences = set(taxon_data.occurrences)
        current_occurrences = {
            getattr(item, 'id')
            for item in database.query(Occurrence).filter(Occurrence.taxon_id == db_taxon.id).all()
        }
        occurrences_to_detach = current_occurrences - requested_occurrences
        if occurrences_to_detach:
            database.query(Occurrence).filter(Occurrence.id.in_(occurrences_to_detach)).update(
                {Occurrence.taxon_id: None}, synchronize_session=False
            )
        occurrences_to_attach = requested_occurrences - current_occurrences
        for related_occurrence_id in occurrences_to_attach:
            related_occurrence = database.query(Occurrence).filter(Occurrence.id == related_occurrence_id).first()
            if not related_occurrence:
                raise HTTPException(status_code=400, detail="Occurrence with id " + str(related_occurrence_id) + " not found")
        if occurrences_to_attach:
            database.query(Occurrence).filter(Occurrence.id.in_(occurrences_to_attach)).update(
                {Occurrence.taxon_id: db_taxon.id}, synchronize_session=False
            )
    if taxon_data.conservation_statuses is not None:
        existing_related_conservationstatus_ids = [assoc._mapping["conservation_statuses"] for assoc in database.execute(
            taxon_conservationstatus.select().where(taxon_conservationstatus.c["taxa"] == db_taxon.id))]

        related_conservationstatuss_to_remove = set(existing_related_conservationstatus_ids) - set(taxon_data.conservation_statuses)
        for related_conservationstatus_id in related_conservationstatuss_to_remove:
            association = taxon_conservationstatus.delete().where(
                (taxon_conservationstatus.c["taxa"] == db_taxon.id) & (taxon_conservationstatus.c["conservation_statuses"] == related_conservationstatus_id))
            database.execute(association)

        new_related_conservationstatus_ids = set(taxon_data.conservation_statuses) - set(existing_related_conservationstatus_ids)
        for related_conservationstatus_id in new_related_conservationstatus_ids:
            related_conservationstatus = database.query(ConservationStatus).filter(ConservationStatus.id == related_conservationstatus_id).first()
            if related_conservationstatus is None:
                raise HTTPException(status_code=404, detail="ConservationStatus with ID " + str(related_conservationstatus_id) + " not found")
            association = taxon_conservationstatus.insert().values(conservation_statuses=related_conservationstatus.id, taxa=db_taxon.id)
            database.execute(association)
    database.commit()
    database.refresh(db_taxon)

    related_conservationstatus_ids = database.query(taxon_conservationstatus.c["conservation_statuses"]).filter(taxon_conservationstatus.c["taxa"] == db_taxon.id).all()
    occurrences_ids = database.query(Occurrence.id).filter(Occurrence.taxon_id == db_taxon.id).all()
    response_data = {
        "taxon": db_taxon,
        "conservationstatus_ids": [x[0] for x in related_conservationstatus_ids],
        "occurrences_ids": [x[0] for x in occurrences_ids]    }
    return response_data


def taxon_delete_conflict(db_taxon, deleting=None, wholes=()):
    """Why this Taxon cannot be deleted (None when it can): a related record
    would be left without a link it requires. Covers the parts deleted with it;
    ``deleting`` holds every record of the delete, since none of them can block it,
    and ``wholes`` the records on the way down to this part."""
    if deleting is None:
        state = sa_inspect(db_taxon)
        deleting = [db_taxon] + [item[0] for item in state.mapper.cascade_iterator("delete", state)]
    return None


@router.delete("/taxon/{taxon_id}/", response_model=None, tags=["Taxon"])
async def delete_taxon(taxon_id: int, database: Session = Depends(get_db)):
    db_taxon = database.query(Taxon).filter(Taxon.id == taxon_id).first()
    if db_taxon is None:
        raise HTTPException(status_code=404, detail="Taxon not found")
    conflict = taxon_delete_conflict(db_taxon)
    if conflict:
        raise HTTPException(status_code=409, detail="Cannot delete Taxon " + str(taxon_id) + ": " + conflict)
    # Snapshot the columns before deleting: cascading the association-class
    # links loads relationship collections whose back-references would make
    # the JSON encoder recurse endlessly on the live object.
    deleted_taxon = {
        attr.key: getattr(db_taxon, attr.key)
        for attr in db_taxon.__mapper__.column_attrs
    }
    database.delete(db_taxon)
    database.commit()
    return deleted_taxon

@router.post("/taxon/{taxon_id}/conservation_statuses/{conservationstatus_id}/", response_model=None, tags=["Taxon Relationships"])
async def add_conservation_statuses_to_taxon(taxon_id: int, conservationstatus_id: int, database: Session = Depends(get_db)):
    """Add a ConservationStatus to this Taxon's conservation_statuses relationship"""
    db_taxon = database.query(Taxon).filter(Taxon.id == taxon_id).first()
    if db_taxon is None:
        raise HTTPException(status_code=404, detail="Taxon not found")

    related_conservationstatus = database.query(ConservationStatus).filter(ConservationStatus.id == conservationstatus_id).first()
    if related_conservationstatus is None:
        raise HTTPException(status_code=404, detail="ConservationStatus not found")

    # Check if relationship already exists
    existing = database.query(taxon_conservationstatus).filter(
        (taxon_conservationstatus.c["taxa"] == taxon_id) &
        (taxon_conservationstatus.c["conservation_statuses"] == conservationstatus_id)
    ).first()

    if existing:
        raise HTTPException(status_code=400, detail="Relationship already exists")

    # Create the association
    association = taxon_conservationstatus.insert().values(taxa=taxon_id, conservation_statuses=conservationstatus_id)
    database.execute(association)
    database.commit()

    return {"message": "ConservationStatus added to conservation_statuses successfully"}


@router.delete("/taxon/{taxon_id}/conservation_statuses/{conservationstatus_id}/", response_model=None, tags=["Taxon Relationships"])
async def remove_conservation_statuses_from_taxon(taxon_id: int, conservationstatus_id: int, database: Session = Depends(get_db)):
    """Remove a ConservationStatus from this Taxon's conservation_statuses relationship"""
    db_taxon = database.query(Taxon).filter(Taxon.id == taxon_id).first()
    if db_taxon is None:
        raise HTTPException(status_code=404, detail="Taxon not found")

    # Check if relationship exists
    existing = database.query(taxon_conservationstatus).filter(
        (taxon_conservationstatus.c["taxa"] == taxon_id) &
        (taxon_conservationstatus.c["conservation_statuses"] == conservationstatus_id)
    ).first()

    if not existing:
        raise HTTPException(status_code=404, detail="Relationship not found")


    # Delete the association
    association = taxon_conservationstatus.delete().where(
        (taxon_conservationstatus.c["taxa"] == taxon_id) &
        (taxon_conservationstatus.c["conservation_statuses"] == conservationstatus_id)
    )
    database.execute(association)
    database.commit()

    return {"message": "ConservationStatus removed from conservation_statuses successfully"}


@router.get("/taxon/{taxon_id}/conservation_statuses/", response_model=None, tags=["Taxon Relationships"])
async def get_conservation_statuses_of_taxon(taxon_id: int, database: Session = Depends(get_db)):
    """Get all ConservationStatus entities related to this Taxon through conservation_statuses"""
    db_taxon = database.query(Taxon).filter(Taxon.id == taxon_id).first()
    if db_taxon is None:
        raise HTTPException(status_code=404, detail="Taxon not found")

    related_conservationstatus_ids = database.query(taxon_conservationstatus.c["conservation_statuses"]).filter(taxon_conservationstatus.c["taxa"] == taxon_id).all()
    related_conservationstatus_list = database.query(ConservationStatus).filter(ConservationStatus.id.in_([id[0] for id in related_conservationstatus_ids])).all()

    return {
        "taxon_id": taxon_id,
        "conservation_statuses_count": len(related_conservationstatus_list),
        "conservation_statuses": related_conservationstatus_list
    }


@router.get("/taxon/{taxon_id}/occurrences/", response_model=None, tags=["Taxon Relationships"])
async def get_occurrences_of_taxon(taxon_id: int, database: Session = Depends(get_db)):
    """Get all Occurrence entities related to this Taxon through occurrences"""
    db_taxon = database.query(Taxon).filter(Taxon.id == taxon_id).first()
    if db_taxon is None:
        raise HTTPException(status_code=404, detail="Taxon not found")

    occurrences_list = database.query(Occurrence).filter(Occurrence.taxon_id == taxon_id).all()

    return {
        "taxon_id": taxon_id,
        "occurrences_count": len(occurrences_list),
        "occurrences": occurrences_list
    }


