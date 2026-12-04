// Hand-written: the charts, maps and forecasts the assistant makes ("views").
// app/build_app.py copies it into src/components/ after each generation, next to AgentComponent.tsx.
//
// How a view gets here: an agent tool stores it as JSON (schema "lux-view/1", described in app/build_app.py)
// and the answer carries the marker [[view:<id>]]. The chat panel cuts the marker out of the text, fetches
// GET /explorer/api/views/<id> and draws the view under the answer. From there the user (or the assistant,
// with `pin` or `replace`) puts it on the page: on the board at the top of the Notebook screen (the only
// board; the Explorer, Species Invader and other screens keep their whole space), or in place of one of the Notebook's own charts. Where views sit on the page is kept in localStorage, so it survives a reload.
import React, { useEffect, useLayoutEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { createPortal } from "react-dom";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import {
  Area, Bar, CartesianGrid, ComposedChart, Line, ReferenceArea, ReferenceLine, ResponsiveContainer, Tooltip, XAxis,
  YAxis,
} from "recharts";
import { API_BASE_URL } from "../api/generated/client";

// ---------------------------------------------------------------------------------------------------------
// The view document (same schema as the tools write)
// ---------------------------------------------------------------------------------------------------------
export type Role = "records" | "threatened" | "invasive" | "context" | "forecast";
export interface ViewSeries { key: string; label: string; role: Role }
export interface ViewForecast {
  from: number; lower: string; upper: string; level: number; method: string;
  fitted: [number, number]; excluded: { year: number; reason: string }[];
}
export interface ViewPoint { lat: number; lon: number; label: string; value: number | null }
export interface View {
  schema: string; id: string; kind: "chart" | "map"; title: string; note: string; created: string; sql: string;
  replace: string | null; pin: boolean;
  chart_type: "bar" | "line" | "area" | null; x: string | null; x_kind: "year" | "category" | null;
  unit: "records" | "percent"; series: ViewSeries[]; rows: Record<string, any>[]; forecast: ViewForecast | null;
  points: ViewPoint[]; value_label: string | null; role: Role | null;
}

/** The marker the tools return; the model is told to copy it onto a line of its own. */
const MARKER = /`?\[\[view:([0-9a-f]{16})\]\]`?/g;

/** Text and view ids in the order they appear in an answer. */
export function splitAnswer(text: string): { text: string; views: string[] }[] {
  const parts: { text: string; views: string[] }[] = [];
  let last = 0;
  let match: RegExpExecArray | null;
  MARKER.lastIndex = 0;
  let current = { text: "", views: [] as string[] };
  while ((match = MARKER.exec(text)) !== null) {
    current.text += text.slice(last, match.index);
    if (current.text.trim()) { parts.push(current); current = { text: "", views: [] }; }
    if (!current.views.includes(match[1])) current.views.push(match[1]);
    last = match.index + match[0].length;
  }
  current.text += text.slice(last);
  if (current.text.trim() || current.views.length) parts.push(current);
  // a part's views are drawn after its text: move views that precede text onto the previous part
  return parts.flatMap((part) => (part.text.trim() ? [part] : part.views.length ? [{ text: "", views: part.views }] : []));
}

// The page's own elements a view may stand in for (names from the GUI model in app/build_app.py).
export const PAGE_ELEMENTS: Record<string, { title: string; screen: string; kind: "chart" | "map" }> = {
  records_per_year: { title: "Records per year, all species", screen: "Notebook", kind: "chart" },
  invasive_per_year: { title: "Records of invasive species per year", screen: "Notebook", kind: "chart" },
};

// ---------------------------------------------------------------------------------------------------------
// Loading views (each id is fetched once; views never change)
// ---------------------------------------------------------------------------------------------------------
const loaded = new Map<string, Promise<View>>();

function loadView(id: string): Promise<View> {
  let pending = loaded.get(id);
  if (!pending) {
    pending = fetch(`${API_BASE_URL}/explorer/api/views/${id}`).then((response) => {
      if (!response.ok) throw new Error(response.status === 404 ? "missing" : `HTTP ${response.status}`);
      return response.json() as Promise<View>;
    });
    pending.catch(() => loaded.delete(id));   // a failed fetch may be retried later
    loaded.set(id, pending);
  }
  return pending;
}

function useView(id: string): { view: View | null; error: string | null } {
  const [state, setState] = useState<{ view: View | null; error: string | null }>({ view: null, error: null });
  useEffect(() => {
    let live = true;
    setState({ view: null, error: null });
    loadView(id).then((view) => { if (live) setState({ view, error: null }); },
                      (error: Error) => { if (live) setState({ view: null, error: error.message }); });
    return () => { live = false; };
  }, [id]);
  return state;
}

// ---------------------------------------------------------------------------------------------------------
// Where views sit on the page: one small store, saved in localStorage, shared by every screen
// ---------------------------------------------------------------------------------------------------------
interface Placement {
  board: string[];                     // view ids on the board, newest first
  replaced: Record<string, string>;    // page element name -> view id shown in its place
  handled: string[];                   // views whose own `pin` / `replace` was applied once already
}
const STORAGE_KEY = "lux-explorer.page-views.v1";
const EMPTY: Placement = { board: [], replaced: {}, handled: [] };

function readPlacement(): Placement {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return EMPTY;
    const parsed = JSON.parse(raw);
    const ids = (list: unknown) => (Array.isArray(list) ? list.filter((v) => /^[0-9a-f]{16}$/.test(String(v))) : []);
    const replaced: Record<string, string> = {};
    if (parsed && typeof parsed.replaced === "object") {
      Object.keys(parsed.replaced).forEach((name) => {
        if (PAGE_ELEMENTS[name] && /^[0-9a-f]{16}$/.test(String(parsed.replaced[name]))) {
          replaced[name] = String(parsed.replaced[name]);
        }
      });
    }
    return { board: ids(parsed?.board), replaced, handled: ids(parsed?.handled).slice(-200) };
  } catch {
    return EMPTY;
  }
}

