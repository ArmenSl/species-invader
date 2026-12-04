// Hand-written replacement for the chat component BESSER generates.
// app/build_app.py copies it over src/components/AgentComponent.tsx after each generation.
// It speaks the same websocket protocol as the generated one. It fills the box the page gives it
// (the stylesheet of the GUI model docks it as the right-hand column of every screen) and adds
// suggested questions, a "working" line and list formatting.
// Each question goes out with a first line "[Screen: <name>]" (the screen the user is on), which the
// agent's prompt explains; the user sees only their own words. Answers may carry view markers
// [[view:<id>]]: AssistantViews.tsx draws those charts and maps, here and on the page.
import React, { CSSProperties, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { InlineView, PageViews, VIEW_CSS, splitAnswer } from "./AssistantViews";

interface Props {
  id: string;
  "agent-name"?: string;
  "agent-title"?: string;
  styles?: CSSProperties;
}

type Message = { text: string; sender: "user" | "agent" };

const SUGGESTIONS = [
  "Forecast raccoon records to 2030",
  "Chart Asian hornet records per year in place of the invasive species chart",
  "Map where the raccoon was recorded since 2020",
  "Which threatened species were recorded most often in the last 5 years?",
  "Is there evidence that the Asian hornet affected bees and wasps?",
  "Which plants are endangered on the 2025 Red List but still recorded recently?",
];

const PANEL_DEFAULT = 420, PANEL_MIN = 300;
const C = { ink: "#14211d", muted: "#55635d", ground: "#e8ede7", sheet: "#ffffff", line: "#c9d3cb",
            moss: "#2f6b4f", mossSoft: "#dbe8df", rowan: "#b3261e", amber: "#a86a12" };

// Icon buttons of the panel header: square, quiet until hovered or focused
const ICON_CSS = `
.agent-icon { display: inline-flex; align-items: center; justify-content: center; width: 34px; height: 34px; flex: none;
  border: 1px solid ${C.line}; border-radius: 6px; background: ${C.sheet}; color: ${C.ink}; cursor: pointer; padding: 0; }
.agent-icon:hover { background: ${C.mossSoft}; color: ${C.ink}; }
.agent-icon:focus-visible { outline: 2px solid ${C.moss}; outline-offset: 1px; color: ${C.ink}; }
.agent-icon svg { width: 18px; height: 18px; }
.agent-open { flex: 1; min-height: 52px; width: 100%; border: none; background: ${C.sheet}; color: ${C.ink}; cursor: pointer;
  display: flex; flex-direction: column; align-items: center; gap: 14px; padding: 12px 0 18px; font-family: inherit; font-size: 14px; font-weight: 600; }
.agent-open:hover { background: ${C.ground}; }
.agent-open:focus-visible { outline: 2px solid ${C.moss}; outline-offset: -2px; }
.agent-open .agent-icon { pointer-events: none; color: ${C.ink}; border-color: ${C.line}; background: ${C.sheet}; }
`;
const Chevron = ({ to }: { to: "left" | "right" }) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2.2} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d={to === "left" ? "M15 5l-7 7 7 7" : "M9 5l7 7-7 7"} />
  </svg>
);
const NewChat = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M12 20h9" /><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4 12.5-12.5z" />
  </svg>
);
const UI = "'Public Sans', system-ui, -apple-system, 'Segoe UI', sans-serif";

// The conversation on screen survives a change of page (each page mounts its own component).
const history: Record<string, Message[]> = {};

/** The agent ends its answers with a line "Next: question | question | question": taken off the text and
 *  shown as buttons that ask the question. */
function followUps(text: string): { text: string; questions: string[] } {
  const lines = text.split("\n");
  for (let i = lines.length - 1; i >= 0 && i >= lines.length - 6; i--) {
    const match = /^\s*(?:Next|Suivant|Weiter)\s*:\s*(.+)$/i.exec(lines[i]);
    if (!match) continue;
    const questions = match[1].split("|").map((q) => q.trim().replace(/^[-•]\s*/, "")).filter((q) => q.length > 3 && q.length <= 140).slice(0, 3);
    if (!questions.length) break;
    lines.splice(i, 1);
    return { text: lines.join("\n").trimEnd(), questions };
  }
  return { text, questions: [] };
}

/** An answer: its text, with each chart or map drawn where its marker was. */
function answer(text: string): React.ReactNode {
  return splitAnswer(text).map((part, index) => (
    <React.Fragment key={index}>
      {part.text.trim() && formatted(part.text)}
      {part.views.map((view) => <InlineView key={view} id={view} />)}
    </React.Fragment>
  ));
}

