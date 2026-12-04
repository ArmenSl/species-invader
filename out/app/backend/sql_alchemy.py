import enum
import os
# Both spellings are bound on purpose. Generated code uses the trailing-
# underscore aliases so a modelled class named List, Optional or DateTime
# cannot shadow them. The PLAIN names are imported too because this file is
# routinely edited afterwards by an LLM, which writes ordinary Python and has
# no reason to know about the aliasing convention; without the plain names
# such edits fail to import:
#
#     Mapped_[Optional[int]]        undefined name 'Optional'
#     mapped_column(DateTime())     undefined name 'DateTime'
#
# so every aliased name below is bound both ways.
from typing import List, Optional, List as List_, Optional as Optional_
from sqlalchemy import (
    create_engine, Enum, UniqueConstraint as _UniqueConstraint, event as _sa_event,
    Boolean, Column, Date, DateTime, Float, ForeignKey, Integer, Interval,
    PickleType, String, Table, Text, Time,
    Column as Column_, ForeignKey as ForeignKey_, Table as Table_,
    Text as Text_, Boolean as Boolean_, String as String_, Date as Date_,
    Time as Time_, DateTime as DateTime_, Float as Float_, Integer as Integer_,
    Interval as Interval_, PickleType as PickleType_,
)
from sqlalchemy.orm import (
    column_property, DeclarativeBase, Mapped, Mapped as Mapped_, mapped_column,
    relationship
)
from datetime import datetime as dt_datetime, time as dt_time, date as dt_date, timedelta as dt_timedelta
from uuid import uuid4 as _uuid4


def _new_str_id() -> str:
    """Server-side surrogate for string primary keys named ``id``.

    A string PK has no autoincrement; without a default every INSERT dies
    on NOT NULL (the id is in nobody's hands: create schemas rightly
    exclude the server-owned ``id``, so the server must mint it).
    """
    return _uuid4().hex


def _configure_sqlite_engine(engine):
    """Enforce declared foreign keys on every SQLite connection."""
    if engine.dialect.name == "sqlite":
        @_sa_event.listens_for(engine, "connect")
        def _enable_foreign_keys(connection, _record):
            previous_autocommit = getattr(connection, "autocommit", None)
            if previous_autocommit is not None:
                connection.autocommit = True
            cursor = connection.cursor()
            try:
                cursor.execute("PRAGMA foreign_keys=ON")
            finally:
                cursor.close()
                if previous_autocommit is not None:
                    connection.autocommit = previous_autocommit


class Base(DeclarativeBase):
    pass

# Definitions of Enumerations
class BasisOfRecord(enum.Enum):
    HumanObservation = "HumanObservation"
    PreservedSpecimen = "PreservedSpecimen"

class Format(enum.Enum):
    application_octet_stream = "application_octet_stream"
    image_gif = "image_gif"
    image_jpeg = "image_jpeg"
    image_png = "image_png"

class IdentificationQualifier(enum.Enum):
    Confirmation = "Confirmation"
    Considered_Correct = "Considered_Correct"
    Correct = "Correct"
    Invalid = "Invalid"
    Observation = "Observation"
    Original = "Original"
    Re_identification = "Re_identification"
    Unconfirmed = "Unconfirmed"
    Validation = "Validation"
    cf = "cf"
    unknown = "unknown"

class IucnCategory(enum.Enum):
    CR = "CR"
    EN = "EN"
    VU = "VU"
    NT = "NT"
    LC = "LC"
    RE = "RE"
    DD = "DD"
    NE = "NE"
    NA = "NA"

class Kingdom(enum.Enum):
    Animalia = "Animalia"
    Bacteria = "Bacteria"
    Chromista = "Chromista"
    Fungi = "Fungi"
    Plantae = "Plantae"
    Protozoa = "Protozoa"
    Viruses = "Viruses"

class StatusScheme(enum.Enum):
    ActionPlan = "ActionPlan"
    BirdDirective = "BirdDirective"
    Invasive = "Invasive"
    LegalProtection = "LegalProtection"
    Other = "Other"
    RedList = "RedList"

class TaxonRank(enum.Enum):
    Family = "Family"
    Form = "Form"
    Genus = "Genus"
    Kingdom = "Kingdom"
    Order = "Order"
    Race = "Race"
    Section_Plants = "Section_Plants"
    Species = "Species"
    Species_Group = "Species_Group"
    Species_Hybrid = "Species_Hybrid"
    Species_aggregate = "Species_aggregate"
    Sub_Genus = "Sub_Genus"
    Sub_Order = "Sub_Order"
    Sub_species = "Sub_species"
    Variety = "Variety"
    class_ = "class_"
    phylum = "phylum"
    subclass = "subclass"
    subfamily = "subfamily"

