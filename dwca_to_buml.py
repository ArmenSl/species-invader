"""Darwin Core Archive -> B-UML importer.

A Darwin Core Archive (DwC-A) is the exchange format of GBIF: a folder or zip
with a ``meta.xml`` descriptor, an ``eml.xml`` metadata file, one *core* data
file (usually occurrences) and optional *extension* files (multimedia, ...).

``dwca_to_buml`` reads the descriptor and the data and builds a BESSER
``DomainModel``:

* the core row type becomes a class (``Occurrence``);
* the columns that the Darwin Core standard assigns to a shared entity
  (Event, Location, Taxon, Dataset) are moved to their own class, linked to
  the core class with a many-to-one association;
* each extension becomes a class linked one-to-many to the core class;
* attribute types (integer, float, date, string) and optionality are read
  from the data, and controlled-vocabulary columns with a small set of values
  become enumerations;
* every attribute keeps the URI of its Darwin Core term in its metadata.

It also returns a *mapping* (plain dict, JSON-serialisable) that says which
column of which file feeds which attribute, so the data can be loaded into
whatever is generated from the model (see ``dwca_load.py``).

Usage::

    python dwca_to_buml.py data/obs --out out/obs
"""
from __future__ import annotations

import argparse
import json
import keyword
import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator, Optional

from besser.BUML.metamodel.structural import (
    BinaryAssociation, Class, Constraint, DateType, DomainModel, Enumeration,
    EnumerationLiteral, FloatType, IntegerType, Metadata, Multiplicity,
    Property, StringType,
)

DWC_TEXT_NS = "{http://rs.tdwg.org/dwc/text/}"
EML_TITLE = re.compile(r"<title[^>]*>([^<]+)</title>")

# Darwin Core terms that describe an entity shared by many occurrences.
# Terms that are not listed stay on the core class.
SHARED_ENTITIES: dict[str, list[str]] = {
    "Dataset": ["datasetID", "datasetName"],
    "Event": [
        "eventID", "parentEventID", "eventType", "fieldNumber", "eventDate", "eventTime",
        "startDayOfYear", "endDayOfYear", "year", "month", "day", "verbatimEventDate",
        "habitat", "samplingProtocol", "sampleSizeValue", "sampleSizeUnit",
        "samplingEffort", "fieldNotes", "eventRemarks",
    ],
    "Location": [
        "locationID", "higherGeographyID", "higherGeography", "continent", "waterBody",
        "islandGroup", "island", "country", "countryCode", "stateProvince", "county",
        "municipality", "locality", "verbatimLocality", "minimumElevationInMeters",
        "maximumElevationInMeters", "verbatimElevation", "verticalDatum",
        "minimumDepthInMeters", "maximumDepthInMeters", "verbatimDepth",
        "locationAccordingTo", "locationRemarks", "decimalLatitude", "decimalLongitude",
        "geodeticDatum", "coordinateUncertaintyInMeters", "coordinatePrecision",
        "verbatimCoordinates", "verbatimLatitude", "verbatimLongitude",
        "verbatimCoordinateSystem", "verbatimSRS", "footprintWKT", "footprintSRS",
        "georeferencedBy", "georeferencedDate", "georeferenceProtocol",
        "georeferenceSources", "georeferenceRemarks",
    ],
    "Taxon": [
        "taxonID", "scientificNameID", "acceptedNameUsageID", "parentNameUsageID",
        "originalNameUsageID", "nameAccordingToID", "namePublishedInID", "taxonConceptID",
        "scientificName", "acceptedNameUsage", "parentNameUsage", "originalNameUsage",
        "nameAccordingTo", "namePublishedIn", "namePublishedInYear", "higherClassification",
        "kingdom", "phylum", "class", "order", "superfamily", "family", "subfamily",
        "tribe", "subtribe", "genus", "genericName", "subgenus", "infragenericEpithet",
        "specificEpithet", "infraspecificEpithet", "cultivarEpithet", "taxonRank",
        "verbatimTaxonRank", "scientificNameAuthorship", "vernacularName",
        "nomenclaturalCode", "taxonomicStatus", "nomenclaturalStatus", "taxonRemarks",
    ],
}
TERM_ENTITY = {term: entity for entity, terms in SHARED_ENTITIES.items() for term in terms}
# The term that identifies a shared entity; without it, the whole row of
# that entity's columns is the key.
ENTITY_KEY = {"Dataset": "datasetID", "Event": "eventID", "Location": "locationID", "Taxon": "taxonID"}

