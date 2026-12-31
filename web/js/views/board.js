import { esc, fmt, updatedText, shortName } from '../format.js';
import { SPORTS } from '../sports/index.js';
import { get, NotFound, badge, H, seasonOpts, seasonName, staleBanner } from '../ui.js';
import { isFav } from '../favs.js';
import { bindCheering, cheering, loadGuide } from './rooting.js';

export async function board(ctx, season, week) {
  const { sport, S, app } = ctx;
  ctx.season = season;
  const [idx, guide] = await Promise.all([get(`data/${sport}/${season}/index.json`), loadGuide(ctx, season)]);
  if (idx.days) return dayBoard(ctx, season, idx, week, guide);
  if (week && !idx.weeks.some(w => w.week === week)) throw new NotFound('No games here', `The ${season} ${S.name} season has no games for that link.`);
  const wk = idx.weeks.find(w => w.week === week) || idx.weeks.find(w => w.week === idx.current_week) || idx.weeks[0];
  document.title = `${S.name} ${wk.label} · Box Score Lab`;
  const finals = wk.games.filter(g => g.status === 'final').length;
  const ranks = idx.rankings?.ranks || {};
  const rankedPoll = Object.keys(ranks).length ? idx.rankings.poll : null;
  // College: filter the week to the Top 25 or one conference.
  const confs = [...new Set(Object.values(idx.teams).filter(t => t.fbs && t.conf).map(t => t.conf))].sort();
  let conf = '';
  try { conf = localStorage.getItem('bsl-conf') || ''; } catch (_) { /* private mode */ }
  if (!confs.includes(conf) && !(conf === 'top25' && rankedPoll)) conf = '';
  const isTop = g => ranks[g.away] || ranks[g.home];

  // Group the week's games: NFL by kickoff slot, college by Top 25 then the rest.
  let groups;
  if (confs.length) {
    const top = wk.games.filter(isTop), rest = wk.games.filter(g => !isTop(g));
    groups = top.length && rankedPoll ? [[`${rankedPoll} Top 25`, top], ['Other games', rest]] : [['', wk.games]];
  } else {
    const slots = new Map();
    for (const g of [...wk.games].sort((a, b) => when(a) - when(b))) {
      const k = slotLabel(g);
      if (!slots.has(k)) slots.set(k, []);
      slots.get(k).push(g);
    }
    groups = [...slots];
  }

  app.innerHTML = `
  <section class="hero">
    <h1>${esc(S.name)} ${esc(wk.label)}</h1>
    <p>${wk.dates ? esc(wk.dates) + ' · ' : ''}${finals ? `${finals} of ${wk.games.length} games final` : `${wk.games.length} games scheduled`} · ${esc(updatedText(idx.updated))}</p>
    <div class="controls">
      <label for="season" style="color:#b9c3d3">Season</label>
      <select id="season">${seasonOpts(ctx.S, ctx.info.seasons, season)}</select>
      ${confs.length ? `<label for="conf" style="color:#b9c3d3">Show</label><select id="conf"><option value="">All games</option>${rankedPoll ? `<option value="top25" ${conf === 'top25' ? 'selected' : ''}>${rankedPoll} Top 25</option>` : ''}${confs.map(c => `<option ${c === conf ? 'selected' : ''}>${esc(c)}</option>`).join('')}</select>` : ''}
    </div>
    <nav class="weeks" aria-label="Weeks">${idx.weeks.map(w =>
      `<a href="${H.board(sport, season, w.week)}" ${w.week === wk.week ? 'aria-current="page"' : ''}>${esc(w.label.replace('Week ', 'Wk '))}</a>`).join('')}</nav>
  </section>
  ${staleBanner(idx.updated)}
  ${cheering(ctx, guide, wk, wk.week, idx.teams, statusText)}
  ${topGames(sport, wk, idx.teams, ranks)}
  ${tileLegend(sport, wk.games)}
  ${groups.map(([label, gs]) => `<section class="ggrp">${label ? `<h2 class="gh2">${esc(label)}</h2>` : ''}
    <div class="games">${gs.map(g => card(sport, g, idx.teams, ranks)).join('')}</div></section>`).join('')}
  ${rankedPoll && confs.length ? `<p class="note">Ranks are the latest ${esc(idx.rankings.headline || rankedPoll + ' rankings')}.</p>` : ''}
  ${wk.leaders ? leaders(sport, season, wk, idx.teams) : ''}`;

  const conf_ = document.getElementById('conf');
  const filter = () => {
    const c = conf_?.value || '';
    try { localStorage.setItem('bsl-conf', c); } catch (_) { /* private mode */ }
    app.querySelectorAll('.games > [data-g]').forEach(el => {
      const g = wk.games.find(x => x.id === el.dataset.g);
      el.hidden = c === 'top25' ? !isTop(g) : !!c && idx.teams[g.away]?.conf !== c && idx.teams[g.home]?.conf !== c;
    });
    app.querySelectorAll('.ggrp').forEach(s => { s.hidden = !s.querySelector('.games > [data-g]:not([hidden])'); });
  };
  if (conf_) { conf_.onchange = filter; filter(); }
  bindLeaders(app);
  bindCheering(ctx, () => board(ctx, season, week));
  // another season: the same week there (bowls by name, since the number moves), if it has one
  document.getElementById('season').onchange = async e => {
    const y = +e.target.value, ws = (await get(`data/${sport}/${y}/index.json`).catch(() => null))?.weeks || [];
    const to = ws.find(w => w.label === wk.label) || ws.find(w => w.week === wk.week);
    location.hash = H.board(sport, y, to?.week).slice(1);
  };
  centerChip(app.querySelector('.weeks [aria-current]'));
}

