"""Species explorer on top of the backend BESSER generated.

This file is hand-written and lives outside the generated folder, so
regenerating the backend never overwrites it. It imports the generated
FastAPI app, adds a few read-only aggregation endpoints under
``/explorer/api`` and serves the page in ``static/``.

Run from the repository root::

    .venv/bin/python -m uvicorn explorer.app:app --port 8000

then open http://localhost:8000/explorer/
"""
from __future__ import annotations

import json
import os
import re
import sys
from functools import lru_cache
from pathlib import Path
from typing import Optional

HERE = Path(__file__).resolve().parent
BACKEND = Path(os.getenv("BACKEND_DIR", HERE.parent / "out" / "app" / "backend")).resolve()
os.environ.setdefault("DATABASE_URL", f"sqlite:///{BACKEND / 'data' / 'LuxBiodiversity.db'}")
sys.path.insert(0, str(BACKEND))

from fastapi import APIRouter, Depends, HTTPException, Query  # noqa: E402
from fastapi.responses import RedirectResponse, Response  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from database import get_db  # noqa: E402  (generated)
from main_api import app  # noqa: E402  (generated)


# The database is only read while the app runs: let SQLite keep it in memory-mapped pages and a large cache.
def _tune_sqlite() -> None:
    from sqlalchemy import event
    from database import engine  # generated
    if engine.url.drivername.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _pragmas(connection, _record):  # noqa: ANN001
            cursor = connection.cursor()
            for pragma in ("mmap_size = 4294967296", "cache_size = -262144", "temp_store = MEMORY"):
                cursor.execute(f"PRAGMA {pragma}")
            cursor.close()


try:
    _tune_sqlite()
except Exception:  # noqa: BLE001 - tuning is optional
    pass

router = APIRouter(prefix="/explorer/api", tags=["explorer"])

# IUCN categories that count as "threatened"
THREATENED = ("VU", "EN", "CR")

BASE = """
FROM occurrence o
JOIN taxon t ON t.id = o.taxon_id
JOIN event e ON e.id = o.event_id
JOIN location l ON l.id = o.location_id
"""


# Geography: tools/geo_annotate.py tags each location with its commune, canton, nearest river and
# Natura 2000 site in side tables (location_geo, location_site, geo_catalogue). The generated schema
# is not touched, and a database that was not annotated simply has no geography filters.
GEO_STATIC = HERE / "static" / "geo"
NEAR_WATER_M = 100  # "near a watercourse" in the page; location_geo keeps distances up to 250 m


def _has_geo(db: Session) -> bool:
    return len(_rows(db, """SELECT name FROM sqlite_master WHERE type = 'table'
                            AND name IN ('location_geo', 'location_site', 'geo_catalogue')""")) == 3


def _geo_filters(commune: Optional[str], canton: Optional[str], river: Optional[str], site: Optional[str],
                 near_water: Optional[float]) -> tuple[list[str], dict]:
    """Conditions on where a record was made; each one is an index lookup in the side tables."""
    where, params = [], {}
    inside = "o.location_id IN (SELECT location_id FROM {table} WHERE {test})"
    for name, value in (("commune", commune), ("canton", canton), ("river", river)):
        if value:
            where.append(inside.format(table="location_geo", test=f"{name} = :geo_{name}"))
            params[f"geo_{name}"] = value
    if site == "any":
        where.append(inside.format(table="location_geo", test="protected_area IS NOT NULL"))
    elif site:
        where.append(inside.format(table="location_site", test="site_code = :geo_site"))
        params["geo_site"] = site
    if near_water:
        where.append(inside.format(table="location_geo", test="water_dist_m IS NOT NULL AND water_dist_m <= :geo_near"))
        params["geo_near"] = near_water
    return where, params


# Common names: tools/vernacular_names.py puts English, French, German and Luxembourgish names from GBIF
# in the side table taxon_vernacular. Without it the page shows scientific names only.
def _has_names(db: Session) -> bool:
    return bool(_rows(db, "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'taxon_vernacular'"))


