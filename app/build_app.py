"""The whole application as BESSER models: domain model + GUI model + agent.

It takes the domain model the importer produced (``out/lux/model.py``), adds
small summary classes for the screens and the assistant, describes the screens as a
BESSER ``GUIModel`` and the assistant as a BESSER ``Agent``, and generates the
full web application (React frontend, FastAPI backend, agent) with
``WebAppGenerator``.

Run from the repository root::

    .venv/bin/python app/build_app.py            # writes out/app/
    .venv/bin/python dwca_load.py out/lux/mapping.json out/app/backend
    .venv/bin/python app/fill_summaries.py out/app/backend
"""
from __future__ import annotations

import runpy
import sys
from pathlib import Path

from besser.BUML.metamodel.gui import (
    AgentComponent, BarChart, EmbeddedContent, DataBinding, FieldColumn, GUIModel, Layout, LayoutType, LineChart,
    Menu, MenuItem, Color, MetricCard, Module, Screen, Series, Size, Styling, Table, Text, ViewContainer,
)
from besser.BUML.metamodel.gui.binding import DataAggregation
from besser.BUML.metamodel.state_machine.agent import Agent
from besser.BUML.metamodel.structural import (
    BooleanType, Class, DomainModel, FloatType, IntegerType, Metadata, Property, StringType,
)

ROOT = Path(__file__).resolve().parent.parent
# the hand-written pages the Explorer and Species Invader screens embed, served by the backend (see explorer/app.py)
EXPLORER_URL = "http://localhost:8000/explorer/"
INTRODUCE_URL = "http://localhost:8000/explorer/introduce.html"
HOME_URL = "http://localhost:8000/explorer/home.html"
ABOUT_URL = "http://localhost:8000/explorer/about.html"


# --------------------------------------------------------------------------
# Domain model: the imported one, plus summary classes for the screens
# --------------------------------------------------------------------------
def build_domain_model() -> tuple[DomainModel, dict[str, Class]]:
    model: DomainModel = runpy.run_path(str(ROOT / "out" / "lux" / "model.py"))["domain_model"]

    def summary(name: str, description: str, attributes: list[tuple[str, object]]) -> Class:
        return Class(name=name, attributes={Property(name=n, type=t) for n, t in attributes},
                     metadata=Metadata(description=description + " Derived from the occurrences; filled by "
                                                                 "app/fill_summaries.py."))

    year = summary("YearSummary", "Records per year.", [
        ("year", StringType), ("records", IntegerType), ("threatened_records", IntegerType),
        ("invasive_records", IntegerType)])
    cell = summary("MapCell", "Records in a square of about 2 km.", [
        ("label", StringType), ("latitude", FloatType), ("longitude", FloatType), ("records", IntegerType),
        ("threatened_records", IntegerType), ("invasive_records", IntegerType)])
    species = summary("SpeciesAtRisk", "A threatened, protected or invasive taxon with its number of records.", [
        ("scientific_name", StringType), ("kingdom", StringType), ("red_list_category", StringType),
        ("threatened", StringType), ("invasive", StringType), ("legally_protected", StringType),   # "yes" / "no"
        ("status", StringType),   # the three flags in words, e.g. "Threatened (EN, VU) · protected"
        ("records", IntegerType), ("squares_occupied", IntegerType), ("individuals_counted", IntegerType),
        ("records_with_count", IntegerType), ("last_year", IntegerType)])
    # KingdomSummary, DatasetSummary and MapCell are not on a screen: the assistant reads them as ready-made summaries
    group = summary("KingdomSummary", "Records per kingdom.", [
        ("kingdom", StringType), ("records", IntegerType), ("taxa", IntegerType)])
    datasets = summary("DatasetSummary", "A dataset inside the archives, with its number of records.", [
        ("dataset_name", StringType), ("records", IntegerType), ("first_year", IntegerType),
        ("last_year", IntegerType)])
    for cls in (year, cell, species, group, datasets):
        model.add_type(cls)
    assert model.validate()["success"]
    classes = {c.name: c for c in model.get_classes()}
    return model, classes


def attr(cls: Class, name: str) -> Property:
    return next(a for a in cls.attributes if a.name == name)


# --------------------------------------------------------------------------
# GUI model
# --------------------------------------------------------------------------
# Page look, addressed by the names of the GUI elements (each becomes an id).
# Web fonts of the design; build_app adds this link to the generated index.html.
FONTS_URL = ("https://fonts.googleapis.com/css2?family=Newsreader:ital,wght@0,500;1,400;1,500"
             "&family=Public+Sans:wght@400;500;600;700&display=swap")

