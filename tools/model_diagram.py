"""Draw the UML class diagram of the app's real domain model, and describe the three models as JSON.

Everything is read from the models built by ``app/build_app.py`` (domain model, GUI model, agent); nothing
is listed by hand here except where the core classes sit on the drawing.

Writes, for the About page (explorer/static/about.html):

    explorer/static/model/class-diagram.svg   the class diagram (self-contained SVG)
    explorer/static/model/model.json          classes, attributes, enumerations, associations, screens, agent, counts

Run from the repository root::

    .venv/bin/python tools/model_diagram.py
"""
from __future__ import annotations

import json
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
import build_app  # noqa: E402

OUT = ROOT / "explorer" / "static" / "model"

# the app's palette
INK, MUTED, LINE, EDGE, MOSS, MOSS_SOFT, GROUND = "#14211d", "#55635d", "#c9d3cb", "#7d9084", "#2f6b4f", "#dbe8df", "#e8ede7"
FONT = "'Public Sans', system-ui, -apple-system, 'Segoe UI', sans-serif"

BOX_W, HEAD_H, ROW_H, PAD = 210, 30, 18, 8
MAX_ATTRIBUTES = 8          # a class with more than this (plus one) shows the first 8 and "+ N more"
MAX_LITERALS = 6
# where the Darwin Core classes sit: (column x, top y). A class not listed here is placed in a row below.
CORE_POSITIONS = {
    "ConservationStatus": (20, 40), "Taxon": (365, 40), "Dataset": (365, 190),
    "Occurrence": (665, 70), "Multimedia": (665, 340), "Event": (965, 40), "Location": (965, 236),
}
WIDTH = 1195


# --------------------------------------------------------------------------
# The models as plain data
# --------------------------------------------------------------------------
def type_name(t) -> str:
    return getattr(t, "name", str(t))


def in_order(elements):
    """BESSER keeps attributes in a set; their creation time gives back the order they were declared in."""
    return sorted(elements, key=lambda e: (str(getattr(e, "timestamp", "")), e.name))


def multiplicity(m) -> str:
    high = "*" if m.max >= 9999 else str(m.max)
    if m.min == 0 and high == "*":
        return "*"
    return high if str(m.min) == high else f"{m.min}..{high}"


def describe_domain(model) -> dict:
    classes = []
    for cls in sorted(model.get_classes(), key=lambda c: c.name):
        description = cls.metadata.description if cls.metadata and cls.metadata.description else ""
        classes.append({
            "name": cls.name, "description": description,
            "derived": "Derived from the occurrences" in description,
            "attributes": [{"name": a.name, "type": type_name(a.type), "optional": bool(a.is_optional)}
                           for a in in_order(cls.attributes)]})
    enumerations = [{"name": e.name, "literals": sorted(literal.name for literal in e.literals)}
                    for e in sorted(model.get_enumerations(), key=lambda e: e.name)]
    associations = []
    for association in sorted(model.associations, key=lambda a: a.name):
        associations.append({"name": association.name, "ends": [
            {"class": end.type.name, "role": end.name, "multiplicity": multiplicity(end.multiplicity)}
            for end in sorted(association.ends, key=lambda e: e.type.name)]})
    constraints = [{"name": c.name, "class": c.context.name, "expression": c.expression}
                   for c in sorted(model.constraints, key=lambda c: c.name)]
    return {"name": model.name, "classes": classes, "enumerations": enumerations, "associations": associations,
            "constraints": constraints,
            "counts": {"classes": len(classes), "core_classes": sum(not c["derived"] for c in classes),
                       "derived_classes": sum(c["derived"] for c in classes),
                       "attributes": sum(len(c["attributes"]) for c in classes),
                       "associations": len(associations), "enumerations": len(enumerations),
                       "literals": sum(len(e["literals"]) for e in enumerations),
                       "constraints": len(constraints)}}


