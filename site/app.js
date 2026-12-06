// NZ power prices vs weather: a dependency-free static page reading JSON
// exported from the dbt marts (python -m nzpower export-site site/data).
import { NZ_COAST } from "./nz-coast.js";

const ISLANDS = { NI: { name: "North Island", slot: 1, node: "Otahuhu" }, SI: { name: "South Island", slot: 2, node: "Benmore" } };
const DRIVERS = {
  wind: { label: "Wind at the wind farms (m/s, 100 m)", digits: 1 },
  temperature: { label: "Temperature in the cities (°C)", digits: 1 },
  rain_28d: { label: "Rain over hydro catchments, past 4 weeks (mm)", digits: 0 },
  storage_anomaly: { label: "Hydro storage vs normal (%)", digits: 0, pct: true },
  demand_gwh: { label: "Grid demand (GWh per day)", digits: 1 },
};
const METHODS = { model: { name: "Forecast", slot: 1 }, naive: { name: "Naive", slot: 2 }, seasonal_naive: { name: "Seasonal naive", slot: 3 } };
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

const state = { island: "SI", driver: "storage_anomaly", season: "all", heatIsland: "NI", fcIsland: "NI", drvIsland: "SI", mapYear: null };
let DATA = {};

// ---------------------------------------------------------------- helpers

const $ = (sel) => document.querySelector(sel);
const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const islandColor = (i) => css(`--series-${ISLANDS[i].slot}`);
const fmt = (v, digits = 0) => (v == null || Number.isNaN(v) ? "–" : v.toLocaleString("en-NZ", { minimumFractionDigits: digits, maximumFractionDigits: digits }));
const money = (v) => (v == null ? "–" : `$${fmt(v, 0)}`);
const pct = (v, digits = 0) => (v == null || Number.isNaN(v) ? "–" : `${v > 0 ? "+" : ""}${(v * 100).toFixed(digits)}%`);
const day = new Intl.DateTimeFormat("en-NZ", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
const dateOf = (s) => new Date(`${String(s).slice(0, 10)}T00:00:00Z`);
const svgEl = (tag, attrs = {}) => {
  const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  return el;
};
const text = (attrs, content) => { const t = svgEl("text", attrs); t.textContent = content; return t; };

function table(payload) {
  const idx = payload.columns.map((c, i) => [c, i]);
  return payload.rows.map((r) => Object.fromEntries(idx.map(([c, i]) => [c, r[i]])));
}

function niceTicks(min, max, count = 5) {
  const span = max - min || 1;
  const step0 = span / count;
  const mag = 10 ** Math.floor(Math.log10(step0));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= step0);
  const ticks = [];
  for (let v = Math.ceil(min / step) * step; v <= max + 1e-9; v += step) ticks.push(+v.toFixed(10));
  return ticks;
}

function showTip(evt, html) {
  const tip = $("#tooltip");
  tip.innerHTML = html;
  tip.hidden = false;
  const tx = evt.clientX + 16 + tip.offsetWidth > window.innerWidth ? evt.clientX - tip.offsetWidth - 16 : evt.clientX + 16;
  tip.style.left = `${tx}px`;
  tip.style.top = `${evt.clientY - 10}px`;
}
const hideTip = () => { $("#tooltip").hidden = true; };

function segmented(el, options, current, onChange) {
  el.innerHTML = "";
  for (const [value, label] of options) {
    const b = document.createElement("button");
    b.setAttribute("role", "radio");
    b.setAttribute("aria-checked", String(value === current));
    b.textContent = label;
    b.addEventListener("click", () => onChange(value));
    el.appendChild(b);
  }
}
const islandOptions = Object.entries(ISLANDS).map(([k, v]) => [k, v.name]);

function legend(el, items) {
  el.innerHTML = items.map((it) => `<span><i class="${it.dashed ? "dashed" : ""}" style="background:${it.color};color:${it.color}"></i>${it.name}</span>`).join("");
}

function frame(container, heightRatio = 0.5, margins = {}) {
  container.innerHTML = "";
  const width = Math.max(container.clientWidth, 320);
  const height = Math.max(220, Math.min(360, width * heightRatio));
  const m = { top: 12, right: 16, bottom: 34, left: 56, ...margins };
  const svg = svgEl("svg", { viewBox: `0 0 ${width} ${height}`, "aria-hidden": "true" });
  container.appendChild(svg);
  return { svg, width, height, m, w: width - m.left - m.right, h: height - m.top - m.bottom };
}

function empty(f, msg = "No data for this selection yet.") {
  f.svg.appendChild(text({ x: f.width / 2, y: f.height / 2, "text-anchor": "middle", class: "empty" }, msg));
}