// Top games: the three best and the three with the most riding on them, for the
// games still to come and for the finished ones (pipeline/top_games.py).
function topGames(sport, period, teams, ranks = {}) {
  const blocks = [['next', 'Games to watch'], ['done', 'Top results']].filter(([k]) => period.top?.[k] && (period.games.length > 1 || period.top[k].playoff?.length));
  if (!blocks.length) return '';
  const side = (g, t, s, o) => {
    const fin = g.status === 'final';
    return `<span class="tgt ${fin && s < o ? 'lose' : ''}">${badge(t, teams, 'sm')}${ranks[t] ? `<span class="trk">${ranks[t]}</span>` : ''}<span class="nm">${esc((sport === 'cfb' ? teams[t]?.city : teams[t]?.name) || t)}</span>${fin ? `<b>${s}</b>` : ''}</span>`;
  };
  const item = e => {
    const g = period.games.find(x => x.id === e.id);
    if (!g) return '';
    const href = g.stats ? H.game(sport, g.id) : g.preview ? H.preview(sport, g.id) : null;
    const why = e.lines ? e.lines.map(l => `<span>${l.t ? `<b>${esc(l.t)}</b> ` : ''}${esc(l.text)}</span>`).join('') : `<span>${esc(e.why)}</span>`;
    const body = `<span class="tgg">${side(g, g.away, g.away_score, g.home_score)}<i>${g.neutral ? 'vs' : '@'}</i>${side(g, g.home, g.home_score, g.away_score)}</span>
      <span class="tgw">${why}</span><span class="tgs">${esc(statusText(g))}${href ? ` · ${g.stats ? 'Box score' : 'Preview'} ›` : ''}</span>`;
    return `<li>${href ? `<a href="${href}">${body}</a>` : `<div>${body}</div>`}</li>`;
  };
  const list = (title, es, none) => !es ? '' : `<div class="tgc"><h3>${title}</h3>${es.length ? `<ol>${es.map(item).join('')}</ol>` : `<p class="note">${none}</p>`}</div>`;
  return blocks.map(([k, title]) => {
    const t = period.top[k];
    return `<section class="topg"><h2 class="gh2">${title}</h2><div class="tgrid">
      ${period.games.length > 1 ? list('Best overall: teams and stakes', t.both, 'No game here has both.') : ''}
      ${period.games.length > 1 ? list(k === 'next' ? 'Best games' : 'Best games played', t.best, 'No games to rank here.') : ''}
      ${list('Biggest playoff implications', t.playoff, 'No game here moves the playoff picture much.')}</div></section>`;
  }).join('');
}

// Leaders: every list shows its top 5; one button opens all of them.
function leaders(sport, season, wk, teams, title) {
  const n = Math.max(...wk.leaders.map(l => l.rows.length));
  return `<section class="wl">
    <div class="wlh"><h2>${esc(title || wk.label + ' Leaders')}</h2>${n > 5 ? `<button class="toggle wlmore" aria-expanded="false">Show all ${n}</button>` : ''}</div>
    <div class="wlg">${wk.leaders.map(l => `<div class="wlc"><h3>${esc(l.label)}${l.min ? `<small>${esc(l.min)}</small>` : ''}</h3><ol>${l.rows.map(r => `
      <li><a href="${r.pid ? H.player(sport, season, r.pid) : H.game(sport, r.game)}">${badge(r.team, teams, 'sm')}<span class="nm" title="${esc(r.name)}">${esc(shortName(r.name))}</span><b>${esc(fmt(r.v, l.fmt))}</b></a></li>`).join('')}</ol></div>`).join('')}
    </div></section>`;
}
function bindLeaders(app) {
  app.querySelectorAll('.wlmore').forEach(b => {
    const label = b.textContent;
    b.addEventListener('click', () => {
      const wl = b.closest('.wl'), open = !wl.classList.contains('all');
      wl.classList.toggle('all', open);
      b.setAttribute('aria-expanded', open);
      b.textContent = open ? 'Show top 5' : label;
    });
  });
}

