"""Self-contained interactive HTML heatmap of every game in the rolling window.

Same encoding as chart.py's SVG (rows = games, columns = threads, cell shade = commenters naming
the game that week, same bins and blue ramp), but with all games instead of the top 20: search,
sort, a one-week filter, cell tooltips and a per-game detail panel. Vanilla JS, no external
requests; rows are virtualised so ~1,500 games stay fast. Output is deterministic, so a re-render
without new data produces no diff. Deployed to GitHub Pages by .github/workflows/pages.yml.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from html import escape
from typing import TYPE_CHECKING

from . import chart
from .pipeline import WeekResult

if TYPE_CHECKING:
    from .library import Stats

# Detail chart series: categorical slots 1 (blue) and 2 (orange), stepped per mode.
SERIES = {"light": ("#257de0", "#f47230"), "dark": ("#338ced", "#e76624")}


def _css_vars(mode: str) -> str:
    t = chart.THEMES[mode]
    v = {k: t[k] for k in ("surface", "empty", "primary", "secondary", "muted", "rule")}
    for i, fill in enumerate(t["ramp"]):
        v[f"c{i}"] = fill
        v[f"i{i}"] = chart._ink(fill, t["ink_on_fill"])
    v["s1"], v["s2"] = SERIES[mode]
    return ";".join(f"--{k}:{val}" for k, val in v.items())


def page(window: list[WeekResult], stats: dict[str, "Stats"], week_url: Callable[[WeekResult], str],
         back_url: str) -> str:
    n = len(window)
    likes: dict[str, int] = {}
    m: dict[str, list[int]] = {}
    p: dict[str, list[int]] = {}
    for i, w in enumerate(window):
        for g in w.games:
            m.setdefault(g.key, [0] * n)[i] = g.mentioners
            p.setdefault(g.key, [0] * n)[i] = g.players
            likes[g.key] = likes.get(g.key, 0) + g.likes
    keys = sorted(stats, key=lambda k: (-sum(m[k]), stats[k].name.lower(), k))
    data = {
        "weeks": [[w.number, chart._day(w), week_url(w)] for w in window],
        "bins": [lo for lo, _ in chart.BINS],
        "binLabels": [lab for _, lab in chart.BINS],
        "games": [[stats[k].name, stats[k].year, m[k], p[k], len(stats[k].players),
                   len(stats[k].mentioners), likes[k]] for k in keys],
    }
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    first, last = window[0], window[-1]
    sub = (f"{n} thread{'s' if n != 1 else ''} from {chart._day(first)} {first.published[:4]} "
           f"to {chart._day(last)} {last.published[:4]} · {len(keys)} games")
    return (TEMPLATE
            .replace("%LIGHT%", _css_vars("light"))
            .replace("%DARK%", _css_vars("dark"))
            .replace("%SUB%", escape(sub))
            .replace("%BACK%", escape(back_url))
            .replace("%DATA%", blob))


TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>What are we all playing? Last three months</title>
<style>
:root{%LIGHT%;color-scheme:light;--row:26px;--cell:40px;--name:260px;--num:60px}
@media (prefers-color-scheme:dark){:root{%DARK%;color-scheme:dark}}
*{box-sizing:border-box}
html,body{margin:0;height:100%}
body{background:var(--surface);color:var(--primary);font:14px/1.4 system-ui,-apple-system,"Segoe UI",Helvetica,Arial,sans-serif;
  display:flex;flex-direction:column;font-variant-numeric:tabular-nums}
header{padding:16px 20px 8px}
h1{font-size:20px;margin:0 0 2px;font-weight:650}
.sub{color:var(--secondary);margin:0}
a{color:inherit}
.controls{display:flex;flex-wrap:wrap;gap:8px 16px;align-items:center;padding:8px 20px 12px;border-bottom:1px solid var(--rule)}
input[type=search],select{font:inherit;color:var(--primary);background:var(--surface);border:1px solid var(--rule);border-radius:6px;padding:5px 8px}
input[type=search]{width:min(280px,100%)}
label{color:var(--secondary);display:inline-flex;gap:6px;align-items:center}
.count{color:var(--muted);margin-left:auto}
.legend{display:flex;align-items:center;gap:6px;color:var(--secondary);font-size:12px}
.legend i{display:inline-block;width:26px;height:12px;border-radius:3px}
#detail{border-bottom:1px solid var(--rule);padding:12px 20px;display:none}
#detail.open{display:block}
#detail h2{font-size:16px;margin:0;font-weight:650}
#detail .meta{color:var(--secondary);margin:2px 0 8px}
#detail .close{float:right;font:inherit;background:none;border:1px solid var(--rule);border-radius:6px;color:var(--secondary);cursor:pointer;padding:2px 8px}
.dwrap{display:flex;flex-wrap:wrap;gap:12px 32px;align-items:flex-start}
.dkey{display:flex;gap:16px;color:var(--secondary);font-size:12px;margin-bottom:4px}
.dkey span::before{content:"";display:inline-block;width:16px;height:2px;vertical-align:middle;margin-right:6px;background:var(--k)}
#dchart{display:block;overflow:visible}
.dtable{border-collapse:collapse;font-size:12px}
.dtable th,.dtable td{padding:2px 6px;text-align:right}
.dtable th{color:var(--muted);font-weight:500}
.dtable td:first-child,.dtable th:first-child{text-align:left;color:var(--secondary)}
#scroller{flex:1;overflow:auto;position:relative;min-height:200px}
#sizer{position:relative}
.row{display:grid;grid-template-columns:var(--name) repeat(var(--n),var(--cell)) var(--num) var(--num);column-gap:2px;
  height:var(--row);align-items:center;min-width:max-content}
.head{position:sticky;top:0;z-index:3;background:var(--surface);height:44px;border-bottom:1px solid var(--rule)}
.head div{text-align:center;font-size:12px;color:var(--secondary);line-height:1.2}
.head small{display:block;color:var(--muted);font-size:11px}
.head a{text-decoration:none}.head a:hover{text-decoration:underline}
.head .num,.row .num{text-align:right;padding-right:8px}
.name{position:sticky;left:0;z-index:1;background:var(--surface);padding:0 12px 0 20px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;height:100%;line-height:var(--row)}
.head .name{z-index:4;text-align:left;line-height:44px}
#rows{position:absolute;left:0;right:0}
.g{cursor:pointer;border-radius:4px}
.g:hover .name,.g:focus .name{color:var(--primary);text-decoration:underline}
.g:focus{outline:2px solid var(--s1);outline-offset:-2px}
.g.sel .name{font-weight:650}
.yr{color:var(--muted)}
.c{height:22px;border-radius:3px;background:var(--empty);text-align:center;line-height:22px;font-size:12px;font-weight:600}
.c:hover{outline:2px solid var(--primary);outline-offset:-1px}
.b0{background:var(--c0);color:var(--i0)}.b1{background:var(--c1);color:var(--i1)}.b2{background:var(--c2);color:var(--i2)}
.b3{background:var(--c3);color:var(--i3)}.b4{background:var(--c4);color:var(--i4)}
.num{color:var(--secondary);font-size:13px}
.empty{padding:24px 20px;color:var(--muted)}
#tip{position:fixed;pointer-events:none;z-index:10;background:var(--surface);border:1px solid var(--rule);border-radius:6px;
  padding:6px 10px;font-size:12px;box-shadow:0 4px 12px rgba(0,0,0,.15);display:none;max-width:280px}
#tip b{font-size:14px;color:var(--primary)}
#tip .t{color:var(--secondary)}
footer{padding:8px 20px;color:var(--muted);font-size:12px;border-top:1px solid var(--rule)}
</style>
</head>
<body>
<header>
<h1>What are we all playing this weekend? Last three months</h1>
<p class="sub">%SUB% · from Rock Paper Shotgun comment threads · <a href="%BACK%">Rankings and weekly pages</a></p>
</header>
<div class="controls" role="search">
<input type="search" id="q" placeholder="Search games  ( / )" aria-label="Search games">
<label>Sort <select id="sort" aria-label="Sort games"></select></label>
<label><input type="checkbox" id="multi"> Only games named in 2+ threads</label>
<span class="legend" id="legend" aria-hidden="true">Commenters naming it</span>
<span class="count" id="count" aria-live="polite"></span>
</div>
<section id="detail" aria-live="polite"></section>
<div id="scroller" tabindex="-1">
<div class="row head" id="head"></div>
<div id="sizer"><div id="rows" role="list"></div></div>
</div>
<footer>Cell = commenters naming the game in that thread · bold number = the game’s peak week ·
Total = sum across threads · Played = unique commenters playing, finished or dropped it across the window.
Click a game for details.</footer>
<div id="tip" role="tooltip"></div>
<noscript><p class="empty">This chart needs JavaScript. The <a href="%BACK%">markdown version</a> has the top games.</p></noscript>
<script type="application/json" id="data">%DATA%</script>
<script>
(() => {
"use strict";
const D = JSON.parse(document.getElementById("data").textContent);
const W = D.weeks, N = W.length, ROW = 26;
const $ = id => document.getElementById(id);
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const fold = s => s.normalize("NFD").replace(/\\p{M}/gu, "").toLowerCase();
const bin = v => { let b = -1; D.bins.forEach((lo, i) => { if (v >= lo) b = i; }); return b; };
document.documentElement.style.setProperty("--n", N);

const G = D.games.map(([name, year, m, p, players, mentioners, likes], i) => {
  let pk = 0; m.forEach((v, j) => { if (v > m[pk]) pk = j; });
  return { i, name, year, m, p, players, mentioners, likes, key: fold(name),
           total: m.reduce((a, b) => a + b, 0), weeks: m.filter(v => v).length, pk };
});
const byName = (a, b) => a.key < b.key ? -1 : a.key > b.key ? 1 : a.i - b.i;
const SORTS = {
  total: ["Total mentions", (a, b) => b.total - a.total || byName(a, b)],
  peak: ["Peak week (oldest first)", (a, b) => a.pk - b.pk || b.m[b.pk] - a.m[a.pk] || byName(a, b)],
  players: ["Played by", (a, b) => b.players - a.players || b.total - a.total || byName(a, b)],
  weeks: ["Threads present", (a, b) => b.weeks - a.weeks || b.total - a.total || byName(a, b)],
  likes: ["Likes", (a, b) => b.likes - a.likes || byName(a, b)],
  name: ["Name", byName],
};
const sel = $("sort");
for (const [k, [label]] of Object.entries(SORTS)) sel.append(new Option(label, k));
const og = el("optgroup"); og.label = "Mentions in one thread";
W.slice().reverse().forEach(([num, day]) => og.append(new Option(`#${num} · ${day}`, "w" + W.findIndex(w => w[0] === num))));
sel.append(og);

// legend
const lg = $("legend");
D.binLabels.forEach((t, i) => { const s = el("span"); const sw = el("i", "b" + i); s.append(sw, " " + t); lg.append(s); });

// header
const head = $("head");
head.append(el("div", "name", "Game"));
W.forEach(([num, day, url]) => {
  const d = el("div"); const a = el("a", null, "#" + num); a.href = url; a.title = `Thread #${num} (${day})`;
  d.append(a, el("small", null, day)); head.append(d);
});
head.append(el("div", "num", "Total"), el("div", "num", "Played"));

let view = G, selected = null;
const rows = $("rows"), sizer = $("sizer"), scroller = $("scroller");

function apply() {
  const q = fold($("q").value.trim()), multi = $("multi").checked, s = sel.value;
  const cmp = s[0] === "w" ? (j => (a, b) => b.m[j] - a.m[j] || b.total - a.total || byName(a, b))(+s.slice(1)) : SORTS[s][1];
  view = G.filter(g => (!q || g.key.includes(q)) && (!multi || g.weeks > 1)).sort(cmp);
  $("count").textContent = view.length === G.length ? `${G.length} games` : `${view.length} of ${G.length} games`;
  sizer.style.height = Math.max(view.length * ROW, 1) + "px";
  scroller.scrollTop = 0;
  draw(true);
}

let drawn = [-1, -1];
function draw(force) {
  const top = Math.max(0, scroller.scrollTop - 44);
  const a = Math.max(0, Math.floor(top / ROW) - 10);
  const b = Math.min(view.length, Math.ceil((top + scroller.clientHeight) / ROW) + 10);
  if (!force && a === drawn[0] && b === drawn[1]) return;
  drawn = [a, b];
  rows.style.top = a * ROW + "px";
  const frag = document.createDocumentFragment();
  if (!view.length) frag.append(el("div", "empty", "No games match."));
  for (let r = a; r < b; r++) {
    const g = view[r];
    const row = el("div", "row g" + (g === selected ? " sel" : ""));
    row.tabIndex = 0; row.setAttribute("role", "listitem"); row.dataset.i = g.i;
    row.setAttribute("aria-label", `${g.name}: ${g.total} mentions across ${g.weeks} threads, played by ${g.players}`);
    const nm = el("div", "name", g.name);
    if (g.year) nm.append(el("span", "yr", " " + g.year));
    nm.title = g.name + (g.year ? ` (${g.year})` : "");
    row.append(nm);
    g.m.forEach((v, j) => {
      const c = el("div", "c" + (v ? " b" + bin(v) : ""), v && j === g.pk ? String(v) : null);
      c.dataset.w = j; row.append(c);
    });
    row.append(el("div", "num", g.total), el("div", "num", g.players));
    frag.append(row);
  }
  rows.replaceChildren(frag);
}
scroller.addEventListener("scroll", () => draw(false), { passive: true });
addEventListener("resize", () => draw(true));
$("q").addEventListener("input", apply);
sel.addEventListener("change", apply);
$("multi").addEventListener("change", apply);
addEventListener("keydown", e => {
  if (e.key === "/" && document.activeElement !== $("q")) { e.preventDefault(); $("q").focus(); }
  if (e.key === "Escape" && selected) closeDetail();
});

// tooltip
const tip = $("tip");
function showTip(c, x, y) {
  const g = G[+c.closest(".g").dataset.i], j = +c.dataset.w, [num, day] = W[j];
  tip.replaceChildren();
  const l1 = el("div"); l1.append(el("b", null, String(g.m[j])), el("span", "t", " mentioned by"));
  const l2 = el("div"); l2.append(el("b", null, String(g.p[j])), el("span", "t", " played by"));
  tip.append(el("div", null, g.name), el("div", "t", `#${num} · ${day}`), l1, l2);
  tip.style.display = "block";
  const r = tip.getBoundingClientRect();
  tip.style.left = Math.min(x + 14, innerWidth - r.width - 8) + "px";
  tip.style.top = (y + 16 + r.height > innerHeight ? y - r.height - 10 : y + 16) + "px";
}
rows.addEventListener("pointermove", e => {
  const c = e.target.closest(".c");
  if (c) showTip(c, e.clientX, e.clientY); else tip.style.display = "none";
});
rows.addEventListener("pointerleave", () => { tip.style.display = "none"; });
scroller.addEventListener("scroll", () => { tip.style.display = "none"; }, { passive: true });

// detail panel
const detail = $("detail"), NS = "http://www.w3.org/2000/svg";
const svgEl = (tag, attrs) => { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); return e; };
function openDetail(g) {
  selected = g;
  detail.replaceChildren();
  const close = el("button", "close", "Close ✕"); close.addEventListener("click", closeDetail);
  const h = el("h2", null, g.name); if (g.year) h.append(el("span", "yr", ` (${g.year})`));
  detail.append(close, h, el("p", "meta",
    `Named by ${g.mentioners} commenter${g.mentioners === 1 ? "" : "s"} and played by ${g.players} across the window · ` +
    `in ${g.weeks} of ${N} threads · ${g.likes} likes on those comments`));
  const wrap = el("div", "dwrap"), left = el("div");
  const key = el("div", "dkey");
  const k1 = el("span", null, "Mentioned by"); k1.style.setProperty("--k", "var(--s1)");
  const k2 = el("span", null, "Played by"); k2.style.setProperty("--k", "var(--s2)");
  key.append(k1, k2); left.append(key, chart(g)); wrap.append(left, table(g));
  detail.append(wrap);
  detail.classList.add("open");
  draw(true);
}
function closeDetail() { selected = null; detail.classList.remove("open"); draw(true); }
function chart(g) {
  const w = Math.max(360, N * 36), h = 140, L = 28, R = 12, T = 10, B = 22;
  const max = Math.max(1, ...g.m), step = max <= 5 ? 1 : Math.ceil(max / 4);
  const x = j => L + (N === 1 ? (w - L - R) / 2 : j * (w - L - R) / (N - 1));
  const y = v => T + (h - T - B) * (1 - v / (Math.ceil(max / step) * step));
  const s = svgEl("svg", { id: "dchart", width: w, height: h, viewBox: `0 0 ${w} ${h}`, role: "img",
    "aria-label": `Weekly mentions and players for ${g.name}` });
  for (let v = 0; v <= max; v += step) {
    s.append(svgEl("line", { x1: L, x2: w - R, y1: y(v), y2: y(v), stroke: v ? "var(--rule)" : "var(--muted)", "stroke-width": 1 }));
    const t = svgEl("text", { x: L - 6, y: y(v) + 4, "text-anchor": "end", "font-size": 11, fill: "var(--muted)" }); t.textContent = v; s.append(t);
  }
  W.forEach(([num], j) => { if (N <= 8 || j % 2 === (N - 1) % 2) {
    const t = svgEl("text", { x: x(j), y: h - 6, "text-anchor": "middle", "font-size": 11, fill: "var(--muted)" }); t.textContent = "#" + num; s.append(t); } });
  for (const [vals, col] of [[g.m, "var(--s1)"], [g.p, "var(--s2)"]]) {
    s.append(svgEl("polyline", { points: vals.map((v, j) => `${x(j)},${y(v)}`).join(" "), fill: "none", stroke: col,
      "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round" }));
    vals.forEach((v, j) => s.append(svgEl("circle", { cx: x(j), cy: y(v), r: 4, fill: col, stroke: "var(--surface)", "stroke-width": 2 })));
  }
  // crosshair + tooltip
  const hair = svgEl("line", { y1: T, y2: h - B, stroke: "var(--muted)", "stroke-width": 1, visibility: "hidden" });
  const hit = svgEl("rect", { x: L - 12, y: 0, width: w - L - R + 24, height: h, fill: "transparent" });
  s.append(hair, hit);
  hit.addEventListener("pointermove", e => {
    const bx = s.getBoundingClientRect(), px = (e.clientX - bx.left) * w / bx.width;
    let j = 0; W.forEach((_, k) => { if (Math.abs(x(k) - px) < Math.abs(x(j) - px)) j = k; });
    hair.setAttribute("x1", x(j)); hair.setAttribute("x2", x(j)); hair.setAttribute("visibility", "visible");
    tip.replaceChildren();
    const l1 = el("div"); l1.append(el("b", null, String(g.m[j])), el("span", "t", " mentioned by"));
    const l2 = el("div"); l2.append(el("b", null, String(g.p[j])), el("span", "t", " played by"));
    tip.append(el("div", "t", `#${W[j][0]} · ${W[j][1]}`), l1, l2);
    tip.style.display = "block";
    tip.style.left = Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 8) + "px";
    tip.style.top = e.clientY + 16 + "px";
  });
  hit.addEventListener("pointerleave", () => { hair.setAttribute("visibility", "hidden"); tip.style.display = "none"; });
  return s;
}
function table(g) {
  const t = el("table", "dtable"), hr = el("tr");
  hr.append(el("th", null, "Thread"));
  W.forEach(([num]) => hr.append(el("th", null, "#" + num)));
  t.append(hr);
  for (const [label, vals] of [["Mentioned by", g.m], ["Played by", g.p]]) {
    const tr = el("tr"); tr.append(el("td", null, label));
    vals.forEach(v => tr.append(el("td", null, v ? String(v) : "·"))); t.append(tr);
  }
  return t;
}
rows.addEventListener("click", e => { const r = e.target.closest(".g"); if (r) openDetail(G[+r.dataset.i]); });
rows.addEventListener("keydown", e => {
  const r = e.target.closest(".g"); if (!r) return;
  if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openDetail(G[+r.dataset.i]); }
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    const n = e.key === "ArrowDown" ? r.nextElementSibling : r.previousElementSibling;
    if (n) n.focus(); else scroller.scrollTop += e.key === "ArrowDown" ? ROW : -ROW;
  }
});

apply();
})();
</script>
</body>
</html>
"""