function yGrid(f, ticks, sy, format) {
  const g = svgEl("g", { class: "grid" });
  for (const t of ticks) {
    g.appendChild(svgEl("line", { x1: f.m.left, x2: f.m.left + f.w, y1: sy(t), y2: sy(t) }));
    g.appendChild(text({ x: f.m.left - 8, y: sy(t) + 4, "text-anchor": "end" }, format(t)));
  }
  f.svg.appendChild(g);
}

function xAxis(f, ticks, sx, format) {
  const g = svgEl("g", { class: "axis" });
  g.appendChild(svgEl("line", { x1: f.m.left, x2: f.m.left + f.w, y1: f.m.top + f.h, y2: f.m.top + f.h }));
  for (const t of ticks) {
    g.appendChild(svgEl("line", { x1: sx(t), x2: sx(t), y1: f.m.top + f.h, y2: f.m.top + f.h + 4 }));
    g.appendChild(text({ x: sx(t), y: f.m.top + f.h + 18, "text-anchor": "middle" }, format(t)));
  }
  f.svg.appendChild(g);
}

function yearTicks(t0, t1) {
  const out = [];
  for (let y = new Date(t0).getUTCFullYear(); y <= new Date(t1).getUTCFullYear() + 1; y++) {
    const t = Date.UTC(y, 0, 1);
    if (t >= t0 && t <= t1) out.push(t);
  }
  return out;
}

// ---------------------------------------------------------------- time series

/** Line chart over dates with a snapping crosshair. series: [{name, color, dashed, points: [[ms, y]]}] */
function timeChart(container, series, { yFormat, tipFormat, zero = false, xTicks, xFormat, ratio = 0.36, bands = [], xDomain }) {
  const f = frame(container, ratio);
  const pts = series.flatMap((s) => s.points.filter((p) => p[1] != null));
  if (!pts.length) return empty(f);
  const xs = pts.map((p) => p[0]);
  const ys = pts.map((p) => p[1]);
  const [x0, x1] = xDomain || [Math.min(...xs), Math.max(...xs)];
  let [y0, y1] = [Math.min(...ys), Math.max(...ys)];
  if (zero) { y0 = Math.min(0, y0); y1 = Math.max(0, y1); }
  const yt = niceTicks(y0, y1);
  y0 = Math.min(y0, yt[0]);
  y1 = Math.max(y1, yt[yt.length - 1]);
  const sx = (x) => f.m.left + ((x - x0) / (x1 - x0 || 1)) * f.w;
  const sy = (y) => f.m.top + f.h - ((y - y0) / (y1 - y0 || 1)) * f.h;
  for (const b of bands) {
    if (b.to < x0 || b.from > x1) continue;
    const a = sx(Math.max(b.from, x0));
    f.svg.appendChild(svgEl("rect", { class: "band", x: a, y: f.m.top, width: Math.max(sx(Math.min(b.to, x1)) - a, 1), height: f.h }));
    f.svg.appendChild(text({ x: a + 4, y: f.m.top + 14, class: "annotation" }, b.label));
  }
  yGrid(f, yt, sy, yFormat);
  if (zero && y0 < 0) f.svg.appendChild(svgEl("line", { class: "zero", x1: f.m.left, x2: f.m.left + f.w, y1: sy(0), y2: sy(0) }));
  xAxis(f, (xTicks || yearTicks)(x0, x1), sx, xFormat || ((t) => new Date(t).getUTCFullYear()));
  for (const s of series) {
    let d = "", pen = false;
    for (const [x, y] of s.points) {
      if (y == null) { pen = false; continue; }
      d += `${pen ? "L" : "M"}${sx(x).toFixed(1)},${sy(y).toFixed(1)}`;
      pen = true;
    }
    f.svg.appendChild(svgEl("path", { d, fill: "none", stroke: s.color, "stroke-width": 2, "stroke-dasharray": s.dashed ? "4 3" : "none", "stroke-linejoin": "round", "stroke-linecap": "round" }));
  }
  const allX = [...new Set(series.flatMap((s) => s.points.filter((p) => p[1] != null).map((p) => p[0])))].sort((a, b) => a - b);
  const cross = svgEl("line", { class: "crosshair", y1: f.m.top, y2: f.m.top + f.h, visibility: "hidden" });
  f.svg.appendChild(cross);
  const dots = series.map((s) => { const c = svgEl("circle", { r: 4, fill: s.color, stroke: css("--surface-1"), "stroke-width": 2, visibility: "hidden" }); f.svg.appendChild(c); return c; });
  const hit = svgEl("rect", { x: f.m.left, y: f.m.top, width: f.w, height: f.h, fill: "transparent" });
  f.svg.appendChild(hit);
  hit.addEventListener("pointermove", (evt) => {
    const rect = f.svg.getBoundingClientRect();
    const xv = x0 + ((((evt.clientX - rect.left) / rect.width) * f.width - f.m.left) / f.w) * (x1 - x0);
    const near = allX.reduce((a, b) => (Math.abs(b - xv) < Math.abs(a - xv) ? b : a));
    cross.setAttribute("x1", sx(near)); cross.setAttribute("x2", sx(near)); cross.setAttribute("visibility", "visible");
    let rows = "";
    series.forEach((s, i) => {
      const p = s.points.find((q) => q[0] === near);
      if (!p || p[1] == null) { dots[i].setAttribute("visibility", "hidden"); return; }
      dots[i].setAttribute("cx", sx(near)); dots[i].setAttribute("cy", sy(p[1])); dots[i].setAttribute("visibility", "visible");
      rows += `<div class="t-row"><span><i style="background:${s.color}"></i>${s.name}</span><span>${tipFormat(p[1])}</span></div>`;
    });
    showTip(evt, `<div class="t-head">${day.format(new Date(near))}</div>${rows}`);
  });
  hit.addEventListener("pointerleave", () => { hideTip(); cross.setAttribute("visibility", "hidden"); dots.forEach((d) => d.setAttribute("visibility", "hidden")); });
}

