import { esc, chip, fmt, ord } from '../format.js';
import { pbars } from '../collapse.js';
import { get, teamLogs, seasonLine, NotFound, badge, H, crumbs, toolbar, bindToolbar, teamName, seasonName, meta, liveChart, drawRadar, state, winSeg, bindWin } from '../ui.js';

export async function player(ctx, season, pid) {
  const { sport, app, S } = ctx;
  const [idx, pl] = await Promise.all([get(`data/${sport}/${season}/index.json`), get(`data/${sport}/${season}/players.json`)]);
  const T = idx.teams;
  const p = pl.players[pid];
  if (!p) throw new NotFound('Player not found', `There’s no player at this link in the ${seasonName(S, season)} ${S.name} season.`);
  const logs = await Promise.all(p.teams.map(t => teamLogs(sport, season, t, pl)));
  document.title = `${p.name} ${season} · Box Score Lab`;
  const team = p.teams[p.teams.length - 1];

  const secs = S.playerSections;
  const most = Math.max(0, ...secs.map(({ key }) => logs.reduce((n, l) => n + (l[pid]?.[key]?.games.length || 0), 0)));
  const win = state.win && most > state.win ? state.win : 0;
  const table = ({ key, title }) => {
    const parts = logs.map((l, i) => ({ team: p.teams[i], d: l[pid]?.[key] })).filter(x => x.d);
    if (!parts.length) return '';
    const cols = pl.columns[key];
    const scols = pl.season_columns?.[key] || cols;
    const games = parts.flatMap(x => x.d.games.map(g => ({ ...g, team: x.team }))).sort((a, b) => a.week - b.week || String(a.date).localeCompare(String(b.date)));
    const cut = win && games.length > win ? win : 0;
    const shown = cut ? games.slice(-cut) : games;
    const line = cut ? parts.map(x => x.d.recent?.[cut]).find(Boolean) : seasonLine(parts.map(x => x.d));
    const sides = new Set(shown.map(g => g.team)).size;
    return `<section class="card" id="${key}"><h2>${esc(title)}${cut ? ` <span class="wtag">Last ${cut}</span>` : ''}</h2>
      <div class="scroll"><table class="pt"><thead><tr><th class="lbl">Game</th>${cols.map(c => `<th>${esc(c.label)}</th>`).join('')}</tr></thead><tbody>
      ${shown.map(g => `<tr><td class="lbl"><a class="who" href="${H.game(sport, g.game)}"><span class="dim wk">${esc(S.gameLabel(g))}</span>${badge(g.opp, T, 'sm')}${esc(g.opp || '')}</a></td>${g.cells.map((c, i) => `<td>${chip(c, cols[i].fmt, meta(cols[i].label, `qualifying player-games through ${S.daily ? S.gameLabel(g) : 'Week ' + g.week}`, { med: null }))}</td>`).join('')}</tr>`).join('')}
      ${line ? `<tr class="tot"><td class="lbl">${esc(cut ? `Last ${cut}` : S.seasonRow || 'Season')}${sides > 1 ? ` <span class="dim">(${sides} teams)</span>` : ''}</td>${line.map((c, i) => `<td>${chip(c, scols[i].fmt)}</td>`).join('')}</tr>` : ''}
      </tbody></table></div></section>`;
  };

  const prof = logs.map(l => l[pid]?.profile).find(Boolean);
  const color = T[team]?.color || '#2563eb';
  app.innerHTML = `
  <section class="gh th" style="--tc:${esc(T[team]?.color || '#333')}">
    ${crumbs([[S.name, H.board(sport, season)], [teamName(team, T), H.team(sport, season, team)], [p.name]])}
    <div class="thd">${badge(team, T, 'lg')}<div><span class="city">${esc([p.pos, p.teams.map(t => T[t]?.name || t).join(' → ')].filter(Boolean).join(' · '))}</span><h1>${esc(p.name)}</h1><p>${esc(S.seasonLabel ? S.seasonLabel(season) : season)} game log · <a class="cmpbtn" href="${H.compare(sport, season, pid, '')}">Compare with another player ›</a></p></div></div>
  </section>
  ${toolbar(`Each game shaded against every qualifying player-game that season up to that ${S.daily ? 'day' : 'week'}`, false)}
  ${prof ? profile(prof, S) : ''}
  <div class="winbar">${winSeg()}${state.win ? `<p class="dim small">${win ? `The game log and its bottom row cover the last ${win} games${prof ? '. The profile above is the full season' : ''}.` : `${esc(p.name)} has played ${most} game${most === 1 ? '' : 's'}, so last ${state.win} is the full season.`}</p>` : ''}</div>
  <div id="body">${secs.map(table).join('')}
  <p class="note">${esc(S.playerLogNote || 'Shading needs 10 attempts, 5 rushes or 3 targets in the game. Season totals are not shaded.')}</p></div>`;
  bindToolbar(() => player(ctx, season, pid));
  bindWin(() => player(ctx, season, pid));
  if (prof) liveChart(document.getElementById('skw'), (el, w) => drawRadar(el, Math.min(w, 460), {
    axes: prof.wheel.map(x => x.name), groups: prof.groups,
    series: [{ name: p.name, color, values: prof.wheel.map(x => x.p) }],
  }));
}