let placement: Placement = typeof window === "undefined" ? EMPTY : readPlacement();
const listeners = new Set<() => void>();

function update(change: (current: Placement) => Placement) {
  placement = change(placement);
  try { window.localStorage.setItem(STORAGE_KEY, JSON.stringify(placement)); } catch { /* private mode: keep it in memory */ }
  listeners.forEach((listener) => listener());
}

export const pageViews = {
  pin: (id: string) => update((p) => ({ ...p, board: [id, ...p.board.filter((v) => v !== id)] })),
  unpin: (id: string) => update((p) => ({ ...p, board: p.board.filter((v) => v !== id) })),
  replace: (target: string, id: string) => update((p) => ({
    ...p, replaced: { ...p.replaced, [target]: id }, board: p.board.filter((v) => v !== id) })),
  restore: (target: string) => update((p) => {
    const replaced = { ...p.replaced };
    delete replaced[target];
    return { ...p, replaced };
  }),
  /** Apply what the assistant asked for (pin or replace) once per view, never again after a reload. */
  applyOnce: (view: View) => {
    if (placement.handled.includes(view.id)) return;
    update((p) => ({ ...p, handled: [...p.handled, view.id].slice(-200) }));
    if (view.replace && PAGE_ELEMENTS[view.replace]) pageViews.replace(view.replace, view.id);
    else if (view.pin) pageViews.pin(view.id);
  },
};

function usePlacement(): Placement {
  return useSyncExternalStore(
    (listener) => { listeners.add(listener); return () => { listeners.delete(listener); }; },
    () => placement,
    () => EMPTY,
  );
}

// Another tab changed the page: follow it.
if (typeof window !== "undefined") {
  window.addEventListener("storage", (event) => {
    if (event.key === STORAGE_KEY) { placement = readPlacement(); listeners.forEach((listener) => listener()); }
  });
}

// ---------------------------------------------------------------------------------------------------------
// Look
// ---------------------------------------------------------------------------------------------------------
const C = { ink: "#14211d", muted: "#55635d", ground: "#e8ede7", sheet: "#ffffff", line: "#c9d3cb", grid: "#e3e9e4",
            moss: "#2f6b4f", mossSoft: "#dbe8df", rowan: "#b3261e", amber: "#a86a12", context: "#8fae9b",
            forecast: "#3f5a8a", forecastSoft: "#e4e9f2" };
const ROLE_COLOR: Record<Role, string> = { records: C.moss, threatened: C.rowan, invasive: C.amber,
                                           context: C.context, forecast: C.forecast };
const UI = "'Public Sans', system-ui, -apple-system, 'Segoe UI', sans-serif";