// ---------------------------------------------------------------- tiles

function renderTiles() {
  const daily = DATA.daily;
  const tiles = [];
  for (const isl of ["NI", "SI"]) {
    const rows = daily.filter((r) => r.island === isl && r.price != null);
    const last = rows[rows.length - 1];
    if (last) tiles.push([money(last.price), `${ISLANDS[isl].name} average, ${day.format(dateOf(last.trading_date))} ($/MWh${last.prices_final === false ? ", interim" : ""})`]);
  }
  for (const isl of ["NI", "SI"]) {
    const f = DATA.forecast.find((r) => r.island === isl && r.is_future);
    if (f) tiles.push([money(f.model), `${ISLANDS[isl].name} forecast for ${day.format(dateOf(f.target_date))}`]);
  }
  const m = DATA.meta;
  tiles.push([fmt(m.price_rows / 1e6, 1) + "M", `half-hourly prices at ${fmt(m.nodes)} grid nodes`]);
  $("#tiles").innerHTML = tiles.map(([v, l]) => `<div class="tile"><div class="value">${v}</div><div class="label">${l}</div></div>`).join("");
}

// ---------------------------------------------------------------- explorer

function renderExplorer() {
  segmented($("#explorer-island"), islandOptions, state.island, (v) => { state.island = v; renderExplorer(); });
  const drv = DRIVERS[state.driver];
  const rows = DATA.daily.filter((r) => r.island === state.island && r.price > 0 && r[state.driver] != null && (state.season === "all" || r.season === state.season));
  const f = frame($("#explorer"), 0.5);
  if (rows.length < 10) return empty(f, "Not enough days with this driver yet (storage ends at the latest annual release, demand lags about five weeks).");
  const xs = rows.map((r) => r[state.driver]);
  const [x0, x1] = [Math.min(...xs), Math.max(...xs)];
  const ly = rows.map((r) => Math.log10(r.price));
  const [y0, y1] = [Math.min(...ly), Math.max(...ly)];
  const sx = (x) => f.m.left + ((x - x0) / (x1 - x0 || 1)) * f.w;
  const sy = (v) => f.m.top + f.h - ((Math.log10(v) - y0) / (y1 - y0 || 1)) * f.h;
  const yt = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000].filter((t) => Math.log10(t) >= y0 - 0.05 && Math.log10(t) <= y1 + 0.05);
  yGrid(f, yt, sy, (t) => `$${t}`);
  xAxis(f, niceTicks(x0, x1, 6), sx, (t) => (drv.pct ? `${Math.round(t * 100)}%` : fmt(t, Math.abs(x1 - x0) < 10 ? 1 : 0)));
  const color = islandColor(state.island);
  const g = svgEl("g");
  for (const r of rows) {
    const c = svgEl("circle", { class: "dot", cx: sx(r[state.driver]), cy: sy(r.price), r: 3, fill: color, "fill-opacity": 0.45 });
    c.addEventListener("pointermove", (e) => showTip(e, `<div class="t-head">${day.format(dateOf(r.trading_date))}</div>
      <div class="t-row"><span>Average price</span><span>${money(r.price)}/MWh</span></div>
      <div class="t-row"><span>${drv.label.split(" (")[0]}</span><span>${drv.pct ? pct(r[state.driver]) : fmt(r[state.driver], drv.digits)}</span></div>`));
    c.addEventListener("pointerleave", hideTip);
    g.appendChild(c);
  }
  f.svg.appendChild(g);
  // median price per decile of the driver
  const sorted = [...rows].sort((a, b) => a[state.driver] - b[state.driver]);
  const bins = 10, pts = [];
  for (let i = 0; i < bins; i++) {
    const chunk = sorted.slice(Math.floor((i * sorted.length) / bins), Math.floor(((i + 1) * sorted.length) / bins));
    if (!chunk.length) continue;
    const prices = chunk.map((r) => r.price).sort((a, b) => a - b);
    const xm = chunk.reduce((s, r) => s + r[state.driver], 0) / chunk.length;
    pts.push([xm, prices[Math.floor(prices.length / 2)]]);
  }
  f.svg.appendChild(svgEl("path", { class: "bin-line", d: pts.map(([x, y], i) => `${i ? "L" : "M"}${sx(x).toFixed(1)},${sy(y).toFixed(1)}`).join("") }));
  f.svg.appendChild(text({ x: f.m.left + f.w, y: f.height - 4, "text-anchor": "end" }, drv.label));
  const lowHigh = pts.length > 1 ? pts[pts.length - 1][1] / pts[0][1] - 1 : null;
  $("#explorer-note").textContent = `${fmt(rows.length)} days. Median price in the top tenth of ${drv.label.split(" (")[0].toLowerCase()} is ${pct(lowHigh)} versus the bottom tenth. Price axis is logarithmic; the dark line is the median price in each tenth of the driver's range.`;
}