# Terms for which Darwin Core recommends a controlled vocabulary: only these
# may become enumerations (a free-text column with few values stays text).
VOCABULARY_TERMS = {
    "basisOfRecord", "type", "format", "organismQuantityType", "sex", "lifeStage",
    "reproductiveCondition", "establishmentMeans", "degreeOfEstablishment", "pathway",
    "occurrenceStatus", "identificationQualifier", "identificationVerificationStatus",
    "typeStatus", "kingdom", "taxonRank", "taxonomicStatus", "nomenclaturalCode",
    "nomenclaturalStatus", "continent", "countryCode", "geodeticDatum",
    "verbatimCoordinateSystem", "sampleSizeUnit", "eventType",
}

# A tagged list inside dwc:dynamicProperties, e.g.
#   Taxon status for Luxembourg: ["Intégralement protégé","Endangered - IUCN (2001)"]
# can be lifted into its own class. Each label is sorted into a scheme by the
# first matching pattern (labels are those used by the MNHNL; extend as needed).
STATUS_SCHEMES: list[tuple[str, str]] = [
    ("RedList", r"IUCN|Extinct|^R - |Extremely rare|Vorwarnliste"),
    ("LegalProtection", r"prot[ée]g[ée]"),
    ("BirdDirective", r"Bird directive"),
    ("ActionPlan", r"PNPN"),
]
STATUS_OTHER = "Other"


def classify_status(label: str) -> str:
    for scheme, pattern in STATUS_SCHEMES:
        if re.search(pattern, label, re.IGNORECASE):
            return scheme
    return STATUS_OTHER


def canonical_name(scientific_name: str) -> Optional[str]:
    """Genus and species of a scientific name, without the author ("Procyon lotor")."""
    parts = scientific_name.replace("\u00d7", " ").split()
    if len(parts) < 2 or not parts[1][:1].islower():
        return None
    return f"{parts[0]} {parts[1]}".lower()


# IUCN Red List categories, by code and by the wording used in status labels
IUCN_CATEGORIES = {
    "CR": "Critically endangered", "EN": "Endangered", "VU": "Vulnerable", "NT": "Near threatened",
    "LC": "Least concern", "RE": "Regionally extinct", "DD": "Data deficient", "NE": "Not evaluated",
    "NA": "Not applicable",
}
_IUCN_WORDING = [("CR", r"critically endangered"), ("EN", r"endangered"), ("VU", r"vulnerable"),
                 ("NT", r"near threatened"), ("LC", r"least concern"), ("RE", r"regional(ly)? extinct"),
                 ("DD", r"data deficient"), ("NE", r"not evaluated")]


def iucn_category(label: str) -> Optional[str]:
    """The IUCN category a status label states, if any ("Endangered - IUCN (2001)" -> "EN")."""
    for code, pattern in _IUCN_WORDING:
        if re.search(pattern, label, re.IGNORECASE):
            return code
    return None


def checklist_entries(archive: str | Path, category_term: Optional[str] = None) -> dict[str, Optional[str]]:
    """Canonical names (accepted names and synonyms) listed by a checklist archive.

    With ``category_term`` (e.g. ``"threatStatus"``), each name comes with the
    value of that column, read from the core file or from an extension.
    """
    root = open_archive(archive)
    files = read_descriptor(root)
    core = files[0]
    column = next((f.index for f in core.fields if f.name == "scientificName"), None)
    if column is None:
        raise ValueError(f"{root} has no scientificName column: not a checklist")
    category_of: dict[str, str] = {}
    category_index = None
    if category_term:
        holder = next((f for f in files if any(x.name == category_term for x in f.fields)), None)
        if holder is None:
            raise ValueError(f"{root} has no {category_term} column")
        index = next(x.index for x in holder.fields if x.name == category_term)
        if holder.is_core:
            category_index = index
        else:
            category_of = {row[holder.id_index]: row[index].strip() for row in holder.rows(root)}
    entries: dict[str, Optional[str]] = {}
    for row in core.rows(root):
        name = canonical_name(row[column])
        if name is None:
            continue
        if not category_term:
            entries[name] = None
        else:
            value = row[category_index].strip() if category_index is not None else category_of.get(row[core.id_index], "")
            if value:
                entries.setdefault(name, value)
    return entries