/** Class-based styles: focus rings, hover, narrow screens and reduced motion cannot be inline styles. */
export const VIEW_CSS = `
.av-figure { margin: 12px 0 6px; border: 1px solid ${C.line}; border-radius: 4px; background: ${C.sheet};
  padding: 12px 12px 10px; }
.av-title { margin: 0; font: 600 14px/1.35 ${UI}; color: ${C.ink}; letter-spacing: -0.005em; }
.av-note { margin: 3px 0 0; font: 12.5px/1.45 ${UI}; color: ${C.muted}; }
.av-plot { margin-top: 10px; }
.av-key { display: flex; flex-wrap: wrap; gap: 4px 14px; margin: 6px 0 0; padding: 0; list-style: none;
  font: 12px/1.4 ${UI}; color: ${C.muted}; }
.av-key li { display: flex; align-items: center; gap: 6px; }
.av-swatch { display: inline-block; flex: none; }
.av-hatch { background: repeating-linear-gradient(135deg, ${C.forecast}66 0 1.5px, ${C.forecastSoft} 1.5px 5px);
  border: 1px solid ${C.forecast}55; }
.av-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 12px; margin-top: 10px;
  font: 13px/1.4 ${UI}; color: ${C.muted}; }
.av-button { border: 1px solid ${C.line}; background: ${C.sheet}; color: ${C.ink}; border-radius: 4px;
  padding: 5px 10px; font: 500 13px ${UI}; cursor: pointer; }
.av-button:hover { background: ${C.mossSoft}; border-color: ${C.moss}; }
.av-button--strong { background: ${C.ink}; border-color: ${C.ink}; color: #fff; }
.av-button--strong:hover { background: ${C.moss}; border-color: ${C.moss}; }
.av-button:focus-visible, .av-sql summary:focus-visible { outline: 2px solid ${C.ink}; outline-offset: 2px; }
.av-state { color: ${C.ink}; font-weight: 500; }
.av-message { margin: 10px 0 4px; font: 13px/1.45 ${UI}; color: ${C.muted}; }

/* on the page: a sheet like the page's own charts, with an ink rule that says the assistant drew it */
.av-card { background: ${C.sheet}; border: 1px solid ${C.line}; border-top: 3px solid ${C.ink}; border-radius: 4px;
  padding: 14px 18px 12px; box-sizing: border-box; min-width: 0; font-family: ${UI}; color: ${C.ink}; }
.av-card-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; }
.av-card .av-title { font-size: 16px; }
.av-card .av-note { font-size: 13px; }
.av-by { margin: 0 0 6px; font: 12.5px/1.4 ${UI}; color: ${C.muted}; }
.av-card-actions { display: flex; flex-wrap: wrap; gap: 6px; justify-content: flex-end; flex: none; }
.av-sql { margin-top: 8px; font: 12.5px ${UI}; color: ${C.muted}; }
.av-sql summary { cursor: pointer; width: max-content; }
.av-sql pre { margin: 6px 0 0; padding: 10px; background: ${C.ground}; border-radius: 4px; white-space: pre-wrap;
  overflow-wrap: anywhere; font: 12px/1.45 ui-monospace, SFMono-Regular, Menlo, monospace; color: ${C.ink}; }
.av-board { display: grid; grid-template-columns: minmax(0, 1fr); gap: 12px; }
.av-tooltip { background: ${C.sheet}; border: 1px solid ${C.line}; border-radius: 4px; padding: 8px 10px;
  font: 12.5px/1.45 ${UI}; color: ${C.ink}; font-variant-numeric: tabular-nums; }
.av-tooltip b { font-weight: 600; }
.av-map { border-radius: 3px; overflow: hidden; border: 1px solid ${C.line}; }
.av-map .leaflet-tooltip { font: 12.5px/1.4 ${UI}; color: ${C.ink}; border-color: ${C.line}; box-shadow: none; }
.av-plot .recharts-text { font-family: ${UI}; font-size: 12px; fill: ${C.muted}; }
.av-plot .recharts-wrapper:focus, .av-plot svg:focus { outline: none; }
@media (max-width: 700px) {
  .av-card-head { flex-direction: column; }
  .av-card-actions { justify-content: flex-start; }
}
`;

const reducedMotion = () =>
  typeof window !== "undefined" && !!window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

// ---------------------------------------------------------------------------------------------------------
// Numbers
// ---------------------------------------------------------------------------------------------------------
function formatValue(value: unknown, unit: View["unit"]): string {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "no data";
  const number = Number(value);
  if (unit === "percent") return `${number.toLocaleString("en-US", { maximumSignificantDigits: 3 })}%`;
  return number.toLocaleString("en-US", { maximumFractionDigits: 2 });
}

function formatTick(value: unknown, unit: View["unit"]): string {
  const number = Number(value);
  if (!Number.isFinite(number)) return String(value ?? "");
  if (unit === "percent") return `${number.toLocaleString("en-US", { maximumSignificantDigits: 3 })}%`;
  return Math.abs(number) >= 10000
    ? new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 }).format(number)
    : number.toLocaleString("en-US");
}

