// The records and request bodies of the backend API, generated from the domain model
// "LuxBiodiversity" with the backend (its api_contract.json and API.md say the same).
// Regenerating rewrites this file: put your own types elsewhere.
//
// A relation is written and read under different keys: a create/update body WRITES the
// association end with ids (`<Class>Create`), a record READ back carries the foreign-key
// column `<end>_id` of the side that holds it (`<Class>`). A name this file derives that is
// already a class or enumeration of the model gets a number (`TaskCreate2`).

export type BasisOfRecord = "HumanObservation" | "PreservedSpecimen";
export type Format = "application_octet_stream" | "image_gif" | "image_jpeg" | "image_png";
export type IdentificationQualifier = "Confirmation" | "Considered_Correct" | "Correct" | "Invalid" | "Observation" | "Original" | "Re_identification" | "Unconfirmed" | "Validation" | "cf" | "unknown";
export type IucnCategory = "CR" | "EN" | "VU" | "NT" | "LC" | "RE" | "DD" | "NE" | "NA";
export type Kingdom = "Animalia" | "Bacteria" | "Chromista" | "Fungi" | "Plantae" | "Protozoa" | "Viruses";
export type StatusScheme = "ActionPlan" | "BirdDirective" | "Invasive" | "LegalProtection" | "Other" | "RedList";
export type TaxonRank = "Family" | "Form" | "Genus" | "Kingdom" | "Order" | "Race" | "Section_Plants" | "Species" | "Species_Group" | "Species_Hybrid" | "Species_aggregate" | "Sub_Genus" | "Sub_Order" | "Sub_species" | "Variety" | "class_" | "phylum" | "subclass" | "subfamily";
export type VerbatimCoordinateSystem = "LTLN" | "LUGR" | "LUX" | "UTM";
/** ConservationStatus as every read returns it. */
export interface ConservationStatus {
  id: number;
  category: IucnCategory | null;
  label: string;
  scheme: StatusScheme;
}

/** The body that creates or updates ConservationStatus (PUT replaces every field). */
export interface ConservationStatusCreate {
  category?: IucnCategory | null;
  label: string;
  scheme: StatusScheme;
  taxa?: number[] | null;
}

/** ConservationStatus with its related records (GET /conservationstatus/?detailed=true). */
export interface ConservationStatusDetailed extends ConservationStatus {
  taxa: Taxon[];
}

/** Filters of GET /conservationstatus/search/: text matches a substring, any other value exactly. */
export interface ConservationStatusSearch {
  label?: string;
}

/** Dataset as every read returns it. */
export interface Dataset {
  id: number;
  dataset_id: string;
  dataset_name: string;
}

/** The body that creates or updates Dataset (PUT replaces every field). */
export interface DatasetCreate {
  dataset_id: string;
  dataset_name: string;
  occurrences?: number[] | null;
}

/** Dataset with its related records (GET /dataset/?detailed=true). */
export interface DatasetDetailed extends Dataset {
  occurrences: Occurrence[];
}

/** Filters of GET /dataset/search/: text matches a substring, any other value exactly. */
export interface DatasetSearch {
  dataset_id?: string;
  dataset_name?: string;
}

/** DatasetSummary as every read returns it. */
export interface DatasetSummary {
  id: number;
  dataset_name: string;
  first_year: number;
  last_year: number;
  records: number;
}

/** The body that creates or updates DatasetSummary (PUT replaces every field). */
export interface DatasetSummaryCreate {
  dataset_name: string;
  first_year: number;
  last_year: number;
  records: number;
}

/** Filters of GET /datasetsummary/search/: text matches a substring, any other value exactly. */
export interface DatasetSummarySearch {
  dataset_name?: string;
  first_year?: number;
  last_year?: number;
  records?: number;
}

/** Event as every read returns it. */
export interface Event {
  id: number;
  event_date: string;
  event_id: string;
  event_remarks: string | null;
  habitat: string | null;
  parent_event_id: string | null;
  sampling_protocol: string | null;
  verbatim_event_date: string;
}

/** The body that creates or updates Event (PUT replaces every field). */
export interface EventCreate {
  event_date: string;
  event_id: string;
  event_remarks?: string | null;
  habitat?: string | null;
  parent_event_id?: string | null;
  sampling_protocol?: string | null;
  verbatim_event_date: string;
  occurrences?: number[] | null;
}

/** Event with its related records (GET /event/?detailed=true). */
export interface EventDetailed extends Event {
  occurrences: Occurrence[];
}

