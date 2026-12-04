"""Introduce a species: what an invasive species would find at a point of Luxembourg.

Read-only endpoints under ``/explorer/api/introduce``, used by ``static/introduce.html``:

* ``GET /candidates`` - the species of the EU list of invasive alien species of Union
  concern, with names, group, records in Luxembourg, whether GloBI knows their diet and a
  "worth testing" flag with its reason.
* ``GET /assess?species=&lat=&lon=&radius_km=`` - known prey recorded within the radius,
  the nearest existing record of the species, competitors, predators and diseases nearby,
  and the establishment indicator.
* ``GET /timeline?species=|taxon_id=[&lat=&lon=&radius_km=]`` - records per year and 2 km
  square from 1950 (``year_squares``, summed over a year range by the page), totals per year
  and per 5-year period, current statuses and a trend summary.

Data: the museum records in the generated database (read only, raw SQL through the
generated ``get_db`` session) and ``traits/traits.json`` built by ``traits/build_traits.py``
from GloBI (interactions) and GBIF (records in LU and neighbouring countries).

Matching GloBI names to our taxa
    Our taxon names carry authors ("Procyon lotor (Linnaeus, 1758)"); we compare on
    "Genus species" (subspecies fold into their species). A GloBI target given only as a
    genus matches every taxon of that genus in our data (kingdom must agree when GloBI's
    path names one) and is flagged ``match = "genus"``. Targets above genus (family, class)
    are not matched; they are returned as ``broad_diet``.

Establishment indicator (0-100; an indicator for discussion, not a probability)
    indicator = 100 * sum(w_i * v_i) / sum(w_i), over the components that apply; each v_i is in [0, 1].

    =========  ======  ==================================================================
    component  weight  value v
    =========  ======  ==================================================================
    prey       35      min(1, P / 15), P = S + G / 2: S = known prey species recorded within
                       the radius, G = prey that GloBI names only as a genus with at least
                       one species of that genus recorded within the radius (each genus
                       counts once, however many of its species are here). Left out when
                       GloBI has no diet for the species, and for plants and algae.
    proximity  25      1 if the species was recorded within the radius, otherwise
                       exp(-(d - r) / 15 km), d = distance to the nearest record in our
                       data; 0 if it was never recorded here.
    climate    25      share of LU, BE, DE, FR, NL with at least 10 GBIF records of the
                       species: a rough proxy for a climate it already copes with nearby.
    competition 8      1 - min(1, C / 10), C = competitors recorded within the radius.
    predators   7      1 - min(1, K / 10), K = known predator species (GloBI) recorded within
                       the radius. Left out when GloBI knows no predator of the species.
    =========  ======  ==================================================================

    Records reflect where people looked, not where species live: few records within the
    radius means little is known there. The response returns the number of records of
    all species within the radius so the page can say so.

Competitors (kept simple on purpose)
    1. Another species of the EU list recorded within the radius that is in the same group
       (mammal, crustacean, plant, ...) or shares at least 5 known prey species (GloBI) making up
       at least 10% of the shorter of the two diets.
    2. A species of the same genus recorded within the radius (a close relative: likely similar
       food and shelter), for example the red squirrel for the grey squirrel.

Trend (timeline)
    For each 5-year period the share of surveyed 2 km squares (squares with any record of any
    species in the same area) where the taxon was recorded. The earliest period since 1950 with
    at least 3 records is compared to the latest complete period (2020-2024): a ratio of at
    least 1.5 is "expanding", at most 0.67 "thinning", otherwise "stable". Dividing by surveyed
    squares corrects only roughly for observation effort.

Presence and abundance are kept apart
    Presence is where and when a taxon was recorded: ``records``, ``squares`` (2 km squares
    occupied) and ``years_with_records``. Abundance is individuals counted: the sum of
    ``occurrence.organism_quantity`` over the records whose value is a plain number (all digits;
    codes and ranges such as 'v', 'z', '2-5' are left out), returned as ``individuals_counted``
    with ``records_with_count``. Only about half of the records carry a count, so an average
    (``individuals_per_counted_record``) is given only from 5 counted records up. A record count
    is never called abundance or population.

Where the point falls (``place`` in the assess response)
    The commune and canton (point in polygon), the nearest named watercourse with its distance (point to
    segment) and the Natura 2000 sites that contain the point, computed from the simplified GeoJSON layers in
    ``static/geo`` with a few lines of plain Python (no shapely at run time; the index is built once, on the
    first assessment). It is context only: the indicator's weights and score do not use it. Without the files
    the block is left out. ``/timeline`` also takes ``commune`` or ``river`` (names of ``geo_catalogue``) and
    then keeps the records whose location is tagged with it in ``location_geo`` (tools/geo_annotate.py).

Field evidence (``field_evidence`` in the assess response, only for species with a study)
    ``traits/field_studies.json`` holds published diet studies typed in by hand, keyed by the species' name.
    For a study that names prey taxa (raccoon: DNA in droppings, Dillen et al. 2026) each species-level row
    gets its share of the samples, whether it is recorded in Luxembourg, its records and 2 km squares, the
    squares it shares with the invasive species in Luxembourg (computed once per species and cached) and
    within the radius, its statuses and a photo. Prey of the GloBI list named at species level by a study
    carry ``field_study``. A study of food categories (raccoon dog) is returned as its table. Presence in
    droppings or stomachs is evidence of feeding, not a count of animals killed: the block says so. It is
    context only: the indicator does not use it.

Typical companions (``/companions?species=...``)
    Indicator species analysis (IndVal, Dufrêne & Legendre 1997, Ecological Monographs 67: 345-366) of the
    2 km squares where the species is already recorded in Luxembourg. Sites are the well-surveyed squares
    (at least 100 records); two groups: squares with the species, and the others. For every other taxon in at
    least 15 well-surveyed squares: fidelity B = share of the species' squares where it occurs, specificity
    A = B / (B + share of the other squares), IndVal = A x B, and p from 499 permutations of the group labels.
    Listed: p < 0.05, A >= 0.60 and B >= 0.50, by IndVal; when nothing passes, the top few with ``weak: true``. The
    presence matrix is built once per process from one GROUP BY on a read-only connection and rebuilt when
    the database file changes (mtime, size); results are cached per species. Co-occurrence, not impact.

No index is added: a bounding box on ``location`` (56k rows) is fast enough, then the existing
indexes on ``occurrence.location_id`` / ``taxon_id`` do the rest.
"""
from __future__ import annotations

import json
import math
import os
import re
import sqlite3
import threading
import unicodedata
import urllib.parse
import zlib
from collections import defaultdict
from functools import lru_cache
import functools
import threading


def _one_at_a_time(fn):
    """Let one caller at a time into an expensive, cached function. Without this, the visitors who arrive
    together after a restart each compute the same index or table at once (seen on the live site: seventeen
    simultaneous builds of the species index, the database connections exhausted, minutes of waiting)."""
    lock = threading.RLock()

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        with lock:
            return fn(*args, **kwargs)
    for name in ("cache_clear", "cache_info"):
        if hasattr(fn, name):
            setattr(wrapper, name, getattr(fn, name))
    return wrapper
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from database import get_db  # generated; explorer/app.py puts the backend folder on sys.path

router = APIRouter(prefix="/explorer/api/introduce", tags=["introduce"])

TRAITS_PATH = Path(__file__).resolve().parent.parent / "traits" / "traits.json"
FIELD_STUDIES_PATH = Path(__file__).resolve().parent.parent / "traits" / "field_studies.json"
THREATENED = {"VU", "EN", "CR"}
CELL = 0.02                      # degrees: the 2 km squares of the explorer map
PLACEHOLDER_YEAR = "1800"         # old records without a real date carry this year
INCOMPLETE_YEAR = 2026            # the current year: records still coming in
LATEST_COMPLETE = (2020, 2024)    # latest complete 5-year period
FIRST_MAP_YEAR = 1950             # the year range on the page starts here
# Luxembourg: records "in Luxembourg" are those in this box; drops are accepted with a margin.
LU_BOX = (49.44, 50.19, 5.73, 6.54)
DROP_BOX = (49.40, 50.23, 5.68, 6.58)   # the box plus about 4 km: a rectangle, not the border
EARTH_RADIUS_KM = 6371.0088
KM_PER_DEG = math.pi * EARTH_RADIUS_KM / 180   # same sphere as the haversine distances

GEO_DIR = Path(__file__).resolve().parent / "static" / "geo"   # communes, rivers, natura (tools/geo_fetch.py)
WATER_GROUPS = {"fish", "crustacean"}   # traits.json has no habitat field; these two groups live in water
WATER_NEAR_M = 250                      # the river corridor of tools/geo_annotate.py

WEIGHTS = {"prey": 35, "proximity": 25, "climate": 25, "competition": 8, "predators": 7}
PREY_SATURATION = 15
COMPETITION_SATURATION = 10
PREDATOR_SATURATION = 10


def _pressure_label(count: int, saturation: int, kind: str) -> str:
    """The indicator line for competitors or predators, saying what the count is: "No predators", "Few
    predators", "Some predators", "Many predators" (competition: "No", "Little", "Some", "Strong")."""
    share = count / saturation
    if kind == "competition":
        words = ("No competition", "Little competition", "Some competition", "Strong competition")
    else:
        words = ("No predators", "Few predators", "Some predators", "Many predators")
    return words[0] if count == 0 else words[1] if share <= 0.3 else words[2] if share < 1 else words[3]
COMPETITOR_MIN_SHARED = 5        # known prey species in common ...
COMPETITOR_MIN_OVERLAP = 0.10    # ... and at least 10% of the shorter diet
PROXIMITY_SCALE_KM = 15.0
NEIGHBOURS = ("LU", "BE", "DE", "FR", "NL")
# Individuals counted: organism_quantity when it is all digits; codes and ranges are left out
COUNT_SQL = ("CASE WHEN o.organism_quantity GLOB '[0-9]*' AND o.organism_quantity NOT GLOB '*[^0-9]*' "
             "THEN CAST(o.organism_quantity AS INTEGER) END")
MIN_COUNTED = 5                   # counted records needed before an average is shown
COUNTRY_NAMES = {"LU": "Luxembourg", "BE": "Belgium", "DE": "Germany", "FR": "France", "NL": "the Netherlands"}