// ---------------------------------------------------------------- regimes

function renderRegimes() {
  const rows = DATA.regimes.filter((r) => r.grouping.startsWith("stress factors"));
  legend($("#regime-legend"), Object.keys(ISLANDS).map((k) => ({ name: ISLANDS[k].name, color: islandColor(k) })));
  const f = frame($("#regime-chart"), 0.34, { bottom: 40 });
  if (!rows.length) return empty(f);
  const groups = [0, 1, 2, 3];
  const vals = rows.map((r) => r.vs_norm);
  const lo = Math.min(0, ...vals), hi = Math.max(0, ...vals);
  const yt = niceTicks(lo, hi);
  const [y0, y1] = [Math.min(lo, yt[0]), Math.max(hi, yt[yt.length - 1])];
  const sy = (v) => f.m.top + f.h - ((v - y0) / (y1 - y0 || 1)) * f.h;
  yGrid(f, yt, sy, (t) => pct(t));
  const band = f.w / groups.length, bw = Math.min(36, band / 3);
  groups.forEach((gk, gi) => {
    const cx = f.m.left + band * (gi + 0.5);
    f.svg.appendChild(text({ x: cx, y: f.m.top + f.h + 18, "text-anchor": "middle" }, gk === 0 ? "none" : `${gk} of 3`));
    ["NI", "SI"].forEach((isl, k) => {
      const r = rows.find((x) => x.island === isl && x.sort_key === gk);
      if (!r) return;
      const x = cx + (k === 0 ? -bw - 1 : 1);
      const top = sy(Math.max(0, r.vs_norm)), bottom = sy(Math.min(0, r.vs_norm));
      const bar = svgEl("rect", { class: "bar", x, y: top, width: bw, height: Math.max(bottom - top, 1), rx: 3, fill: islandColor(isl) });
      bar.addEventListener("pointermove", (e) => showTip(e, `<div class="t-head">${ISLANDS[isl].name}, ${gk} stress factor${gk === 1 ? "" : "s"}</div>
        <div class="t-row"><span>Price vs month norm</span><span>${pct(r.vs_norm, 1)}</span></div>
        <div class="t-row"><span>Average price</span><span>${money(r.price)}</span></div>
        <div class="t-row"><span>Weeks</span><span>${r.weeks}</span></div>`));
      bar.addEventListener("pointerleave", hideTip);
      f.svg.appendChild(bar);
    });
  });
  f.svg.appendChild(svgEl("line", { class: "zero", x1: f.m.left, x2: f.m.left + f.w, y1: sy(0), y2: sy(0) }));
  f.svg.appendChild(text({ x: f.m.left + f.w, y: f.height - 2, "text-anchor": "end" }, "Number of stress factors in the week (calm, cold, dry)"));

  const single = DATA.regimes.filter((r) => !r.grouping.startsWith("stress"));
  const names = [...new Set(single.map((r) => r.grouping))].sort((a, b) => (single.find((r) => r.grouping === a).sort_key - single.find((r) => r.grouping === b).sort_key) || a.localeCompare(b));
  const cell = (isl, g, key, f2) => { const r = single.find((x) => x.island === isl && x.grouping === g); return r ? f2(r[key]) : "–"; };
  $("#regime-table").innerHTML = `<thead><tr><th>Week type</th><th>Weeks (NI)</th><th>NI price vs norm</th><th>NI weeks with a spike</th><th>Weeks (SI)</th><th>SI price vs norm</th><th>SI weeks with a spike</th></tr></thead><tbody>${names
    .map((g) => `<tr><td>${g === "normal" ? "none of the three" : g}</td><td>${cell("NI", g, "weeks", (v) => v)}</td><td>${cell("NI", g, "vs_norm", (v) => pct(v, 1))}</td><td>${cell("NI", g, "spike_weeks", (v) => `${Math.round(v * 100)}%`)}</td><td>${cell("SI", g, "weeks", (v) => v)}</td><td>${cell("SI", g, "vs_norm", (v) => pct(v, 1))}</td><td>${cell("SI", g, "spike_weeks", (v) => `${Math.round(v * 100)}%`)}</td></tr>`)
    .join("")}</tbody>`;
}

