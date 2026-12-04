# LuxBiodiversity API

Generated from the domain model, like `api_contract.json` (the same facts, machine-readable) and the
frontend's typed client `src/api/generated/client.ts`. Regenerating the backend rewrites this file.

- Base URL: `VITE_API_URL` (default `http://localhost:8000`). Paths end with `/` except `/health` and `/statistics`.
- A relation is WRITTEN by its end name holding ids (`project: 3`, `tags: [1, 2]`) and READ back as a
  foreign-key column (`project_id`) on the record that holds it; lists of related records come from the
  relation routes or `?detailed=true`.
- Errors: a route's own error is `{"error": str, "message": str | object, "detail": str | object}` (show `detail`);
  request validation (422) is `{"detail": [{"loc": [..., field], "msg": str, "type": str}]}`;
  an unexpected failure is a plain-text 500 `Internal Server Error`.

## Enumerations

- `BasisOfRecord`: "HumanObservation" | "PreservedSpecimen"
- `Format`: "application_octet_stream" | "image_gif" | "image_jpeg" | "image_png"
- `IdentificationQualifier`: "Confirmation" | "Considered_Correct" | "Correct" | "Invalid" | "Observation" | "Original" | "Re_identification" | "Unconfirmed" | "Validation" | "cf" | "unknown"
- `IucnCategory`: "CR" | "EN" | "VU" | "NT" | "LC" | "RE" | "DD" | "NE" | "NA"
- `Kingdom`: "Animalia" | "Bacteria" | "Chromista" | "Fungi" | "Plantae" | "Protozoa" | "Viruses"
- `StatusScheme`: "ActionPlan" | "BirdDirective" | "Invasive" | "LegalProtection" | "Other" | "RedList"
- `TaxonRank`: "Family" | "Form" | "Genus" | "Kingdom" | "Order" | "Race" | "Section_Plants" | "Species" | "Species_Group" | "Species_Hybrid" | "Species_aggregate" | "Sub_Genus" | "Sub_Order" | "Sub_species" | "Variety" | "class_" | "phylum" | "subclass" | "subfamily"
- `VerbatimCoordinateSystem`: "LTLN" | "LUGR" | "LUX" | "UTM"

## ConservationStatus

- Primary key `id` (int); path parameter `conservationstatus_id` (int).
- Record (what reads return): `id` int, `category` "CR" | "EN" | "VU" | "NT" | "LC" | "RE" | "DD" | "NE" | "NA" | null, `label` str, `scheme` "ActionPlan" | "BirdDirective" | "Invasive" | "LegalProtection" | "Other" | "RedList"
- `ConservationStatusCreate` (POST and PUT body; PUT replaces every field): `category` ("CR" | "EN" | "VU" | "NT" | "LC" | "RE" | "DD" | "NE" | "NA", optional, nullable), `label` (str, required), `scheme` ("ActionPlan" | "BirdDirective" | "Invasive" | "LegalProtection" | "Other" | "RedList", required), `taxa` (int[], optional, nullable)
- `?detailed=true` adds: `taxa` Taxon[]

- `GET /conservationstatus/`; query `detailed` bool = false -> `ConservationStatus[]` (a JSON array); with `?detailed=true` each record also carries its relations (see the class)
- `GET /conservationstatus/count/` -> `{"count": int}`
- `GET /conservationstatus/paginated/`; query `skip` int = 0, `limit` int = 100, `detailed` bool = false -> `{"total": int, "skip": int, "limit": int, "data": ConservationStatus[]}`; with `detailed=true` and relations each item of `data` is shaped like GET by id
- `GET /conservationstatus/search/`; query `label` str (substring match) -> `ConservationStatus[]` (a JSON array)
- `GET /conservationstatus/{conservationstatus_id}/` -> `{"conservationstatus": ConservationStatus, "taxon_ids": int[]}` (the record is under `"conservationstatus"`)
- `POST /conservationstatus/`; body `ConservationStatusCreate` -> `{"conservationstatus": ConservationStatus, "taxon_ids": int[]}` (the record is under `"conservationstatus"`)
- `POST /conservationstatus/bulk/`; body `ConservationStatusCreate[]` (a JSON array) -> `{"created_count": int, "created_ids": int[], "message": str}`
- `DELETE /conservationstatus/bulk/`; body `int[]` (a JSON array of ids) -> `{"deleted_count": int, "not_found": int[], "message": str}`
- `PUT /conservationstatus/{conservationstatus_id}/`; body `ConservationStatusCreate` -> `{"conservationstatus": ConservationStatus, "taxon_ids": int[]}` (the record is under `"conservationstatus"`)
- `DELETE /conservationstatus/{conservationstatus_id}/` -> `ConservationStatus` record
- `POST /conservationstatus/{conservationstatus_id}/taxa/{taxon_id}/` -> `{"message": str}`
- `DELETE /conservationstatus/{conservationstatus_id}/taxa/{taxon_id}/` -> `{"message": str}`
- `GET /conservationstatus/{conservationstatus_id}/taxa/` -> `{"conservationstatus_id": id, "taxa_count": int, "taxa": Taxon[]}`