// Daily sports (NBA): one date at a time, with that day's top player-games.
function dayBoard(ctx, season, idx, date, guide) {
  const { sport, S, app } = ctx;
  const days = idx.days;
  const i0 = days.findIndex(d => d.date === date);
  if (date && i0 < 0) throw new NotFound('No games here', `There are no ${S.name} games on ${date} in the ${seasonName(S, season)} season.`);
  const i = i0 >= 0 ? i0 : Math.max(0, days.findIndex(d => d.date === idx.current_day));
  const day = days[i];
  const finals = day.games.filter(g => g.status === 'final').length;
  document.title = `${S.name} ${day.short} · Box Score Lab`;
  const step = (j, txt, lbl) => days[j] ? `<a class="dstep" href="${H.board(sport, season, days[j].date)}" aria-label="${lbl}">${txt}</a>` : `<span class="dstep off">${txt}</span>`;
  const games = [...day.games].sort((a, b) => when(a) - when(b));
  app.innerHTML = `
  <section class="hero">
    <h1>${esc(S.name)} · ${esc(day.label)}</h1>
    <p>${finals ? `${finals} of ${day.games.length} games final` : `${day.games.length} game${day.games.length === 1 ? '' : 's'} scheduled`} · ${esc(updatedText(idx.updated))}</p>
    <div class="controls">
      <label for="season" style="color:#b9c3d3">Season</label>
      <select id="season">${seasonOpts(S, ctx.info.seasons, season)}</select>
      <label for="dpick" style="color:#b9c3d3">Date</label>
      <input type="date" id="dpick" value="${day.date}" min="${days[0].date}" max="${days.at(-1).date}">
    </div>
    <div class="dnav">${step(i - 1, '‹', 'Previous day')}
    <nav class="weeks days" aria-label="Days">${days.map(d =>
      `<a href="${H.board(sport, season, d.date)}" ${d === day ? 'aria-current="page"' : ''}${d.date === idx.current_day ? ' class="today"' : ''}><small>${esc(d.dow)}</small>${esc(d.short)}</a>`).join('')}</nav>
    ${step(i + 1, '›', 'Next day')}</div>
  </section>
  ${staleBanner(idx.updated)}
  ${cheering(ctx, guide, day, day.date, idx.teams, statusText)}
  ${topGames(sport, day, idx.teams)}
  ${tileLegend(sport, games)}
  <section class="ggrp"><div class="games">${games.map(g => card(sport, g, idx.teams)).join('')}</div></section>
  ${day.leaders ? leaders(sport, season, day, idx.teams, `${day.short} Leaders`).replace('class="wl"', 'class="wl wide"') : finals ? '' : '<p class="note wl">Leaders appear here once games go final.</p>'}`;
  bindLeaders(app);
  bindCheering(ctx, () => board(ctx, season, date));
  // another season: the same calendar day there, or the nearest one with games
  document.getElementById('season').onchange = async e => {
    const y = +e.target.value, ds = (await get(`data/${sport}/${y}/index.json`).catch(() => null))?.days || [];
    const want = +new Date(`${+day.date.slice(0, 4) + y - season}${day.date.slice(4)}T12:00:00`);
    const gap = d => Math.abs(new Date(d.date + 'T12:00:00') - want);
    const to = ds.reduce((m, d) => !m || gap(d) < gap(m) ? d : m, null);
    location.hash = H.board(sport, y, to?.date).slice(1);
  };
  document.getElementById('dpick').onchange = e => {
    const v = e.target.value;
    // nearest day with games on or after the pick (else the last one)
    const d = days.find(x => x.date >= v) || days.at(-1);
    location.hash = H.board(sport, season, d.date).slice(1);
  };
  centerChip(app.querySelector('.days [aria-current]'));
}

/* ---------- game times ----------
   Schedules give Eastern wall-clock times (or a full timestamp). */