GROUP_BY_TAXON = (  # first match in a GloBI path gives a readable group for a prey
    ("Mammalia", "mammal"), ("Aves", "bird"), ("Amphibia", "amphibian"), ("Reptilia", "reptile"),
    ("Squamata", "reptile"), ("Testudines", "reptile"), ("Actinopterygii", "fish"), ("Teleostei", "fish"),
    ("Insecta", "insect"), ("Arachnida", "spider or mite"), ("Malacostraca", "crustacean"),
    ("Branchiopoda", "crustacean"), ("Copepoda", "crustacean"), ("Gastropoda", "snail or slug"),
    ("Bivalvia", "mussel"), ("Clitellata", "worm"), ("Annelida", "worm"), ("Nematoda", "roundworm"),
    ("Myriapoda", "millipede or centipede"), ("Diplopoda", "millipede or centipede"),
    ("Fungi", "fungus"), ("Plantae", "plant"), ("Viridiplantae", "plant"), ("Tracheophyta", "plant"),
)


# ------------------------------------------------------------------ helpers

def _rows(db: Session, sql: str, params: dict | None = None) -> list[dict]:
    return [dict(row._mapping) for row in db.execute(text(sql), params or {})]


def _ascii(value: str) -> str:
    return unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode().replace("\xa0", " ")


_BINOMIAL = re.compile(r"^([A-Z][a-z]+)(?:\s+(?:x\s+|×\s+)?([a-z][a-z-]+))?")


def binomial(name: str) -> tuple[str, Optional[str]]:
    """(genus, 'Genus species' or None) of a scientific name with or without author."""
    match = _BINOMIAL.match(_ascii(name).strip())
    if not match:
        return "", None
    genus, epithet = match.groups()
    if epithet in ("sp", "spp", "cf", "aff", "ssp", "indet"):
        epithet = None                   # "Turdus sp." names a genus
    return genus, (f"{genus} {epithet}" if epithet else None)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def _circle(lat: float, lon: float, radius_km: float) -> tuple[str, dict]:
    """SQL condition on ``l`` for points within the radius: bounding box, then equirectangular distance."""
    kx = KM_PER_DEG * math.cos(math.radians(lat))
    dlat, dlon = radius_km / KM_PER_DEG, radius_km / kx
    sql = """l.decimal_latitude BETWEEN :lat0 AND :lat1 AND l.decimal_longitude BETWEEN :lon0 AND :lon1
             AND ((l.decimal_latitude - :clat) * :ky) * ((l.decimal_latitude - :clat) * :ky)
               + ((l.decimal_longitude - :clon) * :kx) * ((l.decimal_longitude - :clon) * :kx) <= :r2"""
    return sql, {"lat0": lat - dlat, "lat1": lat + dlat, "lon0": lon - dlon, "lon1": lon + dlon,
                 "clat": lat, "clon": lon, "ky": KM_PER_DEG, "kx": kx, "r2": radius_km * radius_km}


LU_SQL = "l.decimal_latitude BETWEEN :lu0 AND :lu1 AND l.decimal_longitude BETWEEN :lu2 AND :lu3"
LU_PARAMS = dict(zip(("lu0", "lu1", "lu2", "lu3"), LU_BOX))


def _year(date: Optional[str]) -> Optional[int]:
    if not date or str(date).startswith(PLACEHOLDER_YEAR):
        return None
    return int(str(date)[:4])


KINGDOM_HINTS = (("Animalia", "Animalia"), ("Metazoa", "Animalia"), ("Plantae", "Plantae"),
                 ("Viridiplantae", "Plantae"), ("Tracheophyta", "Plantae"), ("Fungi", "Fungi"),
                 ("Bacteria", "Bacteria"), ("Chromista", "Chromista"))


def _kingdom_of_path(path: Optional[str]) -> Optional[str]:
    parts = {p.strip() for p in path.split("|")} if path else set()
    return next((kingdom for hint, kingdom in KINGDOM_HINTS if hint in parts), None)


def _sentence(name: str) -> str:
    """Common names come in mixed case from the EU list ("axis deer", "Raccoon"): start with a capital."""
    return name[:1].upper() + name[1:] if name else name


def _group_of_path(path: Optional[str]) -> Optional[str]:
    if not path:
        return None
    parts = {p.strip() for p in path.split("|")}
    for taxon, group in GROUP_BY_TAXON:
        if taxon in parts:
            return group
    return None


# ------------------------------------------------------------------ cached data

@_one_at_a_time
@lru_cache(maxsize=1)
def traits() -> dict:
    if not TRAITS_PATH.exists():
        raise HTTPException(503, "traits/traits.json is missing: run traits/build_traits.py")
    document = json.loads(TRAITS_PATH.read_text(encoding="utf-8"))
    columns = document.get("target_columns", ["name", "rank", "records", "path"])
    for sp in document["species"]:
        for key in ("diet", "predators", "parasites"):
            entries = [dict(zip(columns, row)) for row in sp[key]]
            for e in entries:
                e["n"] = e.pop("records", 0)
                e["kingdom"] = _kingdom_of_path(e.get("path"))
            sp[key] = entries
    document["by_name"] = {s["name"]: s for s in document["species"]}
    return document


def _species(name: str) -> dict:
    found = traits()["by_name"].get(name.strip())
    if not found:
        raise HTTPException(404, f"Not a species of the EU list: {name!r}. See /explorer/api/introduce/candidates.")
    return found


@_one_at_a_time
@lru_cache(maxsize=1)
def taxa_index(db_url: str) -> dict:
    """Our taxa by genus and by 'Genus species', with their statuses (computed once)."""
    from database import SessionLocal  # generated
    with SessionLocal() as db:
        taxa = _rows(db, "SELECT id, scientific_name AS name, kingdom, taxon_rank AS rank FROM taxon")
        statuses = _rows(db, """SELECT tc.taxa AS taxon_id, s.label, s.scheme, s.category
                                FROM taxon_conservationstatus tc
                                JOIN conservationstatus s ON s.id = tc.conservation_statuses""")
    by_id, by_genus, by_binomial = {}, defaultdict(list), defaultdict(list)
    for t in taxa:
        genus, species = binomial(t["name"])
        t["genus"], t["binomial"] = genus, species
        by_id[t["id"]] = t
        if genus and (species or (t["rank"] or "").lower() in ("genus", "sub_genus")):
            by_genus[genus].append(t["id"])      # not families or orders ("Chironomidae", "Diptera")
        if species:
            by_binomial[species].append(t["id"])
    status_by_taxon = defaultdict(list)
    for s in statuses:
        status_by_taxon[s["taxon_id"]].append({"label": s["label"], "scheme": s["scheme"], "category": s["category"]})
    # photos already in the database (the Multimedia records of the archives), a few per taxon:
    # field photos before collection specimens, most recent first
    photos_by_taxon = defaultdict(list)
    with SessionLocal() as db:
        photos = _rows(db, """
            SELECT o.taxon_id, m.identifier AS url, m.title, m.creator, m.publisher,
                   m.multimedia_license AS license, m.rights_holder, m."references" AS link
            FROM multimedia m JOIN occurrence o ON o.id = m.occurrence_id
            LEFT JOIN event e ON e.id = o.event_id
            WHERE m.identifier LIKE 'https://%' AND o.taxon_id IS NOT NULL
            ORDER BY (m.identifier LIKE '%/Collections/%'), e.event_date DESC""")
    for p in photos:
        kept = photos_by_taxon[p.pop("taxon_id")]
        if len(kept) < 6:
            p["credit"] = ", ".join(x for x in (p.pop("creator") or p.get("rights_holder"), p.pop("publisher"),
                                                p.pop("license")) if x) or None
            p.pop("rights_holder", None)
            kept.append(p)
    return {"by_id": by_id, "by_genus": by_genus, "by_binomial": by_binomial, "statuses": status_by_taxon,
            "photos": photos_by_taxon}


EXTRA_PHOTOS_PATH = TRAITS_PATH.parent / "extra_photos.json"


@lru_cache(maxsize=1)
def _extra_photos() -> dict:
    """Photos chosen by hand for species of the list (traits/extra_photos.json); empty when the file is missing."""
    try:
        return json.loads(EXTRA_PHOTOS_PATH.read_text(encoding="utf-8")).get("photos", {})
    except (OSError, ValueError):
        return {}


def _species_photos(name: str, ids, index: dict, limit: int = 1) -> list[dict]:
    """The hand-picked photos of a listed species first, then the photos of its records."""
    return (list(_extra_photos().get(name, [])) + _photos(ids, index, limit))[:limit]


def _photos(ids, index: dict, limit: int = 1) -> list[dict]:
    """Photos of the given taxa from the database (url, title, credit), at most ``limit``."""
    out = []
    for tid in ids:
        for photo in index["photos"].get(tid, []):
            out.append(photo)
            if len(out) >= limit:
                return out
    return out


def _index(db: Session) -> dict:
    return taxa_index(str(db.get_bind().url))


def _status_summary(statuses: list[dict]) -> dict:
    """IUCN category to show (the 2025 list first), and the threatened / protected / invasive flags."""
    red = [s for s in statuses if s["scheme"] == "RedList" and s["category"]]
    red.sort(key=lambda s: ("2025" not in s["label"], s["label"]))
    return {
        "iucn": red[0]["category"] if red else None,
        "iucn_label": red[0]["label"] if red else None,
        "threatened": any(s["category"] in THREATENED for s in statuses),
        "protected": any(s["scheme"] == "LegalProtection" for s in statuses),
        "invasive": any(s["scheme"] == "Invasive" for s in statuses),
        "statuses": statuses,
    }


def _taxon_ids_of(species: dict, index: dict) -> list[int]:
    """Our taxa for a species of the list: every name variant, subspecies included."""
    ids = []
    for name in species["names"]:
        ids.extend(index["by_binomial"].get(name, []))
    return sorted(set(ids))


def _abundance(records_with_count: int, individuals: int | None) -> dict:
    individuals = int(individuals or 0)
    return {"records_with_count": records_with_count, "individuals_counted": individuals,
            "individuals_per_counted_record": (round(individuals / records_with_count, 2)
                                               if records_with_count >= MIN_COUNTED else None)}


def _presence_abundance(rows: list[dict]) -> dict:
    """Presence and abundance of rows grouped by (year, cy, cx) with records, counted, individuals."""
    years = {r["year"] for r in rows if r["year"] and r["year"] != PLACEHOLDER_YEAR}
    return {"records": sum(r["records"] for r in rows),
            "squares": len({(r["cy"], r["cx"]) for r in rows}),
            "years_with_records": len(years),
            "first_year": int(min(years)) if years else None, "last_year": int(max(years)) if years else None,
            **_abundance(sum(r["counted"] for r in rows), sum(r["individuals"] or 0 for r in rows))}


