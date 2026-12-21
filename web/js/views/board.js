import { esc, fmt, updatedText, shortName } from '../format.js';
import { get, badge, H, seasonOpts, seasonName, staleBanner } from '../ui.js';

export async function board(ctx, season, week) {
  const { sport, S, info, app } = ctx;
  const idx = await get(`data/${sport}/${season}/index.json`);
  if (idx.days) return dayBoard(ctx, season, idx, week);
  const wk = idx.weeks.find(w => w.week === week) || idx.weeks.find(w => w.week === idx.current_week) || idx.weeks[0];
  document.title = `${S.name} ${wk.label} · Box Score Lab`;
  const finals = wk.games.filter(g => g.status === 'final').length;
  // College: filter the week by conference.
  const confs = [...new Set(Object.values(idx.teams).filter(t => t.fbs && t.conf).map(t => t.conf))].sort();
  let conf = '';
  try { conf = localStorage.getItem('bsl-conf') || ''; } catch (_) { /* private mode */ }
  if (!confs.includes(conf)) conf = '';

  app.innerHTML = `
  <section class="hero">
    <h1>${esc(S.name)} ${esc(wk.label)}</h1>
    <p>${wk.dates ? esc(wk.dates) + ' · ' : ''}${finals ? `${finals} of ${wk.games.length} games final` : `${wk.games.length} games scheduled`} · ${esc(updatedText(idx.updated))}</p>
    <div class="controls">
      <label for="season" style="color:#b9c3d3">Season</label>
      <select id="season">${seasonOpts(ctx.S, ctx.info.seasons, season)}</select>
      ${confs.length ? `<label for="conf" style="color:#b9c3d3">Conference</label><select id="conf"><option value="">All games</option>${confs.map(c => `<option ${c === conf ? 'selected' : ''}>${esc(c)}</option>`).join('')}</select>` : ''}
    </div>
    <nav class="weeks" aria-label="Weeks">${idx.weeks.map(w =>
      `<a href="${H.board(sport, season, w.week)}" ${w.week === wk.week ? 'aria-current="page"' : ''}>${esc(w.label.replace('Week ', 'Wk '))}</a>`).join('')}</nav>
  </section>
  ${staleBanner(idx.updated)}
  ${wk.leaders ? leaders(sport, season, wk, idx.teams) : ''}
  <div class="games">${wk.games.map(g => card(sport, g, idx.teams)).join('')}</div>`;
  const conf_ = document.getElementById('conf');
  const filter = () => {
    const c = conf_?.value || '';
    try { localStorage.setItem('bsl-conf', c); } catch (_) { /* private mode */ }
    app.querySelectorAll('.games > *').forEach((el, i) => {
      const g = wk.games[i];
      el.hidden = !!c && idx.teams[g.away]?.conf !== c && idx.teams[g.home]?.conf !== c;
    });
  };
  if (conf_) { conf_.onchange = filter; filter(); }

  document.getElementById('season').onchange = e => { location.hash = `${sport}-${e.target.value}`; };
  centerChip(app.querySelector('.weeks [aria-current]'));
}

function leaders(sport, season, wk, teams, title) {
  return `<section class="wl">
    <h2>${esc(title || wk.label + ' Leaders')}</h2>
    <div class="wlg">${wk.leaders.map(l => `<div class="wlc"><h3>${esc(l.label)}${l.min ? `<small>${esc(l.min)}</small>` : ''}</h3><ol>${l.rows.map(r => `
      <li><a href="${r.pid ? H.player(sport, season, r.pid) : H.game(sport, r.game)}">${badge(r.team, teams, 'sm')}<span class="nm" title="${esc(r.name)}">${esc(shortName(r.name))}</span><b>${esc(fmt(r.v, l.fmt))}</b></a></li>`).join('')}</ol></div>`).join('')}
    </div></section>`;
}

// Daily sports (NBA): one date at a time, with that day's top player-games.
function dayBoard(ctx, season, idx, date) {
  const { sport, S, app } = ctx;
  const days = idx.days;
  const i0 = days.findIndex(d => d.date === date);
  const i = i0 >= 0 ? i0 : Math.max(0, days.findIndex(d => d.date === idx.current_day));
  const day = days[i];
  const finals = day.games.filter(g => g.status === 'final').length;
  document.title = `${S.name} ${day.short} · Box Score Lab`;
  const step = (j, txt, lbl) => days[j] ? `<a class="dstep" href="${H.board(sport, season, days[j].date)}" aria-label="${lbl}">${txt}</a>` : `<span class="dstep off">${txt}</span>`;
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
  ${day.leaders ? leaders(sport, season, day, idx.teams, `${day.short} Leaders`).replace('class="wl"', 'class="wl wide"') : finals ? '' : '<p class="note wl">Leaders appear here once games go final.</p>'}
  <div class="games">${day.games.map(g => card(sport, g, idx.teams)).join('')}</div>`;
  document.getElementById('season').onchange = e => { location.hash = `${sport}-${e.target.value}`; };
  document.getElementById('dpick').onchange = e => {
    const v = e.target.value;
    // nearest day with games on or after the pick (else the last one)
    const d = days.find(x => x.date >= v) || days.at(-1);
    location.hash = H.board(sport, season, d.date).slice(1);
  };
  centerChip(app.querySelector('.days [aria-current]'));
}

export function card(sport, g, teams) {
  const fin = g.status === 'final';
  const P = !fin && g.proj;
  const wp = t => P ? (t === g.home ? P.wp_h : 1 - P.wp_h) : null;
  const row = (t, s, o) => `<div class="row ${fin && s < o ? 'lose' : ''}">${badge(t, teams)}<span class="nm">${esc(teams[t]?.city ?? '')} ${esc(teams[t]?.name ?? t)}</span>${P ? `<span class="wpc ${wp(t) >= 0.5 ? 'fav' : ''}">${Math.round(100 * wp(t))}%</span><span class="sc proj" title="Projected score">${Math.round(t === g.home ? P.h : P.a)}</span>` : `<span class="sc">${s ?? ''}</span>`}</div>`;
  const when = g.iso ? new Date(g.iso) : new Date(`${g.date}T${g.time || '12:00'}:00-05:00`);
  const day = when.toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' });
  const status = fin ? `<b>Final${g.ot ? '/OT' : ''}</b>` : `${day}${g.time ? ' · ' + when.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' }) : ''}`;
  const href = g.stats ? H.game(sport, g.id) : g.preview ? H.preview(sport, g.id) : null;
  const more = g.stats ? 'Box score ›' : g.preview ? 'Preview ›' : fin ? day : '';
  const body = `${row(g.away, g.away_score, g.home_score)}${row(g.home, g.home_score, g.away_score)}
    <div class="meta"><span>${status}</span><span>${more}</span></div>`;
  return href ? `<a class="game" href="${href}">${body}</a>` : `<div class="game">${body}</div>`;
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