## Dataset

- Primary key `id` (int); path parameter `dataset_id` (int).
- Record (what reads return): `id` int, `dataset_id` str, `dataset_name` str
- `DatasetCreate` (POST and PUT body; PUT replaces every field): `dataset_id` (str, required), `dataset_name` (str, required), `occurrences` (int[], optional, nullable)
- `?detailed=true` adds: `occurrences` Occurrence[]

- `GET /dataset/`; query `detailed` bool = false -> `Dataset[]` (a JSON array); with `?detailed=true` each record also carries its relations (see the class)
- `GET /dataset/count/` -> `{"count": int}`
- `GET /dataset/paginated/`; query `skip` int = 0, `limit` int = 100, `detailed` bool = false -> `{"total": int, "skip": int, "limit": int, "data": Dataset[]}`; with `detailed=true` and relations each item of `data` is shaped like GET by id
- `GET /dataset/search/`; query `dataset_id` str (substring match), `dataset_name` str (substring match) -> `Dataset[]` (a JSON array)
- `GET /dataset/{dataset_id}/` -> `{"dataset": Dataset, "occurrences_ids": int[]}` (the record is under `"dataset"`)
- `POST /dataset/`; body `DatasetCreate` -> `{"dataset": Dataset, "occurrences_ids": int[]}` (the record is under `"dataset"`)
- `POST /dataset/bulk/`; body `DatasetCreate[]` (a JSON array) -> `{"created_count": int, "created_ids": int[], "message": str}`
- `DELETE /dataset/bulk/`; body `int[]` (a JSON array of ids) -> `{"deleted_count": int, "not_found": int[], "message": str}`
- `PUT /dataset/{dataset_id}/`; body `DatasetCreate` -> `{"dataset": Dataset, "occurrences_ids": int[]}` (the record is under `"dataset"`)
- `DELETE /dataset/{dataset_id}/` -> `Dataset` record
- `GET /dataset/{dataset_id}/occurrences/` -> `{"dataset_id": id, "occurrences_count": int, "occurrences": Occurrence[]}`

## DatasetSummary

- Primary key `id` (int); path parameter `datasetsummary_id` (int).
- Record (what reads return): `id` int, `dataset_name` str, `first_year` int, `last_year` int, `records` int
- `DatasetSummaryCreate` (POST and PUT body; PUT replaces every field): `dataset_name` (str, required), `first_year` (int, required), `last_year` (int, required), `records` (int, required)