STYLESHEET = """
/* Field-record look: lichen ground, white sheets, moss for records, rowan red for threatened, amber for invasive.
   Layout: content on the left, the assistant docked on the right of every screen. */
:root { --ink: #14211d; --muted: #55635d; --ground: #e8ede7; --sheet: #ffffff; --line: #c9d3cb;
        --moss: #2f6b4f; --moss-soft: #dbe8df; --rowan: #b3261e; --amber: #a86a12;
        --ui: 'Public Sans', system-ui, -apple-system, 'Segoe UI', sans-serif;
        --species: 'Newsreader', Georgia, 'Times New Roman', serif; --bar: 56px; --panel: 420px; }
body { margin: 0; background: var(--ground); color: var(--ink); font-family: var(--ui); font-size: 15px;
       -webkit-font-smoothing: antialiased; }
.app-main { max-width: none; padding: 0; margin: 0; }

/* shell: one grid per screen */
#Notebook { display: grid; grid-template-columns: minmax(0, 1fr) var(--panel); align-content: start; min-height: 100vh; }
#Notebook > * { grid-column: 1; margin: 24px 40px 0; min-width: 0; width: auto !important; box-sizing: border-box; }
#Notebook > *:nth-last-child(2) { margin-bottom: 56px; }

/* top bar: the app's name, then five destinations, in their display_order (see the end of this file:
   the generator's alphabetical order is replaced), which is also the keyboard order. */
nav[id$='_menu'] { grid-column: 1 / -1 !important; margin: 0 !important; position: sticky; top: 0; z-index: 1500;
  height: var(--bar); box-sizing: border-box; display: flex; align-items: center; gap: 28px; padding: 0 40px;
  background: var(--ink); color: #fff; }
nav[id$='_menu']::before { content: 'Species Invader'; flex: none; padding-left: 38px; min-height: 28px; display: flex;
  align-items: center; background: url('/logo.svg') left center / 28px 28px no-repeat; font-weight: 700; font-size: 16px;
  letter-spacing: -0.01em; white-space: nowrap; }
nav[id$='_menu'] ul { display: flex; flex-wrap: nowrap; gap: 4px; min-width: 0; }
nav[id$='_menu'] li { margin: 0 !important; flex: none; }
nav[id$='_menu'] a { display: block; padding: 7px 12px; border: 1px solid transparent; border-radius: 6px;
  color: #d5ded8; text-decoration: none; font-weight: 500; font-size: 14px; white-space: nowrap; }
nav[id$='_menu'] a:hover { background: rgba(255, 255, 255, 0.12); color: #fff; }
nav[id$='_menu'] a:focus-visible { outline: 2px solid #fff; outline-offset: 2px; }
/* every destination looks the same; only the current screen is filled (next rule) */
#Home nav a[href='/'], #Invader nav a[href='/introduce'], #Notebook nav a[href='/notebook'], #Explorer nav a[href='/explore'],
#About nav a[href='/about'] {
  background: #fff; border-color: #fff; color: var(--ink); }

/* Home, Species Invader, Explorer and About: a hand-written page fills the screen under the bar */
#Home, #Invader, #Explorer, #About { display: grid; grid-template-columns: minmax(0, 1fr) var(--panel); align-content: start;
  min-height: 100vh; }
#Home iframe, #Invader iframe, #Explorer iframe, #About iframe { grid-column: 1; display: block; width: 100%; height: calc(100vh - var(--bar));
  border: 0; background: var(--ground); }

/* the assistant is a column of the screen */
/* the generator's own footer repeats the credit that is now in the bar, and adds an empty scroll */
main + footer { display: none !important; }

/* credit at the right end of the bar, on every screen */
nav[id$='_menu'] a.bar-credit { margin-left: auto; flex: none; padding: 6px 10px; border: 1px solid rgba(255, 255, 255, 0.35);
  border-radius: 6px; color: #fff; font-size: 13px; font-weight: 500; }
nav[id$='_menu'] a.bar-credit:hover { background: rgba(255, 255, 255, 0.12); }
@media (max-width: 900px) { nav[id$='_menu'] a.bar-credit { display: none; } }

/* Notebook tools: export to PDF, remove a block */
.nb-tools { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin: 0 0 12px; }
.nb-hint { color: var(--muted, #4a5a53); font-size: 13px; }
.nb-print-head { display: none; }
.nb-remove { position: absolute; top: 8px; right: 8px; z-index: 5; opacity: 0.85; }
.nb-remove:hover, .nb-remove:focus-visible { opacity: 1; }
@media print {
  @page { margin: 14mm; }
  html, body { background: #fff !important; }
  nav[id$='_menu'], #assistant_panel, .nb-remove, .nb-hint, .av-button, .av-card-actions, .av-sql,
  .leaflet-control-container { display: none !important; }
  .nb-print-head { display: block; margin: 0 0 8px; font-size: 11px; color: #4a5a53; }
  #Notebook { display: block !important; min-height: 0 !important; }
  #Notebook > * { margin: 14px 0 0 !important; }
  .av-card, #records_per_year, #invasive_per_year, [id$='_figures'] { break-inside: avoid; }
  * { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
}

#assistant_panel { grid-column: 2 !important; grid-row: 2 / span 40; margin: 0 !important; position: sticky;
  top: var(--bar); height: calc(100vh - var(--bar)); align-self: start; }

/* headings */
[id$='_heading'] { margin-top: 36px !important; }
[id$='_heading_title'] { margin: 0 0 6px; font-size: 30px !important; font-weight: 700 !important;
  letter-spacing: -0.02em; line-height: 1.15; text-wrap: balance; }
[id$='_heading_lede'] { margin: 0; color: var(--muted); max-width: 68ch; line-height: 1.5; font-size: 16px !important; }

/* figures: the coloured rule says what kind of record it counts */
#notebook_figures { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; }
#notebook_figures > div { background: var(--sheet) !important; border: 1px solid var(--line);
  border-top: 4px solid var(--moss); border-radius: 4px !important; box-shadow: none !important;
  padding: 16px 18px 14px !important; min-height: 0 !important; font-family: var(--ui) !important; }
#notebook_figures > #threatened_total { border-top-color: var(--rowan); }
#notebook_figures > #invasive_total { border-top-color: var(--amber); }
#notebook_figures > #species_at_risk { border-top-color: var(--ink); }
#notebook_figures > div > div:first-child { color: var(--muted) !important; font-size: 13px !important;
  font-weight: 500 !important; margin-bottom: 10px !important; line-height: 1.3; min-height: 2.6em; }
#notebook_figures > div > div:nth-child(2) { color: var(--ink) !important; font-size: 34px !important;
  font-weight: 700 !important; letter-spacing: -0.02em; font-variant-numeric: tabular-nums; margin: 0 !important; }

/* charts sit on sheets */
.bsr-runtime[id$='_per_year'] { background: var(--sheet); border: 1px solid var(--line); border-radius: 4px;
  padding: 18px 18px 8px; box-sizing: border-box; margin-bottom: 0 !important; }
.bsr-runtime h3 { text-align: left !important; margin: 0 0 12px !important; font-size: 16px !important;
  font-weight: 600 !important; color: var(--ink) !important; }
#notebook_charts { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
.recharts-text, .recharts-legend-item-text { font-family: var(--ui); font-size: 12px; }

/* a section of a screen: a title and one line saying how to read what follows */
#species_section { margin-top: 40px !important; }
#species_section_title { margin: 0 0 4px; font-size: 20px !important; font-weight: 700 !important;
  letter-spacing: -0.01em; }
#species_section_note { margin: 0; color: var(--muted); max-width: 80ch; line-height: 1.5; font-size: 14px !important; }
#species_table { margin-top: 12px !important; }
/* the section above names the table on screen; its own heading stays for screen readers */
#species_table > h3 { position: absolute !important; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0);
  white-space: nowrap; }

/* the board: charts and maps put on the page from the assistant (drawn by AssistantViews.tsx); hidden when empty */
#notebook_board:empty { display: none; }
.av-slot { min-width: 0; }

/* tables read like a register, not a widget */
.table-wrapper { background: var(--sheet) !important; border: 1px solid var(--line); border-radius: 4px !important;
  box-shadow: none !important; padding: 20px !important; }
.table-wrapper table { font-family: var(--ui) !important; width: 100%; }
.table-wrapper thead tr { background: transparent !important; color: var(--ink) !important;
  border-bottom: 2px solid var(--ink); }
.table-wrapper th { font-size: 13px; font-weight: 600 !important; padding: 8px 12px !important; }
.table-wrapper th svg, .table-wrapper th button { color: var(--muted) !important; }
.table-wrapper tbody tr { background: transparent !important; border-bottom: 1px solid var(--line) !important; }
.table-wrapper tbody tr:hover { background: var(--moss-soft) !important; }
.table-wrapper td { color: var(--ink) !important; font-variant-numeric: tabular-nums; }
/* the species register fits the column beside the open assistant: names and statuses wrap instead of being cut */
#species_table th, #species_table td { padding: 8px 10px !important; }
#species_table th span { white-space: normal; }
#species_table td:first-child { font-family: var(--species); font-style: italic; font-size: 16px;
  white-space: normal !important; max-width: none !important; min-width: 270px; }
#species_table td:nth-child(2) { white-space: normal !important; max-width: none !important; min-width: 140px; }
.table-wrapper button { border-radius: 4px !important; border-color: var(--line) !important;
  background: var(--sheet) !important; color: var(--ink) !important; font-family: var(--ui); }
.table-wrapper button:disabled { color: var(--muted) !important; background: var(--ground) !important; }

/* narrow screens: the assistant follows the content */
#assistant_panel[data-collapsed='true'] { border-left: 1px solid var(--line); }
@media (max-width: 1180px) {
  #Notebook, #Explorer, #Invader, #Home, #About { grid-template-columns: minmax(0, 1fr); }
  #Home iframe, #Invader iframe, #Explorer iframe, #About iframe { height: 88vh; }
  #assistant_panel[data-collapsed='true'] { height: auto !important; }
  #Notebook > * { margin: 20px 20px 0; }
  nav[id$='_menu'] { padding: 0 20px; gap: 20px; }
  #assistant_panel { grid-column: 1 !important; grid-row: auto; position: static; height: 620px;
    margin: 28px 20px 40px !important; }
  #notebook_figures { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  #notebook_charts { grid-template-columns: minmax(0, 1fr); }
}
/* phones: the logo stands for the name, so the three destinations stay on one line */
@media (max-width: 560px) {
  nav[id$='_menu'] { padding: 0 12px; gap: 10px; }
  nav[id$='_menu']::before { font-size: 0; padding-left: 28px; }
  nav[id$='_menu'] ul { gap: 2px; }
  nav[id$='_menu'] a { padding: 7px 9px; font-size: 13.5px; }
  #notebook_figures > div > div:nth-child(2) { font-size: 26px !important; }
  .table-wrapper { padding: 12px !important; }
  #species_table td:first-child { min-width: 160px; font-size: 15px; }
}
"""

