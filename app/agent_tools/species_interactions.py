def species_interactions(species: str, relation: str = "diet", only_threatened: bool = False) -> str:
    """What a species eats, what eats it, or its parasites, from published interactions (GloBI), matched to the
    species recorded in Luxembourg. For a species with a published diet study in the project (raccoon, raccoon
    dog) the result also carries "field_studies": what was found in droppings or stomachs, with the citation.

    Args:
        species: scientific name without author, e.g. "Procyon lotor". Translate common names first.
        relation: "diet" (what it eats), "predators" (what eats it) or "parasites" (parasites and pathogens).
        only_threatened: keep only matched species whose IUCN category is VU, EN or CR.
    """
    import json
    import os
    import sqlite3
    import urllib.parse
    import urllib.request

    relations = {"diet": ["eats", "preysOn"], "predators": ["eatenBy", "preyedUponBy"],
                 "parasites": ["hasParasite", "hasPathogen"]}
    if relation not in relations:
        return "relation must be one of: diet, predators, parasites."
    wanted = " ".join(species.replace("(", " ").split()[:2]).strip()
    if len(wanted.split()) < 2:
        return "Give a species as 'Genus species', for example 'Procyon lotor'."

    # 1. published interactions: the project's trait file first, GloBI's web service otherwise
    targets, source = [], ""
    traits_path = os.getenv("LUX_TRAITS", os.path.join("..", "..", "..", "..", "traits", "traits.json"))
    try:
        with open(traits_path, encoding="utf-8") as handle:
            for entry in json.load(handle)["species"]:
                if wanted.lower() in [name.lower() for name in entry.get("names", [])] + [entry["name"].lower()]:
                    targets = [(row[0], row[1], row[2]) for row in entry.get(relation, [])]
                    source = "GloBI, from the project's trait file (EU-listed species)"
                    break
    except (OSError, ValueError, KeyError):
        pass
    # 1b. published diet studies typed in by hand (traits/field_studies.json), for relation "diet"
    studies = []
    if relation == "diet":
        try:
            studies_path = os.getenv("LUX_FIELD_STUDIES", os.path.join(os.path.dirname(traits_path), "field_studies.json"))
            with open(studies_path, encoding="utf-8") as handle:
                by_species = json.load(handle).get("studies", {})
            studies = next((value for key, value in by_species.items() if key.lower() == wanted.lower()), [])
        except (OSError, ValueError):
            studies = []

    def field_block(connection):
        """The studies with, for each prey named at species level, its records and squares in Luxembourg, the
        squares shared with the species asked about, and its IUCN categories."""
        if not studies:
            return []

        def squares_of(names):
            """Squares, records and taxon ids in Luxembourg (the same box as the Species Invader page)."""
            found, records, ids = set(), 0, set()
            for name in names:
                ids.update(i for (i,) in connection.execute(
                    "SELECT id FROM taxon WHERE scientific_name = ? OR scientific_name LIKE ?", (name, name + " %")))
            if ids:
                for square, n in connection.execute(f"""
                        SELECT ROUND(l.decimal_latitude / 0.02) || ':' || ROUND(l.decimal_longitude / 0.02), COUNT(*)
                        FROM occurrence o JOIN location l ON l.id = o.location_id
                        WHERE o.taxon_id IN ({",".join(str(int(i)) for i in ids)})
                          AND l.decimal_latitude BETWEEN 49.44 AND 50.19 AND l.decimal_longitude BETWEEN 5.73 AND 6.54
                        GROUP BY 1"""):
                    found.add(square)
                    records += n
            return found, records, ids

        own_squares, _, _ = squares_of([wanted])
        out = []
        for study in studies:
            block = {key: study.get(key) for key in ("short_citation", "citation", "doi", "url", "licence", "region",
                                                     "period", "method", "sample", "headline", "metric", "not",
                                                     "caveats")}
            if study.get("kind") == "categories":
                block["food_categories_percent_of_samples"] = [
                    {"category": c["category"], "percent": c["value"], "note": c.get("note")}
                    for c in study.get("categories", [])]
            else:
                of, prey_rows, other = study["denominator"], [], []
                for row in study.get("prey", []):
                    base = {"taxon": row["taxon"], "found_in_samples": row["value"], "of_samples": of,
                            "percent_of_samples": round(100 * row["value"] / of, 1)}
                    names = row.get("match_names") or []
                    if not names:
                        other.append({**base, "rank": row["rank"]})
                        continue
                    prey_squares, records, ids = squares_of(names)
                    statuses = connection.execute(f"""
                        SELECT DISTINCT s.category, s.scheme, s.label FROM taxon_conservationstatus tc
                        JOIN conservationstatus s ON s.id = tc.conservation_statuses
                        WHERE tc.taxa IN ({",".join(str(int(i)) for i in ids) or "NULL"})""").fetchall()
                    categories = sorted({c for c, _, _ in statuses if c})
                    prey_rows.append({
                        **base, "cannot_tell_these_species_apart": bool(row.get("ambiguous")),
                        "recorded_in_luxembourg": records > 0, "records": records,
                        "squares_occupied": len(prey_squares),
                        "squares_shared_with_" + wanted.replace(" ", "_"): len(prey_squares & own_squares),
                        "iucn_categories": categories,
                        "threatened": any(c in ("VU", "EN", "CR") for c in categories),
                        "legally_protected": any(scheme == "LegalProtection" for _, scheme, _ in statuses),
                        "birds_directive_annex_i": any(scheme == "BirdDirective" and (label or "").startswith("Annexe I ")
                                                       for _, scheme, label in statuses)})
                block["samples_with_prey"] = of
                block["prey_named_to_species"] = prey_rows
                block["prey_named_to_genus_or_group_only"] = other
                block["squares_occupied_by_" + wanted.replace(" ", "_")] = len(own_squares)
            out.append(block)
        return out

    field_how = ("field_studies are diet studies of this species from the region: cite them by short_citation and "
                 "give their numbers as 'found in N of M droppings (or stomachs)'. That is evidence the species eats "
                 "the prey, not a count of animals killed and not a kill rate. Say what the method could not see "
                 "(caveats) and that it is one study. Lead with the field study when the question is what the "
                 "species eats here, then add the worldwide published interactions.")

    if not source:
        seen = {}
        try:
            for kind in relations[relation]:
                query = urllib.parse.urlencode({
                    "sourceTaxon": wanted, "interactionType": kind, "limit": 2000, "type": "json.v2",
                    "fields": "target_taxon_name,target_taxon_path_ranks"})
                request = urllib.request.Request("https://api.globalbioticinteractions.org/interaction?" + query,
                                                 headers={"User-Agent": "species-explorer"})
                with urllib.request.urlopen(request, timeout=40) as response:
                    for row in json.load(response):
                        name = (row.get("target_taxon_name") or "").strip()
                        if not name:
                            continue
                        ranks = [r.strip() for r in (row.get("target_taxon_path_ranks") or "").split("|") if r.strip()]
                        record = seen.setdefault(name, [name, ranks[-1] if ranks else None, 0])
                        record[2] += 1
        except Exception as error:
            return f"Could not reach GloBI for {wanted}: {error}. Say that no published interaction data was available."
        targets = [tuple(v) for v in seen.values()]
        source = "GloBI web service (globalbioticinteractions.org)"
    path = os.getenv("LUX_DB", os.path.join("..", "..", "backend", "data", "LuxBiodiversity.db"))
    if not targets:
        answer = {"species": wanted, "relation": relation, "source": source,
                  "message": "No published interactions of this kind in GloBI for this species."}
        if studies:
            connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
            try:
                answer["field_studies"], answer["how_to_use_field_studies"] = field_block(connection), field_how
            finally:
                connection.close()
        return json.dumps(answer, ensure_ascii=False)

    # 2. match the names to the taxa recorded in Luxembourg
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        field = field_block(connection)
        by_species, by_genus = {}, {}
        for taxon_id, name in connection.execute("SELECT id, scientific_name FROM taxon"):
            parts = name.split()
            if len(parts) >= 2 and parts[1][:1].islower():
                by_species.setdefault(f"{parts[0]} {parts[1]}".lower(), []).append(taxon_id)
                by_genus.setdefault(parts[0].lower(), []).append(taxon_id)
        matched, groups, absent = {}, [], 0
        for name, rank, globi_records in targets:
            words = name.split()
            key = " ".join(words[:2]).lower()
            if len(words) >= 2 and key in by_species:
                matched[key] = {"name": " ".join(words[:2]), "match": "species", "ids": by_species[key],
                                "globi_records": globi_records}
            elif len(words) == 1 and (rank or "").lower() == "genus" and words[0].lower() in by_genus:
                matched.setdefault("genus:" + words[0].lower(), {
                    "name": words[0] + " (genus: any species of it recorded here)", "match": "genus",
                    "ids": by_genus[words[0].lower()], "globi_records": globi_records})
            elif len(words) == 1 and (rank or "").lower() not in ("genus", "species", "subspecies"):
                groups.append({"group": name, "rank": rank, "globi_records": globi_records})
            else:
                absent += 1
        counted = "o.organism_quantity GLOB '[0-9]*' AND o.organism_quantity NOT GLOB '*[^0-9]*'"
        rows = []
        for entry in matched.values():
            ids = ",".join(str(i) for i in entry["ids"][:400])
            stats = connection.execute(f"""
                SELECT COUNT(*), COUNT(DISTINCT ROUND(l.decimal_latitude / 0.02) || ':' || ROUND(l.decimal_longitude / 0.02)),
                       COALESCE(SUM(CASE WHEN {counted} THEN CAST(o.organism_quantity AS INTEGER) END), 0),
                       SUM(CASE WHEN {counted} THEN 1 ELSE 0 END), MAX(strftime('%Y', e.event_date))
                FROM occurrence o JOIN event e ON e.id = o.event_id LEFT JOIN location l ON l.id = o.location_id
                WHERE o.taxon_id IN ({ids})""").fetchone()
            statuses = connection.execute(f"""
                SELECT DISTINCT s.category, s.scheme FROM taxon_conservationstatus tc
                JOIN conservationstatus s ON s.id = tc.conservation_statuses WHERE tc.taxa IN ({ids})""").fetchall()
            categories = sorted({c for c, _ in statuses if c})
            threatened = any(c in ("VU", "EN", "CR") for c in categories)
            if only_threatened and not threatened:
                continue
            rows.append({"name": entry["name"], "match": entry["match"], "records": stats[0],
                         "squares_occupied": stats[1], "individuals_counted": stats[2],
                         "records_with_count": stats[3], "last_year": stats[4], "iucn_categories": categories,
                         "threatened": threatened,
                         "legally_protected": any(scheme == "LegalProtection" for _, scheme in statuses),
                         "published_interaction_records": entry["globi_records"]})
    finally:
        connection.close()
    rank_order = {"CR": 0, "EN": 1, "VU": 2}
    rows.sort(key=lambda r: (min([rank_order.get(c, 9) for c in r["iucn_categories"]] or [9]),
                             r["match"] != "species", -r["records"]))
    groups.sort(key=lambda g: -g["globi_records"])
    return json.dumps({
        "species": wanted, "relation": relation, "source": source,
        **({"field_studies": field, "how_to_use_field_studies": field_how} if field else {}),
        "published_names_total": len(targets),
        "recorded_in_luxembourg": len(rows), "showing": min(len(rows), 40), "rows": rows[:40],
        "broad_groups_in_published_data": groups[:25],
        "published_names_not_recorded_in_luxembourg": absent,
        "how_to_use": "Rows are species recorded in Luxembourg that the published interactions name, at species "
                      "level or at genus level (match). 'broad_groups' are interactions published only for a "
                      "whole group (e.g. Amphibia, Aves): a species of such a group is supported at group level "
                      "only; say so. Published interactions come from studies anywhere in the world, not from "
                      "Luxembourg. records and squares_occupied are presence; individuals_counted is abundance.",
    }, ensure_ascii=False)