- `GET /datasetsummary/` -> `DatasetSummary[]` (a JSON array)
- `GET /datasetsummary/count/` -> `{"count": int}`
- `GET /datasetsummary/paginated/`; query `skip` int = 0, `limit` int = 100, `detailed` bool = false -> `{"total": int, "skip": int, "limit": int, "data": DatasetSummary[]}`; with `detailed=true` and relations each item of `data` is shaped like GET by id
- `GET /datasetsummary/search/`; query `dataset_name` str (substring match), `first_year` int, `last_year` int, `records` int -> `DatasetSummary[]` (a JSON array)
- `GET /datasetsummary/{datasetsummary_id}/` -> `{"datasetsummary": DatasetSummary}` (the record is under `"datasetsummary"`)
- `POST /datasetsummary/`; body `DatasetSummaryCreate` -> `DatasetSummary` record
- `POST /datasetsummary/bulk/`; body `DatasetSummaryCreate[]` (a JSON array) -> `{"created_count": int, "created_ids": int[], "message": str}`
- `DELETE /datasetsummary/bulk/`; body `int[]` (a JSON array of ids) -> `{"deleted_count": int, "not_found": int[], "message": str}`
- `PUT /datasetsummary/{datasetsummary_id}/`; body `DatasetSummaryCreate` -> `DatasetSummary` record
- `DELETE /datasetsummary/{datasetsummary_id}/` -> `DatasetSummary` record

## Event

- Primary key `id` (int); path parameter `event_id` (int).
- Record (what reads return): `id` int, `event_date` date, `event_id` str, `event_remarks` str | null, `habitat` str | null, `parent_event_id` str | null, `sampling_protocol` str | null, `verbatim_event_date` str
- `EventCreate` (POST and PUT body; PUT replaces every field): `event_date` (date, required), `event_id` (str, required), `event_remarks` (str, optional, nullable), `habitat` (str, optional, nullable), `parent_event_id` (str, optional, nullable), `sampling_protocol` (str, optional, nullable), `verbatim_event_date` (str, required), `occurrences` (int[], optional, nullable)
- `?detailed=true` adds: `occurrences` Occurrence[]

- `GET /event/`; query `detailed` bool = false -> `Event[]` (a JSON array); with `?detailed=true` each record also carries its relations (see the class)
- `GET /event/count/` -> `{"count": int}`
- `GET /event/paginated/`; query `skip` int = 0, `limit` int = 100, `detailed` bool = false -> `{"total": int, "skip": int, "limit": int, "data": Event[]}`; with `detailed=true` and relations each item of `data` is shaped like GET by id
- `GET /event/search/`; query `event_id` str (substring match), `event_remarks` str (substring match), `habitat` str (substring match), `parent_event_id` str (substring match), `sampling_protocol` str (substring match), `verbatim_event_date` str (substring match) -> `Event[]` (a JSON array)
- `GET /event/{event_id}/` -> `{"event": Event, "occurrences_ids": int[]}` (the record is under `"event"`)
- `POST /event/`; body `EventCreate` -> `{"event": Event, "occurrences_ids": int[]}` (the record is under `"event"`)
- `POST /event/bulk/`; body `EventCreate[]` (a JSON array) -> `{"created_count": int, "created_ids": int[], "message": str}`
- `DELETE /event/bulk/`; body `int[]` (a JSON array of ids) -> `{"deleted_count": int, "not_found": int[], "message": str}`
- `PUT /event/{event_id}/`; body `EventCreate` -> `{"event": Event, "occurrences_ids": int[]}` (the record is under `"event"`)
- `DELETE /event/{event_id}/` -> `Event` record
- `GET /event/{event_id}/occurrences/` -> `{"event_id": id, "occurrences_count": int, "occurrences": Occurrence[]}`

## KingdomSummary

- Primary key `id` (int); path parameter `kingdomsummary_id` (int).
- Record (what reads return): `id` int, `kingdom` str, `records` int, `taxa` int
- `KingdomSummaryCreate` (POST and PUT body; PUT replaces every field): `kingdom` (str, required), `records` (int, required), `taxa` (int, required)