/** Agent text as paragraphs and "- " lists. Text only: nothing from the agent is inserted as HTML. */
function formatted(text: string): React.ReactNode {
  const blocks: React.ReactNode[] = [];
  let items: string[] = [];
  const clean = (line: string) => line.replace(/\*\*(.+?)\*\*/g, "$1").replace(/(^|\s)\*(\S.*?)\*/g, "$1$2");
  const flush = () => {
    if (!items.length) return;
    blocks.push(
      <ul key={blocks.length} style={{ margin: "6px 0", paddingLeft: 20, listStyle: "disc" }}>
        {items.map((item, i) => <li key={i} style={{ margin: "3px 0", display: "list-item" }}>{item}</li>)}
      </ul>,
    );
    items = [];
  };
  text.split("\n").forEach((raw) => {
    const line = clean(raw).trimEnd();
    const bullet = line.match(/^\s*[-•]\s+(.*)$/);
    if (bullet) { items.push(bullet[1]); return; }
    flush();
    if (line.trim()) blocks.push(<p key={blocks.length} style={{ margin: "6px 0" }}>{line}</p>);
  });
  flush();
  return blocks;
}

export const AgentComponent: React.FC<Props> = ({
  id,
  "agent-name": agentName = "",
  "agent-title": agentTitle = "Ask the data",
}) => {
  const key = agentName || "agent";
  const [messages, setMessages] = useState<Message[]>(history[key] || []);
  const [input, setInput] = useState("");
  const [connected, setConnected] = useState(false);
  const [connecting, setConnecting] = useState(false);
  const [waiting, setWaiting] = useState(false);
  const wsRef = useRef<WebSocket | null>(null);
  const listRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const panelRef = useRef<HTMLElement>(null);
  // the screen this panel sits in (its parent, named after the screen in the GUI model)
  const [screen, setScreen] = useState<HTMLElement | null>(null);
  useLayoutEffect(() => { setScreen(panelRef.current?.parentElement ?? null); }, []);

  // The panel can be folded to a narrow rail so the screen's content gets the full width. The choice is kept
  // per screen; on the Home, Species Invader, Explorer and About screens it starts folded: their pages need the room.
  const [collapsed, setCollapsed] = useState(false);
  useLayoutEffect(() => {
    if (!screen) return;
    let saved: string | null = null;
    try { saved = localStorage.getItem(`assistant-collapsed:${screen.id}`); } catch { /* no storage */ }
    setCollapsed(saved === null ? ["Home", "Invader", "Explorer", "About"].includes(screen.id) : saved === "1");
  }, [screen]);
  // The open panel's width: drag its left edge, or focus the edge and use the arrow keys. One width for every
  // screen, kept in localStorage.
  const clampWidth = (px: number) => Math.round(Math.min(Math.max(PANEL_MIN, window.innerWidth - 480), Math.max(PANEL_MIN, px)));
  const [width, setWidth] = useState<number>(() => {
    let saved = 0;
    try { saved = Number(localStorage.getItem("assistant-width")) || 0; } catch { /* no storage */ }
    return saved ? clampWidth(saved) : PANEL_DEFAULT;
  });
  const [resizing, setResizing] = useState(false);
  const saveWidth = (px: number) => { try { localStorage.setItem("assistant-width", String(px)); } catch { /* no storage */ } };
  useEffect(() => {
    const onResize = () => setWidth((w) => clampWidth(w));
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);
  useLayoutEffect(() => {
    if (!screen) return;
    screen.style.setProperty("--panel", collapsed ? "52px" : `${width}px`);
    return () => { screen.style.removeProperty("--panel"); };
  }, [screen, collapsed, width]);
  // while dragging, the embedded pages (iframes) must not take the pointer
  useEffect(() => {
    if (!resizing) return;
    const frames = Array.from(document.querySelectorAll("iframe"));
    frames.forEach((f) => { f.style.pointerEvents = "none"; });
    document.body.style.cursor = "col-resize"; document.body.style.userSelect = "none";
    return () => {
      frames.forEach((f) => { f.style.pointerEvents = ""; });
      document.body.style.cursor = ""; document.body.style.userSelect = "";
    };
  }, [resizing]);
  const widthAt = (clientX: number) => clampWidth((panelRef.current?.getBoundingClientRect().right ?? window.innerWidth) - clientX);
  const fold = (value: boolean) => {
    setCollapsed(value);
    try { if (screen) localStorage.setItem(`assistant-collapsed:${screen.id}`, value ? "1" : "0"); } catch { /* no storage */ }
    if (!value) setTimeout(() => inputRef.current?.focus(), 0);
  };

  // What the Species Invader tool currently shows (sent by its page, embedded on the first screen).
  const invaderState = useRef<string>("");
  useEffect(() => {
    const onMessage = (event: MessageEvent) => {
      const frame = document.querySelector<HTMLIFrameElement>("#species_invader");
      if (!frame || event.source !== frame.contentWindow) return;       // only from the embedded tool
      const data = event.data;
      if (data && data.type === "species-invader:state" && typeof data.summary === "string") {
        invaderState.current = data.summary.replace(/\s+/g, " ").slice(0, 900);
      }
    };
    window.addEventListener("message", onMessage);
    return () => window.removeEventListener("message", onMessage);
  }, []);

  const agentUrl = useMemo(() => {
    const raw = import.meta.env.VITE_AGENT_URLS as string | undefined;
    if (raw && agentName) {
      try {
        const parsed = JSON.parse(raw);
        const name = agentName in parsed ? agentName : agentName.replace(/\s+/g, "_");
        if (parsed && parsed[name]) return parsed[name] as string;
      } catch {
        // fall through to the single-URL variable
      }
    }
    return import.meta.env.VITE_AGENT_URL || "ws://localhost:8765";
  }, [agentName]);

  useEffect(() => {
    let cancelled = false;
    let retry = 0;
    let timer: ReturnType<typeof setTimeout> | null = null;
    const scheduleRetry = () => {
      retry += 1;
      if (retry > 60) { setConnecting(false); return; }
      setConnecting(true);
      timer = setTimeout(connect, Math.min(30000, 2000 * retry));
    };
    const connect = () => {
      if (cancelled) return;
      setConnecting(true);
      let ws: WebSocket;
      try { ws = new WebSocket(agentUrl); } catch { scheduleRetry(); return; }
      wsRef.current = ws;
      ws.onopen = () => { retry = 0; setConnected(true); setConnecting(false); };
      ws.onmessage = (event) => {
        let text = String(event.data);
        try {
          const payload = JSON.parse(event.data);
          text = payload.message ? String(payload.message) : JSON.stringify(payload);
        } catch {
          // not JSON: keep the raw text
        }
        setWaiting(false);
        setMessages((previous) => [...previous, { text, sender: "agent" }]);
      };
      ws.onclose = () => { setConnected(false); setWaiting(false); if (!cancelled) scheduleRetry(); else setConnecting(false); };
    };
    connect();
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
      if (wsRef.current) { wsRef.current.close(); wsRef.current = null; }
    };
  }, [agentName, agentUrl]);

  useEffect(() => {
    history[key] = messages;
    const list = listRef.current;
    if (list) list.scrollTo({ top: list.scrollHeight, behavior: "smooth" });   // scroll the panel, not the page
  }, [messages, waiting, key]);

  const send = (text: string) => {
    const message = text.trim();
    if (!message || !wsRef.current || !connected || waiting) return;
    setMessages((previous) => [...previous, { text: message, sender: "user" }]);
    const where = panelRef.current?.parentElement?.id || "";
    // The agent keeps no memory between questions, so each one carries the recent exchange (the user
    // does not see these lines): this is what lets "these two" or "the same species" be understood.
    const recent = messages.slice(-6).map((m) => {
      const said = m.text.replace(/\[\[view:[0-9a-f]+\]\]/g, "").replace(/\s+/g, " ").trim();
      return `${m.sender === "user" ? "User" : "Assistant"}: ${said.length > 700 ? said.slice(0, 700) + "…" : said}`;
    });
    const lines = [];
    if (where) lines.push(`[Screen: ${where}]`);
    if (where === "Invader" && invaderState.current) lines.push(`[Species Invader: ${invaderState.current}]`);
    if (recent.length) lines.push("[Conversation so far]", ...recent, "[New question]");
    lines.push(message);
    wsRef.current.send(JSON.stringify({ action: "user_message", message: lines.join("\n") }));
    setWaiting(true);
    setInput("");
    inputRef.current?.focus();
  };

  const status = connected ? "Connected" : connecting ? "Connecting" : "Not connected";
  const statusColor = connected ? C.moss : connecting ? C.amber : C.rowan;

  return (
    <aside id={id} ref={panelRef} className="bsr-runtime" aria-label={agentTitle} data-collapsed={collapsed}
      style={{ display: "flex", flexDirection: "column", minHeight: 0, boxSizing: "border-box",
               background: C.sheet, borderLeft: `1px solid ${C.line}`, fontFamily: UI, color: C.ink }}>
      <style>{VIEW_CSS + ICON_CSS}</style>
      {/* the same credit on every screen, at the right end of the bar */}
      {screen?.querySelector("nav[id$='_menu']") && createPortal(
        <a className="bar-credit" href="https://github.com/BESSER-PEARL/BESSER" target="_blank" rel="noopener noreferrer"
           title="BESSER: the open-source low-code platform this app is generated with (opens GitHub)">Built with BESSER</a>,
        screen.querySelector("nav[id$='_menu']") as HTMLElement,
      )}
      <PageViews screen={screen} />
      {!collapsed && (
        <div role="separator" aria-orientation="vertical" aria-label="Resize the assistant" tabIndex={0}
          aria-valuenow={width} aria-valuemin={PANEL_MIN}
          title="Drag to resize the assistant"
          onPointerDown={(e) => { e.preventDefault(); e.currentTarget.setPointerCapture(e.pointerId); setResizing(true); }}
          onPointerMove={(e) => { if (e.currentTarget.hasPointerCapture(e.pointerId)) setWidth(widthAt(e.clientX)); }}
          onPointerUp={(e) => {
            if (!resizing) return;
            e.currentTarget.releasePointerCapture(e.pointerId); setResizing(false); saveWidth(widthAt(e.clientX));
          }}
          onPointerCancel={() => setResizing(false)}
          onKeyDown={(e) => {
            const step = ({ ArrowLeft: 20, ArrowRight: -20 } as Record<string, number>)[e.key];
            if (!step) return;
            e.preventDefault();
            const next = clampWidth(width + step);
            setWidth(next); saveWidth(next);
          }}
          onFocus={(e) => { e.currentTarget.style.background = C.mossSoft; }}
          onBlur={(e) => { e.currentTarget.style.background = resizing ? C.mossSoft : "transparent"; }}
          onMouseEnter={(e) => { e.currentTarget.style.background = C.mossSoft; }}
          onMouseLeave={(e) => { if (!resizing && document.activeElement !== e.currentTarget) e.currentTarget.style.background = "transparent"; }}
          style={{ position: "absolute", left: -4, top: 0, bottom: 0, width: 8, zIndex: 20, cursor: "col-resize",
                   touchAction: "none", background: resizing ? C.mossSoft : "transparent", outlineColor: C.moss }} />
      )}
      {collapsed && (
        <button type="button" className="agent-open" onClick={() => fold(false)} aria-expanded={false}
          aria-controls={`${id}-body`} title="Open the assistant">
          <span className="agent-icon" aria-hidden="true"><Chevron to="left" /></span>
          <span aria-hidden="true" style={{ width: 9, height: 9, borderRadius: "50%", background: statusColor }} />
          <span style={{ writingMode: "vertical-rl", letterSpacing: "0.01em" }}>{agentTitle}</span>
        </button>
      )}
      <div id={`${id}-body`} style={{ display: collapsed ? "none" : "flex", flexDirection: "column", flex: 1,
                                      minHeight: 0 }}>
      <header style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between", gap: 12,
                       padding: "20px 22px 14px", borderBottom: `1px solid ${C.line}` }}>
        <div>
          <div style={{ fontSize: 18, fontWeight: 700, letterSpacing: "-0.01em" }}>{agentTitle}</div>
          <div style={{ fontSize: 13, color: C.muted, marginTop: 2, display: "flex", alignItems: "center", gap: 6 }}>
            <span aria-hidden="true" style={{ width: 8, height: 8, borderRadius: "50%", background: statusColor,
                                              display: "inline-block" }} />
            {status}
          </div>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 4, flex: "none", alignSelf: "center" }}>
          {messages.length > 0 && (
            <button type="button" className="agent-icon" onClick={() => setMessages([])}
              aria-label="New conversation" title="New conversation">
              <NewChat />
            </button>
          )}
          <button type="button" className="agent-icon" onClick={() => fold(true)} aria-expanded={true}
            aria-controls={`${id}-body`} aria-label="Hide the assistant" title="Hide the assistant">
            <Chevron to="right" />
          </button>
        </div>
      </header>

      <div ref={listRef} style={{ flex: 1, minHeight: 0, overflowY: "auto", padding: "16px 22px" }}>
        {messages.length === 0 && (
          <div>
            <p style={{ margin: "0 0 14px", color: C.muted, fontSize: 14, lineHeight: 1.5 }}>
              Ask in your own words, in English, French or German. Every answer is worked out from the records,
              with the queries run for you. Ask for a chart, a map or a forecast, and put it on the page.
            </p>
            <div style={{ borderTop: `1px solid ${C.line}` }}>
              {SUGGESTIONS.map((question) => (
                <button key={question} type="button" disabled={!connected} onClick={() => send(question)}
                  onMouseEnter={(e) => { e.currentTarget.style.background = C.mossSoft; }}
                  onMouseLeave={(e) => { e.currentTarget.style.background = "transparent"; }}
                  style={{ display: "block", width: "100%", textAlign: "left", padding: "11px 8px",
                           background: "transparent", color: C.ink, border: "none",
                           borderBottom: `1px solid ${C.line}`, font: `15px/1.4 ${UI}`,
                           cursor: connected ? "pointer" : "default", opacity: connected ? 1 : 0.55 }}>
                  {question}
                </button>
              ))}
            </div>
          </div>
        )}
        {messages.map((message, index) => message.sender === "user" ? (
          <div key={index} style={{ margin: index ? "22px 0 8px" : "0 0 8px", fontWeight: 600, fontSize: 15,
                                    lineHeight: 1.4, paddingLeft: 12, borderLeft: `3px solid ${C.moss}`,
                                    overflowWrap: "anywhere" }}>
            {message.text}
          </div>
        ) : (
          <div key={index} style={{ fontSize: 15, lineHeight: 1.55, overflowWrap: "anywhere" }}>
            {answer(followUps(message.text).text)}
            {followUps(message.text).questions.length > 0 && (
              <div role="group" aria-label="Questions you could ask next"
                   style={{ display: "flex", flexDirection: "column", gap: 6, margin: "12px 0 4px" }}>
                <span style={{ color: C.muted, fontSize: 13 }}>Ask next</span>
                {followUps(message.text).questions.map((question) => (
                  <button key={question} type="button" disabled={!connected || waiting} onClick={() => send(question)}
                    onMouseEnter={(e) => { e.currentTarget.style.background = C.mossSoft; }}
                    onMouseLeave={(e) => { e.currentTarget.style.background = "#fff"; }}
                    style={{ textAlign: "left", padding: "9px 12px", background: "#fff", color: C.ink,
                             border: `1px solid ${C.line}`, borderRadius: 4, font: `14px/1.4 ${UI}`,
                             cursor: connected && !waiting ? "pointer" : "default" }}>
                    {question}
                  </button>
                ))}
              </div>
            )}
          </div>
        ))}
        {waiting && (
          <div role="status" style={{ color: C.muted, fontSize: 14, marginTop: 8 }}>Querying the records…</div>
        )}
      </div>

      <form onSubmit={(event) => { event.preventDefault(); send(input); }}
        style={{ display: "flex", gap: 8, padding: "14px 22px 18px", borderTop: `1px solid ${C.line}` }}>
        <input ref={inputRef} id={`${id}-input`} value={input} onChange={(event) => setInput(event.target.value)}
          placeholder={connected ? "Ask a question" : "The assistant is not connected"} disabled={!connected}
          aria-label="Your question" autoComplete="off"
          style={{ flex: 1, minWidth: 0, padding: "10px 12px", border: `1px solid ${C.line}`, borderRadius: 4,
                   font: `15px ${UI}`, color: C.ink, background: connected ? C.sheet : C.ground }} />
        <button type="submit" disabled={!connected || waiting || !input.trim()}
          style={{ padding: "0 16px", border: "none", borderRadius: 4, background: C.ink, color: "#fff",
                   font: `600 14px ${UI}`, cursor: "pointer",
                   opacity: !connected || waiting || !input.trim() ? 0.45 : 1 }}>
          Ask
        </button>
      </form>
      <p style={{ margin: 0, padding: "0 22px 12px", color: C.muted, fontSize: 12, lineHeight: 1.4 }}>
        An agent modelled and generated with{" "}
        <a href="https://github.com/BESSER-PEARL/BESSER-Agentic-Framework" target="_blank" rel="noopener noreferrer"
           style={{ color: C.moss }}>BESSER</a>
        : it answers by querying the records.
      </p>
      </div>
    </aside>
  );
};