// ---------------------------------------------------------------- dry year

function renderDry() {
  const rows = DATA.dry.filter((r) => r.island === "SI");
  const withStorage = rows.filter((r) => r.storage_anomaly != null);
  // the driest stretch on record in the data: the 8 weeks with the lowest average anomaly
  let worst = null;
  for (let i = 0; i + 8 <= withStorage.length; i++) {
    const w = withStorage.slice(i, i + 8);
    const a = w.reduce((s, r) => s + r.storage_anomaly, 0) / w.length;
    if (!worst || a < worst.a) worst = { a, from: w[0], to: w[w.length - 1], price: w.reduce((s, r) => s + r.price, 0) / w.length };
  }
  const bands = worst ? [{ from: dateOf(worst.from.week_start).getTime(), to: dateOf(worst.to.week_start).getTime() + 6 * 864e5, label: "driest 8 weeks" }] : [];
  const xDomain = rows.length ? [dateOf(rows[0].week_start).getTime(), dateOf(rows[rows.length - 1].week_start).getTime()] : undefined;
  timeChart($("#dry-storage"), [{ name: "Storage vs normal", color: css("--series-1"), points: withStorage.map((r) => [dateOf(r.week_start).getTime(), r.storage_anomaly]) }], { yFormat: (t) => pct(t), tipFormat: (v) => pct(v, 1), zero: true, bands, xDomain });
  timeChart($("#dry-price"), [{ name: "Benmore weekly price", color: css("--series-2"), points: rows.map((r) => [dateOf(r.week_start).getTime(), r.price]) }], { yFormat: (t) => `$${t}`, tipFormat: (v) => `${money(v)}/MWh`, zero: true, bands, xDomain });
  if (worst) {
    const typical = rows.filter((r) => r.storage_anomaly != null && r.storage_anomaly > -0.05 && r.storage_anomaly < 0.05);
    const typicalPrice = typical.reduce((s, r) => s + r.price, 0) / (typical.length || 1);
    $("#dry-story").innerHTML = `<p>More than half of New Zealand's electricity comes from hydro stations, fed by lakes that refill with rain and snowmelt. When they run low, generators value their remaining water more and offer it at higher prices, and gas and coal stations set the price more often.</p>
      <p>The driest stretch in this data ran from <strong>${day.format(dateOf(worst.from.week_start))}</strong> to <strong>${day.format(new Date(dateOf(worst.to.week_start).getTime() + 6 * 864e5))}</strong>, when national storage was on average <strong>${fmt(Math.abs(worst.a) * 100)}% ${worst.a < 0 ? "below" : "above"}</strong> normal for the time of year. The South Island price averaged <strong>${money(worst.price)}/MWh</strong>, against <strong>${money(typicalPrice)}/MWh</strong> in weeks when storage was within 5% of normal.</p>`;
  }
  $("#dry-note").textContent = DATA.meta.storage_until ? `Normal is the average for the same day of the year${DATA.meta.storage_from ? ` since ${dateOf(DATA.meta.storage_from).getUTCFullYear()}` : ""}. Storage data runs to ${day.format(dateOf(DATA.meta.storage_until))}, the end of the latest annual release of the Hydrological Modelling Dataset.` : "";
}

// ---------------------------------------------------------------- map

const MAP_BOUNDS = { lon: [166.2, 178.8], lat: [-47.5, -34.2] };
const K = Math.cos((41 * Math.PI) / 180);
const hexRgb = (h) => [1, 3, 5].map((k) => parseInt(h.slice(k, k + 2), 16));
function mix(a, b, t) { const [x, y] = [hexRgb(a), hexRgb(b)]; return `rgb(${x.map((c, i) => Math.round(c + (y[i] - c) * t)).join(",")})`; }
function diverging(t) { // t in [-1, 1]
  return t < 0 ? mix(css("--div-mid"), css("--div-cool"), Math.min(-t, 1)) : mix(css("--div-mid"), css("--div-warm"), Math.min(t, 1));
}