- `GET /kingdomsummary/` -> `KingdomSummary[]` (a JSON array)
- `GET /kingdomsummary/count/` -> `{"count": int}`
- `GET /kingdomsummary/paginated/`; query `skip` int = 0, `limit` int = 100, `detailed` bool = false -> `{"total": int, "skip": int, "limit": int, "data": KingdomSummary[]}`; with `detailed=true` and relations each item of `data` is shaped like GET by id
- `GET /kingdomsummary/search/`; query `kingdom` str (substring match), `records` int, `taxa` int -> `KingdomSummary[]` (a JSON array)
- `GET /kingdomsummary/{kingdomsummary_id}/` -> `{"kingdomsummary": KingdomSummary}` (the record is under `"kingdomsummary"`)
- `POST /kingdomsummary/`; body `KingdomSummaryCreate` -> `KingdomSummary` record
- `POST /kingdomsummary/bulk/`; body `KingdomSummaryCreate[]` (a JSON array) -> `{"created_count": int, "created_ids": int[], "message": str}`
- `DELETE /kingdomsummary/bulk/`; body `int[]` (a JSON array of ids) -> `{"deleted_count": int, "not_found": int[], "message": str}`
- `PUT /kingdomsummary/{kingdomsummary_id}/`; body `KingdomSummaryCreate` -> `KingdomSummary` record
- `DELETE /kingdomsummary/{kingdomsummary_id}/` -> `KingdomSummary` record

## Location

- Primary key `id` (int); path parameter `location_id` (int).
- Record (what reads return): `id` int, `decimal_latitude` float, `decimal_longitude` float, `geodetic_datum` str, `locality` str | null, `verbatim_coordinate_system` "LTLN" | "LUGR" | "LUX" | "UTM" | null, `verbatim_coordinates` str | null, `verbatim_locality` str | null
- `LocationCreate` (POST and PUT body; PUT replaces every field): `decimal_latitude` (float, required), `decimal_longitude` (float, required), `geodetic_datum` (str, required), `locality` (str, optional, nullable), `verbatim_coordinate_system` ("LTLN" | "LUGR" | "LUX" | "UTM", optional, nullable), `verbatim_coordinates` (str, optional, nullable), `verbatim_locality` (str, optional, nullable), `occurrences` (int[], optional, nullable)
- `?detailed=true` adds: `occurrences` Occurrence[]

- `GET /location/`; query `detailed` bool = false -> `Location[]` (a JSON array); with `?detailed=true` each record also carries its relations (see the class)
- `GET /location/count/` -> `{"count": int}`
- `GET /location/paginated/`; query `skip` int = 0, `limit` int = 100, `detailed` bool = false -> `{"total": int, "skip": int, "limit": int, "data": Location[]}`; with `detailed=true` and relations each item of `data` is shaped like GET by id
- `GET /location/search/`; query `decimal_latitude` float, `decimal_longitude` float, `geodetic_datum` str (substring match), `locality` str (substring match), `verbatim_coordinates` str (substring match), `verbatim_locality` str (substring match) -> `Location[]` (a JSON array)
- `GET /location/{location_id}/` -> `{"location": Location, "occurrences_ids": int[]}` (the record is under `"location"`)
- `POST /location/`; body `LocationCreate` -> `{"location": Location, "occurrences_ids": int[]}` (the record is under `"location"`)
- `POST /location/bulk/`; body `LocationCreate[]` (a JSON array) -> `{"created_count": int, "created_ids": int[], "message": str}`
- `DELETE /location/bulk/`; body `int[]` (a JSON array of ids) -> `{"deleted_count": int, "not_found": int[], "message": str}`
- `PUT /location/{location_id}/`; body `LocationCreate` -> `{"location": Location, "occurrences_ids": int[]}` (the record is under `"location"`)
- `DELETE /location/{location_id}/` -> `Location` record
- `GET /location/{location_id}/occurrences/` -> `{"location_id": id, "occurrences_count": int, "occurrences": Occurrence[]}`

## MapCell

- Primary key `id` (int); path parameter `mapcell_id` (int).
- Record (what reads return): `id` int, `invasive_records` int, `label` str, `latitude` float, `longitude` float, `records` int, `threatened_records` int
- `MapCellCreate` (POST and PUT body; PUT replaces every field): `invasive_records` (int, required), `label` (str, required), `latitude` (float, required), `longitude` (float, required), `records` (int, required), `threatened_records` (int, required)

