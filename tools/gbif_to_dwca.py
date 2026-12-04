"""Fetch the occurrences of one GBIF dataset for one country and write them as a
Darwin Core Archive folder with exactly the files and columns of the museum's
archive (``data/obs``), so ``dwca_to_buml.py`` and ``dwca_load.py`` take it unchanged.

Only GBIF's public occurrence search API is used (no account). The API returns at
most 300 records per page and refuses offsets beyond 100,000 per query, so the
queries are partitioned by year (then month, then kingdom when a part is still too
large). Raw pages are cached gzipped under ``--cache`` so a re-run resumes.

Usage (from the repository root)::

    .venv/bin/python tools/gbif_to_dwca.py 50c9509d-22c7-4a22-a47d-8c48425ef4a7 --out data/gbif_inaturalist

Rules (counted in ``fetch_report.json`` next to the archive):

* Records without coordinates are left out (the app is map-based), and so are records
  GBIF could not match to any name (no scientificName: there is no taxon to attach them to).
* Records whose ``coordinateUncertaintyInMeters`` exceeds ``--max-uncertainty``
  (default 5,000 m) are left out: iNaturalist obscures sensitive species and
  observer-hidden locations to a ~0.2 degree cell (uncertainty ~ 20-30 km); placed
  in a 2 km square of the app's maps they would show a species where it was not seen.
* Dates: ``eventDate`` is written in the museum's form (``2011-5-17``, no time) only
  when GBIF gives year, month and day. Otherwise ``eventDate`` stays empty (the
  importer keeps the column a DATE; the app's year charts skip NULL dates) and
  ``verbatimEventDate`` keeps what GBIF knows (``2019-05``, ``2019``, or a range).
* Taxa: each record is matched to the museum's taxon with the same genus and
  species (canonical name of GBIF's matched name, then GBIF's accepted species),
  preferring the museum's species-rank row and a row of the same kingdom; that
  row's exact scientificName, kingdom, phylum and taxonRank are written, so the
  loader merges the records into the museum's taxon (and its conservation
  statuses). Records identified above species are matched to a museum row with the
  same uninomial and rank. Otherwise GBIF's name, kingdom, phylum and rank (in the
  museum's vocabulary) are written.
* Licence and rights holder of each record go into ``dynamicProperties`` as
  ``License: CC BY-NC 4.0 <url>; Rights holder: <name>`` (the conservation-status
  tag the importer parses is never written, so the two cannot clash).
* Photos: at most ``--photos`` StillImage per record with a Creative Commons licence,
  in the museum's 9 multimedia columns, credited (creator, licence, rights holder).
  iNaturalist "original" image URLs are rewritten to the "medium" size.
"""
from __future__ import annotations

import argparse
import concurrent.futures as futures
import gzip
import hashlib
import json
import re
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from dwca_to_buml import canonical_name, read_descriptor  # noqa: E402

API = "https://api.gbif.org/v1"
USER_AGENT = "lux-species-explorer/1.0 (python-urllib; GBIF occurrence search)"
PAGE = 300
# The API documents a limit of 100,000 for offset + limit, but in practice (December 2026) every
# page beyond offset 10,000 stalls for ~40 s and fails. Queries are therefore split until each one
# reaches at most WINDOW records, so the offset never exceeds 9,600.
WINDOW = 9_900
TIMEOUT = 60               # seconds per request (socket timeout)
MAX_BACKOFF = 60           # seconds between retries, at most
MUSEUM_ARCHIVES = ["data/obs", "data/random", "data/ipt/gbif_fish_atlas_age/archive",
                   "data/ipt/gbif_water_directive_age/archive"]
TEMPLATE = ROOT / "data" / "obs"          # meta.xml of the museum's archive, copied as is

# GBIF vocabularies -> the museum's
BASIS = {"HUMAN_OBSERVATION": "HumanObservation", "PRESERVED_SPECIMEN": "PreservedSpecimen",
         "MACHINE_OBSERVATION": "MachineObservation", "MATERIAL_SAMPLE": "MaterialSample",
         "LIVING_SPECIMEN": "LivingSpecimen", "FOSSIL_SPECIMEN": "FossilSpecimen",
         "OBSERVATION": "Observation", "OCCURRENCE": "Occurrence", "MATERIAL_CITATION": "MaterialCitation"}
