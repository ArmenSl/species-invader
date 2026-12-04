# Data model of the species database (SQLite)

Each class of the BESSER domain model is one table, named like the class in lower case. Every table has an integer primary key `id`. Enumeration columns store the literal name as text.

## Table `conservationstatus` (class ConservationStatus). Status of a taxon: from dynamicProperties and from checklists
- `category`: IucnCategory, may be NULL
- `label`: str
- `scheme`: StatusScheme

## Table `dataset` (class Dataset). Darwin Core Dataset, imported from occurrence.txt
- `dataset_id`: str
- `dataset_name`: str

## Table `datasetsummary` (class DatasetSummary). A dataset inside the archives, with its number of records. Derived from the occurrences; filled by app/fill_summaries.py.
- `dataset_name`: str
- `first_year`: int
- `last_year`: int
- `records`: int

## Table `event` (class Event). Darwin Core Event, imported from occurrence.txt
- `event_date`: date
- `event_id`: str
- `event_remarks`: str, may be NULL
- `habitat`: str, may be NULL
- `parent_event_id`: str, may be NULL
- `sampling_protocol`: str, may be NULL
- `verbatim_event_date`: str

## Table `kingdomsummary` (class KingdomSummary). Records per kingdom. Derived from the occurrences; filled by app/fill_summaries.py.
- `kingdom`: str
- `records`: int
- `taxa`: int

## Table `location` (class Location). Darwin Core Location, imported from occurrence.txt
- `decimal_latitude`: float
- `decimal_longitude`: float
- `geodetic_datum`: str
- `locality`: str, may be NULL
- `verbatim_coordinate_system`: VerbatimCoordinateSystem, may be NULL
- `verbatim_coordinates`: str, may be NULL
- `verbatim_locality`: str, may be NULL

## Table `mapcell` (class MapCell). Records in a square of about 2 km. Derived from the occurrences; filled by app/fill_summaries.py.
- `invasive_records`: int
- `label`: str
- `latitude`: float
- `longitude`: float
- `records`: int
- `threatened_records`: int

## Table `multimedia` (class Multimedia). Darwin Core Multimedia, imported from multimedia.txt
- `creator`: str, may be NULL
- `identifier`: str
- `multimedia_format`: Format
- `multimedia_license`: str, may be NULL
- `multimedia_type`: str
- `publisher`: str, may be NULL
- `references`: str
- `rights_holder`: str, may be NULL
- `title`: str

## Table `occurrence` (class Occurrence). Darwin Core Occurrence, imported from occurrence.txt
- `associated_sequences`: str, may be NULL
- `basis_of_record`: BasisOfRecord
- `catalog_number`: str, may be NULL
- `collection_id`: str, may be NULL
- `dynamic_properties`: str, may be NULL
- `identification_qualifier`: IdentificationQualifier, may be NULL
- `identification_remarks`: str, may be NULL
- `identified_by`: str, may be NULL
- `identified_by_id`: str, may be NULL
- `material_sample_id`: str, may be NULL
- `occurrence_id`: str
- `occurrence_remarks`: str, may be NULL
- `organism_quantity`: str, may be NULL
- `organism_quantity_type`: str, may be NULL
- `other_catalog_numbers`: str, may be NULL
- `preparations`: str, may be NULL
- `record_number`: str, may be NULL
- `recorded_by`: str, may be NULL
- `recorded_by_id`: str, may be NULL
- `type_status`: str, may be NULL

## Table `speciesatrisk` (class SpeciesAtRisk). A threatened, protected or invasive taxon with its number of records. Derived from the occurrences; filled by app/fill_summaries.py.
- `individuals_counted`: int
- `invasive`: str
- `kingdom`: str
- `last_year`: int
- `legally_protected`: str
- `records`: int
- `records_with_count`: int
- `red_list_category`: str
- `scientific_name`: str
- `squares_occupied`: int
- `status`: str
- `threatened`: str

## Table `taxon` (class Taxon). Darwin Core Taxon, imported from occurrence.txt
- `kingdom`: Kingdom, may be NULL
- `phylum`: str, may be NULL
- `scientific_name`: str
- `taxon_rank`: TaxonRank, may be NULL

## Table `yearsummary` (class YearSummary). Records per year. Derived from the occurrences; filled by app/fill_summaries.py.
- `invasive_records`: int
- `records`: int
- `threatened_records`: int
- `year`: str

## Relationships (how to join)
- `occurrence.dataset_id` -> `dataset.id` (each Occurrence has at most one Dataset)
- `occurrence.event_id` -> `event.id` (each Occurrence has at most one Event)
- `occurrence.location_id` -> `location.id` (each Occurrence has at most one Location)
- `multimedia.occurrence_id` -> `occurrence.id` (each Multimedia has at most one Occurrence)
- `occurrence.taxon_id` -> `taxon.id` (each Occurrence has at most one Taxon)
- ConservationStatus many-to-many Taxon: join table `taxon_conservationstatus` or `conservationstatus_taxon` with integer columns `conservation_statuses` (-> conservationstatus.id) and `taxa` (-> taxon.id)

The taxon/status join table is `taxon_conservationstatus(conservation_statuses, taxa)`.