- `GET /mapcell/` -> `MapCell[]` (a JSON array)
- `GET /mapcell/count/` -> `{"count": int}`
- `GET /mapcell/paginated/`; query `skip` int = 0, `limit` int = 100, `detailed` bool = false -> `{"total": int, "skip": int, "limit": int, "data": MapCell[]}`; with `detailed=true` and relations each item of `data` is shaped like GET by id
- `GET /mapcell/search/`; query `invasive_records` int, `label` str (substring match), `latitude` float, `longitude` float, `records` int, `threatened_records` int -> `MapCell[]` (a JSON array)
- `GET /mapcell/{mapcell_id}/` -> `{"mapcell": MapCell}` (the record is under `"mapcell"`)
- `POST /mapcell/`; body `MapCellCreate` -> `MapCell` record
- `POST /mapcell/bulk/`; body `MapCellCreate[]` (a JSON array) -> `{"created_count": int, "created_ids": int[], "message": str}`
- `DELETE /mapcell/bulk/`; body `int[]` (a JSON array of ids) -> `{"deleted_count": int, "not_found": int[], "message": str}`
- `PUT /mapcell/{mapcell_id}/`; body `MapCellCreate` -> `MapCell` record
- `DELETE /mapcell/{mapcell_id}/` -> `MapCell` record

## Multimedia

- Primary key `id` (int); path parameter `multimedia_id` (int).
- Record (what reads return): `id` int, `creator` str | null, `identifier` str, `multimedia_format` "application_octet_stream" | "image_gif" | "image_jpeg" | "image_png", `multimedia_license` str | null, `multimedia_type` str, `publisher` str | null, `references` str, `rights_holder` str | null, `title` str, `occurrence_id` int
- `MultimediaCreate` (POST and PUT body; PUT replaces every field): `creator` (str, optional, nullable), `identifier` (str, required), `multimedia_format` ("application_octet_stream" | "image_gif" | "image_jpeg" | "image_png", required), `multimedia_license` (str, optional, nullable), `multimedia_type` (str, required), `publisher` (str, optional, nullable), `references` (str, required), `rights_holder` (str, optional, nullable), `title` (str, required), `occurrence` (int, required)
- `?detailed=true` adds: `occurrence` Occurrence | null

- `GET /multimedia/`; query `detailed` bool = false -> `Multimedia[]` (a JSON array); with `?detailed=true` each record also carries its relations (see the class)
- `GET /multimedia/count/` -> `{"count": int}`
- `GET /multimedia/paginated/`; query `skip` int = 0, `limit` int = 100, `detailed` bool = false -> `{"total": int, "skip": int, "limit": int, "data": Multimedia[]}`; with `detailed=true` and relations each item of `data` is shaped like GET by id
- `GET /multimedia/search/`; query `creator` str (substring match), `identifier` str (substring match), `multimedia_license` str (substring match), `multimedia_type` str (substring match), `publisher` str (substring match), `references` str (substring match), `rights_holder` str (substring match), `title` str (substring match) -> `Multimedia[]` (a JSON array)
- `GET /multimedia/{multimedia_id}/` -> `{"multimedia": Multimedia}` (the record is under `"multimedia"`)
- `POST /multimedia/`; body `MultimediaCreate` -> `Multimedia` record
- `POST /multimedia/bulk/`; body `MultimediaCreate[]` (a JSON array) -> `{"created_count": int, "created_ids": int[], "message": str}`
- `DELETE /multimedia/bulk/`; body `int[]` (a JSON array of ids) -> `{"deleted_count": int, "not_found": int[], "message": str}`
- `PUT /multimedia/{multimedia_id}/`; body `MultimediaCreate` -> `Multimedia` record
- `DELETE /multimedia/{multimedia_id}/` -> `Multimedia` record

## Occurrence

