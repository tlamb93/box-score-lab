import { esc, fmt } from '../format.js';
import { get, teamLogs, seasonLine, badge, H, liveChart, teamName, seasonName, drawRadar } from '../ui.js';

// Which number is better, matching the direction each stat has in the pipeline
// (PASSING, RUSHING, RECEIVING, BOX, SKATER_BOX, GOALIE_BOX): lower is better, or neither is.
const LOWER = new Set(['INT', 'Sacks', 'Sack Yds', 'FUM', 'Pressure %', 'TOV', 'TOV%', 'DRtg', 'GV', 'PIM', 'GA', 'xG% Off-Ice']);
const NEUTRAL = new Set(['Comp/Att', 'Rushes', 'Time to Throw', 'Targets', 'Rec', 'MIN', 'FGA', '3PA', 'USG%', 'TOI', 'HIT', 'SA', 'xGA']);

export async function compare(ctx, season, a, b) {
  const { sport, app, S } = ctx;
  const [idx, pl] = await Promise.all([get(`data/${sport}/${season}/index.json`), get(`data/${sport}/${season}/players.json`)]);
  const T = idx.teams;
  const label = pid => { const p = pl.players[pid]; return p ? `${p.name} (${p.teams[p.teams.length - 1]}${p.pos ? ', ' + p.pos : ''})` : ''; };
  const byLabel = new Map(Object.keys(pl.players).map(pid => [label(pid), pid]));
  const ids = [a, b].filter(x => x && pl.players[x]);
  const data = {};
  for (const pid of ids) {
    const logs = await Promise.all(pl.players[pid].teams.map(t => teamLogs(sport, season, t, pl)));
    data[pid] = logs.map(l => l[pid]).filter(Boolean);
  }
  document.title = `Compare players ${seasonName(S, season)} · Box Score Lab`;

  const season_ = (pid, k) => seasonLine(data[pid].map(x => x[k]));
  const games = (pid, k) => data[pid].flatMap(x => x[k]?.games || []);
  const cats = S.playerSections.map(x => x.key).filter(k => ids.length === 2 && ids.every(pid => season_(pid, k)));
  const color = pid => T[pl.players[pid].teams.at(-1)]?.color || '#555';
  const colors = ids.length === 2 && color(ids[0]) === color(ids[1]) ? [color(ids[0]), 'var(--mute)'] : ids.map(color);

  const table = k => {
    const cols = pl.season_columns?.[k] || pl.columns[k];
    const sa = season_(ids[0], k), sb = season_(ids[1], k);
    return `<section class="card"><h2>${esc(k === 'box' ? 'Per-game averages' : k[0].toUpperCase() + k.slice(1))}</h2>
      <table class="cmp vs2"><thead><tr><th class="lbl"></th>${ids.map(pid => `<th>${esc(pl.players[pid].name.split(' ').slice(-1)[0])}</th>`).join('')}</tr></thead><tbody>
      ${cols.map((c, i) => {
        const x = sa[i]?.v, y = sb[i]?.v;
        let w = -1;
        if (!NEUTRAL.has(c.label) && typeof x === 'number' && typeof y === 'number' && x !== y) w = (LOWER.has(c.label) ? x < y : x > y) ? 0 : 1;
        return `<tr><td class="lbl">${esc(c.label)}</td>${[x, y].map((v, j) => `<td class="${w === j ? 'win' : ''}">${esc(fmt(v, c.fmt))}</td>`).join('')}</tr>`;
      }).join('')}</tbody></table></section>`;
  };

  // EPA per game: passing EPA for passers, otherwise rushing + receiving EPA
  const gsGames = pid => {
    const secs = [].concat(S.compare.sec || 'box');
    const sec = secs.find(k => games(pid, k).length) || secs[0];
    const i = pl.columns[sec].findIndex(c => c.label === (S.compare.col || 'GameSc'));
    const out = {};
    games(pid, sec).sort((x, y) => String(x.date).localeCompare(String(y.date))).forEach((g, n) => { out[n + 1] = g.cells[i].v; });
    return out;
  };
  const epaGames = pid => {
    const col = k => pl.columns[k].findIndex(c => c.label === 'EPA');
    const out = {};
    const pass = games(pid, 'passing');
    if (pass.length) pass.forEach(g => { out[g.week] = (out[g.week] || 0) + (g.cells[col('passing')].v || 0); });
    else for (const k of ['rushing', 'receiving']) games(pid, k).forEach(g => { out[g.week] = (out[g.week] || 0) + (g.cells[col(k)].v || 0); });
    return out;
  };

  const profs = ids.map(pid => data[pid].map(x => x.profile).find(Boolean)).filter(Boolean);
  const opts = [...byLabel.keys()].sort().map(l => `<option value="${esc(l)}"></option>`).join('');
  app.innerHTML = `
  <section class="hero"><h1>Compare Players</h1><p>${esc(seasonName(S, season))} ${S.id === 'nba' ? 'per-game averages' : 'season totals'} side by side, and ${esc(S.compare.col || S.compare.label)} game by game.</p>
    <div class="pick">
      <label>Player 1<input id="pa" list="plist" value="${esc(label(a))}" placeholder="Type a name" autocomplete="off"></label>
      <label>Player 2<input id="pb" list="plist" value="${esc(label(b))}" placeholder="Type a name" autocomplete="off"></label>
      <datalist id="plist">${opts}</datalist>
    </div><p class="pickmsg" id="pmsg" role="status"></p></section>
  ${ids.length === 2 ? `
  <section class="card"><div class="two">${ids.map((pid, k) => `<a class="who big" href="${H.player(sport, season, pid)}">${badge(pl.players[pid].teams.at(-1), T, 'lg')}<span><b>${esc(pl.players[pid].name)}</b><br><span class="dim">${esc([pl.players[pid].pos, pl.players[pid].teams.map(t => teamName(t, T)).join(' → ')].filter(Boolean).join(' · '))}</span></span><span class="key" style="background:${colors[k]};width:28px;height:5px"></span></a>`).join('')}</div></section>
  <section class="card"><h2>${esc(S.compare.title)}</h2><div class="csum" id="cmpsum"></div><div class="chart" id="cmpc"></div><p class="note">${esc(S.compare.note)}${S.daily ? ' Bold rows in the tables below mark the better number.' : ''}</p></section>
  ${profs.length === 2 ? `<section class="card"><h2>Skill Wheel</h2>
    <div class="csum">${ids.map((pid, k) => { const mine = profs[k].wheel, other = profs[1 - k].wheel;
      const n = mine.filter((x, i) => x.p != null && other[i]?.p != null && x.p > other[i].p).length;
      return `<span class="ci"><b>${esc(pl.players[pid].name)}</b> <span class="dim">ahead on</span> <b>${n} of ${mine.length}</b> <span class="dim">skills</span></span>`; }).join('')}</div>
    <div class="chart" id="cmpw"></div>
    <p class="fpl">${ids.map((pid, k) => `<span><i style="background:${colors[k]}"></i><b>${esc(pl.players[pid].name)}</b></span>`).join('')}</p>
    <p class="note">Each spoke is the player's season percentile for that skill among qualified players (see each player's page for what goes into it). Further out is better.</p></section>` : ''}
  ${cats.length ? cats.map(table).join('') : '<p class="note">These two players have no stat category in common.</p>'}` : '<p class="note" style="margin-top:20px">Pick two players to compare.</p>'}`;

  // what was typed: a label from the list, or a name (or part of one) that fits one player
  const plain = s => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();
  const find = v => {
    if (byLabel.has(v)) return { pid: byLabel.get(v) };
    const q = plain(v);
    if (!q) return {};
    const all = [...byLabel], exact = all.filter(([, pid]) => plain(pl.players[pid].name) === q);
    const hit = exact.length ? exact : all.filter(([l]) => plain(l).includes(q));
    return hit.length === 1 ? { pid: hit[0][1] } : hit.length ? { many: hit.map(x => x[0]) } : {};
  };
  const go = () => {
    const va = document.getElementById('pa').value, vb = document.getElementById('pb').value;
    const fa = find(va), fb = find(vb);
    const bad = [[va, fa], [vb, fb]].filter(([v, f]) => v.trim() && !f.pid);
    document.getElementById('pmsg').innerHTML = bad.map(([v, f]) => f.many ? `More than one player matches “${esc(v)}”. Pick one from the list: ${esc(f.many.slice(0, 4).join(', '))}${f.many.length > 4 ? '…' : ''}`
      : `No ${esc(S.name)} player named “${esc(v)}” in ${esc(seasonName(S, season))}.`).join('<br>');
    if (bad.length) return;
    const pa = fa.pid || a, pb = fb.pid || b;
    if (pa) location.hash = H.compare(sport, season, pa, pb).slice(1);
  };
  document.getElementById('pa').addEventListener('change', go);
  document.getElementById('pb').addEventListener('change', go);

  if (ids.length === 2) {
    const nba = S.compare.label === 'GameSc';
    const series = ids.map((pid, k) => ({ name: pl.players[pid].name, color: colors[k], pts: nba ? gsGames(pid) : epaGames(pid) }));
    if (profs.length === 2) liveChart(document.getElementById('cmpw'), (el, w) => drawRadar(el, Math.min(w, 460), {
      axes: profs[0].wheel.map(x => x.name), groups: profs[0].groups,
      series: profs.map((P, k) => ({ name: pl.players[ids[k]].name, color: colors[k], values: P.wheel.map(x => x.p) })) }));
    const av = s => { const v = Object.values(s.pts).filter(x => x != null); return v.length ? v.reduce((a, x) => a + x, 0) / v.length : null; };
    const cs = document.getElementById('cmpsum');
    if (cs) cs.innerHTML = series.map(s => `<b>${esc(s.name)}</b> ${fmt(av(s), 'signed1')}`).join(' <span class="dim">vs</span> ') + ` <span class="dim">per game, ${esc(nba ? S.compare.col || 'GameSc' : 'EPA')}</span>`;
    liveChart(document.getElementById('cmpc'), (el, w) => drawLines(el, w, series, nba ? { unit: S.compare.col || 'GameSc', x: 'Game' } : { unit: 'EPA', x: 'Wk' }));
  }
}

