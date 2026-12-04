"""Write the application's models as one BESSER project, importable in the
web editor (File > Import > Project file):

    editor/lux_species_explorer.project.py    B-UML project (class diagram, GUI, agent)
    editor/lux_species_explorer.project.json  the same, as the editor's project JSON

Run from the repository root:  .venv/bin/python app/export_project.py
"""
import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))

from besser.BUML.metamodel.project import Project  # noqa: E402
from besser.utilities.buml_code_builder import project_to_code  # noqa: E402
from besser.utilities.web_modeling_editor.backend.services.converters.buml_to_json.project_converter import (  # noqa: E402
    project_to_json,
)
from besser.utilities.web_modeling_editor.backend.services.converters.json_to_buml.agent_diagram_processor import (  # noqa: E402
    process_agent_diagram,
)

from build_app import build_agent, build_domain_model, build_gui_model  # noqa: E402


# --------------------------------------------------------------------------
# Agent diagram: complete what BESSER's converter wrote, from the agent itself
# --------------------------------------------------------------------------
# In the editor's format the states and transitions are on the canvas (model.elements,
# model.relationships) and the LLMs, tools and skills are in model.components (no position: the
# editor lists them in the agent's side panels). The agent takes its name from the diagram title.
REASONING_FIELDS = ("max_steps", "enable_task_planning", "stream_steps", "system_prompt", "fallback_message")


def _component(components: dict, kind: str, name: str) -> dict:
    """The component of that type and name, created when the converter did not write it."""
    for component in components.values():
        if component.get("type") == kind and component.get("name") == name:
            return component
    component_id = str(uuid.uuid4())
    components[component_id] = {"id": component_id, "name": name, "type": kind, "owner": None}
    return components[component_id]


def _point(x: float, y: float) -> dict:
    return {"x": x, "y": y}


def _route(relationship: dict, source_side: str, target_side: str, path: list[dict]) -> None:
    """Give a transition its path, with the bounds and end points the converter's format uses."""
    xs, ys = [p["x"] for p in path], [p["y"] for p in path]
    relationship["path"] = path
    relationship["bounds"] = {"x": min(xs), "y": min(ys), "width": max(max(xs) - min(xs), 1),
                              "height": max(max(ys) - min(ys), 1)}
    for end, side, point in (("source", source_side, path[0]), ("target", target_side, path[-1])):
        relationship[end]["direction"] = side
        relationship[end]["bounds"] = {"x": point["x"], "y": point["y"], "width": 0, "height": 0}
    relationship["isManuallyLayouted"] = False


def _lay_out(model: dict) -> None:
    """States in one row, left to right from the initial one; transitions to the right along the
    middle, transitions back to the left below the row, each on its own level."""
    elements, relationships = model["elements"], model["relationships"]
    states = [e for e in elements.values() if e.get("type") in ("AgentState", "AgentReasoningState")]
    initial_node = next((e for e in elements.values() if e.get("type") == "StateInitialNode"), None)
    first = next((r["target"]["element"] for r in relationships.values()
                  if r.get("type") == "AgentStateTransitionInit"), None)
    states.sort(key=lambda state: state["id"] != first)          # the initial state first, the rest in order
    middle, x, gap = 0, 0, 320                                    # gap: room for the event name on the arrow
    if initial_node:
        initial_node["bounds"] = {"x": x, "y": middle - 22.5, "width": 45, "height": 45}
        x += 45 + 120
    for state in states:
        bounds = state["bounds"]
        bounds["x"], bounds["y"] = x, middle - bounds["height"] / 2
        x += bounds["width"] + gap
    column = {state["id"]: index for index, state in enumerate(states)}
    lowest = max((s["bounds"]["y"] + s["bounds"]["height"] for s in states), default=0)
    back = 0
    for relationship in relationships.values():
        source, target = elements.get(relationship["source"]["element"]), elements.get(relationship["target"]["element"])
        if not source or not target:
            continue
        s, t = source["bounds"], target["bounds"]
        if relationship.get("type") == "AgentStateTransitionInit" or column.get(source["id"], -1) < column.get(target["id"], -1):
            _route(relationship, "Right", "Left", [_point(s["x"] + s["width"], middle), _point(t["x"], middle)])
        else:
            back += 1
            level = lowest + 60 * back
            from_x, to_x = s["x"] + s["width"] / 2, t["x"] + t["width"] / 2
            _route(relationship, "Down", "Down", [_point(from_x, s["y"] + s["height"]), _point(from_x, level),
                                                  _point(to_x, level), _point(to_x, t["y"] + t["height"])])
    boxes = [e["bounds"] for e in elements.values()] + [r["bounds"] for r in relationships.values() if "bounds" in r]
    model["size"] = {"width": max(b["x"] + b["width"] for b in boxes) + 80,
                     "height": max(b["y"] + b["height"] for b in boxes) - min(b["y"] for b in boxes) + 80}