- Primary key `id` (int); path parameter `occurrence_id` (int).
- Record (what reads return): `id` int, `associated_sequences` str | null, `basis_of_record` "HumanObservation" | "PreservedSpecimen", `catalog_number` str | null, `collection_id` str | null, `dynamic_properties` str | null, `identification_qualifier` "Confirmation" | "Considered_Correct" | "Correct" | "Invalid" | "Observation" | "Original" | "Re_identification" | "Unconfirmed" | "Validation" | "cf" | "unknown" | null, `identification_remarks` str | null, `identified_by` str | null, `identified_by_id` str | null, `material_sample_id` str | null, `occurrence_id` str, `occurrence_remarks` str | null, `organism_quantity` str | null, `organism_quantity_type` str | null, `other_catalog_numbers` str | null, `preparations` str | null, `record_number` str | null, `recorded_by` str | null, `recorded_by_id` str | null, `type_status` str | null, `dataset_id` int | null, `event_id` int | null, `location_id` int | null, `taxon_id` int | null
- `OccurrenceCreate` (POST and PUT body; PUT replaces every field): `associated_sequences` (str, optional, nullable), `basis_of_record` ("HumanObservation" | "PreservedSpecimen", required), `catalog_number` (str, optional, nullable), `collection_id` (str, optional, nullable), `dynamic_properties` (str, optional, nullable), `identification_qualifier` ("Confirmation" | "Considered_Correct" | "Correct" | "Invalid" | "Observation" | "Original" | "Re_identification" | "Unconfirmed" | "Validation" | "cf" | "unknown", optional, nullable), `identification_remarks` (str, optional, nullable), `identified_by` (str, optional, nullable), `identified_by_id` (str, optional, nullable), `material_sample_id` (str, optional, nullable), `occurrence_id` (str, required), `occurrence_remarks` (str, optional, nullable), `organism_quantity` (str, optional, nullable), `organism_quantity_type` (str, optional, nullable), `other_catalog_numbers` (str, optional, nullable), `preparations` (str, optional, nullable), `record_number` (str, optional, nullable), `recorded_by` (str, optional, nullable), `recorded_by_id` (str, optional, nullable), `type_status` (str, optional, nullable), `dataset` (int, optional, nullable), `event` (int, optional, nullable), `location` (int, optional, nullable), `multimedias` (int[], optional, nullable), `taxon` (int, optional, nullable)
- `?detailed=true` adds: `dataset` Dataset | null, `event` Event | null, `location` Location | null, `taxon` Taxon | null, `multimedias` Multimedia[]

- `GET /occurrence/`; query `detailed` bool = false -> `Occurrence[]` (a JSON array); with `?detailed=true` each record also carries its relations (see the class)
- `GET /occurrence/count/` -> `{"count": int}`
- `GET /occurrence/paginated/`; query `skip` int = 0, `limit` int = 100, `detailed` bool = false -> `{"total": int, "skip": int, "limit": int, "data": Occurrence[]}`; with `detailed=true` and relations each item of `data` is shaped like GET by id
- `GET /occurrence/search/`; query `associated_sequences` str (substring match), `catalog_number` str (substring match), `collection_id` str (substring match), `dynamic_properties` str (substring match), `identification_remarks` str (substring match), `identified_by` str (substring match), `identified_by_id` str (substring match), `material_sample_id` str (substring match), `occurrence_id` str (substring match), `occurrence_remarks` str (substring match), `organism_quantity` str (substring match), `organism_quantity_type` str (substring match), `other_catalog_numbers` str (substring match), `preparations` str (substring match), `record_number` str (substring match), `recorded_by` str (substring match), `recorded_by_id` str (substring match), `type_status` str (substring match) -> `Occurrence[]` (a JSON array)
- `GET /occurrence/{occurrence_id}/` -> `{"occurrence": Occurrence, "multimedias_ids": int[]}` (the record is under `"occurrence"`)
- `POST /occurrence/`; body `OccurrenceCreate` -> `{"occurrence": Occurrence, "multimedias_ids": int[]}` (the record is under `"occurrence"`)
- `POST /occurrence/bulk/`; body `OccurrenceCreate[]` (a JSON array) -> `{"created_count": int, "created_ids": int[], "message": str}`
- `DELETE /occurrence/bulk/`; body `int[]` (a JSON array of ids) -> `{"deleted_count": int, "not_found": int[], "message": str}`
- `PUT /occurrence/{occurrence_id}/`; body `OccurrenceCreate` -> `{"occurrence": Occurrence, "multimedias_ids": int[]}` (the record is under `"occurrence"`)
- `DELETE /occurrence/{occurrence_id}/` -> `Occurrence` record
- `GET /occurrence/{occurrence_id}/multimedias/` -> `{"occurrence_id": id, "multimedias_count": int, "multimedias": Multimedia[]}`

