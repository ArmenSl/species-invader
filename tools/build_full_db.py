"""Build the full Luxembourg database: the 926k database already in place, plus every occurrence
archive of the museum's IPT on disk (stage 1), plus the Luxembourg records of all other GBIF
datasets from the cache of tools/gbif_fetch_remainder.py (stage 2).

The existing schema is kept. Rows are appended to a COPY of the database (staging), mapped by
Darwin Core term rather than by column position, so archives of other shapes fit too.

    .venv/bin/python tools/build_full_db.py init      # copy the live database to out/full/backend/data
    .venv/bin/python tools/build_full_db.py stage1    # archives under data/ipt
    .venv/bin/python tools/build_full_db.py stage2    # GBIF cache (data/gbif_cache)
    .venv/bin/python tools/build_full_db.py finalize  # statuses, checklists, summaries, indexes, sources.json (no ANALYZE: see finalize)

Rules
* Only records in Luxembourg: countryCode LU when the archive has one (GBIF records: GBIF's country),
  otherwise coordinates inside the national border widened by 0.001 degrees (about 100 m, for points on
  the border rivers; GBIF's own country test has a similar tolerance). No coordinates and no
  country code: left out.
* occurrenceID is unique within a source; a GBIF dataset is loaded by one route only.
* The generated ORM reads enumerations strictly, so values outside the model's enumerations are mapped:
  basisOfRecord to HumanObservation / PreservedSpecimen (the original is kept in dynamicProperties),
  unknown kingdom / rank / qualifier / coordinate system to NULL.
* event.event_date and location coordinates are NOT NULL in the model: a record without a full date
  gets no event (what is known goes to dynamicProperties), a record without usable coordinates no location.
* GBIF records whose coordinateUncertaintyInMeters exceeds 5,000 m (obscured) are kept WITHOUT location.
* Records with occurrenceStatus "absent" are left out.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import sys
import time
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
from dwca_to_buml import (canonical_name, checklist_entries, checklist_label, classify_status,  # noqa: E402
                          iucn_category, parse_tagged_list, read_descriptor, read_metadata)

LIVE = ROOT / "out/app/backend/data/LuxBiodiversity.db"
STAGE_DIR = ROOT / "out/full/backend"
STAGE = STAGE_DIR / "data" / "LuxBiodiversity.db"
REPORT = ROOT / "out/full/build_report.json"
MAPPING = json.loads((ROOT / "out/lux/mapping.json").read_text(encoding="utf-8"))
STATUS_TAG = "Taxon status for Luxembourg"
BUFFER = 0.001
MAX_UNCERTAINTY = 5000
UNIDENTIFIED = "Unidentified (no scientific name in the source)"
COARSENED = {"ornitholu": 0.01}      # coordinates generalised to 0.01 degree cells: the border test gets that tolerance

ALREADY_LOADED = {"gbif_dataportal_occ_mnhnl": "data/obs", "gbif_random_occ_mnhnl": "data/random",
                  "gbif_fish_atlas_age": "data/ipt/gbif_fish_atlas_age/archive",
                  "gbif_water_directive_age": "data/ipt/gbif_water_directive_age/archive"}
MUSEUM_VOCAB_FIRST = ["mnhnl_occurrences_and_specimens", "birdringingeux"]
FETCHED_EARLIER = {"50c9509d-22c7-4a22-a47d-8c48425ef4a7": "data/gbif_inaturalist",
                   "8a863029-f435-446a-821e-275f4f641165": "data/gbif_observation_org",
                   "6ac3f774-d9fb-4796-b3e9-92bf6c81c084": "data/gbif_naturgucker"}

ENUMS = {c["term"]: c["literals"] for e in MAPPING["classes"] for c in e.get("columns", []) if c["kind"] == "enum"}
ENUM_CI = {term: {k.lower(): v for k, v in lit.items()} for term, lit in ENUMS.items()}
ENUM_CI["taxonRank"].update({"subspecies": "Sub_species", "subgenus": "Sub_Genus", "suborder": "Sub_Order",
                             "section": "Section_Plants", "hybrid": "Species_Hybrid", "aggregate": "Species_aggregate",
                             "species aggregate": "Species_aggregate", "infraspecific_name": "Sub_species",
                             "speciesgroup": "Species_Group", "group / species": "Species_Group", "complex": "Species_aggregate",
                             "specieshybrid": "Species_Hybrid", "subfamily": "subfamily", "unranked": None})
ENUM_CI["format"].update({"image/jpg": "image_jpeg", "jpeg": "image_jpeg", "jpg": "image_jpeg", "png": "image_png"})
BASIS = {"humanobservation": "HumanObservation", "observation": "HumanObservation", "machineobservation": "HumanObservation",
         "occurrence": "HumanObservation", "preservedspecimen": "PreservedSpecimen", "fossilspecimen": "PreservedSpecimen",
         "livingspecimen": "PreservedSpecimen", "materialsample": "PreservedSpecimen", "materialcitation": "PreservedSpecimen",
         "materialentity": "PreservedSpecimen"}
HIGHER = {"Genus", "Sub_Genus", "Family", "subfamily", "Order", "Sub_Order", "class_", "subclass", "phylum", "Kingdom"}

OCC_TERMS = [(c["term"], c["attribute"]) for c in MAPPING["classes"][0]["columns"]
             if c["term"] not in ("basisOfRecord", "identificationQualifier", "dynamicProperties", "occurrenceID",
                                  "organismQuantity", "organismQuantityType")]
OCC_COLS = (["id", "basis_of_record", "identification_qualifier", "dynamic_properties", "occurrence_id",
             "organism_quantity", "organism_quantity_type"] + [a for _, a in OCC_TERMS]
            + ["dataset_id", "event_id", "location_id", "taxon_id"])


def enum(term: str, value: str):
    return ENUM_CI[term].get((value or "").strip().lower()) if value else None


def full_date(text: str):
    """'2011-5-17', '2011-05-17T10:00', '2011-5-17/2011-5-17' -> '2011-05-17'; anything less -> None."""
    first = (text or "").strip().split("/")[0].split("T")[0].split(" ")[0]
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", first)
    if not m:
        m = re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", first)          # 07.10.2019
        if not m:
            return None
        m = (None, m[3], m[2], m[1])
    try:
        return date(int(m[1]), int(m[2]), int(m[3])).isoformat()
    except ValueError:
        return None


def archive_meta(root: Path) -> dict:
    """read_metadata, with the licence taken from <intellectualRights> (an abstract may cite other titles first)
    and XML entities resolved."""
    import html
    meta = read_metadata(root)
    path = root / "eml.xml"
    if path.exists():
        rights = re.search(r"<intellectualRights>(.*?)</intellectualRights>", path.read_text(encoding="utf-8", errors="replace"),
                           re.DOTALL)
        if rights:
            title = re.search(r"<citetitle>([^<]+)</citetitle>", rights.group(1))
            url = re.search(r'<ulink url="([^"]+)"', rights.group(1))
            if title:
                meta["license"] = " ".join(title.group(1).split())
            if url:
                meta["license_url"] = url.group(1)
    return {k: html.unescape(v) if isinstance(v, str) else v for k, v in meta.items()}


class Luxembourg:
    def __init__(self):
        import shapely
        from shapely.geometry import shape
        from shapely.ops import unary_union
        geo = json.loads((ROOT / "data/geo/raw/limadmin.geojson").read_text())
        self.shapely = shapely
        border = unary_union([shape(f["geometry"]) for f in geo["cantons"]["features"]])
        self.poly = border.buffer(BUFFER)
        shapely.prepare(self.poly)
        self.cache: dict[tuple, bool] = {}
        self.tolerance = BUFFER

    def widen(self, tolerance: float):
        """For a source whose coordinates are coarsened (ornitho.lu: 0.01 degree cells)."""
        if tolerance != self.tolerance:
            border = self.poly.buffer(-self.tolerance)
            self.poly = border.buffer(tolerance)
            self.shapely.prepare(self.poly)
            self.cache, self.tolerance = {}, tolerance

    def inside(self, lat: float, lon: float) -> bool:
        key = (lat, lon)
        hit = self.cache.get(key)
        if hit is None:
            hit = self.cache[key] = (49.43 < lat < 50.2 and 5.72 < lon < 6.55
                                     and bool(self.shapely.contains_xy(self.poly, lon, lat)))
        return hit


class Builder:
    def __init__(self):
        self.db = sqlite3.connect(STAGE)
        self.db.execute("PRAGMA journal_mode=OFF")
        self.db.execute("PRAGMA synchronous=OFF")
        self.db.execute("PRAGMA cache_size=-800000")
        self.lux = Luxembourg()
        db = self.db
        db.execute("""CREATE TABLE IF NOT EXISTS load_source (key TEXT PRIMARY KEY, route TEXT, title TEXT, publisher TEXT,
                      license TEXT, license_url TEXT, published TEXT, source_url TEXT, gbif_key TEXT, archive TEXT,
                      first_id INTEGER, last_id INTEGER, records INTEGER, stats TEXT)""")
        self.next = {t: (db.execute(f"SELECT COALESCE(MAX(id), 0) FROM {t}").fetchone()[0] + 1)
                     for t in ("occurrence", "dataset", "event", "location", "taxon", "multimedia", "conservationstatus")}
        self.datasets = {k: i for i, k in db.execute("SELECT id, dataset_id FROM dataset")}
        self.events = {k: i for i, k in db.execute("SELECT id, event_id FROM event")}
        self.locations = {tuple(r[1:]): r[0] for r in db.execute(
            "SELECT id, locality, verbatim_locality, decimal_latitude, decimal_longitude, verbatim_coordinates, "
            "verbatim_coordinate_system FROM location")}
        self.taxa: dict[tuple, int] = {}
        self.by_binomial: dict[str, list] = {}
        self.by_uninomial: dict[tuple, list] = {}
        for i, name, kingdom, phylum, rank in db.execute("SELECT id, scientific_name, kingdom, phylum, taxon_rank FROM taxon"):
            self.taxa.setdefault((name, kingdom, phylum or None, rank), i)
            self._index_taxon(i, name, kingdom, rank)
        self.status_ids = {label: i for i, label in db.execute("SELECT id, label FROM conservationstatus")}
        self.status_links: set = set()
        self.tag_cache: dict[str, list] = {}
        self.pending: dict[str, list] = {t: [] for t in ("dataset", "event", "location", "taxon", "occurrence", "multimedia")}
        self.unmapped: Counter = Counter()

    # -- shared entities -------------------------------------------------
    def _index_taxon(self, i, name, kingdom, rank):
        canon = canonical_name(name or "")
        if canon:
            self.by_binomial.setdefault(canon, []).append((i, kingdom, rank))
        elif name:
            self.by_uninomial.setdefault((name.split()[0].lower(), rank), []).append((i, kingdom, rank))

    @staticmethod
    def _best(candidates, kingdom):
        same = [c for c in candidates or [] if not c[1] or not kingdom or c[1] == kingdom]
        if not same:
            return None
        return max(same, key=lambda c: (c[2] == "Species", c[1] == kingdom, -c[0]))[0]

    def taxon_exact(self, name, kingdom, phylum, rank):
        key = (name, kingdom, phylum or None, rank)
        found = self.taxa.get(key)
        if found is None:
            found = self.taxa[key] = self.next["taxon"]
            self.next["taxon"] += 1
            self.pending["taxon"].append((found, name, kingdom, phylum or None, rank))
            self._index_taxon(found, name, kingdom, rank)
        return found

    def taxon_match(self, names: list, name: str, kingdom, phylum, rank):
        """A taxon already in the database with the same genus and species (so the records share its
        conservation statuses), else a new one."""
        for candidate in names:
            canon = canonical_name(candidate or "") if candidate else None
            if canon:
                found = self._best(self.by_binomial.get(canon), kingdom)
                if found:
                    return found
        if rank in HIGHER and name:
            found = self._best(self.by_uninomial.get((name.split()[0].lower(), rank)), kingdom)
            if found:
                return found
        return self.taxon_exact(name, kingdom, phylum, rank)

    def dataset(self, key: str, name: str) -> int:
        found = self.datasets.get(key)
        if found is None:
            found = self.datasets[key] = self.next["dataset"]
            self.next["dataset"] += 1
            self.pending["dataset"].append((found, key, name or key))
        return found

    def event(self, key: str, values: tuple) -> int:
        found = self.events.get(key)
        if found is None:
            found = self.events[key] = self.next["event"]
            self.next["event"] += 1
            self.pending["event"].append((found, key) + values)
        return found

    def location(self, values: tuple) -> int:
        found = self.locations.get(values)
        if found is None:
            found = self.locations[values] = self.next["location"]
            self.next["location"] += 1
            self.pending["location"].append((found,) + values)
        return found

    def flush(self, force=False):
        if not force and len(self.pending["occurrence"]) < 20000:
            return
        db, p = self.db, self.pending
        db.executemany("INSERT INTO dataset (id, dataset_id, dataset_name) VALUES (?,?,?)", p["dataset"])
        db.executemany("INSERT INTO event (id, event_id, parent_event_id, event_date, verbatim_event_date, habitat, "
                       "sampling_protocol, event_remarks) VALUES (?,?,?,?,?,?,?,?)", p["event"])
        db.executemany("INSERT INTO location (id, locality, verbatim_locality, decimal_latitude, decimal_longitude, "
                       "verbatim_coordinates, verbatim_coordinate_system, geodetic_datum) VALUES (?,?,?,?,?,?,?,'WGS84')",
                       p["location"])
        db.executemany("INSERT INTO taxon (id, scientific_name, kingdom, phylum, taxon_rank) VALUES (?,?,?,?,?)", p["taxon"])
        db.executemany(f"INSERT INTO occurrence ({', '.join(OCC_COLS)}) VALUES ({','.join('?' * len(OCC_COLS))})",
                       p["occurrence"])
        db.executemany('INSERT INTO multimedia (id, multimedia_type, multimedia_format, identifier, "references", title, '
                       "creator, publisher, multimedia_license, rights_holder, occurrence_id) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                       p["multimedia"])
        for rows in p.values():
            rows.clear()

    # -- one record --------------------------------------------------------
    def add(self, rec: dict, src: dict, stats: Counter, seen: set, museum_vocab: bool, trusted_country: bool = False):
        """rec: Darwin Core term -> text. Returns the new occurrence id, or None when the record is left out."""
        g = rec.get
        oid = (g("occurrenceID") or g("_id") or "").strip()
        if oid in seen:
            stats["left out: duplicate occurrenceID"] += 1
            return None
        if (g("occurrenceStatus") or "").strip().lower() == "absent":
            stats["left out: occurrenceStatus absent"] += 1
            return None
        lat = lon = None
        try:
            lat, lon = float(g("decimalLatitude").replace(",", ".")), float(g("decimalLongitude").replace(",", "."))
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                lat = lon = None
        except (ValueError, AttributeError, TypeError):
            pass
        code = (g("countryCode") or "").strip().upper()
        if not trusted_country:
            if code and code != "LU":
                stats["left out: countryCode not LU"] += 1
                return None
            if not code:
                if lat is None:
                    stats["left out: no coordinates and no country code"] += 1
                    return None
                if not self.lux.inside(lat, lon):
                    stats["left out: coordinates outside Luxembourg"] += 1
                    return None
        seen.add(oid)
        extra = []
        # basis of record
        raw_basis = (g("basisOfRecord") or "").strip()
        basis = BASIS.get(raw_basis.replace("_", "").replace(" ", "").lower())
        if basis is None:
            basis = "HumanObservation"
            self.unmapped[f"basisOfRecord={raw_basis}"] += 1
        if basis != raw_basis:
            extra.append(f"basisOfRecord: {raw_basis or 'not given'}")
        # dataset
        ds_key, ds_name = (g("datasetID") or "").strip(), (g("datasetName") or "").strip()
        if not ds_key:
            ds_key = f"{src['key']}:{ds_name}" if ds_name else src["key"]
        dataset_id = self.dataset(ds_key, ds_name or src["title"])
        # event
        raw_date = (g("eventDate") or "").strip()
        day = full_date(raw_date)
        event_id = None
        if day:
            values = ((g("parentEventID") or "").strip() or None, day, (g("verbatimEventDate") or "").strip() or raw_date,
                      (g("habitat") or "").strip() or None, (g("samplingProtocol") or "").strip() or None,
                      (g("eventRemarks") or "").strip() or None)
            key = (g("eventID") or "").strip()
            if not key:
                key = "x-" + hashlib.sha1("|".join([ds_key, (g("recordedBy") or "").strip()]
                                                   + [v or "" for v in values]).encode()).hexdigest()[:16]
            event_id = self.event(key, values)
        else:
            stats["without a full date (no event)"] += 1
            known = raw_date or (g("verbatimEventDate") or "").strip() or (g("year") or "")
            if known:
                extra.append(f"eventDate: {known}")
        # location
        location_id = None
        uncertainty = g("coordinateUncertaintyInMeters")
        try:
            obscured = trusted_country and uncertainty not in (None, "") and float(uncertainty) > MAX_UNCERTAINTY
        except ValueError:
            obscured = False
        if lat is not None and not obscured:
            location_id = self.location(((g("locality") or "").strip() or None, (g("verbatimLocality") or "").strip() or None,
                                         lat, lon, (g("verbatimCoordinates") or "").strip() or None,
                                         enum("verbatimCoordinateSystem", g("verbatimCoordinateSystem"))))
        else:
            if obscured:
                stats["kept without location: coordinate uncertainty > 5 km (obscured or imprecise)"] += 1
                extra.append(f"coordinates not used: uncertainty {float(uncertainty):.0f} m")
            else:
                stats["kept without location: no coordinates"] += 1
            place = (g("locality") or g("verbatimLocality") or "").strip()
            if place:
                extra.append(f"locality: {place}")
        # taxon
        name = (g("scientificName") or "").strip()
        taxon_id = None
        if name:
            kingdom, rank = enum("kingdom", g("kingdom")), enum("taxonRank", g("taxonRank"))
            if g("kingdom") and not kingdom and g("kingdom").strip().lower() != "incertae sedis":
                self.unmapped[f"kingdom={g('kingdom')}"] += 1
            if g("taxonRank") and not rank:
                self.unmapped[f"taxonRank={g('taxonRank')}"] += 1
            phylum = (g("phylum") or "").strip() or None
            if museum_vocab:
                taxon_id = self.taxon_exact(name, kingdom, phylum, rank)
            else:
                author = (g("scientificNameAuthorship") or "").strip()
                full = f"{name} {author}" if author and author not in name else name
                taxon_id = self.taxon_match([name, g("_species"), g("_binomial")], full, kingdom, phylum, rank)
        else:
            stats["kept without taxon: no scientific name"] += 1
        # conservation statuses carried by the record
        dynamic = (g("dynamicProperties") or "").strip()
        if dynamic and taxon_id and STATUS_TAG in dynamic:
            labels = self.tag_cache.get(dynamic)
            if labels is None:
                labels = self.tag_cache[dynamic] = parse_tagged_list(dynamic, STATUS_TAG)
            for label in labels:
                self.status_links.add((taxon_id, label))
        if extra:
            dynamic = " | ".join(([dynamic] if dynamic else []) + extra)
        quantity, quantity_type = (g("organismQuantity") or "").strip(), (g("organismQuantityType") or "").strip()
        if not quantity and (g("individualCount") or "").strip():
            quantity, quantity_type = g("individualCount").strip(), "Individuals"
        qualifier = enum("identificationQualifier", g("identificationQualifier"))
        if g("identificationQualifier") and not qualifier:
            self.unmapped[f"identificationQualifier={g('identificationQualifier')}"] += 1
            dynamic = " | ".join(([dynamic] if dynamic else []) + [f"identificationQualifier: {g('identificationQualifier').strip()}"])
        number = self.next["occurrence"]
        self.next["occurrence"] += 1
        self.pending["occurrence"].append(
            (number, basis, qualifier, dynamic or None, oid, quantity or None, quantity_type or None)
            + tuple((g(term) or "").strip() or None for term, _ in OCC_TERMS)
            + (dataset_id, event_id, location_id, taxon_id))
        stats["loaded"] += 1
        return number

    def add_media(self, occurrence: int, kind, fmt, identifier, references, title, creator, publisher, licence, holder,
                  stats: Counter):
        identifier = (identifier or "").strip()
        if not identifier:
            return
        fmt_name = enum("format", fmt)
        if fmt_name is None:
            ext = identifier.rsplit(".", 1)[-1].lower()[:4]
            fmt_name = enum("format", ext) or ("image_jpeg" if (kind or "StillImage") == "StillImage" else None)
            if fmt_name is None:
                stats["media left out: format not in the model"] += 1
                return
        self.pending["multimedia"].append((self.next["multimedia"], (kind or "StillImage").strip(), fmt_name, identifier,
                                           (references or "").strip() or identifier, (title or "").strip() or identifier,
                                           (creator or "").strip() or None, (publisher or "").strip() or None,
                                           (licence or "").strip() or None, (holder or "").strip() or None, occurrence))
        self.next["multimedia"] += 1
        stats["photos"] += 1

    def record_source(self, src: dict, first: int, stats: Counter):
        last = self.next["occurrence"] - 1
        self.flush(force=True)
        self.db.execute("INSERT OR REPLACE INTO load_source VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (src["key"], src["route"], src["title"], src.get("publisher"), src.get("license"),
                         src.get("license_url"), src.get("published"), src.get("source_url"), src.get("gbif_key"),
                         src.get("archive"), first, last, stats["loaded"], json.dumps(dict(stats), ensure_ascii=False)))
        self.db.commit()

    # -- an archive on disk --------------------------------------------------
    def load_archive(self, folder: str, museum_vocab: bool):
        root = ROOT / folder
        name = Path(folder).parent.name
        if self.db.execute("SELECT 1 FROM load_source WHERE key = ?", (name,)).fetchone():
            print(f"{name}: already loaded", flush=True)
            return
        started = time.time()
        files = read_descriptor(root)
        core = files[0]
        meta = archive_meta(root)
        gbif_key = (meta.get("gbif_url") or "").rsplit("/", 1)[-1] or None
        src = {"key": name, "route": "IPT archive on disk", "title": meta.get("title"), "publisher": meta.get("publisher"),
               "license": meta.get("license"), "license_url": meta.get("license_url"), "published": meta.get("published"),
               "source_url": meta.get("source_url"), "gbif_key": gbif_key, "archive": folder}
        if not gbif_key:
            src["key"] = name
        terms = [(f.index, f.name) for f in core.fields]
        self.lux.widen(COARSENED.get(name, BUFFER))
        stats, seen, first = Counter(), set(), self.next["occurrence"]
        media = next((f for f in files[1:] if f.row_type == "Multimedia"), None)
        has_media = media is not None and (root / media.location).stat().st_size > 400
        core_pk: dict[str, int] = {}
        id_index = core.id_index or 0
        for row in core.rows(root):
            stats["rows in the archive"] += 1
            rec = {term: row[i] for i, term in terms}
            rec["_id"] = row[id_index]
            number = self.add(rec, src, stats, seen, museum_vocab)
            if number and has_media:
                core_pk[row[id_index]] = number
            self.flush()
        if has_media:
            ix = {f.name: f.index for f in media.fields}
            col = lambda row, term: row[ix[term]] if term in ix else ""      # noqa: E731
            for row in media.rows(root):
                parent = core_pk.get(row[media.id_index or 0])
                if parent is None:
                    continue
                self.add_media(parent, col(row, "type"), col(row, "format"), col(row, "identifier"), col(row, "references"),
                               col(row, "title"), col(row, "creator"), col(row, "publisher"), col(row, "license"),
                               col(row, "rightsHolder"), stats)
        self.record_source(src, first, stats)
        print(f"{name}: {dict(stats)} in {time.time() - started:.0f}s", flush=True)

    # -- GBIF records from the cache -------------------------------------------
    def load_gbif(self, d: dict, only_left_out_by_tool: bool = False, records=None):
        """The records of one GBIF dataset: from its own cache folder, or given (batch cache)."""
        import gbif_to_dwca as g
        key = d["key"]
        source_key = key + (":completion" if only_left_out_by_tool else "")
        if self.db.execute("SELECT 1 FROM load_source WHERE key = ?", (source_key,)).fetchone():
            return True
        planned = d["count"]
        if records is None:
            cache = ROOT / "data/gbif_cache" / f"{key}_LU"
            plan_file = cache / "plan.json"
            if not plan_file.exists():
                return False
            plan = json.loads(plan_file.read_text())
            parts = plan["parts"]
            if plan.get("placeholder") or not parts:
                return False
            for part in parts:
                for offset in range(0, min(part["count"], g.WINDOW), g.PAGE):
                    if not g.page_path(cache, part, offset).exists():
                        return False
            records, planned = g.unique_records(cache, parts), plan["total"]
        src = {"key": source_key, "route": "GBIF occurrence search API", "title": d["title"], "publisher": d.get("publisher"),
               "license": g.licence_name(d.get("license") or ""), "license_url": d.get("license"),
               "published": date.today().isoformat(), "source_url": f"https://www.gbif.org/dataset/{key}", "gbif_key": key,
               "archive": None}
        stats, seen, first = Counter(), set(), self.next["occurrence"]
        stats["GBIF count when planned"] = planned
        for r in records:
            stats["fetched"] += 1
            if only_left_out_by_tool:
                lat, unc = r.get("decimalLatitude"), r.get("coordinateUncertaintyInMeters")
                left_out = (lat is None or r.get("decimalLongitude") is None or (unc is not None and unc > MAX_UNCERTAINTY)
                            or (r.get("occurrenceStatus") or "PRESENT").upper() == "ABSENT" or not r.get("scientificName"))
                if not left_out or (r.get("occurrenceStatus") or "PRESENT").upper() == "ABSENT":
                    continue
            licence_url = r.get("license") or d.get("license") or ""
            holder = r.get("rightsHolder") or r.get("recordedBy") or ""
            dynamic = f"License: {g.licence_name(licence_url)} <{licence_url}>" + (
                f"; Rights holder: {g.clean(holder)}" if holder else "")
            verification = g.clean(r.get("identificationVerificationStatus"))
            event_date, verbatim = g.event_parts(r)
            count = r.get("individualCount")
            species = r.get("species") or ""
            rec = {
                "_id": f"gbif:{r['key']}", "datasetID": key, "datasetName": d["title"],
                "basisOfRecord": r.get("basisOfRecord") or "", "dynamicProperties": dynamic,
                "occurrenceID": g.clean(r.get("occurrenceID") or r.get("references")
                                        or f"https://www.gbif.org/occurrence/{r['key']}"),
                "occurrenceStatus": r.get("occurrenceStatus") or "",
                "catalogNumber": g.clean(r.get("catalogNumber")), "recordNumber": g.clean(r.get("recordNumber")),
                "recordedBy": g.clean(r.get("recordedBy")),
                "recordedByID": " | ".join(g.clean(x.get("value")) for x in r.get("recordedByIDs") or []),
                "individualCount": str(count) if isinstance(count, int) and count > 0 else "",
                "organismQuantity": g.clean(r.get("organismQuantity")) if not (isinstance(count, int) and count > 0) else "",
                "organismQuantityType": g.clean(r.get("organismQuantityType")).capitalize()
                if not (isinstance(count, int) and count > 0) else "",
                "otherCatalogNumbers": f"GBIF:{r['key']}", "occurrenceRemarks": g.clean(r.get("occurrenceRemarks")),
                "preparations": g.clean(r.get("preparations")), "typeStatus": g.clean(r.get("typeStatus")),
                "eventDate": event_date, "verbatimEventDate": verbatim, "year": str(r.get("year") or ""),
                "habitat": "" if (r.get("habitat") or "").lower() == "unknown" else g.clean(r.get("habitat")),
                "samplingProtocol": "" if (r.get("samplingProtocol") or "").lower() == "unknown"
                else g.clean(r.get("samplingProtocol")),
                "locality": g.clean(r.get("locality") or r.get("verbatimLocality")),
                "verbatimLocality": g.clean(r.get("verbatimLocality") or r.get("locality")),
                "decimalLatitude": "" if r.get("decimalLatitude") is None else f"{r['decimalLatitude']:.6f}".rstrip("0").rstrip("."),
                "decimalLongitude": "" if r.get("decimalLongitude") is None else f"{r['decimalLongitude']:.6f}".rstrip("0").rstrip("."),
                "coordinateUncertaintyInMeters": "" if r.get("coordinateUncertaintyInMeters") is None
                else str(r["coordinateUncertaintyInMeters"]),
                "identifiedBy": g.clean(r.get("identifiedBy")),
                "identifiedByID": " | ".join(g.clean(x.get("value")) for x in r.get("identifiedByIDs") or []),
                "identificationRemarks": "; ".join(x for x in [f"Verification: {verification}" if verification else "",
                                                               g.clean(r.get("identificationRemarks"))] if x),
                "scientificName": g.clean(r.get("scientificName")), "kingdom": r.get("kingdom") or "",
                "phylum": g.clean(r.get("phylum")), "taxonRank": g.RANK.get(r.get("taxonRank") or "", r.get("taxonRank") or ""),
                "_species": species,
                "_binomial": f"{r['genericName']} {r['specificEpithet']}" if r.get("genericName") and r.get("specificEpithet") else "",
            }
            # the GBIF key makes the id unique even when a publisher repeats an occurrenceID
            if rec["occurrenceID"] in seen:
                rec["occurrenceID"] = f"{rec['occurrenceID']}#gbif:{r['key']}"
            number = self.add(rec, src, stats, seen, museum_vocab=False, trusted_country=True)
            if number:
                for row in g.media_rows(r, "", 1):
                    self.add_media(number, row[1], row[2], row[3], row[4], row[5], row[6], row[7], row[8], row[9], stats)
            self.flush()
        self.record_source(src, first, stats)
        return True


# --------------------------------------------------------------------------
def init():
    STAGE.parent.mkdir(parents=True, exist_ok=True)
    if STAGE.exists():
        sys.exit(f"{STAGE} exists; remove it to start again")
    source = sqlite3.connect(f"file:{LIVE}?mode=ro", uri=True)
    target = sqlite3.connect(STAGE)
    source.backup(target)
    source.close()
    db = target
    for extra in ("location_geo", "location_site", "geo_catalogue"):     # the geo annotation is rebuilt on the new file
        db.execute(f"DROP TABLE IF EXISTS {extra}")
    db.commit()
    # the seven sources already loaded: id ranges in the order dwca_load.py numbered them
    b = Builder()
    old = json.loads((LIVE.parent / "sources.json").read_text(encoding="utf-8"))
    start = 1
    for s in old:
        if s.get("role") != "records":
            continue
        last = start + s["records"] - 1
        gbif_key = (s.get("gbif_url") or "").rsplit("/", 1)[-1] or None
        key = Path(s["archive"]).parent.name if s["archive"].endswith("/archive") else Path(s["archive"]).name
        stats = Counter({"rows in the archive": s["records"]})
        if not s["archive"].startswith("data/gbif_"):
            # the Luxembourg rule, applied to what was loaded before (the archives have no country code)
            gone = [i for i, lat, lon in b.db.execute(
                "SELECT o.id, l.decimal_latitude, l.decimal_longitude FROM occurrence o JOIN location l ON l.id = o.location_id "
                "WHERE o.id BETWEEN ? AND ?", (start, last)) if not b.lux.inside(lat, lon)]
            b.db.executemany("DELETE FROM multimedia WHERE occurrence_id = ?", [(i,) for i in gone])
            b.db.executemany("DELETE FROM occurrence WHERE id = ?", [(i,) for i in gone])
            stats["left out: coordinates outside Luxembourg"] = len(gone)
        stats["loaded"] = b.db.execute("SELECT COUNT(*) FROM occurrence WHERE id BETWEEN ? AND ?", (start, last)).fetchone()[0]
        route = "GBIF occurrence search API" if s["archive"].startswith("data/gbif_") else "IPT archive on disk"
        b.db.execute("INSERT OR REPLACE INTO load_source VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                     (gbif_key if route.startswith("GBIF") else key, route, s["title"], s.get("publisher"), s.get("license"),
                      s.get("license_url"), s.get("published"), s.get("source_url"), gbif_key, s["archive"], start, last,
                      stats["loaded"], json.dumps(dict(stats))))
        print(key, dict(stats), flush=True)
        start = last + 1
    assert start - 1 == 926056, start
    b.db.commit()
    db = b.db
    for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type='index' AND tbl_name IN "
                              "('occurrence','multimedia','location') AND name NOT LIKE 'sqlite_%'").fetchall():
        db.execute(f"DROP INDEX {name}")                                # recreated by finalize; loading is faster without
    db.commit()


def stage1(only: list[str]):
    b = Builder()
    survey = json.loads((ROOT / "out/full/survey.json").read_text())
    occ = [a["dir"] for a in survey if a["rowType"] == "Occurrence" and a["dir"] not in ALREADY_LOADED]
    museum = MUSEUM_VOCAB_FIRST + sorted(d for d in occ if d.startswith("gbif_") and d != "gbif_paleontology")
    others = sorted(d for d in occ if d not in museum and d != "ornitholu") + ["ornitholu"]
    for name in museum + others:
        if only and name not in only:
            continue
        b.load_archive(f"data/ipt/{name}/archive", museum_vocab=name in museum)
    finish(b)


def stage2():
    b = Builder()
    datasets = json.loads((ROOT / "out/full/gbif_lu_datasets.json").read_text())["datasets"]
    survey = json.loads((ROOT / "out/full/survey.json").read_text())
    on_disk = {a["gbif"] for a in survey if a["rowType"] == "Occurrence"}
    import gbif_to_dwca as g
    batch_cache = ROOT / "data/gbif_cache/_batches_LU"
    batched: dict[str, list] = {}
    if (batch_cache / "batches.json").exists():
        for batch in json.loads((batch_cache / "batches.json").read_text())["batches"]:
            part = {**batch, "count": batch.get("api_count", -1)}
            if part["count"] < 0 or part["count"] > g.WINDOW or not all(
                    g.page_path(batch_cache, part, o).exists() for o in range(0, part["count"], g.PAGE)):
                continue
            seen_keys = set()
            for key in batch["keys"]:
                batched.setdefault(key, [])
            for r in g.read_part(batch_cache, part):
                if r["key"] not in seen_keys:
                    seen_keys.add(r["key"])
                    batched.setdefault(r["datasetKey"], []).append(r)
    missing = []
    for d in datasets:
        if d["key"] in on_disk:
            continue
        if d["key"] in FETCHED_EARLIER:
            ok = b.load_gbif(d, only_left_out_by_tool=True)
        else:
            ok = b.load_gbif(d) or (d["key"] in batched and b.load_gbif(d, records=batched[d["key"]]))
        if not ok:
            missing.append((d["key"], d["title"], d["count"]))
    finish(b)
    print(f"{len(missing)} datasets not complete in the cache: {sum(m[2] for m in missing)} records", flush=True)
    for m in missing[:40]:
        print("  ", m, flush=True)
    (ROOT / "out/full/stage2_missing.json").write_text(json.dumps(missing, indent=1))


def finish(b: Builder):
    """New status labels and the taxon-status links seen in the records."""
    b.flush(force=True)
    for taxon_id, label in b.status_links:
        if label not in b.status_ids:
            b.status_ids[label] = b.next["conservationstatus"]
            b.next["conservationstatus"] += 1
            b.db.execute("INSERT INTO conservationstatus (id, label, scheme, category) VALUES (?,?,?,?)",
                         (b.status_ids[label], label, classify_status(label), iucn_category(label)))
            print("new status label:", label, classify_status(label), iucn_category(label), flush=True)
    b.db.executemany("INSERT OR IGNORE INTO taxon_conservationstatus (conservation_statuses, taxa) VALUES (?,?)",
                     [(b.status_ids[label], taxon_id) for taxon_id, label in b.status_links])
    b.db.commit()
    print("unmapped enumeration values:", dict(b.unmapped.most_common(40)), flush=True)
    prior = json.loads(REPORT.read_text()) if REPORT.exists() else {}
    for k, v in b.unmapped.items():
        prior[k] = prior.get(k, 0) + v
    REPORT.write_text(json.dumps(prior, indent=1, ensure_ascii=False))


def finalize(analyze: bool = False):
    db = sqlite3.connect(STAGE)
    # the two checklists, on every taxon (new ones included)
    tag = next(e for e in MAPPING["classes"] if e["role"] == "tags")
    names: dict[str, list] = {}
    for taxon_id, name in db.execute("SELECT id, scientific_name FROM taxon"):
        names.setdefault(canonical_name(name or ""), []).append(taxon_id)
    status_ids = {label: i for i, label in db.execute("SELECT id, label FROM conservationstatus")}
    checklist_report = []
    for checklist in tag["checklists"]:
        listed = checklist_entries(checklist["archive"], checklist.get("category_term"))
        matched = 0
        for name, category in listed.items():
            label = checklist_label(checklist, category)
            for taxon_id in names.get(name, []):
                if label not in status_ids:
                    status_ids[label] = max(status_ids.values()) + 1
                    info = tag["labels"][label]
                    db.execute("INSERT INTO conservationstatus (id, label, scheme, category) VALUES (?,?,?,?)",
                               (status_ids[label], label, info["scheme"], info["category"]))
                db.execute("INSERT OR IGNORE INTO taxon_conservationstatus (conservation_statuses, taxa) VALUES (?,?)",
                           (status_ids[label], taxon_id))
                matched += 1
        checklist_report.append({**archive_meta(ROOT / checklist["archive"]), "archive": checklist["archive"],
                                 "role": "checklist", "format": "Darwin Core Archive", "status": checklist["label"],
                                 "names": len(listed), "matched_taxa": matched})
        print("checklist", checklist["label"], "names", len(listed), "matched taxa", matched, flush=True)
    db.commit()
    # Records without a scientific name (GBIF matched none): the app's code expects every occurrence to have a taxon,
    # so they share one placeholder taxon instead of NULL.
    if db.execute("SELECT 1 FROM occurrence WHERE taxon_id IS NULL LIMIT 1").fetchone():
        row = db.execute("SELECT id FROM taxon WHERE scientific_name = ?", (UNIDENTIFIED,)).fetchone()
        placeholder = row[0] if row else db.execute("SELECT MAX(id) + 1 FROM taxon").fetchone()[0]
        if not row:
            db.execute("INSERT INTO taxon (id, scientific_name) VALUES (?, ?)", (placeholder, UNIDENTIFIED))
        moved = db.execute("UPDATE occurrence SET taxon_id = ? WHERE taxon_id IS NULL", (placeholder,)).rowcount
        print(f"{moved} records without a name attached to the taxon '{UNIDENTIFIED}'", flush=True)
        db.commit()
    for statement in (
            "CREATE INDEX IF NOT EXISTS ix_occurrence_taxon_id ON occurrence (taxon_id)",
            "CREATE INDEX IF NOT EXISTS ix_occurrence_event_id ON occurrence (event_id)",
            "CREATE INDEX IF NOT EXISTS ix_occurrence_dataset_id ON occurrence (dataset_id)",
            "CREATE INDEX IF NOT EXISTS ix_occurrence_location_id ON occurrence (location_id)",
            # the explorer's whole-table aggregations read only these four columns: they scan this index, not the wide rows
            "CREATE INDEX IF NOT EXISTS ix_occurrence_cover ON occurrence (event_id, location_id, taxon_id, dataset_id)",
            "CREATE INDEX IF NOT EXISTS ix_multimedia_occurrence_id ON multimedia (occurrence_id)",
            "CREATE INDEX IF NOT EXISTS ix_location_coordinates ON location (decimal_latitude, decimal_longitude)",
            "CREATE INDEX IF NOT EXISTS ix_taxon_conservationstatus_taxa ON taxon_conservationstatus (taxa)",
            "CREATE INDEX IF NOT EXISTS ix_taxon_conservationstatus_conservation_statuses "
            "ON taxon_conservationstatus (conservation_statuses)"):
        started = time.time()
        db.execute(statement)
        print(f"{statement.split(' ON ')[0][28:]}: {time.time() - started:.0f}s", flush=True)
    db.commit()
    db.close()
    sys.path.insert(0, str(ROOT / "app"))
    import fill_summaries
    started = time.time()
    fill_summaries.fill(str(STAGE_DIR))
    print(f"summaries: {time.time() - started:.0f}s", flush=True)
    db = sqlite3.connect(STAGE)
    # Measured on the 5 million record database (December 2026): with ANALYZE statistics SQLite drives the unfiltered
    # summary and grid queries from taxon instead of scanning occurrence: 6.4 s and 8.2 s instead of 1.2 s and 3.2 s.
    # So no statistics by default (--analyze to try again).
    if analyze:
        db.execute("ANALYZE")
    elif db.execute("SELECT 1 FROM sqlite_master WHERE name = 'sqlite_stat1'").fetchone():
        db.execute("DELETE FROM sqlite_stat1")
    db.commit()
    write_sources(db, checklist_report)
    started = time.time()
    db.execute("VACUUM")            # rows and indexes in order on disk: the whole-table scans read sequentially
    print(f"vacuum: {time.time() - started:.0f}s", flush=True)
    print("occurrences:", db.execute("SELECT COUNT(*) FROM occurrence").fetchone()[0], flush=True)


def write_sources(db, checklist_report=None):
    """sources.json next to the staged database: one entry per source, small GBIF datasets grouped."""
    for key, archive in db.execute("SELECT key, archive FROM load_source WHERE archive IS NOT NULL").fetchall():
        meta = archive_meta(ROOT / archive)
        db.execute("UPDATE load_source SET title = ?, publisher = ?, license = ?, license_url = ? WHERE key = ?",
                   (meta.get("title"), meta.get("publisher"), meta.get("license"), meta.get("license_url"), key))
    db.commit()
    datasets = {d["key"]: d for d in json.loads((ROOT / "out/full/gbif_lu_datasets.json").read_text())["datasets"]}
    rows = db.execute("SELECT key, route, title, publisher, license, license_url, published, source_url, gbif_key, archive, "
                      "first_id, last_id, stats FROM load_source ORDER BY first_id").fetchall()
    entries, small = {}, []
    for key, route, title, publisher, lic, lic_url, published, source_url, gbif_key, archive, first, last, stats in rows:
        records = db.execute("SELECT COUNT(*) FROM occurrence WHERE id BETWEEN ? AND ?", (first, last)).fetchone()[0]
        base = key.split(":")[0]
        if key.endswith(":completion") and base in entries:
            entries[base]["records"] += records
            entries[base]["records_without_location"] = records
            continue
        entry = {"title": title, "publisher": publisher, "license": lic, "license_url": lic_url, "published": published,
                 "source_url": source_url, "gbif_url": f"https://www.gbif.org/dataset/{gbif_key}" if gbif_key else None,
                 "archive": archive, "role": "records",
                 "format": "Darwin Core Archive" if archive else "GBIF occurrence search API", "records": records,
                 "gbif_records_lu": datasets.get(gbif_key, {}).get("count") if gbif_key else None}
        if route.startswith("GBIF") and not archive and records < 5000:
            small.append(entry)
        else:
            entries[key] = entry
    out = sorted(entries.values(), key=lambda e: -e["records"])
    if small:
        licences = Counter()
        for e in small:
            licences[e["license"] or "unknown"] += e["records"]
        out.append({"title": f"Other GBIF datasets for Luxembourg ({len(small)} datasets)",
                    "publisher": f"{len({e['publisher'] for e in small})} publishers",
                    "license": "Mixed: " + ", ".join(k for k, _ in licences.most_common()) + " (per record)",
                    "license_detail": {k: v for k, v in licences.most_common()},
                    "license_url": "https://www.gbif.org/terms/data-user", "published": date.today().isoformat(),
                    "source_url": "https://www.gbif.org/occurrence/search?country=LU",
                    "gbif_url": "https://www.gbif.org/occurrence/search?country=LU", "archive": None, "role": "records",
                    "format": "GBIF occurrence search API", "records": sum(e["records"] for e in small),
                    "datasets": len(small), "gbif_records_lu": sum(e["gbif_records_lu"] or 0 for e in small),
                    "largest": [{"title": e["title"], "publisher": e["publisher"], "license": e["license"],
                                 "gbif_url": e["gbif_url"], "records": e["records"]}
                                for e in sorted(small, key=lambda e: -e["records"])[:25]]})
    if checklist_report is None:
        old = json.loads((LIVE.parent / "sources.json").read_text(encoding="utf-8"))
        checklist_report = [s for s in old if s.get("role") == "checklist"]
    (STAGE.parent / "sources.json").write_text(json.dumps(out + checklist_report, indent=2, ensure_ascii=False),
                                               encoding="utf-8")
    print(f"sources.json: {len(out)} record sources, {len(checklist_report)} checklists", flush=True)


if __name__ == "__main__":
    command = sys.argv[1]
    if command == "init":
        init()
    elif command == "stage1":
        stage1(sys.argv[2:])
    elif command == "stage2":
        stage2()
    elif command == "finalize":
        finalize(analyze="--analyze" in sys.argv)