def checklist_label(checklist: dict, category: Optional[str]) -> str:
    """Label of the status a checklist gives: its own label, plus the category when it has one."""
    if not category:
        return checklist["label"]
    name = IUCN_CATEGORIES.get(category)
    return f"{checklist['label']}: {name} ({category})" if name else f"{checklist['label']}: {category}"


def parse_tagged_list(text: str, tag: str) -> list[str]:
    """Return the labels of ``<tag>: [..json list..]`` found in ``text``."""
    start = text.find(tag)
    if start < 0:
        return []
    opening = text.find("[", start)
    closing = text.find("]", opening)
    if opening < 0 or closing < 0:
        return []
    try:
        values = json.loads(text[opening:closing + 1])
    except ValueError:
        return []
    return [str(v).strip() for v in values if str(v).strip()]


DATE_RE = re.compile(r"^\d{4}-\d{1,2}-\d{1,2}$")
INT_RE = re.compile(r"^-?\d+$")
FLOAT_RE = re.compile(r"^-?\d+([.,]\d+)?([eE]-?\d+)?$")
ENUM_VALUE_MAX_LEN = 40


# --------------------------------------------------------------------------
# Reading the archive
# --------------------------------------------------------------------------
@dataclass
class DwcField:
    index: int
    term: str            # full URI
    name: str            # local name of the term, e.g. "eventDate"


@dataclass
class DwcFile:
    row_type: str        # local name of the row type, e.g. "Occurrence"
    location: str
    delimiter: str
    quote: str
    header_lines: int
    encoding: str
    id_index: Optional[int]
    fields: list[DwcField] = field(default_factory=list)
    is_core: bool = False

    def rows(self, root: Path) -> Iterator[list[str]]:
        """Yield the data rows as lists of strings, padded to the declared width."""
        width = max([f.index for f in self.fields] + [self.id_index or 0]) + 1
        with open(root / self.location, encoding=self.encoding, newline="") as handle:
            for number, line in enumerate(handle):
                if number < self.header_lines:
                    continue
                cells = line.rstrip("\r\n").split(self.delimiter)
                if self.quote:
                    cells = [c[1:-1] if len(c) > 1 and c[0] == c[-1] == self.quote else c for c in cells]
                if len(cells) < width:
                    cells += [""] * (width - len(cells))
                yield cells


def _local(uri: str) -> str:
    return re.split(r"[/#]", uri.rstrip("/"))[-1]


def _unescape(text: str) -> str:
    return text.replace("\\t", "\t").replace("\\n", "\n").replace("\\r", "\r")


def open_archive(path: str | Path) -> Path:
    """Return the folder of the archive, unzipping it next to the zip if needed."""
    path = Path(path)
    if path.is_dir():
        return path
    target = path.with_suffix("")
    with zipfile.ZipFile(path) as archive:
        for member in archive.namelist():           # refuse paths that leave the folder
            if Path(member).is_absolute() or ".." in Path(member).parts:
                raise ValueError(f"Unsafe path in archive: {member}")
        archive.extractall(target)
    return target


def read_metadata(root: Path) -> dict:
    """Who published the archive and under which terms, from its ``eml.xml``."""
    path = Path(root) / "eml.xml"
    if not path.exists():
        return {"title": Path(root).name}
    text = path.read_text(encoding="utf-8", errors="replace")

    def first(pattern: str) -> Optional[str]:
        match = re.search(pattern, text, re.DOTALL)
        return " ".join(match.group(1).split()) if match and match.group(1).strip() else None

    identifiers = re.findall(r"<alternateIdentifier>\s*([^<]+?)\s*</alternateIdentifier>", text)
    gbif_key = next((i for i in identifiers if re.fullmatch(r"[0-9a-f-]{36}", i)), None)
    return {
        "title": first(r"<title[^>]*>([^<]+)</title>") or Path(root).name,
        "publisher": first(r"<organizationName>([^<]+)</organizationName>"),
        "license": first(r"<citetitle>([^<]+)</citetitle>"),
        "license_url": first(r'<ulink url="([^"]+)"'),
        "published": first(r"<pubDate>([^<]+)</pubDate>"),
        "source_url": next((i for i in identifiers if i.startswith("http")), None),
        "gbif_url": f"https://www.gbif.org/dataset/{gbif_key}" if gbif_key else None,
    }