def _cell_rows(db: Session, ids: list[int] | set[int], where: str, params: dict) -> list[dict]:
    if not ids:
        return []
    return _rows(db, f"""
        SELECT substr(e.event_date, 1, 4) AS year,
               ROUND(l.decimal_latitude / {CELL}) AS cy, ROUND(l.decimal_longitude / {CELL}) AS cx,
               COUNT(*) AS records, COUNT({COUNT_SQL}) AS counted, SUM({COUNT_SQL}) AS individuals
        FROM occurrence o JOIN location l ON l.id = o.location_id JOIN event e ON e.id = o.event_id
        WHERE o.taxon_id IN ({",".join(str(int(i)) for i in ids)}) AND {where}
        GROUP BY year, cy, cx""", params)


@_one_at_a_time
@lru_cache(maxsize=1)
def _lu_counts(db_url: str) -> dict[str, dict]:
    """Presence and abundance in Luxembourg of every species of the list (computed once)."""
    from database import SessionLocal  # generated
    index = taxa_index(db_url)
    out = {}
    with SessionLocal() as db:
        for sp in traits()["species"]:
            out[sp["name"]] = _presence_abundance(_cell_rows(db, _taxon_ids_of(sp, index), LU_SQL, LU_PARAMS))
    return out


def _diet_matches(entries: list[dict], index: dict, exclude: set[int]) -> tuple[dict[int, dict], list[dict]]:
    """Our taxa that match GloBI targets: {taxon_id: match info}, plus the targets above genus."""
    matched: dict[int, dict] = {}
    broad = []
    for entry in entries:
        name, rank = entry["name"], (entry.get("rank") or "").lower()
        genus, species = binomial(name)
        if species and len(name.split()) >= 2 and rank in ("", "species", "subspecies", "variety", "form"):
            for tid in index["by_binomial"].get(species, []):
                if tid in exclude:
                    continue
                if tid not in matched or matched[tid]["match"] != "species":
                    matched[tid] = {"match": "species", "globi_name": name, "globi_records": entry.get("n", 0),
                                    "group": _group_of_path(entry.get("path"))}
        elif " " in name.strip() and not re.match(r"^[A-Z][a-z]+ (sp|spp|cf|aff|ssp|indet)\b", name.strip()):
            continue                     # "Plant material", "Turdus merula x ..." and the like
        elif genus and rank in ("", "genus") and genus in index["by_genus"]:
            for tid in index["by_genus"][genus]:
                taxon = index["by_id"][tid]
                if tid in exclude or tid in matched:
                    continue
                if entry.get("kingdom") and taxon["kingdom"] and entry["kingdom"] != taxon["kingdom"]:
                    continue
                matched[tid] = {"match": "genus", "globi_name": name, "globi_records": entry.get("n", 0),
                                "group": _group_of_path(entry.get("path"))}
        elif rank not in ("species", "subspecies", "genus") and name[:1].isupper():
            broad.append({"name": name, "rank": rank or None, "globi_records": entry.get("n", 0)})
    return matched, broad


def _local_taxa(db: Session, lat: float, lon: float, radius_km: float) -> dict[int, dict]:
    """Every taxon recorded within the radius, with records and first / last dates."""
    where, params = _circle(lat, lon, radius_km)
    rows = _rows(db, f"""
        SELECT o.taxon_id, COUNT(*) AS records,
               MIN(CASE WHEN e.event_date NOT LIKE '{PLACEHOLDER_YEAR}%' THEN e.event_date END) AS first_date,
               MAX(e.event_date) AS last_date,
               COUNT(DISTINCT CAST(ROUND(l.decimal_latitude / {CELL}) AS INTEGER) || ','
                              || CAST(ROUND(l.decimal_longitude / {CELL}) AS INTEGER)) AS squares,
               COUNT(DISTINCT CASE WHEN e.event_date NOT LIKE '{PLACEHOLDER_YEAR}%'
                                   THEN substr(e.event_date, 1, 4) END) AS years_with_records,
               COUNT({COUNT_SQL}) AS records_with_count, SUM({COUNT_SQL}) AS individuals
        FROM location l JOIN occurrence o ON o.location_id = l.id JOIN event e ON e.id = o.event_id
        WHERE {where} GROUP BY o.taxon_id""", params)
    return {r["taxon_id"]: r for r in rows}


def _taxon_row(tid: int, local: dict, index: dict, extra: dict | None = None) -> dict:
    taxon = index["by_id"][tid]
    here = local[tid]
    return {
        "taxon_id": tid, "scientific_name": taxon["name"], "kingdom": taxon["kingdom"],
        # presence: where and when it was recorded within the radius
        "records": here["records"], "squares": here["squares"], "years_with_records": here["years_with_records"],
        "first_year": _year(here["first_date"]), "last_year": _year(here["last_date"]),
        # abundance: individuals counted, from the records that carry a plain number
        **_abundance(here["records_with_count"], here["individuals"]),
        **_status_summary(index["statuses"].get(tid, [])),
        "photo": next(iter(_photos([tid], index)), None),
        **(extra or {}),
    }


def _validate_point(lat: float, lon: float) -> None:
    if not (DROP_BOX[0] <= lat <= DROP_BOX[1] and DROP_BOX[2] <= lon <= DROP_BOX[3]):
        raise HTTPException(422, "This point is outside Luxembourg. The museum records cover Luxembourg, "
                                 "so drop the species inside the country.")


# ------------------------------------------------------------------ where a point falls (plain Python)

def _rings_of(geometry: dict) -> list[list]:
    """Polygons of a (Multi)Polygon as [outer ring, hole, ...] lists of [lon, lat]."""
    return [geometry["coordinates"]] if geometry["type"] == "Polygon" else list(geometry["coordinates"])


def _in_ring(lon: float, lat: float, ring: list) -> bool:
    inside, j = False, len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def _in_polygons(lon: float, lat: float, polygons: list) -> bool:
    """Even-odd over the outer ring and the holes of each polygon."""
    return any(_in_ring(lon, lat, poly[0]) and not any(_in_ring(lon, lat, hole) for hole in poly[1:])
               for poly in polygons)


def _bbox(points) -> tuple[float, float, float, float]:
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


@_one_at_a_time
@lru_cache(maxsize=1)
def _geo_index() -> Optional[dict]:
    """Communes, named watercourses and Natura 2000 sites of static/geo, with bounding boxes (built once)."""
    try:
        layers = {name: json.loads((GEO_DIR / f"{name}.geojson").read_text(encoding="utf-8"))["features"]
                  for name in ("communes", "rivers", "natura")}
    except (OSError, ValueError, KeyError):
        return None
    def areas(features):
        out = []
        for f in features:
            polygons = _rings_of(f["geometry"])
            out.append((_bbox([p for poly in polygons for p in poly[0]]), polygons, f["properties"]))
        return out
    rivers = []
    for f in layers["rivers"]:
        if not f["properties"].get("name"):
            continue                        # "nearest named watercourse"
        g = f["geometry"]
        lines = [g["coordinates"]] if g["type"] == "LineString" else g["coordinates"]
        lines = [line for line in lines if len(line) >= 2]
        if lines:
            rivers.append((_bbox([p for line in lines for p in line]), lines, f["properties"]))
    return {"communes": areas(layers["communes"]), "natura": areas(layers["natura"]), "rivers": rivers}


def _nearest_river(lon: float, lat: float, rivers: list) -> Optional[tuple[float, dict]]:
    """(distance in metres, properties) of the nearest named watercourse: flat-earth metres around the point."""
    kx, ky = KM_PER_DEG * 1000 * math.cos(math.radians(lat)), KM_PER_DEG * 1000
    def box_distance(box):
        dx = max(box[0] - lon, 0.0, lon - box[2]) * kx
        dy = max(box[1] - lat, 0.0, lat - box[3]) * ky
        return math.hypot(dx, dy)
    best, best_props = math.inf, None
    for lower, lines, props in sorted(((box_distance(box), lines, props) for box, lines, props in rivers),
                                      key=lambda r: r[0]):
        if lower >= best:
            break                           # no later watercourse can be closer than its bounding box
        for line in lines:
            ax, ay = (line[0][0] - lon) * kx, (line[0][1] - lat) * ky
            for k in range(1, len(line)):
                bx, by = (line[k][0] - lon) * kx, (line[k][1] - lat) * ky
                dx, dy = bx - ax, by - ay
                length2 = dx * dx + dy * dy
                t = 0.0 if not length2 else max(0.0, min(1.0, -(ax * dx + ay * dy) / length2))
                d = math.hypot(ax + t * dx, ay + t * dy)
                if d < best:
                    best, best_props = d, props
                ax, ay = bx, by
    return None if best_props is None else (best, best_props)


def _metres(d: float) -> str:
    return f"{round(d / 10) * 10:,.0f} m" if d < 1000 else f"{d / 1000:.1f} km"


def place_of(lat: float, lon: float, group: Optional[str] = None) -> Optional[dict]:
    """Commune and canton, nearest named watercourse and Natura 2000 sites of a point; None without the layers."""
    index = _geo_index()
    if index is None:
        return None
    def containing(areas):
        return [props for box, polygons, props in areas
                if box[0] <= lon <= box[2] and box[1] <= lat <= box[3] and _in_polygons(lon, lat, polygons)]
    commune = next(iter(containing(index["communes"])), None)
    sites = containing(index["natura"])
    near = _nearest_river(lon, lat, index["rivers"])
    river = near and {"name": near[1]["name"], "distance_m": round(near[0]), "class": near[1].get("cls"),
                      "within_corridor": near[0] <= WATER_NEAR_M}
    parts = []
    if commune:
        parts.append(f"in {commune['name']} (canton {commune['canton']})")
    else:
        parts.append("outside the communes of Luxembourg")
    if river:
        parts.append(f"{_metres(near[0])} from the {river['name']}")
    site_names = list(dict.fromkeys(s["name"] for s in sites))
    if site_names:
        parts.append(f"inside Natura 2000 site{'s' if len(site_names) > 1 else ''} " + " and ".join(site_names))
    water = None
    if group in WATER_GROUPS and river:
        water = (f"A {group} lives in water: this watercourse is within reach." if river["within_corridor"] else
                 f"A {group} lives in water, and the nearest named watercourse is {_metres(near[0])} away.")
    return {"commune": commune and {"name": commune["name"], "canton": commune["canton"], "code": commune.get("code")},
            "river": river,
            "sites": [{"code": s["code"], "name": s["name"], "kind": s.get("kind")} for s in sites],
            "water_relevant": group in WATER_GROUPS, "water_note": water,
            "sentence": "Landed " + ", ".join(parts) + ".",
            "source": "Communes, watercourses and Natura 2000 sites: open data of data.public.lu (CC0), simplified. "
                      "Context only: not part of the score."}


def _has_geo(db: Session) -> bool:
    return bool(_rows(db, "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'location_geo'"))


