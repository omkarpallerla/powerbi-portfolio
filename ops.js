// Live operations dashboard: filters and cross-filtering over real BTS flight aggregates.
(() => {
const root = document.getElementById("ops");
if (!root) return;
const $ = s => root.querySelector(s);
const esc = s => String(s).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const pct = v => isFinite(v) ? (v * 100).toFixed(1) + "%" : "–";
const num = v => Math.round(v).toLocaleString("en-US");
const CAUSES = [["Late inbound aircraft", 12], ["Airline (crew, maintenance)", 11], ["Air traffic system", 13], ["Weather", 14], ["Security", 15]];
const SVGNS = "http://www.w3.org/2000/svg";
let D, F = {m: -1, a: -1, o: -1};

fetch("data/ops_cube.json").then(r => r.json()).then(d => { D = d; init(); }).catch(() => {
  $(".ops-load").textContent = "The live data didn't load. The screenshots below show the same report.";
});

function init() {
  const sel = (id, label, items) => {
    const s = $(id);
    s.innerHTML = `<option value="-1">${label}</option>` + items.map((t, i) => `<option value="${i}">${esc(t)}</option>`).join("");
    s.onchange = () => { F[s.dataset.k] = +s.value; draw(); };
  };
  const mname = m => new Date(m + "-15").toLocaleString("en-US", {month: "long", year: "numeric"});
  sel("#fm", "All months (Jul–Sep 2026)", D.months.map(mname));
  sel("#fa", "All airlines", D.airlines.map(a => a[1]));
  sel("#fo", "All airports", D.airports.map(a => a[0] === "Other" ? a[1] : `${a[0]} · ${a[1]}`));
  $("#freset").onclick = () => { F = {m: -1, a: -1, o: -1}; draw(); };
  $(".ops-load").remove();
  root.classList.add("ready");
  draw();
}

function setF(k, v) { F[k] = F[k] === v ? -1 : v; draw(); }

function draw() {
  ["m", "a", "o"].forEach(k => root.querySelector(`[data-k="${k}"]`).value = F[k]);
  $("#freset").hidden = F.m < 0 && F.a < 0 && F.o < 0;
  const W = D.dayW, R = D.day, mOf = i => D.dates[i].slice(0, 7);
  const tot = new Float64Array(W), byA = D.airlines.map(() => [0, 0]), byO = D.airports.map(() => new Float64Array(8));
  const days = D.dates.map(() => [0, 0]), net = [0, 0], netA = D.airlines.map(() => [0, 0]);
  for (let i = 0; i < R.length; i += W) {
    const d = R[i], a = R[i + 1], o = R[i + 2];
    if (F.m >= 0 && mOf(d) !== D.months[F.m]) continue;
    const okA = F.a < 0 || a === F.a, okO = F.o < 0 || o === F.o;
    if (okO) { byA[a][0] += R[i + 4]; byA[a][1] += R[i + 5]; }
    if (okA) { const b = byO[o]; b[0] += R[i + 3]; b[1] += R[i + 4]; b[2] += R[i + 5]; b[3] += R[i + 6]; b[4] += R[i + 9]; b[5] += R[i + 10]; }
    net[0] += R[i + 4]; net[1] += R[i + 5];
    if (!okA || !okO) continue;
    for (let k = 3; k < W; k++) tot[k] += R[i + k];
    days[d][0] += R[i + 4]; days[d][1] += R[i + 5];
  }
  const HR = D.hour, HW = D.hourW, byH = {};
  for (let i = 0; i < HR.length; i += HW) {
    if ((F.m >= 0 && HR[i] !== F.m) || (F.a >= 0 && HR[i + 1] !== F.a) || (F.o >= 0 && HR[i + 2] !== F.o)) continue;
    const h = HR[i + 3]; (byH[h] ||= [0, 0]); byH[h][0] += HR[i + 4]; byH[h][1] += HR[i + 5];
  }
  const [n, c, t, x, l, lm, ts, tn] = [3, 4, 5, 6, 7, 8, 9, 10].map(k => tot[k]);
  const ot = t / c, gap = (ot - net[1] / net[0]) * 100;
  const causeMin = CAUSES.map(([, k]) => tot[k]);
  const scope = [F.a >= 0 ? D.airlines[F.a][1] : "", F.o >= 0 ? (D.airports[F.o][0] === "Other" ? "other airports" : D.airports[F.o][0]) : ""].filter(Boolean).join(" at ");
  $("#kpis").innerHTML = [
    [num(n), "flights scheduled"],
    [pct(ot), "on time", "arrived < 15 min late"],
    [(F.a < 0 && F.o < 0) ? "–" : (gap >= 0 ? "+" : "") + gap.toFixed(1), "pts vs network", (F.a < 0 && F.o < 0) ? "pick an airline or airport" : (gap >= 0 ? "better than average" : "worse than average")],
    [pct(x / n), "cancelled"],
    [(lm / l).toFixed(0) + " min", "avg delay if late"],
    [(ts / tn).toFixed(1) + " min", "avg taxi-out"]
  ].map(([v, k, s]) => `<div class="kpi"><strong>${v}</strong><span>${k}</span>${s ? `<em>${s}</em>` : ""}</div>`).join("");
  $("#scope").textContent = scope ? `Showing ${scope}` : "Showing the whole network";

  // daily line + 7-day rolling
  const pts = days.map((v, i) => ({i, v: v[0] ? v[1] / v[0] : null})).filter(p => p.v !== null);
  const roll = pts.map((p, j) => { const s = pts.slice(Math.max(0, j - 6), j + 1); const cc = s.reduce((a, q) => a + days[q.i][0], 0), tt = s.reduce((a, q) => a + days[q.i][1], 0); return {i: p.i, v: tt / cc}; });
  line($("#c-trend"), pts, roll);
  // airline bars (cross-filter)
  const al = byA.map((v, i) => ({i, label: D.airlines[i][1], v: v[0] ? v[1] / v[0] : 0, n: v[0]})).filter(b => b.n > 0).sort((a, b) => b.v - a.v);
  hbars($("#c-air"), al, F.a, i => setF("a", i), b => `${b.label}: ${pct(b.v)} on time · ${num(b.n)} completed flights`);
  // hour columns
  const hs = Object.keys(byH).map(Number).sort((a, b) => a - b).map(h => ({h, v: byH[h][1] / byH[h][0], n: byH[h][0]})).filter(b => b.n >= 30);
  cols($("#c-hour"), hs);
  // causes stacked bar
  stack($("#c-cause"), causeMin);
  // airport table
  const rows = byO.map((b, i) => ({i, code: D.airports[i][0], city: D.airports[i][1], n: b[0], ot: b[2] / b[1], x: b[3] / b[0], tx: b[4] / b[5]})).filter(r => r.n > 0);
  table(rows, net[1] / net[0]);
}

function svg(el, w, h) {
  el.innerHTML = ""; const s = document.createElementNS(SVGNS, "svg");
  s.setAttribute("viewBox", `0 0 ${w} ${h}`); s.setAttribute("role", "img"); el.appendChild(s); return s;
}
function add(p, tag, at, text) { const e = document.createElementNS(SVGNS, tag); for (const k in at) e.setAttribute(k, at[k]); if (text != null) e.textContent = text; p.appendChild(e); return e; }
const tip = document.createElement("div"); tip.className = "tip"; tip.hidden = true; document.body.appendChild(tip);
function showTip(e, html) { tip.innerHTML = html; tip.hidden = false; const r = tip.getBoundingClientRect(); let x = e.clientX + 14, y = e.clientY - r.height - 10; if (x + r.width > innerWidth - 8) x = e.clientX - r.width - 14; if (y < 8) y = e.clientY + 16; tip.style.left = x + "px"; tip.style.top = y + "px"; }
function hideTip() { tip.hidden = true; }

function yScale(lo, hi, top, bot) { return v => bot - (v - lo) / (hi - lo) * (bot - top); }
function grid(s, y, ticks, x0, x1, fmt) { ticks.forEach(v => { add(s, "line", {x1: x0, x2: x1, y1: y(v), y2: y(v), class: "gl"}); add(s, "text", {x: x0 - 6, y: y(v) + 4, class: "ax", "text-anchor": "end"}, fmt(v)); }); }

function line(el, pts, roll) {
  const w = 640, h = 230, L = 44, Rr = 10, T = 12, B = 200, s = svg(el, w, h);
  const lo = 0.4, hi = 1, y = yScale(lo, hi, T, B), n = D.dates.length, x = i => L + i / (n - 1) * (w - L - Rr);
  grid(s, y, [0.4, 0.6, 0.8, 1], L, w - Rr, v => Math.round(v * 100) + "%");
  D.months.forEach(m => { const i = D.dates.findIndex(d => d.startsWith(m)); add(s, "text", {x: x(i), y: B + 20, class: "ax"}, new Date(m + "-15").toLocaleString("en-US", {month: "short"})); });
  const path = a => a.map((p, j) => (j ? "L" : "M") + x(p.i).toFixed(1) + " " + y(Math.max(lo, p.v)).toFixed(1)).join("");
  add(s, "path", {d: path(pts), class: "ln ln-day"});
  add(s, "path", {d: path(roll), class: "ln ln-roll"});
  const cross = add(s, "line", {y1: T, y2: B, class: "cross", visibility: "hidden"});
  const hit = add(s, "rect", {x: L, y: T, width: w - L - Rr, height: B - T, fill: "transparent"});
  hit.addEventListener("pointermove", e => {
    const r = s.getBoundingClientRect(), px = (e.clientX - r.left) / r.width * w;
    let best = pts[0]; for (const p of pts) if (Math.abs(x(p.i) - px) < Math.abs(x(best.i) - px)) best = p;
    const rv = roll.find(q => q.i === best.i);
    cross.setAttribute("x1", x(best.i)); cross.setAttribute("x2", x(best.i)); cross.setAttribute("visibility", "visible");
    showTip(e, `<b>${new Date(D.dates[best.i] + "T12:00").toLocaleDateString("en-US", {weekday: "short", month: "short", day: "numeric"})}</b><br>On time: ${pct(best.v)}<br>7-day average: ${pct(rv.v)}`);
  });
  hit.addEventListener("pointerleave", () => { cross.setAttribute("visibility", "hidden"); hideTip(); });
}

function hbars(el, bars, active, onPick, label) {
  const rowH = 22, w = 420, L = 92, h = bars.length * rowH + 8, s = svg(el, w, h), x = v => Math.min(1, v) * (w - L - 54);
  bars.forEach((b, k) => {
    const yy = 4 + k * rowH, dim = active >= 0 && active !== b.i;
    const g = add(s, "g", {class: "bar" + (dim ? " dim" : ""), tabindex: 0, role: "button", "aria-label": label(b)});
    add(g, "rect", {x: 0, y: yy, width: w, height: rowH, fill: "transparent"});
    add(g, "text", {x: L - 8, y: yy + 15, class: "lab", "text-anchor": "end"}, b.label);
    add(g, "rect", {x: L, y: yy + 3, width: Math.max(2, x(b.v)), height: rowH - 6, rx: 3, class: "mk"});
    add(g, "text", {x: L + Math.max(2, x(b.v)) + 6, y: yy + 15, class: "val"}, pct(b.v));
    g.addEventListener("click", () => onPick(b.i));
    g.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onPick(b.i); } });
    g.addEventListener("pointermove", e => showTip(e, esc(label(b)) + "<br><i>Click to filter</i>"));
    g.addEventListener("pointerleave", hideTip);
  });
}