def describe_gui(gui) -> dict:
    words = {"MetricCard": "key figure", "BarChart": "bar chart", "LineChart": "line chart", "Table": "table",
             "AgentComponent": "assistant panel", "Menu": "menu"}

    def walk(element, found):
        kind = type(element).__name__
        if kind == "ViewContainer":
            for child in sorted(element.view_elements, key=lambda e: getattr(e, "display_order", 0)):
                walk(child, found)
        elif kind == "EmbeddedContent":
            found.append("hand-written page " + str(element.source).split("?")[0].rstrip("/").split("/")[-1]
                         .replace("explorer", "index.html"))
        elif kind in words:
            found.append(words[kind])

    screens = []
    for module in gui.modules:
        for screen in module.screens:
            found: list[str] = []
            for element in sorted(screen.view_elements, key=lambda e: getattr(e, "display_order", 0)):
                walk(element, found)
            contains = []
            for word in dict.fromkeys(found):
                n = found.count(word)
                contains.append(word if n == 1 else f"{n} {word}s")
            screens.append({"name": screen.name, "route": screen.route_path, "description": screen.description,
                            "main": bool(screen.is_main_page), "contains": contains,
                            "embedded": any(w.startswith("hand-written page") for w in found)})
    order = {"/": 0, "/introduce": 1, "/map": 2, "/overview": 3, "/about": 4}
    screens.sort(key=lambda s: order.get(s["route"], 9))
    return {"name": gui.name, "screens": screens,
            "counts": {"screens": len(screens), "embedded_screens": sum(s["embedded"] for s in screens),
                       "modelled_screens": sum(not s["embedded"] for s in screens)}}


def describe_agent(agent) -> dict:
    first_line = lambda text: " ".join((text or "").split())
    states = [{"name": s.name, "kind": "reasoning" if type(s).__name__ == "ReasoningState" else "state",
               "initial": bool(getattr(s, "initial", False))} for s in agent.states]
    reasoning = next((s for s in agent.states if type(s).__name__ == "ReasoningState"), None)
    return {"name": agent.name, "states": states,
            "tools": [{"name": t.name, "description": first_line(t.description)} for t in agent.tools],
            "skills": [{"name": s.name, "description": first_line(s.description)} for s in agent.skills],
            "llm": {"model": build_app.OPENAI_MODEL, "provider": "OpenAI",
                    "parameters": dict(build_app.OPENAI_PARAMETERS)},
            "max_steps": getattr(reasoning, "max_steps", None),
            "counts": {"states": len(states), "tools": len(agent.tools), "skills": len(agent.skills)}}


# --------------------------------------------------------------------------
# The drawing
# --------------------------------------------------------------------------
def fit(text: str, width: float, size: float) -> str:
    room = int(width / (size * 0.54))
    return text if len(text) <= room else text[:room - 1] + "…"


def class_rows(cls: dict) -> list[str]:
    attributes = [f"{a['name']}: {a['type']}" for a in cls["attributes"]]
    if len(attributes) > MAX_ATTRIBUTES + 1:
        return attributes[:MAX_ATTRIBUTES] + [f"+ {len(attributes) - MAX_ATTRIBUTES} more"]
    return attributes


def box_height(rows: int, head: int = HEAD_H) -> int:
    return head + PAD + rows * ROW_H + PAD - 4


def draw_box(x, y, w, title, rows, *, quiet=False, stereotype=None, row_h=ROW_H) -> str:
    head = HEAD_H + (10 if stereotype else 0)
    h = head + PAD + len(rows) * row_h + PAD - 4
    fill, text, edge = (MOSS_SOFT, INK, LINE) if quiet else (MOSS, "#ffffff", EDGE)
    if stereotype:
        fill, text, edge = "#ffffff", INK, EDGE
    out = [f'<g><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="3" fill="#ffffff" stroke="{edge}"/>',
           f'<path d="M{x + 3} {y + 0.5} H{x + w - 3} a2.5 2.5 0 0 1 2.5 2.5 V{y + head} H{x + 0.5} V{y + 3} '
           f'a2.5 2.5 0 0 1 2.5 -2.5 Z" fill="{fill}"/>',
           f'<line x1="{x}" y1="{y + head}" x2="{x + w}" y2="{y + head}" stroke="{edge}"/>']
    if stereotype:
        out.append(f'<text x="{x + w / 2}" y="{y + 15}" text-anchor="middle" font-size="10" fill="{MUTED}">'
                   f'«{stereotype}»</text>')
        out.append(f'<text x="{x + w / 2}" y="{y + 31}" text-anchor="middle" font-size="12.5" font-weight="700" '
                   f'fill="{text}">{escape(fit(title, w - 12, 12.5))}</text>')
    else:
        out.append(f'<text x="{x + w / 2}" y="{y + 20}" text-anchor="middle" font-size="13.5" font-weight="700" '
                   f'fill="{text}">{escape(fit(title, w - 12, 13.5))}</text>')
    for index, row in enumerate(rows):
        more = row.startswith("+ ") and row.endswith(" more")
        out.append(f'<text x="{x + 9}" y="{y + head + PAD + 9 + index * row_h}" font-size="11" '
                   f'fill="{MUTED if more else INK}"{" font-style=\"italic\"" if more else ""}>'
                   f'{escape(fit(row, w - 18, 11))}</text>')
    out.append("</g>")
    return "\n".join(out)


