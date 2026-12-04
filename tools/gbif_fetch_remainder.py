"""Fetch (cache only) the Luxembourg records of every GBIF dataset that is not already on disk as an
archive, using the planning, paging and cache of tools/gbif_to_dwca.py (public API, no account).

Usage:  .venv/bin/python tools/gbif_fetch_remainder.py            # resumes from data/gbif_cache
Reads out/full/gbif_lu_datasets.json (facet of country=LU by datasetKey) and out/full/survey.json.
"""
import json, sys, time
from datetime import date
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tools"))
import gbif_to_dwca as g

WORKERS = int(sys.argv[1]) if len(sys.argv) > 1 else 1      # 3 at a time ran into HTTP 429 (December 2026)

ALREADY = {"50c9509d-22c7-4a22-a47d-8c48425ef4a7", "8a863029-f435-446a-821e-275f4f641165",
           "6ac3f774-d9fb-4796-b3e9-92bf6c81c084"}          # fetched earlier, own archives


def main():
    datasets = json.loads((ROOT / "out/full/gbif_lu_datasets.json").read_text())["datasets"]
    on_disk = {a["gbif"] for a in json.loads((ROOT / "out/full/survey.json").read_text()) if a["rowType"] == "Occurrence"}
    todo = [d for d in datasets if d["key"] not in on_disk and d["key"] not in ALREADY]
    print(f"{len(todo)} datasets, {sum(d['count'] for d in todo)} records to fetch", flush=True)
    status = {}
    for n, d in enumerate(todo, 1):
        cache = ROOT / "data/gbif_cache" / f"{d['key']}_LU"
        cache.mkdir(parents=True, exist_ok=True)
        plan_file = cache / "plan.json"
        try:
            if plan_file.exists():
                saved = json.loads(plan_file.read_text()); total, parts = saved["total"], saved["parts"]
            else:
                total, parts = g.plan(d["key"], "LU")
                plan_file.write_text(json.dumps({"total": total, "window": g.WINDOW, "parts": parts,
                                                 "planned": date.today().isoformat()}, indent=1))
            print(f"[{n}/{len(todo)}] {d['title'][:60]}: {total} records, {len(parts)} queries", flush=True)
            failed = g.fetch(cache, parts, WORKERS)
            status[d["key"]] = {"total": total, "planned": sum(min(p["count"], g.WINDOW) for p in parts), "failed": failed}
        except Exception as error:                      # noqa: BLE001 - go on with the next dataset
            print(f"  DATASET FAILED {d['key']}: {error}", flush=True)
            status[d["key"]] = {"error": str(error)}
        (ROOT / "out/full/fetch_status.json").write_text(json.dumps(status, indent=1))
        time.sleep(0.2)
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