def _common_name(db: Session) -> str:
    """SQL for the English common name of taxon ``t`` (NULL without the side table)."""
    return ("(SELECT v.name_en FROM taxon_vernacular v WHERE v.taxon_id = t.id)" if _has_names(db) else "NULL")


def _filters(status: Optional[str], kingdom: Optional[str], year_from: Optional[int],
             year_to: Optional[int], taxon: Optional[int], q: Optional[str] = None,
             geo: Optional[tuple[list[str], dict]] = None, names: bool = False) -> tuple[str, dict]:
    """WHERE clause and parameters shared by all the endpoints."""
    where, params = ["l.decimal_latitude IS NOT NULL"], {}
    if geo:
        where += geo[0]
        params.update(geo[1])
    if status == "threatened":
        codes = ", ".join(f"'{code}'" for code in THREATENED)
        where.append(f"""o.taxon_id IN (SELECT tc.taxa FROM taxon_conservationstatus tc
                         JOIN conservationstatus s ON s.id = tc.conservation_statuses
                         WHERE s.category IN ({codes}))""")
    elif status:
        if not status.isdigit():
            raise HTTPException(422, "status must be 'threatened' or a status id")
        where.append("o.taxon_id IN (SELECT taxa FROM taxon_conservationstatus WHERE conservation_statuses = :status)")
        params["status"] = int(status)
    if kingdom:
        where.append("t.kingdom = :kingdom")
        params["kingdom"] = kingdom
    if year_from:
        where.append("e.event_date >= :date_from")
        params["date_from"] = f"{year_from:04d}-01-01"
    if year_to:
        where.append("e.event_date <= :date_to")
        params["date_to"] = f"{year_to:04d}-12-31"
    if taxon:
        where.append("o.taxon_id = :taxon")
        params["taxon"] = taxon
    if q and q.strip():
        if names:   # the scientific name, or a common name in any of the four languages
            where.append("""(t.scientific_name LIKE :q OR t.id IN (SELECT taxon_id FROM taxon_vernacular
                             WHERE name_en LIKE :q OR name_fr LIKE :q OR name_de LIKE :q OR name_lb LIKE :q))""")
        else:
            where.append("t.scientific_name LIKE :q")
        params["q"] = f"%{q.strip()}%"
    return "WHERE " + " AND ".join(where), params


# The database is read-only while the app runs, and the whole-table aggregations take seconds on 5 million
# records, so query results are kept in memory. The cache is emptied when the database file changes.
_CACHE: dict = {}
_CACHE_LOCK = __import__("threading").Lock()
_CACHE_STAMP: list = [None]
_DB_FILE = os.environ["DATABASE_URL"].replace("sqlite:///", "", 1) if os.environ["DATABASE_URL"].startswith("sqlite:///") else None


def _rows(db: Session, sql: str, params: dict | None = None) -> list[dict]:
    if _DB_FILE is None:
        return [dict(row._mapping) for row in db.execute(text(sql), params or {})]
    try:
        stat = os.stat(_DB_FILE)
        stamp = (stat.st_mtime_ns, stat.st_size)
    except OSError:
        stamp = None
    if stamp != _CACHE_STAMP[0] or len(_CACHE) > 400:
        _CACHE.clear()
        _CACHE_STAMP[0] = stamp
    key = (sql, tuple(sorted((params or {}).items())))
    rows = _CACHE.get(key)
    if rows is None:
        with _CACHE_LOCK:                    # one query at a time: simultaneous visitors share the result
            rows = _CACHE.get(key)
            if rows is None:
                rows = _CACHE[key] = [dict(row._mapping) for row in db.execute(text(sql), params or {})]
    return [dict(row) for row in rows]


@lru_cache(maxsize=1)
def _status_catalogue(db_url: str) -> list[dict]:
    """Statuses with their number of taxa and records (computed once)."""
    from database import SessionLocal
    with SessionLocal() as db:
        return _rows(db, """
            SELECT s.id, s.label, s.scheme, s.category, COUNT(DISTINCT tc.taxa) AS taxa,
                   (SELECT COUNT(*) FROM occurrence o WHERE o.taxon_id IN
                       (SELECT taxa FROM taxon_conservationstatus WHERE conservation_statuses = s.id)) AS records
            FROM conservationstatus s
            LEFT JOIN taxon_conservationstatus tc ON tc.conservation_statuses = s.id
            GROUP BY s.id ORDER BY s.scheme, records DESC""")


