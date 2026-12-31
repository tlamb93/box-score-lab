import { esc, fmt, chip, ord } from '../format.js';
import { pairTeams, get, NotFound, teamName, badge, H, crumbs, state, toolbar, bindToolbar, bindJumps, tabs, liveChart, drawWP, drawRadar, fpLegend, meta, fpMatchupHTML, fpMatchupDraw, deciderNotes, deciderSummary, formStrip, rankStrip, standLine, writeup, statChips, picker } from '../ui.js';
import { gameDeciders } from '../deciders.js';
import { options, explorer } from './fourth.js';
import { spark, edgeBar } from '../collapse.js';
import { gameStep } from './step.js';

export async function game(ctx, id) {
  const { sport, S, app } = ctx;
  const season = id.slice(0, 4);
  const idx = await get(`data/${sport}/${season}/index.json`);
  const JUMP = { teamstats: 'Team stats', offensive: 'Offense', defensive: 'Defense', field: 'Field & flags', turnovers: 'Turnovers', factors: 'Four factors', scoring: 'Scoring' };
  const src = idx.bundled ? `data/${sport}/${season}/games/week_${id.slice(5, 7)}.json` : `data/${sport}/${season}/games/${id}.json`;
  const known = (idx.days || idx.weeks).flatMap(w => w.games).find(x => x.id === id);
  if (!known) throw new NotFound('Game not found', `There’s no ${S.name} game at this link.`);
  if (!known.stats) throw new NotFound('No box score yet', `${teamName(known.away, idx.teams)} at ${teamName(known.home, idx.teams)} (${known.date}) doesn’t have a box score yet.`);
  const [g, ranks] = await Promise.all([get(src).then(d => idx.bundled ? d[id] : d),
    S.gameRanks ? get(`data/${sport}/${season}/${S.gameRanks.file}`).catch(() => null) : null]);
  const [a, h] = g.teams;
  const T = pairTeams(idx.teams, a, h);
  const [as, hs] = g.score;
  const nOK = S.neutral !== false && g.variants.neutral;
  const V = g.variants[state.neutral && nOK ? 'neutral' : 'all'];
  const neutral = state.neutral && nOK;
  document.title = `${a} ${as}, ${h} ${hs} · ${g.week_label} · Box Score Lab`;
  const side = t => `<a class="side" href="${H.team(sport, season, t)}">${badge(t, T, 'lg')}<span class="city">${esc(T[t]?.city)}</span><span class="tn">${esc(T[t]?.name ?? t)}</span>${standLine(t, T, g.standings)}</a>`;
  const date = new Date(g.date + 'T12:00:00').toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' });
  const P = pid => H.player(sport, season, pid);
  const nm = t => T[t]?.name ?? t;
  const pool = `team-games through ${g.week_label}${neutral ? ' (neutral)' : ''}`;
  const spool = `all games through ${g.week_label}`;
  const ppool = `qualifying player-games through ${g.week_label}${neutral ? ' (neutral)' : ''}`;

  const teamHead = `<tr><th class="lbl"></th>${g.teams.map(t => `<th>${badge(t, T)}</th>`).join('')}</tr>`;
  const story = { offensive: g.story?.offense, defensive: g.story?.defense };
  const compare = sec => `
    <section class="card" id="${sec.id}">
      <h2>${esc(sec.title)}</h2>
      ${story[sec.id] && !neutral ? [].concat(story[sec.id]).map(x => `${writeup(x, T, spool)}${x.quote ? `<blockquote class="qt"><p>“${esc(x.quote)}”</p><span>The takeaway</span></blockquote>` : ''}`).join('') : ''}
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
    const say = picker(id + 'luck');
    const W = win == null ? '' : `The ${esc(nm(g.teams[win]))}`, O = win == null ? '' : `the ${esc(nm(g.teams[1 - win]))}`;
    const verdict = win == null ? 'A tie.' : say(
      wp >= 0.75 ? [`${W} earned this one.`, `No asterisk here. ${W} were the better team.`, `${W} would win this game most times you replayed it.`, `Luck had nothing to do with it. ${W} deserved the win.`]
        : wp >= 0.5 ? [`${W} deserved to win, though it was closer than you might think.`, `The right team won, but not by a mile.`, `${W} had a small edge in how the game was played, and it held up.`, `Replay it and ${W.replace('The', 'the')} still come out ahead more often than not.`]
          : wp >= 0.25 ? [`${W} got some help from luck.`, `A few bounces the other way and ${O} win this.`, `${W} won, but ${O} did a little more to deserve it.`, `The breaks went to ${W.replace('The', 'the')}.`]
            : [`${W} stole one.`, `${W} got away with it. ${O[0].toUpperCase() + O.slice(1)} win this game most of the time.`, `By the way it was played, ${O} should have won.`, `Call this one a gift for ${W.replace('The', 'the')}.`]);
    const facts = g.teams.map((t, k) => {
      if (L.facts?.[k]?.text) { const x = L.facts[k]; return `<li>${badge(t, T, 'sm')}<div><span>${esc(x.text[0].toUpperCase() + x.text.slice(1))}.</span>${statChips(x.stats, T, spool)}</div></li>`; }
      if (L.facts) return `<li>${badge(t, T, 'sm')}<span>${esc(L.facts[k] ? L.facts[k][0].toUpperCase() + L.facts[k].slice(1) : 'No notable breaks either way')}.</span></li>`;
      const x = L.teams[k], f = [];
      if (x.fum) f.push(x.fum === 1 ? `they fumbled once and ${x.fum_lost ? 'lost it' : 'got it back'}` : `they fumbled ${x.fum} times and lost ${x.fum_lost === 0 ? 'none' : x.fum_lost === x.fum ? 'all of them' : x.fum_lost}`);
      if (x.nonoff) f.push(`${x.nonoff} points scored by the defense or special teams`);
      if (x.opp_fg_miss) f.push(`the other side missed ${x.opp_fg_miss > 1 ? x.opp_fg_miss + ' field goals' : 'a field goal'}`);
      if (x.opp_xp_miss) f.push(`the other side missed ${x.opp_xp_miss > 1 ? x.opp_xp_miss + ' extra points' : 'an extra point'}`);
      if (Math.abs(x.to_epa_net) >= 2) f.push(`turnovers ${x.to_epa_net > 0 ? 'handed them' : 'cost them'} about ${Math.abs(x.to_epa_net).toFixed(0)} expected points`);
      const txt = f.length ? f.join(', and ') : say(['no notable breaks either way', 'nothing lucky or unlucky to speak of', 'no real breaks for or against']);
      return `<li>${badge(t, T, 'sm')}<span>${esc(txt[0].toUpperCase() + txt.slice(1))}.</span></li>`;
    }).join('');
    luck = `<section class="card" id="luck"><h2>Luck Meter</h2>
      <div class="csum">${g.teams.map((t, k) => `<span class="ci">${badge(t, T, 'sm')} <span class="dim">expected</span> <b>${L.expected[k].toFixed(1)}</b> <span class="dim">actual</span> <b>${g.score[k]}</b></span>`).join('')}${win != null ? `<br><span class="dim">${esc(nm(g.teams[win]))} win ${Math.round(wp * 100)}% of games played like this</span>` : ''}</div>
      <div class="lk">${g.teams.map((t, k) => `<div class="lkt">${badge(t, T)}<div><span class="dim">Expected</span><b>${L.expected[k].toFixed(1)}</b></div><div><span class="dim">Actual</span><b>${g.score[k]}</b></div><div><span class="dim">Diff</span><b class="${g.score[k] - L.expected[k] >= 0 ? 'ok' : 'no'}">${fmt(g.score[k] - L.expected[k], 'signed1')}</b></div></div>`).join('')}</div>
      <div class="wpbar" role="img" aria-label="Post-game win expectancy: ${esc(a)} ${Math.round(L.win_prob[0] * 100)}%, ${esc(h)} ${Math.round(L.win_prob[1] * 100)}%">${[a, h].map((t, k) => { const p = 100 * L.win_prob[k], o = 100 - p;
        // too thin for its own label: the bigger side carries both
        const lbl = p < 25 ? '' : o < 25 ? `<span class="${k ? 'r' : 'l'}">${esc(t)} ${Math.round(p)}%</span><span class="${k ? 'l' : 'r'}">${esc(k ? a : h)} ${Math.round(o)}%</span>` : `${esc(t)} ${Math.round(p)}%`;
        return `<span class="${o < 25 ? 'both' : ''}" style="width:${p.toFixed(1)}%;background:${esc(T[t]?.color)}">${lbl}</span>`; }).join('')}</div>
      <p class="lede ws">${verdict}</p>${win == null ? '' : statChips([{ l: 'Expected wins, games like this', v: wp, f: 'pct', p: Math.round(wp * 100) }], T, spool)}
      <ul class="lf">${facts}</ul>
      <p class="note">${esc(S.luckNote)}</p></section>`;
  }

  // fingerprint: on how many spokes each offense reached past the defense across from it
  const spokes = (o, d, to, td) => { const n = o.filter((v, i) => v != null && d[i] != null && v > d[i]).length;
    return `<span class="ci">${badge(to, T, 'sm')} <span class="dim">offense won</span> <b>${n} of ${o.length}</b> <span class="dim">spokes</span></span>`; };
  const FP = V.fp;
  const FS = V.fp_season && V.fp_season[a] && V.fp_season[h] ? V.fp_season : null;
  // the red areas: the winner's fewest, biggest edges that cover the final margin
  const DM = FP ? gameDeciders(sport, FP, g.score) : [];
  const unit = S.unit || 'points';
  const dsum = DM.reduce((x, m) => x + m.pts, 0), dmar = Math.abs(as - hs), dp = v => v.toFixed(unit === 'goals' ? 1 : 0);
  const dnotes = FP && as !== hs ? deciderNotes(DM, [a, h], T, FP.offense.axes, { after: true, unit }) : [];
  const dnote = !FP || as === hs ? '' : `<p class="note">Red marks what decided it: the biggest edges the ${esc(nm(as > hs ? a : h))} had once each spoke is turned into ${unit} (weights learned from real games), compared with an average game. ${!DM.length
    ? 'They had none here: this one was settled by things the wheel doesn’t track.' : dsum >= dmar
    ? `It takes only these to cover the ${dmar}-${unit.replace(/s$/, '')} margin.`
    : `They add up to about ${dp(dsum)} of the ${dmar}-${unit.replace(/s$/, '')} margin; the rest came from smaller edges and things the wheel doesn’t track.`} A wide gap that isn’t red didn’t move the score as much.</p>`;
  const proeLine = FP ? FP.proe.map((v, k) => v == null ? '' : `${esc(nm(g.teams[k]))} ${fmt(v, 'signedpct1')}`).filter(Boolean).join(', ') : '';

  const fourth = g.fourth.length ? `<section class="card" id="fourth">
    <h2>Fourth Downs</h2>
    <div class="csum"><b>${g.fourth.length}</b> <span class="dim">fourth downs ·</span> <b>${g.fourth.filter(d => !d.agree).length}</b> <span class="dim">calls the model disagreed with</span></div>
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
    ${gameStep(sport, idx, id, idx.teams)}
    <div class="score">${side(a)}<div class="pts"><span class="${as < hs ? 'lose' : ''}">${as}</span><small>FINAL${g.ot ? '/OT' : ''}</small><span class="${hs < as ? 'lose' : ''}">${hs}</span></div>${side(h)}</div>
    <p class="sub">${esc(date)}${g.venue ? ' · ' + esc(g.venue) : ''}</p>
    ${rankStrip(ranks?.days[g.date], g.teams, T, S, 'entering this game')}
    ${formStrip(g.form, g.teams, T, S, 'Entering this game')}
  </section>
  <nav class="jump sticky" aria-label="Sections">
    ${g.notable?.length ? '<a href="#notable" data-j>Notable</a>' : ''}${!V.team_sections.some(x => x.id === 'offensive') && g.story ? '<a href="#story" data-j>Story</a>' : ''}${g.wp?.length ? '<a href="#wp" data-j>Win prob.</a>' : ''}${L ? '<a href="#luck" data-j>Luck</a>' : ''}${FP ? '<a href="#fingerprint" data-j>Fingerprint</a>' : ''}${g.top?.wp?.length ? '<a href="#top" data-j>Top plays</a>' : ''}${V.team_sections.map(s => `<a href="#${s.id}" data-j>${esc(JUMP[s.id] || s.title)}</a>`).join('')}${V.breakdowns.length ? '<a href="#splits" data-j>Splits</a>' : ''}
    ${S.playerSections.map(s => `<a href="#${s.key}" data-j>${s.title}</a>`).join('')}${g.fourth.length ? '<a href="#fourth" data-j>4th downs</a>' : ''}
  </nav>
  ${g.story?.key && !state.neutral ? `<section class="card" id="decided"><h2>How It Was Decided</h2>${writeup(g.story.key, T, spool)}</section>` : ''}
  ${!V.team_sections.some(x => x.id === 'offensive') && g.story && !neutral ? `<section class="card" id="story"><h2>Game Story</h2>${[['offense', 'Offense'], ['defense', 'Defense']].map(([k, l]) => `<h3 class="sh">${l}</h3>` + [].concat(g.story[k] || []).map(x => `${writeup(x, T, spool)}${x.quote ? `<blockquote class="qt"><p>“${esc(x.quote)}”</p><span>The takeaway</span></blockquote>` : ''}`).join('')).join('')}</section>` : ''}
  ${notable}
  ${g.wp?.length ? `<section class="card" id="wp">
    <h2>Win Probability</h2>
    <div class="csum">${spark(g.wp, { color: T[h]?.color })} <span class="dim">${as === hs ? '' : `${esc(nm(as > hs ? h : a))}’ best chance was ${Math.round(100 * (as > hs ? Math.max(...g.wp.map(x => x[1])) : 1 - Math.min(...g.wp.map(x => x[1]))))}%`}${g.top?.wp?.[0] ? ` · biggest swing ${esc(g.top.wp[0].team)} +${(g.top.wp[0].v * 100).toFixed(0)}%` : ''}</span></div>
    <div class="chart" id="wpc"></div>
    <p class="note">${esc(nm(h))} above the line, ${esc(nm(a))} below. Numbered dots are the three biggest swings, listed first under Top plays. ${esc(S.wpNote)}</p>
  </section>` : ''}
  ${luck}
  ${FP ? `<section class="card" id="fingerprint">
    <h2>Percentile Fingerprint</h2>
    <div class="csum">${spokes(FP.offense.values[0], FP.defense.values[1], a, h)}${spokes(FP.offense.values[1], FP.defense.values[0], h, a)}${deciderSummary(DM, FP.offense.axes, true)}</div>
    ${FS ? `<div class="seg fpseg" role="tablist" aria-label="Fingerprint view"><button role="tab" aria-selected="true" aria-controls="fp-gm" id="t-fpgm">This game</button><button role="tab" aria-selected="false" aria-controls="fp-ss" id="t-fpss">Season</button></div>` : ''}
    <div id="fp-gm" role="tabpanel" aria-labelledby="t-fpgm">
      ${fpMatchupHTML(a, h, T, 'fpg', dnotes)}
      ${dnote}
      ${proeLine ? `<p class="note">Pass rate over expected: ${proeLine}.</p>` : ''}
      <p class="note">How each offense played in this game, laid over the defense across from it (dashed). Every spoke is a percentile against all ${esc(pool)}, and further out is better for that unit (on defense, further out means allowing less). An offense and the defense it faced share the same plays, so the two shapes ${S.id === 'nba' ? 'roughly ' : ''}mirror each other around the dashed middle ring: whichever reaches further won that spoke.</p>
    </div>
    ${FS ? `<div id="fp-ss" role="tabpanel" aria-labelledby="t-fpss" hidden>
      ${fpMatchupHTML(a, h, T, 'fps')}
      <p class="note">Each team's season through ${esc(g.week_label)}, this game included: each offense laid over the other team's defense (dashed). Where the solid shape reaches past the dashed one the offense has the edge; where the dashed one reaches further the defense does. Ranks are among all teams${neutral ? ', neutral situations' : ''}.${DM.length ? ' Red marks the same factors that decided this game, so you can see whether the season numbers saw them coming.' : ''}</p>
    </div>` : ''}
    ${fpLegend(S)}
  </section>` : ''}
  ${g.top?.wp?.length ? `<section class="card" id="top">
    <h2>${g.top.epa ? 'Top Plays' : 'Biggest Swings'}</h2>
    ${g.top.epa ? `<div class="seg" role="tablist" aria-label="Rank plays by"><button role="tab" aria-selected="false" aria-controls="tp-epa" id="t-epa">By EPA</button><button role="tab" aria-selected="true" aria-controls="tp-wp" id="t-wp">By win probability</button></div>` : ''}
    <div id="tp-wp" role="tabpanel" aria-labelledby="t-wp">${top(g.top.wp, 'wp')}</div>
    ${g.top.epa ? `<div id="tp-epa" role="tabpanel" aria-labelledby="t-epa" hidden>${top(g.top.epa, 'epa')}</div>` : ''}
    <p class="note">${g.top.epa ? 'The ten plays that moved expected points or win probability the most' : `The ten ${esc(S.swingWord || 'baskets')} that moved win probability the most`}, credited to the team they helped.${g.top.epa ? '' : ' The score shown is after the play, away team first.'}</p>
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
  if (FP) {
    const one = k => ({ offense: { axes: FP.offense.axes, values: [FP.offense.values[k]] }, defense: { axes: FP.defense.axes, values: [FP.defense.values[k]] } });
    fpMatchupDraw(a, h, T, { [a]: one(0), [h]: one(1) }, S.fpGroups, 'fpg', DM, 'Decided the game');
    if (FS) fpMatchupDraw(a, h, T, FS, S.fpGroups, 'fps', DM, 'Decided the game');
  }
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