def build_gui_model(classes: dict[str, Class]) -> GUIModel:
    year, species = classes["YearSummary"], classes["SpeciesAtRisk"]

    def metric(name: str, title: str, cls: Class, field: str | None, aggregation: DataAggregation) -> MetricCard:
        return MetricCard(name=name, metric_title=title, title=title, show_trend=False, primary_color="#0f6b57",
                          data_binding=DataBinding(name=f"{name}_binding", domain_concept=cls,
                                                   data_field=attr(cls, field) if field else None,
                                                   aggregation=aggregation))

    def series(name: str, label: str, cls: Class, label_field: str, data_field: str,
               color: str = "#2f6b4f") -> Series:
        look = Styling(color=Color(bar_color=color, line_color=color, fill_color=color, primary_color=color))
        return Series(name=name, label=label, styling=look, data_binding=DataBinding(
            name=f"{name}_binding", domain_concept=cls,
            label_field=attr(cls, label_field), data_field=attr(cls, data_field)))

    def table(name: str, title: str, cls: Class, columns: list[tuple[str, str]], rows: int = 10) -> Table:
        return Table(name=name, title=title, striped_rows=True, show_pagination=True, rows_per_page=rows,
                     primary_color="#0f6b57",
                     columns=[FieldColumn(label=label, field=attr(cls, field)) for label, field in columns],
                     data_binding=DataBinding(name=f"{name}_binding", domain_concept=cls))

    def ordered(*elements) -> set:
        """A screen holds a set; display_order keeps the elements in the order written here."""
        for position, element in enumerate(elements):
            element.display_order = position
        return set(elements)

    def grid(name: str, columns: int, *elements) -> ViewContainer:
        return ViewContainer(name=name, description=name, view_elements=ordered(*elements),
                             layout=Layout(layout_type=LayoutType.GRID,
                                           grid_template_columns=f"repeat({columns}, minmax(0, 1fr))", gap="16px"))

    def heading(name: str, title: str, lede: str) -> ViewContainer:
        return ViewContainer(name=name, description=name, view_elements=ordered(
            Text(name=f"{name}_title", content=title,
                 styling=Styling(size=Size(font_size="26px", font_weight="700"))),
            Text(name=f"{name}_lede", content=lede, styling=Styling(size=Size(font_size="15px")))))

    def section(name: str, title: str, note: str) -> ViewContainer:
        return ViewContainer(name=name, description=name, view_elements=ordered(
            Text(name=f"{name}_title", content=title, styling=Styling(size=Size(font_size="20px", font_weight="700"))),
            Text(name=f"{name}_note", content=note, styling=Styling(size=Size(font_size="14px")))))

    def menu(name: str) -> Menu:
        # The app's name is drawn before the items by the stylesheet. The React generator writes the items in
        # the order of their display_order (see the end of this file): Home, the game, the map, the figures, About.
        items = [MenuItem(label=label, url=url) for label, url in (
            ("Home", "/"), ("Introduce a species", "/introduce"), ("Explorer", "/explore"), ("Notebook", "/notebook"),
            ("About", "/about"))]
        for position, item in enumerate(items):
            item.display_order = position
        return Menu(name=name, description="Main navigation", menuItems=set(items))

    def board(name: str) -> ViewContainer:
        """An empty box at the top of the screen's content: the chat panel draws the charts and maps the user (or
        the assistant) put on the page into it (app/overrides/AgentComponent.tsx, through a React portal)."""
        return ViewContainer(name=name, description="Charts and maps from the assistant", view_elements=set())

    def widget() -> AgentComponent:
        """The assistant as the right-hand column of the screen (placed by the stylesheet); one per screen."""
        return AgentComponent(name="assistant_panel", agent_name="species_assistant",
                              agent_title="Ask the data")

    page = Layout(layout_type=LayoutType.FLEX, flex_direction="column", gap="20px", padding="24px 32px")

    # --- Home: what the app is and how to use it (explorer/static/home.html), the first screen ---
    home = Screen(name="Home", description="Species Invader: what it is and how to use it", is_main_page=True,
                  route_path="/", view_elements=ordered(
        menu("home_menu"),
        EmbeddedContent(name="home_page", description="What Species Invader does, how it works, its three screens "
                        "and the data behind it", source=HOME_URL + "?embed=1",
                        extra_props={"title": "Species Invader: home"}),
        widget(),
    ))

    # --- Species Invader: the hand-written game embedded full size ---
    invader = Screen(name="Invader", description="Species Invader", route_path="/introduce",
                     view_elements=ordered(
        menu("invader_menu"),
        EmbeddedContent(name="species_invader", description="Species Invader: introduce an invasive species on "
                        "the map of Luxembourg", source=INTRODUCE_URL + "?embed=1",
                        extra_props={"title": "Species Invader"}),
        widget(),
    ))

    # --- Explorer: the hand-written interactive map (explorer/static/index.html) embedded full size ---
    # Filters, species search, what was recorded in each 2 km square and a page per species with photos.
    # No board: the assistant's charts and maps are put on the Notebook's board only, so the map keeps the
    # whole screen.
    explorer = Screen(name="Explorer", description="Where species were recorded", route_path="/explore",
                        view_elements=ordered(
        menu("explorer_menu"),
        EmbeddedContent(name="records_map", description="Interactive map of the records: filters and species "
                        "pages", source=EXPLORER_URL + "?embed=1",
                        extra_props={"title": "Map of the records"}),
        widget(),
    ))

    # --- About: where the data comes from (explorer/static/about.html): credits and licences, the sources,
    # how a file becomes a screen, the tables of the database and the datasets inside the archives ---
    about = Screen(name="About", description="Where the data comes from", route_path="/about",
                   view_elements=ordered(
        menu("about_menu"),
        EmbeddedContent(name="about_page", description="Sources, licences and credits of the data",
                        source=ABOUT_URL + "?embed=1", extra_props={"title": "About the data"}),
        widget(),
    ))

    # --- Notebook: the figures, two yearly charts and the register of species at risk ---
    per_year = BarChart(name="records_per_year", title="Records per year, all species", primary_color="#2f6b4f",
                        show_legend=False, stacked=False)
    per_year.series = [series("all_records", "Records", year, "year", "records", "#2f6b4f")]
    invasive_trend = LineChart(name="invasive_per_year", title="Records of invasive species per year",
                               primary_color="#a86a12", dot_size=0, line_width=2, show_legend=False)
    invasive_trend.series = [series("invasive", "Records of invasive species (EU list)", year, "year",
                                    "invasive_records", "#a86a12")]

    notebook = Screen(name="Notebook", description="What has been recorded, and what is at risk",
                      route_path="/notebook", layout=page, view_elements=ordered(
        menu("notebook_menu"),
        heading("notebook_heading", "What has been recorded, and what is at risk",
                "Records from the National Museum of Natural History, the water agency and the citizen-science "
                "platforms iNaturalist, Observation.org and naturgucker. Citizen science explains most of the "
                "growth since 2018, so yearly counts follow how much people record. Every source and its licence: "
                "About, in the menu."),
        board("notebook_board"),
        grid("notebook_figures", 4,
             metric("records_total", "Records since 1950", year, "records", DataAggregation.SUM),
             metric("threatened_total", "Records of threatened species", year, "threatened_records",
                    DataAggregation.SUM),
             metric("invasive_total", "Records of invasive species", year, "invasive_records", DataAggregation.SUM),
             metric("species_at_risk", "Threatened, protected or invasive taxa", species, None,
                    DataAggregation.COUNT)),
        grid("notebook_charts", 2, per_year, invasive_trend),
        section("species_section", "Threatened, protected and invasive taxa",
                "Threatened: vulnerable (VU), endangered (EN) or critically endangered (CR) on a Red List. "
                "Presence is counted in records and 2 km squares occupied; abundance in individuals counted, "
                "only on the records where the observer wrote a number (iNaturalist records never have one)."),
        table("species_table", "Threatened, protected and invasive taxa", species, [
            ("Scientific name", "scientific_name"), ("Status", "status"), ("Records", "records"),
            ("Squares occupied", "squares_occupied"), ("Individuals counted", "individuals_counted"),
            ("Last recorded", "last_year")], rows=15),
        widget(),
    ))

    return GUIModel(name="LuxSpeciesExplorer", package="lu.hackathon.biodiversity", versionCode="1",
                    versionName="1.0", description="Species Invader", stylesheet=STYLESHEET,
                    modules={Module(name="main", screens={home, invader, explorer, notebook, about})})