const shorten = (text: string, max: number) => (text.length > max ? `${text.slice(0, max - 1)}…` : text);

/** Rows ready to draw: every year present (so the axis is to scale) and the interval as one [low, high] key. */
function chartRows(view: View): Record<string, any>[] {
  const x = view.x || "x";
  let rows = view.rows.map((row) => ({ ...row }));
  if (view.x_kind === "year" && rows.length) {
    const byYear = new Map<number, Record<string, any>>();
    rows.forEach((row) => byYear.set(Number(row[x]), row));
    const years = rows.map((row) => Number(row[x]));
    const filled: Record<string, any>[] = [];
    for (let year = Math.min(...years); year <= Math.max(...years); year += 1) {
      filled.push(byYear.get(year) || { [x]: year });
    }
    rows = filled;
  }
  const f = view.forecast;
  if (f) {
    rows.forEach((row) => {
      if (row[f.lower] !== undefined && row[f.lower] !== null) row.__band = [row[f.lower], row[f.upper]];
    });
  }
  return rows;
}

// ---------------------------------------------------------------------------------------------------------
// Chart
// ---------------------------------------------------------------------------------------------------------
function ChartTooltip({ active, payload, label, view }: any) {
  if (!active || !payload || !payload.length) return null;
  const row = payload[0].payload as Record<string, any>;
  const f: ViewForecast | null = view.forecast;
  const isForecastYear = f && Number(row[view.x]) >= f.from;
  return (
    <div className="av-tooltip">
      <div><b>{String(label ?? row[view.x])}</b>{isForecastYear ? " (forecast)" : ""}</div>
      {view.series.map((s: ViewSeries) => {
        const value = row[s.key];
        if (value === undefined || value === null) return null;
        if (s.role === "forecast" && f && Number(row[view.x]) < f.from) return null;   // the joining point
        return (
          <div key={s.key} style={{ display: "flex", alignItems: "center", gap: 6 }}>
            <span className="av-swatch" style={{ width: 8, height: 8, borderRadius: 2, background: ROLE_COLOR[s.role] }} />
            <span>{s.label}: <b>{formatValue(value, view.unit)}</b></span>
          </div>
        );
      })}
      {f && isForecastYear && row[f.lower] !== undefined && (
        <div style={{ color: C.muted }}>
          {f.level}% interval: {formatValue(row[f.lower], view.unit)} to {formatValue(row[f.upper], view.unit)}
        </div>
      )}
    </div>
  );
}

function ChartKey({ view }: { view: View }) {
  const f = view.forecast;
  if (view.series.length < 2 && !f) return null;
  return (
    <ul className="av-key" aria-hidden="true">
      {view.series.map((s) => (
        <li key={s.key}>
          {s.role === "forecast" ? (
            <svg className="av-swatch" width="18" height="8"><line x1="0" y1="4" x2="18" y2="4" stroke={C.forecast}
              strokeWidth="2" strokeDasharray="4 3" /></svg>
          ) : view.chart_type === "bar" ? (
            <span className="av-swatch" style={{ width: 10, height: 10, borderRadius: 2, background: ROLE_COLOR[s.role] }} />
          ) : (
            <svg className="av-swatch" width="18" height="8"><line x1="0" y1="4" x2="18" y2="4"
              stroke={ROLE_COLOR[s.role]} strokeWidth="2" /></svg>
          )}
          {s.label}
        </li>
      ))}
      {f && <li><span className="av-swatch av-hatch" style={{ width: 16, height: 10, borderRadius: 1 }} />{f.level}% interval</li>}
    </ul>
  );
}

/** A text description of the chart for screen readers. */
function describe(view: View): string {
  const parts = [`${view.title}.`, view.note];
  const f = view.forecast;
  if (f) {
    const ahead = view.rows.filter((row) => Number(row[view.x || "year"]) >= f.from);
    parts.push(ahead.map((row) => `${row[view.x || "year"]}: ${formatValue(row.forecast, view.unit)} `
      + `(${formatValue(row[f.lower], view.unit)} to ${formatValue(row[f.upper], view.unit)})`).join("; "));
  }
  return parts.filter(Boolean).join(" ");
}

