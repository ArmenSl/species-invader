def impact_scenario(predator: str, prey: str, predator_count: int, eaten_per_predator_per_year_low: float = 0.1,
                    eaten_per_predator_per_year_high: float = 5.0, since_year: int = 2010) -> str:
    """A what-if calculation: how many individuals of each prey species a given number of predators could take
    per year in Luxembourg, under stated assumptions, using where both were recorded.

    Args:
        predator: scientific name without author, e.g. "Procyon lotor".
        prey: one or more scientific names separated by ";", e.g. "Epidalea calamita; Bombina variegata".
        predator_count: the hypothetical number of predators in Luxembourg (the scenario).
        eaten_per_predator_per_year_low: assumed individuals of ONE prey species eaten by one predator in a year
            where both occur (low end). An assumption: take it from a diet study if the user gives one.
        eaten_per_predator_per_year_high: the same, high end.
        since_year: records from this year on define where each species currently occurs.
    """
    import json
    import os
    import sqlite3

    if predator_count <= 0:
        return "predator_count must be a positive number: it is the scenario to test."
    low, high = sorted((max(0.0, eaten_per_predator_per_year_low), max(0.0, eaten_per_predator_per_year_high)))
    names = [" ".join(p.replace("(", " ").split()[:2]) for p in prey.replace(",", ";").split(";") if p.strip()]
    predator_name = " ".join(predator.replace("(", " ").split()[:2])
    if not names or len(predator_name.split()) < 2:
        return "Give the predator as 'Genus species' and at least one prey as 'Genus species'."

    path = os.getenv("LUX_DB", os.path.join("..", "..", "backend", "data", "LuxBiodiversity.db"))
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    counted = "o.organism_quantity GLOB '[0-9]*' AND o.organism_quantity NOT GLOB '*[^0-9]*'"

    def squares(name):
        rows = connection.execute(f"""
            SELECT ROUND(l.decimal_latitude / 0.02) || ':' || ROUND(l.decimal_longitude / 0.02), COUNT(*),
                   COALESCE(SUM(CASE WHEN {counted} THEN CAST(o.organism_quantity AS INTEGER) END), 0),
                   SUM(CASE WHEN {counted} THEN 1 ELSE 0 END)
            FROM occurrence o JOIN taxon t ON t.id = o.taxon_id JOIN event e ON e.id = o.event_id
            JOIN location l ON l.id = o.location_id
            WHERE t.scientific_name LIKE ? AND e.event_date >= ? AND l.decimal_latitude IS NOT NULL
            GROUP BY 1""", (name + "%", f"{int(since_year):04d}-01-01")).fetchall()
        return {r[0]: {"records": r[1], "individuals": r[2], "with_count": r[3]} for r in rows}

    try:
        predator_squares = squares(predator_name)
        years = connection.execute("SELECT CAST(strftime('%Y', MAX(event_date)) AS INTEGER) FROM event").fetchone()[0]
        span = max(1, (years - 1) - int(since_year) + 1)      # complete years in the window
        # published diet evidence for the predator
        diet_species, diet_genera, diet_groups = set(), set(), []
        traits_path = os.getenv("LUX_TRAITS", os.path.join("..", "..", "..", "..", "traits", "traits.json"))
        try:
            with open(traits_path, encoding="utf-8") as handle:
                for entry in json.load(handle)["species"]:
                    if predator_name.lower() in [n.lower() for n in entry.get("names", [])] + [entry["name"].lower()]:
                        for name, rank, _records, *_ in entry.get("diet", []):
                            words = name.split()
                            if len(words) >= 2:
                                diet_species.add(" ".join(words[:2]).lower())
                            elif (rank or "").lower() == "genus":
                                diet_genera.add(name.lower())
                            else:
                                diet_groups.append(name)
        except (OSError, ValueError, KeyError):
            pass
        # field diet studies of the predator (traits/field_studies.json): share of droppings per prey species
        field, field_citation = {}, None
        try:
            studies_path = os.getenv("LUX_FIELD_STUDIES", os.path.join(os.path.dirname(traits_path), "field_studies.json"))
            with open(studies_path, encoding="utf-8") as handle:
                by_species = json.load(handle).get("studies", {})
            for study in next((v for k, v in by_species.items() if k.lower() == predator_name.lower()), []):
                field_citation = field_citation or study
                for row in study.get("prey", []):
                    for match in row.get("match_names", []):
                        field.setdefault(match.lower(), {
                            "study": study["short_citation"], "doi": study.get("doi"), "taxon_in_study": row["taxon"],
                            "found_in_samples": row["value"], "of_samples": study["denominator"],
                            "samples_are": study.get("denominator_label"), "where": study.get("region"),
                            "meaning": "Evidence that the predator eats this prey. Not a kill rate: it does not "
                                       "say how many animals one predator takes in a year."})
        except (OSError, ValueError, KeyError):
            pass

        results = []
        for name in names:
            prey_squares = squares(name)
            if not prey_squares:
                results.append({"prey": name, "message": f"No records of this species since {since_year}."})
                continue
            shared = set(prey_squares) & set(predator_squares)
            union = len(set(prey_squares) | set(predator_squares))
            individuals = sum(v["individuals"] for v in prey_squares.values())
            with_count = sum(v["with_count"] for v in prey_squares.values())
            evidence = ("species named in the predator's published diet" if name.lower() in diet_species else
                        "genus named in the predator's published diet" if name.split()[0].lower() in diet_genera else
                        "not named; check whether it belongs to one of the broad groups listed")

            def case(predators_near_prey):
                return {"predators_in_prey_squares": round(predators_near_prey, 1),
                        "prey_taken_per_year_low": round(predators_near_prey * low, 1),
                        "prey_taken_per_year_high": round(predators_near_prey * high, 1)}

            current = predator_count * len(shared) / max(1, len(predator_squares)) if predator_squares else 0.0
            everywhere = predator_count * len(prey_squares) / max(1, union)
            results.append({
                "prey": name,
                "data": {
                    "prey_squares_occupied": len(prey_squares),
                    "squares_shared_with_predator": len(shared),
                    "share_of_prey_squares_with_predator": round(len(shared) / len(prey_squares), 3),
                    "prey_records": sum(v["records"] for v in prey_squares.values()),
                    "prey_individuals_counted": individuals, "prey_records_with_count": with_count,
                    "prey_individuals_counted_per_year": round(individuals / span, 1),
                    "published_diet_evidence": evidence,
                    **({"field_study_evidence": field[name.lower()]} if name.lower() in field else {}),
                },
                "scenario_predators_stay_in_current_range": case(current),
                "scenario_predators_reach_every_prey_square": case(everywhere),
            })
    finally:
        connection.close()

    return json.dumps({
        "kind": "what-if scenario, not a measurement",
        "predator": predator_name, "predator_count_assumed": predator_count,
        "predator_squares_occupied": len(predator_squares), "records_window": f"{since_year} onwards",
        "assumptions": [
            f"{predator_count} predators in Luxembourg (given by the user).",
            "Predators are spread evenly over the 2 km squares the predator occupies.",
            f"One predator takes between {low} and {high} individuals of each prey species per year where both "
            "occur. This rate is an assumption, not from a Luxembourg diet study."
            + (f" A field study of this predator ({field_citation['short_citation']}, {field_citation.get('country')}) "
               "shows which prey turn up in its droppings or stomachs and how often; that is evidence of predation, "
               "but it gives no kill rate, so the range stays an assumption." if field_citation else ""),
            "Scenario 1: the predator keeps its currently recorded range. Scenario 2: it also reaches every "
            "square where the prey is recorded.",
        ],
        "predator_published_diet_broad_groups": diet_groups[:20],
        **({"predator_field_study": {
            "citation": field_citation.get("citation"), "doi": field_citation.get("doi"),
            "what_it_measured": field_citation.get("metric"), "what_it_is_not": field_citation.get("not"),
            "use": "Where a prey has field_study_evidence, say that predation on it is confirmed by this study "
                   "(found in N of M samples), and that this share is not a kill rate: the take range below is "
                   "still an assumption."}} if field_citation else {}),
        "prey": results,
        "how_to_present": "Lead with the range of prey taken per year for both scenarios, per prey species. Then "
                          "say which inputs are data (squares, overlap, individuals counted) and which are "
                          "assumptions (predator number, even spread, the take rate). Compare the take with "
                          "prey_individuals_counted_per_year only as a sense of scale: counted individuals are "
                          "observations, not the population. State the diet evidence level. Never call the "
                          "result a measured impact.",
    }, ensure_ascii=False)