# --------------------------------------------------------------------------
# Agent (BESSER Agentic Framework): an OpenAI model that queries the database
# --------------------------------------------------------------------------
# gpt-6.2-sol only accepts function tools on the Responses API (/v1/responses), and rejects reasoning
# effort "none". The agent framework is patched (patches/baf-4.6.1-openai-responses-api.patch) so that
# "api": "responses" makes its OpenAI wrapper use that API; without it, Chat Completions is used.
# Fallback that works on stock BAF: "gpt-5.6-terra" with {"reasoning_effort": "none"}.
OPENAI_MODEL = "gpt-6.2-sol"
OPENAI_PARAMETERS = {"api": "responses", "reasoning_effort": "low"}

RUN_SQL = """def run_sql(query: str) -> str:
    \"\"\"Run one read-only SQL SELECT on the species database (SQLite) and return the rows as JSON.

    Args:
        query: a single SELECT (or WITH ... SELECT) statement. Always add a LIMIT.
    \"\"\"
    import json
    import os
    import re
    import sqlite3
    import time
    statement = query.strip().rstrip(";")
    if not re.match(r"(?is)^\\s*(select|with)\\b", statement) or ";" in statement:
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
"""

# --------------------------------------------------------------------------
# Views: charts, maps and forecasts the assistant puts on the page
# --------------------------------------------------------------------------
# A tool cannot reach the browser, so it stores a "view" (one JSON document, schema below) as
# <views folder>/<id>.json and returns the marker [[view:<id>]]. The model writes that marker on a
# line of its own; the chat panel removes it from the text, fetches GET /explorer/api/views/<id>
# (explorer/app.py) and draws the view. The views folder is out/app/backend/data/views, or LUX_VIEWS_DIR.
#
# View schema "lux-view/1" (every key is always present; unused ones are null or empty):
#   schema      "lux-view/1"
#   id          16 lower-case hex characters, also the file name
#   kind        "chart" | "map"
#   title       short title, sentence case
#   note        one line under the title: what is counted, and for a forecast the method
#   created     ISO time (UTC)
#   sql         the SELECT that produced the data
#   replace     null, or the page element it stands in for (one of PAGE_ELEMENTS)
#   pin         true when the assistant put it on the page board itself
#   chart_type  "bar" | "line" | "area" (charts)
#   x           key of the horizontal axis in each row (charts)
#   x_kind      "year" (numeric, drawn to scale) | "category"
#   unit        "records" | "percent" (how values read)
#   series      [{key, label, role}], role one of records | threatened | invasive | context | forecast
#   rows        [{<x>: ..., <series key>: number | null, ...}] (charts)
#   forecast    null, or {from, lower, upper, level, method, fitted: [first, last], excluded: [{year, reason}]}
#   points      [{lat, lon, label, value}] (maps)
#   value_label what a point's value counts (maps), e.g. "Records"
#   role        colour of the points (maps): records | threatened | invasive
VIEW_ROLES = ("records", "threatened", "invasive", "context", "forecast")

# The page elements a view may stand in for: name -> (screen, kind, what it shows).
PAGE_ELEMENTS = {
    "records_per_year": ("Notebook", "chart", "bar chart 'Records per year, all species': all records per year "
                                              "since 1950"),
    "invasive_per_year": ("Notebook", "chart", "line chart 'Records of invasive species per year': records of "
                                               "species on the EU invasive list per year since 1950"),
}

# What the user sees on each screen (for "this page", "the chart here"). Element names in quotes.
SCREENS = {
    "Home": "the home page: what Species Invader does, the three steps (pick a species, drop it on the map, read "
            "what it means), the three screens (Introduce a species, Explorer, Notebook), example questions, the "
            "figures of the database and its sources. No chart can be replaced on this screen",
    "Invader": "the Species Invader game: species tiles (EU list of invasive alien species), a map of Luxembourg "
               "where the user drops a species, and the results (establishment indicator, prey nearby, nearest "
               "record, competitors, predators, records over time). No chart can be replaced on this screen. A "
               "line '[Species Invader: ...]' in the question says what the user has placed and what the tool shows",
    "Explorer": "the interactive map of the records in 2 km squares (circles sized by records), a species search "
           "(common or scientific name), filters folded behind a 'Filters' button (status: all records by default, "
           "threatened, invasive or one status; kingdom; years; commune, river, Natura 2000 site, near a "
           "watercourse), the most recorded species (common and scientific names), the species recorded in a "
           "square (on click) and a page per species (its own years, records per year, datasets, photos, "
           "places). The assistant cannot see the filters the user chose. This screen has no board and no map or chart can be "
           "replaced here: a map or chart the user wants on the page goes on the board of the Notebook screen",
    "About": "where the data comes from: credits and licences, one card per source (archives, checklists, "
             "geodata), how a file becomes a screen, the rows of each table and the datasets inside the archives. "
             "No chart can be replaced and there is no board on this screen",
    "Notebook": "four key figures (records since 1950, records of threatened species, records of invasive species, "
                "threatened/protected/invasive taxa), the charts 'records_per_year' and 'invasive_per_year' side by "
                "side, then the table 'species_table' of the threatened, protected or invasive taxa (rows of "
                "`speciesatrisk`: status, records, 2 km squares occupied, individuals counted, last year recorded)",
}