## SpeciesAtRisk

- Primary key `id` (int); path parameter `speciesatrisk_id` (int).
- Record (what reads return): `id` int, `individuals_counted` int, `invasive` str, `kingdom` str, `last_year` int, `legally_protected` str, `records` int, `records_with_count` int, `red_list_category` str, `scientific_name` str, `squares_occupied` int, `status` str, `threatened` str
- `SpeciesAtRiskCreate` (POST and PUT body; PUT replaces every field): `individuals_counted` (int, required), `invasive` (str, required), `kingdom` (str, required), `last_year` (int, required), `legally_protected` (str, required), `records` (int, required), `records_with_count` (int, required), `red_list_category` (str, required), `scientific_name` (str, required), `squares_occupied` (int, required), `status` (str, required), `threatened` (str, required)

- `GET /speciesatrisk/` -> `SpeciesAtRisk[]` (a JSON array)
- `GET /speciesatrisk/count/` -> `{"count": int}`
- `GET /speciesatrisk/paginated/`; query `skip` int = 0, `limit` int = 100, `detailed` bool = false -> `{"total": int, "skip": int, "limit": int, "data": SpeciesAtRisk[]}`; with `detailed=true` and relations each item of `data` is shaped like GET by id
- `GET /speciesatrisk/search/`; query `individuals_counted` int, `invasive` str (substring match), `kingdom` str (substring match), `last_year` int, `legally_protected` str (substring match), `records` int, `records_with_count` int, `red_list_category` str (substring match), `scientific_name` str (substring match), `squares_occupied` int, `status` str (substring match), `threatened` str (substring match) -> `SpeciesAtRisk[]` (a JSON array)
- `GET /speciesatrisk/{speciesatrisk_id}/` -> `{"speciesatrisk": SpeciesAtRisk}` (the record is under `"speciesatrisk"`)
- `POST /speciesatrisk/`; body `SpeciesAtRiskCreate` -> `SpeciesAtRisk` record
- `POST /speciesatrisk/bulk/`; body `SpeciesAtRiskCreate[]` (a JSON array) -> `{"created_count": int, "created_ids": int[], "message": str}`
- `DELETE /speciesatrisk/bulk/`; body `int[]` (a JSON array of ids) -> `{"deleted_count": int, "not_found": int[], "message": str}`
- `PUT /speciesatrisk/{speciesatrisk_id}/`; body `SpeciesAtRiskCreate` -> `SpeciesAtRisk` record
- `DELETE /speciesatrisk/{speciesatrisk_id}/` -> `SpeciesAtRisk` record

## Taxon

- Primary key `id` (int); path parameter `taxon_id` (int).
- Record (what reads return): `id` int, `kingdom` "Animalia" | "Bacteria" | "Chromista" | "Fungi" | "Plantae" | "Protozoa" | "Viruses" | null, `phylum` str | null, `scientific_name` str, `taxon_rank` "Family" | "Form" | "Genus" | "Kingdom" | "Order" | "Race" | "Section_Plants" | "Species" | "Species_Group" | "Species_Hybrid" | "Species_aggregate" | "Sub_Genus" | "Sub_Order" | "Sub_species" | "Variety" | "class_" | "phylum" | "subclass" | "subfamily" | null
- `TaxonCreate` (POST and PUT body; PUT replaces every field): `kingdom` ("Animalia" | "Bacteria" | "Chromista" | "Fungi" | "Plantae" | "Protozoa" | "Viruses", optional, nullable), `phylum` (str, optional, nullable), `scientific_name` (str, required), `taxon_rank` ("Family" | "Form" | "Genus" | "Kingdom" | "Order" | "Race" | "Section_Plants" | "Species" | "Species_Group" | "Species_Hybrid" | "Species_aggregate" | "Sub_Genus" | "Sub_Order" | "Sub_species" | "Variety" | "class_" | "phylum" | "subclass" | "subfamily", optional, nullable), `occurrences` (int[], optional, nullable), `conservation_statuses` (int[], optional, nullable)
- `?detailed=true` adds: `conservation_statuses` ConservationStatus[], `occurrences` Occurrence[]