class VerbatimCoordinateSystem(enum.Enum):
    LTLN = "LTLN"
    LUGR = "LUGR"
    LUX = "LUX"
    UTM = "UTM"


# Tables definition for many-to-many relationships
taxon_conservationstatus = Table_(
    "taxon_conservationstatus",
    Base.metadata,
    Column_("conservation_statuses", ForeignKey_("conservationstatus.id"), primary_key=True),
    Column_("taxa", ForeignKey_("taxon.id"), primary_key=True),
)

# Tables definition
class YearSummary(Base):
    __tablename__ = "yearsummary"
    id: Mapped_[int] = mapped_column(primary_key=True)
    year: Mapped_[str] = mapped_column(Text_().with_variant(String_(4000), "oracle"))
    records: Mapped_[int] = mapped_column(Integer_)
    threatened_records: Mapped_[int] = mapped_column(Integer_)
    invasive_records: Mapped_[int] = mapped_column(Integer_)

class Taxon(Base):
    __tablename__ = "taxon"
    id: Mapped_[int] = mapped_column(primary_key=True)
    scientific_name: Mapped_[str] = mapped_column(Text_().with_variant(String_(4000), "oracle"))
    kingdom: Mapped_[Optional_[Kingdom]] = mapped_column(Enum(Kingdom), nullable=True)
    phylum: Mapped_[Optional_[str]] = mapped_column(Text_().with_variant(String_(4000), "oracle"), nullable=True)
    taxon_rank: Mapped_[Optional_[TaxonRank]] = mapped_column(Enum(TaxonRank), nullable=True)

class SpeciesAtRisk(Base):
    __tablename__ = "speciesatrisk"
    id: Mapped_[int] = mapped_column(primary_key=True)
    scientific_name: Mapped_[str] = mapped_column(Text_().with_variant(String_(4000), "oracle"))
    kingdom: Mapped_[str] = mapped_column(Text_().with_variant(String_(4000), "oracle"))
    red_list_category: Mapped_[str] = mapped_column(Text_().with_variant(String_(4000), "oracle"))
    threatened: Mapped_[str] = mapped_column(Text_().with_variant(String_(4000), "oracle"))
    invasive: Mapped_[str] = mapped_column(Text_().with_variant(String_(4000), "oracle"))
    legally_protected: Mapped_[str] = mapped_column(Text_().with_variant(String_(4000), "oracle"))
    status: Mapped_[str] = mapped_column(Text_().with_variant(String_(4000), "oracle"))
    records: Mapped_[int] = mapped_column(Integer_)
    squares_occupied: Mapped_[int] = mapped_column(Integer_)
    individuals_counted: Mapped_[int] = mapped_column(Integer_)
    records_with_count: Mapped_[int] = mapped_column(Integer_)
    last_year: Mapped_[int] = mapped_column(Integer_)

class Occurrence(Base):
    __tablename__ = "occurrence"
    id: Mapped_[int] = mapped_column(primary_key=True)
    collection_id: Mapped_[Optional_[str]] = mapped_column(Text_().with_variant(String_(4000), "oracle"), nullable=True)
    basis_of_record: Mapped_[BasisOfRecord] = mapped_column(Enum(BasisOfRecord))
    dynamic_properties: Mapped_[Optional_[str]] = mapped_column(Text_().with_variant(String_(4000), "oracle"), nullable=True)
    occurrence_id: Mapped_[str] = mapped_column(Text_().with_variant(String_(4000), "oracle"))
    catalog_number: Mapped_[Optional_[str]] = mapped_column(Text_().with_variant(String_(4000), "oracle"), nullable=True)
    record_number: Mapped_[Optional_[str]] = mapped_column(Text_().with_variant(String_(4000), "oracle"), nullable=True)
    recorded_by: Mapped_[Optional_[str]] = mapped_column(Text_().with_variant(String_(4000), "oracle"), nullable=True)
    recorded_by_id: Mapped_[Optional_[str]] = mapped_column(Text_().with_variant(String_(4000), "oracle"), nullable=True)
    organism_quantity: Mapped_[Optional_[str]] = mapped_column(Text_().with_variant(String_(4000), "oracle"), nullable=True)
    organism_quantity_type: Mapped_[Optional_[str]] = mapped_column(Text_().with_variant(String_(4000), "oracle"), nullable=True)
    other_catalog_numbers: Mapped_[Optional_[str]] = mapped_column(Text_().with_variant(String_(4000), "oracle"), nullable=True)
    occurrence_remarks: Mapped_[Optional_[str]] = mapped_column(Text_().with_variant(String_(4000), "oracle"), nullable=True)
    preparations: Mapped_[Optional_[str]] = mapped_column(Text_().with_variant(String_(4000), "oracle"), nullable=True)
    associated_sequences: Mapped_[Optional_[str]] = mapped_column(Text_().with_variant(String_(4000), "oracle"), nullable=True)
    material_sample_id: Mapped_[Optional_[str]] = mapped_column(Text_().with_variant(String_(4000), "oracle"), nullable=True)
    identification_qualifier: Mapped_[Optional_[IdentificationQualifier]] = mapped_column(Enum(IdentificationQualifier), nullable=True)
    type_status: Mapped_[Optional_[str]] = mapped_column(Text_().with_variant(String_(4000), "oracle"), nullable=True)
    identified_by: Mapped_[Optional_[str]] = mapped_column(Text_().with_variant(String_(4000), "oracle"), nullable=True)
    identified_by_id: Mapped_[Optional_[str]] = mapped_column(Text_().with_variant(String_(4000), "oracle"), nullable=True)
    identification_remarks: Mapped_[Optional_[str]] = mapped_column(Text_().with_variant(String_(4000), "oracle"), nullable=True)
    dataset_id: Mapped_[int] = mapped_column(ForeignKey_("dataset.id"), nullable=True)
    event_id: Mapped_[int] = mapped_column(ForeignKey_("event.id"), nullable=True)
    location_id: Mapped_[int] = mapped_column(ForeignKey_("location.id"), nullable=True)
    taxon_id: Mapped_[int] = mapped_column(ForeignKey_("taxon.id"), nullable=True)