// Season profile: a skill wheel plus every box-score stat's season percentile.
function profile(P, S) {
  const bar = s => {
    const p = s.p;
    const cls = p == null ? 'na' : s.vol ? 'vol' : p < 50 ? 'lo' : 'hi';
    const t = p == null ? 0 : Math.min(1, Math.abs(p - 50) / 50).toFixed(2);
    return `<div class="pr"><span class="pl">${esc(s.label)}</span><b>${esc(fmt(s.v, s.fmt))}</b>
      <span class="pbar ${cls}" style="--t:${t}"><i style="width:${p ?? 0}%"></i></span><span class="pp">${p == null ? '–' : p}</span></div>`;
  };
  const box = P.stats.slice(0, P.split ?? P.stats.findIndex(s => s.label === 'ORtg'));
  const adv = P.stats.slice(box.length);
  const sk = P.wheel.map(w => [w.name, w.p]).filter(x => x[1] != null).sort((x, y) => y[1] - x[1]);
  return `<section class="card" id="profile"><h2>Season Profile</h2>
    <div class="csum">${pbars(P.wheel.map(w => w.p))} ${sk.slice(0, 2).map(([n, p]) => `${esc(n)} <b>${ord(p)}</b>`).join(' · ')}${sk.length > 2 ? ` <span class="dim">· weakest</span> ${esc(sk.at(-1)[0])} <b>${ord(sk.at(-1)[1])}</b>` : ''}</div>
    ${P.q ? '' : `<p class="note warn">Small sample: ${P.n} game${P.n === 1 ? '' : 's'}, below the qualifying bar of ${esc(P.need)}. Numbers are still compared with qualified players.</p>`}
    <div class="skw"><div class="chart" id="skw"></div>
      <ol class="skl">${P.wheel.map((w, i) => { const g = P.groups.find(g => g.spokes.includes(i));
        return `<li><span class="sk-n" style="color:${g?.color}">${esc(w.name)}</span><b>${w.p == null ? '–' : ord(w.p)}</b><small>${esc(w.about)}</small></li>`; }).join('')}</ol></div>
    <p class="note">Skill wheel: each spoke averages the percentiles of the stats listed beside it, then ranks that against the ${P.pool} qualified ${P.among || 'players'} (${esc(P.need)}). Further out is better; the dashed ring is the middle.</p>
    <h3 class="sh">${esc(S.profileBoxTitle || 'Per-game averages and percentiles')}</h3>
    <div class="prg">${box.map(bar).join('')}</div>
    <h3 class="sh" style="margin-top:14px">Advanced</h3>
    <div class="prg">${adv.map(bar).join('')}</div>
    <p class="note">The number at the right is the season percentile among the ${P.pool} qualified ${P.among || 'players'}: 50 is the middle, 99 the top. ${esc(S.profileNote || "Grey bars are volume stats (minutes, attempts, usage), where more isn't better or worse. Turnovers and DRtg are flipped so a long green bar is always good. Shooting percentages need 4 FGA, 1 3PA or 1 FTA per game to be ranked. ORtg is points produced per 100 possessions used and DRtg points allowed per 100 possessions on the floor (Dean Oliver's individual ratings).")}</p>
  </section>`;
}