- `GET /taxon/`; query `detailed` bool = false -> `Taxon[]` (a JSON array); with `?detailed=true` each record also carries its relations (see the class)
- `GET /taxon/count/` -> `{"count": int}`
- `GET /taxon/paginated/`; query `skip` int = 0, `limit` int = 100, `detailed` bool = false -> `{"total": int, "skip": int, "limit": int, "data": Taxon[]}`; with `detailed=true` and relations each item of `data` is shaped like GET by id
- `GET /taxon/search/`; query `phylum` str (substring match), `scientific_name` str (substring match) -> `Taxon[]` (a JSON array)
- `GET /taxon/{taxon_id}/` -> `{"taxon": Taxon, "conservationstatus_ids": int[], "occurrences_ids": int[]}` (the record is under `"taxon"`)
- `POST /taxon/`; body `TaxonCreate` -> `{"taxon": Taxon, "conservationstatus_ids": int[], "occurrences_ids": int[]}` (the record is under `"taxon"`)
- `POST /taxon/bulk/`; body `TaxonCreate[]` (a JSON array) -> `{"created_count": int, "created_ids": int[], "message": str}`
- `DELETE /taxon/bulk/`; body `int[]` (a JSON array of ids) -> `{"deleted_count": int, "not_found": int[], "message": str}`
- `PUT /taxon/{taxon_id}/`; body `TaxonCreate` -> `{"taxon": Taxon, "conservationstatus_ids": int[], "occurrences_ids": int[]}` (the record is under `"taxon"`)
- `DELETE /taxon/{taxon_id}/` -> `Taxon` record
- `POST /taxon/{taxon_id}/conservation_statuses/{conservationstatus_id}/` -> `{"message": str}`
- `DELETE /taxon/{taxon_id}/conservation_statuses/{conservationstatus_id}/` -> `{"message": str}`
- `GET /taxon/{taxon_id}/conservation_statuses/` -> `{"taxon_id": id, "conservation_statuses_count": int, "conservation_statuses": ConservationStatus[]}`
- `GET /taxon/{taxon_id}/occurrences/` -> `{"taxon_id": id, "occurrences_count": int, "occurrences": Occurrence[]}`

## YearSummary

- Primary key `id` (int); path parameter `yearsummary_id` (int).
- Record (what reads return): `id` int, `invasive_records` int, `records` int, `threatened_records` int, `year` str
- `YearSummaryCreate` (POST and PUT body; PUT replaces every field): `invasive_records` (int, required), `records` (int, required), `threatened_records` (int, required), `year` (str, required)

- `GET /yearsummary/` -> `YearSummary[]` (a JSON array)
- `GET /yearsummary/count/` -> `{"count": int}`
- `GET /yearsummary/paginated/`; query `skip` int = 0, `limit` int = 100, `detailed` bool = false -> `{"total": int, "skip": int, "limit": int, "data": YearSummary[]}`; with `detailed=true` and relations each item of `data` is shaped like GET by id
- `GET /yearsummary/search/`; query `invasive_records` int, `records` int, `threatened_records` int, `year` str (substring match) -> `YearSummary[]` (a JSON array)
- `GET /yearsummary/{yearsummary_id}/` -> `{"yearsummary": YearSummary}` (the record is under `"yearsummary"`)
- `POST /yearsummary/`; body `YearSummaryCreate` -> `YearSummary` record
- `POST /yearsummary/bulk/`; body `YearSummaryCreate[]` (a JSON array) -> `{"created_count": int, "created_ids": int[], "message": str}`
- `DELETE /yearsummary/bulk/`; body `int[]` (a JSON array of ids) -> `{"deleted_count": int, "not_found": int[], "message": str}`
- `PUT /yearsummary/{yearsummary_id}/`; body `YearSummaryCreate` -> `YearSummary` record
- `DELETE /yearsummary/{yearsummary_id}/` -> `YearSummary` record

## System

- `GET /` -> `{"name": str, "version": str, "status": str}`
- `GET /health` -> `{"status": str, "timestamp": str, "database": str}`
- `GET /statistics` -> `{"<class>_count": int, ..., "total_entities": int}`
