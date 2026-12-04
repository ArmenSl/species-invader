import React from "react";
import { useNavigate } from "react-router-dom";
import { ChartBlock } from "../components/runtime/ChartBlock";
import { TableBlock } from "../components/runtime/TableBlock";
import { MetricCardBlock } from "../components/runtime/MetricCardBlock";
import { AgentComponent } from "../components/AgentComponent";

const WhatHasBeenRecordedAndWhatIsAtRisk: React.FC = () => {
  const navigate = useNavigate();
  return (
    <div id="Notebook">
    <nav id="notebook_menu">
      <ul style={{"listStyle": "none", "padding": 0, "margin": 0}}>
        <li style={{"display": "inline-block", "marginRight": "15px"}}><a href="/" onClick={(e) => { if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return; e.preventDefault(); navigate("/"); }}>{"Home"}</a></li>
        <li style={{"display": "inline-block", "marginRight": "15px"}}><a href="/introduce" onClick={(e) => { if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return; e.preventDefault(); navigate("/introduce"); }}>{"Introduce a species"}</a></li>
        <li style={{"display": "inline-block", "marginRight": "15px"}}><a href="/explore" onClick={(e) => { if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return; e.preventDefault(); navigate("/explore"); }}>{"Explorer"}</a></li>
        <li style={{"display": "inline-block", "marginRight": "15px"}}><a href="/notebook" onClick={(e) => { if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return; e.preventDefault(); navigate("/notebook"); }}>{"Notebook"}</a></li>
        <li style={{"display": "inline-block", "marginRight": "15px"}}><a href="/about" onClick={(e) => { if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return; e.preventDefault(); navigate("/about"); }}>{"About"}</a></li>
      </ul>
    </nav>
    <div id="notebook_heading">
      <p id="notebook_heading_title" style={{"fontSize": "26px", "fontWeight": "700"}}>{"What has been recorded, and what is at risk"}</p>
      <p id="notebook_heading_lede" style={{"fontSize": "15px"}}>{"Records from the National Museum of Natural History, the water agency and the citizen-science platforms iNaturalist, Observation.org and naturgucker. Citizen science explains most of the growth since 2018, so yearly counts follow how much people record. Every source and its licence: About, in the menu."}</p>
    </div>
    <div id="notebook_board" />
    <div id="notebook_figures">
      <MetricCardBlock id="records_total" metric={{
          "metricTitle": "Records since 1950",
          "format": "number",
          "valueColor": "#2c3e50",
          "valueSize": 32,
          "showTrend": false,
          "positiveColor": "#27ae60",
          "negativeColor": "#e74c3c",
          "value": 0
        }} dataBinding={{"entity": "YearSummary", "endpoint": "/yearsummary/", "row_key_fields": ["id"], "data_field": "records", "aggregation": "sum"}} />
      <MetricCardBlock id="threatened_total" metric={{
          "metricTitle": "Records of threatened species",
          "format": "number",
          "valueColor": "#2c3e50",
          "valueSize": 32,
          "showTrend": false,
          "positiveColor": "#27ae60",
          "negativeColor": "#e74c3c",
          "value": 0
        }} dataBinding={{"entity": "YearSummary", "endpoint": "/yearsummary/", "row_key_fields": ["id"], "data_field": "threatened_records", "aggregation": "sum"}} />
      <MetricCardBlock id="invasive_total" metric={{
          "metricTitle": "Records of invasive species",
          "format": "number",
          "valueColor": "#2c3e50",
          "valueSize": 32,
          "showTrend": false,
          "positiveColor": "#27ae60",
          "negativeColor": "#e74c3c",
          "value": 0
        }} dataBinding={{"entity": "YearSummary", "endpoint": "/yearsummary/", "row_key_fields": ["id"], "data_field": "invasive_records", "aggregation": "sum"}} />
      <MetricCardBlock id="species_at_risk" metric={{
          "metricTitle": "Threatened, protected or invasive taxa",
          "format": "number",
          "valueColor": "#2c3e50",
          "valueSize": 32,
          "showTrend": false,
          "positiveColor": "#27ae60",
          "negativeColor": "#e74c3c",
          "value": 0
        }} dataBinding={{"entity": "SpeciesAtRisk", "endpoint": "/speciesatrisk/", "row_key_fields": ["id"], "aggregation": "count"}} />
    </div>
    <div id="notebook_charts">
      <ChartBlock id="records_per_year" chartType="bar-chart" title="Records per year, all species" color="#2f6b4f" chart={{
          "barWidth": 30,
          "orientation": "vertical",
          "showGrid": true,
          "showLegend": false,
          "showTooltip": true,
          "stacked": false,
          "animate": true,
          "legendPosition": "top",
          "gridColor": "#e0e0e0",
          "barGap": 4
        }} series={[
          {
            "name": "all_records",
            "label": "Records",
            "color": "#2f6b4f",
            "dataSource": "yearsummary",
            "endpoint": "/yearsummary/",
            "labelField": "year",
            "dataField": "records"
          }
        ]} />
      <ChartBlock id="invasive_per_year" chartType="line-chart" title="Records of invasive species per year" color="#a86a12" chart={{
          "lineWidth": 2,
          "curveType": "monotone",
          "showGrid": true,
          "showLegend": false,
          "showTooltip": true,
          "animate": true,
          "legendPosition": "top",
          "gridColor": "#e0e0e0",
          "dotSize": 0
        }} series={[
          {
            "name": "invasive",
            "label": "Records of invasive species (EU list)",
            "color": "#a86a12",
            "dataSource": "yearsummary",
            "endpoint": "/yearsummary/",
            "labelField": "year",
            "dataField": "invasive_records"
          }
        ]} />
    </div>
    <div id="species_section">
      <p id="species_section_title" style={{"fontSize": "20px", "fontWeight": "700"}}>{"Threatened, protected and invasive taxa"}</p>
      <p id="species_section_note" style={{"fontSize": "14px"}}>{"Threatened: vulnerable (VU), endangered (EN) or critically endangered (CR) on a Red List. Presence is counted in records and 2 km squares occupied; abundance in individuals counted, only on the records where the observer wrote a number (iNaturalist records never have one)."}</p>
    </div>
    <TableBlock id="species_table" title="Threatened, protected and invasive taxa" options={{
        "showHeader": true,
        "stripedRows": true,
        "showPagination": true,
        "rowsPerPage": 15,
        "actionButtons": false,
        "columns": [
          {
            "label": "Scientific name",
            "column_type": "field",
            "field": "scientific_name",
            "type": "str",
            "required": true
          },
          {
            "label": "Status",
            "column_type": "field",
            "field": "status",
            "type": "str",
            "required": true
          },
          {
            "label": "Records",
            "column_type": "field",
            "field": "records",
            "type": "int",
            "required": true
          },
          {
            "label": "Squares occupied",
            "column_type": "field",
            "field": "squares_occupied",
            "type": "int",
            "required": true
          },
          {
            "label": "Individuals counted",
            "column_type": "field",
            "field": "individuals_counted",
            "type": "int",
            "required": true
          },
          {
            "label": "Last recorded",
            "column_type": "field",
            "field": "last_year",
            "type": "int",
            "required": true
          }
        ],
        "formColumns": [
          {
            "column_type": "field",
            "field": "scientific_name",
            "label": "scientific_name",
            "type": "str",
            "required": true,
            "defaultValue": null,
            "nullable": false
          },
          {
            "column_type": "field",
            "field": "kingdom",
            "label": "kingdom",
            "type": "str",
            "required": true,
            "defaultValue": null,
            "nullable": false
          },
          {
            "column_type": "field",
            "field": "red_list_category",
            "label": "red_list_category",
            "type": "str",
            "required": true,
            "defaultValue": null,
            "nullable": false
          },
          {
            "column_type": "field",
            "field": "threatened",
            "label": "threatened",
            "type": "str",
            "required": true,
            "defaultValue": null,
            "nullable": false
          },
          {
            "column_type": "field",
            "field": "invasive",
            "label": "invasive",
            "type": "str",
            "required": true,
            "defaultValue": null,
            "nullable": false
          },
          {
            "column_type": "field",
            "field": "legally_protected",
            "label": "legally_protected",
            "type": "str",
            "required": true,
            "defaultValue": null,
            "nullable": false
          },
          {
            "column_type": "field",
            "field": "status",
            "label": "status",
            "type": "str",
            "required": true,
            "defaultValue": null,
            "nullable": false
          },
          {
            "column_type": "field",
            "field": "records",
            "label": "records",
            "type": "int",
            "required": true,
            "defaultValue": null,
            "nullable": false
          },
          {
            "column_type": "field",
            "field": "squares_occupied",
            "label": "squares_occupied",
            "type": "int",
            "required": true,
            "defaultValue": null,
            "nullable": false
          },
          {
            "column_type": "field",
            "field": "individuals_counted",
            "label": "individuals_counted",
            "type": "int",
            "required": true,
            "defaultValue": null,
            "nullable": false
          },
          {
            "column_type": "field",
            "field": "records_with_count",
            "label": "records_with_count",
            "type": "int",
            "required": true,
            "defaultValue": null,
            "nullable": false
          },
          {
            "column_type": "field",
            "field": "last_year",
            "label": "last_year",
            "type": "int",
            "required": true,
            "defaultValue": null,
            "nullable": false
          }
        ]
      }} dataBinding={{"entity": "SpeciesAtRisk", "endpoint": "/speciesatrisk/", "row_key_fields": ["id"]}} />
    <AgentComponent id="assistant_panel" agent-name="species_assistant" agent-title="Ask the data" />    </div>
  );
};

export default WhatHasBeenRecordedAndWhatIsAtRisk;
