def introduction_assessment(species: str, latitude: float, longitude: float, radius_km: float = 5.0) -> str:
    """What the Species Invader tool calculates when a species of the EU invasive list is introduced at a point
    in Luxembourg: the establishment indicator with its components, the known prey recorded nearby, the nearest
    existing record, competitors and predators.

    Args:
        species: scientific name without author, e.g. "Sciurus carolinensis". It must be on the EU list.
        latitude: latitude of the point (Luxembourg is about 49.45 to 50.18).
        longitude: longitude of the point (Luxembourg is about 5.73 to 6.53).
        radius_km: how far around the point to look, 1 to 25 km.
    """
    import json
    import os
    import urllib.error
    import urllib.parse
    import urllib.request

    base = os.getenv("LUX_API", "http://localhost:8000").rstrip("/")
    query = urllib.parse.urlencode({"species": " ".join(species.replace("(", " ").split()[:2]),
                                    "lat": latitude, "lon": longitude, "radius_km": radius_km})
    try:
        with urllib.request.urlopen(f"{base}/explorer/api/introduce/assess?{query}", timeout=30) as response:
            data = json.load(response)
    except urllib.error.HTTPError as error:
        try:
            detail = json.load(error).get("detail")
        except Exception:
            detail = None
        return (f"The tool refused this request ({error.code}): {detail or error.reason}. The species must be on "
                "the EU list of invasive alien species and the point must be in Luxembourg.")
    except Exception as error:
        return f"Could not reach the Species Invader tool: {error}."

    def brief(row):
        return {key: row.get(key) for key in ("scientific_name", "common_name", "match", "records", "squares",
                                              "last_year", "individuals_counted", "records_with_count", "iucn",
                                              "threatened", "protected", "invasive", "reason") if row.get(key) is not None}

    indicator = data.get("indicator") or {}
    diet = data.get("diet") or {}
    prey = diet.get("prey") or []
    field = []
    for study in ((data.get("field_evidence") or {}).get("studies") or []):
        item = {key: study.get(key) for key in ("short_citation", "doi", "headline", "metric", "not", "caveats")}
        if study.get("kind") == "categories":
            item["food_categories_percent_of_samples"] = {c["category"]: c["value"] for c in study.get("categories", [])}
        else:
            item["prey"] = [{"taxon": p["taxon"], "found_in_samples": p["samples"], "of_samples": p["of"],
                             "squares_shared_with_the_species_in_luxembourg": p["shared_squares"],
                             "squares_shared_within_radius": p["shared_squares_in_radius"],
                             "iucn": p.get("iucn"), "threatened": p.get("threatened")}
                            for p in (study.get("prey") or [])[:14]]
        field.append(item)
    return json.dumps({
        "species": data.get("species"), "point": data.get("point"),
        **({"field_study_evidence": field} if field else {}),
        "establishment_indicator": {
            "score_out_of_100": indicator.get("score"), "band": indicator.get("band"),
            "components": [{k: c.get(k) for k in ("label", "points", "max_points", "weight", "value", "explanation")
                            if c.get(k) is not None} for c in indicator.get("components", [])],
            "meaning": "An indicator built from records and published interactions, for discussion. It is not a "
                       "probability and not a prediction; never present it as a percentage chance.",
        },
        "known_prey_recorded_nearby": len(prey),
        "threatened_prey_nearby": [brief(p) for p in prey if p.get("threatened")][:12],
        "other_prey_nearby": [brief(p) for p in prey if not p.get("threatened")][:12],
        "diet_note": diet.get("note"),
        "nearest_existing_record": data.get("nearest_record"),
        "records_of_the_species_within_radius": data.get("records_of_species_in_radius"),
        "records_in_neighbouring_countries": data.get("neighbour_counts"),
        "competitors_nearby": [brief(c) for c in ((data.get("competitors") or {}).get("items") or [])][:8],
        "competitor_rule": (data.get("competitors") or {}).get("rule"),
        "predators_nearby": [brief(c) for c in ((data.get("predators") or {}).get("nearby") or [])][:8],
    }, ensure_ascii=False, default=str)
