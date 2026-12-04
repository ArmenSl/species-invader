"""List the Darwin Core Archives under data/ipt/ (core type, rows, GBIF dataset key) into out/full/survey.json.

Run from the repository root before tools/build_full_db.py:

    .venv/bin/python tools/survey_archives.py
"""
import pathlib
pathlib.Path('out/full').mkdir(parents=True, exist_ok=True)
import sys, json, re, subprocess
from pathlib import Path
sys.path.insert(0, '.')
from dwca_to_buml import read_descriptor, read_metadata
out = []
for d in sorted(Path('data/ipt').iterdir()):
    root = d / 'archive'
    if not (root / 'meta.xml').exists():
        print('NO META', d, list(d.iterdir())[:5]); continue
    files = read_descriptor(root)
    core = files[0]
    n = int(subprocess.run(['wc', '-l', str(root / core.location)], capture_output=True, text=True).stdout.split()[0]) - core.header_lines
    md = read_metadata(root)
    out.append({'dir': d.name, 'rowType': core.row_type, 'file': core.location, 'rows': n, 'terms': [f.name for f in core.fields],
                'ext': [(f.row_type, f.location) for f in files[1:]], 'title': md.get('title'), 'gbif': (md.get('gbif_url') or '').split('/')[-1], 'publisher': md.get('publisher'), 'delim': core.delimiter, 'quote': core.quote, 'id_index': core.id_index})
    print(f"{d.name:45s} {core.row_type:12s} {n:9d} {out[-1]['gbif']:36s} {len(core.fields):3d} {[e[0] for e in out[-1]['ext']]} {md.get('title')}")
json.dump(out, open('out/full/survey.json', 'w'), indent=1)
