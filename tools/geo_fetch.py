"""Open geodata of Luxembourg for the Map page: communes, rivers, Natura 2000 sites.

Downloads the layers from data.public.lu (the national open data portal, which also publishes
the layers of geoportail.lu), keeps the raw files under ``data/geo/raw/`` (git-ignored) and writes
simplified WGS84 GeoJSON, small enough to serve, under ``explorer/static/geo/``::

    .venv/bin/python tools/geo_fetch.py            # download what is missing, rebuild the GeoJSON
    .venv/bin/python tools/geo_fetch.py --refresh  # download everything again

``tools/geo_annotate.py`` imports :func:`load_layers` from here to tag the locations of a database
with the full-precision geometries (in LUREF metres, EPSG:2169).

Needs shapely, pyproj and pyshp (``uv pip install --python .venv/bin/python shapely pyproj pyshp``).
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import urllib.request
import zipfile
from collections import defaultdict
from pathlib import Path

import shapely
from pyproj import Transformer
from shapely import wkb
from shapely.geometry import mapping, shape
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "geo" / "raw"
STATIC = ROOT / "explorer" / "static" / "geo"
PORTAL = "https://download.data.public.lu/resources"
CC0 = {"license": "Public Domain (CC0 1.0)", "license_url": "https://creativecommons.org/publicdomain/zero/1.0/"}

# What is downloaded: (file name, url). The dataset pages are in LAYERS below.
FILES = {
    "limadmin.geojson": f"{PORTAL}/limites-administratives-du-grand-duche-de-luxembourg/20261105-040012/limadmin.geojson",
    "cours-deau.gpkg": f"{PORTAL}/cours-deau/20261111-020331/cours-deau.gpkg",
    "ludh.zip": f"{PORTAL}/natura-2000-zones-speciales-de-conservation-zones-habitats/20260216-134236/ludh-20250613.zip",
    "ludo.zip": f"{PORTAL}/natura-2000-zones-de-protection-speciale-zones-oiseaux/20260216-134115/ludo-20250613.zip",
}

# The credit of each layer, shown in "Where does this data come from?" (role "geography").
LAYERS = [
    {"key": "communes", "title": "Administrative boundaries of the Grand Duchy of Luxembourg (communes and cantons)",
     "publisher": "Administration du cadastre et de la topographie", **CC0,
     "source_url": "https://data.public.lu/en/datasets/limites-administratives-du-grand-duche-de-luxembourg/",
     "file_url": FILES["limadmin.geojson"], "format": "GeoJSON", "published": "2026-11-05",
     "used_for": "Used for the commune filter and the commune outlines on the map"},
    {"key": "rivers", "title": "Watercourses (Cours d'eau: primary and secondary)",
     "publisher": "Administration de la gestion de l'eau", **CC0,
     "source_url": "https://data.public.lu/en/datasets/cours-deau/",
     "file_url": FILES["cours-deau.gpkg"], "format": "GeoPackage", "published": "2026-11-11",
     "used_for": "Used for the river filter, \"near a watercourse\" and the rivers on the map"},
    {"key": "natura", "title": "Natura 2000 sites (Habitats directive and Birds directive zones)",
     "publisher": "Ministère de l'Environnement, du Climat et de la Biodiversité", **CC0,
     "source_url": "https://data.public.lu/en/datasets/natura-2000-zones-speciales-de-conservation-zones-habitats/",
     "source_url_2": "https://data.public.lu/en/datasets/natura-2000-zones-de-protection-speciale-zones-oiseaux/",
     "file_url": FILES["ludh.zip"], "format": "Shapefile", "published": "2026-02-16",
     "used_for": "Used for the protected area filter and the Natura 2000 sites on the map"},
]

# The agency names the rivers in Luxembourgish or German; the page shows the usual French name first.
RIVER_ALIASES = {"Sauer": "Sûre (Sauer)", "Mosel": "Moselle (Mosel)"}
# Two stretches with the same name further apart than this are two different streams ("Millebaach").
HOMONYM_GAP_M = 3000

_to_wgs = Transformer.from_crs(2169, 4326, always_xy=True)
_to_luref = Transformer.from_crs(4326, 2169, always_xy=True)


def to_wgs(geom):
    return shapely.transform(geom, lambda xy: _column(_to_wgs, xy))


def to_luref(geom):
    return shapely.transform(geom, lambda xy: _column(_to_luref, xy))


def _column(transformer, xy):
    import numpy as np
    x, y = transformer.transform(xy[:, 0], xy[:, 1])
    return np.column_stack([x, y])


def download(refresh: bool = False) -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    for name, url in FILES.items():
        target = RAW / name
        if target.exists() and not refresh:
            continue
        print(f"downloading {name}", file=sys.stderr)
        request = urllib.request.Request(url, headers={"User-Agent": "geo-fetch/1.0"})
        with urllib.request.urlopen(request, timeout=120) as response:
            target.write_bytes(response.read())
    for name in ("ludh.zip", "ludo.zip"):
        folder = RAW / "natura"
        folder.mkdir(exist_ok=True)
        with zipfile.ZipFile(RAW / name) as archive:
            for member in archive.namelist():  # flat archives; never write outside the folder
                if "/" not in member and "\\" not in member:
                    (folder / member).write_bytes(archive.read(member))


def _gpkg_geometry(blob: bytes):
    """A GeoPackage geometry: an 8-byte header, an optional envelope, then WKB."""
    envelope = [0, 32, 48, 48, 64][(blob[3] >> 1) & 7]
    return wkb.loads(blob[8 + envelope:])


def _communes() -> list[dict]:
    data = json.loads((RAW / "limadmin.geojson").read_text(encoding="utf-8"))
    return [{"name": f["properties"]["COMMUNE"], "canton": f["properties"]["CANTON"],
             "code": f["properties"]["LAU2"], "geom": to_luref(shape(f["geometry"]))}
            for f in data["communes"]["features"]]


def _rivers(communes: list[dict]) -> tuple[list[dict], list]:
    """Named rivers (one entry per river, homonyms told apart by commune) and every watercourse line."""
    db = sqlite3.connect(RAW / "cours-deau.gpkg")
    named: dict[str, list] = defaultdict(list)
    everything = []
    for table, cls in (("Primäre Gewässer", "primary"), ("Sekundäre Gewässer", "secondary")):
        for blob, name in db.execute(f'SELECT geom, FIRST_TOPO FROM "{table}" WHERE geom IS NOT NULL'):
            geom = _gpkg_geometry(blob)
            if geom.is_empty:
                continue
            everything.append(geom)
            if name and name.strip():
                named[name.strip()].append((geom, cls))
    db.close()
    tree = shapely.STRtree([c["geom"] for c in communes])

    def commune_of(geom) -> str:
        middle = geom.interpolate(0.5, normalized=True) if geom.geom_type == "LineString" else geom.representative_point()
        hits = tree.query(middle, predicate="within")
        return communes[int(hits[0])]["name"] if len(hits) else ""

    rivers = []
    for name, parts in sorted(named.items()):
        label = RIVER_ALIASES.get(name, name)
        zones = unary_union([g.buffer(HOMONYM_GAP_M / 2) for g, _ in parts])
        zones = list(zones.geoms) if zones.geom_type == "MultiPolygon" else [zones]
        zones = [z for z in zones if z.area > 1e4]  # the union of buffers can leave slivers
        groups: dict[str, list] = defaultdict(list)
        for zone in zones:
            members = [(g, c) for g, c in parts if g.intersects(zone)]
            longest = max(members, key=lambda m: m[0].length)[0]
            where = commune_of(longest) if len(zones) > 1 else ""
            groups[f"{label} ({where})" if where else label].extend(members)
        for full, members in groups.items():
            geom = unary_union([g for g, _ in members])
            rivers.append({"name": full, "cls": "primary" if any(c == "primary" for _, c in members) else "secondary",
                           "km": round(geom.length / 1000, 1), "geom": geom})
    return rivers, everything


def _natura() -> list[dict]:
    import shapefile  # pyshp
    sites = []
    for stem, kind in (("LUDH_20250613", "Habitats directive"), ("LUDO_20250613", "Birds directive")):
        reader = shapefile.Reader(str(RAW / "natura" / stem), encoding="utf-8")
        for item in reader.iterShapeRecords():
            record = item.record.as_dict()
            geom = shape(item.shape.__geo_interface__)
            if not geom.is_valid:
                geom = geom.buffer(0)
            sites.append({"code": record["SITECODE"], "name": " ".join(record["SITENAME"].split()), "kind": kind,
                          "ha": round(geom.area / 10000), "geom": geom})
    return sites


def load_layers(refresh: bool = False) -> dict:
    """The three layers with shapely geometries in LUREF metres (EPSG:2169)."""
    download(refresh)
    communes = _communes()
    rivers, watercourses = _rivers(communes)
    return {"communes": communes, "rivers": rivers, "watercourses": watercourses, "natura": _natura()}


def _write(name: str, items: list[dict], tolerance: float, decimals: int = 5) -> int:
    features = []
    for item in items:
        geom = to_wgs(item["geom"].simplify(tolerance, preserve_topology=True))
        geom = shapely.set_precision(geom, 10 ** -decimals, mode="pointwise")
        features.append({"type": "Feature", "properties": {k: v for k, v in item.items() if k != "geom"},
                         "geometry": mapping(geom)})
    path = STATIC / name
    path.write_text(json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False,
                               separators=(",", ":")), encoding="utf-8")
    return path.stat().st_size


def build_static(layers: dict) -> None:
    STATIC.mkdir(parents=True, exist_ok=True)
    named = unary_union([r["geom"] for r in layers["rivers"]])
    unnamed = unary_union(layers["watercourses"]).difference(named.buffer(1))
    rivers = layers["rivers"] + [{"name": "", "cls": "secondary", "km": round(unnamed.length / 1000, 1), "geom": unnamed}]
    sizes = {"communes.geojson": _write("communes.geojson", layers["communes"], 12),
             "rivers.geojson": _write("rivers.geojson", rivers, 10),
             "natura.geojson": _write("natura.geojson", layers["natura"], 20)}
    counts = {"communes": f"{len(layers['communes'])} communes in {len({c['canton'] for c in layers['communes']})} cantons",
              "rivers": f"{len(layers['rivers'])} named watercourses · {round(sum(g.length for g in layers['watercourses']) / 1000):,} km of lines",
              "natura": f"{len(layers['natura'])} sites"}
    credits = [{**layer, "role": "geography", "count_text": counts[layer["key"]]} for layer in LAYERS]
    (STATIC / "sources.json").write_text(json.dumps(credits, ensure_ascii=False, indent=2), encoding="utf-8")
    for name, size in sizes.items():
        print(f"{name}: {size / 1024:.0f} kB")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--refresh", action="store_true", help="download the raw files again")
    build_static(load_layers(parser.parse_args().refresh))