def complete_agent_diagram(diagram: dict, agent) -> None:
    """Make the editor's agent diagram carry the whole agent: its name, every LLM, tool and skill
    with its content, and each reasoning state's settings; then lay it out."""
    diagram["title"] = agent.name          # the editor names the agent after the diagram
    model = diagram["model"]
    components = model.setdefault("components", {})
    for llm in agent.llms:
        component = _component(components, "AgentLLM", llm.name)
        provider = type(llm).__name__.removeprefix("LLM").lower()          # LLMOpenAI -> openai
        component.update(provider=component.get("provider") or provider, parameters=dict(llm.parameters or {}),
                         num_previous_messages=llm.num_previous_messages, global_context=llm.global_context)
    for tool in agent.tools:
        _component(components, "AgentTool", tool.name).update(description=tool.description or "", code=tool.code or "")
    for skill in agent.skills:
        _component(components, "AgentSkill", skill.name).update(content=skill.content or "",
                                                               description=skill.description)
    by_name = {e.get("name"): e for e in model["elements"].values()
               if e.get("type") in ("AgentState", "AgentReasoningState")}
    for state in agent.states:
        element = by_name[state.name]      # KeyError: the converter lost a state, nothing to complete
        if type(state).__name__ == "ReasoningState":
            if element["type"] == "AgentState":
                element["stateType"] = "reasoning"
            llm = state.llm if isinstance(state.llm, str) or state.llm is None else state.llm.name
            if llm:
                element["llm_name"] = llm
            element.update({field: getattr(state, field) for field in REASONING_FIELDS})
    # the converter writes the arrow from the initial node twice: keep one
    seen_initial = False
    for relationship_id, relationship in list(model["relationships"].items()):
        if relationship.get("type") == "AgentStateTransitionInit":
            if seen_initial:
                del model["relationships"][relationship_id]
            seen_initial = True
    if agent.llms and not model.get("config", {}).get("default_llm_name"):
        model.setdefault("config", {})["default_llm_name"] = agent.llms[0].name
    _lay_out(model)


def check_agent_diagram(diagram: dict, agent) -> None:
    """Read the diagram back with the editor backend's own importer and compare with the agent."""
    back = process_agent_diagram(json.loads(json.dumps(diagram)), warnings=[])

    def summary(a) -> dict:
        return {
            "name": a.name,
            "llms": [(type(m).__name__, m.name, m.parameters, m.num_previous_messages) for m in a.llms],
            "tools": [(t.name, t.description, t.code) for t in a.tools],
            "skills": [(k.name, k.description, k.content) for k in a.skills],
            "states": [(type(s).__name__, s.name, s.initial,
                        [getattr(s, f, None) for f in ("llm",) + REASONING_FIELDS],
                        [(type(t.event).__name__ if t.event else None, t.is_auto(), len(t.conditions or []),
                          t.dest.name) for t in s.transitions]) for s in a.states],
        }
    expected, found = summary(agent), summary(back)
    different = [key for key in expected if expected[key] != found[key]]
    assert not different, f"agent diagram does not read back as the agent: {different}"

if __name__ == "__main__":
    domain_model, classes = build_domain_model()
    from besser.BUML.metamodel.structural import Metadata
    agent = build_agent(domain_model)
    project = Project(name="Luxembourg_species_explorer", owner="Open Data x Biodiversity Hackathon",
                      models=[domain_model, build_gui_model(classes), agent],
                      metadata=Metadata(description="Luxembourg species explorer: model imported from Darwin "
                                                    "Core Archives, with its GUI and its agent"))
    out = ROOT / "editor"
    out.mkdir(exist_ok=True)
    code_path = out / "lux_species_explorer.project.py"
    project_to_code(project, str(code_path))
    warnings: list[str] = []
    parsed = project_to_json(code_path.read_text(encoding="utf-8"), warnings)
    agent_diagrams = [d for d in parsed["diagrams"].get("AgentDiagram", []) if (d.get("model") or {}).get("elements")]
    assert len(agent_diagrams) == 1, "expected the project's one agent diagram"
    complete_agent_diagram(agent_diagrams[0], agent)
    check_agent_diagram(agent_diagrams[0], agent)
    exported = {"project": parsed, "exportedAt": datetime.now(timezone.utc).isoformat(), "version": "2.0.0"}
    json_path = out / "lux_species_explorer.project.json"
    json_path.write_text(json.dumps(exported, indent=2, ensure_ascii=False), encoding="utf-8")
    for kind, diagrams in parsed.get("diagrams", {}).items():
        for diagram in diagrams:
            model = diagram.get("model") or {}
            size = len(model.get("elements", {})) or len(model.get("pages", []))
            if size:
                extra = ""
                if kind == "AgentDiagram":
                    kinds = [c["type"].removeprefix("Agent") + " " + c["name"] for c in model.get("components", {}).values()]
                    extra = f", {len(model.get('relationships', {}))} transitions; components: {', '.join(kinds)}"
                print(f"  {kind}: {diagram.get('title')} ({size} elements or pages{extra})")
    for warning in warnings:
        print("  warning:", warning)
    print("Agent diagram read back with BESSER's importer: same agent as build_agent")
    print("Wrote", code_path.name, "and", json_path.name)