def read_descriptor(root: Path) -> list[DwcFile]:
    """Parse ``meta.xml``: the core file first, then the extensions."""
    tree = ET.parse(root / "meta.xml")
    files: list[DwcFile] = []
    for node in tree.getroot():
        kind = node.tag.replace(DWC_TEXT_NS, "")
        if kind not in ("core", "extension"):
            continue
        id_node = node.find(f"{DWC_TEXT_NS}id" if kind == "core" else f"{DWC_TEXT_NS}coreid")
        dwc_file = DwcFile(
            row_type=_local(node.get("rowType", kind)),
            location=node.find(f"{DWC_TEXT_NS}files/{DWC_TEXT_NS}location").text.strip(),
            delimiter=_unescape(node.get("fieldsTerminatedBy", ",")),
            quote=node.get("fieldsEnclosedBy", '"'),
            header_lines=int(node.get("ignoreHeaderLines", "0")),
            encoding=node.get("encoding", "UTF-8"),
            id_index=int(id_node.get("index")) if id_node is not None else None,
            is_core=kind == "core",
        )
        for f in node.findall(f"{DWC_TEXT_NS}field"):
            if f.get("index") is None:      # constant value for all rows: no column
                continue
            dwc_file.fields.append(DwcField(int(f.get("index")), f.get("term"), _local(f.get("term"))))
        dwc_file.fields.sort(key=lambda x: x.index)
        files.append(dwc_file)
    files.sort(key=lambda x: not x.is_core)
    if not files or not files[0].is_core:
        raise ValueError("meta.xml declares no core file")
    return files


# --------------------------------------------------------------------------
# Profiling the columns
# --------------------------------------------------------------------------
@dataclass
class ColumnProfile:
    filled: int = 0
    empty: int = 0
    is_int: bool = True
    is_float: bool = True
    is_date: bool = True
    short: bool = True
    values: Optional[set] = field(default_factory=set)   # None once too many

    def see(self, value: str, enum_max: int) -> None:
        if not value:
            self.empty += 1
            return
        self.filled += 1
        if self.is_int and not INT_RE.match(value):
            self.is_int = False
        if self.is_float and not FLOAT_RE.match(value):
            self.is_float = False
        if self.is_date and not DATE_RE.match(value):
            self.is_date = False
        if self.values is not None:
            self.values.add(value)
            if len(self.values) > enum_max:
                self.values = None
        if len(value) > ENUM_VALUE_MAX_LEN:
            self.short = False

    def kind(self, name: str) -> str:
        """One of: int, float, date, enum, str."""
        if not self.filled:
            return "str"
        if name.endswith("ID") or name.endswith("Number") or name.endswith("Numbers"):
            return "str"                                   # identifiers are never numbers
        if self.is_int:
            return "int"
        if self.is_float:
            return "float"
        if self.is_date:
            return "date"
        if name in VOCABULARY_TERMS and self.values is not None and len(self.values) >= 2 and self.short:
            return "enum"
        return "str"


def profile(dwc_file: DwcFile, roots: list[Path], enum_max: int) -> dict[int, ColumnProfile]:
    profiles = {f.index: ColumnProfile() for f in dwc_file.fields}
    for root in roots:
        for row in dwc_file.rows(root):
            for index, column in profiles.items():
                column.see(row[index].strip(), enum_max)
    return profiles


# --------------------------------------------------------------------------
# Names
# --------------------------------------------------------------------------
def snake(name: str) -> str:
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", "_", name)
    return re.sub(r"\W+", "_", text).strip("_").lower()


def pascal(name: str) -> str:
    return "".join(part[:1].upper() + part[1:] for part in re.split(r"[\W_]+", name) if part)


def attribute_name(term: str, owner: str) -> str:
    name = snake(term)
    if keyword.iskeyword(name) or name in ("id", "type", "format", "order", "license"):
        name = f"{snake(owner)}_{name}"                    # e.g. taxon_class, multimedia_type
    return name