@router.get("/sources")
def sources(db: Session = Depends(get_db)):
    """Where the data comes from: the archives, the tables they fill, the datasets inside."""
    path = BACKEND / "data" / "sources.json"
    geography = GEO_STATIC / "sources.json"  # the open geodata layers (role "geography"), see tools/geo_fetch.py
    layers = json.loads(geography.read_text(encoding="utf-8")) if geography.exists() and _has_geo(db) else []
    tables = ["occurrence", "taxon", "location", "event", "dataset", "multimedia", "conservationstatus"]
    return {
        "sources": (json.loads(path.read_text(encoding="utf-8")) if path.exists() else []) + layers,
        "tables": [{"name": name, "rows": _rows(db, f"SELECT COUNT(*) AS n FROM {name}")[0]["n"]} for name in tables],
        "datasets": _rows(db, """SELECT d.dataset_name AS name, d.dataset_id AS id, COUNT(*) AS records,
                                        CAST(strftime('%Y', MIN(e.event_date)) AS INTEGER) AS first_year,
                                        CAST(strftime('%Y', MAX(e.event_date)) AS INTEGER) AS last_year
                                 FROM occurrence o JOIN dataset d ON d.id = o.dataset_id
                                 JOIN event e ON e.id = o.event_id GROUP BY d.id ORDER BY records DESC"""),
        "database": os.environ["DATABASE_URL"].rsplit("/", 1)[-1],
    }


@router.get("/catalogue")
def catalogue(db: Session = Depends(get_db)):
    """What can be filtered on: statuses, kingdoms and the range of years."""
    years = _rows(db, "SELECT MIN(event_date) AS first, MAX(event_date) AS last FROM event")[0]
    return {
        "statuses": _status_catalogue(os.environ["DATABASE_URL"]),
        "kingdoms": [r["kingdom"] for r in _rows(
            db, "SELECT kingdom FROM taxon WHERE kingdom IS NOT NULL GROUP BY kingdom ORDER BY COUNT(*) DESC")],
        "year_min": int(str(years["first"])[:4]),
        "year_max": int(str(years["last"])[:4]),
        "datasets": _rows(db, """SELECT d.dataset_name AS name, COUNT(*) AS records FROM occurrence o
                                 JOIN dataset d ON d.id = o.dataset_id GROUP BY d.id ORDER BY records DESC"""),
    }


def _common(status: Optional[str] = None, kingdom: Optional[str] = None,
            year_from: Optional[int] = Query(None, ge=1700, le=2100),
            year_to: Optional[int] = Query(None, ge=1700, le=2100),
            taxon: Optional[int] = None, q: Optional[str] = Query(None, max_length=80),
            commune: Optional[str] = Query(None, max_length=80), canton: Optional[str] = Query(None, max_length=80),
            river: Optional[str] = Query(None, max_length=120), site: Optional[str] = Query(None, max_length=20),
            near_water: Optional[float] = Query(None, gt=0, le=250),
            db: Session = Depends(get_db)) -> tuple[str, dict]:
    geo = _geo_filters(commune, canton, river, site, near_water)
    if geo[0] and not _has_geo(db):
        raise HTTPException(409, "This database has no geography yet: run tools/geo_annotate.py on it")
    return _filters(status, kingdom, year_from, year_to, taxon, q, geo, names=bool(q) and _has_names(db))


@router.get("/geo")
def geo(db: Session = Depends(get_db)):
    """The communes, cantons, rivers and Natura 2000 sites one can filter on, with their record counts."""
    if not _has_geo(db):
        return {"available": False}
    kinds: dict[str, list] = {"commune": [], "canton": [], "river": [], "site": [], "meta": []}
    for row in _rows(db, "SELECT kind, key, label, detail, locations, records FROM geo_catalogue ORDER BY label"):
        kinds.setdefault(row.pop("kind"), []).append(row)
    meta = {row["key"]: row["label"] for row in kinds["meta"]}
    return {"available": True, "river_m": float(meta.get("river_m", 250)), "near_water_m": NEAR_WATER_M,
            "annotated": meta.get("annotated"), "communes": kinds["commune"], "cantons": kinds["canton"],
            "rivers": kinds["river"], "sites": kinds["site"]}


