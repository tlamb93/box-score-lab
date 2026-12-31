import { esc, chip, fmt, ord } from './format.js';
import { collapsibles } from './collapse.js';
import { define } from './glossary.js';

export const WINDOWS = [0, 5, 10, 15];
export const state = { pct: false, neutral: false, win: 0, tview: '' };  // win: team pages' last-N filter, 0 = season
try {
  state.pct = localStorage.getItem('pctMode') === '1';
  state.neutral = localStorage.getItem('neutral') === '1';
  const w = +localStorage.getItem('lastN');
  if (WINDOWS.includes(w)) state.win = w;
} catch {}
const save = () => { try { localStorage.setItem('pctMode', state.pct ? '1' : '0'); localStorage.setItem('neutral', state.neutral ? '1' : '0'); localStorage.setItem('lastN', state.win); } catch {} };

const cache = new Map();
// Seasons whose data files are stored gzipped (path prefixes, from the manifest).
let gzDirs = [];
export function setGz(manifest) {
  gzDirs = (manifest?.sports || []).flatMap(s => (s.gz || []).map(y => `data/${s.id}/${y}/`));
}
async function readJSON(r) {
  const buf = await r.arrayBuffer();
  const b = new Uint8Array(buf);
  // A server may already have undone the gzip (Content-Encoding); check the magic bytes.
  if (b[0] === 0x1f && b[1] === 0x8b) return new Response(new Blob([buf]).stream().pipeThrough(new DecompressionStream('gzip'))).json();
  return JSON.parse(new TextDecoder().decode(buf));
}
export function get(path) {
  if (!cache.has(path)) {
    const url = path.endsWith('.json') && gzDirs.some(d => path.startsWith(d)) ? path + '.gz' : path;
    cache.set(path, fetch(url).then(r => {
      if (!r.ok) throw new Error(`${path}: ${r.status}`);
      return readJSON(r);
    }).catch(e => { cache.delete(path); throw e; }));
  }
  return cache.get(path);
}