def _geo_where(commune: Optional[str], river: Optional[str]) -> tuple[str, dict]:
    """SQL on ``l`` for the locations tagged with a commune and / or a river corridor (location_geo)."""
    sql, params = "", {}
    for column, value in (("commune", commune), ("river", river)):
        if value:
            sql += f" AND l.id IN (SELECT location_id FROM location_geo WHERE {column} = :geo_{column})"
            params[f"geo_{column}"] = value
    return sql, params


# ------------------------------------------------------------------ field evidence (published diet studies)

@_one_at_a_time
@lru_cache(maxsize=1)
def field_studies() -> dict:
    """Studies by species name from traits/field_studies.json; empty when the file is missing or broken."""
    try:
        return json.loads(FIELD_STUDIES_PATH.read_text(encoding="utf-8")).get("studies", {})
    except (OSError, ValueError):
        return {}


def _study_ids(row: dict, index: dict) -> list[int]:
    return sorted({tid for name in row.get("match_names", []) for tid in index["by_binomial"].get(name, [])})


@_one_at_a_time
@lru_cache(maxsize=16)
def _field_national(db_url: str, name: str) -> dict:
    """Per study and prey row of a species: records and 2 km squares in Luxembourg, and the squares shared
    with the species itself. One query over the national records, computed once per species."""
    from database import SessionLocal  # generated
    index = taxa_index(db_url)
    own = set(_taxon_ids_of(_species(name), index))
    wanted = {}                                  # (study id, row number) -> taxon ids
    for study in field_studies().get(name, []):
        for n, row in enumerate(study.get("prey", [])):
            ids = _study_ids(row, index)
            if ids:
                wanted[(study["id"], n)] = ids
    every = own | {i for ids in wanted.values() for i in ids}
    squares, records = defaultdict(set), defaultdict(int)
    if every:
        with SessionLocal() as db:
            for r in _rows(db, f"""
                    SELECT o.taxon_id, ROUND(l.decimal_latitude / {CELL}) AS cy, ROUND(l.decimal_longitude / {CELL}) AS cx,
                           COUNT(*) AS records
                    FROM occurrence o JOIN location l ON l.id = o.location_id
                    WHERE o.taxon_id IN ({",".join(str(i) for i in sorted(every))}) AND {LU_SQL}
                    GROUP BY o.taxon_id, cy, cx""", LU_PARAMS):
                squares[r["taxon_id"]].add((r["cy"], r["cx"]))
                records[r["taxon_id"]] += r["records"]
    own_squares = set().union(*(squares[i] for i in own)) if own else set()
    out = {"species_squares": len(own_squares), "rows": {}}
    for key, ids in wanted.items():
        prey_squares = set().union(*(squares[i] for i in ids))
        out["rows"][key] = {"records": sum(records[i] for i in ids), "squares": len(prey_squares),
                            "shared_squares": len(prey_squares & own_squares),
                            "main_id": max(ids, key=lambda i: records[i])}      # the taxon with most records
    return out


def _field_evidence(db: Session, sp: dict, index: dict, own_ids: set[int], lat: float, lon: float,
                    radius_km: float) -> tuple[Optional[dict], dict[int, dict]]:
    """The field_evidence block of a species, and {taxon id: tag} for the prey a study names at species level."""
    studies = field_studies().get(sp["name"])
    if not studies:
        return None, {}
    national = _field_national(str(db.get_bind().url), sp["name"])
    all_ids = {i for st in studies for row in st.get("prey", []) for i in _study_ids(row, index)}
    local_squares, local_records = defaultdict(set), defaultdict(int)
    if all_ids:
        where, params = _circle(lat, lon, radius_km)
        for r in _rows(db, f"""
                SELECT o.taxon_id, ROUND(l.decimal_latitude / {CELL}) AS cy, ROUND(l.decimal_longitude / {CELL}) AS cx,
                       COUNT(*) AS records
                FROM location l JOIN occurrence o ON o.location_id = l.id
                WHERE {where} AND o.taxon_id IN ({",".join(str(i) for i in sorted(all_ids | own_ids))})
                GROUP BY o.taxon_id, cy, cx""", params):
            local_squares[r["taxon_id"]].add((r["cy"], r["cx"]))
            local_records[r["taxon_id"]] += r["records"]
    own_local = set().union(*(local_squares[i] for i in own_ids)) if own_ids else set()
    out, tags = [], {}
    for st in studies:
        block = {k: st.get(k) for k in ("id", "kind", "short_citation", "citation", "doi", "url", "licence",
                                        "licence_note", "country", "region", "period", "method", "sample",
                                        "denominator", "denominator_label", "headline", "metric", "not", "caveats")}
        if st.get("kind") == "categories":
            block["categories"] = st.get("categories", [])
        else:
            of = st["denominator"]
            prey, other = [], []
            for n, row in enumerate(st.get("prey", [])):
                base = {"taxon": row["taxon"], "rank": row["rank"], "samples": row["value"], "of": of,
                        "share": round(row["value"] / of, 3), "rra_mean": row.get("rra_mean")}
                if not row.get("match_names"):
                    other.append(base)               # named to genus or group only: listed, not matched
                    continue
                ids = _study_ids(row, index)
                nat = national["rows"].get((st["id"], n), {"records": 0, "squares": 0, "shared_squares": 0, "main_id": None})
                single = not row.get("ambiguous") and nat["main_id"] is not None
                here = set().union(*(local_squares[i] for i in ids)) if ids else set()
                statuses = []
                for i in ids:
                    for s in index["statuses"].get(i, []):
                        if s not in statuses:
                            statuses.append(s)
                prey.append({
                    **base, "ambiguous": bool(row.get("ambiguous")), "taxon_ids": ids,
                    # one taxon to show by year on the map; none when the study names two species at once
                    "taxon_id": nat["main_id"] if single else None,
                    "scientific_name": index["by_id"][nat["main_id"]]["name"] if single else row["taxon"],
                    "in_luxembourg": nat["records"] > 0,
                    "records": nat["records"], "squares": nat["squares"],        # in Luxembourg
                    "shared_squares": nat["shared_squares"],                     # with the species, in Luxembourg
                    "records_in_radius": sum(local_records[i] for i in ids),
                    "squares_in_radius": len(here), "shared_squares_in_radius": len(here & own_local),
                    **_status_summary(statuses),
                    "birds_directive_annex_i": any(s["scheme"] == "BirdDirective" and
                                                   re.search(r"Annexe I\b(?!/)", s["label"] or "") for s in statuses),
                    "photo": next(iter(_photos(ids, index)), None),
                })
                for i in ids:
                    tags.setdefault(i, {"study": st["id"], "short_citation": st["short_citation"],
                                        "samples": row["value"], "of": of, "taxon": row["taxon"],
                                        "ambiguous": bool(row.get("ambiguous"))})
            block["prey"], block["other_taxa"] = prey, other
            block["species_squares"] = national["species_squares"]
            block["species_squares_in_radius"] = len(own_local)
        out.append(block)
    first = out[0]
    return {"studies": out, "headline": first["headline"],
            "note": "Context only: not part of the score. Presence in droppings or stomachs shows the species "
                    "feeds on these, not how many animals it kills."}, tags


# ------------------------------------------------------------------ candidates

WORTH_MIN_PREY = 5           # known prey recorded in Luxembourg
WORTH_MIN_NEXT_DOOR = 100    # GBIF records in BE, DE, FR and NL together
WORTH_PLANT_NEXT_DOOR = 3000


def _plural(n: int, word: str) -> str:
    return f"{n:,} {word}{'' if n == 1 else 's'}"


def _worth_testing(sp: dict, lu: dict, prey_in_lu: int) -> tuple[bool, str]:
    """Whether a species is worth trying on the map, and why (shown on its tile).

    Not yet recorded here: common next door (>= 100 GBIF records in BE, DE, FR, NL) and at least 5 of
    its known prey recorded in Luxembourg; for plants, >= 3000 records next door. Recorded here:
    at least 5 known prey recorded here (few records: where could it spread; many: what it meets)."""
    neighbours = {c: sp["gbif_counts"].get(c, 0) for c in ("BE", "DE", "FR", "NL")}
    total_next_door = sum(neighbours.values())
    next_door = ", ".join(f"{COUNTRY_NAMES[c]} {n:,}" for c, n in neighbours.items() if n >= 10)
    plant = sp["group"] in ("plant", "alga")
    prey_text = f"{prey_in_lu:,} known prey species live here" if prey_in_lu != 1 else "1 known prey species lives here"
    if not lu["records"]:
        if not plant and total_next_door >= WORTH_MIN_NEXT_DOOR and prey_in_lu >= WORTH_MIN_PREY:
            return True, f"Not yet recorded in Luxembourg, but recorded next door ({next_door}), and {prey_text}."
        if plant and total_next_door >= WORTH_PLANT_NEXT_DOOR:
            return True, f"Not yet recorded in Luxembourg, but common next door ({next_door})."
    elif prey_in_lu >= WORTH_MIN_PREY:
        if lu["records"] < 50:
            return True, f"Only {_plural(lu['records'], 'record')} here so far, and {prey_text}: where could it spread?"
        return True, f"Established here ({_plural(lu['records'], 'record')}) and {prey_text}: see what it meets."
    if not sp["diet"] and not plant:
        return False, "GloBI has no diet data for this species, so the prey part stays empty."
    if not total_next_door and not lu["records"]:
        return False, "Hardly recorded in Luxembourg or next door (GBIF)."
    return False, ""


# GloBI's "predator" links mix real predation with scavenging, mobbing and one-off notes (a turtle and the black
# rat as predators of the raccoon). Kept: links to animals of a class that can take the species, seen at least
# twice, or once when the predator is a carnivore, a bird of prey or an owl.
_HUNTERS = ("Carnivora", "Accipitriformes", "Strigiformes", "Falconiformes")
_PREDATOR_CLASSES = {
    "mammal": ("Mammalia", "Aves"), "bird": ("Mammalia", "Aves"),
    None: ("Mammalia", "Aves", "Reptilia", "Amphibia", "Actinopteri", "Actinopterygii", "Teleostei",
           "Insecta", "Arachnida", "Malacostraca"),
}


def _plausible_predators(sp: dict) -> list[dict]:
    classes = _PREDATOR_CLASSES.get(sp.get("group"), _PREDATOR_CLASSES[None])
    kept = []
    for e in sp["predators"]:
        path = e.get("path") or ""
        if any(c in path for c in classes) and (e.get("n", 0) >= 2 or any(o in path for o in _HUNTERS)):
            kept.append(e)
    return kept