function etWall(date, time) {
  for (const off of ['-05:00', '-04:00']) {
    const d = new Date(`${date}T${time}:00${off}`);
    const hm = new Intl.DateTimeFormat('en-GB', { timeZone: 'America/New_York', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).format(d);
    if (hm === time) return d;
  }
  return new Date(`${date}T${time}:00-05:00`);
}
export function when(g) {
  if (g.iso) return new Date(g.iso.length <= 17 ? g.iso.replace('Z', ':00Z') : g.iso);
  return g.time ? etWall(g.date, g.time) : new Date(`${g.date}T12:00:00`);
}
const dayDiff = d => { const a = new Date(d); a.setHours(0, 0, 0, 0); const b = new Date(); b.setHours(0, 0, 0, 0); return Math.round((a - b) / 864e5); };
const clock = d => d.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' });
// "Final", "Final/OT", "Tonight 8:15 PM", "Tomorrow 1:00 PM", "Sat 1:00 PM", "Sat, Jan 2 · 1:00 PM"
export function statusText(g) {
  if (g.status === 'final') return `Final${g.so ? '/SO' : g.ot ? '/OT' : ''}`;
  const d = when(g), timed = !!(g.time || (g.iso && g.iso.length > 10));
  const n = dayDiff(d);
  const t = timed ? clock(d) : 'TBD';
  if (n === 0) return `${timed && d.getHours() >= 17 ? 'Tonight' : 'Today'} ${t}`;
  if (n === 1) return `Tomorrow ${t}`;
  if (n > 1 && n < 7) return `${d.toLocaleDateString(undefined, { weekday: 'short' })} ${t}`;
  return `${d.toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' })} · ${t}`;
}
function slotLabel(g) {
  const d = when(g);
  const day = d.toLocaleDateString(undefined, { weekday: 'long', month: 'short', day: 'numeric' });
  return g.time || g.iso ? `${day} · ${clock(d)}` : day;
}

// The model's lean against the betting line (nflverse spread: positive = home favoured).
function lean(g) {
  const P = g.proj;
  if (!P || g.spread == null || g.status === 'final') return '';
  const edge = (P.h - P.a) - g.spread;
  const hl = -g.spread, al = g.spread;
  const sg = x => x === 0 ? 'PK' : (x > 0 ? '+' : '−') + Math.abs(x);
  const lineTxt = g.spread === 0 ? 'Pick’em' : g.spread > 0 ? `${g.home} ${sg(hl)}` : `${g.away} ${sg(al)}`;
  const pick = Math.abs(edge) < 1.5 ? null : edge > 0 ? `${g.home} ${sg(hl)}` : `${g.away} ${sg(al)}`;
  const model = Math.abs(P.h - P.a) < 0.05 ? 'toss-up' : P.h >= P.a ? `${g.home} by ${(P.h - P.a).toFixed(1)}` : `${g.away} by ${(P.a - P.h).toFixed(1)}`;
  return `<div class="ln" title="Line ${esc(lineTxt)}; model ${esc(model)}"><span>Line ${esc(lineTxt)}</span>${pick ? `<span class="lean">Model leans ${esc(pick)}</span>` : '<span class="lean even">Model agrees</span>'}</div>`;
}

// Each team's deserved-to-win share as shown, away first; the two always add to 100.
const shares = g => { const a = Math.round(100 * g.deserved[0]); return [a, 100 - a]; };

// Tile colours for finished games, from the winner's deserved-to-win share.
// A lopsided score is never a toss-up: it goes to whichever side of 50% it fell on.
const LOPSIDED = { nfl: 17, cfb: 21, nba: 20, nhl: 4 };
// A good game: within one score in football, 6 points in the NBA, a goal in the NHL, or any overtime.
const CLOSE = { nfl: 8, cfb: 8, nba: 6, nhl: 1 };
const VERDICTS = [['easy', 'Blowout, easily deserved to win'], ['toss', 'Great game, toss up'], ['mix', 'Good game, but winner didn’t deserve it'], ['stole', 'Winner didn’t deserve to win']];
function verdict(sport, g) {
  if (g.status !== 'final' || !g.deserved) return '';
  const m = g.away_score - g.home_score;
  if (!m) return 'toss';
  const w = shares(g)[m > 0 ? 0 : 1];
  if (Math.abs(m) >= LOPSIDED[sport]) return w >= 50 ? 'easy' : 'stole';
  if (w >= 40) return w >= 70 ? 'easy' : 'toss';
  return g.ot || g.so || Math.abs(m) <= CLOSE[sport] ? 'mix' : 'stole';
}
export function tileLegend(sport, games) {
  return games.some(g => verdict(sport, g)) ? `<ul class="vkey" aria-label="Tile colors">${VERDICTS.map(([k, l]) => `<li class="v-${k}">${l}</li>`).join('')}</ul>` : '';
}

// Finished games: the luck meter in small, each team's share of games played like this one.
function deserved(sport, g, teams) {
  if (g.status !== 'final' || !g.deserved) return '';
  const [a, h] = shares(g);
  const seg = (t, w) => `<i style="width:${w}%;background:${esc(teams[t]?.color || '#666')}"></i>`;
  const label = VERDICTS.find(([k]) => k === verdict(sport, g))[1];
  return `<div class="dsv" role="img" aria-label="Deserved to win: ${esc(g.away)} ${a}%, ${esc(g.home)} ${h}%. ${label}"><small>Deserved to win</small>
    <span class="${a > h ? 'up' : ''}">${a}%</span><div>${seg(g.away, a)}${seg(g.home, h)}</div><span class="${h > a ? 'up' : ''}">${h}%</span></div>`;
}

export function card(sport, g, teams, ranks = {}) {
  const fin = g.status === 'final';
  const P = !fin && g.proj;
  const wp = t => P ? (t === g.home ? P.wp_h : 1 - P.wp_h) : null;
  const nm = t => `<span class="nm">${ranks[t] ? `<span class="trk">${ranks[t]}</span>` : ''}<span class="ct">${esc(teams[t]?.city ?? (t === 'TBD' ? 'To be decided' : t))}</span> <span class="tn">${esc(teams[t]?.name ?? '')}</span>${isFav(sport, t) ? ' <span class="fstar" title="Favorite team">★</span>' : ''}</span>`;
  const row = (t, s, o) => `<div class="row ${fin && s < o ? 'lose' : fin && s > o ? 'win' : ''}">${badge(t, teams)}${nm(t)}${P ? `<span class="wpc ${wp(t) >= 0.5 ? 'fav' : ''}">${Math.round(100 * wp(t))}%</span><span class="sc proj" title="Projected score">${(t === g.home ? P.h : P.a).toFixed(SPORTS[sport].projDec || 0)}</span>` : `<span class="sc">${s ?? ''}</span>`}</div>`;
  const bar = P ? `<div class="wpb" role="img" aria-label="Win chance: ${esc(g.away)} ${Math.round(100 * wp(g.away))}%, ${esc(g.home)} ${Math.round(100 * wp(g.home))}%"><i style="width:${(100 * wp(g.away)).toFixed(1)}%;background:${esc(teams[g.away]?.color || '#888')}"></i><i style="background:${esc(teams[g.home]?.color || '#444')}"></i></div>` : '';
  const href = g.stats ? H.game(sport, g.id) : g.preview ? H.preview(sport, g.id) : null;
  const more = g.stats ? 'Box score ›' : g.preview ? 'Preview ›' : '';
  const bowl = g.bowl ? `<div class="bowl">${esc(g.bowl.replace('College Football Playoff', 'CFP'))}</div>` : '';
  const top = bowl || P ? `<div class="ctop">${bowl}${P ? '<span class="pjl">Projected</span>' : ''}</div>` : '';
  const body = `${top}${row(g.away, g.away_score, g.home_score)}${row(g.home, g.home_score, g.away_score)}${bar}${lean(g)}
    <div class="meta"><span class="${fin ? 'fin' : ''}">${esc(statusText(g))}</span><span>${more}</span></div>${deserved(sport, g, teams)}`;
  const v = verdict(sport, g);
  const cls = `game ${sport}${P ? ' sched' : ''}${v ? ` v-${v}` : ''}`;
  return href ? `<a class="${cls}" href="${href}" data-g="${esc(g.id)}">${body}</a>` : `<div class="${cls}" data-g="${esc(g.id)}">${body}</div>`;
}

// nflverse spread_line: positive means the home team is favoured.
export function line(g) {
  if (g.spread == null) return '';
  const fav = g.spread > 0 ? g.home : g.away;
  const sp = Math.abs(g.spread);
  return `${sp === 0 ? 'Pick’em' : `${fav} −${sp}`}${g.total != null ? ` · O/U ${g.total}` : ''}`;
}

// Scroll a chip row so the current chip sits in the middle (without moving the page).
function centerChip(a) {
  const nav = a?.parentElement;
  if (!nav) return;
  nav.scrollLeft = a.offsetLeft - nav.offsetLeft - (nav.clientWidth - a.offsetWidth) / 2;
}
