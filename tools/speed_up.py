"""Make the loaded database fast to query: covering indexes and one pre-counted table.

Run once after the database is (re)built, on the file itself:

    .venv/bin/python tools/speed_up.py out/app/backend/data/LuxBiodiversity.db

It only adds things (safe to run again, nothing in the generated schema changes):

- ``ix_occurrence_place``  (location_id, taxon_id, event_id, organism_quantity): "everything recorded around
  this point" is answered from the index alone, without reading the wide occurrence rows.
- ``ix_occurrence_taxon``  (taxon_id, location_id, event_id, organism_quantity): the same for "everywhere this
  species was recorded".
- ``square_taxon``         records per taxon and 2 km square (the square numbering of the explorer:
  ROUND(latitude / 0.02), ROUND(longitude / 0.02)). The "typical companions" calculation reads it instead of
  counting five million records.
"""
import sqlite3
import sys
import time

CELL = 0.02


def main(path: str) -> None:
    con = sqlite3.connect(path)
    con.execute("PRAGMA temp_store = MEMORY")
    con.execute("PRAGMA cache_size = -800000")
    steps = [
        ("ix_occurrence_place",
         "CREATE INDEX IF NOT EXISTS ix_occurrence_place ON occurrence (location_id, taxon_id, event_id, organism_quantity)"),
        ("ix_occurrence_taxon",
         "CREATE INDEX IF NOT EXISTS ix_occurrence_taxon ON occurrence (taxon_id, location_id, event_id, organism_quantity)"),
        ("square_taxon (drop)", "DROP TABLE IF EXISTS square_taxon"),
        ("square_taxon",
         f"""CREATE TABLE square_taxon AS
             SELECT COALESCE(o.taxon_id, -1) AS taxon_id,
                    CAST(ROUND(l.decimal_latitude / {CELL}) AS INTEGER) AS cy,
                    CAST(ROUND(l.decimal_longitude / {CELL}) AS INTEGER) AS cx,
                    COUNT(*) AS records
             FROM occurrence o JOIN location l ON l.id = o.location_id
             WHERE l.decimal_latitude IS NOT NULL AND l.decimal_longitude IS NOT NULL
             GROUP BY 1, 2, 3"""),
        ("ix_square_taxon", "CREATE INDEX ix_square_taxon ON square_taxon (taxon_id, cy, cx)"),
    ]
    for name, sql in steps:
        started = time.time()
        con.execute(sql)
        con.commit()
        print(f"{name}: {time.time() - started:.1f}s")
    print("square_taxon rows:", con.execute("SELECT COUNT(*) FROM square_taxon").fetchone()[0])
    con.close()


if __name__ == "__main__":
    main(sys.argv[1])
