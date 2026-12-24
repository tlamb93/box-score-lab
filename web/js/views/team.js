import { esc, fmt, chip, ord } from '../format.js';
import { pbars, pills, res } from '../collapse.js';
import { get, teamLogs, badge, H, crumbs, seasonOpts, seasonName, state, toolbar, bindToolbar, bindJumps, liveChart, drawSeason, drawRadar, fpLegend, teamName, meta, writeup, statChips } from '../ui.js';

const avg = (gs, k) => { const v = gs.map(g => g[k]).filter(x => x != null); return v.length ? v.reduce((s, x) => s + x, 0) / v.length : null; };
const variant = t => t.sections[state.neutral && t.sections.neutral ? 'neutral' : 'all'];
const find = (t, key, title) => {
  for (const s of variant(t)) if (!title || s.title === title) for (const r of s.rows) if (r.key === key) return r;
};
const ranked = (r, n = 30) => `${chip(r.cell, r.fmt, meta(r.label, '', { of: `${n} teams` }))}${r.cell.rank ? `<span class="rank">#${r.cell.rank}</span>` : ''}`;

export async function teams(ctx, season) {
  const { sport, app } = ctx;
  const [idx, data] = await Promise.all([get(`data/${sport}/${season}/index.json`), get(`data/${sport}/${season}/teams.json`)]);
  const T = idx.teams;
  document.title = `${ctx.S.name} teams ${season} · Box Score Lab`;
  const TT = ctx.S.teamsTable;
  const N = Object.keys(data.teams).length;
  const rows = Object.entries(data.teams).map(([t, d]) => ({ t, d, off: find(d, TT.off[1], TT.off[0]), def: find(d, TT.def[1], TT.def[0]) }))
    .map(x => ({ ...x, net: (x.off?.cell.v ?? 0) - (x.def?.cell.v ?? 0) }))
    .sort((p, q) => q.net - p.net);
  app.innerHTML = `
  <section class="hero"><h1>${esc(seasonName(ctx.S, season))} Teams</h1><p>Season to date through ${esc(data.through)}, ranked by ${esc(TT.rankBy)}.</p>
    <div class="controls"><label for="season" style="color:#b9c3d3">Season</label><select id="season">${seasonOpts(ctx.S, ctx.info.seasons, season)}</select></div></section>
  ${toolbar('Shaded by rank among all teams', ctx.S.neutral !== false)}
  <div id="body"><section class="card">
    <div class="scroll"><table class="pt tl"><thead><tr><th class="lbl">Team</th><th>Record</th><th>${esc(TT.off[2])}</th><th>${esc(TT.def[2])}</th><th>${esc(TT.netLabel)}</th></tr></thead><tbody>
    ${rows.map(({ t, d, off, def, net }) => `<tr><td class="lbl"><a class="who" href="${H.team(sport, season, t)}">${badge(t, T, 'sm')}${esc(teamName(t, T))}</a></td><td>${esc(d.record)}</td><td>${off ? ranked(off, N) : ''}</td><td>${def ? ranked(def, N) : ''}</td><td>${fmt(net, TT.netFmt)}</td></tr>`).join('')}
    </tbody></table></div></section></div>`;
  document.getElementById('season').onchange = e => { location.hash = H.teams(sport, e.target.value).slice(1); };
  bindToolbar(() => teams(ctx, season));
}