/** Filters of GET /event/search/: text matches a substring, any other value exactly. */
export interface EventSearch {
  event_id?: string;
  event_remarks?: string;
  habitat?: string;
  parent_event_id?: string;
  sampling_protocol?: string;
  verbatim_event_date?: string;
}

/** KingdomSummary as every read returns it. */
export interface KingdomSummary {
  id: number;
  kingdom: string;
  records: number;
  taxa: number;
}

/** The body that creates or updates KingdomSummary (PUT replaces every field). */
export interface KingdomSummaryCreate {
  kingdom: string;
  records: number;
  taxa: number;
}

/** Filters of GET /kingdomsummary/search/: text matches a substring, any other value exactly. */
export interface KingdomSummarySearch {
  kingdom?: string;
  records?: number;
  taxa?: number;
}

/** Location as every read returns it. */
export interface Location {
  id: number;
  decimal_latitude: number;
  decimal_longitude: number;
  geodetic_datum: string;
  locality: string | null;
  verbatim_coordinate_system: VerbatimCoordinateSystem | null;
  verbatim_coordinates: string | null;
  verbatim_locality: string | null;
}

/** The body that creates or updates Location (PUT replaces every field). */
export interface LocationCreate {
  decimal_latitude: number;
  decimal_longitude: number;
  geodetic_datum: string;
  locality?: string | null;
  verbatim_coordinate_system?: VerbatimCoordinateSystem | null;
  verbatim_coordinates?: string | null;
  verbatim_locality?: string | null;
  occurrences?: number[] | null;
}

/** Location with its related records (GET /location/?detailed=true). */
export interface LocationDetailed extends Location {
  occurrences: Occurrence[];
}

/** Filters of GET /location/search/: text matches a substring, any other value exactly. */
export interface LocationSearch {
  decimal_latitude?: number;
  decimal_longitude?: number;
  geodetic_datum?: string;
  locality?: string;
  verbatim_coordinates?: string;
  verbatim_locality?: string;
}

/** MapCell as every read returns it. */
export interface MapCell {
  id: number;
  invasive_records: number;
  label: string;
  latitude: number;
  longitude: number;
  records: number;
  threatened_records: number;
}

/** The body that creates or updates MapCell (PUT replaces every field). */
export interface MapCellCreate {
  invasive_records: number;
  label: string;
  latitude: number;
  longitude: number;
  records: number;
  threatened_records: number;
}

/** Filters of GET /mapcell/search/: text matches a substring, any other value exactly. */
export interface MapCellSearch {
  invasive_records?: number;
  label?: string;
  latitude?: number;
  longitude?: number;
  records?: number;
  threatened_records?: number;
}

/** Multimedia as every read returns it. */
export interface Multimedia {
  id: number;
  creator: string | null;
  identifier: string;
  multimedia_format: Format;
  multimedia_license: string | null;
  multimedia_type: string;
  publisher: string | null;
  references: string;
  rights_holder: string | null;
  title: string;
  occurrence_id: number;
}

/** The body that creates or updates Multimedia (PUT replaces every field). */
export interface MultimediaCreate {
  creator?: string | null;
  identifier: string;
  multimedia_format: Format;
  multimedia_license?: string | null;
  multimedia_type: string;
  publisher?: string | null;
  references: string;
  rights_holder?: string | null;
  title: string;
  occurrence: number;
}

/** Multimedia with its related records (GET /multimedia/?detailed=true). */
export interface MultimediaDetailed extends Multimedia {
  occurrence: Occurrence | null;
}

/** Filters of GET /multimedia/search/: text matches a substring, any other value exactly. */
export interface MultimediaSearch {
  creator?: string;
  identifier?: string;
  multimedia_license?: string;
  multimedia_type?: string;
  publisher?: string;
  references?: string;
  rights_holder?: string;
  title?: string;
}

/** Occurrence as every read returns it. */
export interface Occurrence {
  id: number;
  associated_sequences: string | null;
  basis_of_record: BasisOfRecord;
  catalog_number: string | null;
  collection_id: string | null;
  dynamic_properties: string | null;
  identification_qualifier: IdentificationQualifier | null;
  identification_remarks: string | null;
  identified_by: string | null;
  identified_by_id: string | null;
  material_sample_id: string | null;
  occurrence_id: string;
  occurrence_remarks: string | null;
  organism_quantity: string | null;
  organism_quantity_type: string | null;
  other_catalog_numbers: string | null;
  preparations: string | null;
  record_number: string | null;
  recorded_by: string | null;
  recorded_by_id: string | null;
  type_status: string | null;
  dataset_id: number | null;
  event_id: number | null;
  location_id: number | null;
  taxon_id: number | null;
}