export function ViewChart({ view, height }: { view: View; height: number }) {
  const rows = useMemo(() => chartRows(view), [view]);
  const uid = useMemo(() => `av-${view.id}-${Math.random().toString(36).slice(2, 8)}`, [view.id]);
  const x = view.x || "x";
  const f = view.forecast;
  const animate = !reducedMotion();
  const horizontal = view.chart_type === "bar" && view.x_kind !== "year";
  const longest = horizontal ? Math.max(...rows.map((row) => String(row[x] ?? "").length), 4) : 0;
  const plotHeight = horizontal ? Math.max(height, rows.length * 26 + 30) : height;
  const valueAxis = {
    tickFormatter: (v: unknown) => formatTick(v, view.unit), allowDecimals: view.unit === "percent",
    tickLine: false, axisLine: false, stroke: C.muted, domain: [0, "auto"] as [number, string],
  };
  const lastObserved = f ? f.from - 1 : null;
  const lastYear = f && rows.length ? Number(rows[rows.length - 1][x]) : null;

  return (
    <figure className="av-plot" style={{ margin: "10px 0 0" }} role="img" aria-label={describe(view)}>
      <ResponsiveContainer width="100%" height={plotHeight}>
        <ComposedChart data={rows} layout={horizontal ? "vertical" : "horizontal"}
          margin={{ top: f ? 18 : 6, right: horizontal ? 16 : 10, bottom: 0, left: 0 }}>
          <defs>
            <pattern id={`${uid}-hatch`} width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
              <rect width="6" height="6" fill={C.forecastSoft} />
              <line x1="0" y1="0" x2="0" y2="6" stroke={C.forecast} strokeOpacity="0.45" strokeWidth="1.6" />
            </pattern>
          </defs>
          <CartesianGrid stroke={C.grid} vertical={horizontal} horizontal={!horizontal} />
          {horizontal ? (
            <>
              <XAxis type="number" {...valueAxis} />
              <YAxis type="category" dataKey={x} width={Math.min(150, 12 + longest * 6.6)} tickLine={false}
                axisLine={{ stroke: C.line }} interval={0} tickFormatter={(v: unknown) => shorten(String(v ?? ""), 22)} />
            </>
          ) : (
            <>
              <XAxis dataKey={x} tickLine={false} axisLine={{ stroke: C.line }} minTickGap={14}
                interval="preserveStartEnd"
                tickFormatter={(v: unknown) => shorten(String(v ?? ""), 12)} />
              <YAxis width={view.unit === "percent" ? 48 : 46} {...valueAxis} />
            </>
          )}
          <Tooltip content={(props: any) => <ChartTooltip {...props} view={view} />}
            cursor={{ fill: "rgba(20, 33, 29, 0.05)", stroke: C.line }} isAnimationActive={false} />
          {f && (
            <Area dataKey="__band" stroke="none" fill={`url(#${uid}-hatch)`} isAnimationActive={false}
              activeDot={false} connectNulls={false} legendType="none" />
          )}
          {f && lastObserved !== null && lastYear !== null && lastYear > lastObserved && (
            <ReferenceArea x1={lastObserved} x2={lastYear} fill={C.forecast} fillOpacity={0.04} stroke="none"
              ifOverflow="hidden"
              label={(props: any) => {
                const box = props.viewBox || {};
                const width = Number(box.width) || 0;
                const text = width >= 118 ? `Forecast from ${f.from}` : "Forecast";
                return (
                  <text x={(box.x ?? 0) + width / 2} y={(box.y ?? 0) - 6} fill={C.forecast} textAnchor="middle"
                    style={{ font: `600 11.5px ${UI}` }}>
                    {text}
                  </text>
                );
              }} />
          )}
          {f && lastObserved !== null && (
            <ReferenceLine x={lastObserved} stroke={C.forecast} strokeOpacity={0.6} strokeDasharray="2 3" />
          )}
          {view.series.map((s) => {
            const color = ROLE_COLOR[s.role];
            if (s.role === "forecast") {
              return <Line key={s.key} dataKey={s.key} name={s.label} stroke={color} strokeWidth={2}
                strokeDasharray="6 4" dot={{ r: 2.5, fill: C.sheet, stroke: color, strokeWidth: 1.5 }}
                activeDot={{ r: 4 }} isAnimationActive={animate} connectNulls={false} />;
            }
            if (view.chart_type === "bar") {
              return <Bar key={s.key} dataKey={s.key} name={s.label} fill={color} isAnimationActive={animate}
                maxBarSize={horizontal ? 18 : 28} radius={horizontal ? [0, 2, 2, 0] : [2, 2, 0, 0]} />;
            }
            if (view.chart_type === "area") {
              return <Area key={s.key} dataKey={s.key} name={s.label} stroke={color} strokeWidth={2} fill={color}
                fillOpacity={0.16} isAnimationActive={animate} connectNulls={false} />;
            }
            return <Line key={s.key} dataKey={s.key} name={s.label} stroke={color} strokeWidth={2}
              dot={rows.length <= 30 ? { r: 2, fill: color, stroke: color } : false} activeDot={{ r: 4 }}
              isAnimationActive={animate} connectNulls={false} />;
          })}
        </ComposedChart>
      </ResponsiveContainer>
      <ChartKey view={view} />
    </figure>
  );
}

