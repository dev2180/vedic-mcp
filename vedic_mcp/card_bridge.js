/* Shared by the cards: talks to the host (MCP Apps messages, or ChatGPT's window.openai) and hands the page its data.
   VedicBridge.on(fn)  fn({view, heavy}) runs for each tool result (and at once if one already arrived).
   VedicBridge.fit()   tells the host how tall the page is. */
(function () {
  "use strict";
  var listeners = [], last = null, seq = 0, pending = {};
  function post(m) { try { window.parent.postMessage(m, "*"); } catch (e) { /* no host */ } }
  function note(method, params) { post({ jsonrpc: "2.0", method: method, params: params || {} }); }
  function request(method, params) {
    return new Promise(function (resolve, reject) {
      var id = ++seq; pending[id] = { resolve: resolve, reject: reject };
      post({ jsonrpc: "2.0", id: id, method: method, params: params || {} });
    });
  }
  function theme(ctx) {
    var t = ctx && (ctx.theme || (ctx.styles && ctx.styles.theme));
    if (t === "dark" || t === "light") { document.documentElement.setAttribute("data-theme", t); }
  }
  function fit() {
    var h = Math.ceil(document.documentElement.scrollHeight);
    note("ui/notifications/size-changed", { width: Math.ceil(document.documentElement.scrollWidth), height: h });
    if (window.openai && typeof window.openai.notifyIntrinsicHeight === "function") { try { window.openai.notifyIntrinsicHeight(h); } catch (e) { /* ignore */ } }
  }
  function emit(view, meta) {
    if (!view || !view.kind) { return; }
    last = { view: view, heavy: meta ? meta["vedic/heavy"] : undefined };
    listeners.slice().forEach(function (f) { f(last); });
  }
  window.addEventListener("message", function (ev) {
    if (ev.source !== window.parent && window.parent !== window) { return; }   // only the host frame may talk to the page
    var m = ev.data;
    if (!m || m.jsonrpc !== "2.0") { return; }
    if (m.id !== undefined && !m.method) {
      var p = pending[m.id]; if (p) { delete pending[m.id]; if (m.error) { p.reject(m.error); } else { p.resolve(m.result); } }
      return;
    }
    if (m.method === "ui/notifications/tool-result") { emit(m.params && m.params.structuredContent, m.params && m.params._meta); }
    else if (m.method === "ui/notifications/host-context-changed") { theme(m.params); }
    else if (m.method === "ui/resource-teardown" || m.method === "ping") { if (m.id !== undefined) { post({ jsonrpc: "2.0", id: m.id, result: {} }); } }
  });
  function fromOpenAI() {
    var o = window.openai;
    if (!o) { return; }
    if (o.theme) { theme({ theme: o.theme }); }
    if (o.toolOutput) { emit(o.toolOutput, o.toolResponseMetadata); }
  }
  window.addEventListener("openai:set_globals", fromOpenAI);
  if (typeof ResizeObserver === "function") { new ResizeObserver(fit).observe(document.documentElement); }
  request("ui/initialize", { protocolVersion: "2026-01-26", appInfo: { name: "vedic-card", version: "1.0.0" }, appCapabilities: {} })
    .then(function (r) { theme(r && r.hostContext); note("ui/notifications/initialized"); })
    .catch(function () { /* host without the bridge */ });
  var COLORS = { Sun: "#ffc857", Moon: "#e8eaf6", Mars: "#ff6b5a", Mercury: "#7ee0a6", Jupiter: "#f2c14e", Venus: "#ff9ecb", Saturn: "#8da2ff", Rahu: "#b68cff", Ketu: "#c9a27a" };
  var AB = { Sun: "Su", Moon: "Mo", Mars: "Ma", Mercury: "Me", Jupiter: "Ju", Venus: "Ve", Saturn: "Sa", Rahu: "Ra", Ketu: "Ke" };
  function el(tag, cls, text) {                     // text only ever goes in through textContent
    var e = document.createElement(tag);
    if (cls) { e.className = cls; }
    if (text !== undefined && text !== null) { e.textContent = String(text); }
    return e;
  }
  function chip(planet, label) {
    var c = el("span", "chip", label || planet);
    c.style.background = COLORS[planet] || "#c9ccd8"; c.style.color = "#0b1030";
    return c;
  }
  function hm(iso) { return iso ? String(iso).slice(11, 16) : ""; }
  function day(iso) { return iso ? String(iso).slice(0, 10) : ""; }
  window.VedicBridge = { on: function (f) { listeners.push(f); if (last) { f(last); } }, fit: fit, el: el, chip: chip,
                         hm: hm, day: day, COLORS: COLORS, AB: AB };
  setTimeout(fromOpenAI, 0);
})();