class Multimedia(Base):
    __tablename__ = "multimedia"
    id: Mapped_[int] = mapped_column(primary_key=True)
    multimedia_type: Mapped_[str] = mapped_column(Text_().with_variant(String_(4000), "oracle"))
    multimedia_format: Mapped_[Format] = mapped_column(Enum(Format))
    identifier: Mapped_[str] = mapped_column(Text_().with_variant(String_(4000), "oracle"))
    references: Mapped_[str] = mapped_column(Text_().with_variant(String_(4000), "oracle"))
    title: Mapped_[str] = mapped_column(Text_().with_variant(String_(4000), "oracle"))
    creator: Mapped_[Optional_[str]] = mapped_column(Text_().with_variant(String_(4000), "oracle"), nullable=True)
    publisher: Mapped_[Optional_[str]] = mapped_column(Text_().with_variant(String_(4000), "oracle"), nullable=True)
    multimedia_license: Mapped_[Optional_[str]] = mapped_column(Text_().with_variant(String_(4000), "oracle"), nullable=True)
    rights_holder: Mapped_[Optional_[str]] = mapped_column(Text_().with_variant(String_(4000), "oracle"), nullable=True)
    occurrence_id: Mapped_[int] = mapped_column(ForeignKey_("occurrence.id"))

class MapCell(Base):
    __tablename__ = "mapcell"
    id: Mapped_[int] = mapped_column(primary_key=True)
    label: Mapped_[str] = mapped_column(Text_().with_variant(String_(4000), "oracle"))
    latitude: Mapped_[float] = mapped_column(Float_)
    longitude: Mapped_[float] = mapped_column(Float_)
    records: Mapped_[int] = mapped_column(Integer_)
    threatened_records: Mapped_[int] = mapped_column(Integer_)
    invasive_records: Mapped_[int] = mapped_column(Integer_)

class Location(Base):
    __tablename__ = "location"
    id: Mapped_[int] = mapped_column(primary_key=True)
    locality: Mapped_[Optional_[str]] = mapped_column(Text_().with_variant(String_(4000), "oracle"), nullable=True)
    verbatim_locality: Mapped_[Optional_[str]] = mapped_column(Text_().with_variant(String_(4000), "oracle"), nullable=True)
    decimal_latitude: Mapped_[float] = mapped_column(Float_)
    decimal_longitude: Mapped_[float] = mapped_column(Float_)
    geodetic_datum: Mapped_[str] = mapped_column(Text_().with_variant(String_(4000), "oracle"))
    verbatim_coordinates: Mapped_[Optional_[str]] = mapped_column(Text_().with_variant(String_(4000), "oracle"), nullable=True)
    verbatim_coordinate_system: Mapped_[Optional_[VerbatimCoordinateSystem]] = mapped_column(Enum(VerbatimCoordinateSystem), nullable=True)

class KingdomSummary(Base):
    __tablename__ = "kingdomsummary"
    id: Mapped_[int] = mapped_column(primary_key=True)
    kingdom: Mapped_[str] = mapped_column(Text_().with_variant(String_(4000), "oracle"))
    records: Mapped_[int] = mapped_column(Integer_)
    taxa: Mapped_[int] = mapped_column(Integer_)