def draw_association(association: dict, boxes: dict) -> str:
    """A straight line between two boxes; at each end the role name and multiplicity of the class at that end."""
    a, b = association["ends"]
    if a["class"] not in boxes or b["class"] not in boxes:
        return ""
    (ax, ay, aw, ah), (bx, by, bw, bh) = boxes[a["class"]], boxes[b["class"]]
    label = lambda end: f'{escape(end["role"])} <tspan font-weight="700">{end["multiplicity"]}</tspan>'
    top, bottom = max(ay, by), min(ay + ah, by + bh)
    out = []
    if bottom - top >= 16:                       # side by side: a horizontal line
        if ax > bx:
            a, b, (ax, ay, aw, ah), (bx, by, bw, bh) = b, a, (bx, by, bw, bh), (ax, ay, aw, ah)
        y = round((top + bottom) / 2)
        out.append(f'<line x1="{ax + aw}" y1="{y}" x2="{bx}" y2="{y}" stroke="{EDGE}" stroke-width="1.5"/>')
        out.append(f'<text x="{ax + aw + 6}" y="{y - 6}" font-size="10.5" fill="{INK}">{label(a)}</text>')
        out.append(f'<text x="{bx - 6}" y="{y + 14}" text-anchor="end" font-size="10.5" fill="{INK}">{label(b)}</text>')
    else:                                        # one above the other: a vertical line
        if ay > by:
            a, b, (ax, ay, aw, ah), (bx, by, bw, bh) = b, a, (bx, by, bw, bh), (ax, ay, aw, ah)
        x = round((max(ax, bx) + min(ax + aw, bx + bw)) / 2)
        out.append(f'<line x1="{x}" y1="{ay + ah}" x2="{x}" y2="{by}" stroke="{EDGE}" stroke-width="1.5"/>')
        out.append(f'<text x="{x - 7}" y="{ay + ah + 15}" text-anchor="end" font-size="10.5" fill="{INK}">{label(a)}</text>')
        out.append(f'<text x="{x + 7}" y="{by - 8}" font-size="10.5" fill="{INK}">{label(b)}</text>')
    return "\n".join(out)


