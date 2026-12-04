# Auto-generated tool definitions

def run_sql(query: str) -> str:
    """Run one read-only SQL SELECT on the species database (SQLite) and return the rows as JSON.

    Args:
        query: a single SELECT (or WITH ... SELECT) statement. Always add a LIMIT.
    """
    import json
    import os
    import re
    import sqlite3
    import time
    statement = query.strip().rstrip(";")
    if not re.match(r"(?is)^\s*(select|with)\b", statement) or ";" in statement:
        return "Only a single SELECT statement is allowed."
    path = os.getenv("LUX_DB", os.path.join("..", "..", "backend", "data", "LuxBiodiversity.db"))
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)   # read-only: nothing can be changed
    started = time.time()
    connection.set_progress_handler(lambda: 1 if time.time() - started > 15 else 0, 20000)
    try:
        cursor = connection.execute(statement)
        columns = [column[0] for column in cursor.description]
        rows = cursor.fetchmany(60)
        truncated = cursor.fetchone() is not None
        return json.dumps({"columns": columns, "rows": rows, "truncated_to_60_rows": truncated},
                          default=str, ensure_ascii=False)
    except Exception as error:
        return f"SQL error: {error}"
    finally:
        connection.close()

def make_chart(title: str, sql: str, x: str, series: list[str], chart_type: str = "bar", note: str = "",
               place: str = "", fill_missing_years: bool = True) -> str:
    """Draw a bar, line or area chart from one read-only SQL SELECT and store it so the page can show it; returns the view marker and the data.

    Args:
        title: short chart title in sentence case, e.g. "Raccoon records per year".
        sql: one SELECT returning the x column and one numeric column per series, at most 200 rows, ordered by x.
        x: the result column for the horizontal axis, e.g. year or kingdom.
        series: one entry per numeric column, written "column | label | role"; role is records, threatened, invasive or context (a grey reference series such as all records). Example ["records | Raccoon records | invasive"].
        chart_type: "bar" (categories, counts per year), "line" (a trend over years) or "area".
        note: one plain sentence shown under the title saying what is counted, e.g. "Records per year, all datasets".
        place: "" to show it in the chat only, "board" to pin it on the page, or the page chart it replaces: records_per_year or invasive_per_year.
        fill_missing_years: when x holds years, add the years without a row as 0 (right for counts); false for averages and shares.
    """
    import datetime
    import json
    import math
    import os
    import re
    import secrets
    import sqlite3
    import time

    page_elements = {'records_per_year': ('Notebook', 'chart', "bar chart 'Records per year, all species': all records per year since 1950"), 'invasive_per_year': ('Notebook', 'chart', "line chart 'Records of invasive species per year': records of species on the EU invasive list per year since 1950")}
    roles = ('records', 'threatened', 'invasive', 'context', 'forecast')

    class Refusal(Exception):
        """A message for the model: what was wrong and how to fix the call."""

    def query(sql, max_rows):
        statement = (sql or "").strip().rstrip(";").strip()
        if not re.match(r"(?is)^(select|with)\b", statement) or ";" in statement:
            raise Refusal("Only a single SELECT statement is allowed (no semicolon inside it).")
        path = os.getenv("LUX_DB", os.path.join("..", "..", "backend", "data", "LuxBiodiversity.db"))
        connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)   # read-only: nothing can be changed
        started = time.time()
        connection.set_progress_handler(lambda: 1 if time.time() - started > 20 else 0, 20000)
        try:
            cursor = connection.execute(statement)
            columns = [column[0] for column in cursor.description]
            rows = [list(row) for row in cursor.fetchmany(max_rows + 1)]
        except sqlite3.OperationalError as error:
            if "interrupted" in str(error):
                raise Refusal("The query ran longer than 20 seconds. Aggregate more or narrow it down.")
            raise Refusal(f"SQL error: {error}")
        except Exception as error:
            raise Refusal(f"SQL error: {error}")
        finally:
            connection.close()
        return statement, columns, rows

    def number(value):
        """A float, or None for NULL and text that is not a number."""
        if value is None or isinstance(value, bool):
            return None
        if isinstance(value, (int, float)):
            return float(value) if math.isfinite(value) else None
        try:
            parsed = float(str(value).strip())
            return parsed if math.isfinite(parsed) else None
        except ValueError:
            return None

    def tidy(value):
        """Numbers as stored in a view: whole numbers as int, others with 4 significant digits."""
        if value is None:
            return None
        if float(value).is_integer():
            return int(value)
        return float(f"{value:.4g}")

    def say(value):
        """A number as written to the model."""
        if value is None:
            return "none"
        value = tidy(value)
        return f"{value:,}" if isinstance(value, int) else f"{value:g}"

    def placement(place, kind):
        """(replace, pin) from the 'place' argument."""
        place = (place or "").strip().strip("'\"")
        if place in ("", "chat", "none"):
            return None, False
        if place in ("board", "page"):
            return None, True
        fitting = ", ".join(n for n, e in page_elements.items() if e[1] == kind)
        if place in page_elements:
            if page_elements[place][1] != kind:
                raise Refusal(f"'{place}' is a {page_elements[place][1]} of the page; "
                              + (f"a {kind} can replace: {fitting}." if fitting else
                                 f"no {kind} of the page can be replaced: use place 'board'."))
            return place, False
        raise Refusal(f"Unknown place '{place}'. Use '' (chat only), 'board' (pin it on the page)"
                      + (f" or one of: {fitting}." if fitting else f"; no {kind} of the page can be replaced."))

    def save(view):
        folder = os.getenv("LUX_VIEWS_DIR", os.path.join("..", "..", "backend", "data", "views"))
        os.makedirs(folder, exist_ok=True)
        view_id = secrets.token_hex(8)
        document = {"schema": "lux-view/1", "id": view_id, "kind": "chart", "title": "", "note": "",
                    "created": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                    "sql": "", "replace": None, "pin": False, "chart_type": None, "x": None, "x_kind": None,
                    "unit": "records", "series": [], "rows": [], "forecast": None, "points": [],
                    "value_label": None, "role": None}
        document.update(view)
        document["id"] = view_id
        target = os.path.join(folder, view_id + ".json")
        with open(target + ".tmp", "w", encoding="utf-8") as handle:
            json.dump(document, handle, ensure_ascii=False, default=str)
        os.replace(target + ".tmp", target)
        return view_id

    def stored(view_id, kind, replace, pin):
        lines = [f"Stored the {kind} as view {view_id}. Write this marker on a line of its own in your answer, "
                 f"where the {kind} belongs (the page draws the {kind} there and hides the marker):",
                 f"[[view:{view_id}]]"]
        if replace:
            screen, _, shows = page_elements[replace]
            lines.append(f"On the {screen} screen it stands in for the {shows} ('{replace}'); the user can restore "
                         f"the original.")
        elif pin:
            lines.append("It is also pinned on the board at the top of the Notebook screen.")
        else:
            lines.append("It shows in the chat; the user can put it on the Notebook screen with one click.")
        return lines
    try:
        chart_type = (chart_type or "bar").strip().lower()
        if chart_type not in ("bar", "line", "area"):
            raise Refusal("chart_type must be bar, line or area.")
        if not (title or "").strip():
            raise Refusal("Give the chart a title.")
        replace, pin = placement(place, "chart")
        statement, columns, rows = query(sql, 200)
        if len(rows) > 200:
            raise Refusal("The query returned more than 200 rows. Aggregate it (GROUP BY year, kingdom...) "
                          "or keep the top rows with ORDER BY ... LIMIT.")
        if not rows:
            raise Refusal("The query returned no rows. Check the names and conditions with run_sql first.")
        if x not in columns:
            raise Refusal(f"x must be one of the result columns: {', '.join(columns)}.")
        specs = series if isinstance(series, list) else [series]
        if not specs or len(specs) > 6:
            raise Refusal("Give between 1 and 6 series, each written 'column | label | role'.")
        lines = []
        for spec in specs:
            parts = [part.strip() for part in str(spec).split("|")]
            key = parts[0]
            if key not in columns or key == x:
                raise Refusal(f"Series column '{key}' is not a result column other than x. "
                              f"Columns: {', '.join(columns)}.")
            label = parts[1] if len(parts) > 1 and parts[1] else key.replace("_", " ").capitalize()
            role = parts[2].lower() if len(parts) > 2 and parts[2] else (
                "threatened" if "threat" in key.lower() else "invasive" if "invasive" in key.lower() else "records")
            if role not in roles or role == "forecast":
                raise Refusal(f"Role '{role}' is not one of records, threatened, invasive, context.")
            lines.append({"key": key, "label": label, "role": role})
        x_index = columns.index(x)
        table = []
        for row in rows:
            record = {x: row[x_index]}
            for line in lines:
                raw = row[columns.index(line["key"])]
                value = number(raw)
                if value is None and raw is not None:
                    raise Refusal(f"Column '{line['key']}' holds text ({raw!r}); a series must be numeric.")
                record[line["key"]] = tidy(value)
            table.append(record)
        # years: numeric, so the axis is drawn to scale
        x_kind = "category"
        years = []
        for record in table:
            text = str(record[x]).strip() if record[x] is not None else ""
            if re.fullmatch(r"\d{4}", text) and 1700 <= int(text) <= 2100:
                years.append(int(text))
        if len(years) == len(table):
            x_kind = "year"
            merged = {}
            for record, year in zip(table, years):
                record[x] = year
                merged[year] = record
            if len(merged) != len(table):
                raise Refusal("Several rows have the same year. GROUP BY the year.")
            if fill_missing_years:
                for year in range(min(years), max(years) + 1):
                    merged.setdefault(year, {x: year, **{line["key"]: 0 for line in lines}})
            table = [merged[year] for year in sorted(merged)]
        view_id = save({"kind": "chart", "title": title.strip(), "note": (note or "").strip(), "sql": statement,
                        "replace": replace, "pin": pin, "chart_type": chart_type, "x": x, "x_kind": x_kind,
                        "unit": "records", "series": lines, "rows": table})
        out = stored(view_id, "chart", replace, pin)
        out.append(f"Data ({len(table)} rows; x = {x}):")
        shown = table if len(table) <= 40 else table[:10] + table[-10:]
        for index, record in enumerate(shown):
            if len(table) > 40 and index == 10:
                out.append(f"... {len(table) - 20} rows not listed ...")
            out.append(f"- {record[x]}: " + ", ".join(f"{line['label']} {say(record[line['key']])}" for line in lines))
        for line in lines:
            values = [record[line["key"]] for record in table if record[line["key"]] is not None]
            if values:
                out.append(f"{line['label']}: total {say(sum(values))}, minimum {say(min(values))}, "
                           f"maximum {say(max(values))}.")
        return "\n".join(out)
    except Refusal as refusal:
        return f"Chart not made: {refusal}"