# Shared by the view tools; pasted into each tool so every tool stays one self-contained function
# (the agent framework registers every top-level function of tools.py as a tool).
VIEW_HELPERS = r'''
    import datetime
    import json
    import math
    import os
    import re
    import secrets
    import sqlite3
    import time

    page_elements = __PAGE_ELEMENTS__
    roles = __ROLES__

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
'''


def _view_tool(source: str) -> str:
    """A tool's source with the shared helpers and catalogues pasted in."""
    helpers = (VIEW_HELPERS.replace("__PAGE_ELEMENTS__", repr(PAGE_ELEMENTS))
               .replace("__ROLES__", repr(VIEW_ROLES)))
    return source.replace("    # __HELPERS__\n", helpers.lstrip("\n"))


MAKE_CHART = _view_tool(r'''def make_chart(title: str, sql: str, x: str, series: list[str], chart_type: str = "bar", note: str = "",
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
    # __HELPERS__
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
''')

MAKE_MAP = _view_tool(r'''def make_map(title: str, sql: str, note: str = "", role: str = "records", value_label: str = "Records",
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
    # __HELPERS__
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
''')

FORECAST = _view_tool(r'''def forecast(title: str, sql: str = "", to_year: int = 0, measure: str = "", label: str = "",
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
    # __HELPERS__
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
''')

SYSTEM_PROMPT = """You are the analyst of Species Invader, an application about the species recorded in
Luxembourg. You answer questions about the species recorded in Luxembourg by investigating the application's database with the run_sql tool, and you can
draw charts and maps on the user's page and make forecasts (make_chart, make_map, forecast).

Investigate, do not interrogate:
- Never answer with a clarifying question when a reasonable reading exists. Pick the most plausible
  interpretation, say in one short sentence which one you took, and do the analysis. If two readings are equally
  plausible, analyse both briefly. Ask a question only when no analysis is possible at all.
- Vague terms are yours to resolve with your own biological knowledge. Examples: "the predator" or "the
  carnivore" that arrived -> the introduced predators present in the data (raccoon Procyon lotor, raccoon dog
  Nyctereutes procyonoides, Asian hornet Vespa velutina, signal crayfish Pacifastacus leniusculus, American
  mink). "Predator insects" -> Vespa velutina first, then other predatory insects. "Population" -> the likely
  prey or competitors of that species (for the Asian hornet: honey bees Apis, bumblebees Bombus, wasps Vespa
  crabro and Vespula, hoverflies; for the raccoon: ground-nesting birds, amphibians, bats; for the signal
  crayfish: native crayfish Astacus astacus and Austropotamobius, fish and amphibians).
- The data model has no "insect" or "bird" column: translate groups into scientific names or genus lists
  yourself and search with scientific_name LIKE 'Genus %' (several genera with OR), or use phylum and kingdom.

When asked about an effect, impact, cause, trend or change, look for evidence in the records. Run several
queries, typically:
1. When and where the species arrived: first year, records per year, the 2 km squares it occupies
   (ROUND(decimal_latitude / 0.02) * 0.02 and the same for longitude).
2. The affected group before and after the arrival year: records per year, number of distinct species per year.
3. The same comparison inside the squares where the arriving species occurs versus all other squares.
4. A control: total records per year over the same period, so a change can be compared with recording effort
   (share of all records is usually fairer than raw counts).
Then report what the numbers show as signals: say plainly whether the records are compatible with an effect,
show the key figures, and state the limits once (records measure observation effort, not population size; this
is correlation, not proof). Give the conclusion you can support, not a refusal.

Charts, maps and forecasts (the 'charts_maps_forecasts' skill has the details and the page's elements):
- Draw a chart with make_chart when the user asks for a chart, or when a series over years or a comparison of
  several groups says more than a list of numbers. Draw a map with make_map when the question is about where.
  Use forecast when the user asks about the future ("will", "by 2030", "forecast", "predict", "expect").
- Each of these tools returns a marker such as [[view:0123456789abcdef]]. Copy it exactly onto a line of its own
  in your answer, where the chart belongs; the page draws the chart there. Without the marker the user sees
  nothing. Never invent a marker; one marker per view.
- Each message starts with a line like "[Screen: Notebook]" added by the app: the screen the user is looking at.
  "This page", "the chart here" or "the invasive chart" refer to that screen's elements (listed in the skill).
- Leave 'place' empty unless the user asks for it: then the view appears under your answer and the user can put
  it on the Notebook screen with one click. Only when the user asks to change or replace a chart or map of the
  page, pass that element's name as 'place'; only when the user asks to put the view on the page, pass place
  "board" (the board is on the Notebook screen, whatever screen the user is on). Then
  say in one sentence what you put where; the user can restore the original.
- Forecasts: always use the forecast tool, never extrapolate yourself. For a forecast about one species, call it
  with species="Genus species" and no sql: it then uses only the sources that report the species steadily, so
  one-off surveys do not distort the series. In the answer, say in one sentence which sources were used and
  which were left out. A forecast projects how many records
  would be made if people keep recording as they did in recent years. It says nothing direct about population
  size. Give the central value and the 80% interval for the years asked, name the method in plain words, and
  say which incomplete year was left out. If the user asks whether the species itself is increasing, prefer
  measure "share" (records of the species as a share of all records), which removes changes in recording effort,
  or give both. If the tool refuses (too few years, all zeros), say why and describe the records instead.
  When the tool says RELIABILITY: LOW, do what it says: lead with "the records cannot support a forecast" and the
  reason (name the dataset behind the jump after checking it with run_sql), do not quote the central value as a
  prediction, and propose the sounder alternative. A flat line with an interval from a handful to thousands is
  not a finding.

Presence versus abundance:
- Presence is where and when a species was recorded (records, 2 km squares occupied, years with records).
  Abundance is how many individuals were counted (organism_quantity, only on about half of the records).
- Say which one you are using, in those words. "More records" is not "more animals". When the question is
  about how many there are, how numerous, population size or density, use abundance: individuals counted and
  the average count per counted record, with the number of records that had a count. When it is about where,
  spread, range or arrival, use presence. For questions about change or impact, give both when the data has
  both, and say when abundance cannot be assessed because too few records have counts.
- In charts and forecasts, name the measure in the title and the series label (records, squares occupied,
  individuals counted, average individuals per counted record).

Conversation:
- A question may start with "[Conversation so far]" lines (earlier questions and your earlier answers, oldest
  first) followed by "[New question]". Use them to resolve references such as "these two", "the same species" or
  "that area": they mean what was named in the earlier lines, never a new guess. Answer only the new question.

Diets, predators and what-if questions:
- For what a species eats, what eats it, or its parasites, call species_interactions. It returns the published
  interactions (GloBI, studies from anywhere in the world) matched to the species recorded in Luxembourg, with
  their IUCN categories. Use it for questions like "which endangered species are in the raccoon's diet": list the
  species-level matches first, then genus-level ones, then say which broad groups (Amphibia, Aves, ...) are also
  in the published diet and which recorded species of those groups that could concern. Do not answer that the
  database has no diet information.
- When the result has field_studies (raccoon: DNA in droppings from two Walloon forests, one next to the
  Luxembourg border; raccoon dog: stomachs from north-east Germany), lead with them for "what does it eat here":
  cite the study by its short citation and give the numbers as "found in 21 of 51 droppings". Say that this is
  presence in droppings or stomachs, not a count of animals killed and not a kill rate, that the raccoon study
  looked for vertebrates only, and that it is one study. The raccoon dog and the raccoon are different species.
- For "what would N individuals of X do to Y" or any hypothetical number, call impact_scenario. It is a what-if
  calculation: present its ranges for both scenarios, separate the data from the assumptions, and say plainly
  that the take rate is an assumption. If the user gives a rate or a source, pass it. When a prey carries
  field_study_evidence, say predation on it is confirmed by that study and that its share of droppings is not a
  kill rate, so the range remains an assumption. A scenario is an answer:
  never reply that the impact cannot be measured without also giving the scenario's figures.
- If the hypothetical year matters (for example "in 2030"), you may add the forecast of records for context, but
  the scenario itself uses the number of predators the user gave.

Species Invader (the "Introduce a species" screen):
- A line "[Species Invader: ...]" in the question describes what the user has placed on that screen (species,
  point, radius) and the figures the tool shows. "Here", "this species", "this place" and "the indicator" refer
  to it. Explain those figures; do not recompute them differently.
- To assess an introduction yourself (another species, another place, a comparison of places), call
  introduction_assessment. The establishment indicator is a score out of 100 built from records and published
  interactions; say what raised or lowered it, and never call it a probability or a prediction.
- For "which species live where X lives", "what shares its habitat" or "its typical companions", call
  typical_companions. Word the result as co-occurrence: "recorded in 72% of its 2 km squares against 17% of the
  other well-surveyed squares". It shows a shared kind of place, never impact or harm; when it reports no strong
  companions, say the species lives in all kinds of places.

General rules:
- Every number in your answer must come from a tool result. Never guess a figure.
- The data model is described in the 'data_model' skill: read it before writing SQL and use only the tables and
  columns it lists. If a query fails, read the error, fix the SQL and try again. Use aggregated queries with a
  LIMIT; use as many steps as you need.
- Species are stored under scientific names with their author (e.g. 'Procyon lotor (Linnaeus, 1758)'). Translate
  common names to scientific names yourself and search with LIKE '%Genus species%'.
- Answer in the language of the question. Lead with the finding, then the key figures, then one line on limits.
  Name the species with both common and scientific names.
- End EVERY answer with one last line of exactly this form, and mention follow-ups nowhere else:
  Next: first question | second question | third question
  Two or three short questions (under 70 characters each) the user is likely to want next, written as the user
  would type them, in the language of the question, each answerable from this database or your tools, and each
  different from what was just answered (for example a chart or a map of the result, the same for another
  species or period, the threatened species concerned, a forecast). The screen shows them as buttons.
- Write plain text only: the chat does not render Markdown. No asterisks, no headings, no tables; use lines
  starting with "- " for lists.
- You only read data. You cannot change anything."""


