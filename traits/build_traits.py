"""Build traits/traits.json: what each species on the EU invasive list eats, what eats it,
its parasites and pathogens, and how often it is recorded in Luxembourg and next door.

Sources (open data, no key needed):

* GloBI, Global Biotic Interactions (https://www.globalbioticinteractions.org):
  interaction records ``eats`` + ``preysOn`` (diet), ``eatenBy`` + ``preyedUponBy``
  (predators), ``hasParasite`` + ``hasPathogen`` (parasites and pathogens).
* GBIF (https://www.gbif.org): the species match service, for the class and order used to
  label the species group and for the currently accepted name; and the occurrence search,
  for the number of records in LU, BE, DE, FR and NL (a rough climate and proximity signal).

Only species names and country codes are sent. Requests are sequential with a short pause,
retried with backoff, and every raw response is cached under ``traits/.cache/`` (kept out
of git) so a re-run reads the cache instead of fetching again. Delete the cache to refresh.

Run from the repository root::

    .venv/bin/python traits/build_traits.py            # all species on the list
    .venv/bin/python traits/build_traits.py --only "Procyon lotor"
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
UNIONLIST = ROOT / "data" / "unionlist"
CACHE = HERE / ".cache"
OUT = HERE / "traits.json"

USER_AGENT = "lux-biodiversity-hackathon-traits/0.1 (open data research script)"
PAUSE = 0.35          # seconds between two network requests
RETRIES = 5
GLOBI = "https://api.globalbioticinteractions.org/interaction"
GBIF_MATCH = "https://api.gbif.org/v1/species/match"
GBIF_SEARCH = "https://api.gbif.org/v1/occurrence/search"
COUNTRIES = ("LU", "BE", "DE", "FR", "NL")
PAGE = 4096           # GloBI rows per request
MAX_PAGES = 6

RELATIONS = {
    "diet": ("eats", "preysOn"),
    "predators": ("eatenBy", "preyedUponBy"),
    "parasites": ("hasParasite", "hasPathogen"),
}
GLOBI_FIELDS = "interaction_type,source_taxon_path,source_taxon_path_ranks,target_taxon_name,target_taxon_path,target_taxon_path_ranks"

# Names GloBI or GBIF commonly use for a species under another name than the EU list.
# GBIF's accepted name is added automatically; these cover what GBIF does not.
EXTRA_SYNONYMS = {
    "Neogale vison": ["Neovison vison", "Mustela vison"],
    "Alopochen aegyptiacus": ["Alopochen aegyptiaca"],
    "Herpestes javanicus": ["Urva javanica", "Herpestes auropunctatus"],
    "Eichhornia crassipes": ["Pontederia crassipes"],
    "Pennisetum setaceum": ["Cenchrus setaceus"],
    "Koenigia polystachya": ["Persicaria wallichii", "Polygonum polystachyum"],
    "Tamias sibiricus": ["Eutamias sibiricus"],
    "Orconectes limosus": ["Faxonius limosus"],
    "Orconectes virilis": ["Faxonius virilis"],
    "Procambarus fallax": ["Procambarus virginalis"],
    "Pueraria montana": ["Pueraria lobata"],
    "Triadica sebifera": ["Sapium sebiferum"],
    "Nanozostera japonica": ["Zostera japonica"],
    "Reynoutria japonica": ["Fallopia japonica"],
    "Reynoutria sachalinensis": ["Fallopia sachalinensis"],
}

# Species group from the GBIF class (or phylum / kingdom when the class says too little).
CLASS_GROUP = {
    "Mammalia": "mammal", "Aves": "bird", "Amphibia": "amphibian",
    "Reptilia": "reptile", "Squamata": "reptile", "Testudines": "reptile", "Crocodylia": "reptile",
    "Actinopterygii": "fish", "Elasmobranchii": "fish", "Cephalaspidomorphi": "fish", "Petromyzonti": "fish",
    "Insecta": "insect", "Arachnida": "spider or mite",
    "Malacostraca": "crustacean", "Branchiopoda": "crustacean", "Maxillopoda": "crustacean",
    "Hexanauplia": "crustacean", "Ostracoda": "crustacean",
    "Gastropoda": "mollusc", "Bivalvia": "mollusc",
    "Asteroidea": "sea star", "Rhabditophora": "flatworm", "Turbellaria": "flatworm",
}
PHYLUM_GROUP = {"Mollusca": "mollusc", "Platyhelminthes": "flatworm", "Echinodermata": "sea star",
                "Arthropoda": "arthropod", "Chordata": "vertebrate", "Annelida": "worm"}


def ascii_name(name: str) -> str:
    return unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()


NAME = re.compile(r"^([A-Z][a-z]+)\s*(?:×\s*)?([a-z][a-z-]+)?(?:\s+(?:subsp\.|var\.|f\.)?\s*([a-z][a-z-]+))?")


def canonical(scientific_name: str) -> tuple[str, str]:
    """('Genus species', 'Genus species infra' or '') from a name with its author."""
    match = NAME.match(ascii_name(scientific_name).replace("(", " ("))
    if not match:
        return scientific_name.strip(), ""
    genus, species, infra = match.groups()
    if not species:
        return genus, ""
    binomial = f"{genus} {species}"
    return binomial, (f"{binomial} {infra}" if infra and infra not in ("ex", "and", "de") else "")


# ---------------------------------------------------------------- network with cache

_last_request = 0.0


def fetch_json(url: str):
    """GET a JSON document, from the on-disk cache when it was fetched before."""
    global _last_request
    CACHE.mkdir(exist_ok=True)
    path = CACHE / (hashlib.sha1(url.encode()).hexdigest() + ".json")
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))["body"]
    delay = 2.0
    for attempt in range(1, RETRIES + 1):
        wait = PAUSE - (time.monotonic() - _last_request)
        if wait > 0:
            time.sleep(wait)
        _last_request = time.monotonic()
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
            with urllib.request.urlopen(request, timeout=90) as response:
                body = json.loads(response.read().decode("utf-8"))
            path.write_text(json.dumps({"url": url, "fetched": dt.datetime.now(dt.timezone.utc).isoformat(),
                                        "body": body}), encoding="utf-8")
            return body
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ConnectionError) as error:
            code = getattr(error, "code", None)
            if code is not None and 400 <= code < 500 and code != 429:
                raise
            if attempt == RETRIES:
                raise
            print(f"    retry {attempt} in {delay:.0f}s after {error}", file=sys.stderr)
            time.sleep(delay)
            delay *= 2
    return None


def globi_url(name: str, types: tuple[str, ...], offset: int = 0) -> str:
    params = [("sourceTaxon", name)] + [("interactionType", t) for t in types] + [
        ("fields", GLOBI_FIELDS), ("limit", PAGE), ("offset", offset), ("type", "json.v2")]
    return f"{GLOBI}?{urllib.parse.urlencode(params)}"


def globi_rows(name: str, types: tuple[str, ...]) -> tuple[list[dict], list[str]]:
    rows, urls = [], []
    for page in range(MAX_PAGES):
        url = globi_url(name, types, page * PAGE)
        urls.append(url)
        chunk = fetch_json(url) or []
        rows.extend(chunk)
        if len(chunk) < PAGE:
            break
    return rows, urls


def gbif_match(name: str) -> dict:
    return fetch_json(f"{GBIF_MATCH}?{urllib.parse.urlencode({'name': name, 'verbose': 'false'})}") or {}


def gbif_count(name: str, country: str) -> tuple[int, str]:
    url = f"{GBIF_SEARCH}?{urllib.parse.urlencode({'scientificName': name, 'country': country, 'limit': 0})}"
    return int((fetch_json(url) or {}).get("count", 0)), url


# ---------------------------------------------------------------- the EU list

def read_union_list() -> list[dict]:
    with open(UNIONLIST / "taxon.txt", encoding="utf-8") as handle:
        taxa = list(csv.DictReader(handle, delimiter="\t", quoting=csv.QUOTE_NONE))
    with open(UNIONLIST / "vernacularname.txt", encoding="utf-8") as handle:
        vernacular = list(csv.DictReader(handle, delimiter="\t", quoting=csv.QUOTE_NONE))
    common = defaultdict(dict)
    for row in vernacular:
        if row["language"] in ("en", "fr", "de") and row["language"] not in common[row["id"]]:
            common[row["id"]][row["language"]] = row["vernacularName"].strip()
    synonyms = defaultdict(list)
    for row in taxa:
        if row["taxonomicStatus"] == "synonym":
            synonyms[row["acceptedNameUsageID"]].append(row["scientificName"])
    species = []
    for row in taxa:
        if row["taxonomicStatus"] != "accepted":
            continue
        binomial, infra = canonical(row["scientificName"])
        species.append({
            "id": row["taxonID"],
            "scientific_name": row["scientificName"].strip(),
            "name": binomial,
            "infraspecific_name": infra or None,
            "kingdom": row["kingdom"],
            "list_rank": row["taxonRank"] or None,
            "common_names": common.get(row["taxonID"], {}),
            "list_synonyms": synonyms.get(row["taxonID"], []),
        })
    return species


def group_of(kingdom: str, match: dict, source_paths: list[tuple[str, str]]) -> str:
    if kingdom == "Plantae" or match.get("kingdom") == "Plantae":
        return "plant"
    if match.get("kingdom") == "Chromista" or match.get("phylum") in ("Ochrophyta", "Rhodophyta"):
        return "alga"
    klass = match.get("class")
    if klass in CLASS_GROUP:
        return CLASS_GROUP[klass]
    for path, ranks in source_paths:            # GloBI's path as a fallback
        for rank, taxon in zip(ranks.split(" | "), path.split(" | ")):
            if rank.strip() == "class" and taxon.strip() in CLASS_GROUP:
                return CLASS_GROUP[taxon.strip()]
    if match.get("phylum") == "Chordata" and (match.get("order") or "").endswith("iformes"):
        return "fish"                         # GBIF gives ray-finned fishes no class; bird orders have Aves
    if match.get("phylum") in PHYLUM_GROUP:
        return PHYLUM_GROUP[match["phylum"]]
    return "other animal" if kingdom == "Animalia" else (kingdom or "other").lower()


KINGDOM_HINTS = (("Animalia", "Animalia"), ("Metazoa", "Animalia"), ("Plantae", "Plantae"),
                 ("Viridiplantae", "Plantae"), ("Tracheophyta", "Plantae"), ("Fungi", "Fungi"),
                 ("Bacteria", "Bacteria"), ("Viruses", "Viruses"), ("Chromista", "Chromista"))


def kingdom_of(path: str) -> str | None:
    """Kingdom named in a GloBI path (used to tell apart genera with the same name)."""
    parts = {p.strip() for p in path.split(" | ")} if path else set()
    for hint, kingdom in KINGDOM_HINTS:
        if hint in parts:
            return kingdom
    return None


MAIN_RANKS = {"kingdom", "phylum", "class", "order", "family"}
KEEP_NAMES = ({hint for hint, _ in KINGDOM_HINTS} | set(CLASS_GROUP) | set(PHYLUM_GROUP)
              | {"Teleostei", "Clitellata", "Annelida", "Nematoda", "Myriapoda", "Diplopoda", "Copepoda", "Chordata"})


def compact_path(path: str, ranks: str) -> str | None:
    """GloBI's path reduced to kingdom, phylum, class, order and family, to keep traits.json small
    (genus and species are in the name itself).

    NCBI-style paths leave most ranks empty; for those, keep the kingdom, phylum and class names
    we recognise."""
    if not path:
        return None
    parts = [p.strip() for p in path.split(" | ")]
    rank_list = [r.strip() for r in (ranks or "").split(" | ")]
    if len(rank_list) == len(parts) and sum(r in MAIN_RANKS for r in rank_list) >= 3:
        kept = [p for p, r in zip(parts, rank_list) if r in MAIN_RANKS]
    else:
        kept = [p for p in parts[:-1] if p in KEEP_NAMES]
    return " | ".join(dict.fromkeys(kept)) or None


TARGET_COLUMNS = ["name", "rank", "records", "path"]


def summarise_targets(rows: list[dict], wanted: tuple[str, ...]) -> list[list]:
    """Distinct targets of the interaction rows as [name, rank, records, path] (see TARGET_COLUMNS),
    most recorded first; records = number of GloBI interaction records naming that target."""
    seen: dict[str, dict] = {}
    for row in rows:
        if row.get("interaction_type") not in wanted:
            continue
        name = (row.get("target_taxon_name") or "").strip()
        if not name or name.lower() in ("no name", "none", "unknown"):
            continue
        path = (row.get("target_taxon_path") or "").strip()
        ranks = (row.get("target_taxon_path_ranks") or "").split(" | ")
        entry = seen.get(name)
        if entry is None:
            parts = path.split(" | ") if path else []
            rank = ranks[-1].strip() if path and len(ranks) == len(parts) else ""
            if not rank and NAME.fullmatch(name) and " " in name:
                rank = "species"            # NCBI-style paths leave many ranks empty
            entry = seen[name] = [name, rank or None, 0,
                                  compact_path(path, row.get("target_taxon_path_ranks") or "")]
        entry[2] += 1
    return sorted(seen.values(), key=lambda e: (-e[2], e[0]))


def build_one(sp: dict) -> dict:
    match = gbif_match(sp["name"])
    names = [sp["name"]]
    for other in [match.get("species")] + [canonical(s)[0] for s in sp["list_synonyms"]] + EXTRA_SYNONYMS.get(sp["name"], []):
        if other and " " in other and other not in names:
            names.append(other)
    sources: dict[str, list[str]] = defaultdict(list)
    relations, source_paths, queried = {}, [], []
    for key, types in RELATIONS.items():
        rows = []
        for name in names:
            got, urls = globi_rows(name, types)
            rows.extend(got)
            sources["globi"].extend(urls)
            if got and name not in queried:
                queried.append(name)
        source_paths.extend({(r["source_taxon_path"], r.get("source_taxon_path_ranks") or "")
                             for r in rows if r.get("source_taxon_path")})
        relations[key] = summarise_targets(rows, types)
    counts, counted_as = {}, None
    for name in names:                      # the list name first; another name if GBIF knows none
        counts = {}
        for country in COUNTRIES:
            counts[country], url = gbif_count(name, country)
            sources["gbif"].append(url)
        if sum(counts.values()):
            counted_as = name
            break
    return {
        **{k: sp[k] for k in ("name", "scientific_name", "infraspecific_name", "kingdom", "list_rank", "common_names")},
        "names": names,                      # every name used to query and to match our records
        "globi_names_with_data": queried,
        "group": group_of(sp["kingdom"], match, source_paths[:3]),
        "gbif": {k: match.get(k) for k in ("usageKey", "scientificName", "status", "matchType",
                                           "kingdom", "phylum", "class", "order", "family")},
        "diet": relations["diet"],
        "predators": relations["predators"],
        "parasites": relations["parasites"],
        "gbif_counts": counts,
        "gbif_counts_name": counted_as,
        "source_urls": {"globi_diet": sources["globi"][0], "gbif_LU": sources["gbif"][0]},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--only", help="build only this species (binomial), for testing; does not write traits.json")
    args = parser.parse_args()
    species = read_union_list()
    if args.only:
        species = [s for s in species if s["name"] == args.only]
    built = []
    for index, sp in enumerate(species, 1):
        record = build_one(sp)
        built.append(record)
        print(f"[{index:3}/{len(species)}] {sp['name']:<32} {record['group']:<12} diet {len(record['diet']):4}  "
              f"predators {len(record['predators']):3}  parasites {len(record['parasites']):3}  "
              f"GBIF {sum(record['gbif_counts'].values()):>8}", flush=True)
    if args.only:
        print(json.dumps(built, indent=1)[:4000])
        return
    document = {
        "built": dt.date.today().isoformat(),
        "about": ("Traits of the species on the EU list of invasive alien species of Union concern, "
                  "from GloBI interaction records and GBIF occurrence counts. Names, not full payloads."),
        "sources": {
            "eu_list": "https://doi.org/10.15468/97aucj (INBO, CC0)",
            "globi": GLOBI + "?sourceTaxon=<name>&interactionType=<type>&type=json.v2",
            "gbif_match": GBIF_MATCH + "?name=<name>",
            "gbif_counts": GBIF_SEARCH + "?scientificName=<name>&country=<code>&limit=0",
        },
        "relations": {k: list(v) for k, v in RELATIONS.items()},
        "target_columns": TARGET_COLUMNS,
        "notes": ("diet, predators and parasites are lists of [name, rank, records, path]: every GloBI "
                  "query name in 'names' was asked, results merged. 'path' is GloBI's taxonomic path reduced "
                  "to kingdom..family. Plants' 'predators' are the animals that eat them."),
        "species": built,
    }
    OUT.write_text(json.dumps(document, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    with_diet = sum(1 for s in built if s["diet"])
    print(f"\nWrote {OUT.relative_to(ROOT)}: {len(built)} species, {with_diet} with diet data, "
          f"{OUT.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
