"""Run the importer over every Darwin Core Archive a GBIF IPT server publishes.

Usage (from the repository root):
    python tools/test_all_archives.py https://ipt.mnhn.lu/ipt/rss.do data/ipt out/ipt-test
"""
import json, logging, py_compile, re, sys, time, traceback, urllib.request, zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from dwca_to_buml import dwca_to_buml, read_descriptor, open_archive  # noqa: E402
from besser.generators.sql_alchemy import SQLAlchemyGenerator  # noqa: E402

warnings_seen = []
logging.getLogger().addHandler(type("Collect", (logging.Handler,), {"emit": lambda self, r: warnings_seen.append(r.getMessage())})())

MAX_BYTES = 200 * 1024 * 1024


def fetch(item, target: Path):
    name, url = item
    folder = target / name
    folder.mkdir(parents=True, exist_ok=True)
    archive = folder / "archive.zip"
    if not archive.exists():
        try:
            with urllib.request.urlopen(url, timeout=120) as response, open(archive, "wb") as out:
                size = 0
                while chunk := response.read(1 << 20):
                    size += len(chunk)
                    if size > MAX_BYTES:
                        raise ValueError("larger than 200 MB")
                    out.write(chunk)
        except Exception as error:
            archive.unlink(missing_ok=True)
            return name, None, f"download failed: {error}"
    return name, archive, None


def main(rss_url: str, data_dir: str, out_dir: str):
    feed = urllib.request.urlopen(rss_url, timeout=60).read().decode("utf-8", "replace")
    items = []
    for block in re.findall(r"<item>(.*?)</item>", feed, re.S):
        title = re.sub(r"\s+-\s+Version.*$", "", re.search(r"<title>(.*?)</title>", block, re.S).group(1).strip())
        link = re.search(r"<ipt:dwca>(.*?)</ipt:dwca>", block, re.S)
        if link:
            slug = re.search(r"r=([\w.-]+)", link.group(1)).group(1)
            items.append((slug, link.group(1).strip().replace("&amp;", "&"), title))
    print(f"{len(items)} archives listed", flush=True)
    with ThreadPoolExecutor(6) as pool:
        fetched = list(pool.map(lambda i: fetch(i[:2], Path(data_dir)), items))
    results = []
    for (slug, _url, title), (_name, archive, error) in zip(items, fetched):
        row = {"archive": slug, "title": title}
        if error:
            row.update(status="not downloaded", error=error)
        else:
            started = time.time()
            try:
                root = open_archive(archive)
                files = read_descriptor(root)
                model, mapping = dwca_to_buml(root)
                rows = sum(1 for _ in files[0].rows(root))
                generated = Path(out_dir) / "generated" / slug
                SQLAlchemyGenerator(model=model, output_dir=str(generated)).generate()
                py_compile.compile(str(generated / "sql_alchemy.py"), doraise=True)
                row.update(status="ok", core=files[0].row_type, extensions=[f.row_type for f in files[1:]],
                           rows=rows, classes=sorted(c.name for c in model.get_classes()),
                           attributes=sum(len(c.attributes) for c in model.get_classes()),
                           enumerations=len(model.get_enumerations()), associations=len(model.associations),
                           mb=round(archive.stat().st_size / 1e6, 1), seconds=round(time.time() - started, 1))
            except Exception as failure:
                row.update(status="failed", error=f"{type(failure).__name__}: {failure}",
                           trace=traceback.format_exc()[-600:])
        results.append(row)
        print(row["status"], slug, row.get("core", ""), row.get("rows", ""), row.get("error", ""), flush=True)
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    ok = [r for r in results if r["status"] == "ok"]
    print(f"\n{len(ok)} of {len(results)} imported and generated; {sum(r['rows'] for r in ok):,} core rows")
    print("warnings:", sorted(set(warnings_seen)) or "none")


if __name__ == "__main__":
    main(*sys.argv[1:4])