// ---------------------------------------------------------------------------------------------------------
// Map (Leaflet, with the same tiles as the page's maps)
// ---------------------------------------------------------------------------------------------------------
const escapeHtml = (value: unknown) => String(value).replace(/[&<>"']/g, (c) => (
  { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" } as Record<string, string>)[c]);

export function ViewMap({ view, height }: { view: View; height: number }) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!box.current || !view.points.length) return;
    const map = L.map(box.current, { scrollWheelZoom: false, zoomAnimation: !reducedMotion(),
                                     fadeAnimation: !reducedMotion(), attributionControl: true });
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
      maxZoom: 18,
    }).addTo(map);
    const color = ROLE_COLOR[(view.role as Role) || "records"] || C.moss;
    const largest = Math.max(1, ...view.points.map((p) => (p.value ?? 0)));
    const layer = L.featureGroup();
    // the largest circles first, so small ones stay on top and can be hovered
    view.points.slice().sort((a, b) => (b.value ?? 0) - (a.value ?? 0)).forEach((point) => {
      const radius = point.value === null ? 5 : 3 + 13 * Math.sqrt(Math.max(0, point.value) / largest);
      const value = point.value === null ? "" : `<br>${escapeHtml(view.value_label || "Value")}: ${
        escapeHtml(formatValue(point.value, "records"))}`;
      L.circleMarker([point.lat, point.lon], { radius, color, weight: 1, opacity: 0.9, fillColor: color,
                                               fillOpacity: 0.42 })
        .bindTooltip(`<b>${escapeHtml(point.label)}</b>${value}`, { direction: "top", offset: [0, -radius] })
        .addTo(layer);
    });
    layer.addTo(map);
    const bounds = layer.getBounds();
    if (bounds.isValid()) map.fitBounds(bounds, { padding: [18, 18], maxZoom: 12 });
    else map.setView([49.78, 6.13], 9);
    // the box may get its size after the first paint (portal, panel): measure again
    const resize = new ResizeObserver(() => map.invalidateSize());
    resize.observe(box.current);
    return () => { resize.disconnect(); map.remove(); };
  }, [view]);
  const total = view.points.reduce((sum, p) => sum + (p.value ?? 0), 0);
  return (
    <div className="av-plot">
      <div ref={box} className="av-map" style={{ height }} role="img"
        aria-label={`${view.title}. Map with ${view.points.length} points; ${view.value_label || "value"} in total ${
          formatValue(total, "records")}.`} />
      <ul className="av-key" aria-hidden="true">
        <li><span className="av-swatch" style={{ width: 10, height: 10, borderRadius: "50%",
          background: `${ROLE_COLOR[(view.role as Role) || "records"]}6b`,
          border: `1px solid ${ROLE_COLOR[(view.role as Role) || "records"]}` }} />
          Circle size: {(view.value_label || "value").toLowerCase()}</li>
      </ul>
    </div>
  );
}

function ViewBody({ view, height }: { view: View; height: number }) {
  return view.kind === "map" ? <ViewMap view={view} height={height} /> : <ViewChart view={view} height={height} />;
}

// ---------------------------------------------------------------------------------------------------------
// In the chat: under the answer it belongs to
// ---------------------------------------------------------------------------------------------------------
export function InlineView({ id }: { id: string }) {
  const { view, error } = useView(id);
  const where = usePlacement();
  useEffect(() => {
    if (view) pageViews.applyOnce(view);   // what the assistant asked for (pin or replace), once per view
  }, [view]);
  if (error) {
    return <p className="av-message">{error === "missing"
      ? "This chart is no longer stored on the server. Ask again to draw it."
      : "The chart could not be loaded. Check that the backend is running, then ask again."}</p>;
  }
  if (!view) return <p className="av-message" role="status">Loading the chart…</p>;
  const replacing = Object.keys(where.replaced).find((name) => where.replaced[name] === id);
  const onBoard = where.board.includes(id);
  return (
    <figure className="av-figure">
      <figcaption>
        <p className="av-title">{view.title}</p>
        {view.note && <p className="av-note">{view.note}</p>}
      </figcaption>
      <ViewBody view={view} height={view.kind === "map" ? 230 : 190} />
      <div className="av-actions">
        {replacing ? (
          <>
            <span className="av-state">Shown in place of “{PAGE_ELEMENTS[replacing].title}”</span>
            <button type="button" className="av-button" onClick={() => pageViews.restore(replacing)}>
              Restore original {PAGE_ELEMENTS[replacing].kind}
            </button>
          </>
        ) : onBoard ? (
          <>
            <span className="av-state">On the Notebook</span>
            <button type="button" className="av-button" onClick={() => pageViews.unpin(id)}>Remove from the Notebook</button>
          </>
        ) : (
          <>
            <button type="button" className="av-button av-button--strong" onClick={() => pageViews.pin(id)}>
              Put on the Notebook
            </button>
            {view.replace && PAGE_ELEMENTS[view.replace] && (
              <button type="button" className="av-button" onClick={() => pageViews.replace(view.replace as string, id)}>
                Use in place of “{PAGE_ELEMENTS[view.replace].title}”
              </button>
            )}
          </>
        )}
      </div>
    </figure>
  );
}