def literal_name(value: str, taken: set[str]) -> str:
    name = re.sub(r"\W+", "_", value).strip("_") or "value"
    if name[0].isdigit():
        name = "v_" + name
    if keyword.iskeyword(name):                            # e.g. the taxon rank "class"
        name += "_"
    base, n = name, 2
    while name in taken:
        name, n = f"{base}_{n}", n + 1
    taken.add(name)
    return name


# --------------------------------------------------------------------------
# Building the model
# --------------------------------------------------------------------------
def dwca_to_buml(path: str | Path | list, model_name: Optional[str] = None, split_entities: bool = True,
                 enum_max: int = 20, status_property: Optional[str] = None,
                 checklists: Optional[list[dict]] = None) -> tuple[DomainModel, dict]:
    """Build a B-UML ``DomainModel`` from a Darwin Core Archive.

    Args:
        path: the archive, as a zip file or as an unzipped folder. A list of
            archives that share the same descriptor gives one model for all of
            them (types and enumerations are read from all the data).
        model_name: name of the model; by default the title in ``eml.xml``.
        split_entities: move the Event, Location, Taxon and Dataset columns of
            the core file into their own classes (default). ``False`` keeps one
            flat class per file, exactly as in the archive.
        enum_max: a controlled-vocabulary column (``VOCABULARY_TERMS``) with
            between 2 and ``enum_max`` distinct short values becomes an enumeration.

        status_property: label of a tagged list inside ``dynamicProperties``
            (e.g. ``"Taxon status for Luxembourg"``). Its values become a
            ``ConservationStatus`` class linked many-to-many to ``Taxon`` (or to
            the core class when entities are not split).

        checklists: other archives whose core is a list of taxa (a GBIF
            checklist). Each is ``{"label": ..., "scheme": ..., "archive": ...}``:
            the taxa it names get one more ``ConservationStatus`` with that label.
            With ``"category_term"`` (e.g. ``"threatStatus"``) there is one status
            per value of that column, so each taxon gets its own category.

    Returns:
        ``(model, mapping)`` where ``mapping`` describes, for each class, the
        file and the columns its attributes come from.
    """
    roots = [open_archive(p) for p in (path if isinstance(path, (list, tuple)) else [path])]
    root = roots[0]
    files = read_descriptor(root)
    signature = [(f.location, [(x.index, x.term) for x in f.fields]) for f in files]
    for other in roots[1:]:
        if [(f.location, [(x.index, x.term) for x in f.fields]) for f in read_descriptor(other)] != signature:
            raise ValueError(f"{other} does not have the same files and columns as {root}")
    title = None
    if (root / "eml.xml").exists():
        match = EML_TITLE.search((root / "eml.xml").read_text(encoding="utf-8", errors="replace"))
        title = match.group(1).strip() if match else None
    if len(roots) > 1 and not model_name:
        title = None
    model_name = model_name or pascal(title or root.name) or "DarwinCoreArchive"

    types: set = set()
    associations: set = set()
    constraints: set = set()
    mapping = {"model": model_name, "title": title, "archives": [str(r) for r in roots], "classes": []}
    enum_names: set[str] = set()
    core_class: Optional[Class] = None
    core_name = ""

    for dwc_file in files:
        profiles = profile(dwc_file, roots, enum_max)
        file_class = pascal(dwc_file.row_type)
        # group the columns by the class that will own them
        groups: dict[str, list[DwcField]] = {file_class: []}
        for f in dwc_file.fields:
            owner = TERM_ENTITY.get(f.name, file_class) if (split_entities and dwc_file.is_core) else file_class
            groups.setdefault(owner, []).append(f)

        built: dict[str, Class] = {}
        for owner, fields in groups.items():
            attributes, columns = set(), []
            for f in fields:
                column = profiles[f.index]
                kind = column.kind(f.name)
                name = attribute_name(f.name, owner)
                literals = None
                if kind == "enum":
                    taken: set[str] = set()
                    literals = {value: literal_name(value, taken) for value in sorted(column.values)}
                    enum_name = pascal(f.name)
                    if enum_name in enum_names or enum_name in groups:
                        enum_name = f"{owner}{enum_name}"
                    enum_names.add(enum_name)
                    attr_type = Enumeration(
                        name=enum_name,
                        literals={EnumerationLiteral(name=lit) for lit in literals.values()},
                        metadata=Metadata(description=f"Values found in column {f.name}", uri=f.term),
                    )
                    types.add(attr_type)
                else:
                    attr_type = {"int": IntegerType, "float": FloatType, "date": DateType}.get(kind, StringType)
                attributes.add(Property(
                    name=name, type=attr_type, is_optional=column.empty > 0 or column.filled == 0,
                    metadata=Metadata(uri=f.term, synonyms=[f.name]),
                ))
                columns.append({"index": f.index, "term": f.name, "attribute": name, "kind": kind,
                                **({"literals": literals} if literals else {})})
            cls = Class(name=owner, attributes=attributes, metadata=Metadata(
                description=f"Darwin Core {owner}, imported from {dwc_file.location}"))
            built[owner] = cls
            types.add(cls)
            entry = {"class": owner, "file": dwc_file.location, "columns": columns,
                     "role": "core" if (dwc_file.is_core and owner == file_class) else
                             "shared" if dwc_file.is_core else "extension"}
            if entry["role"] == "shared":
                key_term = ENTITY_KEY.get(owner)
                entry["key"] = [c["index"] for c in columns if c["term"] == key_term] or [c["index"] for c in columns]
            mapping["classes"].append(entry)

        main = built[file_class]
        if dwc_file.is_core:
            core_class, core_name = main, file_class
            mapping["classes"][[e["class"] for e in mapping["classes"]].index(file_class)]["id_index"] = dwc_file.id_index
            for owner, cls in built.items():
                if cls is main:
                    continue
                # many occurrences share one event / location / taxon / dataset
                one = Property(name=snake(owner), type=cls, multiplicity=Multiplicity(0, 1))
                many = Property(name=snake(file_class) + "s", type=main, multiplicity=Multiplicity(0, "*"))
                associations.add(BinaryAssociation(name=f"{file_class}_{owner}", ends={one, many}))
                _entry(mapping, owner)["link"] = {"from": file_class, "end": one.name}
        else:
            # each extension row belongs to exactly one core row
            one = Property(name=snake(core_name), type=core_class, multiplicity=Multiplicity(1, 1))
            many = Property(name=snake(file_class) + "s", type=main, multiplicity=Multiplicity(0, "*"))
            associations.add(BinaryAssociation(name=f"{core_name}_{file_class}", ends={one, many}))
            entry = _entry(mapping, file_class)
            entry["coreid_index"] = dwc_file.id_index
            entry["link"] = {"to": core_name, "end": one.name}

    # a tagged list in dynamicProperties becomes a class of its own
    core_entry = next(e for e in mapping["classes"] if e["role"] == "core")
    source = next((f for f in files[0].fields if f.name == "dynamicProperties"), None)
    checklists = checklists or []
    if (status_property and source is not None) or checklists:
        labels: set[str] = set()
        if status_property and source is not None:
            for archive in roots:
                for row in files[0].rows(archive):
                    labels.update(parse_tagged_list(row[source.index], status_property))
        if labels or checklists:
            described = {label: {"scheme": classify_status(label), "category": iucn_category(label)}
                         for label in sorted(labels)}
            for c in checklists:
                categories = sorted({v for v in checklist_entries(c["archive"], c.get("category_term")).values()},
                                    key=lambda v: v or "")
                for category in categories:
                    described[checklist_label(c, category)] = {
                        "scheme": pascal(c["scheme"]),
                        "category": category if category in IUCN_CATEGORIES else None}
            schemes = sorted({d["scheme"] for d in described.values()} | {STATUS_OTHER})
            category_enum = Enumeration(name="IucnCategory",
                                        literals={EnumerationLiteral(name=code) for code in IUCN_CATEGORIES},
                                        metadata=Metadata(description="IUCN Red List category: " + ", ".join(
                                            f"{code} = {name}" for code, name in IUCN_CATEGORIES.items())))
            scheme_enum = Enumeration(name="StatusScheme", literals={EnumerationLiteral(name=s) for s in schemes},
                                      metadata=Metadata(description="Kind of list a conservation status comes from"))
            status_class = Class(name="ConservationStatus", attributes={
                Property(name="label", type=StringType),
                Property(name="scheme", type=scheme_enum),
                Property(name="category", type=category_enum, is_optional=True),
            }, metadata=Metadata(description="Status of a taxon: from dynamicProperties and from checklists"))
            owner = next((t for t in types if isinstance(t, Class) and t.name == "Taxon"), core_class)
            statuses = Property(name="conservation_statuses", type=status_class, multiplicity=Multiplicity(0, "*"))
            holders = Property(name="taxa" if owner.name == "Taxon" else snake(owner.name) + "s", type=owner,
                               multiplicity=Multiplicity(0, "*"))
            types.update({scheme_enum, category_enum, status_class})
            associations.add(BinaryAssociation(name=f"{owner.name}_ConservationStatus", ends={statuses, holders}))
            mapping["classes"].append({
                "class": "ConservationStatus", "file": files[0].location, "role": "tags", "columns": [],
                "source_index": source.index if (status_property and source is not None) else None,
                "property": status_property, "attach": owner.name,
                "labels": described,
                "checklists": [{"label": c["label"], "archive": str(c["archive"]),
                                "category_term": c.get("category_term")} for c in checklists],
            })

    # coordinates, when present, must be valid WGS84 values
    for entry in mapping["classes"]:
        names = {c["term"]: c for c in entry["columns"]}
        for term, low, high in (("decimalLatitude", -90, 90), ("decimalLongitude", -180, 180)):
            column = names.get(term)
            if column and column["kind"] in ("int", "float"):
                cls = next(t for t in types if isinstance(t, Class) and t.name == entry["class"])
                attr = column["attribute"]
                constraints.add(Constraint(
                    name=f"{entry['class']}_{attr}_range", context=cls, language="OCL",
                    expression=f"context {cls.name} inv {attr}_range: self.{attr} >= {low}.0 and self.{attr} <= {high}.0",
                ))

    model = DomainModel(name=model_name, types=types, associations=associations, constraints=constraints,
                        metadata=Metadata(description=title or "Imported from " + ", ".join(r.name for r in roots)))
    result = model.validate(raise_exception=False)
    if result.get("errors"):
        raise ValueError("The imported model is not valid: " + "; ".join(result["errors"]))
    mapping["warnings"] = result.get("warnings", [])
    return model, mapping