@router.get("/candidates")
@_one_at_a_time
def candidates(db: Session = Depends(get_db)):
    """The species of the EU list, for the tiles."""
    index = _index(db)
    counts = _lu_counts(str(db.get_bind().url))
    out = []
    for sp in traits()["species"]:
        ids = _taxon_ids_of(sp, index)
        lu = counts[sp["name"]]
        prey, _ = _diet_matches(sp["diet"], index, set(ids))
        prey_in_lu = len({index["by_id"][t]["binomial"] or index["by_id"][t]["name"]
                          for t, m in prey.items() if m["match"] == "species"})
        worth, reason = _worth_testing(sp, lu, prey_in_lu)
        out.append({
            "name": sp["name"], "scientific_name": sp["scientific_name"],
            "common_name": _sentence(sp["common_names"].get("en") or sp["name"]),
            "common_names": sp["common_names"], "kingdom": sp["kingdom"], "group": sp["group"],
            "in_luxembourg": lu, "taxon_ids": ids, "photo": next(iter(_species_photos(sp["name"], ids, index)), None),
            "diet_known": bool(sp["diet"]), "diet_names": len(sp["diet"]), "prey_in_luxembourg": prey_in_lu,
            "predators_known": len(sp["predators"]), "parasites_known": len(sp["parasites"]),
            "gbif_counts": sp["gbif_counts"],
            "worth_testing": worth, "reason": reason,
        })
    # the two species shown in the demo come first, in that order; the rest: worth testing first, then by name
    first = {"Neogale vison": 0, "Procyon lotor": 1}
    out.sort(key=lambda c: (first.get(c["name"], len(first)), not c["worth_testing"], c["common_name"].lower()))
    return {"species": out, "groups": sorted({c["group"] for c in out}),
            "traits_built": traits().get("built"), "count": len(out)}


# ------------------------------------------------------------------ assess

@router.get("/assess")
def assess(species: str = Query(..., min_length=3, max_length=80, description="'Genus species' from /candidates"),
           lat: float = Query(..., ge=-90, le=90), lon: float = Query(..., ge=-180, le=180),
           radius_km: float = Query(5.0, ge=0.5, le=25.0),
           db: Session = Depends(get_db)):
    """What the species would find within ``radius_km`` of the point, and the establishment indicator."""
    sp = _species(species)
    _validate_point(lat, lon)
    index = _index(db)
    own_ids = set(_taxon_ids_of(sp, index))
    local = _local_taxa(db, lat, lon, radius_km)
    records_here = sum(r["records"] for r in local.values())
    plant = sp["group"] in ("plant", "alga")
    place = place_of(lat, lon, sp["group"])

    # Prey: diet targets recorded within the radius
    diet_match, broad = _diet_matches(sp["diet"], index, own_ids)
    field_evidence, field_tags = _field_evidence(db, sp, index, own_ids, lat, lon, radius_km)
    prey = [_taxon_row(tid, local, index, {**m, **({"field_study": field_tags[tid]} if tid in field_tags
                                                  and m["match"] == "species" else {})})
            for tid, m in diet_match.items() if tid in local]
    prey.sort(key=lambda p: (not p["threatened"], p["match"] != "species", not p["protected"], -p["records"]))
    # Count prey as GloBI names them: each species once, each genus-only name once (half weight),
    # however many of our taxa (subspecies, the genus's species) stand behind it
    prey_species = sorted({index["by_id"][p["taxon_id"]]["binomial"] or p["globi_name"] for p in prey if p["match"] == "species"})
    prey_genera = {}
    for p in prey:
        if p["match"] == "genus":
            prey_genera.setdefault(p["globi_name"], []).append(p["taxon_id"])
    prey_effective = len(prey_species) + 0.5 * len(prey_genera)

    # Nearest existing record of the species itself
    nearest = None
    if own_ids:
        points = _rows(db, f"""
            SELECT l.id, l.decimal_latitude AS lat, l.decimal_longitude AS lon,
                   COALESCE(l.locality, l.verbatim_locality) AS place, COUNT(*) AS records, MAX(e.event_date) AS last_date
            FROM occurrence o JOIN location l ON l.id = o.location_id JOIN event e ON e.id = o.event_id
            WHERE o.taxon_id IN ({",".join(str(i) for i in own_ids)}) GROUP BY l.id""")
        if points:
            best = min(points, key=lambda p: haversine_km(lat, lon, p["lat"], p["lon"]))
            nearest = {"distance_km": round(haversine_km(lat, lon, best["lat"], best["lon"]), 2),
                       "lat": best["lat"], "lon": best["lon"], "place": best["place"],
                       "date": None if str(best["last_date"]).startswith(PLACEHOLDER_YEAR) else best["last_date"],
                       "records_at_place": best["records"]}
    own_here = sum(local[i]["records"] for i in own_ids if i in local)
    circle_sql, circle_params = _circle(lat, lon, radius_km)
    own_in_radius = _presence_abundance(_cell_rows(db, [i for i in own_ids if i in local], circle_sql, circle_params))
    own_in_lu = _lu_counts(str(db.get_bind().url))[sp["name"]]

    # Competitors: same group or shared prey on the EU list, and close relatives (same genus)
    def species_diet(entries):
        return {e["name"] for e in entries if " " in e["name"] and binomial(e["name"])[1]}
    own_diet = species_diet(sp["diet"])
    competitors, seen = [], set(own_ids)
    for other in traits()["species"]:
        if other["name"] == sp["name"]:
            continue
        ids_here = [i for i in _taxon_ids_of(other, index) if i in local and i not in seen]
        if not ids_here:
            continue
        other_diet = species_diet(other["diet"])
        shared = len(own_diet & other_diet)
        overlap = shared / max(1, min(len(own_diet), len(other_diet)))
        reasons = []
        if other["group"] == sp["group"]:
            reasons.append(f"also an invasive {sp['group']} (EU list)")
        if shared >= COMPETITOR_MIN_SHARED and overlap >= COMPETITOR_MIN_OVERLAP:
            reasons.append(f"shares {shared} known prey (GloBI)")
        if reasons:
            for i in ids_here:
                seen.add(i)
                competitors.append(_taxon_row(i, local, index, {
                    "common_name": _sentence(other["common_names"].get("en") or ""), "rule": "eu_list",
                    "reason": _sentence("; ".join(reasons)) + ".", "shared_prey": shared}))
    own_genus = binomial(sp["name"])[0]
    for tid in index["by_genus"].get(own_genus, []):
        if tid in local and tid not in seen and index["by_id"][tid]["binomial"]:
            seen.add(tid)
            competitors.append(_taxon_row(tid, local, index, {
                "common_name": None, "rule": "same_genus", "shared_prey": None,
                "reason": f"Same genus ({own_genus}): a close relative, likely similar food and shelter."}))
    competitors.sort(key=lambda c: -c["records"])

    # Predators and parasites / pathogens recorded nearby
    pred_match, _ = _diet_matches(_plausible_predators(sp), index, own_ids)
    # A taxon GloBI lists both as its prey and as its predator (the common toad for the raccoon, say) is an
    # interaction of unclear direction: it stays in the prey list and is not counted as a predator.
    both_ways = sorted(index["by_id"][t]["name"] for t in pred_match if t in diet_match and t in local)
    predators_here = [_taxon_row(t, local, index, m) for t, m in pred_match.items() if t in local and t not in diet_match]
    predators_here.sort(key=lambda p: (p["match"] != "species", -p["records"]))
    para_match, _ = _diet_matches(sp["parasites"], index, own_ids)
    parasites_here = [_taxon_row(t, local, index, m) for t, m in para_match.items() if t in local]
    local_names = {index["by_id"][t]["binomial"] for t in local} | {index["by_id"][t]["genus"] for t in local}
    known_parasites = [{"name": e["name"], "rank": e.get("rank"), "globi_records": e["n"],
                        "recorded_nearby": (binomial(e["name"])[1] or e["name"]) in local_names}
                       for e in sp["parasites"][:25]]
    known_predators = [{"name": e["name"], "rank": e.get("rank"), "globi_records": e["n"]} for e in sp["predators"][:25]]
    predator_species_here = len({p["scientific_name"] for p in predators_here if p["match"] == "species"})

    # Establishment indicator
    counts = sp["gbif_counts"]
    present = [c for c in NEIGHBOURS if counts.get(c, 0) >= 10]
    components = []
    if plant:
        components.append({"key": "prey", "label": "Food nearby", "value": None, "weight": WEIGHTS["prey"],
                           "explanation": "Not used for plants and algae."})
    elif not sp["diet"]:
        components.append({"key": "prey", "label": "Food nearby", "value": None, "weight": WEIGHTS["prey"],
                           "explanation": "Left out: GloBI has no diet data for this species."})
    else:
        components.append({"key": "prey", "label": "Food nearby", "weight": WEIGHTS["prey"],
                           "value": round(min(1.0, prey_effective / PREY_SATURATION), 3),
                           "explanation": (f"{len(prey_species)} known prey species "
                                           f"recorded within {radius_km:g} km, plus {len(prey_genera)} prey {'genus' if len(prey_genera) == 1 else 'genera'} "
                                           f"known only by genus (half weight each); {PREY_SATURATION} or more counts as plenty.")})
    if nearest is None:
        components.append({"key": "proximity", "label": "Already nearby", "weight": WEIGHTS["proximity"], "value": 0.0,
                           "explanation": "Never recorded in the museum data, so no population to come from nearby."})
    else:
        d = nearest["distance_km"]
        value = 1.0 if d <= radius_km else math.exp(-(d - radius_km) / PROXIMITY_SCALE_KM)
        components.append({"key": "proximity", "label": "Already nearby", "weight": WEIGHTS["proximity"],
                           "value": round(value, 3),
                           "explanation": (f"Recorded within the radius ({_plural(own_here, 'record')})." if d <= radius_km else
                                           f"Nearest record {d:.1f} km away; the value halves about every "
                                           f"{PROXIMITY_SCALE_KM * math.log(2):.0f} km beyond the radius.")})
    components.append({"key": "climate", "label": "Recorded next door", "weight": WEIGHTS["climate"],
                       "value": round(len(present) / len(NEIGHBOURS), 3),
                       "explanation": (f"At least 10 GBIF records in {len(present)} of 5 countries"
                                       f"{': ' + ', '.join(present) if present else ''} (LU and its neighbours). "
                                       "A stand-in for climate: where it already lives nearby, the climate suits it. "
                                       "Not a climate model.")})
    components.append({"key": "competition", "label": _pressure_label(len(competitors), COMPETITION_SATURATION, "competition"),
                       "weight": WEIGHTS["competition"],
                       "value": round(1 - min(1.0, len(competitors) / COMPETITION_SATURATION), 3),
                       "explanation": (f"{_plural(len(competitors), 'competitor')} recorded within {radius_km:g} km; "
                                       f"{COMPETITION_SATURATION} or more counts as strong competition.")})
    if not _plausible_predators(sp):
        components.append({"key": "predators", "label": "Predators", "weight": WEIGHTS["predators"], "value": None,
                           "explanation": "Left out: no credible predator of this species is known in GloBI."})
    else:
        components.append({"key": "predators", "label": _pressure_label(predator_species_here, PREDATOR_SATURATION, "predators"),
                           "weight": WEIGHTS["predators"],
                           "value": round(1 - min(1.0, predator_species_here / PREDATOR_SATURATION), 3),
                           "explanation": (f"{predator_species_here} known predator species "
                                           f"recorded within {radius_km:g} km; {PREDATOR_SATURATION} or more counts as strong predation.")})
    used = [c for c in components if c["value"] is not None]
    total_weight = sum(c["weight"] for c in used)
    for c in components:
        c["points"] = None if c["value"] is None else round(100 * c["weight"] * c["value"] / total_weight, 1)
        c["max_points"] = None if c["value"] is None else round(100 * c["weight"] / total_weight, 1)
    score = round(sum(c["points"] for c in used))
    band = "high" if score >= 65 else "moderate" if score >= 35 else "low"

    return {
        "species": {"name": sp["name"], "scientific_name": sp["scientific_name"],
                    "common_name": _sentence(sp["common_names"].get("en") or sp["name"]), "group": sp["group"],
                    "kingdom": sp["kingdom"], "taxon_ids": sorted(own_ids),
                    "photos": _species_photos(sp["name"], sorted(own_ids), index, 4)},
        "point": {"lat": lat, "lon": lon, "radius_km": radius_km},
        **({"place": place} if place else {}),      # commune, river, Natura 2000: context, not in the score
        "records_in_radius": {"records": records_here, "taxa": len(local),
                              "note": "Records show where people looked. Few records here means little is known, "
                                      "not that little lives here."},
        "diet": {"known": bool(sp["diet"]), "applicable": not plant, "globi_names": len(sp["diet"]),
                 "matched_in_luxembourg": len({index["by_id"][t]["binomial"] for t, m in diet_match.items()
                                               if m["match"] == "species"}),
                 "prey": prey, "broad_diet": broad[:20],
                 "prey_species_in_radius": len(prey_species),       # GloBI species names with records here
                 "prey_genera_in_radius": [{"name": g, "taxa": len(ids)} for g, ids in sorted(prey_genera.items())],
                 "note": ("The prey part is not used for plants and algae." if plant else
                          "No diet data for this species in GloBI." if not sp["diet"] else
                          "Prey known from GloBI interaction records, matched to the museum's taxa by name.")},
        **({"field_evidence": field_evidence} if field_evidence else {}),   # published diet studies: context
        "nearest_record": nearest,
        "records_of_species_in_radius": own_here,
        "species_in_radius": own_in_radius,        # presence and abundance, kept apart
        "species_in_luxembourg": own_in_lu,
        "measures": {"presence": "records, 2 km squares occupied and years with records",
                     "abundance": ("individuals counted, summed over the records whose quantity is a plain "
                                   "number; records_with_count says how many records that is")},
        "neighbour_counts": counts,
        "competitors": {"items": competitors,
                        "rule": ("Another species of the EU list recorded within the radius that is in the same "
                                 "group or shares at least 5 known prey species (10% of the shorter diet); or a species of the same genus.")},
        "predators": {"known": len(sp["predators"]), "known_names": known_predators, "nearby": predators_here,
                      "also_prey_left_out": both_ways,
                      "note": ("No predators known in GloBI for this species." if not sp["predators"] else
                               "Known predators (GloBI) recorded within the radius.")},
        "diseases": {"known": len(sp["parasites"]), "known_names": known_parasites, "nearby": parasites_here,
                     "note": ("No parasites or pathogens known in GloBI for this species." if not sp["parasites"] else
                              "Parasites and pathogens are rarely recorded in biodiversity surveys: this is what "
                              "GloBI knows, matched to the museum records where possible.")},
        "indicator": {
            "name": "establishment indicator", "score": score, "band": band, "components": components,
            "formula": "100 x sum(weight x value) / sum(weight) over the components that apply; values 0 to 1",
            "caveat": "Built from records and published interactions. An indicator for discussion, not a prediction "
                      "or a probability.",
        },
    }