class Event(Base):
    __tablename__ = "event"
    id: Mapped_[int] = mapped_column(primary_key=True)
    event_id: Mapped_[str] = mapped_column(Text_().with_variant(String_(4000), "oracle"))
    parent_event_id: Mapped_[Optional_[str]] = mapped_column(Text_().with_variant(String_(4000), "oracle"), nullable=True)
    event_date: Mapped_[dt_date] = mapped_column(Date_)
    verbatim_event_date: Mapped_[str] = mapped_column(Text_().with_variant(String_(4000), "oracle"))
    habitat: Mapped_[Optional_[str]] = mapped_column(Text_().with_variant(String_(4000), "oracle"), nullable=True)
    sampling_protocol: Mapped_[Optional_[str]] = mapped_column(Text_().with_variant(String_(4000), "oracle"), nullable=True)
    event_remarks: Mapped_[Optional_[str]] = mapped_column(Text_().with_variant(String_(4000), "oracle"), nullable=True)

class DatasetSummary(Base):
    __tablename__ = "datasetsummary"
    id: Mapped_[int] = mapped_column(primary_key=True)
    dataset_name: Mapped_[str] = mapped_column(Text_().with_variant(String_(4000), "oracle"))
    records: Mapped_[int] = mapped_column(Integer_)
    first_year: Mapped_[int] = mapped_column(Integer_)
    last_year: Mapped_[int] = mapped_column(Integer_)

class Dataset(Base):
    __tablename__ = "dataset"
    id: Mapped_[int] = mapped_column(primary_key=True)
    dataset_id: Mapped_[str] = mapped_column(Text_().with_variant(String_(4000), "oracle"))
    dataset_name: Mapped_[str] = mapped_column(Text_().with_variant(String_(4000), "oracle"))

class ConservationStatus(Base):
    __tablename__ = "conservationstatus"
    id: Mapped_[int] = mapped_column(primary_key=True)
    label: Mapped_[str] = mapped_column(Text_().with_variant(String_(4000), "oracle"))
    scheme: Mapped_[StatusScheme] = mapped_column(Enum(StatusScheme))
    category: Mapped_[Optional_[IucnCategory]] = mapped_column(Enum(IucnCategory), nullable=True)


#--- Relationships of the taxon table
Taxon.conservation_statuses: Mapped_[List_["ConservationStatus"]] = relationship("ConservationStatus", secondary=taxon_conservationstatus, back_populates="taxa")
Taxon.occurrences: Mapped_[List_["Occurrence"]] = relationship("Occurrence", back_populates="taxon", foreign_keys=[Occurrence.taxon_id])

#--- Relationships of the occurrence table

Occurrence.dataset: Mapped_["Dataset"] = relationship("Dataset", back_populates="occurrences", uselist=False, foreign_keys=[Occurrence.dataset_id])

Occurrence.event: Mapped_["Event"] = relationship("Event", back_populates="occurrences", uselist=False, foreign_keys=[Occurrence.event_id])

Occurrence.location: Mapped_["Location"] = relationship("Location", back_populates="occurrences", uselist=False, foreign_keys=[Occurrence.location_id])
Occurrence.multimedias: Mapped_[List_["Multimedia"]] = relationship("Multimedia", back_populates="occurrence", foreign_keys=[Multimedia.occurrence_id])

Occurrence.taxon: Mapped_["Taxon"] = relationship("Taxon", back_populates="occurrences", uselist=False, foreign_keys=[Occurrence.taxon_id])

#--- Relationships of the multimedia table

Multimedia.occurrence: Mapped_["Occurrence"] = relationship("Occurrence", back_populates="multimedias", uselist=False, foreign_keys=[Multimedia.occurrence_id])

#--- Relationships of the location table
Location.occurrences: Mapped_[List_["Occurrence"]] = relationship("Occurrence", back_populates="location", foreign_keys=[Occurrence.location_id])

#--- Relationships of the event table
Event.occurrences: Mapped_[List_["Occurrence"]] = relationship("Occurrence", back_populates="event", foreign_keys=[Occurrence.event_id])

#--- Relationships of the dataset table
Dataset.occurrences: Mapped_[List_["Occurrence"]] = relationship("Occurrence", back_populates="dataset", foreign_keys=[Occurrence.dataset_id])

#--- Relationships of the conservationstatus table
ConservationStatus.taxa: Mapped_[List_["Taxon"]] = relationship("Taxon", secondary=taxon_conservationstatus, back_populates="conservation_statuses")

# Database connection (override the default with the DATABASE_URL environment variable)
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./data/LuxBiodiversity.db")  # SQLite connection
engine = create_engine(DATABASE_URL)
_configure_sqlite_engine(engine)

if __name__ == "__main__":
    # Create tables in the database only when this module is executed directly,
    # so importing it never touches the database as a side effect.
    if DATABASE_URL.startswith("sqlite"):
        os.makedirs("data", exist_ok=True)  # folder for the default SQLite database
    Base.metadata.create_all(engine, checkfirst=True)