function drawLines(el, w, series, U = { unit: 'EPA', x: 'Wk' }) {
  const h = 240, m = { l: 40, r: 12, t: 12, b: 26 };
  const weeks = [...new Set(series.flatMap(s => Object.keys(s.pts).map(Number)))].sort((x, y) => x - y);
  if (!weeks.length) { el.innerHTML = ''; return; }
  const vals = series.flatMap(s => Object.values(s.pts));
  const lo = Math.min(-5, ...vals), hi = Math.max(5, ...vals);
  const w0 = weeks[0], w1 = Math.max(weeks.at(-1), w0 + 1);
  const X = wk => m.l + (wk - w0) / (w1 - w0) * (w - m.l - m.r);
  const Y = v => m.t + (hi - v) / (hi - lo) * (h - m.t - m.b);
  const step = hi - lo > 40 ? 10 : 5;
  const ticks = []; for (let t = Math.ceil(lo / step) * step; t <= hi; t += step) ticks.push(t);
  el.innerHTML = `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" role="img" aria-label="${U.unit} by game for both players">
    ${ticks.map(t => `<line x1="${m.l}" x2="${w - m.r}" y1="${Y(t)}" y2="${Y(t)}" class="grid ${t === 0 ? 'mid' : ''}"/><text x="${m.l - 6}" y="${Y(t) + 4}" class="ax" text-anchor="end">${t}</text>`).join('')}
    ${weeks.filter((wk, i) => weeks.length <= 20 || i % Math.ceil(weeks.length / 15) === 0).map(wk => `<text x="${X(wk)}" y="${h - 6}" class="ax" text-anchor="middle">${wk}</text>`).join('')}
    ${series.map(s => { const ks = Object.keys(s.pts).map(Number).sort((x, y) => x - y);
      return `<path d="${ks.map((k, i) => `${i ? 'L' : 'M'}${X(k).toFixed(1)},${Y(s.pts[k]).toFixed(1)}`).join('')}" fill="none" stroke="${s.color}" stroke-width="2.5"/>
      ${ks.map(k => `<circle cx="${X(k)}" cy="${Y(s.pts[k])}" r="4" fill="${s.color}"><title>${esc(s.name)} ${U.x} ${k}: ${fmt(s.pts[k], 'signed1')} ${U.unit}</title></circle>`).join('')}`; }).join('')}
  </svg>`;
}
