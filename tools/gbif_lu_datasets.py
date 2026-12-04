"""Ask GBIF which datasets hold records for Luxembourg, with their counts, into out/full/gbif_lu_datasets.json.

Run from the repository root before tools/build_full_db.py and the two gbif_fetch_* tools:

    .venv/bin/python tools/gbif_lu_datasets.py
"""
import pathlib
pathlib.Path('out/full').mkdir(parents=True, exist_ok=True)
import json, urllib.request, time, concurrent.futures as cf
UA = {"User-Agent": "lux-species-explorer/1.0 (python-urllib; GBIF occurrence search)", "Accept": "application/json"}
def get(u):
    for a in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60) as r: return json.loads(r.read())
        except Exception as e:
            time.sleep(2 * (a + 1))
    raise RuntimeError(u)
d = get("https://api.gbif.org/v1/occurrence/search?country=LU&limit=0&facet=datasetKey&facetLimit=1000")
total = d["count"]; counts = {c["name"]: c["count"] for c in d["facets"][0]["counts"]}
def meta(k):
    m = get(f"https://api.gbif.org/v1/dataset/{k}")
    return k, {"title": m.get("title"), "license": m.get("license"), "org": m.get("publishingOrganizationKey"), "doi": m.get("doi"), "type": m.get("type"),
               "endpoints": [e.get("url") for e in m.get("endpoints", [])], "citation": (m.get("citation") or {}).get("text")}
with cf.ThreadPoolExecutor(3) as p: metas = dict(p.map(meta, counts))
orgs = {}
for o in {m["org"] for m in metas.values()}:
    orgs[o] = get(f"https://api.gbif.org/v1/organization/{o}").get("title")
res = [{"key": k, "count": n, **metas[k], "publisher": orgs[metas[k]["org"]]} for k, n in sorted(counts.items(), key=lambda x: -x[1])]
json.dump({"total": total, "datasets": res}, open("out/full/gbif_lu_datasets.json", "w"), indent=1)
print(total, len(res), sum(counts.values()))
for r in res[:70]: print(f"{r['count']:8d} {r['key']} {r['title'][:70]} | {r['publisher'][:30]} | {[e for e in r['endpoints'] if 'ipt' in e][:1]}")