# ------------------------------------------------------------------ typical companions (indicator species)

COMPANION_MIN_SQUARE_RECORDS = 100   # a 2 km square is "well surveyed" from this many records
COMPANION_MIN_TAXON_SQUARES = 15     # a taxon is tested when it is in at least this many well-surveyed squares
COMPANION_MIN_SPECIES_SQUARES = 10   # below this the invasive species has too few squares to tell
COMPANION_PERMUTATIONS = 499
COMPANION_MAX_P = 0.05
COMPANION_MIN_SPECIFICITY = 0.60     # A: a companion is at least 1.5 times as frequent with the species as without
COMPANION_MIN_FIDELITY = 0.50        # B: ... and occurs in at least half of the species' squares (0 turns this off)
COMPANION_TOP = 20
COMPANION_WEAK_TOP = 5
COMPANION_REFERENCE = ("Dufrêne, M. & Legendre, P. (1997). Species assemblages and indicator species: the need "
                       "for a flexible asymmetrical approach. Ecological Monographs 67(3): 345-366.")
COMPANION_CAVEAT = ("Sharing a square is not evidence of harm: it shows the same kind of place, not an effect of "
                    "one species on the other. Species that many people watch and record score higher.")

_companion_lock = threading.Lock()
_companion_matrix: dict = {}      # {"key": database signature, "value": matrix}: one database at a time
_companion_results: dict = {}     # {(database signature, species name): response}


def _db_signature(db: Session) -> tuple:
    """The database file with its mtime and size: the caches below rebuild when the file is replaced."""
    url = db.get_bind().url
    if url.drivername.startswith("sqlite") and url.database and os.path.exists(url.database):
        st = os.stat(url.database)
        return (os.path.abspath(url.database), st.st_mtime_ns, st.st_size)
    return (str(url),)


def _presence_matrix(signature: tuple) -> dict:
    """Presence of every taxon in the well-surveyed 2 km squares of Luxembourg.

    One GROUP BY (taxon, square) on a read-only connection, read in chunks into numpy arrays: no record is held
    in Python. Kept: the (taxon, square) pairs of the well-surveyed squares as two integer arrays, and a dense
    squares x taxa matrix (float32, 0/1) for the taxa in at least COMPANION_MIN_TAXON_SQUARES squares."""
    import numpy as np
    sql = f"""SELECT COALESCE(o.taxon_id, -1), CAST(ROUND(l.decimal_latitude / {CELL}) AS INTEGER),
                     CAST(ROUND(l.decimal_longitude / {CELL}) AS INTEGER), COUNT(*)
              FROM occurrence o JOIN location l ON l.id = o.location_id
              WHERE l.decimal_latitude BETWEEN ? AND ? AND l.decimal_longitude BETWEEN ? AND ?
              GROUP BY 1, 2, 3"""
    chunks = []
    if len(signature) == 3:
        con = sqlite3.connect(f"file:{urllib.parse.quote(signature[0])}?mode=ro", uri=True)
        try:
            # tools/speed_up.py pre-counts records per taxon and square: read that instead of five million rows
            if con.execute("SELECT 1 FROM sqlite_master WHERE name = 'square_taxon'").fetchone():
                cursor = con.execute("SELECT taxon_id, cy, cx, records FROM square_taxon "
                                     "WHERE cy BETWEEN ? AND ? AND cx BETWEEN ? AND ?",
                                     tuple(round(v / CELL) for v in LU_BOX))
            else:
                cursor = con.execute(sql, LU_BOX)
            while True:
                rows = cursor.fetchmany(100_000)
                if not rows:
                    break
                chunks.append(np.array(rows, dtype=np.int64))
        finally:
            con.close()
    else:                                    # not a SQLite file: the application's own session, read only
        from database import SessionLocal  # generated
        with SessionLocal() as session:
            result = session.execute(text(sql.replace("BETWEEN ? AND ? AND l.decimal_longitude BETWEEN ? AND ?",
                                                      "BETWEEN :lu0 AND :lu1 AND l.decimal_longitude BETWEEN :lu2 AND :lu3")),
                                     LU_PARAMS)
            while True:
                rows = result.fetchmany(100_000)
                if not rows:
                    break
                chunks.append(np.array([tuple(r) for r in rows], dtype=np.int64))
    data = np.concatenate(chunks) if chunks else np.zeros((0, 4), dtype=np.int64)
    del chunks
    square_key = data[:, 1] * 100_000 + data[:, 2]
    _, square_of = np.unique(square_key, return_inverse=True)
    totals = np.bincount(square_of, weights=data[:, 3]) if len(data) else np.zeros(0)
    well = totals >= COMPANION_MIN_SQUARE_RECORDS
    new_index = np.cumsum(well) - 1                       # square number among the well-surveyed ones
    keep = well[square_of] & (data[:, 0] >= 0) if len(data) else np.zeros(0, dtype=bool)
    pair_taxon = data[keep, 0].astype(np.int32)
    pair_square = new_index[square_of[keep]].astype(np.int32)
    del data, square_key, square_of
    n_squares = int(well.sum())
    taxa, column_of, per_taxon = np.unique(pair_taxon, return_inverse=True, return_counts=True)
    tested = per_taxon >= COMPANION_MIN_TAXON_SQUARES
    column = np.cumsum(tested) - 1
    in_matrix = tested[column_of]
    matrix = np.zeros((n_squares, int(tested.sum())), dtype=np.float32)
    matrix[pair_square[in_matrix], column[column_of[in_matrix]]] = 1.0
    return {"squares": n_squares, "pair_taxon": pair_taxon, "pair_square": pair_square,
            "taxon_ids": taxa[tested].astype(np.int64), "matrix": matrix,
            "taxon_squares": matrix.sum(axis=0)}


@_one_at_a_time
def _matrix_for(signature: tuple) -> dict:
    with _companion_lock:
        if _companion_matrix.get("key") != signature:
            _companion_matrix.clear()
            _companion_results.clear()
            _companion_matrix.update(key=signature, value=_presence_matrix(signature))
        return _companion_matrix["value"]


