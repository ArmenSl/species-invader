"""Fetch the Luxembourg records of the many small GBIF datasets with few requests: the occurrence
search API takes several datasetKey values in one query, so the datasets are packed into batches of
at most 9,900 records (the paging limit, see gbif_to_dwca.py) and 50 keys, and each batch is paged
once. One request at a time, a pause between requests, long waits after HTTP 429.

Datasets larger than 9,900 records are planned on their own (by year, month, kingdom), as before.
Pages are cached gzipped in data/gbif_cache/_batches_LU, so a re-run resumes.

    .venv/bin/python tools/gbif_fetch_batches.py
"""
import gzip
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
import gbif_to_dwca as g  # noqa: E402

CACHE = ROOT / "data/gbif_cache/_batches_LU"
PAUSE = 1.0                 # seconds between requests
MAX_KEYS = 50
ALREADY = {"50c9509d-22c7-4a22-a47d-8c48425ef4a7", "8a863029-f435-446a-821e-275f4f641165",
           "6ac3f774-d9fb-4796-b3e9-92bf6c81c084"}


def get(url: str, tries: int = 12) -> dict:
    wait = 10.0
    for attempt in range(1, tries + 1):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": g.USER_AGENT, "Accept": "application/json"})
            with urllib.request.urlopen(request, timeout=g.TIMEOUT) as response:
                data = json.loads(response.read().decode("utf-8"))
            time.sleep(PAUSE)
            return data
        except urllib.error.HTTPError as error:
            if error.code not in (429, 500, 502, 503, 504) or attempt == tries:
                raise
            reason = f"HTTP {error.code}"
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError, json.JSONDecodeError) as error:
            if attempt == tries:
                raise
            reason = type(error).__name__
        print(f"  waiting {wait:.0f}s ({reason})", flush=True)
        time.sleep(wait)
        wait = min(wait * 1.5, 90)
    raise RuntimeError("unreachable")


def complete(key: str) -> bool:
    """Already fetched completely by the per-dataset route?"""
    cache = ROOT / "data/gbif_cache" / f"{key}_LU"
    plan_file = cache / "plan.json"
    if not plan_file.exists():
        return False
    plan = json.loads(plan_file.read_text())
    if plan.get("placeholder") or not plan["parts"]:
        return False
    return all(g.page_path(cache, part, offset).exists()
               for part in plan["parts"] for offset in range(0, min(part["count"], g.WINDOW), g.PAGE))


def fetch_parts(cache: Path, parts: list[dict]) -> None:
    for part in parts:
        for offset in range(0, min(part["count"], g.WINDOW), g.PAGE):
            path = g.page_path(cache, part, offset)
            if path.exists():
                continue
            data = get(g.search_url({**part["params"], "limit": g.PAGE, "offset": offset}))
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            with gzip.open(tmp, "wt", encoding="utf-8") as handle:
                json.dump(data, handle)
            tmp.replace(path)


def plan_by_area(key: str) -> tuple[int, list[dict]]:
    """For a dataset whose records have no year (pondscape): one query per GADM level 2 area (the cantons).
    Every georeferenced record has one; the plan is refused when the areas do not add up to the total."""
    base = {"datasetKey": key, "country": "LU"}
    total = get(g.search_url({**base, "limit": 0}))["count"]
    areas = g.facet(base, "gadmLevel2Gid")
    if sum(areas.values()) != total or max(areas.values()) > g.WINDOW:
        print(f"  warning: areas cover {sum(areas.values())} of {total} records, largest {max(areas.values())}", flush=True)
    parts = [{"label": "g" + area.replace(".", "-"), "params": {**base, "gadmLevel2Gid": area}, "count": n}
             for area, n in sorted(areas.items())]
    return total, parts


def main() -> None:
    g.get_json = get                                    # the planner's facet queries are paced too
    datasets = json.loads((ROOT / "out/full/gbif_lu_datasets.json").read_text())["datasets"]
    on_disk = {a["gbif"] for a in json.loads((ROOT / "out/full/survey.json").read_text()) if a["rowType"] == "Occurrence"}
    todo = [d for d in datasets if d["key"] not in on_disk and d["key"] not in ALREADY and not complete(d["key"])]
    print(f"{len(todo)} datasets, {sum(d['count'] for d in todo)} records to fetch", flush=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    plan_file = CACHE / "batches.json"
    if plan_file.exists():
        plan = json.loads(plan_file.read_text())
    else:
        big = [d for d in todo if d["count"] > g.WINDOW]
        batches: list[dict] = []
        for d in sorted((d for d in todo if d["count"] <= g.WINDOW), key=lambda d: -d["count"]):
            for batch in batches:                       # first fit, largest first
                if batch["count"] + d["count"] <= g.WINDOW and len(batch["keys"]) < MAX_KEYS:
                    batch["keys"].append(d["key"])
                    batch["count"] += d["count"]
                    break
            else:
                batches.append({"keys": [d["key"]], "count": d["count"]})
        for number, batch in enumerate(batches):
            batch["label"] = f"b{number:03d}"
            batch["params"] = {"datasetKey": batch["keys"], "country": "LU"}
        plan = {"batches": batches, "big": [{"key": d["key"], "count": d["count"]} for d in big]}
        plan_file.write_text(json.dumps(plan, indent=1))
    print(f"{len(plan['batches'])} batches ({sum(b['count'] for b in plan['batches'])} records), "
          f"{len(plan['big'])} large datasets", flush=True)

    for item in plan["big"]:                           # per-dataset plan, pages in the dataset's own cache folder
        cache = ROOT / "data/gbif_cache" / f"{item['key']}_LU"
        cache.mkdir(parents=True, exist_ok=True)
        own = cache / "plan.json"
        saved = json.loads(own.read_text()) if own.exists() else {}
        if saved.get("placeholder") or not saved.get("parts"):
            total, parts = g.plan(item["key"], "LU")
            if total and not parts:
                total, parts = plan_by_area(item["key"])
            saved = {"total": total, "window": g.WINDOW, "parts": parts}
            own.write_text(json.dumps(saved, indent=1))
        print(f"{item['key']}: {saved['total']} records in {len(saved['parts'])} queries", flush=True)
        fetch_parts(cache, saved["parts"])
    for batch in plan["batches"]:
        first = get(g.search_url({**batch["params"], "limit": 0}))["count"] if "api_count" not in batch else batch["api_count"]
        batch["api_count"] = first
        plan_file.write_text(json.dumps(plan, indent=1))
        if first > g.WINDOW:
            print(f"  {batch['label']}: {first} records now, more than one query can page; left for a re-plan", flush=True)
            continue
        part = {**batch, "count": first}
        fetch_parts(CACHE, [part])
        print(f"{batch['label']}: {len(batch['keys'])} datasets, facet count {batch['count']}, API count {first}", flush=True)
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