def _entry(mapping: dict, class_name: str) -> dict:
    return next(e for e in mapping["classes"] if e["class"] == class_name)


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(description="Import a Darwin Core Archive as a B-UML model.")
    parser.add_argument("archive", nargs="+", help="zip file or unzipped folder; several archives with the same columns give one model")
    parser.add_argument("--out", default="out", help="output folder (default: out)")
    parser.add_argument("--name", help="model name (default: the title in eml.xml)")
    parser.add_argument("--flat", action="store_true", help="one class per file, no Event/Location/Taxon split")
    parser.add_argument("--enum-max", type=int, default=20)
    parser.add_argument("--status-property", help='tagged list in dynamicProperties to lift into a ConservationStatus class, e.g. "Taxon status for Luxembourg"')
    parser.add_argument("--checklist", nargs=3, action="append", default=[], metavar=("SCHEME", "LABEL", "ARCHIVE"),
                        help="a checklist archive whose taxa get the status LABEL, e.g. Invasive \"EU list\" data/unionlist; "
                             "write ARCHIVE as path@term (e.g. data/redlist@threatStatus) for one status per value of that column")
    args = parser.parse_args()

    model, mapping = dwca_to_buml(args.archive, args.name, split_entities=not args.flat, enum_max=args.enum_max,
                                  status_property=args.status_property,
                                  checklists=[{"scheme": s, "label": l, "archive": a.split("@")[0],
                                               "category_term": a.split("@")[1] if "@" in a else None}
                                              for s, l, a in args.checklist])
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    from besser.utilities.buml_code_builder import domain_model_to_code
    domain_model_to_code(model, str(out / "model.py"))
    (out / "mapping.json").write_text(json.dumps(mapping, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"Model '{model.name}'")
    for cls in sorted(model.get_classes(), key=lambda c: c.name):
        print(f"  class {cls.name}: {len(cls.attributes)} attributes")
    for enum in sorted(model.get_enumerations(), key=lambda e: e.name):
        print(f"  enum  {enum.name}: {len(enum.literals)} literals")
    for assoc in sorted(model.associations, key=lambda a: a.name):
        print(f"  assoc {assoc.name}")
    for warning in mapping["warnings"]:
        print("  warning:", warning)
    print(f"Wrote {out / 'model.py'} and {out / 'mapping.json'}")


if __name__ == "__main__":
    main()
