"""Tag every location of a database with its commune, canton, nearest river and Natura 2000 site.

    .venv/bin/python tools/geo_annotate.py out/app/backend/data/LuxBiodiversity.db

Works on any database that has the generated ``location`` table (and ``occurrence`` for the record
counts). It does not touch the generated schema: the result goes to three side tables, rebuilt from
scratch in one transaction at each run (so the script can be run again at any time):

``location_geo(location_id PRIMARY KEY, commune, canton, river, river_dist_m, water_dist_m, protected_area)``
    one row per location. ``commune``/``canton``: the commune polygon that contains the point
    (NULL outside Luxembourg). ``river``/``river_dist_m``: the nearest NAMED watercourse within
    RIVER_M metres. ``water_dist_m``: the nearest primary or secondary watercourse, named or not,
    within RIVER_M metres. ``protected_area``: the name of a Natura 2000 site that contains the point.
``location_site(site_code, location_id)``
    every Natura 2000 site that contains the point (Habitats and Birds zones overlap).
``geo_catalogue(kind, key, label, detail, locations, records)``
    the communes, cantons, rivers and sites with their number of locations and records, for the
    selectors of the Map page.

Why 250 m: the watercourses are centre lines, not surfaces (the Moselle is about 130 m wide, the
Sûre and the Alzette 15-40 m), a valley-floor habitat extends a few hundred metres at most, and
citizen-science coordinates are commonly uncertain by 10-100 m. 250 m keeps a sighting on the bank
or in the riparian strip, and leaves out the plateau above the valley. Change with ``--river-m``.

The geometries are the full-precision ones of ``tools/geo_fetch.py`` (downloaded on first use),
in LUREF metres (EPSG:2169); points are looked up with shapely STRtree spatial indexes.
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import shapely
from pyproj import Transformer

sys.path.insert(0, str(Path(__file__).resolve().parent))
from geo_fetch import load_layers  # noqa: E402

RIVER_M = 250.0

SCHEMA = """
DROP TABLE IF EXISTS location_geo;
DROP TABLE IF EXISTS location_site;
DROP TABLE IF EXISTS geo_catalogue;
CREATE TABLE location_geo (
    location_id INTEGER PRIMARY KEY, commune TEXT, canton TEXT, river TEXT, river_dist_m REAL,
    water_dist_m REAL, protected_area TEXT);
CREATE TABLE location_site (site_code TEXT NOT NULL, location_id INTEGER NOT NULL,
    PRIMARY KEY (site_code, location_id)) WITHOUT ROWID;
CREATE TABLE geo_catalogue (kind TEXT NOT NULL, key TEXT NOT NULL, label TEXT, detail TEXT,
    locations INTEGER NOT NULL DEFAULT 0, records INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (kind, key)) WITHOUT ROWID;