RANK = {"SPECIES": "Species", "SUBSPECIES": "Sub species", "VARIETY": "Variety", "FORM": "Form",
        "GENUS": "Genus", "SUBGENUS": "Sub Genus", "FAMILY": "Family", "SUBFAMILY": "subfamily",
        "ORDER": "Order", "SUBORDER": "Sub Order", "CLASS": "class", "SUBCLASS": "subclass",
        "PHYLUM": "phylum", "SECTION": "Section (Plants)"}
HIGHER = {"Genus", "Sub Genus", "Family", "subfamily", "Order", "Sub Order", "class", "subclass", "phylum"}


# --------------------------------------------------------------------------
# HTTP
# --------------------------------------------------------------------------
def get_json(url: str, tries: int = 6) -> dict:
    """GET a JSON document; retries 429, 5xx and network errors with capped, logged backoff."""
    delay = 2.0
    for attempt in range(1, tries + 1):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            if error.code not in (429, 500, 502, 503, 504) or attempt == tries:
                raise
            reason = f"HTTP {error.code}"
            wait = min(float(error.headers.get("Retry-After") or delay), MAX_BACKOFF)
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError, json.JSONDecodeError) as error:
            if attempt == tries:
                raise
            reason, wait = type(error).__name__, delay
        print(f"  retry {attempt}/{tries - 1} in {wait:.0f}s ({reason}): {url[len(API):][:140]}", flush=True)
        time.sleep(wait)
        delay = min(delay * 2, MAX_BACKOFF)
    raise RuntimeError("unreachable")


def search_url(params: dict) -> str:
    return f"{API}/occurrence/search?" + urllib.parse.urlencode(params, doseq=True)


# --------------------------------------------------------------------------
# Partitions: each query must reach at most WINDOW records
# --------------------------------------------------------------------------
def facet(base: dict, field: str) -> dict[str, int]:
    data = get_json(search_url({**base, "limit": 0, "facet": field, "facetLimit": 1000}))
    return {c["name"]: c["count"] for f in data["facets"] for c in f["counts"]}


def plan(dataset: str, country: str) -> tuple[int, list[dict]]:
    base = {"datasetKey": dataset, "country": country}
    total = get_json(search_url({**base, "limit": 0}))["count"]
    if total <= WINDOW:
        return total, [{"label": "all", "params": base, "count": total}]
    parts = []
    years = facet(base, "year")
    if sum(years.values()) < total:
        print(f"  warning: {total - sum(years.values())} records have no year and cannot be reached by year queries")
    for year, n in sorted(years.items()):
        by_year = {**base, "year": year}
        if n <= WINDOW:
            parts.append({"label": f"y{year}", "params": by_year, "count": n})
            continue
        months = facet(by_year, "month")
        if sum(months.values()) < n:
            print(f"  warning: {n - sum(months.values())} records of {year} have no month and cannot be reached")
        for month, m in sorted(months.items(), key=lambda x: int(x[0])):
            by_month = {**by_year, "month": month}
            if m <= WINDOW:
                parts.append({"label": f"y{year}m{month}", "params": by_month, "count": m})
                continue
            for kingdom, k in sorted(facet(by_month, "kingdomKey").items()):
                if k > WINDOW:
                    print(f"  warning: {year}-{month} kingdom {kingdom} has {k} records, only {WINDOW} reachable")
                parts.append({"label": f"y{year}m{month}k{kingdom}", "params": {**by_month, "kingdomKey": kingdom},
                              "count": k})
    return total, parts


def page_path(cache: Path, part: dict, offset: int) -> Path:
    return cache / part["label"] / f"{offset:06d}.json.gz"


def fetch_page(cache: Path, part: dict, offset: int) -> int:
    path = page_path(cache, part, offset)
    if path.exists():
        return 0
    data = get_json(search_url({**part["params"], "limit": PAGE, "offset": offset}))
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8") as handle:
        json.dump(data, handle)
    tmp.replace(path)
    return 1


def fetch(cache: Path, parts: list[dict], workers: int) -> list[str]:
    """Fetch the pages not yet cached; returns the pages that failed (a failure never stops the others)."""
    jobs = [(part, offset) for part in parts for offset in range(0, min(part["count"], WINDOW), PAGE)]
    todo = [(p, o) for p, o in jobs if not page_path(cache, p, o).exists()]
    print(f"  {len(jobs)} pages, {len(jobs) - len(todo)} cached, {len(todo)} to fetch", flush=True)
    done, started, failed = 0, time.time(), []
    with futures.ThreadPoolExecutor(max_workers=workers) as pool:
        submitted = {pool.submit(fetch_page, cache, p, o): (p["label"], o) for p, o in todo}
        for result in futures.as_completed(submitted):
            try:
                result.result()
            except Exception as error:      # noqa: BLE001 - reported, and the page is fetched on a re-run
                failed.append(f"{submitted[result][0]} offset {submitted[result][1]}: {error}")
                print(f"  FAILED {failed[-1]}", flush=True)
            done += 1
            if done % 25 == 0 or done == len(todo):
                rate = done / max(time.time() - started, 1e-6)
                print(f"  fetched {done}/{len(todo)} pages ({rate:.1f}/s, ~{(len(todo) - done) / rate / 60:.1f} min left)",
                      flush=True)
    return failed