// ---------------------------------------------------------------------------------------------------------
// On the page: the board at the top of the Notebook, and views in place of the page's own charts
// ---------------------------------------------------------------------------------------------------------
function PageCard({ id, target, screen }: { id: string; target?: string; screen: string }) {
  const { view, error } = useView(id);
  const original = target ? PAGE_ELEMENTS[target] : null;
  const elsewhere = original && original.screen !== screen;
  const remove = () => (target ? pageViews.restore(target) : pageViews.unpin(id));
  const removeLabel = original ? `Restore original ${original.kind}` : "Remove";
  if (error) {
    return (
      <section className="av-card">
        <div className="av-card-head">
          <p className="av-note" style={{ margin: 0 }}>A chart the assistant made is no longer stored on the server.</p>
          <button type="button" className="av-button" onClick={remove}>{removeLabel}</button>
        </div>
      </section>
    );
  }
  return (
    <section className="av-card"
      aria-label={view ? `${view.title}, from the assistant` : "Chart from the assistant"}>
      <div className="av-card-head">
        <div style={{ minWidth: 0 }}>
          <p className="av-by">
            {original ? `The assistant's version of “${original.title}”${elsewhere ? ` (on the ${original.screen} screen)` : ""}`
                      : "From the assistant"}
          </p>
          <h3 className="av-title" style={{ margin: 0 }}>{view ? view.title : "Loading…"}</h3>
          {view?.note && <p className="av-note">{view.note}</p>}
        </div>
        <div className="av-card-actions">
          <button type="button" className="av-button" onClick={remove}>{removeLabel}</button>
        </div>
      </div>
      {view && <ViewBody view={view} height={view.kind === "map" ? (target ? 400 : 360) : (target ? 320 : 280)} />}
      {view?.sql && (
        <details className="av-sql">
          <summary>Show the query</summary>
          <pre>{view.sql}</pre>
        </details>
      )}
    </section>
  );
}

/** A box placed just before a page element, for the view that stands in for it. */
function InPlace({ target, element, id, screen }: { target: string; element: HTMLElement; id: string; screen: string }) {
  const [host, setHost] = useState<HTMLElement | null>(null);
  useLayoutEffect(() => {
    const slot = document.createElement("div");
    slot.className = "av-slot";
    slot.dataset.replaces = target;
    element.parentElement?.insertBefore(slot, element);
    setHost(slot);
    return () => { slot.remove(); };
  }, [element, target]);
  return host ? createPortal(<PageCard id={id} target={target} screen={screen} />, host) : null;
}

/**
 * Everything the assistant put on this screen. `screen` is the element of the screen (the parent of the
 * chat panel); its board is the empty container named <screen>_board in the GUI model.
 */
// ---------------------------------------------------------------------------------------------------------
// The Notebook's own tools: export the page as a PDF, and take any block off the page (and bring it back)
// ---------------------------------------------------------------------------------------------------------
const HIDDEN_KEY = "species-invader:notebook-hidden";
function readHidden(): string[] {
  try {
    const list = JSON.parse(window.localStorage.getItem(HIDDEN_KEY) || "[]");
    return Array.isArray(list) ? list.filter((v) => /^[A-Za-z][\w-]*$/.test(String(v))) : [];
  } catch { return []; }
}
function exportPdf() {
  const title = document.title;
  document.title = `Species Invader notebook ${new Date().toISOString().slice(0, 10)}`;   // the PDF's file name
  window.print();
  document.title = title;
}
/** The blocks of the screen that can be taken off: each chart on its own, every other block as a whole. */
function removableBlocks(screen: HTMLElement): HTMLElement[] {
  const blocks: HTMLElement[] = [];
  Array.from(screen.children).forEach((child) => {
    const el = child as HTMLElement;
    // a table's heading goes with its table: one "Remove" for both (see the pairing in PageViews)
    if (!el.id || /_(menu|board|heading|section)$/.test(el.id) || el.id === "assistant_panel") return;
    const charts = Object.keys(PAGE_ELEMENTS).map((id) => el.querySelector<HTMLElement>(`#${id}`)).filter(Boolean) as HTMLElement[];
    if (charts.length) blocks.push(...charts); else blocks.push(el);
  });
  return blocks;
}