def make_map(title: str, sql: str, note: str = "", role: str = "records", value_label: str = "Records",
             place: str = "") -> str:
    """Draw a map of points (one per place or 2 km square) from one read-only SQL SELECT and store it so the page can show it; returns the view marker and a summary.

    Args:
        title: short map title in sentence case, e.g. "Where the raccoon was recorded since 2020".
        sql: one SELECT returning columns named lat, lon, optionally value (sizes the circles) and label (shown on hover), at most 1500 rows. Group records into 2 km squares, e.g. SELECT ROUND(l.decimal_latitude / 0.02) * 0.02 AS lat, ROUND(l.decimal_longitude / 0.02) * 0.02 AS lon, COUNT(*) AS value, MIN(l.verbatim_locality) AS label FROM ... GROUP BY 1, 2.
        note: one plain sentence shown under the title saying what a circle counts.
        role: colour of the circles: records, threatened or invasive.
        value_label: what the value counts, e.g. "Records" or "Species".
        place: "" to show it in the chat only, or "board" to pin it on the page (no map of the page can be replaced).
    """
    import datetime
    import json
    import math
    import os
    import re
    import secrets
    import sqlite3
    import time

    page_elements = {'records_per_year': ('Notebook', 'chart', "bar chart 'Records per year, all species': all records per year since 1950"), 'invasive_per_year': ('Notebook', 'chart', "line chart 'Records of invasive species per year': records of species on the EU invasive list per year since 1950")}
    roles = ('records', 'threatened', 'invasive', 'context', 'forecast')

    class Refusal(Exception):
        """A message for the model: what was wrong and how to fix the call."""

    def query(sql, max_rows):
        statement = (sql or "").strip().rstrip(";").strip()
        if not re.match(r"(?is)^(select|with)\b", statement) or ";" in statement:
            raise Refusal("Only a single SELECT statement is allowed (no semicolon inside it).")
        path = os.getenv("LUX_DB", os.path.join("..", "..", "backend", "data", "LuxBiodiversity.db"))
        connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)   # read-only: nothing can be changed
        started = time.time()
        connection.set_progress_handler(lambda: 1 if time.time() - started > 20 else 0, 20000)
        try:
            cursor = connection.execute(statement)
            columns = [column[0] for column in cursor.description]
            rows = [list(row) for row in cursor.fetchmany(max_rows + 1)]
        except sqlite3.OperationalError as error:
            if "interrupted" in str(error):
                raise Refusal("The query ran longer than 20 seconds. Aggregate more or narrow it down.")
            raise Refusal(f"SQL error: {error}")
        except Exception as error:
            raise Refusal(f"SQL error: {error}")
        finally:
            connection.close()
        return statement, columns, rows

    def number(value):
        """A float, or None for NULL and text that is not a number."""
        if value is None or isinstance(value, bool):
            return None
        if isinstance(value, (int, float)):
            return float(value) if math.isfinite(value) else None
        try:
            parsed = float(str(value).strip())
            return parsed if math.isfinite(parsed) else None
        except ValueError:
            return None

    def tidy(value):
        """Numbers as stored in a view: whole numbers as int, others with 4 significant digits."""
        if value is None:
            return None
        if float(value).is_integer():
            return int(value)
        return float(f"{value:.4g}")

    def say(value):
        """A number as written to the model."""
        if value is None:
            return "none"
        value = tidy(value)
        return f"{value:,}" if isinstance(value, int) else f"{value:g}"

    def placement(place, kind):
        """(replace, pin) from the 'place' argument."""
        place = (place or "").strip().strip("'\"")
        if place in ("", "chat", "none"):
            return None, False
        if place in ("board", "page"):
            return None, True
        fitting = ", ".join(n for n, e in page_elements.items() if e[1] == kind)
        if place in page_elements:
            if page_elements[place][1] != kind:
                raise Refusal(f"'{place}' is a {page_elements[place][1]} of the page; "
                              + (f"a {kind} can replace: {fitting}." if fitting else
                                 f"no {kind} of the page can be replaced: use place 'board'."))
            return place, False
        raise Refusal(f"Unknown place '{place}'. Use '' (chat only), 'board' (pin it on the page)"
                      + (f" or one of: {fitting}." if fitting else f"; no {kind} of the page can be replaced."))

    def save(view):
        folder = os.getenv("LUX_VIEWS_DIR", os.path.join("..", "..", "backend", "data", "views"))
        os.makedirs(folder, exist_ok=True)
        view_id = secrets.token_hex(8)
        document = {"schema": "lux-view/1", "id": view_id, "kind": "chart", "title": "", "note": "",
                    "created": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                    "sql": "", "replace": None, "pin": False, "chart_type": None, "x": None, "x_kind": None,
                    "unit": "records", "series": [], "rows": [], "forecast": None, "points": [],
                    "value_label": None, "role": None}
        document.update(view)
        document["id"] = view_id
        target = os.path.join(folder, view_id + ".json")
        with open(target + ".tmp", "w", encoding="utf-8") as handle:
            json.dump(document, handle, ensure_ascii=False, default=str)
        os.replace(target + ".tmp", target)
        return view_id

    def stored(view_id, kind, replace, pin):
        lines = [f"Stored the {kind} as view {view_id}. Write this marker on a line of its own in your answer, "
                 f"where the {kind} belongs (the page draws the {kind} there and hides the marker):",
                 f"[[view:{view_id}]]"]
        if replace:
            screen, _, shows = page_elements[replace]
            lines.append(f"On the {screen} screen it stands in for the {shows} ('{replace}'); the user can restore "
                         f"the original.")
        elif pin:
            lines.append("It is also pinned on the board at the top of the Notebook screen.")
        else:
            lines.append("It shows in the chat; the user can put it on the Notebook screen with one click.")
        return lines
    try:
        if not (title or "").strip():
            raise Refusal("Give the map a title.")
        role = (role or "records").strip().lower()
        if role not in ("records", "threatened", "invasive"):
            raise Refusal("role must be records, threatened or invasive.")
        replace, pin = placement(place, "map")
        statement, columns, rows = query(sql, 1500)
        if len(rows) > 1500:
            raise Refusal("More than 1500 points. Group the records into 2 km squares: ROUND(l.decimal_latitude "
                          "/ 0.02) * 0.02 AS lat, ROUND(l.decimal_longitude / 0.02) * 0.02 AS lon ... GROUP BY 1, 2 "
                          "(use 0.05 for 5 km squares).")
        if not rows:
            raise Refusal("The query returned no rows. Check the names and conditions with run_sql first.")
        lower = [column.lower() for column in columns]

        def find(*names):
            for name in names:
                if name in lower:
                    return lower.index(name)
            return None

        lat_i = find("lat", "latitude", "decimal_latitude")
        lon_i = find("lon", "lng", "longitude", "decimal_longitude")
        if lat_i is None or lon_i is None:
            raise Refusal(f"Name the coordinate columns lat and lon. Columns: {', '.join(columns)}.")
        value_i = find("value", "records", "count", "n")
        label_i = find("label", "name", "place", "locality", "verbatim_locality")
        points, outside = [], 0
        for row in rows:
            lat, lon = number(row[lat_i]), number(row[lon_i])
            if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
                continue
            if not (49.3 <= lat <= 50.3 and 5.6 <= lon <= 6.7):
                outside += 1
            value = number(row[value_i]) if value_i is not None else None
            label = str(row[label_i]).strip() if label_i is not None and row[label_i] is not None else ""
            points.append({"lat": round(lat, 5), "lon": round(lon, 5), "label": label[:160] or f"{lat:.3f}, {lon:.3f}",
                           "value": tidy(value)})
        if not points:
            raise Refusal("No row had valid lat and lon values.")
        view_id = save({"kind": "map", "title": title.strip(), "note": (note or "").strip(), "sql": statement,
                        "replace": replace, "pin": pin, "points": points, "role": role,
                        "value_label": (value_label or "Records").strip(), "unit": "records"})
        out = stored(view_id, "map", replace, pin)
        out.append(f"{len(points)} points.")
        if outside:
            out.append(f"{outside} points lie outside Luxembourg and its border area.")
        values = [p["value"] for p in points if p["value"] is not None]
        if values:
            out.append(f"{value_label}: total {say(sum(values))}, largest {say(max(values))}.")
            top = sorted((p for p in points if p["value"] is not None), key=lambda p: -p["value"])[:5]
            out.append("Largest points: " + "; ".join(f"{p['label']} ({say(p['value'])})" for p in top) + ".")
        return "\n".join(out)
    except Refusal as refusal:
        return f"Map not made: {refusal}"