def read_part(cache: Path, part: dict):
    """The records of one query, page by page (never all in memory)."""
    for offset in range(0, min(part["count"], WINDOW), PAGE):
        with gzip.open(page_path(cache, part, offset), "rt", encoding="utf-8") as handle:
            yield from json.load(handle)["results"]


def unique_records(cache: Path, parts: list[dict]):
    """All records of all queries, each GBIF key once."""
    seen: set = set()
    for part in parts:
        for record in read_part(cache, part):
            if record["key"] not in seen:
                seen.add(record["key"])
                yield record


# --------------------------------------------------------------------------
# The museum's taxa
# --------------------------------------------------------------------------
class MuseumTaxa:
    """The museum's taxon tuples (scientificName, kingdom, phylum, taxonRank), by name."""

    def __init__(self, archives: list[str]):
        self.by_binomial: dict[str, Counter] = defaultdict(Counter)
        self.by_uninomial: dict[tuple, Counter] = defaultdict(Counter)
        for archive in archives:
            root = ROOT / archive
            core = read_descriptor(root)[0]
            index = {f.name: f.index for f in core.fields}
            columns = [index[t] for t in ("scientificName", "kingdom", "phylum", "taxonRank")]
            for row in core.rows(root):
                taxon = tuple(row[i].strip() for i in columns)
                if not taxon[0]:
                    continue
                name = canonical_name(taxon[0])
                if name:
                    self.by_binomial[name][taxon] += 1
                else:
                    self.by_uninomial[(taxon[0].split()[0].lower(), taxon[3])][taxon] += 1

    @staticmethod
    def _best(candidates: Counter, kingdom: str):
        if not candidates:
            return None
        same = [t for t in candidates if not t[1] or not kingdom or t[1] == kingdom]
        if not same:
            return None                      # homonym in another kingdom
        return max(same, key=lambda t: (t[3] == "Species", t[1] == kingdom, candidates[t]))

    def match(self, record: dict, rank: str):
        kingdom = record.get("kingdom") or ""
        names = [canonical_name(record.get("scientificName") or ""), (record.get("species") or "").lower() or None]
        if record.get("genericName") and record.get("specificEpithet"):
            names.append(f"{record['genericName']} {record['specificEpithet']}".lower())
        for name in names:
            if name:
                found = self._best(self.by_binomial.get(name, Counter()), kingdom)
                if found:
                    return found, "species"
        if rank in HIGHER and record.get("scientificName"):
            uninomial = record["scientificName"].split()[0].lower()
            found = self._best(self.by_uninomial.get((uninomial, rank), Counter()), kingdom)
            if found:
                return found, "higher"
        return None, None


# --------------------------------------------------------------------------
# One GBIF record -> one row of the museum's columns
# --------------------------------------------------------------------------
def clean(value) -> str:
    if value is None:
        return ""
    text = str(value)
    return re.sub(r"[\t\r\n\x0b\x0c\x1c-\x1e\x85  ]+", " ", text).strip()


def licence_name(url: str) -> str:
    url = (url or "").lower()
    if "publicdomain/zero" in url or url in ("cc0_1_0", "cc0"):
        return "CC0 1.0"
    match = re.search(r"licenses/([a-z-]+)/(\d\.\d)", url)
    if match:
        return f"CC {match.group(1).upper()} {match.group(2)}"
    return url or ""


def event_parts(record: dict) -> tuple[str, str]:
    """(eventDate in the museum's form or "", verbatimEventDate without time)."""
    year, month, day = record.get("year"), record.get("month"), record.get("day")
    verbatim = "/".join(part.split("T")[0] for part in str(record.get("eventDate") or "").split("/") if part)
    if year and month and day:
        try:
            date(int(year), int(month), int(day))
            return f"{int(year)}-{int(month)}-{int(day)}", verbatim or f"{int(year)}-{int(month)}-{int(day)}"
        except ValueError:
            pass
    if not verbatim and year:
        verbatim = f"{int(year)}-{int(month):02d}" if month else f"{int(year)}"
    return "", verbatim