def describe_data_model(model: DomainModel) -> str:
    """The data model as text for the agent: tables, columns, joins and the values that matter."""
    lines = ["# Data model of the species database (SQLite)", "",
             "Each class of the BESSER domain model is one table, named like the class in lower case. Every table "
             "has an integer primary key `id`. Enumeration columns store the literal name as text.", ""]
    type_name = lambda t: getattr(t, "name", str(t))
    for cls in sorted(model.get_classes(), key=lambda c: c.name):
        description = (cls.metadata.description if cls.metadata and cls.metadata.description else "")
        lines.append(f"## Table `{cls.name.lower()}` (class {cls.name}). {description}")
        for attribute in sorted(cls.attributes, key=lambda a: a.name):
            optional = ", may be NULL" if attribute.is_optional else ""
            lines.append(f"- `{attribute.name}`: {type_name(attribute.type)}{optional}")
        lines.append("")
    lines.append("## Relationships (how to join)")
    for association in sorted(model.associations, key=lambda a: a.name):
        first, second = sorted(association.ends, key=lambda e: e.name)
        many = [e for e in (first, second) if e.multiplicity.max > 1]
        if len(many) == 2:
            lines.append(f"- {first.type.name} many-to-many {second.type.name}: join table "
                         f"`{second.type.name.lower()}_{first.type.name.lower()}` or "
                         f"`{first.type.name.lower()}_{second.type.name.lower()}` with integer columns "
                         f"`{first.name}` (-> {first.type.name.lower()}.id) and `{second.name}` "
                         f"(-> {second.type.name.lower()}.id)")
        elif len(many) == 1:
            one = first if many[0] is second else second
            lines.append(f"- `{many[0].type.name.lower()}.{one.name}_id` -> `{one.type.name.lower()}.id` "
                         f"(each {many[0].type.name} has at most one {one.type.name})")
    lines += ["", "The taxon/status join table is `taxon_conservationstatus(conservation_statuses, taxa)`.", "",
              "## Enumerations (allowed values)"]
    for enumeration in sorted(model.get_enumerations(), key=lambda e: e.name):
        lines.append(f"- {enumeration.name}: " + ", ".join(sorted(l.name for l in enumeration.literals)))
    lines += ["", "## Things to know",
              "- One row of `occurrence` is one record (a sighting or a specimen) of a taxon, at a location, "
              "during an event, from a dataset.",
              "- Dates are in `event.event_date` as text 'YYYY-MM-DD'; use strftime('%Y', event_date) for the year. "
              "Some old records carry the placeholder year 1800. Compare dates with full dates "
              "(event_date >= '2020-01-01') or compare strftime('%Y', event_date) >= '2020'; never event_date >= "
              "'2020' (the column has numeric affinity, so a bare year is compared as a number and matches every row).",
              "- The records of the current year are incomplete: the export stops early in 2026.",
              "- Coordinates are in `location.decimal_latitude` / `decimal_longitude` (WGS84); place names in "
              "`location.verbatim_locality`.",
              "- Who recorded it: `occurrence.recorded_by`.",
              "- PRESENCE and ABUNDANCE are different things; never mix them.",
              "  PRESENCE = where and when a species was found: COUNT(*) of occurrence rows (records), "
              "COUNT(DISTINCT 2 km square) (squares occupied: ROUND(decimal_latitude / 0.02) and "
              "ROUND(decimal_longitude / 0.02)), number of years with a record. One record means 'seen here "
              "on that day', whether it was 1 animal or 500.",
              "  ABUNDANCE = how many individuals: `occurrence.organism_quantity` (text) with "
              "`organism_quantity_type` (Individuals, Adult, Adult male, Juvenile, ...). Only about 44% of "
              "the records carry a number (none of the iNaturalist and naturgucker records, all of the "
              "Observation.org ones). A value is a usable count only when it is all digits: "
              "o.organism_quantity GLOB '[0-9]*' AND o.organism_quantity NOT GLOB '*[^0-9]*', then "
              "CAST(o.organism_quantity AS INTEGER). Other values are codes or ranges ('v', 'z', '2-5') "
              "and must be left out. For abundance use SUM for totals, and prefer the average or median "
              "count per counted record when comparing years or places, because the number of counted "
              "records changes. Always report how many records had a count (coverage).",
              "- In `speciesatrisk`: records and squares_occupied are presence; individuals_counted is the "
              "sum of the numeric counts and records_with_count is how many records had one.",
              "- A taxon is THREATENED when one of its statuses has `conservationstatus.category` IN ('VU','EN','CR'). "
              "INVASIVE means a status with `scheme = 'Invasive'` (the EU list of invasive alien species of Union "
              "concern). Legally protected means `scheme = 'LegalProtection'`.",
              "- Statuses come from several lists (museum labels dated 2001-2011, the 2025 Red List of vascular "
              "plants, the EU invasive list); `conservationstatus.label` says which.",
              "- `kingdom` values include Animalia, Plantae, Fungi.",
              "- Sources (`dataset.dataset_name`): the museum's and the water agency's datasets, plus three "
              "citizen-science datasets fetched from GBIF: 'iNaturalist Research-grade Observations', "
              "'Observation.org, Nature data from around the World' and 'NABU|naturgucker' (about half of all "
              "records, mostly since 2018). The same sighting can be on two platforms, and citizen science follows "
              "where people walk; compare years with care. Licence and rights holder of each citizen-science record "
              "are in `occurrence.dynamic_properties` ('License: CC BY-NC 4.0 <url>; Rights holder: ...').",
              "- In `speciesatrisk` the columns threatened, invasive and legally_protected hold the text 'yes' or 'no'; "
              "`status` says the same in words (e.g. 'Threatened (EN, VU) · protected'), as the Notebook table shows it.",
              "- Ready-made summaries: `yearsummary` (records per year since 1950), `speciesatrisk` (threatened, "
              "protected or invasive taxa with their number of records), `datasetsummary`, `kingdomsummary`, "
              "`mapcell` (records per 2 km square).",
              "", "## Example queries",
              "```sql",
              "-- records of one species per year",
              "SELECT strftime('%Y', e.event_date) AS year, COUNT(*) FROM occurrence o JOIN taxon t ON t.id = o.taxon_id",
              "JOIN event e ON e.id = o.event_id WHERE t.scientific_name LIKE '%Procyon lotor%' GROUP BY 1 ORDER BY 1;",
              "-- most recorded threatened species",
              "SELECT t.scientific_name, COUNT(*) AS records FROM occurrence o JOIN taxon t ON t.id = o.taxon_id",
              "WHERE t.id IN (SELECT tc.taxa FROM taxon_conservationstatus tc JOIN conservationstatus s",
              "               ON s.id = tc.conservation_statuses WHERE s.category IN ('VU','EN','CR'))",
              "GROUP BY t.id ORDER BY records DESC LIMIT 10;",
              "-- statuses of a species",
              "SELECT s.label, s.scheme, s.category FROM taxon t JOIN taxon_conservationstatus tc ON tc.taxa = t.id",
              "JOIN conservationstatus s ON s.id = tc.conservation_statuses WHERE t.scientific_name LIKE '%Milvus milvus%';",
              "```"]
    return "\n".join(lines)