def _companions(db: Session, sp: dict) -> dict:
    """Indicator species analysis (IndVal, Dufrêne & Legendre 1997) of the squares where the species is recorded."""
    import numpy as np
    signature = _db_signature(db)
    cached = _companion_results.get((signature, sp["name"]))
    if cached:
        return cached
    m = _matrix_for(signature)
    index = _index(db)
    own_ids = set(_taxon_ids_of(sp, index))
    common = _sentence(sp["common_names"].get("en") or sp["name"])
    n = m["squares"]
    own_squares = np.unique(m["pair_square"][np.isin(m["pair_taxon"], sorted(own_ids))]) if own_ids else np.zeros(0, dtype=np.int32)
    n1, n0 = int(len(own_squares)), n - int(len(own_squares))
    out = {
        "species": {"name": sp["name"], "common_name": common, "taxon_ids": sorted(own_ids)},
        "well_surveyed_squares": n, "species_squares": n1, "other_squares": n0,
        "species_squares_all": _lu_counts(str(db.get_bind().url))[sp["name"]]["squares"],   # any survey effort
        "taxa_tested": int(len(m["taxon_ids"])),
        "thresholds": {"square_km": 2, "min_records_per_square": COMPANION_MIN_SQUARE_RECORDS,
                       "min_squares_per_taxon": COMPANION_MIN_TAXON_SQUARES,
                       "min_squares_of_the_species": COMPANION_MIN_SPECIES_SQUARES,
                       "permutations": COMPANION_PERMUTATIONS, "max_p": COMPANION_MAX_P,
                       "min_specificity": COMPANION_MIN_SPECIFICITY, "min_fidelity": COMPANION_MIN_FIDELITY,
                       "listed": COMPANION_TOP},
        "method": ("Indicator value (IndVal) on presence in well-surveyed 2 km squares, two groups: squares with "
                   "the species and the other squares. Fidelity B = share of the species' squares where the "
                   "companion occurs; specificity A = B / (B + share of the other squares); IndVal = A x B. "
                   "p from a permutation test that shuffles which squares hold the species."),
        "reference": COMPANION_REFERENCE, "caveat": COMPANION_CAVEAT,
        "enough": n1 >= COMPANION_MIN_SPECIES_SQUARES and n0 > 0, "weak": False, "passing": 0, "companions": [],
    }
    if not out["enough"]:
        out["sentence"] = (f"Too few records in Luxembourg to tell: the {common.lower()} is recorded in "
                           f"{n1} well-surveyed 2 km square{'' if n1 == 1 else 's'} (at least "
                           f"{COMPANION_MIN_SPECIES_SQUARES} are needed).")
        _companion_results[(signature, sp["name"])] = out
        return out

    matrix, totals = m["matrix"], m["taxon_squares"]
    member = np.zeros(n, dtype=np.float32)
    member[own_squares] = 1.0

    def indval(shared):                       # shared: squares of each taxon inside the group (any leading shape)
        b = shared / n1
        elsewhere = (totals - shared) / n0
        with np.errstate(invalid="ignore", divide="ignore"):
            a = np.where(b + elsewhere > 0, b / (b + elsewhere), 0.0)
        return a, b, elsewhere, a * b

    shared = member @ matrix
    a, b, elsewhere, value = indval(shared.astype(np.float64))
    rng = np.random.default_rng(zlib.crc32(sp["name"].encode("utf-8")))        # the same p on every run
    at_least = np.zeros(len(totals), dtype=np.int64)
    for start in range(0, COMPANION_PERMUTATIONS, 100):                       # in blocks: bounded memory
        size = min(100, COMPANION_PERMUTATIONS - start)
        picks = np.argpartition(rng.random((size, n)), n1 - 1, axis=1)[:, :n1]
        labels = np.zeros((size, n), dtype=np.float32)
        np.put_along_axis(labels, picks, 1.0, axis=1)
        at_least += (indval((labels @ matrix).astype(np.float64))[3] >= value - 1e-9).sum(axis=0)
    p = (1 + at_least) / (COMPANION_PERMUTATIONS + 1)

    not_own = ~np.isin(m["taxon_ids"], sorted(own_ids))
    passing = np.flatnonzero(not_own & (p < COMPANION_MAX_P) & (a >= COMPANION_MIN_SPECIFICITY)
                             & (b >= COMPANION_MIN_FIDELITY))
    out["passing"] = int(len(passing))
    if len(passing):
        chosen = passing[np.argsort(-value[passing], kind="stable")][:COMPANION_TOP]
    else:
        out["weak"] = True
        candidates = np.flatnonzero(not_own)
        chosen = candidates[np.argsort(-value[candidates], kind="stable")][:COMPANION_WEAK_TOP]

    prey_match, _ = _diet_matches(sp["diet"], index, own_ids)
    study_ids = {i for st in field_studies().get(sp["name"], []) for row in st.get("prey", [])
                 for i in _study_ids(row, index)}
    eu_names = {name for other in traits()["species"] for name in other["names"]}
    for j in chosen:
        tid = int(m["taxon_ids"][j])
        taxon = index["by_id"].get(tid)
        if not taxon:
            continue
        status = _status_summary(index["statuses"].get(tid, []))
        globi = prey_match.get(tid, {}).get("match") == "species"
        out["companions"].append({
            "taxon_id": tid, "scientific_name": taxon["name"], "kingdom": taxon["kingdom"],
            "specificity": round(float(a[j]), 3), "fidelity": round(float(b[j]), 3),
            "share_elsewhere": round(float(elsewhere[j]), 3), "indval": round(float(value[j]), 3),
            "p": round(float(p[j]), 3),
            "squares_shared": int(round(float(shared[j]))), "squares_elsewhere": int(round(float(totals[j] - shared[j]))),
            "squares": int(round(float(totals[j]))),
            **status,
            "eu_invasive": bool(status["invasive"] or (taxon["binomial"] in eu_names)),
            "known_prey": bool(globi or tid in study_ids),
            "prey_evidence": [s for s, yes in (("GloBI", globi), ("field study", tid in study_ids)) if yes],
            "photo": next(iter(_photos([tid], index)), None),
        })
    if out["weak"]:
        out["sentence"] = (f"No strong companions: the {common.lower()} lives in all kinds of places. No species is "
                           f"both in at least half of its {n1} squares and at least 1.5 times as frequent there "
                           "as in the other squares; the closest ones are listed.")
    else:
        out["sentence"] = (f"Species recorded mostly in the same 2 km squares as the {common.lower()}: "
                           f"{out['passing']} pass the test, the {len(out['companions'])} strongest are listed.")
    _companion_results[(signature, sp["name"])] = out
    return out


GBIF_SEARCH = "https://api.gbif.org/v1/occurrence/search"


@lru_cache(maxsize=512)
def _nearest_abroad(usage_key: int, lat: float, lon: float) -> Optional[dict]:
    """The closest GBIF record of a taxon around a point, wherever it is: GBIF's distance filter with a growing
    radius, then the smallest distance among the records returned. None when GBIF has none within 1,000 km or
    does not answer in time. Cached per taxon and point (rounded by the caller)."""
    import urllib.request

    def search(radius_km: float) -> dict:
        query = urllib.parse.urlencode({"taxonKey": usage_key, "geoDistance": f"{lat},{lon},{radius_km:g}km",
                                        "hasCoordinate": "true", "occurrenceStatus": "PRESENT", "limit": 300})
        request = urllib.request.Request(f"{GBIF_SEARCH}?{query}", headers={"User-Agent": "species-invader/1.0"})
        with urllib.request.urlopen(request, timeout=6) as response:
            return json.load(response)

    try:
        found, radius = None, None
        for radius in (30, 100, 300, 1000):
            found = search(radius)
            if found.get("count"):
                break
        if not found or not found.get("count"):
            return None
        shrinks = 0
        while found["count"] > 300 and shrinks < 4:          # more than one page: look closer in first
            closer = search(radius / 2)
            if not closer.get("count"):
                break
            found, radius, shrinks = closer, radius / 2, shrinks + 1
        records = [r for r in found.get("results", []) if r.get("decimalLatitude") is not None]
        if not records:
            return None
        best = min(records, key=lambda r: haversine_km(lat, lon, r["decimalLatitude"], r["decimalLongitude"]))
        return {"distance_km": round(haversine_km(lat, lon, best["decimalLatitude"], best["decimalLongitude"]), 1),
                "lat": best["decimalLatitude"], "lon": best["decimalLongitude"],
                "country": best.get("countryCode"),
                "place": best.get("locality") or best.get("municipality") or best.get("stateProvince"),
                "date": (best.get("eventDate") or "")[:10] or None, "year": best.get("year"),
                "dataset": best.get("datasetName") or best.get("institutionCode"),
                "url": f"https://www.gbif.org/occurrence/{best['key']}",
                "records_within_km": {"radius_km": radius, "records": found["count"]},
                "approximate": found["count"] > 300,
                "source": "GBIF occurrence search, live"}
    except Exception:  # noqa: BLE001 - GBIF slow or unreachable: the page simply shows nothing
        return None


@lru_cache(maxsize=256)
def _gbif_keys(names: tuple) -> tuple:
    """GBIF's accepted species keys for the names of a listed species (old and new names lead to one taxon)."""
    import urllib.request
    keys = []
    for name in names:
        try:
            request = urllib.request.Request(f"https://api.gbif.org/v1/species/match?{urllib.parse.urlencode({'name': name})}",
                                             headers={"User-Agent": "species-invader/1.0"})
            with urllib.request.urlopen(request, timeout=6) as response:
                match = json.load(response)
        except Exception:  # noqa: BLE001
            continue
        if match.get("rank") in ("SPECIES", "SUBSPECIES") and match.get("matchType") != "NONE":
            key = match.get("acceptedUsageKey") or match.get("usageKey")
            if key and key not in keys:
                keys.append(int(key))
    return tuple(keys)


@router.get("/nearest-abroad")
def nearest_abroad(species: str = Query(..., min_length=3, max_length=80),
                   lat: float = Query(..., ge=-90, le=90), lon: float = Query(..., ge=-180, le=180)):
    """For a species with no record in the database: its nearest record anywhere, asked from GBIF."""
    sp = _species(species)
    keys = list(_gbif_keys(tuple(sp["names"])))
    fallback = (sp.get("gbif") or {}).get("usageKey")
    if not keys and fallback:
        keys = [int(fallback)]
    found = [n for n in (_nearest_abroad(key, round(lat, 2), round(lon, 2)) for key in keys) if n]
    return {"species": sp["name"], "nearest": min(found, key=lambda n: n["distance_km"]) if found else None}