function renderMap() {
  const years = [...new Set(DATA.nodes.map((r) => r.year))].sort();
  const sel = $("#map-year");
  if (!sel.options.length) {
    sel.innerHTML = years.map((y) => `<option>${y}</option>`).join("");
    state.mapYear = years[years.length - 1];
    sel.value = state.mapYear;
    sel.addEventListener("change", () => { state.mapYear = +sel.value; renderMap(); });
  }
  const rows = DATA.nodes.filter((r) => r.year === +state.mapYear);
  const container = $("#map");
  container.innerHTML = "";
  const width = Math.max(container.clientWidth, 280);
  const spanX = (MAP_BOUNDS.lon[1] - MAP_BOUNDS.lon[0]) * K, spanY = MAP_BOUNDS.lat[1] - MAP_BOUNDS.lat[0];
  const s = width / spanX, height = spanY * s;
  const px = (lon) => (lon - MAP_BOUNDS.lon[0]) * K * s, py = (lat) => (MAP_BOUNDS.lat[1] - lat) * s;
  const svg = svgEl("svg", { viewBox: `0 0 ${width} ${height}` });
  container.appendChild(svg);
  svg.appendChild(svgEl("path", { class: "land", d: NZ_COAST.map((ring) => ring.map(([lo, la], i) => `${i ? "L" : "M"}${px(lo).toFixed(1)},${py(la).toFixed(1)}`).join("") + "Z").join("") }));
  if (!rows.length) return;
  const mean = rows.reduce((a, r) => a + r.price, 0) / rows.length;
  const devs = rows.map((r) => r.price / mean - 1);
  const span = Math.max(...devs.map(Math.abs)) || 0.1;
  for (const r of [...rows].sort((a, b) => Math.abs(a.price / mean - 1) - Math.abs(b.price / mean - 1))) {
    const d = r.price / mean - 1;
    const c = svgEl("circle", { cx: px(r.lon), cy: py(r.lat), r: 5, fill: diverging(d / span), stroke: css("--surface-1"), "stroke-width": 1.5 });
    c.addEventListener("pointermove", (e) => showTip(e, `<div class="t-head">${r.node_name || r.poc} (${r.poc})</div>
      <div class="t-row"><span>${r.region || r.island}</span><span></span></div>
      <div class="t-row"><span>Average ${state.mapYear}</span><span>${money(r.price)}/MWh</span></div>
      <div class="t-row"><span>vs all-node average</span><span>${pct(d, 1)}</span></div>`));
    c.addEventListener("pointerleave", hideTip);
    svg.appendChild(c);
  }
  $("#map-scale").innerHTML = `<div>Price vs the average of all nodes, ${state.mapYear} (${money(mean)}/MWh)</div>
    <div class="bar" style="background:linear-gradient(90deg, ${css("--div-cool")}, ${css("--div-mid")}, ${css("--div-warm")})"></div>
    <div class="ends"><span>${pct(-span)}</span><span>0</span><span>${pct(span)}</span></div>`;
  const byRegion = {};
  for (const r of rows) { const k = r.region || r.island; (byRegion[k] ||= []).push(r.price); }
  const ranked = Object.entries(byRegion).map(([k, v]) => [k, v.reduce((a, b) => a + b, 0) / v.length]).sort((a, b) => b[1] - a[1]);
  $("#map-ranking").innerHTML = ranked.slice(0, 12).map(([k, v]) => `<li><i style="background:${diverging((v / mean - 1) / span)}"></i>${k}<span class="v">${money(v)}</span></li>`).join("");
}

// ---------------------------------------------------------------- heatmap

const SEQ = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"];
const SEQ_DARK = ["#0e3d7e", "#1757ac", "#2370cd", "#338ced", "#6aabf1", "#9dc8f7", "#cce3fd"];
function seq(t) {
  const stops = matchMedia("(prefers-color-scheme: dark)").matches ? SEQ_DARK : SEQ;
  const x = Math.min(Math.max(t, 0), 1) * (stops.length - 1);
  const i = Math.min(Math.floor(x), stops.length - 2);
  return mix(stops[i], stops[i + 1], x - i);
}