export function badge(team, teams, size = '') {
  const t = teams?.[team] || { color: '#555', alt: '#999' };
  const n = String(team ?? '').length;
  const L = lum(t.color);
  return `<span class="badge ${size}${n >= 4 ? ' l4' : ''}${L != null && 1.05 / (L + 0.05) < 3 ? ' dk' : ''}" style="background:${esc(t.color)};--alt:${esc(t.alt)}" aria-hidden="true">${esc(team)}</span>`;
}
// WCAG luminance: white letters are hard to read on light team colours
function lum(c) {
  const p = rgb(c);
  if (!p) return null;
  const [r, g, b] = p.map(x => (x /= 255) <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
// A team's player logs; college puts many teams in one file (players.json shards).
export async function teamLogs(sport, season, t, pl) {
  const sh = pl?.shards?.[t];
  if (!sh) return get(`data/${sport}/${season}/players/${t}.json`);
  return (await get(`data/${sport}/${season}/players/${sh}.json`))[t] || {};
}
// Thrown by a page when its link points at something that isn't there. The
// message is written for the reader; the router adds the ways out.
export class NotFound extends Error {
  constructor(title, message) { super(message); this.title = title; }
}
// A player's season line from their logs with each team ([{games, season, total?}]).
// Traded NBA and NHL players have a "total" over all their teams; football's
// "season" already covers them all.
export const seasonLine = parts => parts.find(x => x?.total)?.total || parts.find(x => x?.season)?.season;
// Two teams with similar colours: give the home team its alternate colour
// (or a neutral grey) so charts and bars can tell them apart.
const rgb = c => { const m = /^#?([0-9a-f]{6})$/i.exec(c || ''); if (!m) return null; const n = parseInt(m[1], 16); return [n >> 16, (n >> 8) & 255, n & 255]; };
const dist = (x, y) => { const p = rgb(x), q = rgb(y); return p && q ? Math.hypot(p[0] - q[0], p[1] - q[1], p[2] - q[2]) : 999; };
const usable = c => { const p = rgb(c); return p && p[0] + p[1] + p[2] < 640; };
export function pairTeams(T, a, h) {
  const ca = T[a]?.color, ch = T[h]?.color;
  if (!ca || !ch || dist(ca, ch) >= 110) return T;
  const alt = T[h].alt;
  const pick = usable(alt) && dist(alt, ca) >= 110 ? alt : dist('#6b7280', ca) >= 110 ? '#6b7280' : '#111827';
  return { ...T, [h]: { ...T[h], color: pick, alt: T[h].color } };
}
export const seasonName = (S, y) => S?.seasonLabel ? S.seasonLabel(y) : String(y);
export const seasonOpts = (S, seasons, cur) => seasons.map(y => `<option value="${y}" ${y === cur ? 'selected' : ''}>${esc(seasonName(S, y))}</option>`).join('');
export const teamName = (t, teams) => teams?.[t] ? `${teams[t].city} ${teams[t].name}` : t;

export const H = {
  board: (s, y, w) => `#${s}-${y}${!w ? '' : /^\d{4}-/.test(w) ? '-d' + w : '-w' + w}`,
  game: (s, id) => `#${s}-g-${id.replace(/_/g, '-')}`,
  preview: (s, id) => `#${s}-m-${id.replace(/_/g, '-')}`,
  teams: (s, y) => `#${s}-${y}-teams`,
  team: (s, y, t) => `#${s}-t-${y}-${t}`,
  leaders: (s, y) => `#${s}-${y}-leaders`,
  player: (s, y, pid) => `#${s}-p-${y}-${pid}`,
  compare: (s, y, a, b) => `#${s}-c-${y}-${a}${b ? '-vs-' + b : ''}`,
  about: sport => sport ? `#${sport}-how-it-works` : '#how-it-works',
};

const RAMP = ['--lo:1', '--lo:.6', '--lo:.25', 'mid', '--hi:.25', '--hi:.6', '--hi:1'].map(s => {
  if (s === 'mid') return 'var(--card)';
  const [k, t] = s.split(':');
  return `color-mix(in srgb, var(${k}) ${Math.round(12 + t * 88)}%, var(--card))`;
});

// Legend plus the two global switches. `neutral` false hides that switch.
export function toolbar(compareText, neutral = true) {
  return `<div class="tools">
    <span class="legend"><span class="ramp">${RAMP.map(c => `<i style="background:${c}"></i>`).join('')}</span>${esc(compareText)}</span>
    <span class="tg">
      ${neutral ? `<button class="toggle" id="nm" aria-pressed="${state.neutral}" title="Leave out plays when either team's win probability is below 10% or above 90%">Neutral situations only</button>` : ''}
      <button class="toggle" id="pm" aria-pressed="${state.pct}">Show percentiles</button>
    </span>
  </div>`;
}
// Draw the page again in place: same scroll position, focus back on the control used.
export function redraw(rerender, focusId) {
  const y = scrollY, sorts = sortsNow();
  return rerender().then(() => {
    restoreSorts(sorts);
    tidy(document.getElementById('app'));
    document.dispatchEvent(new Event('bsl-redraw'));
    scrollTo({ top: y, behavior: 'instant' });
    document.getElementById(focusId)?.focus({ preventScroll: true });
  });
}
export function bindToolbar(rerender) {
  const body = document.getElementById('body');
  body?.classList.toggle('pct-mode', state.pct);
  document.getElementById('pm')?.addEventListener('click', e => {
    state.pct = !state.pct; save();
    e.currentTarget.setAttribute('aria-pressed', state.pct);
    document.getElementById('body')?.classList.toggle('pct-mode', state.pct);
  });
  document.getElementById('nm')?.addEventListener('click', () => {
    state.neutral = !state.neutral; save();
    redraw(rerender, 'nm');
  });
}

// The Season / Last 5 / 10 / 15 switch on the team and player pages.
export const winSeg = () => `<div class="seg" role="group" aria-label="Games included">${WINDOWS.map(n => `<button type="button" id="w-${n}" data-w="${n}" aria-pressed="${state.win === n}">${n ? `Last ${n}` : 'Season'}</button>`).join('')}</div>`;
export const bindWin = rerender => document.querySelectorAll('[data-w]').forEach(b => b.addEventListener('click', () => {
  if (state.win === +b.dataset.w) return;
  state.win = +b.dataset.w; save();
  redraw(rerender, b.id);
}));

// Section links inside a page must not change the route hash.
export function bindJumps(root) {
  root.querySelectorAll('[data-j]').forEach(l => l.addEventListener('click', e => {
    e.preventDefault();
    document.getElementById(l.getAttribute('href').slice(1))?.scrollIntoView();
  }));
}

export function tabs(root) {
  root.querySelectorAll('[role=tablist]').forEach(list => {
    const btns = [...list.querySelectorAll('[role=tab]')];
    btns.forEach(b => b.addEventListener('click', () => {
      btns.forEach(x => {
        x.setAttribute('aria-selected', x === b);
        document.getElementById(x.getAttribute('aria-controls')).hidden = x !== b;
      });
    }));
  });
}

// Generic data table: columns [{label, fmt}], rows [{lead, cells:[{v,p}]}].
export function dataTable({ lead, columns, rows, cls = '' }) {
  return `<div class="scroll"><table class="pt ${cls}"><thead><tr><th class="lbl">${esc(lead)}</th>${columns.map(c => `<th>${esc(c.label)}</th>`).join('')}</tr></thead>
  <tbody>${rows.map(r => `<tr class="${r.cls || ''}"><td class="lbl ${r.indent ? 'ind' : ''}">${r.lead}</td>${r.cells.map((c, i) => `<td>${chip(c, columns[i].fmt)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
}

/* ---------- charts (SVG drawn at the element's width) ---------- */
const NS = 'http://www.w3.org/2000/svg';
const observers = new Set();
export function liveChart(el, draw) {
  const ro = new ResizeObserver(() => draw(el, el.clientWidth));
  ro.observe(el);
  observers.add(ro);
}
export function dropCharts() { observers.forEach(o => o.disconnect()); observers.clear(); }

export function drawWP(el, w, { pts, home, away, teams, marks, periods }) {
  const P = periods || { n: 4, len: 900, ot: 600 };
  const REG = P.n * P.len;
  const h = Math.max(162, Math.min(234, w * 0.42));
  const m = { l: 40, r: 10, t: 12, b: 24 };
  const xmax = Math.max(REG, pts[pts.length - 1][0], P.total || 0);
  const X = x => m.l + (x / xmax) * (w - m.l - m.r);
  const Y = y => m.t + (1 - y) * (h - m.t - m.b);
  const line = pts.map((p, i) => `${i ? 'L' : 'M'}${X(p[0]).toFixed(1)},${Y(p[1]).toFixed(1)}`).join('');
  const area = `${line}L${X(pts[pts.length - 1][0])},${Y(0.5)}L${X(pts[0][0])},${Y(0.5)}Z`;
  const hc = teams[home]?.color || '#2f7d32', ac = teams[away]?.color || '#5b2fbf';
  const qs = Array.from({ length: P.n }, (_, i) => (i + 1) * P.len);
  for (let t = REG + P.ot; t <= xmax + 1 && xmax > REG; t += P.ot) qs.push(t);
  if (xmax > REG && qs[qs.length - 1] < xmax) qs.push(xmax);
  const ql = P.label === 'P' ? ['P1', 'P2', 'P3', 'OT', '2OT', '3OT', '4OT', '5OT'] : ['Q1', 'Q2', 'Q3', 'Q4', 'OT', '2OT', '3OT', '4OT'];
  const at = x => { let best = pts[0]; for (const p of pts) if (p[0] <= x) best = p; return best[1]; };
  const id = 'c' + Math.random().toString(36).slice(2, 8);
  el.innerHTML = `<svg xmlns="${NS}" width="${w}" height="${h}" role="img" aria-label="Win probability through the game">
    <defs><clipPath id="${id}t"><rect x="0" y="0" width="${w}" height="${Y(0.5)}"/></clipPath><clipPath id="${id}b"><rect x="0" y="${Y(0.5)}" width="${w}" height="${h}"/></clipPath></defs>
    ${[0, 0.25, 0.5, 0.75, 1].map(y => `<line x1="${m.l}" x2="${w - m.r}" y1="${Y(y)}" y2="${Y(y)}" class="grid ${y === 0.5 ? 'mid' : ''}"/>`).join('')}
    ${qs.map((q, i) => `<line x1="${X(q)}" x2="${X(q)}" y1="${m.t}" y2="${h - m.b}" class="grid"/><text x="${X(q - (i < P.n ? P.len : Math.min(P.ot, q - (qs[i - 1] || 0))) / 2)}" y="${h - 6}" class="ax" text-anchor="middle">${ql[i]}</text>`).join('')}
    <path d="${area}" fill="${hc}" opacity=".35" clip-path="url(#${id}t)"/>
    <path d="${area}" fill="${ac}" opacity=".35" clip-path="url(#${id}b)"/>
    <path d="${line}" fill="none" class="wpl"/>
    <text x="${m.l - 6}" y="${Y(1) + 10}" class="ax" text-anchor="end">${esc(home)}</text>
    <text x="${m.l - 6}" y="${Y(0.5) + 4}" class="ax" text-anchor="end">50%</text>
    <text x="${m.l - 6}" y="${Y(0)}" class="ax" text-anchor="end">${esc(away)}</text>
    ${(marks || []).map((k, i) => k.x == null ? '' : `<g class="mk"><circle cx="${X(k.x)}" cy="${Y(at(k.x))}" r="9"/><text x="${X(k.x)}" y="${Y(at(k.x)) + 4}" text-anchor="middle">${i + 1}</text></g>`).join('')}
  </svg>`;
}

export function drawTrend(el, w, { games, color }) {
  const h = 198, m = { l: 40, r: 12, t: 14, b: 26 };
  const vals = games.flatMap(g => [g.off, g.def]).filter(v => v != null);
  const lo = Math.min(-0.3, ...vals), hi = Math.max(0.3, ...vals);
  const n = games.length;
  const X = i => m.l + (n === 1 ? 0.5 : i / (n - 1)) * (w - m.l - m.r);
  const Y = v => m.t + (hi - v) / (hi - lo) * (h - m.t - m.b);
  const path = k => games.map((g, i) => g[k] == null ? '' : `${i && games[i - 1][k] != null ? 'L' : 'M'}${X(i).toFixed(1)},${Y(g[k]).toFixed(1)}`).join('');
  const ticks = [-0.4, -0.2, 0, 0.2, 0.4].filter(t => t >= lo && t <= hi);
  el.innerHTML = `<svg xmlns="${NS}" width="${w}" height="${h}" role="img" aria-label="Offensive and defensive EPA per play by game">
    ${ticks.map(t => `<line x1="${m.l}" x2="${w - m.r}" y1="${Y(t)}" y2="${Y(t)}" class="grid ${t === 0 ? 'mid' : ''}"/><text x="${m.l - 6}" y="${Y(t) + 4}" class="ax" text-anchor="end">${fmt(t, 'epa')}</text>`).join('')}
    ${games.map((g, i) => (n <= 12 || i % 2 === 0) ? `<text x="${X(i)}" y="${h - 6}" class="ax" text-anchor="middle">${g.week}</text>` : '').join('')}
    <path d="${path('off')}" fill="none" stroke="${color}" stroke-width="2.5"/>
    <path d="${path('def')}" fill="none" stroke="var(--mute)" stroke-width="2" stroke-dasharray="5 4"/>
    ${games.map((g, i) => g.off == null ? '' : `<circle cx="${X(i)}" cy="${Y(g.off)}" r="3.5" fill="${color}"><title>Wk ${g.week} vs ${g.opp}: offense ${fmt(g.off, 'epa')}</title></circle>`).join('')}
    ${games.map((g, i) => g.def == null ? '' : `<circle cx="${X(i)}" cy="${Y(g.def)}" r="3" fill="var(--mute)"><title>Wk ${g.week} vs ${g.opp}: defense allowed ${fmt(g.def, 'epa')}</title></circle>`).join('')}
  </svg>`;
}

/* ---------- tap-to-explain popover ---------- */
let glossary = {};
export function setGlossary(g) { glossary = g || {}; }
const defOf = l => define(glossary, l);

let pop;
function closePop() { pop?.remove(); pop = null; }
function openPop(el) {
  closePop();
  const d = el.dataset;
  const label = d.l, f = d.f;
  const v = d.v === '' ? null : isNaN(+d.v) ? d.v : +d.v;
  const lines = [];
  if (d.p) lines.push(`<b>${ord(+d.p)} percentile</b>${d.n ? ` of ${(+d.n).toLocaleString()} ${esc(d.pool || '')}` : d.pool ? ' ' + esc(d.pool) : ''}`);
  if (d.r) lines.push(`Rank <b>#${d.r}</b> of ${esc(d.of || '')}`);
  if (d.m) lines.push(`Season median: ${esc(fmt(+d.m, f))}`);
  const def = defOf(label);
  pop = document.createElement('div');
  pop.className = 'pop';
  pop.setAttribute('role', 'dialog');
  pop.innerHTML = `<button class="x" aria-label="Close">×</button><h4>${esc(label)}</h4><p class="pvl">${esc(fmt(v, f))}</p>${lines.map(l => `<p>${l}</p>`).join('')}${def ? `<p class="def">${esc(def)}</p>` : ''}`;
  document.body.append(pop);
  const r = el.getBoundingClientRect();
  const w = Math.min(320, innerWidth - 24);
  pop.style.width = w + 'px';
  pop.style.left = Math.max(12, Math.min(innerWidth - w - 12, r.left + r.width / 2 - w / 2)) + 'px';
  const below = r.bottom + 8, h = pop.offsetHeight;
  pop.style.top = (below + h < innerHeight - 8 ? below : Math.max(8, r.top - h - 8)) + 'px';
  pop.querySelector('.x').onclick = closePop;
  pop.querySelector('.x').focus({ preventScroll: true });
}
document.addEventListener('click', e => {
  const c = e.target.closest('.pc[data-l]');
  if (c) { e.preventDefault(); openPop(c); return; }
  if (pop && !e.target.closest('.pop')) closePop();
});
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') closePop();
  if ((e.key === 'Enter' || e.key === ' ') && e.target.matches?.('.pc[data-l]')) { e.preventDefault(); openPop(e.target); }
});
addEventListener('scroll', () => closePop(), { passive: true });
addEventListener('hashchange', closePop);

/* ---------- sticky header height (for sticky section bars) ---------- */
const hdr = document.querySelector('header.top');
if (hdr) new ResizeObserver(() => document.documentElement.style.setProperty('--hh', hdr.offsetHeight + 'px')).observe(hdr);
// --vw: the viewport width without the scrollbar, so full-bleed bands line up with the page column.
const setVw = () => document.documentElement.style.setProperty('--vw', document.documentElement.clientWidth + 'px');
setVw(); addEventListener('resize', setVw);

/* ---------- loading skeleton ---------- */
export function skeleton(kind = 'page') {
  const card = n => `<div class="sk card">${'<div class="skl"></div>'.repeat(n)}</div>`;
  return `<div class="sk-hero"></div>${kind === 'board' ? '<div class="games">' + '<div class="sk game"><div class="skl"></div><div class="skl"></div></div>'.repeat(6) + '</div>' : card(6) + card(8)}`;
}

/* ---------- percentile fingerprint (radar) ---------- */
// series: [{name, color, values:[0-100 or null]}], axes: [labels]
// zones: {spokes: [i], label}: spokes to mark in red. Each run of neighbouring
// spokes becomes one polygon (never all of them) around the ground between the first two series there.
let zoneId = 0;
export function drawRadar(el, w, { axes, series, groups = [], zones = null }) {
  const h = Math.min(w, 380);
  const n = axes.length;
  const ang = i => -Math.PI / 2 + (i / n) * Math.PI * 2;
  const narrow = w < 380;
  const lines = a => narrow && a.includes(' ') ? [a.slice(0, a.indexOf(' ')), a.slice(a.indexOf(' ') + 1)] : [a];
  const halfW = a => Math.max(...lines(a).map(l => l.length)) * 3.35;
  const LH = 12;
  const maxSide = Math.max(...axes.map((a, i) => Math.abs(Math.cos(ang(i))) * halfW(a)));
  const cx = w / 2, cy = h / 2, R = Math.max(60, Math.min(w / 2 - 10 - 2 * maxSide, h / 2 - 34));
  const pt = (i, v) => [cx + Math.cos(ang(i)) * R * v / 100, cy + Math.sin(ang(i)) * R * v / 100];
  const ring = v => axes.map((_, i) => pt(i, v).map(x => x.toFixed(1)).join(',')).join(' ');
  const colorOf = i => groups.find(g => g.spokes.includes(i))?.color;
  // a wedge behind each group of spokes, from half a spoke before its first to half after its last
  const wedge = g => {
    const first = g.spokes[0], last = g.spokes[g.spokes.length - 1];
    const a0 = ang(first - 0.5), a1 = ang((last < first ? last + n : last) + 0.5);
    const p0 = [cx + Math.cos(a0) * R, cy + Math.sin(a0) * R], p1 = [cx + Math.cos(a1) * R, cy + Math.sin(a1) * R];
    return `<path d="M${cx},${cy}L${p0[0].toFixed(1)},${p0[1].toFixed(1)}A${R},${R} 0 0 1 ${p1[0].toFixed(1)},${p1[1].toFixed(1)}Z" fill="${g.color}" fill-opacity=".09"/>`;
  };
  const marked = new Set(zones?.spokes || []);
  // how far out a shape's straight edge is at a fractional spoke position
  const edgeR = (vals, t) => {
    const i = Math.floor(t), at = j => Math.max(0.5, vals[(j % n + n) % n] ?? 50), A = at(i), B = at(i + 1), st = 2 * Math.PI / n, th = (t - i) * st;
    return A * B * Math.sin(st) / (A * Math.sin(th) + B * Math.sin(st - th));
  };
  const zone = run => {
    const PAD = 7, MIN = 20, out = [], inn = [];
    for (let t = run[0] - 0.5; t <= run[1] + 0.501; t += 0.125) {
      const r = series.slice(0, 2).map(s => edgeR(s.values, t));
      let lo = Math.max(2, Math.min(...r) - PAD);
      // across a bridged spoke, no notch cut into the area
      const b = Math.floor(t), y = marked.has((b % n + n) % n) ? b + 1 : b;
      if (t > run[0] && t < run[1] && !marked.has((y % n + n) % n)) lo = Math.min(lo, Math.max(2, Math.max(...[y - 1, y + 1].map(i => Math.min(...series.slice(0, 2).map(s => edgeR(s.values, i))))) - PAD));
      const hi = Math.min(102, Math.max(Math.max(...r) + PAD, lo + MIN));
      out.push(pt(t, hi)); inn.push(pt(t, lo));
    }
    return [...out, ...inn.reverse()].map(p => p.map(x => x.toFixed(1)).join(',')).join(' ');
  };
  // two marked spokes of the same group with one between them make one area, if the same side leads on all three
  const area = new Set(marked), lead = i => Math.sign((series[0].values[i] ?? 50) - (series[1].values[i] ?? 50));
  for (const { spokes: [x, y, z] } of groups) if (marked.has(x) && marked.has(z) && lead(x) === lead(y) && lead(y) === lead(z)) area.add(y);
  const runs = [];
  for (const i of area) if (!area.has((i - 1 + n) % n)) { let j = i; while (area.has((j + 1) % n)) j++; runs.push([i, j]); }
  const hid = 'dz' + (runs.length ? ++zoneId : 0);
  const zoneSVG = runs.length ? `<defs><pattern id="${hid}" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="6" class="dzh"/></pattern></defs>
    ${runs.map(r => { const p = zone(r); return `<g class="dz"><polygon points="${p}" class="dzo"/><polygon points="${p}" class="dzf"/><polygon points="${p}" class="dzs" fill="url(#${hid})"/></g>`; }).join('')}` : '';
  el.innerHTML = `<svg xmlns="${NS}" width="${w}" height="${h}" role="img" aria-label="Percentile fingerprint${runs.length ? `. ${esc(zones.label)}: ${esc([...marked].map(i => axes[i]).join(', '))}` : ''}">
    ${groups.map(wedge).join('')}
    ${[25, 50, 75, 100].map(v => `<polygon points="${ring(v)}" class="grid ${v === 50 ? 'mid' : ''}" fill="none"/>`).join('')}
    ${axes.map((a, i) => { const [x, y] = pt(i, 100); const L = lines(a);
      const c = Math.cos(ang(i)), sn = Math.sin(ang(i));
      const d = R + 8 + Math.abs(c) * halfW(a) + Math.abs(sn) * (L.length * LH) / 2;
      const lx = cx + c * d, ly = cy + sn * d - (L.length - 1) * LH / 2 + 4;
      const col = marked.has(i) ? ' style="fill:var(--dz);font-weight:800"' : colorOf(i) ? ` style="fill:${colorOf(i)};font-weight:600"` : '';
      return `<line x1="${cx}" y1="${cy}" x2="${x}" y2="${y}" class="grid"/><text x="${lx.toFixed(1)}" y="${ly.toFixed(1)}" class="ax" text-anchor="middle"${col}>${L.map((l, k) => `<tspan x="${lx.toFixed(1)}" dy="${k ? LH : 0}">${esc(l)}</tspan>`).join('')}</text>`; }).join('')}
    ${series.map(s => `<polygon points="${s.values.map((v, i) => pt(i, v ?? 50).map(x => x.toFixed(1)).join(',')).join(' ')}" fill="${s.color}" fill-opacity="${s.dash ? '.1' : '.2'}" stroke="${s.color}" stroke-width="2.5" stroke-linejoin="round"${s.dash ? ' stroke-dasharray="7 4"' : ''}/>`).join('')}
    ${zoneSVG}
    ${series.map(s => s.values.map((v, i) => { const [x, y] = pt(i, v ?? 50); return `<${s.dash ? 'rect' : 'circle'} ${s.dash ? `x="${x - 3.5}" y="${y - 3.5}" width="7" height="7"` : `cx="${x}" cy="${y}" r="3.5"`} fill="${s.color}"><title>${esc(s.name)} ${esc(s.labels?.[i] ?? axes[i])}: ${v == null ? 'n/a' : ord(Math.round(v)) + ' percentile'}</title></${s.dash ? 'rect' : 'circle'}>`; }).join('')).join('')}
  </svg>`;
}

export const fpLegend = S => S.fpGroups ? `<p class="fpl">${S.fpGroups.map(g => `<span><i style="background:${g.color}"></i><b>${esc(g.name)}</b> ${esc(g.where)}</span>`).join('')}</p>
  <p class="note">${esc(S.fpGuide)}</p>` : '';

/* ---------- write-ups: a paragraph with its supporting numbers under it ----------
   x is {text, stats} from the pipeline (or a bare string in older data).
   Each stat is {l: label, v, f: format, p: percentile, r: rank, t: team}, or
   {l, f, c: [{t, v, p}, ...]} when it compares both teams. */
export function statChips(stats, T, pool) {
  if (!stats?.length) return '';
  const cell = (c, x) => chip(c, x.f, { label: x.l, pool: pool || 'all teams this season' });
  return `<ul class="sc" aria-label="Supporting stats">${stats.filter(Boolean).map(x => `<li><span class="scl">${x.t ? badge(x.t, T, 'sm') + ' ' : ''}${esc(x.l)}</span>${x.c
    ? x.c.map(c => `<span class="scp">${badge(c.t, T, 'sm')}${cell(c, x)}</span>`).join('') : cell(x, x)}${x.r ? `<span class="rank">#${x.r}</span>` : ''}</li>`).join('')}</ul>`;
}
export function writeup(x, T, pool, lead = '') {
  if (!x) return '';
  const o = typeof x === 'string' ? { text: x } : x;
  return `<p class="lede${o.stats?.length ? ' ws' : ''}">${lead}${esc(o.text)}</p>${statChips(o.stats, T, pool)}`;
}
// steady wording: the same key always picks the same option
export const picker = key => { let h = 2166136261; for (const c of String(key)) h = Math.imul(h ^ c.charCodeAt(0), 16777619) >>> 0;
  return opts => { h = (Math.imul(h, 1103515245) + 12345) >>> 0; return opts[(h >>> 12) % opts.length]; }; };

/* ---------- season story: margin bars + EPA lines ---------- */
export function drawSeason(el, w, { games, color, rate, label = g => 'Wk ' + g.week, axis = g => g.week }) {
  const RT = rate || { lo: -0.3, hi: 0.3, ticks: [-0.2, 0, 0.2], fmt: 'epa', mid: 0 };
  const h = 252, m = { l: 40, r: 12, t: 12, b: 26 };
  const bandH = 81;
  const n = games.length;
  const X = i => m.l + (n === 1 ? 0.5 : (i + 0.5) / n) * (w - m.l - m.r);
  const bw = Math.max(6, Math.min(26, (w - m.l - m.r) / n * 0.6));
  const maxM = Math.max(14, ...games.map(g => Math.abs((g.us ?? 0) - (g.them ?? 0))));
  const mid = m.t + bandH / 2;
  const vals = games.flatMap(g => [g.off, g.def]).filter(v => v != null);
  const lo = Math.min(RT.lo, ...vals), hi = Math.max(RT.hi, ...vals);
  const top = m.t + bandH + 16;
  const Y = v => top + (hi - v) / (hi - lo) * (h - top - m.b);
  const path = k => games.map((g, i) => g[k] == null ? '' : `${i && games[i - 1][k] != null ? 'L' : 'M'}${X(i).toFixed(1)},${Y(g[k]).toFixed(1)}`).join('');
  el.innerHTML = `<svg xmlns="${NS}" width="${w}" height="${h}" role="img" aria-label="Season results and EPA per play by game">
    <line x1="${m.l}" x2="${w - m.r}" y1="${mid}" y2="${mid}" class="grid mid"/>
    <text x="${m.l - 6}" y="${m.t + 10}" class="ax" text-anchor="end">Won</text><text x="${m.l - 6}" y="${m.t + bandH}" class="ax" text-anchor="end">Lost</text>
    ${games.map((g, i) => { if (g.us == null) return ''; const d = g.us - g.them; const bh = Math.max(3, Math.abs(d) / maxM * (bandH / 2 - 4));
      return `<rect x="${X(i) - bw / 2}" y="${d >= 0 ? mid - bh : mid}" width="${bw}" height="${bh}" rx="2" class="${d > 0 ? 'win' : d < 0 ? 'loss' : ''}"><title>${label(g)} ${g.home ? 'vs' : '@'} ${g.opp}: ${d > 0 ? 'W' : d < 0 ? 'L' : 'T'} ${g.us}–${g.them}</title></rect>`; }).join('')}
    ${RT.ticks.filter(t => t >= lo && t <= hi).map(t => `<line x1="${m.l}" x2="${w - m.r}" y1="${Y(t)}" y2="${Y(t)}" class="grid ${t === RT.mid ? 'mid' : ''}"/><text x="${m.l - 6}" y="${Y(t) + 4}" class="ax" text-anchor="end">${fmt(t, RT.fmt)}</text>`).join('')}
    <path d="${path('off')}" fill="none" stroke="${color}" stroke-width="2.5"/>
    <path d="${path('def')}" fill="none" stroke="var(--mute)" stroke-width="2" stroke-dasharray="5 4"/>
    ${games.map((g, i) => g.off == null ? '' : `<circle cx="${X(i)}" cy="${Y(g.off)}" r="3.5" fill="${color}"><title>${label(g)}: offense ${fmt(g.off, RT.fmt)}</title></circle>`).join('')}
    ${games.map((g, i) => (n <= 12 || i % Math.ceil(n / 12) === 0) ? `<text x="${X(i)}" y="${h - 6}" class="ax" text-anchor="middle">${axis(g, i)}</text>` : '').join('')}
  </svg>`;
}

/* ---------- small helpers ---------- */
export const meta = (label, pool, extra = {}) => ({ label, pool, ...extra });

/* ---------- sortable tables ----------
   Every player/team table (table.pt) sorts by tapping a column header:
   high to low, then low to high, then back to the original order. Total
   rows (.tot) stay at the bottom; group split lines show only in the
   original order. */
const cellKey = td => {
  if (!td) return null;
  const t = (td.querySelector('.v') || td).textContent.trim();
  if (!t || t === '–' || t === '-') return null;
  const n = parseFloat(t.replace(/^−/, '-').replace(/[+%,]/g, ''));
  return /^[-−+]?\.?\d/.test(t) && !Number.isNaN(n) ? n : t.toLowerCase();
};
// Which column each table is sorted by, to carry a sort over when a page redraws
// in place. Tables are matched by the section they sit in and their place in it.
const sortables = () => {
  const seen = {};
  return [...document.querySelectorAll('#app table.pt:not(.bd):not(.sthc)')].map(table => {
    const k = table.closest('section')?.id || '';
    seen[k] = (seen[k] || 0) + 1;
    return { key: `${k}:${seen[k]}`, table };
  });
};
function sortsNow() {
  return sortables().flatMap(({ key, table }) => {
    const th = table.querySelector('thead th[aria-sort]');
    return th ? [{ key, label: th.textContent, dir: th.getAttribute('aria-sort') }] : [];
  });
}
function restoreSorts(sorts) {
  if (!sorts.length) return;
  const now = sortables();
  for (const s of sorts) {
    const th = [...(now.find(x => x.key === s.key)?.table.querySelectorAll('thead th') || [])].find(h => h.textContent === s.label);
    for (let i = 0; th && i < 2 && th.getAttribute('aria-sort') !== s.dir; i++) th.click();
  }
}
export function enableSorting(root = document) {
  root.addEventListener('keydown', e => {
    if ((e.key === 'Enter' || e.key === ' ') && e.target.matches?.('table.pt:not(.bd) > thead th')) { e.preventDefault(); e.target.click(); }
  });
  root.addEventListener('click', e => {
    const th = e.target.closest('table.pt:not(.bd) > thead th');
    if (!th || e.target.closest('a,button')) return;
    const table = th.closest('table');
    const tb = table.tBodies[0];
    if (!tb) return;
    const col = [...th.parentNode.children].indexOf(th);
    const rows = [...tb.rows];
    rows.forEach((r, i) => { if (r.dataset.i == null) { r.dataset.i = i; r.dataset.split = r.classList.contains('split') ? 1 : ''; } });
    const state = th.getAttribute('aria-sort');
    const next = state === 'descending' ? 'ascending' : state === 'ascending' ? 'none' : 'descending';
    table.querySelectorAll('thead th[aria-sort]').forEach(h => h.removeAttribute('aria-sort'));
    const body = rows.filter(r => !r.classList.contains('tot'));
    const tot = rows.filter(r => r.classList.contains('tot'));
    let order;
    if (next === 'none') order = body.sort((a, b) => a.dataset.i - b.dataset.i);
    else {
      th.setAttribute('aria-sort', next);
      const dir = next === 'descending' ? -1 : 1;
      const keyed = body.map(r => [r, cellKey(r.cells[col])]);
      const text = keyed.some(([, k]) => typeof k === 'string');
      order = keyed.sort(([ra, a], [rb, b]) => {
        if (a === null && b === null) return ra.dataset.i - rb.dataset.i;
        if (a === null) return 1;
        if (b === null) return -1;
        const c = text ? String(a).localeCompare(String(b), undefined, { numeric: true }) * (col === 0 ? -1 : 1) : a - b;
        return c * dir || ra.dataset.i - rb.dataset.i;
      }).map(([r]) => r);
    }
    order.forEach(r => r.classList.toggle('split', next === 'none' && r.dataset.split === '1'));
    tb.append(...order, ...tot);
  });
}

/* ---------- fingerprint matchups: one team's offense over the other's defense ----------
   fps: {team: {offense:{axes, values:[[..]]}, defense:{...}}} (season profiles).
   Each spoke pairs an offensive stat with the defense's answer to it, and
   further out is better for both units, so wherever one shape reaches past
   the other, that unit has the edge. */
export function fpMatchupHTML(a, h, T, prefix, notes = []) {
  const nm = t => T[t]?.name || t;
  const key = (t, dash, label) => `<span class="mk"><svg width="22" height="10" aria-hidden="true"><line x1="1" y1="5" x2="21" y2="5" stroke="${esc(T[t]?.color || '#666')}" stroke-width="3"${dash ? ' stroke-dasharray="5 3"' : ''}/></svg>${esc(nm(t))} ${label}</span>`;
  return `<div class="fp2">${[[a, h], [h, a]].map(([o, d], k) => `<div><h3 class="sh">${esc(nm(o))} offense vs ${esc(nm(d))} defense</h3>
    <p class="mkeys">${key(o, false, 'offense')}${key(d, true, 'defense')}</p><div class="chart" id="${prefix}${k}"></div>${notes[k] ? `<p class="dzn">${notes[k].includes('dzt') ? '<i aria-hidden="true"></i>' : ''}<span>${notes[k]}</span></p>` : ''}</div>`).join('')}</div>`;
}
export function fpMatchupDraw(a, h, T, fps, groups, prefix, marks = [], label = '') {
  const col = t => T[t]?.color || '#666';
  [[a, h], [h, a]].forEach(([o, d], k) => {
    const O = fps[o]?.offense, D = fps[d]?.defense;
    if (!O || !D) return;
    liveChart(document.getElementById(prefix + k), (el, w) => drawRadar(el, w, {
      axes: O.axes, groups, zones: { spokes: marks.filter(m => m.k === k).map(m => m.i), label },
      series: [{ name: `${T[d]?.name || d} defense`, color: col(d), values: D.values[0], labels: D.axes, dash: true },
               { name: `${T[o]?.name || o} offense`, color: col(o), values: O.values[0] }],
    }));
  });
}

/* What the red areas say, one line per chart. marks come from deciders.js,
   teams is [away, home], and the spoke names are the ones printed on the chart. */
const listed = xs => xs.length < 2 ? xs.join('') : xs.slice(0, -1).join(', ') + ' and ' + xs[xs.length - 1];
// the two biggest, for the folded card's summary line
export const deciderSummary = (marks, axes, after) => marks.length ? `<span class="ci"><span class="dzt">${after ? 'Decided by' : 'Could decide it'}:</span> <b>${listed([...new Set(marks.map(m => esc(axes[m.i])))].slice(0, 2))}</b></span>` : '';
export function deciderNotes(marks, teams, T, axes, { after = false, unit = 'points' } = {}) {
  const nm = t => esc(T[t]?.name || t);
  return [0, 1].map(k => {
    const mine = marks.filter(m => m.k === k), ax = xs => `<b>${listed(xs.map(m => esc(axes[m.i])))}</b>`;
    if (!mine.length) return after ? 'Nothing here was needed to explain the result.' : 'Nothing here stands out as a likely decider.';
    const who = s => `the ${nm(teams[s])} ${s === k ? 'offense' : 'defense'}`;
    if (after) {
      const v = mine.reduce((x, m) => x + m.pts, 0);
      return `<b class="dzt">Decided it:</b> ${ax(mine)}. ${who(mine[0].team).replace('the', 'The')} won ${mine.length > 1 ? 'these' : 'this'}, worth about ${unit === 'goals' ? v.toFixed(1) + ' goals' : v < 1.5 ? 'a point' : Math.round(v) + ' ' + unit}.`;
    }
    const parts = [k, 1 - k].map(s => mine.filter(m => !m.clash && m.team === s)).filter(x => x.length)
      .map(x => `${ax(x)} ${x.length > 1 ? 'lean' : 'leans'} toward ${who(x[0].team)}`);
    const cl = mine.filter(m => m.clash);
    if (cl.length) parts.push(`${ax(cl)} ${cl.length > 1 ? 'are' : 'is'} strength against strength`);
    return `<b class="dzt">Could decide it:</b> ${parts.join('; ')}.`;
  });
}

/* ---------- freshness ----------
   The daily rebuild runs at about 8:25 AM Eastern. If it is past 9:45 AM
   Eastern and the data is older than this morning's run, say so. */
const ET = d => new Intl.DateTimeFormat('en-CA', { timeZone: 'America/New_York', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).format(d).replace(',', '');
export function staleBanner(iso) {
  if (!iso) return '';
  const upd = new Date(iso.length <= 17 ? iso.replace('Z', ':00Z') : iso);
  const now = new Date();
  const [nd, nt] = ET(now).split(' ');
  let due = `${nd} 08:00`;
  if (nt < '09:45') { const y = new Date(now - 864e5); due = `${ET(y).split(' ')[0]} 08:00`; }
  if (ET(upd) >= due) return '';
  return `<p class="stale" role="status"><b>Heads up:</b> this morning’s update hasn’t run yet, so last night’s late games may be missing. Showing data from ${esc(upd.toLocaleString(undefined, { weekday: 'short', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }))}.</p>`;
}

/* ---------- sticky table headers ----------
   A table inside a horizontal scroller can't use position:sticky for its
   header (the scroller traps it), so each long table gets a sticky copy of
   its header row laid exactly over the real one. It follows the table's
   sideways scroll and passes clicks (sorting) through to the real header. */
export function stickyHeads(root) {
  root.querySelectorAll('.card > .scroll').forEach(sc => {
    const table = sc.querySelector(':scope > table.pt');
    if (!table || !table.tHead || sc.previousElementSibling?.classList.contains('sth') || table.tBodies[0]?.rows.length < 8) return;
    const wrap = document.createElement('div');
    wrap.className = 'sth';
    wrap.setAttribute('aria-hidden', 'true');
    const ct = document.createElement('table');
    ct.className = table.className + ' sthc';
    wrap.append(ct);
    sc.before(wrap);
    const sync = () => {
      ct.innerHTML = '';
      const head = table.tHead.cloneNode(true);
      head.querySelectorAll('[tabindex]').forEach(th => th.removeAttribute('tabindex'));
      ct.append(head);
      const src = table.tHead.rows[0].cells, dst = head.rows[0].cells;
      ct.style.width = table.offsetWidth + 'px';
      [...src].forEach((th, i) => { const w = th.getBoundingClientRect().width + 'px'; Object.assign(dst[i].style, { width: w, minWidth: w, maxWidth: w }); });
      wrap.style.height = table.tHead.offsetHeight + 'px';
      wrap.style.marginBottom = -table.tHead.offsetHeight + 'px';
      wrap.scrollLeft = sc.scrollLeft;
    };
    sync();
    new ResizeObserver(sync).observe(table);
    new MutationObserver(sync).observe(table.tHead, { subtree: true, attributes: true, attributeFilter: ['aria-sort'] });
    sc.addEventListener('scroll', () => { wrap.scrollLeft = sc.scrollLeft; }, { passive: true });
    wrap.addEventListener('click', e => {
      const th = e.target.closest('th');
      if (!th) return;
      e.stopPropagation();
      table.tHead.rows[0].cells[th.cellIndex]?.dispatchEvent(new MouseEvent('click', { bubbles: true }));
    });
  });
}

/* ---------- tidy: run after every page renders ----------
   Long explanatory notes fold behind "How to read this". */
export function tidy(root, view) {
  root.querySelectorAll('table.pt:not(.bd):not(.sthc) > thead th').forEach(th => { th.tabIndex = 0; });
  root.querySelectorAll('.card > p.note, #body > p.note').forEach(n => {
    if (n.closest('details') || n.textContent.length < 170 || n.classList.contains('warn')) return;
    const d = document.createElement('details');
    d.className = 'howto';
    d.innerHTML = '<summary><span aria-hidden="true">ⓘ</span> How to read this</summary>';
    n.replaceWith(d);
    d.append(n);
  });
  stickyHeads(root);
  collapsibles(root, view);
  const st = document.querySelector('.jump.sticky');
  document.documentElement.style.setProperty('--jh', st ? st.offsetHeight + 'px' : '0px');
  scrollSpy(st);
}

/* ---------- breadcrumbs: [[label, href], ..., [label]] ---------- */
export const crumbs = list => `<nav class="crumbs" aria-label="Breadcrumb">${list.map(([l, href], i) =>
  href && i < list.length - 1 ? `<a href="${href}">${esc(l)}</a>` : `<span aria-current="page">${esc(l)}</span>`).join('<span class="sep" aria-hidden="true">›</span>')}</nav>`;

/* ---------- sticky section menu: highlight the section on screen ---------- */
let spy;
function scrollSpy(nav) {
  spy?.disconnect(); spy = null;
  if (!nav) return;
  const links = [...nav.querySelectorAll('a[href^="#"]')];
  const secs = links.map(a => document.getElementById(a.getAttribute('href').slice(1))).filter(Boolean);
  if (!secs.length) return;
  const vis = new Set();
  const mark = () => {
    const top = secs.find(s => vis.has(s));
    links.forEach(a => {
      const on = top && a.getAttribute('href') === '#' + top.id;
      a.classList.toggle('on', !!on);
      if (on && (a.offsetLeft < nav.scrollLeft || a.offsetLeft + a.offsetWidth > nav.scrollLeft + nav.clientWidth))
        nav.scrollTo({ left: a.offsetLeft - nav.clientWidth / 3, behavior: 'smooth' });
    });
  };
  const off = (parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--hh')) || 90) + nav.offsetHeight + 8;
  spy = new IntersectionObserver(es => { es.forEach(e => e.isIntersecting ? vis.add(e.target) : vis.delete(e.target)); mark(); },
    { rootMargin: `-${off}px 0px -55% 0px` });
  secs.forEach(s => spy.observe(s));
}

/* ---------- swipe the scoreboard left/right to change week or day ---------- */
let sx = null;
document.addEventListener('touchstart', e => {
  const t = e.touches[0];
  sx = e.touches.length === 1 && !e.target.closest('.scroll,.weeks,.wlg,.tgrid,.jump,input,select,.srch') && document.querySelector('#app .weeks [aria-current]') ? { x: t.clientX, y: t.clientY, at: Date.now() } : null;
}, { passive: true });
document.addEventListener('touchend', e => {
  if (!sx) return;
  const t = e.changedTouches[0], dx = t.clientX - sx.x, dy = t.clientY - sx.y;
  const quick = Date.now() - sx.at < 600;
  sx = null;
  if (!quick || Math.abs(dx) < 70 || Math.abs(dx) < 2 * Math.abs(dy)) return;
  const curr = document.querySelector('#app .weeks [aria-current]');
  const to = dx < 0 ? curr?.nextElementSibling : curr?.previousElementSibling;
  if (to?.href) {
    const app = document.getElementById('app'), c = dx < 0 ? 'sw-l' : 'sw-r';
    app.classList.add(c); setTimeout(() => app.classList.remove(c), 800);
    location.hash = to.getAttribute('href');
  }
}, { passive: true });

/* ---------- recent form strip in the game header: record and a rate over the last 5/10/15 ---------- */
export function formStrip(F, teams, T, S, title) {
  const C = S.form;
  if (!C || !F || !teams.every(t => F[t])) return '';
  const spans = Object.keys(F[teams[0]]);
  const rec = r => [r.w, r.l].concat(r.otl != null ? [r.otl] : []).join('-');
  const val = r => {
    if (r.v == null) return '<span class="fv">–</span>';
    const t = Math.max(-1, Math.min(1, (r.v - C.mid) / C.span));
    return `<span class="fv ${t >= 0 ? 'hi' : 'lo'}" style="--t:${Math.abs(t).toFixed(2)}">${esc(fmt(r.v, C.fmt))}</span>`;
  };
  return `<div class="fstrip" role="table" aria-label="${esc(title)}">
    <div class="fh" role="row"><span role="columnheader">${esc(title)}</span>${spans.map(n => `<span role="columnheader">Last ${n}</span>`).join('')}</div>
    ${teams.map(t => `<div role="row"><span class="ft" role="rowheader">${badge(t, T, 'sm')}<b>${esc(t)}</b></span>${spans.map(n => {
      const r = F[t][n];
      return `<span role="cell">${r ? `<span class="fr">${rec(r)}${r.n < +n ? `<small> (${r.n})</small>` : ''}</span>${val(r)}` : '–'}</span>`;
    }).join('')}</div>`).join('')}
    <p class="fnote">Record${S.id === 'nhl' ? ' (W-L-OT)' : ''} and ${esc(C.label)}, ${esc(C.about)}.</p>
  </div>`;
}

/* ---------- each team's season numbers and league ranks, near the top of a game ----------
   R: {team: [value, rank, ...]}, a pair for each of S.gameRanks.rows */
export function rankStrip(R, teams, T, S, when) {
  const C = S.gameRanks;
  if (!C || !R || !teams.some(t => R[t])) return '';
  const n = Object.keys(R).length;
  const side = (t, i) => { const x = R[t];
    return `<span class="dv">${badge(t, T, 'sm')}${x ? `<span><b>${esc(fmt(x[2 * i], C.fmt))}</b><small>${ord(x[2 * i + 1])} of ${n}</small></span>` : '<b>–</b>'}</span>`; };
  return `<div class="dstrip" role="group" aria-label="${esc(C.rows.map(r => r.label).join(' and '))}, ${esc(when)}">${C.rows.map((r, i) =>
    `<div>${side(teams[0], i)}<span class="dl"><b>${esc(r.label)}</b><small>${esc([r.about, i ? '' : when].filter(Boolean).join(', '))}</small></span>${side(teams[1], i)}</div>`).join('')}</div>`;
}

/* ---------- record, points and today's playoff seed under a team in a game header ---------- */
export function standLine(t, T, at) {
  const s = at ? at[t] : T?.[t]?.st;
  if (!s) return '';
  const rec = [s.w, s.l].concat(s.otl != null ? [s.otl] : []).join('-') + (s.pts != null ? ` · ${s.pts} pts` : '');
  const n = s.rank, o = n + (n % 100 >= 11 && n % 100 <= 13 ? 'th' : ['th', 'st', 'nd', 'rd'][n % 10] || 'th');
  return `<span class="srec">${esc(rec)}</span><span class="seed ${s.in ? 'in' : 'out'}" title="Where they would be seeded if the playoffs started today"><b>${o} in ${esc(s.conf)}</b><span>${esc(s.spot)}</span></span>`;
}