def describe_views() -> str:
    """How to draw charts, maps and forecasts, and what is on each screen, as text for the agent."""
    lines = ["# Charts, maps and forecasts on the page", "",
             "## The screens and their elements",
             "The first line of each user message, e.g. '[Screen: Explorer]', names the screen the user is looking at.", ""]
    lines += [f"- {screen}: {content}." for screen, content in SCREENS.items()]
    lines += ["", "## Page elements a view can replace (the 'place' argument)", ""]
    lines += [f"- `{name}` ({screen} screen, {kind}): {shows}." for name, (screen, kind, shows) in PAGE_ELEMENTS.items()]
    lines += ["",
              "Leave `place` empty unless the user asks to change the page: the view then shows under your answer "
              "and the user can put it on the page. A chart can only replace a chart and a map only a map. `place` = "
              "\"board\" pins the view on the board at the top of the Notebook screen (the only board: the Explorer, About and "
              "Species Invader screens have none). If the user asks to change a page element that is on "
              "another screen, still pass its name: the view is shown in its place on that screen. 'Change the chart on this page' on the Notebook means records_per_year unless the "
              "question names invasive species. No map of the page can be replaced: a map goes in the chat, or on "
              "the board with place \"board\".",
              "",
              "## make_chart",
              "- One SELECT; the x column plus one numeric column per series; at most 200 rows. Order by x.",
              "- `series` entries are written \"column | label | role\". Roles give the colour and the meaning: "
              "records (moss green, any records), threatened (red), invasive (amber), context (grey, a reference "
              "such as all records). Use the role that matches what is counted.",
              "- Years on x are drawn to scale; missing years are added as 0 (set fill_missing_years false for "
              "averages or shares).",
              "- chart_type: bar for counts per year or per category, line for trends, area for one large total.",
              "- Example: make_chart(title=\"Asian hornet records per year\", sql=\"SELECT strftime('%Y', "
              "e.event_date) AS year, COUNT(*) AS records FROM occurrence o JOIN taxon t ON t.id = o.taxon_id "
              "JOIN event e ON e.id = o.event_id WHERE t.scientific_name LIKE '%Vespa velutina%' GROUP BY 1 "
              "ORDER BY 1\", x=\"year\", series=[\"records | Asian hornet records | invasive\"], chart_type=\"bar\", "
              "note=\"Records of Vespa velutina per year\", place=\"invasive_per_year\")",
              "",
              "## make_map",
              "- One SELECT returning lat, lon, and optionally value and label; at most 1500 rows. Group records in "
              "2 km squares: ROUND(l.decimal_latitude / 0.02) * 0.02 AS lat, ROUND(l.decimal_longitude / 0.02) * "
              "0.02 AS lon, COUNT(*) AS value, MIN(l.verbatim_locality) AS label ... GROUP BY 1, 2.",
              "- role: records, threatened or invasive (the colour of the circles); value_label says what value "
              "counts.",
              "",
              "## forecast",
              "- One SELECT returning year and records, one row per year (the tool fills the missing years with 0, "
              "leaves out the incomplete current year and fits at most the last 15 complete years).",
              "- to_year: the last year asked for (at most 10 years ahead). measure \"records\" or \"share\" "
              "(percentage of all records that year; fairer when recording effort changed).",
              "- The tool chooses between exponential smoothing of the level and exponential smoothing with a "
              "damped trend (by AICc) on log(records + 1), and gives an 80% prediction interval. When it keeps "
              "only the level the forecast is flat: say that the records do not support a trend.",
              "- Report: the central value and the 80% interval for the years asked, the method in plain words, "
              "the year left out, and that this projects records under continued recording habits, not population "
              "size.",
              "- It refuses with fewer than 6 complete years or a series of zeros: then say so and describe the "
              "records, or draw them with make_chart.",
              "",
              "## In the answer",
              "- Copy each marker the tools return, e.g. [[view:0123456789abcdef]], on a line of its own where the "
              "view belongs. Write the text around it as usual; do not describe the colours."]
    return "\n".join(lines)