def media_rows(record: dict, core_id: str, limit: int) -> list[list[str]]:
    rows = []
    for item in record.get("media") or []:
        if len(rows) >= limit:
            break
        url, licence = item.get("identifier") or "", item.get("license") or ""
        if item.get("type") != "StillImage" or not url.startswith("http") or "creativecommons.org" not in licence:
            continue
        if "inaturalist-open-data" in url or "static.inaturalist.org" in url:
            url = re.sub(r"/original\.(\w+)$", r"/medium.\1", url)
        rows.append([core_id, "StillImage", clean(item.get("format") or "image/jpeg"), clean(url),
                     clean(item.get("references") or record.get("occurrenceID") or url),
                     clean(item.get("title") or f"{record.get('species') or record.get('scientificName')} "
                                                 f"({record.get('institutionCode') or 'GBIF'})"),
                     clean(item.get("creator") or item.get("rightsHolder")), clean(item.get("publisher")),
                     clean(licence), clean(item.get("rightsHolder") or item.get("creator"))])
    return rows


def convert(dataset: dict, records: list[dict], taxa: MuseumTaxa, out: Path, report: dict,
            max_uncertainty: float, photos: int) -> None:
    fields = read_descriptor(TEMPLATE)[0].fields
    assert [f.index for f in fields] == list(range(1, len(fields) + 1)), "template columns must be 1..n"
    header = ["id"] + [f.name for f in fields]
    stats, matched_taxa, new_taxa = Counter(), set(), set()
    licences, years_without_day = Counter(), Counter()
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "occurrence.txt", "w", encoding="utf-8", newline="\n") as occ, \
            open(out / "multimedia.txt", "w", encoding="utf-8", newline="\n") as mm:
        occ.write("\t".join(header) + "\n")
        mm.write("\t".join(["id", "type", "format", "identifier", "references", "title", "creator", "publisher",
                            "license", "rightsHolder"]) + "\n")
        for r in records:
            lat, lon = r.get("decimalLatitude"), r.get("decimalLongitude")
            if lat is None or lon is None:
                stats["left out: no coordinates"] += 1
                continue
            uncertainty = r.get("coordinateUncertaintyInMeters")
            if uncertainty is not None and uncertainty > max_uncertainty:
                stats[f"left out: coordinate uncertainty > {max_uncertainty:g} m (obscured or imprecise)"] += 1
                if r.get("informationWithheld"):
                    stats["  of which with informationWithheld"] += 1
                continue
            if (r.get("occurrenceStatus") or "PRESENT").upper() == "ABSENT":
                stats["left out: occurrenceStatus ABSENT"] += 1
                continue
            if not r.get("scientificName"):
                stats["left out: no taxon (GBIF matched no name)"] += 1
                continue
            stats["written"] += 1
            core_id = f"gbif:{r['key']}"
            event_date, verbatim_date = event_parts(r)
            if not event_date:
                stats["written without a full date (eventDate empty)"] += 1
                years_without_day[str(r.get("year") or "none")] += 1

            rank = RANK.get(r.get("taxonRank") or "", (r.get("taxonRank") or "").capitalize())
            taxon, how = taxa.match(r, rank)
            if taxon:
                stats[f"taxon merged with a museum taxon ({how})"] += 1
                matched_taxa.add(taxon)
            else:
                kingdom = r.get("kingdom") or ""
                taxon = (clean(r.get("scientificName")), "" if kingdom == "incertae sedis" else kingdom,
                         clean(r.get("phylum")), rank)
                stats["taxon new (not in the museum's data)"] += 1
                new_taxa.add(taxon)

            count = r.get("individualCount")
            quantity, quantity_type = "", ""
            if isinstance(count, int) and count > 0:
                quantity, quantity_type = str(count), "Individuals"
                stats["with an individual count"] += 1
            elif r.get("organismQuantity"):
                quantity = clean(r.get("organismQuantity"))
                quantity_type = clean(r.get("organismQuantityType")).capitalize()
                stats["with another organism quantity"] += 1

            licence_url = r.get("license") or dataset.get("license") or ""
            licence = licence_name(licence_url)
            licences[licence] += 1
            holder = r.get("rightsHolder") or r.get("recordedBy") or ""
            dynamic = f"License: {licence} <{licence_url}>" + (f"; Rights holder: {clean(holder)}" if holder else "")

            habitat = "" if (r.get("habitat") or "").lower() == "unknown" else clean(r.get("habitat"))
            protocol = "" if (r.get("samplingProtocol") or "").lower() == "unknown" else clean(r.get("samplingProtocol"))
            recorded_by = clean(r.get("recordedBy"))
            # one event per source dataset, day (or verbatim date), observer, habitat and protocol
            event_id = "gbif-" + hashlib.sha1("|".join(
                [dataset["key"], event_date or verbatim_date, recorded_by, habitat, protocol]).encode()).hexdigest()[:16]
            locality = clean(r.get("locality") or r.get("verbatimLocality"))
            verification = clean(r.get("identificationVerificationStatus"))
            remarks = "; ".join(x for x in [f"Verification: {verification}" if verification else "",
                                            clean(r.get("identificationRemarks"))] if x)
            values = {
                "collectionID": "", "datasetID": dataset["key"], "datasetName": dataset["title"],
                "basisOfRecord": BASIS.get(r.get("basisOfRecord") or "", clean(r.get("basisOfRecord"))),
                "dynamicProperties": dynamic,
                "occurrenceID": clean(r.get("occurrenceID") or r.get("references")
                                      or f"https://www.gbif.org/occurrence/{r['key']}"),
                "catalogNumber": clean(r.get("catalogNumber")), "recordNumber": clean(r.get("recordNumber")),
                "recordedBy": recorded_by, "recordedByID": " | ".join(clean(x.get("value")) for x in r.get("recordedByIDs") or []),
                "organismQuantity": quantity, "organismQuantityType": quantity_type,
                "otherCatalogNumbers": f"GBIF:{r['key']}", "occurrenceRemarks": clean(r.get("occurrenceRemarks")),
                "preparations": "", "associatedSequences": "", "materialSampleID": "",
                "eventID": event_id, "parentEventID": "", "eventDate": event_date, "verbatimEventDate": verbatim_date,
                "habitat": habitat, "samplingProtocol": protocol, "eventRemarks": "",
                "locality": locality, "verbatimLocality": clean(r.get("verbatimLocality") or r.get("locality")),
                "decimalLatitude": f"{lat:.6f}".rstrip("0").rstrip("."),
                "decimalLongitude": f"{lon:.6f}".rstrip("0").rstrip("."),
                "geodeticDatum": "WGS84", "verbatimCoordinates": "", "verbatimCoordinateSystem": "",
                "identificationQualifier": "", "typeStatus": "",
                "identifiedBy": clean(r.get("identifiedBy")),
                "identifiedByID": " | ".join(clean(x.get("value")) for x in r.get("identifiedByIDs") or []),
                "identificationRemarks": remarks,
                "scientificName": taxon[0], "kingdom": taxon[1], "phylum": taxon[2], "taxonRank": taxon[3],
            }
            occ.write("\t".join([core_id] + [clean(values[name]) for name in header[1:]]) + "\n")
            for row in media_rows(r, core_id, photos):
                mm.write("\t".join(row) + "\n")
                stats["photos written"] += 1
            if r.get("media"):
                stats["records with media at GBIF"] += 1

    report["rows"] = dict(stats)
    report["taxa"] = {"museum taxa the records merged into": len(matched_taxa), "new taxa": len(new_taxa)}
    report["licences"] = dict(licences)
    report["records without a full date, by year"] = dict(years_without_day)


