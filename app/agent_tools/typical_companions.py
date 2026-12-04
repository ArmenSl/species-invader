def typical_companions(species: str) -> str:
    """Typical companions of an EU-listed invasive species in Luxembourg: the species most tied to the 2 km
    squares where it is already recorded, and so sharing its habitat (indicator species analysis, IndVal,
    Dufrêne & Legendre 1997). Co-occurrence only: it says nothing about impact or harm.

    Args:
        species: scientific name without author, e.g. "Pacifastacus leniusculus". It must be on the EU list.
    """
    import json
    import os
    import urllib.error
    import urllib.parse
    import urllib.request

    base = os.getenv("LUX_API", "http://localhost:8000").rstrip("/")
    query = urllib.parse.urlencode({"species": " ".join(species.replace("(", " ").split()[:2])})
    try:
        with urllib.request.urlopen(f"{base}/explorer/api/introduce/companions?{query}", timeout=60) as response:
            data = json.load(response)
    except urllib.error.HTTPError as error:
        try:
            detail = json.load(error).get("detail")
        except Exception:
            detail = None
        return (f"The tool refused this request ({error.code}): {detail or error.reason}. The species must be on "
                "the EU list of invasive alien species, given as 'Genus species'.")
    except Exception as error:
        return f"Could not reach the Species Invader tool: {error}."

    def brief(c):
        row = {
            "scientific_name": c.get("scientific_name"), "kingdom": c.get("kingdom"),
            "in_share_of_the_species_squares": c.get("fidelity"),
            "in_share_of_the_other_squares": c.get("share_elsewhere"),
            "specificity_A": c.get("specificity"), "indval": c.get("indval"), "p": c.get("p"),
            "squares_shared": c.get("squares_shared"),
        }
        for key in ("iucn", "threatened", "protected", "eu_invasive", "known_prey"):
            if c.get(key):
                row[key] = c[key]
        if c.get("prey_evidence"):
            row["prey_evidence"] = c["prey_evidence"]
        return row

    return json.dumps({
        "species": data.get("species"),
        "summary": data.get("sentence"),
        "enough_records": data.get("enough"),
        "no_strong_companions": data.get("weak"),
        "well_surveyed_squares": data.get("well_surveyed_squares"),
        "squares_with_the_species": data.get("species_squares"),
        "taxa_passing_the_test": data.get("passing"),
        "companions": [brief(c) for c in (data.get("companions") or [])[:12]],
        "thresholds": data.get("thresholds"),
        "method": data.get("method"), "reference": data.get("reference"),
        "meaning": "Co-occurrence in 2 km squares: these species share the kind of place where the invasive "
                   "species is recorded. It is not evidence of impact, predation or harm, and species that many "
                   "people record score higher. Say 'recorded in the same squares', never 'affected by'.",
    }, ensure_ascii=False, default=str)
