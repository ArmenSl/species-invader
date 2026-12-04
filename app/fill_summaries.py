"""Fill the summary classes of the application (YearSummary, MapCell,
SpeciesAtRisk, KingdomSummary, DatasetSummary) from the loaded occurrences.

Usage (after dwca_load.py):  python app/fill_summaries.py out/app/backend
"""
import sqlite3
import sys
from pathlib import Path

THREATENED = "s.category IN ('VU', 'EN', 'CR')"
TAXA = """(SELECT tc.taxa FROM taxon_conservationstatus tc
           JOIN conservationstatus s ON s.id = tc.conservation_statuses WHERE {condition})"""
FLAG = "CASE WHEN o.taxon_id IN " + TAXA + " THEN 1 ELSE 0 END"


def fill(backend_dir: str, cell: float = 0.02) -> None:
    # the application's database, not a backup kept next to it (LuxBiodiversity.926k.db)
    database = min((Path(backend_dir) / "data").glob("*.db"), key=lambda path: (path.name.count("."), path.name))
    db = sqlite3.connect(database)
    threatened = FLAG.format(condition=THREATENED)
    invasive = FLAG.format(condition="s.scheme = 'Invasive'")
    protected = TAXA.format(condition="s.scheme = 'LegalProtection'")
    counted = "o.organism_quantity GLOB '[0-9]*' AND o.organism_quantity NOT GLOB '*[^0-9]*'"
    with db:
        for table in ("yearsummary", "mapcell", "speciesatrisk", "kingdomsummary", "datasetsummary"):
            db.execute(f"DELETE FROM {table}")
        db.execute("""
            INSERT INTO datasetsummary (dataset_name, records, first_year, last_year)
            SELECT d.dataset_name, COUNT(*), CAST(strftime('%Y', MIN(e.event_date)) AS INTEGER),
                   CAST(strftime('%Y', MAX(e.event_date)) AS INTEGER)
            FROM occurrence o JOIN dataset d ON d.id = o.dataset_id JOIN event e ON e.id = o.event_id
            GROUP BY d.id ORDER BY 2 DESC""")
        db.execute(f"""
            INSERT INTO yearsummary (year, records, threatened_records, invasive_records)
            SELECT strftime('%Y', e.event_date), COUNT(*), SUM({threatened}), SUM({invasive})
            FROM occurrence o JOIN event e ON e.id = o.event_id
            WHERE e.event_date >= '1950-01-01' GROUP BY 1 ORDER BY 1""")
        db.execute(f"""
            INSERT INTO mapcell (label, latitude, longitude, records, threatened_records, invasive_records)
            SELECT COUNT(*) || ' records', ROUND(ROUND(l.decimal_latitude / {cell}) * {cell}, 4),
                   ROUND(ROUND(l.decimal_longitude / {cell}) * {cell}, 4), COUNT(*), SUM({threatened}), SUM({invasive})
            FROM occurrence o JOIN location l ON l.id = o.location_id
            WHERE l.decimal_latitude BETWEEN 49.4 AND 50.2 AND l.decimal_longitude BETWEEN 5.7 AND 6.6
            GROUP BY 2, 3""")
        db.execute(f"""
            INSERT INTO speciesatrisk (scientific_name, kingdom, red_list_category, threatened, invasive,
                                       legally_protected, status, records, squares_occupied, individuals_counted,
                                       records_with_count, last_year)
            SELECT t.scientific_name, COALESCE(t.kingdom, ''),
                   COALESCE((SELECT GROUP_CONCAT(DISTINCT s.category) FROM taxon_conservationstatus tc
                             JOIN conservationstatus s ON s.id = tc.conservation_statuses
                             WHERE tc.taxa = t.id AND s.category IS NOT NULL), ''),
                   CASE WHEN MAX({threatened}) = 1 THEN 'yes' ELSE 'no' END,
                   CASE WHEN MAX({invasive}) = 1 THEN 'yes' ELSE 'no' END,
                   CASE WHEN t.id IN {protected} THEN 'yes' ELSE 'no' END,
                   '',   -- status: written below from the three flags
                   COUNT(*),
                   -- presence: 2 km squares with at least one record
                   COUNT(DISTINCT ROUND(l.decimal_latitude / {cell}) || ':' || ROUND(l.decimal_longitude / {cell})),
                   -- abundance: individuals counted, on the records where the observer noted a plain number
                   COALESCE(SUM(CASE WHEN {counted} THEN CAST(o.organism_quantity AS INTEGER) END), 0),
                   SUM(CASE WHEN {counted} THEN 1 ELSE 0 END),
                   CAST(MAX(strftime('%Y', e.event_date)) AS INTEGER)
            FROM occurrence o JOIN taxon t ON t.id = o.taxon_id JOIN event e ON e.id = o.event_id
            LEFT JOIN location l ON l.id = o.location_id
            GROUP BY t.id
            HAVING MAX({threatened}) = 1 OR MAX({invasive}) = 1 OR t.id IN {protected}
            -- threatened or invasive taxa first (the register opens on what is at risk), then the protected ones
            ORDER BY MAX({threatened}) = 1 OR MAX({invasive}) = 1 DESC, COUNT(*) DESC""")
        db.execute("""
            INSERT INTO kingdomsummary (kingdom, records, taxa)
            SELECT COALESCE(t.kingdom, 'Unknown'), COUNT(*), COUNT(DISTINCT t.id)
            FROM occurrence o JOIN taxon t ON t.id = o.taxon_id GROUP BY 1 ORDER BY 2 DESC""")
    # the three flags in words for the Notebook table, e.g. "Threatened (EN, VU) · protected"
    severity = {"CR": 0, "EN": 1, "VU": 2}
    rows = []
    for row_id, categories, threatened_flag, invasive_flag, protected_flag in db.execute(
            "SELECT id, red_list_category, threatened, invasive, legally_protected FROM speciesatrisk"):
        parts = []
        if threatened_flag == "yes":
            codes = sorted({c for c in (categories or "").split(",") if c in severity}, key=severity.get)
            parts.append(f"threatened ({', '.join(codes)})")
        if invasive_flag == "yes":
            parts.append("invasive (EU list)")
        if protected_flag == "yes":
            parts.append("protected")
        text = " · ".join(parts)
        rows.append((text[:1].upper() + text[1:], row_id))
    with db:
        db.executemany("UPDATE speciesatrisk SET status = ? WHERE id = ?", rows)
    for table in ("yearsummary", "mapcell", "speciesatrisk", "kingdomsummary", "datasetsummary"):
        print(f"  {table}: {db.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]} rows")


if __name__ == "__main__":
    fill(sys.argv[1])