@router.get("/companions")
def companions(species: str = Query(..., min_length=3, max_length=80, description="'Genus species' from /candidates"),
               db: Session = Depends(get_db)):
    """Typical companions of a species of the EU list: the taxa most tied to the well-surveyed 2 km squares
    where it is already recorded in Luxembourg (IndVal with a permutation test). Co-occurrence, not impact."""
    return _companions(db, _species(species))


# ------------------------------------------------------------------ timeline

PERIODS = [("pre1950", "Before 1950", 0, 1949)] + [
    (str(y), f"{y}–{y + 4}", y, y + 4) for y in range(1950, 2026, 5)]


def _period_of(year: int) -> str:
    return "pre1950" if year < 1950 else str(1950 + (year - 1950) // 5 * 5)


@_one_at_a_time
@lru_cache(maxsize=32)
def _surveyed(db_url: str, area: tuple | None, geo: tuple = (None, None)) -> dict[str, int]:
    """Squares with any record per period, in Luxembourg or in a circle (effort, for the trend)."""
    from database import SessionLocal  # generated
    if area:
        where, params = _circle(*area)
    else:
        where, params = LU_SQL, dict(LU_PARAMS)
    geo_sql, geo_params = _geo_where(*geo)
    where, params = where + geo_sql, {**params, **geo_params}
    with SessionLocal() as db:
        rows = _rows(db, f"""
            SELECT CAST(substr(e.event_date, 1, 4) AS INTEGER) AS year,
                   ROUND(l.decimal_latitude / {CELL}) AS cy, ROUND(l.decimal_longitude / {CELL}) AS cx
            FROM location l JOIN occurrence o ON o.location_id = l.id JOIN event e ON e.id = o.event_id
            WHERE {where} AND e.event_date NOT LIKE '{PLACEHOLDER_YEAR}%'
            GROUP BY year, cy, cx""", params)
    squares = defaultdict(set)
    for r in rows:
        squares[_period_of(r["year"])].add((r["cy"], r["cx"]))
    return {k: len(v) for k, v in squares.items()}


@router.get("/timeline")
def timeline(species: Optional[str] = Query(None, min_length=3, max_length=80),
             taxon_id: Optional[int] = Query(None, ge=1),
             lat: Optional[float] = Query(None, ge=-90, le=90), lon: Optional[float] = Query(None, ge=-180, le=180),
             radius_km: Optional[float] = Query(None, ge=0.5, le=25.0),
             commune: Optional[str] = Query(None, max_length=80), river: Optional[str] = Query(None, max_length=120),
             db: Session = Depends(get_db)):
    """Records of a species (EU list name) or of one taxon by period and 2 km square, with a trend.

    ``commune`` / ``river`` keep the records made in that commune / within 250 m of that river (location_geo)."""
    commune, river = commune or None, river or None
    if (commune or river) and not _has_geo(db):
        raise HTTPException(409, "This database has no geography yet: run tools/geo_annotate.py on it")
    if (species is None) == (taxon_id is None):
        raise HTTPException(422, "Give either species (EU list name) or taxon_id.")
    area_given = [v is not None for v in (lat, lon, radius_km)]
    if any(area_given) and not all(area_given):
        raise HTTPException(422, "Give lat, lon and radius_km together, or none of them.")
    index = _index(db)
    if species is not None:
        sp = _species(species)
        ids = _taxon_ids_of(sp, index)
        head = {"name": sp["name"], "scientific_name": sp["scientific_name"],
                "common_name": _sentence(sp["common_names"].get("en") or sp["name"]), "taxon_ids": ids}
    else:
        if taxon_id not in index["by_id"]:
            raise HTTPException(404, "Unknown taxon")
        ids, taxon = [taxon_id], index["by_id"][taxon_id]
        head = {"name": taxon["binomial"] or taxon["name"], "scientific_name": taxon["name"],
                "common_name": None, "taxon_ids": ids}
    statuses = []
    for i in ids:
        for s in index["statuses"].get(i, []):
            if s not in statuses:
                statuses.append(s)
    area = None
    if all(area_given):
        _validate_point(lat, lon)
        area = (round(lat, 5), round(lon, 5), float(radius_km))
        where, params = _circle(*area)
    else:
        where, params = LU_SQL, dict(LU_PARAMS)
    geo_sql, geo_params = _geo_where(commune, river)
    rows = _cell_rows(db, ids, where + geo_sql, {**params, **geo_params})
    placeholder = sum(r["records"] for r in rows if r["year"] == PLACEHOLDER_YEAR)
    rows = [r for r in rows if r["year"] != PLACEHOLDER_YEAR]
    per_year = defaultdict(lambda: [0, 0, 0])                  # records, records with a count, individuals
    cells = defaultdict(lambda: defaultdict(int))
    counted = defaultdict(lambda: [0, 0])                      # per period: records with a count, individuals
    year_cells = defaultdict(dict)                             # year -> square -> [records, with a count, individuals]
    for r in rows:
        year = int(r["year"])
        per_year[year][0] += r["records"]
        per_year[year][1] += r["counted"]
        per_year[year][2] += r["individuals"] or 0
        key = (round(r["cy"] * CELL, 4), round(r["cx"] * CELL, 4))
        cells[_period_of(year)][key] += r["records"]
        counted[_period_of(year)][0] += r["counted"]
        counted[_period_of(year)][1] += r["individuals"] or 0
        if year >= FIRST_MAP_YEAR:
            cell = year_cells[year].setdefault(key, [0, 0, 0])
            cell[0] += r["records"]
            cell[1] += r["counted"]
            cell[2] += r["individuals"] or 0
    surveyed = _surveyed(str(db.get_bind().url), area, (commune, river))
    periods = []
    for key, label, start, end in PERIODS:
        here = cells.get(key, {})
        records = sum(here.values())
        if key == "pre1950" and not records:
            continue
        incomplete = start <= INCOMPLETE_YEAR <= end
        periods.append({
            "key": key, "label": label + (f" ({INCOMPLETE_YEAR} incomplete)" if incomplete else ""),
            "from": start or None, "to": end, "incomplete": incomplete,
            "records": records, "squares": len(here), "surveyed_squares": surveyed.get(key, 0),
            **_abundance(*counted.get(key, (0, 0))),
        })
    # Trend: earliest period since 1950 with >= 3 records against the latest complete period
    by_key = {p["key"]: p for p in periods}
    latest = by_key.get(str(LATEST_COMPLETE[0]))
    first = next((p for p in periods if p["key"] != "pre1950" and p["records"] >= 3
                  and p["from"] < LATEST_COMPLETE[0]), None)
    trend = {"label": "too few records", "first": None, "latest": None, "ratio": None,
             "caveat": "Records reflect where and how much people looked, not only where the species lives."}

    def share(p):
        return p["squares"] / p["surveyed_squares"] if p and p["surveyed_squares"] else 0.0

    def brief(p):
        return {k: p[k] for k in ("label", "records", "squares", "surveyed_squares", "records_with_count",
                                  "individuals_counted", "individuals_per_counted_record")} | {"share": round(share(p), 4)}
    if first and latest:
        trend["first"], trend["latest"] = brief(first), brief(latest)
        if share(first) > 0:
            ratio = share(latest) / share(first)
            trend["ratio"] = round(ratio, 2)
            trend["label"] = "expanding" if ratio >= 1.5 else "thinning" if ratio <= 0.67 else "stable"
        if latest["records"] == 0:
            trend["label"] = "not recorded recently"
    elif first and not latest:
        trend["first"] = brief(first)
        trend["label"] = "not recorded recently"
    elif latest and latest["records"] and not first:
        trend["latest"] = brief(latest)
        trend["label"] = "recorded only recently"   # nothing earlier to compare with
    # Abundance next to presence: average individuals per counted record, when enough records have a count
    total_counted = sum(p["records_with_count"] for p in periods)
    abundance = {"records_with_count": total_counted, "individuals_counted": sum(p["individuals_counted"] for p in periods),
                 "records": sum(p["records"] for p in periods), "label": None, "ratio": None}
    a_first, a_latest = trend["first"], trend["latest"]
    if a_first and a_latest and a_first["individuals_per_counted_record"] and a_latest["individuals_per_counted_record"]:
        ratio = a_latest["individuals_per_counted_record"] / a_first["individuals_per_counted_record"]
        abundance["ratio"] = round(ratio, 2)
        abundance["label"] = ("more individuals per counted record" if ratio >= 1.5 else
                              "fewer individuals per counted record" if ratio <= 0.67 else
                              "similar individuals per counted record")
        abundance["note"] = (f"Average individuals per counted record: {a_first['individuals_per_counted_record']:g} in "
                             f"{a_first['label']} ({a_first['records_with_count']} counted records), "
                             f"{a_latest['individuals_per_counted_record']:g} in {a_latest['label']} "
                             f"({a_latest['records_with_count']} counted records).")
    else:
        compared = [p for p in (a_first, a_latest) if p]
        detail = ", ".join(f"{p['label']} has {p['records_with_count']}" for p in compared)
        abundance["note"] = (f"Individuals per counted record cannot be compared over time: an average needs at least "
                             f"{MIN_COUNTED} counted records in both periods{' (' + detail + ')' if detail else ''}. "
                             f"In all, {total_counted:,} of {abundance['records']:,} dated records here carry a count.")
    trend["presence_basis"] = "share of surveyed 2 km squares where it was recorded"
    trend["abundance"] = abundance
    return {
        "taxon": {**head, **_status_summary(statuses)},
        "area": {**({"lat": area[0], "lon": area[1], "radius_km": area[2]} if area else {"name": "Luxembourg", "box": LU_BOX}),
                 "commune": commune, "river": river},
        "cell_deg": CELL, "periods": periods,
        "years": [{"year": y, "records": per_year[y][0], "records_with_count": per_year[y][1],
                   "individuals_counted": per_year[y][2], "incomplete": y == INCOMPLETE_YEAR} for y in sorted(per_year)],
        # Squares per year from FIRST_MAP_YEAR on, for a year range picked on the page (summed there):
        # cells are [lat, lon, records, records with a count, individuals counted], lat/lon the square's centre.
        "map_years": {"first": FIRST_MAP_YEAR, "last": max(INCOMPLETE_YEAR, max(per_year, default=INCOMPLETE_YEAR)),
                      "incomplete": INCOMPLETE_YEAR,
                      "records_before": sum(n[0] for y, n in per_year.items() if y < FIRST_MAP_YEAR)},
        "year_squares": [{"year": y, "cells": [[la, lo, *v] for (la, lo), v in sorted(year_cells[y].items())]}
                         for y in sorted(year_cells)],
        "measures": {"presence": "records and 2 km squares occupied",
                     "abundance": "individuals counted, from records whose quantity is a plain number"},
        "placeholder_records": placeholder,
        "trend": trend,
    }