"""
INDEXES = """
CREATE INDEX ix_location_geo_commune ON location_geo (commune, location_id) WHERE commune IS NOT NULL;
CREATE INDEX ix_location_geo_canton ON location_geo (canton, location_id) WHERE canton IS NOT NULL;
CREATE INDEX ix_location_geo_river ON location_geo (river, location_id) WHERE river IS NOT NULL;
CREATE INDEX ix_location_geo_water ON location_geo (location_id) WHERE water_dist_m IS NOT NULL;
CREATE INDEX ix_location_geo_protected ON location_geo (location_id) WHERE protected_area IS NOT NULL;
"""


def _segments(geoms: list) -> tuple[np.ndarray, np.ndarray]:
    """Cut lines into their two-point segments (a spatial index on whole rivers would be useless)."""
    parts = shapely.get_parts(np.asarray(geoms, dtype=object), return_index=True)
    lines, owner = shapely.get_parts(parts[0], return_index=True)  # multi-lines in collections
    owner = parts[1][owner]
    coords, index = shapely.get_coordinates(lines, return_index=True)
    same = index[1:] == index[:-1]
    pairs = np.stack([coords[:-1][same], coords[1:][same]], axis=1)
    return shapely.linestrings(pairs), owner[index[:-1][same]]


def _nearest(points: np.ndarray, geoms: list, limit: float) -> tuple[np.ndarray, np.ndarray]:
    """For each point, the index of the nearest geometry within ``limit`` metres (-1: none) and the distance."""
    segments, owner = _segments(geoms)
    tree = shapely.STRtree(segments)
    (point_index, segment_index), distance = tree.query_nearest(
        points, max_distance=limit, return_distance=True, all_matches=False)
    which = np.full(len(points), -1, dtype=np.int64)
    dist = np.full(len(points), np.nan)
    which[point_index] = owner[segment_index]
    dist[point_index] = distance
    return which, dist


def annotate(path: Path, river_m: float = RIVER_M) -> dict:
    started = time.time()
    layers = load_layers()
    db = sqlite3.connect(path, timeout=120)
    rows = db.execute("SELECT id, decimal_longitude, decimal_latitude FROM location").fetchall()
    ids = np.array([r[0] for r in rows], dtype=np.int64)
    lon = np.array([r[1] if r[1] is not None else np.nan for r in rows], dtype=float)
    lat = np.array([r[2] if r[2] is not None else np.nan for r in rows], dtype=float)
    # only what can be in or next to Luxembourg; the rest keeps NULLs
    usable = np.isfinite(lon) & np.isfinite(lat) & (lon > 5.5) & (lon < 6.8) & (lat > 49.3) & (lat < 50.3)
    x, y = Transformer.from_crs(4326, 2169, always_xy=True).transform(lon[usable], lat[usable])
    points = shapely.points(x, y)
    where = np.flatnonzero(usable)
    count = len(ids)

    commune = np.full(count, -1, dtype=np.int64)
    site_first = np.full(count, -1, dtype=np.int64)
    river = np.full(count, -1, dtype=np.int64)
    river_dist = np.full(count, np.nan)
    water_dist = np.full(count, np.nan)
    site_pairs: list[tuple[str, int]] = []
    if len(points):
        tree = shapely.STRtree(points)  # the polygons are the queries: shapely prepares them, so this is fast
        polygon, point = tree.query([c["geom"] for c in layers["communes"]], predicate="intersects")
        commune[where[point]] = polygon
        polygon, point = tree.query([s["geom"] for s in layers["natura"]], predicate="intersects")
        order = np.argsort(-polygon, kind="stable")  # the first site of the list (Habitats zones) names the place
        site_first[where[point[order]]] = polygon[order]
        site_pairs = [(layers["natura"][p]["code"], int(ids[where[q]])) for p, q in zip(polygon, point)]
        river[where], river_dist[where] = _nearest(points, [r["geom"] for r in layers["rivers"]], river_m)
        _, water_dist[where] = _nearest(points, layers["watercourses"], river_m)

    def name(layer: str, index: int, field: str = "name"):
        return layers[layer][index][field] if index >= 0 else None

    def metres(value: float):
        return None if np.isnan(value) else round(float(value), 1)

    geo_rows = [(int(ids[i]), name("communes", commune[i]), name("communes", commune[i], "canton"),
                 name("rivers", river[i]), metres(river_dist[i]), metres(water_dist[i]), name("natura", site_first[i]))
                for i in range(count)]

    db.execute("BEGIN IMMEDIATE")
    for statement in SCHEMA.split(";"):
        db.execute(statement)
    db.executemany("INSERT INTO location_geo VALUES (?, ?, ?, ?, ?, ?, ?)", geo_rows)
    db.executemany("INSERT OR IGNORE INTO location_site VALUES (?, ?)", site_pairs)
    for statement in INDEXES.split(";"):
        db.execute(statement)

    # the catalogue: every commune, canton, river and site, with how much was recorded there
    has_records = db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'occurrence'").fetchone()
    db.execute("CREATE TEMP TABLE location_records (location_id INTEGER PRIMARY KEY, n INTEGER)")
    if has_records:
        db.execute("""INSERT INTO location_records SELECT location_id, COUNT(*) FROM occurrence
                      WHERE location_id IS NOT NULL GROUP BY location_id""")
    catalogue = [("commune", c["name"], c["name"], c["canton"]) for c in layers["communes"]]
    catalogue += [("canton", canton, canton, None) for canton in sorted({c["canton"] for c in layers["communes"]})]
    catalogue += [("river", r["name"], r["name"], f"{r['cls']} · {r['km']} km") for r in layers["rivers"]]
    catalogue += [("site", s["code"], s["name"], s["kind"]) for s in layers["natura"]]
    catalogue += [("meta", "river_m", f"{river_m:g}", None),
                  ("meta", "annotated", datetime.now(timezone.utc).isoformat(timespec="seconds"), None)]
    db.executemany("INSERT INTO geo_catalogue (kind, key, label, detail) VALUES (?, ?, ?, ?)", catalogue)
    joined = "LEFT JOIN location_records r ON r.location_id = g.location_id"
    for kind, table, column in (("commune", "location_geo", "commune"), ("canton", "location_geo", "canton"),
                                ("river", "location_geo", "river"), ("site", "location_site", "site_code")):
        db.execute(f"""UPDATE geo_catalogue SET (locations, records) = (c.l, c.n) FROM
                       (SELECT g.{column} AS k, COUNT(*) AS l, COALESCE(SUM(r.n), 0) AS n FROM {table} g {joined}
                        WHERE g.{column} IS NOT NULL GROUP BY g.{column}) c
                       WHERE geo_catalogue.kind = '{kind}' AND geo_catalogue.key = c.k""")
    db.execute("DROP TABLE location_records")
    db.commit()
    db.execute("ANALYZE location_geo")
    db.execute("ANALYZE location_site")
    db.commit()
    result = {"locations": count, "in_a_commune": int((commune >= 0).sum()), "near_a_named_river": int((river >= 0).sum()),
              "near_a_watercourse": int(np.isfinite(water_dist).sum()), "in_natura_2000": int((site_first >= 0).sum()),
              "seconds": round(time.time() - started, 1)}
    db.close()
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("database", type=Path, help="the SQLite file to annotate")
    parser.add_argument("--river-m", type=float, default=RIVER_M, help="how near a river counts, in metres (default 250)")
    args = parser.parse_args()
    if not args.database.is_file():
        sys.exit(f"No such database: {args.database}")
    for key, value in annotate(args.database, args.river_m).items():
        print(f"{key}: {value:,}" if isinstance(value, int) else f"{key}: {value}")