function cols(el, hs) {
  const w = 640, h = 220, L = 44, T = 12, B = 190, s = svg(el, w, h), y = yScale(0, 1, T, B);
  grid(s, y, [0, 0.25, 0.5, 0.75, 1], L, w - 6, v => Math.round(v * 100) + "%");
  hs = hs.filter(b => b.n > 0).sort((p, q) => p.h - q.h);
  const slot = (w - L - 6) / Math.max(1, hs.length);
  hs.forEach((b, i) => {
    const xx = L + i * slot, g = add(s, "g", {class: "bar"});
    add(g, "rect", {x: xx, y: T, width: slot, height: B - T, fill: "transparent"});
    add(g, "rect", {x: xx + 2, y: y(b.v), width: slot - 4, height: B - y(b.v), rx: 3, class: "mk"});
    if (b.h % 3 === 0) add(s, "text", {x: xx + slot / 2, y: B + 18, class: "ax", "text-anchor": "middle"}, b.h === 0 ? "<6a" : b.h < 12 ? b.h + "a" : b.h === 12 ? "12p" : (b.h - 12) + "p");
    g.addEventListener("pointermove", e => showTip(e, `<b>${b.h === 0 ? "Before 6:00" : b.h + ":00-" + b.h + ":59"} departures</b><br>On time: ${pct(b.v)}<br>${num(b.n)} completed flights`));
    g.addEventListener("pointerleave", hideTip);
  });
}