# --------------------------------------------------------------------------
# meta.xml and eml.xml
# --------------------------------------------------------------------------
def write_metadata(dataset: dict, organization: str, out: Path, licences: dict, country: str) -> None:
    shutil.copyfile(TEMPLATE / "meta.xml", out / "meta.xml")
    names = ", ".join(sorted(licences)) or licence_name(dataset.get("license", ""))
    rights = f"Mixed: {names} (per record)" if len(licences) > 1 else f"{names} (every record)"
    key = dataset["key"]

    def esc(text: str) -> str:
        return (text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    citation = (dataset.get("citation") or {}).get("text") or ""
    today = date.today().isoformat()
    (out / "eml.xml").write_text(f"""<eml:eml xmlns:eml="https://eml.ecoinformatics.org/eml-2.2.0" packageId="{key}" system="http://gbif.org" scope="system" xml:lang="eng">
  <dataset>
    <alternateIdentifier>{key}</alternateIdentifier>
    <alternateIdentifier>https://www.gbif.org/dataset/{key}</alternateIdentifier>
    <title xml:lang="eng">{esc(dataset["title"])}</title>
    <creator>
      <organizationName>{esc(organization)}</organizationName>
    </creator>
    <pubDate>{today}</pubDate>
    <language>eng</language>
    <abstract>
      <para>Occurrence records of this GBIF dataset with country {country} and coordinates, fetched from the GBIF occurrence search API (https://api.gbif.org/v1/occurrence/search) on {today} by tools/gbif_to_dwca.py and written in the columns of the museum's archive. Licence and rights holder of each record are kept in dynamicProperties; photos keep their own licence and creator.</para>
      <para>Cite as: {esc(citation)} GBIF occurrence search, datasetKey={key}, country={country}, accessed {today}.</para>
    </abstract>
    <intellectualRights>
      <para>Licence set per record: <ulink url="{esc(dataset.get("license", ""))}"><citetitle>{esc(rights)}</citetitle></ulink>. Records under CC BY and CC BY-NC require credit to the rights holder; CC BY-NC records may not be used commercially.</para>
    </intellectualRights>
  </dataset>
</eml:eml>
""", encoding="utf-8")


# --------------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("dataset", help="GBIF dataset key")
    parser.add_argument("--country", default="LU")
    parser.add_argument("--out", required=True, help="archive folder to write (e.g. data/gbif_inaturalist)")
    parser.add_argument("--cache", default="data/gbif_cache", help="raw pages (gzipped JSON), outside git")
    parser.add_argument("--museum", nargs="*", default=MUSEUM_ARCHIVES, help="museum archives whose taxa to merge into")
    parser.add_argument("--max-uncertainty", type=float, default=5000.0, help="metres; larger ones are left out")
    parser.add_argument("--photos", type=int, default=1, help="photos per record (default 1)")
    parser.add_argument("--workers", type=int, default=3, help="concurrent requests (at most 3)")
    parser.add_argument("--fetch-only", action="store_true")
    args = parser.parse_args()
    workers = max(1, min(args.workers, 3))

    dataset = get_json(f"{API}/dataset/{args.dataset}")
    organization = get_json(f"{API}/organization/{dataset['publishingOrganizationKey']}").get("title", "")
    print(f"{dataset['title']} ({organization}), country {args.country}", flush=True)
    cache = ROOT / args.cache / f"{args.dataset}_{args.country}"
    cache.mkdir(parents=True, exist_ok=True)
    plan_file = cache / "plan.json"
    saved = json.loads(plan_file.read_text()) if plan_file.exists() else {}
    if saved.get("window") == WINDOW:
        total, parts = saved["total"], saved["parts"]
    else:                                   # no plan yet, or one made with another window
        for old in saved.get("parts", []):
            shutil.rmtree(cache / old["label"], ignore_errors=True)
        total, parts = plan(args.dataset, args.country)
        plan_file.write_text(json.dumps({"total": total, "window": WINDOW, "parts": parts,
                                         "planned": date.today().isoformat()}, indent=1))
    print(f"  GBIF count {total} in {len(parts)} queries (largest {max(p['count'] for p in parts)})", flush=True)

    report = {"dataset": args.dataset, "title": dataset["title"], "publisher": organization, "country": args.country,
              "gbif_count": total, "queries": len(parts), "fetched": date.today().isoformat()}
    for attempt in range(2):
        failed = fetch(cache, parts, workers)
        if failed:
            sys.exit(f"{len(failed)} pages failed; run the same command again to fetch them (the rest is cached)")
        seen, short = set(), []
        for part in parts:
            unique = {r["key"] for r in read_part(cache, part)}
            if len(unique) < min(part["count"], WINDOW):
                short.append((part, len(unique)))
            seen |= unique
        if not short or attempt == 1:
            break
        print(f"  {len(short)} queries returned fewer unique records than counted (data changed while paging); refetching")
        for part, _ in short:
            shutil.rmtree(cache / part["label"], ignore_errors=True)
    report["fetched_unique"] = len(seen)
    report["shortfall"] = total - len(seen)
    report["short_queries"] = [{"query": p["label"], "counted": p["count"], "got": n} for p, n in short]
    print(f"  fetched {len(seen)} unique records of {total}", flush=True)
    del seen
    if args.fetch_only:
        return

    taxa = MuseumTaxa(args.museum)
    out = ROOT / args.out
    convert(dataset, unique_records(cache, parts), taxa, out, report, args.max_uncertainty, args.photos)
    write_metadata(dataset, organization, out, report["licences"], args.country)
    (out / "fetch_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