export function PageViews({ screen }: { screen: HTMLElement | null }) {
  const where = usePlacement();
  const [, rerender] = useState(0);
  const [hiddenOwn, setHiddenOwn] = useState<string[]>(readHidden);
  const saveHidden = (list: string[]) => {
    setHiddenOwn(list);
    try { window.localStorage.setItem(HIDDEN_KEY, JSON.stringify(list)); } catch { /* private mode */ }
  };
  // the page's charts can mount a moment after the panel: look again once they are there
  useEffect(() => {
    if (!screen) return;
    const observer = new MutationObserver(() => rerender((n) => n + 1));
    observer.observe(screen, { childList: true, subtree: false });
    return () => observer.disconnect();
  }, [screen]);
  if (!screen) return null;
  const name = screen.id;
  const board = screen.querySelector<HTMLElement>(":scope > [id$='_board']");
  const inPlace: { target: string; element: HTMLElement; id: string }[] = [];
  const elsewhere: { target: string; id: string }[] = [];
  Object.keys(where.replaced).forEach((target) => {
    const element = screen.querySelector<HTMLElement>(`#${target}`);
    if (element) inPlace.push({ target, element, id: where.replaced[target] });
    else elsewhere.push({ target, id: where.replaced[target] });
  });
  const hidden = inPlace.map((item) => `#${item.target}{display:none !important}`).join("\n");
  const boardItems = [...elsewhere.map((item) => ({ key: `r-${item.target}`, id: item.id, target: item.target as string | undefined })),
                      ...where.board.map((id) => ({ key: `b-${id}`, id, target: undefined as string | undefined }))];
  const notebook = name === "Notebook";
  const blocks = notebook ? removableBlocks(screen).filter((el) => !where.replaced[el.id]) : [];
  const shown = blocks.filter((el) => !hiddenOwn.includes(el.id));
  const ownCss = notebook
    ? [...blocks.map((el) => `#${el.id}{position:relative}`),
       ...hiddenOwn.map((id) => `#${id}{display:none !important}`),
       ...hiddenOwn.filter((id) => /_table$/.test(id)).map((id) => `#${id.replace(/_table$/, "_section")}{display:none !important}`)].join("\n")
    : "";
  return (
    <>
      {hidden && <style>{hidden}</style>}
      {ownCss && <style>{ownCss}</style>}
      {notebook && board && createPortal(
        <div className="nb-tools">
          <p className="nb-print-head">Species Invader · Notebook · exported {new Date().toLocaleDateString("en-GB")} · species-invader.besser-pearl.org
            <br />Built with BESSER, the open-source low-code platform of the Luxembourg Institute of Science and Technology (github.com/BESSER-PEARL/BESSER). Charts marked “From the assistant” were made by the app’s BESSER agent from the same records.</p>
          <button type="button" className="av-button av-button--strong" onClick={exportPdf}
                  title="Opens the print dialog: choose “Save as PDF”. The menu and the assistant are left out.">Export to PDF</button>
          {hiddenOwn.length > 0 && (
            <button type="button" className="av-button" onClick={() => saveHidden([])}>
              Bring back {hiddenOwn.length === 1 ? "the removed block" : `the ${hiddenOwn.length} removed blocks`}
            </button>
          )}
          <span className="nb-hint">Use “Remove” on any block to leave it out of the page and the PDF.</span>
        </div>,
        board,
      )}
      {shown.map((el) => createPortal(
        <button type="button" className="av-button nb-remove" onClick={() => saveHidden([...hiddenOwn, el.id])}
                aria-label="Remove this block from the Notebook" title="Remove this block from the Notebook and the PDF">Remove</button>,
        el, `nb-${el.id}`,
      ))}
      {inPlace.map((item) => <InPlace key={item.target} target={item.target} element={item.element} id={item.id} screen={name} />)}
      {board && boardItems.length > 0 && createPortal(
        <div className="av-board">
          {boardItems.map((item) => <PageCard key={item.key} id={item.id} target={item.target} screen={name} />)}
        </div>,
        board,
      )}
    </>
  );
}