def forecast(title: str, sql: str = "", to_year: int = 0, measure: str = "", label: str = "",
             role: str = "records", start_year: int = 0, note: str = "", place: str = "", species: str = "") -> str:
    """Forecast a yearly series of records, or its share of all records, up to 10 years ahead with an 80% prediction interval; stores a line chart of history and forecast and returns the marker and every number.

    Args:
        title: short chart title in sentence case, e.g. "Raccoon records per year, with a forecast to 2030".
        sql: one SELECT returning the year and the number of records that year, one row per year, e.g. SELECT strftime('%Y', e.event_date) AS year, COUNT(*) AS records FROM occurrence o JOIN taxon t ON t.id = o.taxon_id JOIN event e ON e.id = o.event_id WHERE t.scientific_name LIKE '%Procyon lotor%' GROUP BY 1 ORDER BY 1. For measure "share" a third column may give the denominator (default: all records that year).
        to_year: last year to forecast; at most 10 years after the last complete year (default 5 years ahead).
        measure: "share" forecasts the percentage of all records that year, which removes changes in how much people recorded; "records" forecasts the raw number of records. Leave empty. With species the tool always forecasts the share and ALSO returns the forecast in records per year (the share applied to the recent level of recording): report those record figures when the user asks for records. Only "raw" forces the raw record counts for a species, which is rarely useful. With sql the default is "records".
        label: name of the observed series, e.g. "Raccoon records".
        role: colour of the observed series: records, threatened or invasive.
        start_year: first year used for fitting; default the first year with records, at most the last 15 complete years.
        note: optional sentence put before the method in the line under the title.
        place: "" to show it in the chat only, "board" to pin it on the page, or the page chart it replaces: records_per_year or invasive_per_year.
        species: scientific name without author, e.g. "Procyon lotor". USE THIS for a forecast about one species and leave sql empty: the tool then builds the series itself from the sources that report the species steadily (most years, including the last one), and leaves out one-off surveys and monitoring programmes, which create artificial jumps. It reports which sources were used and left out.
    """
    import datetime
    import json
    import math
    import os
    import re
    import secrets
    import sqlite3
    import time

    page_elements = {'records_per_year': ('Notebook', 'chart', "bar chart 'Records per year, all species': all records per year since 1950"), 'invasive_per_year': ('Notebook', 'chart', "line chart 'Records of invasive species per year': records of species on the EU invasive list per year since 1950")}
    roles = ('records', 'threatened', 'invasive', 'context', 'forecast')

    class Refusal(Exception):
        """A message for the model: what was wrong and how to fix the call."""

    def query(sql, max_rows):
        statement = (sql or "").strip().rstrip(";").strip()
        if not re.match(r"(?is)^(select|with)\b", statement) or ";" in statement:
            raise Refusal("Only a single SELECT statement is allowed (no semicolon inside it).")
        path = os.getenv("LUX_DB", os.path.join("..", "..", "backend", "data", "LuxBiodiversity.db"))
        connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)   # read-only: nothing can be changed
        started = time.time()
        connection.set_progress_handler(lambda: 1 if time.time() - started > 20 else 0, 20000)
        try:
            cursor = connection.execute(statement)
            columns = [column[0] for column in cursor.description]
            rows = [list(row) for row in cursor.fetchmany(max_rows + 1)]
        except sqlite3.OperationalError as error:
            if "interrupted" in str(error):
                raise Refusal("The query ran longer than 20 seconds. Aggregate more or narrow it down.")
            raise Refusal(f"SQL error: {error}")
        except Exception as error:
            raise Refusal(f"SQL error: {error}")
        finally:
            connection.close()
        return statement, columns, rows

    def number(value):
        """A float, or None for NULL and text that is not a number."""
        if value is None or isinstance(value, bool):
            return None
        if isinstance(value, (int, float)):
            return float(value) if math.isfinite(value) else None
        try:
            parsed = float(str(value).strip())
            return parsed if math.isfinite(parsed) else None
        except ValueError:
            return None

    def tidy(value):
        """Numbers as stored in a view: whole numbers as int, others with 4 significant digits."""
        if value is None:
            return None
        if float(value).is_integer():
            return int(value)
        return float(f"{value:.4g}")

    def say(value):
        """A number as written to the model."""
        if value is None:
            return "none"
        value = tidy(value)
        return f"{value:,}" if isinstance(value, int) else f"{value:g}"

    def placement(place, kind):
        """(replace, pin) from the 'place' argument."""
        place = (place or "").strip().strip("'\"")
        if place in ("", "chat", "none"):
            return None, False
        if place in ("board", "page"):
            return None, True
        fitting = ", ".join(n for n, e in page_elements.items() if e[1] == kind)
        if place in page_elements:
            if page_elements[place][1] != kind:
                raise Refusal(f"'{place}' is a {page_elements[place][1]} of the page; "
                              + (f"a {kind} can replace: {fitting}." if fitting else
                                 f"no {kind} of the page can be replaced: use place 'board'."))
            return place, False
        raise Refusal(f"Unknown place '{place}'. Use '' (chat only), 'board' (pin it on the page)"
                      + (f" or one of: {fitting}." if fitting else f"; no {kind} of the page can be replaced."))

    def save(view):
        folder = os.getenv("LUX_VIEWS_DIR", os.path.join("..", "..", "backend", "data", "views"))
        os.makedirs(folder, exist_ok=True)
        view_id = secrets.token_hex(8)
        document = {"schema": "lux-view/1", "id": view_id, "kind": "chart", "title": "", "note": "",
                    "created": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                    "sql": "", "replace": None, "pin": False, "chart_type": None, "x": None, "x_kind": None,
                    "unit": "records", "series": [], "rows": [], "forecast": None, "points": [],
                    "value_label": None, "role": None}
        document.update(view)
        document["id"] = view_id
        target = os.path.join(folder, view_id + ".json")
        with open(target + ".tmp", "w", encoding="utf-8") as handle:
            json.dump(document, handle, ensure_ascii=False, default=str)
        os.replace(target + ".tmp", target)
        return view_id

    def stored(view_id, kind, replace, pin):
        lines = [f"Stored the {kind} as view {view_id}. Write this marker on a line of its own in your answer, "
                 f"where the {kind} belongs (the page draws the {kind} there and hides the marker):",
                 f"[[view:{view_id}]]"]
        if replace:
            screen, _, shows = page_elements[replace]
            lines.append(f"On the {screen} screen it stands in for the {shows} ('{replace}'); the user can restore "
                         f"the original.")
        elif pin:
            lines.append("It is also pinned on the board at the top of the Notebook screen.")
        else:
            lines.append("It shows in the chat; the user can put it on the Notebook screen with one click.")
        return lines
    try:
        steady_totals, sources_used, sources_left, steady_note = {}, [], [], ""
        species = (species or "").strip()
        if species:
            if not re.fullmatch(r"[A-Za-z][A-Za-z .×-]{2,60}", species):
                raise Refusal("species must be a scientific name such as Procyon lotor.")
            _, _, found = query(f"SELECT id FROM taxon WHERE scientific_name LIKE '{species}%'", 500)
            ids = ", ".join(str(int(r[0])) for r in found)
            if not ids:
                raise Refusal(f"No taxon named {species} in the database. Check the name with run_sql first.")
            _, _, per = query("SELECT CAST(strftime('%Y', e.event_date) AS INTEGER) AS year, o.dataset_id, d.dataset_name, COUNT(*) "
                              "FROM occurrence o JOIN event e ON e.id = o.event_id LEFT JOIN dataset d ON d.id = o.dataset_id "
                              f"WHERE o.taxon_id IN ({ids}) GROUP BY 1, 2", 20000)
            final = datetime.date.today().year - 1
            window = [y for y in range(final - 11, final + 1)]
            by_source, names = {}, {}
            for year, dataset, name, n in per:
                if year is None or dataset is None:
                    continue
                by_source.setdefault(int(dataset), {})[int(year)] = n
                names[int(dataset)] = name or f"dataset {dataset}"
            seen = [y for src in by_source.values() for y in src if y in window]
            if not seen:
                raise Refusal(f"No dated records of {species} in {window[0]}-{final}: nothing to forecast.")
            since = [y for y in window if y >= min(seen)]
            steady = [d for d, src in by_source.items()
                      if src.get(final) and sum(1 for y in since if src.get(y)) >= max(3, 0.6 * len(since))]
            total_of = lambda d: sum(by_source[d].get(y, 0) for y in since)
            if steady:
                sources_used = sorted(((total_of(d), names[d]) for d in steady), reverse=True)
                sources_left = sorted(((total_of(d), names[d]) for d in by_source if d not in steady and total_of(d)), reverse=True)
                chosen = ", ".join(str(d) for d in steady)
                sql = ("SELECT CAST(strftime('%Y', e.event_date) AS INTEGER) AS year, "
                       f"SUM(o.taxon_id IN ({ids})) AS records, COUNT(*) AS all_records_of_these_sources "
                       "FROM occurrence o JOIN event e ON e.id = o.event_id "
                       f"WHERE o.dataset_id IN ({chosen}) GROUP BY 1")
                if not start_year:
                    start_year = since[0]
                left_total = sum(n for n, _ in sources_left)
                steady_note = (f"Records from the {len(steady)} source{'s' if len(steady) != 1 else ''} that report it steadily"
                               + (f"; {len(sources_left)} one-off or interrupted source{'s' if len(sources_left) != 1 else ''} left out ({say(left_total)} records)" if sources_left else ""))
            else:
                sql = ("SELECT CAST(strftime('%Y', e.event_date) AS INTEGER) AS year, COUNT(*) AS records FROM occurrence o "
                       f"JOIN event e ON e.id = o.event_id WHERE o.taxon_id IN ({ids}) GROUP BY 1")
                steady_note = "No source reports it steadily, so all records are used"
        if not (sql or "").strip():
            raise Refusal("Give species (preferred) or sql.")
        measure = (measure or ("share" if (species or "").strip() else "records")).strip().lower()
        if (species or "").strip() and measure == "records":
            measure = "share"             # a species is always forecast as a share; the result is also given in records
        if measure == "raw":
            measure = "records"
        if measure in ("percent", "percentage", "proportion"):
            measure = "share"
        if measure not in ("records", "share"):
            raise Refusal("measure must be records or share.")
        role = (role or "records").strip().lower()
        if role not in ("records", "threatened", "invasive"):
            raise Refusal("role must be records, threatened or invasive.")
        if not (title or "").strip():
            raise Refusal("Give the chart a title.")
        replace, pin = placement(place, "chart")
        statement, columns, rows = query(sql, 400)
        if len(rows) > 400 or len(columns) < 2:
            raise Refusal("Return two columns, year and value, with one row per year (GROUP BY the year).")
        counts, denominators = {}, {}
        for row in rows:
            match = re.match(r"\s*(\d{4})", str(row[0]))
            if not match:
                if row[0] is None:
                    continue
                raise Refusal(f"The first column must be the year; got {row[0]!r}.")
            year = int(match.group(1))
            value = number(row[1])
            if value is not None and value < 0:
                raise Refusal("Values must not be negative.")
            counts[year] = counts.get(year, 0.0) + (value or 0.0)
            if measure == "share" and len(row) > 2 and number(row[2]):
                denominators[year] = denominators.get(year, 0.0) + number(row[2])
            if sources_used and len(row) > 2 and number(row[2]):
                steady_totals[year] = steady_totals.get(year, 0.0) + number(row[2])
        if not counts:
            raise Refusal("The query returned no years. Check the species name with run_sql first.")

        # all records per year: the default denominator, and the way to see an incomplete last year
        _, _, totals = query("SELECT CAST(strftime('%Y', e.event_date) AS INTEGER) AS year, COUNT(*) FROM occurrence o "
                             "JOIN event e ON e.id = o.event_id GROUP BY 1", 1000)
        all_records = {int(y): n for y, n in totals if y is not None}
        if steady_totals:                 # effort and completeness are judged on the same steady sources
            all_records = {int(y): n for y, n in steady_totals.items()}
        this_year = datetime.date.today().year
        data_end = max(all_records)
        excluded = []
        last_complete = min(this_year - 1, data_end)
        recent = sorted(all_records.get(data_end - k, 0) for k in (1, 2, 3))
        if data_end < this_year and all_records.get(data_end, 0) < 0.5 * recent[1]:
            last_complete = data_end - 1          # the export stops early in its last year
        later = {y for y in counts if y > last_complete} | set(range(last_complete + 1, min(data_end, this_year) + 1))
        for year in sorted(later):
            reason = ("the year is not over" if year >= this_year else "the data stop early in that year")
            so_far = say(counts.get(year, 0))
            excluded.append({"year": year, "reason": f"incomplete: {reason} ({so_far} so far)"})

        recorded = [y for y in counts if y <= last_complete and counts[y] > 0]
        if not recorded:
            raise Refusal("The series is zero in every complete year: there is nothing to forecast.")
        first = max(min(recorded), last_complete - 14)
        if start_year:
            first = max(int(start_year), 1900)
        years = list(range(first, last_complete + 1))
        if len(years) < 6:
            raise Refusal(f"Only {len(years)} complete year(s) of data ({first}-{last_complete}); a forecast needs "
                          f"at least 6. Describe the records instead, or chart them with make_chart.")
        observed = [counts.get(y, 0.0) for y in years]
        if sum(1 for v in observed if v > 0) < 3:
            raise Refusal(f"Records in fewer than 3 of the years {first}-{last_complete}: too sparse to forecast.")

        horizon = int(to_year) - last_complete if to_year else 5
        if horizon < 1:
            raise Refusal(f"to_year must be after {last_complete}, the last complete year.")
        capped = horizon > 10
        horizon = min(horizon, 10)

        # transformed scale: log(records + 1), or the logit of the share (0.5 added so zeros are allowed)
        if measure == "share":
            bases = []
            for y in years:
                base = denominators.get(y) or all_records.get(y, 0)
                if not base:
                    raise Refusal(f"No records at all in {y}, so no share: set start_year after it.")
                bases.append(base)
            values = [100.0 * c / b for c, b in zip(observed, bases)]
            z = [math.log((c + 0.5) / (b - c + 0.5)) for c, b in zip(observed, bases)]
            back = lambda v: 100.0 / (1.0 + math.exp(-v))
        else:
            values = observed
            z = [math.log1p(v) for v in observed]
            back = lambda v: max(0.0, math.expm1(v))

        # Exponential smoothing (ETS, additive errors, error-correction form) on the transformed scale: level
        # only, ETS(A,N,N), or with a damped trend, ETS(A,Ad,N); the trend is kept only when it lowers the AICc
        # (it costs three more parameters). For given alpha, beta, phi the one-step errors are affine in the
        # initial level and trend, so those come from least squares; alpha, beta, phi from a grid search.
        # Backtest on 300 species series (3 held-out years): level only had the 80% interval cover 82% of
        # the held-out years; a trend always kept covered 61% and was less accurate.
        def errors_from(level, trend, alpha, beta, phi):
            out = []
            for value in z:
                error = value - (level + phi * trend)
                out.append(error)
                level = level + phi * trend + alpha * error
                trend = phi * trend + beta * error
            return out, level, trend

        def fit(alpha, beta, phi, with_trend):
            base = errors_from(0.0, 0.0, alpha, beta, phi)[0]
            c1 = [e - b for e, b in zip(errors_from(1.0, 0.0, alpha, beta, phi)[0], base)]
            s11, r1 = sum(a * a for a in c1), -sum(a * e for a, e in zip(c1, base))
            level0, trend0 = (r1 / s11 if s11 > 1e-12 else z[0]), 0.0
            if with_trend:
                c2 = [e - b for e, b in zip(errors_from(0.0, 1.0, alpha, beta, phi)[0], base)]
                s12, s22 = sum(a * b for a, b in zip(c1, c2)), sum(b * b for b in c2)
                r2 = -sum(b * e for b, e in zip(c2, base))
                det = s11 * s22 - s12 * s12
                if abs(det) > 1e-12:
                    level0, trend0 = (r1 * s22 - r2 * s12) / det, (s11 * r2 - s12 * r1) / det
            errors, level, trend = errors_from(level0, trend0, alpha, beta, phi)
            return sum(e * e for e in errors), level, trend

        n = len(z)
        def aicc(sse, k):
            return n * math.log(max(sse, 1e-9) / n) + 2 * k + 2 * k * (k + 1) / (n - k - 1)
        best = None                       # (aicc, sse, level, trend, alpha, beta, phi, k)
        for a in range(1, 20):
            alpha = a / 20
            sse, level, trend = fit(alpha, 0.0, 1.0, False)
            if best is None or sse < best[1] - 1e-12:
                best = (aicc(sse, 2), sse, level, trend, alpha, 0.0, 1.0, 2)
        if n >= 8:                        # AICc of the damped trend needs n > 6; keep two degrees of freedom
            trended = None
            for a in range(1, 20):
                alpha = a / 20
                for share_of_alpha in (0.01, 0.05, 0.1, 0.2, 0.3, 0.5):
                    for phi in (0.8, 0.85, 0.9, 0.95, 0.98):
                        sse, level, trend = fit(alpha, alpha * share_of_alpha, phi, True)
                        if trended is None or sse < trended[1] - 1e-12:
                            trended = (aicc(sse, 5), sse, level, trend, alpha, alpha * share_of_alpha, phi, 5)
            if trended[0] < best[0]:
                best = trended
        _, sse, level, trend, alpha, beta, phi, k = best
        with_trend = k == 5
        sigma = math.sqrt(sse / max(2, n - k))
        z80 = 1.2816                      # 80% two-sided normal quantile

        unit_word = "% of all records" if measure == "share" else "records"
        rows_out = [{"year": y, "observed": tidy(round(v, 3) if measure == "share" else v)} for y, v in zip(years, values)]
        rows_out[-1].update(forecast=rows_out[-1]["observed"], lower=rows_out[-1]["observed"],
                            upper=rows_out[-1]["observed"])
        ahead, damped, spread, phi_j = [], 0.0, 0.0, 0.0
        for h in range(1, horizon + 1):
            damped += phi ** h
            if h > 1:
                phi_j += phi ** (h - 1)
                spread += (alpha + beta * phi_j) ** 2
            centre = level + damped * trend
            width = z80 * sigma * math.sqrt(1 + spread)
            point = [back(centre), back(centre - width), back(centre + width)]
            if measure == "share":
                point = [round(p, 3) for p in point]
            else:
                point = [round(p) for p in point]
            ahead.append((last_complete + h, *point))
            rows_out.append({"year": last_complete + h, "observed": None, "forecast": tidy(point[0]),
                             "lower": tidy(point[1]), "upper": tidy(point[2])})

        # Can this series carry a forecast at all? Two signs that it cannot: a sudden jump or drop between two
        # years (a dataset started or stopped contributing: a change in who recorded, not in the species), and
        # an interval so wide that the central value says nothing.
        jumps = []
        recent_pairs = list(zip(zip(years, observed, values), zip(years[1:], observed[1:], values[1:])))[-8:]
        for (y0, c0, v0), (y1, c1, v1) in recent_pairs:
            if measure == "share":            # a jump in the share, on years with enough records to mean something
                if max(c0, c1) < 30:
                    continue
                ratio = (v1 + 1e-9) / (v0 + 1e-9) if v0 > 0 else 99.0
                text = f"{y0} to {y1}: {v0:.3g}% to {v1:.3g}% of all records"
            else:
                ratio = (c1 + 10.0) / (c0 + 10.0)
                text = f"{y0} to {y1}: {say(c0)} to {say(c1)}"
            if ratio >= 5.0 or ratio <= 0.2:
                jumps.append(text)
        _, _, low_end, high_end = ahead[-1]
        too_wide = ((high_end + 1.0) / (low_end + 1.0) > 20.0 if measure == "records"
                    else high_end / max(low_end, 1e-9) > 20.0)
        unreliable = bool(jumps) or too_wide

        scale = "the logit of the share" if measure == "share" else "log(records + 1)"
        kind_of_model = ("exponential smoothing with a damped trend (the trend improved the fit, by AICc)"
                         if with_trend else
                         "exponential smoothing of the level (a trend did not improve the fit enough, by AICc)")
        method = f"{kind_of_model[0].upper()}{kind_of_model[1:]} on {scale}, fitted on {first}-{last_complete}"
        line = (f"{'Damped-trend' if with_trend else 'Level-only'} exponential smoothing on {scale}, fitted "
                f"{first}–{last_complete}, with an 80% prediction interval.")
        if excluded:
            line += " " + ", ".join(str(e["year"]) for e in excluded) + " left out (incomplete)."
        if unreliable:
            line += (" Low reliability: " + ("the series jumps between years (" + "; ".join(jumps[-2:]) + "), which usually "
                     "means a dataset started or stopped contributing" if jumps else "the interval is too wide to be useful") + ".")
        if steady_note:
            line = steady_note + ". " + line
        if (note or "").strip():
            line = note.strip().rstrip(".") + ". " + line
        observed_label = (label or "").strip() or ("Share of all records (%)" if measure == "share" else "Records")
        view_id = save({"kind": "chart", "title": title.strip(), "note": line, "sql": statement, "replace": replace,
                        "pin": pin, "chart_type": "line", "x": "year", "x_kind": "year",
                        "unit": "percent" if measure == "share" else "records",
                        "series": [{"key": "observed", "label": observed_label, "role": role},
                                   {"key": "forecast", "label": "Forecast", "role": "forecast"}],
                        "rows": rows_out,
                        "forecast": {"from": last_complete + 1, "lower": "lower", "upper": "upper", "level": 80,
                                     "method": method, "fitted": [first, last_complete], "excluded": excluded}})
        out = stored(view_id, "chart", replace, pin)
        out.append(f"Forecast of {observed_label} ({unit_word} per year).")
        out.append(f"Method: {method}; 80% prediction interval from the one-step errors. "
                   + (f"Parameters alpha {alpha:.2f}, beta {beta:.3f}, phi {phi:.2f}" if with_trend
                      else f"Smoothing alpha {alpha:.2f}") + f"; {len(years)} years fitted.")
        if not with_trend:
            out.append("Level only means the central forecast is flat at the current level: the records do not "
                       "support extrapolating a trend.")
        if sources_used:
            out.append("Sources used (they report it in most years, including the last complete one): "
                       + "; ".join(f"{name} ({say(n)} records)" for n, name in sources_used[:6]) + ".")
            if sources_left:
                out.append("Sources left out (one-off surveys, monitoring programmes or interrupted series, which would "
                           "create jumps): " + "; ".join(f"{name} ({say(n)})" for n, name in sources_left[:5])
                           + ("; and others" if len(sources_left) > 5 else "") + ". Say this plainly in the answer.")
            effort = [all_records.get(y, 0) for y in years]
            if effort[0] and effort[-1]:
                out.append(f"Recording effort of these sources (all species): {say(effort[0])} records in {years[0]}, "
                           f"{say(effort[-1])} in {years[-1]}. If it grew a lot, part of any rise is more recording: "
                           "offer the same forecast with measure \"share\" as a follow-up.")
        elif steady_note:
            out.append(steady_note + ".")
        for item in excluded:
            out.append(f"Left out {item['year']}: {item['reason']}.")
        if capped:
            out.append(f"The horizon was capped at 10 years ({last_complete + 10}).")
        out.append("Observed, last years: " + "; ".join(f"{y} {say(v)}" for y, v in list(zip(years, values))[-6:]) + ".")
        out.append(f"Forecast, central value and 80% interval ({unit_word}):")
        for year, centre, low, high in ahead:
            out.append(f"- {year}: {say(centre)} (80% interval {say(low)} to {say(high)})")
        if measure == "share" and steady_totals:
            level = [all_records.get(y, 0) for y in years[-3:]]
            effort_now = sum(level) / max(1, len(level))
            out.append(f"In records: these sources made about {say(round(effort_now))} records a year (all species) in "
                       f"{years[-3]}-{years[-1]}. If they keep that level, the forecast means, per year:")
            for year, centre, low, high in ahead:
                out.append(f"- {year}: about {say(round(centre * effort_now / 100))} records "
                           f"({say(round(low * effort_now / 100))} to {say(round(high * effort_now / 100))})")
            out.append("Give the answer in records (these figures), say it is the share that was forecast, and that a flat "
                       "share means the species is recorded about as often as before relative to everything else.")
        if unreliable:
            out.append("RELIABILITY: LOW. Do NOT present the central value as a forecast. Lead your answer with the "
                       "fact that these records cannot support a forecast, and why:")
            if jumps and steady_totals:
                out.append("- Sudden changes between years, within sources that report steadily: " + "; ".join(jumps)
                           + ". So this is not a survey starting or stopping: the species itself is being recorded far "
                           "more (or less) often than a year before, typically a species that has only just arrived and "
                           "is still spreading. A few years of explosive change cannot be extrapolated: say that it is "
                           "rising fast, give the observed figures, and that no model can say where it levels off.")
            elif jumps:
                out.append("- Sudden changes between years: " + "; ".join(jumps) + ". A jump like this is almost always "
                           "a dataset (a monitoring programme, a camera-trap survey) starting or stopping, or not yet "
                           "published for the latest year. Before answering, run_sql the same series grouped by year and "
                           "d.dataset_name to see which dataset it is, and name it.")
            if too_wide:
                out.append(f"- The 80% interval for {ahead[-1][0]} runs from {say(low_end)} to {say(high_end)}: too wide to "
                           "be useful.")
            out.append("Then give what the data can support instead: the same forecast on the 2 km squares occupied per "
                       "year (COUNT(DISTINCT square), less sensitive to one programme), or restricted to the datasets "
                       "present in every year, or with measure \"share\". Offer these as the follow-up questions.")
        out.append("Describe it honestly: it projects how many records would be made if people keep recording as in "
                   "recent years, not how many animals or plants there are. Give the interval, name the method in "
                   "plain words and say which year was left out.")
        return "\n".join(out)
    except Refusal as refusal:
        return f"No forecast: {refusal}"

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

