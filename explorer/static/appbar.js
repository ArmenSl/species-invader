// One header for the whole app.
//
// These pages are screens of the generated app (app/build_app.py), which shows them in a frame under its own
// bar ("?embed=1"). Opened directly, a page must not show a different header:
//   - on the deployed site, the address moves to the same screen inside the app;
//   - on a developer's machine (localhost), the page stays, and its bar gets the app's five destinations.
(function () {
  if (new URLSearchParams(location.search).get("embed") === "1") return;
  var ROUTES = { "home.html": "/", "introduce.html": "/introduce", "": "/explore", "index.html": "/explore", "about.html": "/about" };
  var file = location.pathname.replace(/^.*\/explorer\/?/, "");
  if (!(file in ROUTES)) return;
  var local = /^(localhost|127\.0\.0\.1|\[::1\])$/.test(location.hostname);
  if (!local) { location.replace(location.origin + ROUTES[file] + location.hash); return; }

  var app = location.protocol + "//" + location.hostname + ":3000";
  var items = [["Home", "/"], ["Introduce a species", "/introduce"], ["Explorer", "/explore"], ["Notebook", "/notebook"], ["About", "/about"]];
  document.addEventListener("DOMContentLoaded", function () {
    var bar = document.querySelector("header.bar");
    if (!bar) return;                                   // Explorer and About have no bar of their own
    var nav = bar.querySelector("nav");
    if (!nav) return;
    var list = document.createElement("ul");
    list.style.cssText = "list-style:none;display:flex;flex-wrap:wrap;gap:4px;margin:0;padding:0";
    items.forEach(function (item) {
      var a = document.createElement("a");
      a.textContent = item[0];
      a.href = app + item[1];
      if (item[1] === ROUTES[file]) a.setAttribute("aria-current", "page");
      var li = document.createElement("li");
      li.appendChild(a);
      list.appendChild(li);
    });
    nav.setAttribute("aria-label", "Main");
    nav.replaceChildren(list);
  });
})();