## Enumerations (allowed values)
- BasisOfRecord: HumanObservation, PreservedSpecimen
- Format: application_octet_stream, image_gif, image_jpeg, image_png
- IdentificationQualifier: Confirmation, Considered_Correct, Correct, Invalid, Observation, Original, Re_identification, Unconfirmed, Validation, cf, unknown
- IucnCategory: CR, DD, EN, LC, NA, NE, NT, RE, VU
- Kingdom: Animalia, Bacteria, Chromista, Fungi, Plantae, Protozoa, Viruses
- StatusScheme: ActionPlan, BirdDirective, Invasive, LegalProtection, Other, RedList
- TaxonRank: Family, Form, Genus, Kingdom, Order, Race, Section_Plants, Species, Species_Group, Species_Hybrid, Species_aggregate, Sub_Genus, Sub_Order, Sub_species, Variety, class_, phylum, subclass, subfamily
- VerbatimCoordinateSystem: LTLN, LUGR, LUX, UTM

## Things to know
- One row of `occurrence` is one record (a sighting or a specimen) of a taxon, at a location, during an event, from a dataset.
- Dates are in `event.event_date` as text 'YYYY-MM-DD'; use strftime('%Y', event_date) for the year. Some old records carry the placeholder year 1800. Compare dates with full dates (event_date >= '2020-01-01') or compare strftime('%Y', event_date) >= '2020'; never event_date >= '2020' (the column has numeric affinity, so a bare year is compared as a number and matches every row).
- The records of the current year are incomplete: the export stops early in 2026.
- Coordinates are in `location.decimal_latitude` / `decimal_longitude` (WGS84); place names in `location.verbatim_locality`.
- Who recorded it: `occurrence.recorded_by`.
- PRESENCE and ABUNDANCE are different things; never mix them.
  PRESENCE = where and when a species was found: COUNT(*) of occurrence rows (records), COUNT(DISTINCT 2 km square) (squares occupied: ROUND(decimal_latitude / 0.02) and ROUND(decimal_longitude / 0.02)), number of years with a record. One record means 'seen here on that day', whether it was 1 animal or 500.
  ABUNDANCE = how many individuals: `occurrence.organism_quantity` (text) with `organism_quantity_type` (Individuals, Adult, Adult male, Juvenile, ...). Only about 44% of the records carry a number (none of the iNaturalist and naturgucker records, all of the Observation.org ones). A value is a usable count only when it is all digits: o.organism_quantity GLOB '[0-9]*' AND o.organism_quantity NOT GLOB '*[^0-9]*', then CAST(o.organism_quantity AS INTEGER). Other values are codes or ranges ('v', 'z', '2-5') and must be left out. For abundance use SUM for totals, and prefer the average or median count per counted record when comparing years or places, because the number of counted records changes. Always report how many records had a count (coverage).
- In `speciesatrisk`: records and squares_occupied are presence; individuals_counted is the sum of the numeric counts and records_with_count is how many records had one.
- A taxon is THREATENED when one of its statuses has `conservationstatus.category` IN ('VU','EN','CR'). INVASIVE means a status with `scheme = 'Invasive'` (the EU list of invasive alien species of Union concern). Legally protected means `scheme = 'LegalProtection'`.
- Statuses come from several lists (museum labels dated 2001-2011, the 2025 Red List of vascular plants, the EU invasive list); `conservationstatus.label` says which.
- `kingdom` values include Animalia, Plantae, Fungi.
- Sources (`dataset.dataset_name`): the museum's and the water agency's datasets, plus three citizen-science datasets fetched from GBIF: 'iNaturalist Research-grade Observations', 'Observation.org, Nature data from around the World' and 'NABU|naturgucker' (about half of all records, mostly since 2018). The same sighting can be on two platforms, and citizen science follows where people walk; compare years with care. Licence and rights holder of each citizen-science record are in `occurrence.dynamic_properties` ('License: CC BY-NC 4.0 <url>; Rights holder: ...').
- In `speciesatrisk` the columns threatened, invasive and legally_protected hold the text 'yes' or 'no'; `status` says the same in words (e.g. 'Threatened (EN, VU) · protected'), as the Notebook table shows it.
- Ready-made summaries: `yearsummary` (records per year since 1950), `speciesatrisk` (threatened, protected or invasive taxa with their number of records), `datasetsummary`, `kingdomsummary`, `mapcell` (records per 2 km square).

## Example queries
```sql
-- records of one species per year
SELECT strftime('%Y', e.event_date) AS year, COUNT(*) FROM occurrence o JOIN taxon t ON t.id = o.taxon_id
JOIN event e ON e.id = o.event_id WHERE t.scientific_name LIKE '%Procyon lotor%' GROUP BY 1 ORDER BY 1;
-- most recorded threatened species
SELECT t.scientific_name, COUNT(*) AS records FROM occurrence o JOIN taxon t ON t.id = o.taxon_id
WHERE t.id IN (SELECT tc.taxa FROM taxon_conservationstatus tc JOIN conservationstatus s
               ON s.id = tc.conservation_statuses WHERE s.category IN ('VU','EN','CR'))
GROUP BY t.id ORDER BY records DESC LIMIT 10;
-- statuses of a species
SELECT s.label, s.scheme, s.category FROM taxon t JOIN taxon_conservationstatus tc ON tc.taxa = t.id
JOIN conservationstatus s ON s.id = tc.conservation_statuses WHERE t.scientific_name LIKE '%Milvus milvus%';
```