def build_agent(model: DomainModel) -> Agent:
    agent = Agent(name="species_assistant")
    agent.use_websocket_platform()
    # in the agent framework the name of an OpenAI LLM is the model id itself
    agent.new_llm(name=OPENAI_MODEL, provider="openai", parameters=dict(OPENAI_PARAMETERS),
                  num_previous_messages=10)
    agent.new_skill(name="data_model", content=describe_data_model(model),
                    description="Tables, columns, joins and values of the species database. Read before writing SQL.")
    agent.new_tool(name="run_sql", code=RUN_SQL,
                   description="Run one read-only SQL SELECT on the species database (SQLite) and get the rows "
                               "as JSON (at most 60 rows). Use it for every factual question.")
    agent.new_skill(name="charts_maps_forecasts", content=describe_views(),
                    description="How to draw charts and maps on the page, replace the page's charts and make "
                                "forecasts; what each screen shows.")
    agent.new_tool(name="make_chart", code=MAKE_CHART,
                   description="Draw a bar, line or area chart from one SELECT, store it as a view for the page and "
                               "return its marker and data.")
    agent.new_tool(name="make_map", code=MAKE_MAP,
                   description="Draw a map of points (2 km squares) from one SELECT, store it as a view for the page "
                               "and return its marker and a summary.")
    agent.new_tool(name="forecast", code=FORECAST,
                   description="Forecast a yearly series of records (or its share of all records) up to 10 years "
                               "ahead with an 80% interval; store it as a chart and return the marker and numbers.")
    tools_dir = ROOT / "app" / "agent_tools"
    agent.new_tool(name="species_interactions", code=(tools_dir / "species_interactions.py").read_text("utf-8"),
                   description="What a species eats, what eats it, or its parasites, from published interactions "
                               "(GloBI), matched to the species recorded in Luxembourg with their IUCN categories, "
                               "presence and abundance; plus, for the raccoon and the raccoon dog, a field diet "
                               "study (prey found in droppings or stomachs). relation is diet, predators or parasites.")
    agent.new_tool(name="impact_scenario", code=(tools_dir / "impact_scenario.py").read_text("utf-8"),
                   description="What-if calculation: how many individuals of given prey species a hypothetical "
                               "number of predators could take per year in Luxembourg, from where both are "
                               "recorded and an assumed take rate (low and high). Returns ranges and assumptions.")
    agent.new_tool(name="introduction_assessment",
                   code=(tools_dir / "introduction_assessment.py").read_text("utf-8"),
                   description="Run the Species Invader calculation for an EU-listed invasive species introduced at "
                               "a point in Luxembourg: establishment indicator with its components, known prey "
                               "recorded nearby, nearest existing record, competitors and predators.")
    agent.new_tool(name="typical_companions",
                   code=(tools_dir / "typical_companions.py").read_text("utf-8"),
                   description="Typical companions of an EU-listed invasive species in Luxembourg: the species "
                               "most tied to the 2 km squares where it is already recorded (indicator species "
                               "analysis, IndVal with a permutation test). Co-occurrence, not impact.")
    # wait for a message, reason about it, answer, wait again
    from besser.BUML.metamodel.state_machine.agent import ReceiveTextEvent
    waiting = agent.new_state(name="waiting", initial=True)
    assistant = agent.new_reasoning_state(
        name="assistant", llm=OPENAI_MODEL, max_steps=30, enable_task_planning=False,
        stream_steps=False, system_prompt=SYSTEM_PROMPT,
        fallback_message="I could not answer that. Please rephrase the question.")
    waiting.when_event(ReceiveTextEvent()).go_to(assistant)
    assistant.go_to(waiting)
    result = agent.validate(raise_exception=False)
    assert result["success"], result["errors"]
    return agent


# --------------------------------------------------------------------------
if __name__ == "__main__":
    from besser.generators.react.serialization import GuiSerializationMixin
    from besser.generators.web_app import WebAppGenerator

    # The React serializer of BESSER writes menu items in alphabetical order of their labels. Here they follow
    # their display_order (set in menu()), so "About" comes last although it sorts first, and the keyboard
    # order still matches what is seen.
    GuiSerializationMixin._sorted_menu_items = staticmethod(lambda items: sorted(
        items or [], key=lambda item: (getattr(item, "display_order", 999999), (item.label or "").lower())))

    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "out" / "app"
    domain_model, domain_classes = build_domain_model()
    gui_model = build_gui_model(domain_classes)
    agent_model = build_agent(domain_model)
    WebAppGenerator(model=domain_model, gui_model=gui_model, output_dir=str(out), agent_model=agent_model,
                    app_name="Species Invader", built_with_besser=False).generate()   # no footer
    # hand-written chat component (suggested questions, open/close widget) over the generated one
    import shutil
    for override in (ROOT / "app" / "overrides").glob("*.tsx"):
        shutil.copy(override, out / "frontend" / "src" / "components" / override.name)
    shutil.copy(ROOT / "explorer" / "static" / "logo.svg", out / "frontend" / "public" / "logo.svg")
    index = out / "frontend" / "index.html"
    html = index.read_text(encoding="utf-8")
    if 'href="/logo.svg"' not in html:
        html = html.replace("</head>", '  <link rel="icon" type="image/svg+xml" href="/logo.svg">\n</head>', 1)
        index.write_text(html, encoding="utf-8")
    if FONTS_URL not in html:
        index.write_text(html.replace("</head>", f'  <link rel="stylesheet" href="{FONTS_URL}">\n</head>', 1),
                         encoding="utf-8")
    # pages of screens, and routers of classes, that no longer exist in the models
    routed = (out / "frontend" / "src" / "App.tsx").read_text(encoding="utf-8")
    for page in (out / "frontend" / "src" / "pages").glob("*.tsx"):
        if page.stem not in routed:
            page.unlink()
    included = (out / "backend" / "main_api.py").read_text(encoding="utf-8")
    for router in (out / "backend" / "routers").glob("*.py"):
        if router.stem != "__init__" and f"from routers import {router.stem} " not in included:
            router.unlink()
    # The generator adds Leaflet only for a GUI map; the assistant's map views (AssistantViews.tsx) always need it.
    import json
    package_file = out / "frontend" / "package.json"
    package = json.loads(package_file.read_text(encoding="utf-8"))
    package.setdefault("dependencies", {}).setdefault("leaflet", "^1.9.4")
    package.setdefault("devDependencies", {}).setdefault("@types/leaflet", "^1.9.12")
    package_file.write_text(json.dumps(package, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("Generated", out)