/** The body that creates or updates Occurrence (PUT replaces every field). */
export interface OccurrenceCreate {
  associated_sequences?: string | null;
  basis_of_record: BasisOfRecord;
  catalog_number?: string | null;
  collection_id?: string | null;
  dynamic_properties?: string | null;
  identification_qualifier?: IdentificationQualifier | null;
  identification_remarks?: string | null;
  identified_by?: string | null;
  identified_by_id?: string | null;
  material_sample_id?: string | null;
  occurrence_id: string;
  occurrence_remarks?: string | null;
  organism_quantity?: string | null;
  organism_quantity_type?: string | null;
  other_catalog_numbers?: string | null;
  preparations?: string | null;
  record_number?: string | null;
  recorded_by?: string | null;
  recorded_by_id?: string | null;
  type_status?: string | null;
  dataset?: number | null;
  event?: number | null;
  location?: number | null;
  multimedias?: number[] | null;
  taxon?: number | null;
}

/** Occurrence with its related records (GET /occurrence/?detailed=true). */
export interface OccurrenceDetailed extends Occurrence {
  dataset: Dataset | null;
  event: Event | null;
  location: Location | null;
  taxon: Taxon | null;
  multimedias: Multimedia[];
}

/** Filters of GET /occurrence/search/: text matches a substring, any other value exactly. */
export interface OccurrenceSearch {
  associated_sequences?: string;
  catalog_number?: string;
  collection_id?: string;
  dynamic_properties?: string;
  identification_remarks?: string;
  identified_by?: string;
  identified_by_id?: string;
  material_sample_id?: string;
  occurrence_id?: string;
  occurrence_remarks?: string;
  organism_quantity?: string;
  organism_quantity_type?: string;
  other_catalog_numbers?: string;
  preparations?: string;
  record_number?: string;
  recorded_by?: string;
  recorded_by_id?: string;
  type_status?: string;
}

/** SpeciesAtRisk as every read returns it. */
export interface SpeciesAtRisk {
  id: number;
  individuals_counted: number;
  invasive: string;
  kingdom: string;
  last_year: number;
  legally_protected: string;
  records: number;
  records_with_count: number;
  red_list_category: string;
  scientific_name: string;
  squares_occupied: number;
  status: string;
  threatened: string;
}

/** The body that creates or updates SpeciesAtRisk (PUT replaces every field). */
export interface SpeciesAtRiskCreate {
  individuals_counted: number;
  invasive: string;
  kingdom: string;
  last_year: number;
  legally_protected: string;
  records: number;
  records_with_count: number;
  red_list_category: string;
  scientific_name: string;
  squares_occupied: number;
  status: string;
  threatened: string;
}

/** Filters of GET /speciesatrisk/search/: text matches a substring, any other value exactly. */
export interface SpeciesAtRiskSearch {
  individuals_counted?: number;
  invasive?: string;
  kingdom?: string;
  last_year?: number;
  legally_protected?: string;
  records?: number;
  records_with_count?: number;
  red_list_category?: string;
  scientific_name?: string;
  squares_occupied?: number;
  status?: string;
  threatened?: string;
}

/** Taxon as every read returns it. */
export interface Taxon {
  id: number;
  kingdom: Kingdom | null;
  phylum: string | null;
  scientific_name: string;
  taxon_rank: TaxonRank | null;
}

/** The body that creates or updates Taxon (PUT replaces every field). */
export interface TaxonCreate {
  kingdom?: Kingdom | null;
  phylum?: string | null;
  scientific_name: string;
  taxon_rank?: TaxonRank | null;
  occurrences?: number[] | null;
  conservation_statuses?: number[] | null;
}

/** Taxon with its related records (GET /taxon/?detailed=true). */
export interface TaxonDetailed extends Taxon {
  conservation_statuses: ConservationStatus[];
  occurrences: Occurrence[];
}

/** Filters of GET /taxon/search/: text matches a substring, any other value exactly. */
export interface TaxonSearch {
  phylum?: string;
  scientific_name?: string;
}

/** YearSummary as every read returns it. */
export interface YearSummary {
  id: number;
  invasive_records: number;
  records: number;
  threatened_records: number;
  year: string;
}

/** The body that creates or updates YearSummary (PUT replaces every field). */
export interface YearSummaryCreate {
  invasive_records: number;
  records: number;
  threatened_records: number;
  year: string;
}

/** Filters of GET /yearsummary/search/: text matches a substring, any other value exactly. */
export interface YearSummarySearch {
  invasive_records?: number;
  records?: number;
  threatened_records?: number;
  year?: string;
}
