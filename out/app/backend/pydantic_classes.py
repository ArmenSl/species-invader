from datetime import datetime, date, time
from typing import Any, List, Optional, Union, Set
from enum import Enum
from pydantic import BaseModel, field_validator


############################################
# Enumerations are defined here
############################################

class BasisOfRecord(Enum):
    HumanObservation = "HumanObservation"
    PreservedSpecimen = "PreservedSpecimen"

class Format(Enum):
    application_octet_stream = "application_octet_stream"
    image_gif = "image_gif"
    image_jpeg = "image_jpeg"
    image_png = "image_png"

class IdentificationQualifier(Enum):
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

class IucnCategory(Enum):
    CR = "CR"
    EN = "EN"
    VU = "VU"
    NT = "NT"
    LC = "LC"
    RE = "RE"
    DD = "DD"
    NE = "NE"
    NA = "NA"

class Kingdom(Enum):
    Animalia = "Animalia"
    Bacteria = "Bacteria"
    Chromista = "Chromista"
    Fungi = "Fungi"
    Plantae = "Plantae"
    Protozoa = "Protozoa"
    Viruses = "Viruses"

class StatusScheme(Enum):
    ActionPlan = "ActionPlan"
    BirdDirective = "BirdDirective"
    Invasive = "Invasive"
    LegalProtection = "LegalProtection"
    Other = "Other"
    RedList = "RedList"

class TaxonRank(Enum):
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

class VerbatimCoordinateSystem(Enum):
    LTLN = "LTLN"
    LUGR = "LUGR"
    LUX = "LUX"
    UTM = "UTM"

############################################
# Classes are defined here
############################################
class YearSummaryCreate(BaseModel):
    invasive_records: int
    records: int
    threatened_records: int
    year: str

    @field_validator('year')
    @classmethod
    def validate_YearSummary_text_not_blank(cls, v):
        """A required text attribute must not be empty or only whitespace."""
        if not v.strip():
            raise ValueError("must not be empty")
        return v


class TaxonCreate(BaseModel):
    kingdom: Optional[Kingdom] = None
    phylum: Optional[str] = None
    scientific_name: str
    taxon_rank: Optional[TaxonRank] = None
    occurrences: Optional[List[int]] = None  # 1:N Relationship
    conservation_statuses: Optional[List[int]] = None  # N:M Relationship (optional)

    @field_validator('scientific_name')
    @classmethod
    def validate_Taxon_text_not_blank(cls, v):
        """A required text attribute must not be empty or only whitespace."""
        if not v.strip():
            raise ValueError("must not be empty")
        return v


class SpeciesAtRiskCreate(BaseModel):
    individuals_counted: int
    invasive: str
    kingdom: str
    last_year: int
    legally_protected: str
    records: int
    records_with_count: int
    red_list_category: str
    scientific_name: str
    squares_occupied: int
    status: str
    threatened: str

    @field_validator('invasive', 'kingdom', 'legally_protected', 'red_list_category', 'scientific_name', 'status', 'threatened')
    @classmethod
    def validate_SpeciesAtRisk_text_not_blank(cls, v):
        """A required text attribute must not be empty or only whitespace."""
        if not v.strip():
            raise ValueError("must not be empty")
        return v


class OccurrenceCreate(BaseModel):
    associated_sequences: Optional[str] = None
    basis_of_record: BasisOfRecord
    catalog_number: Optional[str] = None
    collection_id: Optional[str] = None
    dynamic_properties: Optional[str] = None
    identification_qualifier: Optional[IdentificationQualifier] = None
    identification_remarks: Optional[str] = None
    identified_by: Optional[str] = None
    identified_by_id: Optional[str] = None
    material_sample_id: Optional[str] = None
    occurrence_id: str
    occurrence_remarks: Optional[str] = None
    organism_quantity: Optional[str] = None
    organism_quantity_type: Optional[str] = None
    other_catalog_numbers: Optional[str] = None
    preparations: Optional[str] = None
    record_number: Optional[str] = None
    recorded_by: Optional[str] = None
    recorded_by_id: Optional[str] = None
    type_status: Optional[str] = None
    dataset: Optional[int] = None  # N:1 Relationship (optional)
    event: Optional[int] = None  # N:1 Relationship (optional)
    location: Optional[int] = None  # N:1 Relationship (optional)
    multimedias: Optional[List[int]] = None  # 1:N Relationship
    taxon: Optional[int] = None  # N:1 Relationship (optional)

    @field_validator('occurrence_id')
    @classmethod
    def validate_Occurrence_text_not_blank(cls, v):
        """A required text attribute must not be empty or only whitespace."""
        if not v.strip():
            raise ValueError("must not be empty")
        return v