export async function team(ctx, season, t) {
  const { sport, app } = ctx;
  const [idx, data, pl] = await Promise.all([
    get(`data/${sport}/${season}/index.json`), get(`data/${sport}/${season}/teams.json`),
    get(`data/${sport}/${season}/players.json`)]);
  const logs = await teamLogs(sport, season, t, pl).catch(() => ({}));
  const T = idx.teams;
  const d = data.teams[t];
  if (!d) throw new Error(`no team ${t}`);
  const color = T[t]?.color || '#333';
  document.title = `${teamName(t, T)} ${season} · Box Score Lab`;

  const S = ctx.S, RT = S.rate;
  const n = Object.keys(data.teams).length;
  const sections = variant(d).map(s => `<section class="card" id="s-${s.title.split(' ')[0].toLowerCase()}">
    <h2>${esc(s.title)}</h2>
    <table class="cmp one"><tbody>${s.rows.map(r => `<tr><td class="lbl ${r.indent ? 'ind' : ''}">${esc(r.label)}</td><td>${ranked(r, n)}</td></tr>`).join('')}</tbody></table>
  </section>`).join('');

  const games = d.games.map(g => {
    const res = g.us == null ? '' : g.us > g.them ? 'W' : g.us < g.them ? 'L' : 'T';
    return `<tr><td class="lbl"><a class="who" href="${H.game(sport, g.game)}"><span class="dim wk">${esc(S.gameLabel(g))}</span>${g.home ? 'vs' : '@'} ${badge(g.opp, T, 'sm')}${esc(g.opp)}</a></td>
      <td><b class="${res === 'W' ? 'ok' : res === 'L' ? 'no' : ''}">${res}</b> ${g.us ?? ''}–${g.them ?? ''}${g.so ? ' SO' : g.ot ? ' OT' : ''}</td><td>${fmt(g.off, RT.fmt)}</td><td>${fmt(g.def, RT.fmt)}</td></tr>`;
  }).join('');

  const playerTable = ({ key, title }) => {
    const cols = pl.season_columns?.[key] || pl.columns[key];
    const list = Object.entries(logs).filter(([, v]) => v[key]?.season).map(([pid, v]) => ({ pid, s: v[key].season, g: v[key].games.length }));
    if (!list.length) return '';
    const vol = (s, g) => key === 'passing' ? +String(s[0].v).split('/')[1] : key === 'box' || S.daily ? (+s[0].v || 0) * g : +s[0].v || 0;
    list.sort((p, q) => vol(q.s, q.g) - vol(p.s, p.g));
    return `<h3 class="sh">${esc(key === 'box' ? 'Per-game averages' : title)}</h3><div class="scroll"><table class="pt"><thead><tr><th class="lbl">Player</th>${cols.map(c => `<th>${esc(c.label)}</th>`).join('')}</tr></thead><tbody>
      ${list.slice(0, key === 'receiving' ? 8 : key === 'box' ? 12 : key === 'forwards' ? 14 : key === 'defense' ? 9 : 5).map(({ pid, s }) => `<tr><td class="lbl"><a class="who" href="${H.player(sport, season, pid)}">${esc(pl.players[pid]?.name || pid)}</a></td>${s.map((c, i) => `<td>${chip(c, cols[i].fmt)}</td>`).join('')}</tr>`).join('')}
      </tbody></table></div>`;
  };

  const fp = d.fp?.[state.neutral && d.fp.neutral ? 'neutral' : 'all'];
  const R = d.report;
  const rkList = (items, cls) => items.length ? `<ul class="rk">${items.map(x => `<li><span class="rkn ${cls}">${ord(x.rank)}</span><span><span class="dim">${esc(x.side)}</span>${esc(x.text)}</span></li>`).join('')}</ul>` : '<p class="dim">Nothing stands out.</p>';
  const scout = R ? `<section class="card scout" id="scout"><h2>Scouting Report</h2>
    ${writeup(R.offense, T, null, '<b>Offense.</b> ')}
    ${writeup(R.defense, T, null, '<b>Defense.</b> ')}
    <div class="sw"><div><h3>Strengths</h3>${rkList(R.strengths, 'good')}</div><div><h3>Weaknesses</h3>${rkList(R.weaknesses, 'bad')}</div></div>
    <h3>How to beat them</h3><ol class="plan">${R.beat.map(x => typeof x === 'string' ? `<li>${esc(x)}</li>` : `<li>${esc(x.text)}${statChips(x.stats, T)}</li>`).join('')}</ol>
    <p class="note">${esc(S.scoutNote)}</p></section>` : '';
  const met = o => {
    const gs = d.games.filter(g => g.opp === o && g.us != null);
    return gs.map(g => `${g.us > g.them ? 'Won' : g.us < g.them ? 'Lost' : 'Tied'} ${g.us}–${g.them} ${S.daily ? 'on ' + S.gameLabel(g) : 'in Wk ' + g.week}`).join('; ');
  };
  // "Hawks shooting (3rd) vs. Pistons shot defense (27th)": the ranks as shaded chips
  const N = Object.keys(data.teams).length;
  const rankShade = w => esc(w).replace(/ (?:\((\d+)(st|nd|rd|th)\)|(\d+)(st|nd|rd|th)(?=,|$))/g, (m, r1, s1, r2, s2) => { const r = r1 || r2, s = s1 || s2, p = Math.round((N - r) / Math.max(1, N - 1) * 100);
    return ` <span class="rkc ${p < 50 ? 'lo' : 'hi'}" style="--t:${Math.min(1, Math.abs(p - 50) / 50).toFixed(2)}">${r}${s}</span>`; });
  const muList = list => `<ul class="mu">${list.map(m => `<li><a class="who" href="${H.team(ctx.sport, season, m.team)}">${badge(m.team, T, 'sm')} ${esc(teamName(m.team, T))}</a>${met(m.team) ? `<span class="met">${esc(met(m.team))}</span>` : ''}
    <ul class="why">${m.why.map(w => `<li>${rankShade(w)}</li>`).join('')}</ul></li>`).join('')}</ul>`;
  const matchups = R?.matchups ? `<section class="card" id="matchups"><h2>Matchups</h2>
    <div class="sw"><div><h3>Best matchups</h3>${muList(R.matchups.best)}</div><div><h3>Toughest matchups</h3>${muList(R.matchups.worst)}</div></div>
    <p class="note">${esc(S.matchupNote)}</p></section>` : '';

  app.innerHTML = `
  <section class="gh th" style="--tc:${esc(color)};--ac:${esc(color)};--hc:${esc(T[t]?.alt || color)}">
    ${crumbs([[S.name, H.board(sport, season)], [`${seasonName(S, season)} Teams`, H.teams(sport, season)], [T[t]?.name || t]])}
    <div class="thd">${badge(t, T, 'lg')}<div><span class="city">${esc(T[t]?.city)}</span><h1>${esc(T[t]?.name)}</h1><p>${esc(d.record)} · ${esc(seasonName(S, season))} season through ${esc(data.through)}</p></div></div>
  </section>
  <nav class="jump sticky" aria-label="Sections"><a href="#scout" data-j>Scouting</a><a href="#matchups" data-j>Matchups</a><a href="#trend" data-j>Season</a><a href="#fingerprint" data-j>Fingerprint</a><a href="#games" data-j>Games</a>${S.teamJumps.map(([id, l]) => `<a href="#${id}" data-j>${esc(l)}</a>`).join('')}<a href="#roster" data-j>Players</a></nav>
  ${scout}
  ${matchups}
  <section class="card" id="trend"><h2>Season Story</h2>
    <div class="csum"><b>${esc(d.record)}</b> ${pills(d.games.filter(g => g.us != null).slice(-10).map(g => res(g, sport === 'nhl')))} <span class="dim">last ${Math.min(10, d.games.filter(g => g.us != null).length)} · ${esc(RT.offLabel)} ${fmt(avg(d.games.slice(-10), 'off'), RT.fmt)}, ${esc(RT.defLabel)} ${fmt(avg(d.games.slice(-10), 'def'), RT.fmt)} over that stretch</span></div><div class="chart" id="trc"></div>
    <p class="note">Top: each game's margin, up for wins and down for losses. Bottom: ${esc((S.rateText || 'EPA per play').toLowerCase())}, <span class="key" style="background:${esc(color)}"></span>offense (higher is better) and <span class="key dash"></span>defense allowed (lower is better). ${S.daily ? 'Game numbers' : 'Week numbers'} along the bottom.</p></section>
  <section class="card" id="fingerprint"><h2>Percentile Fingerprint</h2>
    ${fp ? `<div class="csum">${['offense', 'defense'].map(k => { const ax = fp[k].axes, v = fp[k].values[0], o = ax.map((n, i) => [n, v[i]]).filter(x => x[1] != null).sort((x, y) => y[1] - x[1]);
      return `<span class="ci row">${pbars(v)} <span><span class="dim">${k === 'offense' ? 'Offense' : 'Defense'}: best</span> ${esc(o[0]?.[0] || '')} <b>${o[0] ? ord(o[0][1]) : ''}</b><span class="dim"> · ${o.at(-1)?.[1] >= 50 ? 'lowest' : 'worst'}</span> ${esc(o.at(-1)?.[0] || '')} <b>${o.length ? ord(o.at(-1)[1]) : ''}</b></span></span>`; }).join('')}</div>` : ''}
    <div class="fp2"><div><h3 class="sh">Offense</h3><div class="chart" id="fpo"></div>${fp?.proe?.[0] != null ? `<p class="note">Pass rate over expected: ${fmt(fp.proe[0], 'signedpct1')}.</p>` : ''}</div>
    <div><h3 class="sh">Defense</h3><div class="chart" id="fpd"></div></div></div>
    ${fpLegend(ctx.S)}
    <p class="note">Each spoke is the team's standing among all ${n} teams this season${state.neutral ? ' in neutral situations' : ''}; further out is better for that unit (on defense, further out means allowing less). The dashed ring is the league middle.</p></section>
  <section class="card" id="games"><h2>Games</h2><div class="csum"><b>${esc(d.record)}</b> ${pills(d.games.filter(g => g.us != null).slice(-10).map(g => res(g, sport === 'nhl')))} <span class="dim">last ${Math.min(10, d.games.filter(g => g.us != null).length)}${sport === 'nhl' ? ' (O = overtime or shootout loss)' : ''}</span></div><div class="scroll"><table class="pt"><thead><tr><th class="lbl">Opponent</th><th>Result</th><th>${esc(RT.offLabel)}</th><th>${esc(RT.defLabel)}</th></tr></thead><tbody>${games}</tbody></table></div></section>
  ${toolbar(`Shaded by rank among all teams${state.neutral && d.sections.neutral ? ', neutral situations only' : ''}`, S.neutral !== false)}
  <div id="body">${sections}<p class="note">Counting stats are per game. Ranks run from 1 (best) to the number of teams.</p></div>
  <section class="card" id="roster"><h2>Players</h2>${S.playerSections.map(playerTable).join('')}<p class="note">${esc(S.rosterNote || 'Season totals with this team.')}</p></section>`;

  liveChart(document.getElementById('trc'), (el, w) => drawSeason(el, w, { games: d.games, color, rate: RT, label: g => S.gameLabel(g), axis: S.daily ? (g, i) => i + 1 : g => g.week }));
  if (fp) for (const [id, side] of [['fpo', 'offense'], ['fpd', 'defense']]) {
    liveChart(document.getElementById(id), (el, w) => drawRadar(el, w, { axes: fp[side].axes, groups: ctx.S.fpGroups, series: [{ name: T[t]?.name, color, values: fp[side].values[0] }] }));
  }
  bindJumps(app);
  bindToolbar(() => team(ctx, season, t));
}