def draw(domain: dict) -> str:
    by_name = {c["name"]: c for c in domain["classes"]}
    core = [c for c in domain["classes"] if not c["derived"]]
    derived = [c for c in domain["classes"] if c["derived"]]
    parts, boxes = [], {}

    # core classes: hand-tuned places, anything new in a row underneath
    y_core_end = 0
    spare_x = 20
    for cls in core:
        rows = class_rows(cls)
        if cls["name"] in CORE_POSITIONS:
            x, y = CORE_POSITIONS[cls["name"]]
        else:
            x, y = spare_x, 340
            spare_x += BOX_W + 20
        boxes[cls["name"]] = (x, y, BOX_W, box_height(len(rows)))
        y_core_end = max(y_core_end, y + box_height(len(rows)))
    lines = [draw_association(a, boxes) for a in domain["associations"]]
    parts += [line for line in lines if line]
    parts += [draw_box(*boxes[c["name"]][:3], c["name"], class_rows(c)) for c in core]

    # enumerations: one row
    y = y_core_end + 44
    parts.append(f'<text x="20" y="{y - 12}" font-size="12.5" font-weight="700" fill="{INK}">Enumerations'
                 f'<tspan font-weight="400" fill="{MUTED}">  the allowed values of an attribute, read from the data</tspan></text>')
    count = max(len(domain["enumerations"]), 1)
    gap = 12
    enum_w = (WIDTH - 40 - gap * (count - 1)) / count
    enum_h = 0
    for index, enumeration in enumerate(domain["enumerations"]):
        literals = enumeration["literals"]
        rows = literals if len(literals) <= MAX_LITERALS + 1 else literals[:MAX_LITERALS] + [f"+ {len(literals) - MAX_LITERALS} more"]
        parts.append(draw_box(round(20 + index * (enum_w + gap), 1), y, round(enum_w, 1), enumeration["name"], rows,
                              stereotype="enumeration", row_h=16))
        enum_h = max(enum_h, HEAD_H + 10 + PAD + len(rows) * 16 + PAD - 4)
    y += enum_h

    # derived tables: a quieter group
    y += 34
    count = max(len(derived), 1)
    gap = (WIDTH - 80 - BOX_W * count) / max(count - 1, 1)
    group_h = max((box_height(len(class_rows(c))) for c in derived), default=0) + 62
    parts.append(f'<rect x="20" y="{y}" width="{WIDTH - 40}" height="{group_h}" rx="4" fill="{GROUND}" fill-opacity="0.55" '
                 f'stroke="{LINE}" stroke-dasharray="5 4"/>')
    parts.append(f'<text x="40" y="{y + 24}" font-size="12.5" font-weight="700" fill="{INK}">Derived tables'
                 f'<tspan font-weight="400" fill="{MUTED}">  summary classes added for the screens and the assistant; '
                 f'computed from the occurrences, not imported</tspan></text>')
    for index, cls in enumerate(derived):
        parts.append(draw_box(round(40 + index * (BOX_W + gap)), y + 40, BOX_W, cls["name"], class_rows(cls), quiet=True))
    height = y + group_h + 20

    counts = domain["counts"]
    title = f"UML class diagram of the {domain['name']} domain model"
    desc = (f"{counts['classes']} classes, {counts['attributes']} attributes, {counts['associations']} associations and "
            f"{counts['enumerations']} enumerations. Core Darwin Core classes: "
            + ", ".join(c["name"] for c in core) + ". "
            + " ".join(f"{a['ends'][0]['class']} ({a['ends'][0]['multiplicity']}) is linked to {a['ends'][1]['class']} "
                       f"({a['ends'][1]['multiplicity']})." for a in domain["associations"])
            + " Derived summary classes, not linked to the others: " + ", ".join(c["name"] for c in derived) + ".")
    assert by_name
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {round(height)}" width="{WIDTH}" '
            f'height="{round(height)}" role="img" aria-labelledby="cd-title cd-desc" font-family="{FONT}">\n'
            f'<title id="cd-title">{escape(title)}</title>\n<desc id="cd-desc">{escape(desc)}</desc>\n'
            f'<rect width="{WIDTH}" height="{round(height)}" fill="#ffffff"/>\n'
            f'<text x="20" y="24" font-size="12.5" font-weight="700" fill="{INK}">Darwin Core classes'
            f'<tspan font-weight="400" fill="{MUTED}">  imported from the archives; a line is an association, with the role '
            f'name and multiplicity at each end (* = many)</tspan></text>\n'
            + "\n".join(parts) + "\n</svg>\n")


def main() -> None:
    domain_model, classes = build_app.build_domain_model()
    domain = describe_domain(domain_model)
    document = {"source": "app/build_app.py", "domain": domain,
                "gui": describe_gui(build_app.build_gui_model(classes)),
                "agent": describe_agent(build_app.build_agent(domain_model))}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "class-diagram.svg").write_text(draw(domain), encoding="utf-8")
    (OUT / "model.json").write_text(json.dumps(document, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    # the editor project file (written by app/export_project.py), so the About page can offer it for download
    project = ROOT / "editor" / "lux_species_explorer.project.json"
    if project.exists():
        (OUT / project.name).write_bytes(project.read_bytes())
    print("Wrote", OUT / "class-diagram.svg", "and", OUT / "model.json")
    print("domain:", domain["counts"], "| gui:", document["gui"]["counts"], "| agent:", document["agent"]["counts"])


if __name__ == "__main__":
    main()