@router.get("/geo/options")
def geo_options(commune: Optional[str] = Query(None, max_length=80), river: Optional[str] = Query(None, max_length=120),
                site: Optional[str] = Query(None, max_length=20), near_water: Optional[float] = Query(None, gt=0, le=250),
                db: Session = Depends(get_db)):
    """The place filters narrow each other: for the communes, the rivers and the Natura 2000 sites, the values
    that have records together with the OTHER place filters set (a list is not narrowed by its own value), with
    their number of records. A list is null when no other place filter is set: the page then shows /geo's."""
    if not _has_geo(db):
        raise HTTPException(409, "This database has no geography yet: run tools/geo_annotate.py on it")

    def conditions(skip: str) -> tuple[list[str], dict]:
        where, params = [], {}
        if commune and skip != "commune":
            where.append("lg.commune = :commune"); params["commune"] = commune
        if river and skip != "river":
            where.append("lg.river = :river"); params["river"] = river
        if site and skip != "site":
            if site == "any":
                where.append("lg.protected_area IS NOT NULL")
            else:
                where.append("lg.location_id IN (SELECT location_id FROM location_site WHERE site_code = :site)")
                params["site"] = site
        if near_water:
            where.append("lg.water_dist_m IS NOT NULL AND lg.water_dist_m <= :near"); params["near"] = near_water
        return where, params

    def facet(skip: str, key: str, source: str, not_null: str) -> Optional[list[dict]]:
        where, params = conditions(skip)
        if not where:
            return None
        return _rows(db, f"""SELECT {key} AS key, COUNT(*) AS records FROM {source}
                             JOIN occurrence o ON o.location_id = lg.location_id
                             WHERE {not_null} AND {' AND '.join(where)} GROUP BY 1 ORDER BY 2 DESC""", params)

    sites = facet("site", "ls.site_code", "location_site ls JOIN location_geo lg ON lg.location_id = ls.location_id",
                  "1 = 1")
    if sites is not None:   # "Inside a Natura 2000 site": the records in any of them, once each
        where, params = conditions("site")
        inside = _rows(db, f"""SELECT COUNT(*) AS records FROM location_geo lg JOIN occurrence o
                               ON o.location_id = lg.location_id
                               WHERE lg.protected_area IS NOT NULL AND {' AND '.join(where)}""", params)[0]
        sites.insert(0, {"key": "any", "records": inside["records"]})
    return {"communes": facet("commune", "lg.commune", "location_geo lg", "lg.commune IS NOT NULL"),
            "rivers": facet("river", "lg.river", "location_geo lg", "lg.river IS NOT NULL"),
            "sites": sites}


@router.get("/summary")
def summary(f: tuple = Depends(_common), db: Session = Depends(get_db)):
    where, params = f
    totals = _rows(db, f"""SELECT COUNT(*) AS records, COUNT(DISTINCT o.taxon_id) AS taxa,
                                  COUNT(DISTINCT o.location_id) AS places {BASE} {where}""", params)[0]
    years = _rows(db, f"""SELECT CAST(strftime('%Y', e.event_date) AS INTEGER) AS year, COUNT(*) AS records
                          {BASE} {where} GROUP BY year ORDER BY year""", params)
    return {**totals, "years": years}


@router.get("/grid")
def grid(f: tuple = Depends(_common), cell: float = Query(0.02, ge=0.002, le=0.5),
         db: Session = Depends(get_db)):
    """Records grouped in square cells of ``cell`` degrees, for the map."""
    where, params = f
    return _rows(db, f"""
        SELECT ROUND(ROUND(l.decimal_latitude / :cell) * :cell, 4) AS lat,
               ROUND(ROUND(l.decimal_longitude / :cell) * :cell, 4) AS lon,
               COUNT(*) AS records, COUNT(DISTINCT o.taxon_id) AS taxa
        {BASE} {where} GROUP BY lat, lon""", {**params, "cell": cell})