function renderHeatmap() {
  segmented($("#heat-island"), islandOptions, state.heatIsland, (v) => { state.heatIsland = v; renderHeatmap(); });
  const rows = DATA.heatmap.filter((r) => r.island === state.heatIsland);
  const f = frame($("#heatmap"), 0.42, { left: 44, bottom: 30 });
  if (!rows.length) return empty(f);
  const lo = Math.min(...rows.map((r) => r.price)), hi = Math.max(...rows.map((r) => r.price));
  const cw = f.w / 24, ch = f.h / 12;
  for (const r of rows) {
    const cell = svgEl("rect", { class: "cell", x: f.m.left + r.hour_nz * cw, y: f.m.top + (r.month - 1) * ch, width: cw, height: ch, fill: seq((r.price - lo) / (hi - lo || 1)) });
    cell.addEventListener("pointermove", (e) => showTip(e, `<div class="t-head">${MONTHS[r.month - 1]}, ${String(r.hour_nz).padStart(2, "0")}:00–${String(r.hour_nz + 1).padStart(2, "0")}:00</div>
      <div class="t-row"><span>Average price</span><span>${money(r.price)}/MWh</span></div>
      <div class="t-row"><span>Half hours above spike threshold</span><span>${(r.spike_share * 100).toFixed(1)}%</span></div>`));
    cell.addEventListener("pointerleave", hideTip);
    f.svg.appendChild(cell);
  }
  MONTHS.forEach((mName, i) => f.svg.appendChild(text({ x: f.m.left - 6, y: f.m.top + (i + 0.5) * ch + 4, "text-anchor": "end" }, mName)));
  for (let hr = 0; hr < 24; hr += 3) f.svg.appendChild(text({ x: f.m.left + (hr + 0.5) * cw, y: f.m.top + f.h + 18, "text-anchor": "middle" }, `${String(hr).padStart(2, "0")}:00`));
  $("#heat-scale").innerHTML = `<div class="bar" style="background:linear-gradient(90deg, ${seq(0)}, ${seq(0.5)}, ${seq(1)})"></div><div class="ends"><span>${money(lo)}</span><span>${money(hi)} /MWh</span></div>`;
}

// ---------------------------------------------------------------- forecast

function renderForecast() {
  segmented($("#fc-island"), islandOptions, state.fcIsland, (v) => { state.fcIsland = v; renderForecast(); });
  const rows = DATA.forecast.filter((r) => r.island === state.fcIsland).slice(-61);
  const t = (r) => dateOf(r.target_date).getTime();
  const series = [
    { name: "Actual", color: css("--text-primary"), points: rows.map((r) => [t(r), r.actual]) },
    { name: METHODS.model.name, color: css("--series-1"), points: rows.map((r) => [t(r), r.model]) },
    { name: METHODS.naive.name, color: css("--series-2"), dashed: true, points: rows.map((r) => [t(r), r.naive]) },
  ];
  legend($("#fc-legend"), series);
  const weekly = (t0, t1) => { const out = []; for (let x = t0; x <= t1; x += 14 * 864e5) out.push(x); return out; };
  timeChart($("#fc-chart"), series, { yFormat: (v) => `$${v}`, tipFormat: (v) => `${money(v)}/MWh`, xTicks: weekly, xFormat: (x) => new Intl.DateTimeFormat("en-NZ", { day: "numeric", month: "short", timeZone: "UTC" }).format(new Date(x)) });
  const next = DATA.forecast.find((r) => r.island === state.fcIsland && r.is_future);
  const all = DATA.scores.filter((r) => r.island === state.fcIsland && r.period === "all");
  const model = all.find((r) => r.method === "model");
  $("#fc-kpis").innerHTML = [
    next ? [money(next.model), `forecast for ${day.format(dateOf(next.target_date))} ($/MWh)`] : null,
    model ? [`$${fmt(model.mae, 1)}`, `mean absolute error over ${fmt(model.days)} days`] : null,
    model ? [pct(model.skill_vs_naive), "skill vs naive (tomorrow = today)"] : null,
  ].filter(Boolean).map(([v, l]) => `<div class="kpi"><div class="value">${v}</div><div class="label">${l}</div></div>`).join("");
  const periods = [...new Set(DATA.scores.filter((r) => r.island === state.fcIsland).map((r) => r.period))].sort((a, b) => (a === "all") - (b === "all") || a.localeCompare(b));
  const get = (p, mth) => DATA.scores.find((r) => r.island === state.fcIsland && r.period === p && r.method === mth);
  $("#fc-table").innerHTML = `<thead><tr><th>Period</th>${Object.values(METHODS).map((m) => `<th><span class="swatch" style="background:${css(`--series-${m.slot}`)}"></span>${m.name} MAE</th>`).join("")}<th>Skill vs naive</th></tr></thead><tbody>${periods
    .map((p) => `<tr><td>${p === "all" ? "All days" : p}</td>${Object.keys(METHODS).map((k) => `<td>$${fmt(get(p, k)?.mae, 1)}</td>`).join("")}<td>${pct(get(p, "model")?.skill_vs_naive)}</td></tr>`)
    .join("")}</tbody>`;
}

// ---------------------------------------------------------------- drivers