function stack(el, mins) {
  const total = mins.reduce((a, b) => a + b, 0);
  el.innerHTML = `<div class="stk">${mins.map((m, i) => `<span class="s${i + 1}" style="flex:${m}" data-i="${i}"></span>`).join("")}</div>
  <ul class="legend">${mins.map((m, i) => `<li><i class="s${i + 1}"></i>${CAUSES[i][0]}<b>${total ? (m / total * 100).toFixed(1) : 0}%</b></li>`).join("")}</ul>`;
  el.querySelectorAll(".stk span").forEach(sp => {
    const i = +sp.dataset.i;
    sp.addEventListener("pointermove", e => showTip(e, `<b>${CAUSES[i][0]}</b><br>${num(mins[i] / 60)} hours of delay · ${(mins[i] / total * 100).toFixed(1)}%`));
    sp.addEventListener("pointerleave", hideTip);
  });
}

let sortK = "n", sortDir = -1;
function table(rows, netOt) {
  rows.forEach(r => r.gap = (r.ot - netOt) * 100);
  rows.sort((a, b) => (a.code === "Other") - (b.code === "Other") || (a[sortK] > b[sortK] ? 1 : -1) * sortDir);
  const H = [["code", "Airport"], ["n", "Flights"], ["ot", "On time"], ["gap", "vs network"], ["x", "Cancelled"], ["tx", "Taxi-out"]];
  $("#t-apt").innerHTML = `<thead><tr>${H.map(([k, l]) => `<th scope="col"><button type="button" data-s="${k}" aria-label="Sort by ${l}">${l}${sortK === k ? (sortDir < 0 ? " ↓" : " ↑") : ""}</button></th>`).join("")}</tr></thead>
  <tbody>${rows.map(r => `<tr data-i="${r.i}" class="${F.o === r.i ? "on" : ""}" tabindex="0"><th scope="row">${r.code === "Other" ? "Other" : `<b>${r.code}</b> <span>${esc(r.city.split(",")[0])}</span>`}</th><td>${num(r.n)}</td><td>${pct(r.ot)}</td><td class="${r.gap >= 0 ? "up" : "dn"}">${r.gap >= 0 ? "▲ +" : "▼ "}${r.gap.toFixed(1)}</td><td>${(r.x * 100).toFixed(1)}%</td><td>${r.tx.toFixed(1)}</td></tr>`).join("")}</tbody>`;
  $("#t-apt").querySelectorAll("th button").forEach(b => b.onclick = () => { const k = b.dataset.s; sortDir = sortK === k ? -sortDir : (k === "code" ? 1 : -1); sortK = k; draw(); });
  $("#t-apt").querySelectorAll("tbody tr").forEach(tr => { const go = () => setF("o", +tr.dataset.i); tr.onclick = go; tr.onkeydown = e => { if (e.key === "Enter") go(); }; });
}
})();
