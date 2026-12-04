// Colours for the 2 km squares of the maps (Explorer and Introduce a species).
//
// Record counts are very skewed: a few squares hold thousands of records, most hold a handful. A scale that grows
// with the count (even its square root) leaves almost every square in the palest shade. So the squares are put
// into classes that each hold about the same number of squares (quantiles), with round class limits, and each
// class gets its own step of one orange ramp, light (few records) to dark (many). The legend lists the
// classes with their limits.
(function () {
  // one hue (orange), light -> dark. The fills are see-through (FILL_OPACITY) so the map under them stays
  // readable; the steps are far enough apart to stay distinct at that opacity.
  var RAMP = ["#fdd9b0", "#fbbd7d", "#f59d4f", "#ea7d26", "#d0600f", "#a9470a", "#7d3206"];
  var STROKE = ["#e9b57c", "#e39a52", "#d8792a", "#c25f12", "#a3480a", "#7d3306", "#562202"];
  var FILL_OPACITY = 0.55;

  // 1, 2, 5, 10, 20, 50, 100, ... : the one nearest to x on a log scale, so limits stay round and spread out
  function nice(x) {
    if (x < 10) return Math.max(1, Math.round(x));        // small counts stay exact: 1, 2, 3, ...
    var p = Math.pow(10, Math.floor(Math.log10(x))), m = x / p;
    return (m < Math.sqrt(2) ? 1 : m < Math.sqrt(10) ? 2 : m < Math.sqrt(50) ? 5 : 10) * p;
  }

  // values: the record count of every square. Returns { color(n), stroke(n), classes: [{from, to, color}] }
  function scale(values) {
    var v = values.filter(function (x) { return x > 0; }).sort(function (a, b) { return a - b; });
    var lows = [v.length ? v[0] : 1], top = v.length ? v[v.length - 1] : 1;
    for (var i = 1; i < RAMP.length; i++) {
      var q = nice(v[Math.floor(i * v.length / RAMP.length)] || 0);
      if (q > lows[lows.length - 1] && q <= top) lows.push(q);          // every class holds some squares
    }
    // few distinct counts (most squares hold 1 to 5 records): the classes left over go to the long upper tail,
    // 1-2-5 limits that some squares still reach, so the busiest squares stand apart too
    while (lows.length < RAMP.length) {
      var last = lows[lows.length - 1], next = 1;
      while (next <= last) next = [2, 2.5, 2][String(next)[0] === "1" ? 0 : String(next)[0] === "2" ? 1 : 2] * next;   // 1, 2, 5, 10, 20, 50, ...
      if (next > top) break;
      lows.push(next);
    }
    var k = lows.length;
    // fewer classes than steps (few distinct counts): spread them over the whole ramp, light to dark
    var step = function (c) { return k === 1 ? RAMP.length - 2 : Math.round(c * (RAMP.length - 1) / (k - 1)); };
    var classOf = function (n) { var c = 0; while (c + 1 < k && n >= lows[c + 1]) c++; return c; };
    var classes = lows.map(function (from, c) {
      return { from: from, to: c + 1 < k ? lows[c + 1] - 1 : null, color: RAMP[step(c)], stroke: STROKE[step(c)] };
    });
    return {
      classes: classes,
      color: function (n) { return classes[classOf(n)].color; },
      stroke: function (n) { return classes[classOf(n)].stroke; },
    };
  }

  // The legend: one row per class, "1–4", "5–19", ..., "500 or more"
  function legend(s, fmt) {
    fmt = fmt || function (n) { return Number(n).toLocaleString("en-GB"); };
    var box = document.createElement("div");
    box.className = "sq-legend";
    s.classes.forEach(function (c) {
      var row = document.createElement("div");
      row.className = "sq-row";
      var sw = document.createElement("i");
      sw.style.background = c.color; sw.style.borderColor = c.stroke; sw.style.opacity = 0.85;
      sw.setAttribute("aria-hidden", "true");
      var label = document.createElement("span");
      label.textContent = c.to === null ? fmt(c.from) + " or more" : c.from === c.to ? fmt(c.from) : fmt(c.from) + "–" + fmt(c.to);
      row.append(sw, label);
      box.append(row);
    });
    return box;
  }

  // The map's legend boxes fold to their title: a button in the title, the state kept per box in localStorage.
  // A folded box (class "folded") shows only its title; CSS below.
  var css = document.createElement("style");
  css.textContent =
    ".key-fold { display: flex; align-items: center; justify-content: space-between; gap: 8px; width: 100%; border: 0; background: none;" +
    "  padding: 2px 0; margin: 0; font: inherit; color: inherit; text-transform: inherit; letter-spacing: inherit; cursor: pointer; text-align: left; }" +
    ".key-fold svg { width: 14px; height: 14px; fill: none; stroke: currentColor; stroke-width: 2.4; stroke-linecap: round; stroke-linejoin: round;" +
    "  flex: none; transition: transform .15s; }" +
    ".folded .key-fold svg { transform: rotate(180deg); }" +
    ".key-fold:hover { color: #14211d; }" +
    ".key-fold:focus-visible { outline: 2px solid #2f6b4f; outline-offset: 2px; border-radius: 3px; }" +
    ".map-layers.folded > :not(legend), .sq-key.folded > :not(.title) { display: none !important; }" +
    ".map-layers.folded legend, .sq-key.folded .title { margin-bottom: 0 !important; }";
  document.head.append(css);
  function foldButton(text, box, key) {
    var b = document.createElement("button");
    b.type = "button"; b.className = "key-fold";
    var t = document.createElement("span"); t.textContent = text;
    b.append(t);
    b.insertAdjacentHTML("beforeend", '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 15l6-6 6 6"/></svg>');
    function set(folded) {
      box.classList.toggle("folded", folded);
      b.setAttribute("aria-expanded", String(!folded));
      b.title = folded ? "Show the legend" : "Fold the legend";
    }
    var saved = false;
    try { saved = localStorage.getItem(key) === "1"; } catch (e) { /* no storage */ }
    set(saved);
    b.addEventListener("click", function () {
      var folded = !box.classList.contains("folded");
      set(folded);
      try { localStorage.setItem(key, folded ? "1" : "0"); } catch (e) { /* no storage */ }
    });
    return b;
  }

  window.SquareScale = { scale: scale, legend: legend, foldButton: foldButton, RAMP: RAMP, FILL_OPACITY: FILL_OPACITY };
})();
