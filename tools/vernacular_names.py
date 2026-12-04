"""Common (vernacular) names for the taxa of a database, from GBIF, in a side table.

    .venv/bin/python tools/vernacular_names.py out/app/backend/data/LuxBiodiversity.db            # fetch + apply
    .venv/bin/python tools/vernacular_names.py out/app/backend/data/LuxBiodiversity.db --no-fetch # apply only

The archives give scientific names only. For each taxon of the database's ``taxon`` table this script
asks GBIF's public species API (no account) for the backbone name (``/species/match``, with the
taxon's kingdom and rank) and its vernacular names (``/species/{key}/vernacularNames``), and keeps
one name per language: English, French, German and Luxembourgish. Of the names GBIF lists for a
language, the one most of its sources give (ignoring case) is kept, in its most common spelling.
Matches GBIF only made at a higher rank (a species matched to its genus) or a fuzzy match with low
confidence get no name, so a species never shows the name of its genus.

``explorer/vernacular_names.json`` (committed) holds the result per scientific name, so a database
rebuilt from the same archives needs no new requests: only names it does not list yet are fetched.
Raw responses are cached gzipped in ``data/vernacular_cache/`` (git-ignored).

Like ``tools/geo_annotate.py``, it does not touch the generated schema: the names go to the side
table ``taxon_vernacular(taxon_id PRIMARY KEY, name_en, name_fr, name_de, name_lb)``, rebuilt at each
run. Without the table the Map page shows scientific names only. Run it again after rebuilding the
database.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAMES_FILE = ROOT / "explorer" / "vernacular_names.json"
CACHE = ROOT / "data" / "vernacular_cache"
API = "https://api.gbif.org/v1"
LANGUAGES = {"eng": "en", "fra": "fr", "deu": "de", "ltz": "lb"}
MIN_CONFIDENCE = 90          # for FUZZY matches; EXACT matches are always taken
# the archives' taxonRank values that GBIF's match takes as a rank; others (aggregates, groups, hybrids,
# empty) are matched on the name alone
RANKS = {"species": "SPECIES", "genus": "GENUS", "sub_species": "SUBSPECIES", "family": "FAMILY",
         "variety": "VARIETY", "form": "FORM", "order": "ORDER", "subfamily": "SUBFAMILY", "class_": "CLASS",
         "sub_order": "SUBORDER", "kingdom": "KINGDOM", "subclass": "SUBCLASS", "phylum": "PHYLUM",
         "sub_genus": "SUBGENUS"}
SCHEMA = """
DROP TABLE IF EXISTS taxon_vernacular;
CREATE TABLE taxon_vernacular (taxon_id INTEGER PRIMARY KEY, name_en TEXT, name_fr TEXT, name_de TEXT, name_lb TEXT);
"""


def get(path: str, params: dict | None = None) -> dict:
    url = f"{API}{path}" + (f"?{urllib.parse.urlencode(params)}" if params else "")
    cached = CACHE / (hashlib.sha1(url.encode()).hexdigest() + ".json.gz")
    if cached.exists():
        return json.loads(gzip.decompress(cached.read_bytes()))
    for attempt in range(6):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "biodiversity-hackathon-besser/vernacular_names"})
            with urllib.request.urlopen(request, timeout=60) as response:
                body = response.read()
            break
        except urllib.error.HTTPError as error:
            if error.code not in (429, 500, 502, 503, 504) or attempt == 5:
                raise
        except (urllib.error.URLError, TimeoutError):
            if attempt == 5:
                raise
        time.sleep(2 ** attempt)
    result = json.loads(body)        # only a reply that parses is cached: an empty one is asked again next run
    CACHE.mkdir(parents=True, exist_ok=True)
    cached.write_bytes(gzip.compress(body))
    return result


def pick(names: list[str]) -> str | None:
    """The name most sources give (ignoring case), in its most common spelling, first letter capitalised."""
    names = [n.strip().rstrip(".") for n in names if n and n.strip()]
    if not names:
        return None
    by_key = Counter(n.casefold() for n in names)
    best_key = max(by_key, key=lambda k: (by_key[k], -names.index(next(n for n in names if n.casefold() == k))))
    spelling = Counter(n for n in names if n.casefold() == best_key).most_common(1)[0][0]
    return spelling[0].upper() + spelling[1:]


def lookup(name: str, kingdom: str | None, rank: str | None) -> dict:
    """{'key': GBIF usage key or None, 'en': ..., 'fr': ..., 'de': ..., 'lb': ...} for one scientific name."""
    params = {"name": name, "verbose": "false"}
    if kingdom:
        params["kingdom"] = kingdom
    if RANKS.get((rank or "").lower()):
        params["rank"] = RANKS[rank.lower()]
    match = get("/species/match", params)
    kind = match.get("matchType")
    if kind not in ("EXACT", "FUZZY") or (kind == "FUZZY" and match.get("confidence", 0) < MIN_CONFIDENCE):
        return {"key": None}
    key = match.get("acceptedUsageKey") or match.get("usageKey")
    names, offset = [], 0
    while True:
        page = get(f"/species/{key}/vernacularNames", {"limit": 1000, "offset": offset})
        names += page.get("results", [])
        if page.get("endOfRecords", True) or not page.get("results"):
            break
        offset += len(page["results"])
    result = {"key": key}
    for code, short in LANGUAGES.items():
        chosen = pick([n["vernacularName"] for n in names if n.get("language") == code])
        if chosen:
            result[short] = chosen
    return result


def write_names(known: dict) -> None:
    """explorer/vernacular_names.json: one taxon per line, sorted, so a refresh gives a readable diff."""
    lines = [json.dumps(name, ensure_ascii=False) + ": " + json.dumps(entry, ensure_ascii=False, separators=(",", ":"))
             for name, entry in sorted(known.items())]
    header = json.dumps({
        "about": "Common names per scientific name, from the GBIF backbone's vernacular names "
                 "(tools/vernacular_names.py). key: GBIF usage key (null: no reliable match).",
        "built": datetime.now(timezone.utc).strftime("%Y-%m-%d")}, ensure_ascii=False)[1:-1]
    NAMES_FILE.write_text("{" + header + ',\n"names": {\n' + ",\n".join(lines) + "\n}}\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("database")
    parser.add_argument("--no-fetch", action="store_true", help="only apply the names already in the JSON file")
    parser.add_argument("--workers", type=int, default=16)
    args = parser.parse_args()

    db = sqlite3.connect(args.database)
    taxa = db.execute("SELECT id, scientific_name, kingdom, taxon_rank FROM taxon").fetchall()
    known = json.loads(NAMES_FILE.read_text(encoding="utf-8"))["names"] if NAMES_FILE.exists() else {}

    todo = sorted({(n, k or "", r or "") for _, n, k, r in taxa if n and n not in known})
    if todo and not args.no_fetch:
        print(f"{len(taxa)} taxa, {len(todo)} names to look up at GBIF")
        started, done, failed = time.time(), 0, 0
        with ThreadPoolExecutor(args.workers) as pool:
            jobs = {pool.submit(lookup, n, k, r): n for n, k, r in todo}
            for job in as_completed(jobs):
                try:
                    known[jobs[job]] = job.result()
                except Exception as error:  # noqa: BLE001  (one name failing must not stop the run)
                    failed += 1
                    print(f"  {jobs[job]}: {error}", file=sys.stderr)
                done += 1
                if done % 500 == 0:
                    rate = done / (time.time() - started)
                    print(f"  {done}/{len(todo)} ({rate:.1f}/s, ~{(len(todo) - done) / rate / 60:.1f} min left)", flush=True)
        if failed:
            print(f"{failed} names failed: run again to retry them (the rest is cached)")
        write_names(known)

    rows = [(i, *(known.get(n, {}).get(lang) for lang in LANGUAGES.values())) for i, n, _, _ in taxa]
    with db:
        db.executescript(SCHEMA)
        db.executemany("INSERT INTO taxon_vernacular VALUES (?, ?, ?, ?, ?)",
                       [row for row in rows if any(row[1:])])
    counts = {lang: sum(1 for row in rows if row[1 + i]) for i, lang in enumerate(LANGUAGES.values())}
    print(f"taxon_vernacular: {sum(1 for row in rows if any(row[1:]))} of {len(taxa)} taxa named "
          + ", ".join(f"{lang} {n}" for lang, n in counts.items()))


if __name__ == "__main__":
    main()