@router.get("/cell")
def cell_detail(lat: float, lon: float, f: tuple = Depends(_common), cell: float = Query(0.02, ge=0.002, le=0.5),
                db: Session = Depends(get_db)):
    """What was recorded in one square of the map, for the current filters."""
    where, params = f
    where += """ AND ROUND(ROUND(l.decimal_latitude / :cell) * :cell, 4) = ROUND(:lat, 4)
                 AND ROUND(ROUND(l.decimal_longitude / :cell) * :cell, 4) = ROUND(:lon, 4)"""
    params = {**params, "cell": cell, "lat": lat, "lon": lon}
    totals = _rows(db, f"""SELECT COUNT(*) AS records, COUNT(DISTINCT o.taxon_id) AS taxa,
                                  MIN(e.event_date) AS first_date, MAX(e.event_date) AS last_date,
                                  COUNT(DISTINCT o.recorded_by) AS recorders {BASE} {where}""", params)[0]
    localities = _rows(db, f"""SELECT l.verbatim_locality AS name, COUNT(*) AS records {BASE} {where}
                               AND l.verbatim_locality IS NOT NULL GROUP BY 1 ORDER BY 2 DESC LIMIT 3""", params)
    species_here = _rows(db, f"""
        SELECT t.id, t.scientific_name AS name, {_common_name(db)} AS common_name, COUNT(*) AS records,
               CAST(strftime('%Y', MAX(e.event_date)) AS INTEGER) AS last_year,
               (SELECT GROUP_CONCAT(DISTINCT s.category) FROM taxon_conservationstatus tc
                  JOIN conservationstatus s ON s.id = tc.conservation_statuses
                  WHERE tc.taxa = t.id AND s.category IN ('VU', 'EN', 'CR')) AS threat,
               EXISTS (SELECT 1 FROM taxon_conservationstatus tc JOIN conservationstatus s
                       ON s.id = tc.conservation_statuses WHERE tc.taxa = t.id AND s.scheme = 'Invasive') AS invasive
        {BASE} {where} GROUP BY t.id ORDER BY records DESC LIMIT 12""", params)
    return {**totals, "localities": localities, "species": species_here}


@router.get("/species")
def species(f: tuple = Depends(_common), limit: int = Query(60, ge=1, le=500),
            db: Session = Depends(get_db)):
    """The most recorded taxa for the current filters."""
    where, params = f
    return _rows(db, f"""
        SELECT t.id, t.scientific_name AS name, {_common_name(db)} AS common_name, t.kingdom, t.phylum,
               COUNT(*) AS records,
               CAST(strftime('%Y', MAX(e.event_date)) AS INTEGER) AS last_year,
               (SELECT GROUP_CONCAT(s.label, ' | ') FROM taxon_conservationstatus tc
                  JOIN conservationstatus s ON s.id = tc.conservation_statuses WHERE tc.taxa = t.id) AS statuses
        {BASE} {where} GROUP BY t.id ORDER BY records DESC LIMIT :limit""", {**params, "limit": limit})