class MultimediaCreate(BaseModel):
    creator: Optional[str] = None
    identifier: str
    multimedia_format: Format
    multimedia_license: Optional[str] = None
    multimedia_type: str
    publisher: Optional[str] = None
    references: str
    rights_holder: Optional[str] = None
    title: str
    occurrence: int  # N:1 Relationship (mandatory)

    @field_validator('identifier', 'multimedia_type', 'references', 'title')
    @classmethod
    def validate_Multimedia_text_not_blank(cls, v):
        """A required text attribute must not be empty or only whitespace."""
        if not v.strip():
            raise ValueError("must not be empty")
        return v


class MapCellCreate(BaseModel):
    invasive_records: int
    label: str
    latitude: float
    longitude: float
    records: int
    threatened_records: int

    @field_validator('label')
    @classmethod
    def validate_MapCell_text_not_blank(cls, v):
        """A required text attribute must not be empty or only whitespace."""
        if not v.strip():
            raise ValueError("must not be empty")
        return v


class LocationCreate(BaseModel):
    decimal_latitude: float
    decimal_longitude: float
    geodetic_datum: str
    locality: Optional[str] = None
    verbatim_coordinate_system: Optional[VerbatimCoordinateSystem] = None
    verbatim_coordinates: Optional[str] = None
    verbatim_locality: Optional[str] = None
    occurrences: Optional[List[int]] = None  # 1:N Relationship

    @field_validator('geodetic_datum')
    @classmethod
    def validate_Location_text_not_blank(cls, v):
        """A required text attribute must not be empty or only whitespace."""
        if not v.strip():
            raise ValueError("must not be empty")
        return v

    @field_validator('decimal_latitude')
    @classmethod
    def validate_decimal_latitude_1(cls, v):
        """OCL Constraint: Location_decimal_latitude_range"""
        if not (v >= -90.0 and v <= 90.0):
            raise ValueError('decimal_latitude must be >= -90.0 and <= 90.0')
        return v
    @field_validator('decimal_longitude')
    @classmethod
    def validate_decimal_longitude_2(cls, v):
        """OCL Constraint: Location_decimal_longitude_range"""
        if not (v >= -180.0 and v <= 180.0):
            raise ValueError('decimal_longitude must be >= -180.0 and <= 180.0')
        return v

class KingdomSummaryCreate(BaseModel):
    kingdom: str
    records: int
    taxa: int

    @field_validator('kingdom')
    @classmethod
    def validate_KingdomSummary_text_not_blank(cls, v):
        """A required text attribute must not be empty or only whitespace."""
        if not v.strip():
            raise ValueError("must not be empty")
        return v


class EventCreate(BaseModel):
    event_date: date
    event_id: str
    event_remarks: Optional[str] = None
    habitat: Optional[str] = None
    parent_event_id: Optional[str] = None
    sampling_protocol: Optional[str] = None
    verbatim_event_date: str
    occurrences: Optional[List[int]] = None  # 1:N Relationship

    @field_validator('event_id', 'verbatim_event_date')
    @classmethod
    def validate_Event_text_not_blank(cls, v):
        """A required text attribute must not be empty or only whitespace."""
        if not v.strip():
            raise ValueError("must not be empty")
        return v


class DatasetSummaryCreate(BaseModel):
    dataset_name: str
    first_year: int
    last_year: int
    records: int

    @field_validator('dataset_name')
    @classmethod
    def validate_DatasetSummary_text_not_blank(cls, v):
        """A required text attribute must not be empty or only whitespace."""
        if not v.strip():
            raise ValueError("must not be empty")
        return v


class DatasetCreate(BaseModel):
    dataset_id: str
    dataset_name: str
    occurrences: Optional[List[int]] = None  # 1:N Relationship

    @field_validator('dataset_id', 'dataset_name')
    @classmethod
    def validate_Dataset_text_not_blank(cls, v):
        """A required text attribute must not be empty or only whitespace."""
        if not v.strip():
            raise ValueError("must not be empty")
        return v


class ConservationStatusCreate(BaseModel):
    category: Optional[IucnCategory] = None
    label: str
    scheme: StatusScheme
    taxa: Optional[List[int]] = None  # N:M Relationship (optional)

    @field_validator('label')
    @classmethod
    def validate_ConservationStatus_text_not_blank(cls, v):
        """A required text attribute must not be empty or only whitespace."""
        if not v.strip():
            raise ValueError("must not be empty")
        return v


