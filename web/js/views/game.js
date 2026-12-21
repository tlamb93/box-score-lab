import { esc, fmt, chip, ord } from '../format.js';
import { pairTeams, get, badge, H, crumbs, state, toolbar, bindToolbar, bindJumps, tabs, liveChart, drawWP, drawRadar, fpLegend, meta, fpMatchupHTML, fpMatchupDraw } from '../ui.js';
import { options, explorer } from './fourth.js';

export async function game(ctx, id) {
  const { sport, S, app } = ctx;
  const season = id.slice(0, 4);
  const idx = await get(`data/${sport}/${season}/index.json`);
  const JUMP = { teamstats: 'Team stats', offensive: 'Offense', defensive: 'Defense', field: 'Field & flags', turnovers: 'Turnovers', factors: 'Four factors', scoring: 'Scoring' };
  const src = idx.bundled ? `data/${sport}/${season}/games/week_${id.slice(5, 7)}.json` : `data/${sport}/${season}/games/${id}.json`;
  const g = await get(src).then(d => idx.bundled ? d[id] : d).catch(() => null);
  if (!g) throw new Error(`no box score yet for ${id}`);
  const [a, h] = g.teams;
  const T = pairTeams(idx.teams, a, h);
  const [as, hs] = g.score;
  const nOK = S.neutral !== false && g.variants.neutral;
  const V = g.variants[state.neutral && nOK ? 'neutral' : 'all'];
  const neutral = state.neutral && nOK;
  document.title = `${a} ${as}, ${h} ${hs} · ${g.week_label} · Box Score Lab`;
  const side = t => `<a class="side" href="${H.team(sport, season, t)}">${badge(t, T, 'lg')}<span class="city">${esc(T[t]?.city)}</span><span class="tn">${esc(T[t]?.name ?? t)}</span></a>`;
  const date = new Date(g.date + 'T12:00:00').toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' });
  const P = pid => H.player(sport, season, pid);
  const nm = t => T[t]?.name ?? t;
  const pool = `team-games through ${g.week_label}${neutral ? ' (neutral)' : ''}`;
  const ppool = `qualifying player-games through ${g.week_label}${neutral ? ' (neutral)' : ''}`;

  const teamHead = `<tr><th class="lbl"></th>${g.teams.map(t => `<th>${badge(t, T)}</th>`).join('')}</tr>`;
  const story = { offensive: g.story?.offense, defensive: g.story?.defense };
  const compare = sec => `
    <section class="card" id="${sec.id}">
      <h2>${esc(sec.title)}</h2>
      ${story[sec.id] && !neutral ? [].concat(story[sec.id]).map(x => typeof x === 'string' ? `<p class="lede">${esc(x)}</p>`
        : `<p class="lede">${esc(x.text)}</p>${x.quote ? `<blockquote class="qt"><p>“${esc(x.quote)}”</p><span>The takeaway</span></blockquote>` : ''}`).join('') : ''}
      <table class="cmp"><thead>${teamHead}</thead><tbody>${sec.rows.map(r =>
        `<tr><td class="lbl ${r.indent ? 'ind' : ''}">${esc(r.label)}</td>${r.cells.map(c => `<td>${chip(c, r.fmt, meta(r.label, pool, { med: r.med, n: r.n }))}</td>`).join('')}</tr>`).join('')}</tbody></table>
      ${sec.note ? `<p class="note">${esc(sec.note)}</p>` : ''}
    </section>`;
  const breakdown = (b, t) => `
    <section class="card" ${t === a ? 'id="splits"' : ''}>
      <h2 class="tm">${badge(t, T)} ${esc(nm(t))}</h2>
      <div class="scroll"><table class="pt bd"><thead><tr><th class="lbl"></th>${b.columns.map(c => `<th>${esc(c.label)}</th>`).join('')}</tr></thead>
      <tbody>${b.rows.map(r => `<tr><td class="lbl ${r.indent ? 'ind' : ''}">${esc(r.label)}</td>${r.cells.map((c, i) => `<td>${chip(c, b.columns[i].fmt, meta(b.columns[i].label, `${r.label.toLowerCase()} splits, ${pool}`))}</td>`).join('')}</tr>`).join('')}</tbody></table></div>
    </section>`;
  const players = sec => {
    const t = V.players[sec.key];
    if (!t || !t.rows.length) return '';
    if (sec.perTeam) return g.teams.map((tm, k) => playerTable({ ...t, rows: t.rows.filter(r => r.team === tm) }, { ...sec, id: k ? sec.key + '-h' : sec.key, title: `${sec.title}: ${nm(tm)}`, team: tm, last: k === 1 })).join('');
    return playerTable(t, { ...sec, id: sec.key, last: true });
  };
  const playerTable = (t, sec) => {
    const rows = t.rows.map((r, i) => {
      const q = t.rows[i - 1];
      const split = q && (q.team !== r.team || (q.starter === true && r.starter === false));
      return `<tr class="${split ? 'split' : ''}"><td class="lbl"><a class="who" href="${P(r.pid)}">${badge(r.team, T, 'sm')}${esc(r.name)}</a></td>${r.cells.map((c, i) => `<td>${chip(c, t.columns[i].fmt, meta(t.columns[i].label, ppool, { med: t.columns[i].med, n: t.columns[i].n }))}</td>`).join('')}</tr>`;
    }).join('');
    return `<section class="card" id="${sec.id}">
      <h2 class="${sec.team ? 'tm' : ''}">${sec.team ? badge(sec.team, T) + ' ' : ''}${esc(sec.title)}</h2>
      <div class="scroll"><table class="pt"><thead><tr><th class="lbl">Player</th>${t.columns.map(c => `<th>${esc(c.label)}</th>`).join('')}</tr></thead><tbody>${rows}</tbody></table></div>
      ${sec.last ? `<p class="note">${sec.note ? esc(sec.note) + ' ' : ''}${t.note ? esc(t.note) : `Shaded only for players with ${esc(t.qualify.replace(/^(\w+)/, m => ({ att: 'attempts', rush: 'rushes', tgt: 'targets' }[m] || m)))}, compared with every such player-game this season${neutral ? ' in neutral situations' : ''}.`} Tap any stat for details.</p>` : ''}
    </section>`;
  };

  const top = (list, unit) => `<ol class="plays">${list.map((p, i) => `
    <li><span class="rk">${i + 1}</span><div><div class="ph">${badge(p.team, T, 'sm')}<b>${unit === 'wp' ? '+' + (p.v * 100).toFixed(1) + '% WP' : '+' + p.v.toFixed(1) + ' EPA'}</b><span class="dim">${esc(p.clock)}${p.sit ? ' · ' + esc(p.sit) : ''}</span></div><p>${esc(p.desc)}</p></div></li>`).join('')}</ol>`;

  // notable
  const notable = g.notable?.length ? `<section class="card" id="notable"><h2>Notable</h2><ul class="nb">${g.notable.map(n => `
    <li class="${n.good ? 'up' : 'down'}">${badge(n.team, T, 'sm')}<span>${n.pid ? `<a href="${P(n.pid)}">${esc(n.text)}</a>` : esc(n.text)}</span><b>${esc(fmt(n.v, n.fmt))}</b></li>`).join('')}</ul>
    <p class="note">Single-game marks compared with every game this season up to this one.</p></section>` : '';

  // luck
  const L = g.luck;
  let luck = '';
  if (L) {
    const win = as === hs ? null : as > hs ? 0 : 1;
    const wp = win == null ? null : L.win_prob[win];
    const verdict = win == null ? 'A tie.' :
      `${esc(nm(g.teams[win]))} ${wp >= 0.75 ? 'earned this one' : wp >= 0.5 ? 'deserved to win, if not by this much' : wp >= 0.25 ? 'got some help from luck' : 'stole one'}: they win ${Math.round(wp * 100)}% of games played like this.`;
    const facts = g.teams.map((t, k) => {
      if (L.facts) return `<li>${badge(t, T, 'sm')}<span>${esc(L.facts[k] ? L.facts[k][0].toUpperCase() + L.facts[k].slice(1) : 'No notable breaks either way')}.</span></li>`;
      const x = L.teams[k], f = [];
      if (x.fum) f.push(`${x.fum} fumble${x.fum > 1 ? 's' : ''}, ${x.fum_lost} lost (about half are lost on average)`);
      if (x.nonoff) f.push(`${x.nonoff} points scored by the defense or special teams`);
      if (x.opp_fg_miss) f.push(`opponent missed ${x.opp_fg_miss} field goal${x.opp_fg_miss > 1 ? 's' : ''}`);
      if (x.opp_xp_miss) f.push(`opponent missed ${x.opp_xp_miss} extra point${x.opp_xp_miss > 1 ? 's' : ''}`);
      if (Math.abs(x.to_epa_net) >= 2) f.push(`${fmt(x.to_epa_net, 'signed1')} expected points from turnovers`);
      return `<li>${badge(t, T, 'sm')}<span>${f.length ? esc(f.join('; ')) : 'No notable breaks either way'}.</span></li>`;
    }).join('');
    luck = `<section class="card" id="luck"><h2>Luck Meter</h2>
      <div class="lk">${g.teams.map((t, k) => `<div class="lkt">${badge(t, T)}<div><span class="dim">Expected</span><b>${L.expected[k].toFixed(1)}</b></div><div><span class="dim">Actual</span><b>${g.score[k]}</b></div><div><span class="dim">Diff</span><b class="${g.score[k] - L.expected[k] >= 0 ? 'ok' : 'no'}">${fmt(g.score[k] - L.expected[k], 'signed1')}</b></div></div>`).join('')}</div>
      <div class="wpbar" role="img" aria-label="Post-game win expectancy"><span style="width:${(L.win_prob[0] * 100).toFixed(1)}%;background:${esc(T[a]?.color)}">${a} ${Math.round(L.win_prob[0] * 100)}%</span><span style="width:${(L.win_prob[1] * 100).toFixed(1)}%;background:${esc(T[h]?.color)}">${h} ${Math.round(L.win_prob[1] * 100)}%</span></div>
      <p class="lede">${verdict}</p>
      <ul class="lf">${facts}</ul>
      <p class="note">${esc(S.luckNote)}</p></section>`;
  }

  // fingerprint
  const FP = V.fp;
  const proeLine = FP ? FP.proe.map((v, k) => v == null ? '' : `${esc(nm(g.teams[k]))} ${fmt(v, 'signedpct1')}`).filter(Boolean).join(', ') : '';

  const fourth = g.fourth.length ? `<section class="card" id="fourth">
    <h2>Fourth Downs</h2>
    <div class="scroll"><table class="pt fd"><thead><tr><th class="lbl">Situation</th><th>Call</th><th>Model</th><th>Go</th><th>FG</th><th>Punt</th><th>Conv. chance</th><th>Result</th></tr></thead><tbody>
    ${g.fourth.map((d, i) => {
      const best = Math.max(...Object.values(d.vals));
      const v = k => d.vals[k] == null ? '<span class="dim">–</span>' : `<span class="${d.vals[k] === best ? 'best' : ''}">${fmt(d.vals[k], 'epa')}</span>`;
      return `<tr class="${d.agree ? '' : 'dis'} fdr" data-i="${i}" tabindex="0" role="button" aria-label="Explore this fourth down"><td class="lbl"><span class="who">${badge(d.team, T, 'sm')}<span><b>${esc(d.sit)}</b><br><span class="dim">${esc(d.clock)}${d.late ? ' · <span class="late">late game</span>' : ''}</span></span></span></td>
        <td>${esc(d.choice)}</td><td>${d.agree ? '<span class="ok">Agrees</span>' : `<span class="no">${esc(d.rec)}</span><br><span class="dim">${d.lost != null ? fmt(-d.lost, 'epa') + ' EP' : ''}</span>`}</td>
        <td>${v('Go for it')}</td><td>${v('Field goal')}</td><td>${v('Punt')}</td><td>${Math.round(d.go_p * 100)}%</td><td>${esc(d.result)}</td></tr>`;
    }).join('')}
    </tbody></table></div>
    <div id="fx"></div>
    <p class="note">Tap a fourth down to see how the call changes with distance and field position. Values are expected points (EP) of each option from league results: conversion rates by distance, field goal make rates by kick length and real punt outcomes. Highlighted rows are calls the model disagrees with; the number under its pick is the EP given up. It ignores score and clock, so late-game calls are flagged.</p>
  </section>` : '';

  const ac = T[a]?.color || '#333', hc = T[h]?.color || '#333';
  app.innerHTML = `
  <section class="gh" style="--ac:${esc(ac)};--hc:${esc(hc)}">
    ${crumbs([[S.name, H.board(sport, season)], [g.week_label, H.board(sport, season, g.day || g.week)], [`${a} ${as}, ${h} ${hs}`]])}
    <div class="score">${side(a)}<div class="pts"><span class="${as < hs ? 'lose' : ''}">${as}</span><small>FINAL${g.ot ? '/OT' : ''}</small><span class="${hs < as ? 'lose' : ''}">${hs}</span></div>${side(h)}</div>
    <p class="sub">${esc(date)}${g.venue ? ' · ' + esc(g.venue) : ''}</p>
  </section>
  <nav class="jump sticky" aria-label="Sections">
    ${g.notable?.length ? '<a href="#notable" data-j>Notable</a>' : ''}${!V.team_sections.some(x => x.id === 'offensive') && g.story ? '<a href="#story" data-j>Story</a>' : ''}${g.wp?.length ? '<a href="#wp" data-j>Win prob.</a>' : ''}${L ? '<a href="#luck" data-j>Luck</a>' : ''}${FP ? '<a href="#fingerprint" data-j>Fingerprint</a>' : ''}${g.top?.wp?.length ? '<a href="#top" data-j>Top plays</a>' : ''}${V.team_sections.map(s => `<a href="#${s.id}" data-j>${esc(JUMP[s.id] || s.title)}</a>`).join('')}${V.breakdowns.length ? '<a href="#splits" data-j>Splits</a>' : ''}
    ${S.playerSections.map(s => `<a href="#${s.key}" data-j>${s.title}</a>`).join('')}${g.fourth.length ? '<a href="#fourth" data-j>4th downs</a>' : ''}
  </nav>
  ${g.story?.key && !state.neutral ? `<section class="card" id="decided"><h2>How It Was Decided</h2><p class="lede">${esc(g.story.key)}</p></section>` : ''}
  ${!V.team_sections.some(x => x.id === 'offensive') && g.story && !neutral ? `<section class="card" id="story"><h2>Game Story</h2>${[['offense', 'Offense'], ['defense', 'Defense']].map(([k, l]) => `<h3 class="sh">${l}</h3>` + [].concat(g.story[k] || []).map(x => `<p class="lede">${esc(x.text)}</p>${x.quote ? `<blockquote class="qt"><p>“${esc(x.quote)}”</p><span>The takeaway</span></blockquote>` : ''}`).join('')).join('')}</section>` : ''}
  ${notable}
  ${g.wp?.length ? `<section class="card" id="wp">
    <h2>Win Probability</h2>
    <div class="chart" id="wpc"></div>
    <p class="note">${esc(nm(h))} above the line, ${esc(nm(a))} below. Numbered dots are the three biggest swings, listed first under Top plays. ${esc(S.wpNote)}</p>
  </section>` : ''}
  ${luck}
  ${FP ? `<section class="card" id="fingerprint">
    <h2>Percentile Fingerprint</h2>
    <div class="seg fpseg" role="tablist" aria-label="Fingerprint view"><button role="tab" aria-selected="true" aria-controls="fp-mu" id="t-fpmu">Offense vs defense</button><button role="tab" aria-selected="false" aria-controls="fp-gm" id="t-fpgm">This game</button></div>
    <div id="fp-mu" role="tabpanel" aria-labelledby="t-fpmu">
      ${fpMatchupHTML(a, h, T, 'fpm')}
      <p class="note">Season profiles: each offense laid over the defense it faced (dashed). Every spoke pairs an offensive stat with the defense's answer to it, and further out is better for both, so where the solid shape reaches past the dashed one the offense has the edge, and where the dashed one reaches further the defense does. Ranks are among all teams for the whole season to date.</p>
    </div>
    <div id="fp-gm" role="tabpanel" aria-labelledby="t-fpgm" hidden>
    <p class="note" style="margin-top:0"><span class="key" style="background:${esc(ac)}"></span>${esc(nm(a))} <span class="key" style="background:${esc(hc)};margin-inline-start:12px"></span>${esc(nm(h))}</p>
    <div class="fp2"><div><h3 class="sh">Offense</h3><div class="chart" id="fpo"></div>${proeLine ? `<p class="note">Pass rate over expected: ${proeLine}.</p>` : ''}</div>
    <div><h3 class="sh">Defense</h3><div class="chart" id="fpd"></div></div></div>
    <p class="note">How each unit played in this game. Each spoke is a percentile against every ${esc(pool)}; further out is better for that unit (on defense, further out means allowing less). The dashed ring is the median.</p>
    </div>
    ${fpLegend(S)}
  </section>` : ''}
  ${g.top?.wp?.length ? `<section class="card" id="top">
    <h2>${g.top.epa ? 'Top Plays' : 'Biggest Swings'}</h2>
    ${g.top.epa ? `<div class="seg" role="tablist" aria-label="Rank plays by"><button role="tab" aria-selected="false" aria-controls="tp-epa" id="t-epa">By EPA</button><button role="tab" aria-selected="true" aria-controls="tp-wp" id="t-wp">By win probability</button></div>` : ''}
    <div id="tp-wp" role="tabpanel" aria-labelledby="t-wp">${top(g.top.wp, 'wp')}</div>
    ${g.top.epa ? `<div id="tp-epa" role="tabpanel" aria-labelledby="t-epa" hidden>${top(g.top.epa, 'epa')}</div>` : ''}
    <p class="note">${g.top.epa ? 'The ten plays that moved expected points or win probability the most' : 'The ten baskets that moved win probability the most'}, credited to the team they helped.${g.top.epa ? '' : ' The score shown is after the play, away team first.'}</p>
  </section>` : ''}
  ${toolbar(`Below ← median → above, vs. every team-game through ${g.week_label}${neutral ? ', neutral situations only' : ''}. Tap any stat to see what it means.`, S.neutral !== false)}
  <div id="body">
    ${V.team_sections.map(compare).join('')}
    ${V.breakdowns.map((b, i) => breakdown(b, g.teams[i])).join('')}
    ${S.playerSections.map(players).join('')}
    <p class="note">${esc(S.playerNote)}${neutral ? ' Neutral situations: plays when both teams’ win probability was between 10% and 90%. The written game stories describe all plays.' : ''}</p>
  </div>
  ${fourth}`;

  if (g.wp?.length) liveChart(document.getElementById('wpc'), (el, w) => drawWP(el, w, { pts: g.wp, home: h, away: a, teams: T, marks: g.top.wp.slice(0, 3), periods: g.periods || S.periods }));
  if (FP) for (const [id, side] of [['fpo', 'offense'], ['fpd', 'defense']]) {
    liveChart(document.getElementById(id), (el, w) => drawRadar(el, w, {
      axes: FP[side].axes, groups: S.fpGroups,
      series: [0, 1].map(k => ({ name: nm(g.teams[k]), color: k ? hc : ac, values: FP[side].values[k] })),
    }));
  }
  if (FP) get(`data/${sport}/${season}/teams.json`).then(td => {
    const fps = Object.fromEntries([a, h].map(t => [t, td.teams[t]?.fp?.[neutral && td.teams[t]?.fp?.neutral ? 'neutral' : 'all']]));
    if (fps[a] && fps[h]) fpMatchupDraw(a, h, T, fps, S.fpGroups, 'fpm');
    else { document.getElementById('t-fpgm')?.click(); document.querySelector('.fpseg')?.remove(); }
  }).catch(() => {});
  if (g.fourth.length) {
    const model = await get(`data/${sport}/${season}/fourth_model.json`).catch(() => null);
    const open = i => {
      app.querySelectorAll('.fdr').forEach(r => r.classList.toggle('sel', +r.dataset.i === i));
      const fx = document.getElementById('fx');
      fx.innerHTML = model ? explorer(model, g.fourth[i], T) : '';
      const here = fx.querySelector('.here'), sc = fx.querySelector('.scroll');
      if (here && sc) sc.scrollLeft = here.offsetLeft - sc.clientWidth / 2;
      fx.scrollIntoView({ block: 'nearest' });
    };
    app.querySelectorAll('.fdr').forEach(r => {
      r.addEventListener('click', () => open(+r.dataset.i));
      r.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open(+r.dataset.i); } });
    });
  }
  bindJumps(app);
  tabs(app);
  bindToolbar(() => game(ctx, id));
}