@router.get("/species/{taxon_id}")
def species_detail(taxon_id: int,
                   year_from: Optional[int] = Query(None, ge=1700, le=2100),
                   year_to: Optional[int] = Query(None, ge=1700, le=2100),
                   db: Session = Depends(get_db)):
    """One taxon: statuses, records per year, photos and where it was recorded.

    ``year_from`` / ``year_to`` limit the records per year, the datasets and the places to those years;
    statuses and photos describe the taxon and are not limited."""
    found = _rows(db, f"""SELECT t.id, t.scientific_name AS name, {_common_name(db)} AS common_name, t.kingdom,
                              t.phylum, t.taxon_rank FROM taxon t WHERE t.id = :id""", {"id": taxon_id})
    if not found:
        raise HTTPException(404, "Unknown taxon")
    where, params = _filters(None, None, year_from, year_to, taxon_id)
    return {
        **found[0],
        "statuses": _rows(db, """SELECT s.label, s.scheme FROM taxon_conservationstatus tc
                                 JOIN conservationstatus s ON s.id = tc.conservation_statuses
                                 WHERE tc.taxa = :id ORDER BY s.scheme""", {"id": taxon_id}),
        "years": _rows(db, f"""SELECT CAST(strftime('%Y', e.event_date) AS INTEGER) AS year, COUNT(*) AS records
                               {BASE} {where} GROUP BY year ORDER BY year""", params),
        "datasets": _rows(db, f"""SELECT d.dataset_name AS name, COUNT(*) AS records {BASE}
                                  JOIN dataset d ON d.id = o.dataset_id {where}
                                  GROUP BY d.id ORDER BY records DESC""", params),
        # citizen-science photos are CC BY / CC BY-NC: the page shows creator and licence with each one
        "photos": _rows(db, """SELECT m.identifier AS url, m.title, m.creator, m.rights_holder,
                                      m.multimedia_license AS license, m.publisher, m."references" AS link
                               FROM multimedia m
                               JOIN occurrence o ON o.id = m.occurrence_id
                               WHERE o.taxon_id = :id AND m.identifier LIKE 'https://%' LIMIT 8""", {"id": taxon_id}),
        "points": _rows(db, f"""SELECT l.decimal_latitude AS lat, l.decimal_longitude AS lon, l.locality,
                                       COUNT(*) AS records, MAX(e.event_date) AS last_date
                                {BASE} {where} GROUP BY l.id ORDER BY last_date DESC LIMIT 3000""", params),
    }


# Views: charts, maps and forecasts the assistant's tools stored as <id>.json (see app/build_app.py,
# "Views"). The chat panel finds the marker [[view:<id>]] in an answer and fetches the view here.
VIEWS = Path(os.getenv("LUX_VIEWS_DIR", BACKEND / "data" / "views")).resolve()
VIEW_ID = re.compile(r"[0-9a-f]{16}")


@router.get("/views/{view_id}")
def view(view_id: str):
    """One stored view (a JSON document). Views never change once written, so they may be cached."""
    if not VIEW_ID.fullmatch(view_id):
        raise HTTPException(404, "Unknown view")
    path = VIEWS / f"{view_id}.json"
    if not path.is_file():
        raise HTTPException(404, "Unknown view")
    return Response(path.read_bytes(), media_type="application/json",
                    headers={"Cache-Control": "public, max-age=31536000, immutable"})


app.include_router(router)

# the "Introduce a species" tool (its page is explorer/static/introduce.html); before the static mount
from explorer.introduce import router as introduce_router  # noqa: E402
app.include_router(introduce_router)


@app.get("/explorer", include_in_schema=False)
def _explorer_redirect():
    return RedirectResponse("/explorer/")


app.mount("/explorer", StaticFiles(directory=HERE / "static", html=True), name="explorer")


def _warm_up() -> None:
    """Run the unfiltered map queries once at start, so the first visitor does not wait for them."""
    from database import SessionLocal
    try:
        with SessionLocal() as db:
            everything = _filters(None, None, None, None, None)
            summary(everything, db)
            grid(everything, 0.02, db)
            sources(db)
            invasive = [str(r["id"]) for r in _rows(db, "SELECT id FROM conservationstatus WHERE scheme = 'Invasive'")]
            for status in ("threatened", *invasive):    # the filters people pick first on the Explorer
                try:
                    chosen = _filters(status, None, None, None, None)
                    summary(chosen, db)
                    grid(chosen, 0.02, db)
                except Exception:  # noqa: BLE001
                    pass
            from explorer import introduce      # the game: its species tiles and the surveyed squares of the timeline
            introduce.candidates(db)
            introduce._surveyed(str(db.get_bind().url), None, (None, None))
            introduce._matrix_for(introduce._db_signature(db))       # typical companions: squares x taxa
            for name in introduce.field_studies():                    # field evidence: national overlap
                try:
                    introduce._field_national(str(db.get_bind().url), name)
                except Exception:  # noqa: BLE001
                    pass
    except Exception:       # noqa: BLE001 - warming is optional
        pass


if os.getenv("EXPLORER_WARM_UP", "1") != "0":
    import threading
    threading.Thread(target=_warm_up, daemon=True).start()