function renderDrivers() {
  segmented($("#drv-island"), islandOptions, state.drvIsland, (v) => { state.drvIsland = v; renderDrivers(); });
  const rows = DATA.drivers.filter((r) => r.island === state.drvIsland).sort((a, b) => a.effect - b.effect);
  const container = $("#drivers");
  const f = frame(container, 0.4, { left: Math.min(330, Math.max(container.clientWidth, 320) * 0.45) });
  if (!rows.length) return empty(f);
  const lo = Math.min(0, ...rows.map((r) => r.low)), hi = Math.max(0, ...rows.map((r) => r.high));
  const xt = niceTicks(lo, hi, 6);
  const [x0, x1] = [Math.min(lo, xt[0]), Math.max(hi, xt[xt.length - 1])];
  const sx = (v) => f.m.left + ((v - x0) / (x1 - x0 || 1)) * f.w;
  xAxis(f, xt, sx, (t) => pct(t));
  f.svg.appendChild(svgEl("line", { class: "zero", x1: sx(0), x2: sx(0), y1: f.m.top, y2: f.m.top + f.h }));
  const rh = f.h / rows.length;
  const color = islandColor(state.drvIsland);
  rows.forEach((r, i) => {
    const y = f.m.top + (i + 0.5) * rh;
    f.svg.appendChild(text({ x: f.m.left - 10, y: y + 4, "text-anchor": "end" }, `${r.description}${r.unit === "yes vs no" ? "" : " (+1 SD)"}`));
    f.svg.appendChild(svgEl("line", { class: "whisker", x1: sx(r.low), x2: sx(r.high), y1: y, y2: y, stroke: color }));
    const dot = svgEl("circle", { cx: sx(r.effect), cy: y, r: 6, fill: color, stroke: css("--surface-1"), "stroke-width": 2 });
    dot.addEventListener("pointermove", (e) => showTip(e, `<div class="t-head">${r.description}</div>
      <div class="t-row"><span>Effect on price</span><span>${pct(r.effect, 1)}</span></div>
      <div class="t-row"><span>95% interval</span><span>${pct(r.low, 1)} to ${pct(r.high, 1)}</span></div>`));
    dot.addEventListener("pointerleave", hideTip);
    f.svg.appendChild(dot);
  });
  const r0 = rows[0];
  $("#drivers-sub").textContent = `Change in the daily ${ISLANDS[state.drvIsland].node} price for a one standard deviation change in each driver, holding the others and the month fixed, ${day.format(dateOf(r0.first_date))} to ${day.format(dateOf(r0.last_date))} (${fmt(r0.n_days)} days, R² ${fmt(r0.r2, 2)}). Bars show 95% intervals (Newey-West). Demand is left out because cold weather works through it.`;
}

// ---------------------------------------------------------------- revisions

function renderRevisions() {
  const rows = DATA.revisions.slice(0, 14);
  $("#revisions").innerHTML = `<thead><tr><th>Trading date</th><th>Prices tracked</th><th>Revised</th><th>Interim → final</th><th>Mean change</th><th>Largest change</th></tr></thead><tbody>${rows
    .map((r) => `<tr><td>${day.format(dateOf(r.trading_date))}</td><td>${fmt(r.prices_tracked)}</td><td>${fmt(r.prices_revised)}</td><td>${fmt(r.interim_to_final)}</td><td>${r.mean_abs_change == null ? "–" : `$${fmt(r.mean_abs_change, 2)}`}</td><td>$${fmt(r.max_abs_change, 2)}</td></tr>`)
    .join("")}</tbody>`;
  $("#revisions-note").textContent = rows.length && rows.every((r) => !r.prices_revised)
    ? "No price in this window has changed yet. Days that were already final when tracking began have a single version; the latest interim days will show their changes once the final prices are published."
    : "";
}

// ---------------------------------------------------------------- main

function renderAll() {
  renderTiles();
  renderExplorer();
  renderRegimes();
  renderDry();
  renderMap();
  renderHeatmap();
  renderForecast();
  renderDrivers();
  renderRevisions();
}

async function main() {
  const files = ["meta", "daily", "heatmap", "nodes", "regimes", "dry", "forecast", "scores", "drivers", "revisions"];
  const loaded = await Promise.all(files.map((f) => fetch(`data/${f}.json`).then((r) => r.json())));
  files.forEach((f, i) => { DATA[f] = f === "meta" ? loaded[i] : table(loaded[i]); });
  const drvSel = $("#explorer-driver");
  drvSel.innerHTML = Object.entries(DRIVERS).map(([k, v]) => `<option value="${k}">${v.label}</option>`).join("");
  drvSel.value = state.driver;
  drvSel.addEventListener("change", () => { state.driver = drvSel.value; renderExplorer(); });
  $("#explorer-season").addEventListener("change", (e) => { state.season = e.target.value; renderExplorer(); });
  $("#source").textContent = `Data from ${day.format(dateOf(DATA.meta.first_date))} to ${day.format(dateOf(DATA.meta.last_date))}. Updated ${new Date(DATA.meta.generated_at).toLocaleString("en-NZ", { timeZone: "Pacific/Auckland" })} NZ time.`;
  renderAll();
  let t;
  window.addEventListener("resize", () => { clearTimeout(t); t = setTimeout(renderAll, 150); });
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", renderAll);
}

main();
