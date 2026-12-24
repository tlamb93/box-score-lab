import { esc, fmt, chip } from '../format.js';
import { pairTeams, get, teamLogs, badge, H, crumbs, state, toolbar, bindToolbar, teamName, fpLegend, fpMatchupHTML, fpMatchupDraw, formStrip, standLine } from '../ui.js';
import { line } from './board.js';
import { pills, res } from '../collapse.js';


export async function preview(ctx, id) {
  const { sport, app, S } = ctx;
  const RT = S.rate;
  const season = id.slice(0, 4);
  const [idx, data, pl, pvs] = await Promise.all([get(`data/${sport}/${season}/index.json`), get(`data/${sport}/${season}/teams.json`),
    get(`data/${sport}/${season}/players.json`), get(`data/${sport}/${season}/previews.json`).catch(() => ({}))]);
  const wk = (idx.days || idx.weeks).find(w => w.games.some(x => x.id === id));
  const g = wk?.games.find(x => x.id === id);
  if (!g) throw new Error(`no game ${id}`);
  const [a, h] = [g.away, g.home];
  const T = pairTeams(idx.teams, a, h);
  const logs = Object.fromEntries(await Promise.all([a, h].map(async t => [t, await teamLogs(sport, season, t, pl).catch(() => ({}))])));
  document.title = `${a} @ ${h} preview · ${wk.label} · Box Score Lab`;
  const V = t => { const x = data.teams[t]?.sections; return (x && (x[state.neutral && x.neutral ? 'neutral' : 'all'])) || []; };
  const row = (t, sec, key) => V(t).find(s => s.title === sec)?.rows.find(r => r.key === key);
  const cell = r => r ? `${chip(r.cell, r.fmt)}${r.cell.rank ? `<span class="rank">#${r.cell.rank}</span>` : ''}` : '–';
  const when = g.iso ? new Date(g.iso) : new Date(`${g.date}T${g.time || '12:00'}:00-05:00`);

  const matchup = (o, d) => `<section class="card">
    <h2 class="tm mu">${badge(o, T)} ${esc(T[o]?.name)} offense <span class="dim vs">vs</span> ${badge(d, T)} ${esc(T[d]?.name)} defense</h2>
    <table class="cmp"><thead><tr><th class="lbl"></th><th>${badge(o, T)}<br><span class="dim">offense</span></th><th>${badge(d, T)}<br><span class="dim">allows</span></th></tr></thead><tbody>
    ${S.previewMatch.map(([k, dk]) => { const r = row(o, 'Offense', k); return r ? `<tr><td class="lbl ${r.indent ? 'ind' : ''}">${esc(r.label)}</td><td>${cell(r)}</td><td>${cell(row(d, 'Defense', dk))}</td></tr>` : ''; }).join('')}
    </tbody></table></section>`;

  const form = t => {
    const gs = (data.teams[t]?.games || []).slice(-3);
    return `<div><h3 class="sh">${badge(t, T, 'sm')} ${esc(T[t]?.name)} · ${esc(data.teams[t]?.record || '')}</h3>
      <div class="scroll"><table class="pt fm"><thead><tr><th class="lbl">Last 3</th><th>Result</th><th>Off</th><th>Def</th><th>Net</th></tr></thead><tbody>
      ${gs.map(x => `<tr><td class="lbl"><a href="${H.game(sport, x.game)}">${esc(S.gameLabel(x))} ${x.home ? 'vs' : '@'} ${esc(x.opp)}</a></td><td>${x.us > x.them ? 'W' : x.us < x.them ? 'L' : 'T'} ${x.us}–${x.them}</td><td>${fmt(x.off, RT.fmt)}</td><td>${fmt(x.def, RT.fmt)}</td><td><b class="${x.off - x.def >= 0 ? 'ok' : 'no'}">${x.off == null || x.def == null ? '–' : fmt(x.off - x.def, RT.fmt === 'epa' ? 'epa' : 'signed1')}</b></td></tr>`).join('')}
      </tbody></table></div></div>`;
  };

  const key = t => {
    const lines = S.keyPlayers(logs[t], pl);
    return `<div><h3 class="sh">${badge(t, T, 'sm')} ${esc(T[t]?.name)}</h3><ul class="kp">${lines.map(([pid, txt]) =>
      `<li><a href="${H.player(sport, season, pid)}">${esc(pl.players[pid]?.name || pid)}</a> <span class="dim">${esc(pl.players[pid]?.pos || '')}</span><br><span>${esc(txt)}</span></li>`).join('')}</ul></div>`;
  };

  const fps = Object.fromEntries([a, h].map(t => { const f = data.teams[t]?.fp; return [t, f?.[state.neutral && f?.neutral ? 'neutral' : 'all']]; }));
  const PV = pvs[id];
  const prediction = PV?.pred ? predictCard(PV.pred, pvs._model, { a, h, T, S, g, row }) : '';
  const scout = t => `<div><h3 class="sh">${badge(t, T, 'sm')} ${esc(T[t]?.name)}</h3>
    <p class="sw-h ok">Strengths</p><p class="lede">${esc(PV[t].strengths)}</p>
    <p class="sw-h no">Weaknesses</p><p class="lede">${esc(PV[t].weaknesses)}</p></div>`;
  const scouting = PV?.[a] && PV?.[h] ? `<section class="card"><h2>Strengths &amp; Weaknesses</h2><div class="two">${scout(a)}${scout(h)}</div>
    <p class="note">Season-to-date ranks among all teams, all plays. Each team's strengths and weaknesses are matched against the other team's corresponding unit.</p></section>` : '';

  app.innerHTML = `
  <section class="gh">
    ${crumbs([[ctx.S.name, H.board(sport, season)], [wk.short || wk.label, H.board(sport, season, wk.date || wk.week)], ['Preview']])}
    <div class="score">${[a, '@', h].map(t => t === '@' ? `<div class="pts"><small>${esc(when.toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' }))}<br>${g.time ? esc(when.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' })) : ''}</small></div>`
      : `<a class="side" href="${H.team(sport, season, t)}">${badge(t, T, 'lg')}<span class="city">${esc(T[t]?.city)}</span><span class="tn">${esc(T[t]?.name)}</span>${standLine(t, T) || `<span class="city">${esc(data.teams[t]?.record || '')}</span>`}</a>`).join('')}</div>
    <p class="sub">Preview${g.venue ? ' · ' + esc(g.venue) : ''}${line(g) ? ' · ' + esc(line(g)) : ''}</p>
    ${formStrip(pvs[id]?.form, [a, h], T, S, 'Recent form')}
  </section>
  ${toolbar(`Season to date through ${data.through}, shaded by rank among all teams`, S.neutral !== false)}
  ${prediction}
  ${fps[a] && fps[h] ? `<section class="card" id="fingerprint"><h2>Fingerprint Matchups</h2>
    <div class="csum">${[[a, h], [h, a]].map(([o, d]) => { const ov = fps[o].offense.values[0], dv = fps[d].defense.values[0];
      return `<span class="ci">${badge(o, T, 'sm')} <span class="dim">offense ahead on</span> <b>${ov.filter((v, i) => v != null && dv[i] != null && v > dv[i]).length} of ${ov.length}</b> <span class="dim">spokes</span></span>`; }).join('')}</div>
    ${fpMatchupHTML(a, h, T, 'pfm')}
    <div><p class="note">Each team's season through ${esc(data.through)}: each offense laid over the defense it faces (dashed). Every spoke pairs an offensive stat with the defense's answer to it, and further out is better for both, so where the solid shape reaches past the dashed one the offense has the edge, and where the dashed one reaches further the defense does. Ranks are among all teams${state.neutral ? ', neutral situations' : ''}.</p></div>
    ${fpLegend(S)}</section>` : ''}
  ${scouting}
  <div id="body">
    ${matchup(a, h)}${matchup(h, a)}
    <section class="card" id="form"><h2>Recent Form</h2>
      <div class="csum">${[a, h].map(t => { const gs = (data.teams[t]?.games || []).filter(x => x.us != null).slice(-5);
        return `<span class="ci">${badge(t, T, 'sm')} <b>${esc(data.teams[t]?.record || '')}</b> ${pills(gs.map(x => res(x, sport === 'nhl')))}</span>`; }).join('')}</div>
      <div class="two">${form(a)}${form(h)}</div><p class="note">${esc(S.rateText || 'EPA per play')}: offense, defense allowed, and net (offense minus defense).</p></section>
    <section class="card"><h2>Key Players</h2><div class="two">${key(a)}${key(h)}</div><p class="note">${esc(S.keyNote)}</p></section>
  </div>`;
  if (fps[a] && fps[h]) fpMatchupDraw(a, h, T, fps, S.fpGroups, 'pfm');
  bindToolbar(() => preview(ctx, id));
}

// --- prediction --------------------------------------------------------------
const pctTxt = x => Math.round(100 * x) + '%';
const sgn = (x, d = 1) => (x > 0 ? '+' : x < 0 ? '−' : '±') + Math.abs(x).toFixed(d);
const confLabel = p => p < 0.55 ? 'Toss-up' : p < 0.65 ? 'Slight edge' : p < 0.75 ? 'Solid favorite' : p < 0.88 ? 'Strong favorite' : 'Heavy favorite';

function predictCard(P, M, { a, h, T, S, g, row }) {
  const nm = t => T[t]?.name || t;
  const dec = S.unitDec || 0;
  const ph = P.h, pa = P.a;
  const fav = P.wp_h >= 0.5 ? h : a, dog = fav === h ? a : h;
  const pf = Math.max(P.wp_h, 1 - P.wp_h);
  const by = Math.abs(P.margin);
  const unit = S.unit || 'points';
  const tm = P.teams;
  const ord = n => n + (n % 100 >= 11 && n % 100 <= 13 ? 'th' : ['th', 'st', 'nd', 'rd'][n % 10] || 'th');
  const rk = (x, k) => x[k] ? ` (${ord(x[k])} of ${x.of})` : '';
  const ca = T[a]?.color || '#666', ch = T[h]?.color || '#333';

  // track record in this confidence band
  const band = M?.buckets?.find(b => 100 * pf >= b.lo && 100 * pf < (b.hi === 100 ? 101 : b.hi));
  const track = M?.n ? `This season the model has picked <b>${M.right} of ${M.n}</b> winners (${pctTxt(M.right / M.n)}), missing the final margin by ${M.mae} ${S.unit || "points"} on average.${band?.n >= 8 ? ` When it gave a team ${band.lo}–${band.hi}% like this, that team won <b>${band.won} of ${band.n}</b> (${pctTxt(band.won / band.n)}).` : ''}` : 'Not enough games yet to grade the model this season.';

  // why: build each team's projection from its parts
  const half = P.parts.edge / 2;
  const avH = P.parts.avail_h || 0, avA = P.parts.avail_a || 0;
  const hasAv = Math.abs(avH) + Math.abs(avA) >= 0.1;
  const lineup = side => side > 0 ? avH / 2 - avA / 2 : avA / 2 - avH / 2;
  const build = (t, off, oppDef, side) => `<tr><td class="lbl">${esc(nm(t))}</td><td>${P.mu.toFixed(1)}</td><td>${sgn(off)}</td><td>${sgn(oppDef)}</td><td>${P.neutral ? '–' : sgn(side * half)}</td>${hasAv ? `<td>${sgn(lineup(side))}</td>` : ''}<td><b>${(side > 0 ? ph : pa).toFixed(1)}</b></td></tr>`;
  // recent form: how much recent games move each team versus its full-season rating
  const formTxt = [[a, P.parts.form_a || 0], [h, P.parts.form_h || 0]].filter(([, f]) => Math.abs(f) >= 0.5)
    .map(([t, f]) => `${nm(t)} have been ${f > 0 ? 'better' : 'worse'} lately than their season as a whole, worth ${Math.abs(f).toFixed(1)} ${unit} a game ${f > 0 ? 'more' : 'less'} than their full-season rating`);
  const avTxt = [[a, avA], [h, avH]].filter(([, v]) => Math.abs(v) >= 0.5)
    .map(([t, v]) => `${poss(nm(t))} expected lineup is ${Math.abs(v).toFixed(1)} ${unit} ${v > 0 ? 'stronger' : 'weaker'} than the one their ratings were built on`);
  const offGap = P.parts.home_off - P.parts.away_off;        // + favours home
  const defGap = P.parts.away_def - P.parts.home_def;        // + favours home (away defense worse)
  const sideOf = x => x >= 0 ? h : a;
  const drivers = [
    [Math.abs(offGap), `${nm(sideOf(offGap))} have the better offense by ${Math.abs(offGap).toFixed(1)} ${unit} a game${rk(tm[sideOf(offGap) === h ? 'h' : 'a'], 'rank_off')}`],
    [Math.abs(defGap), `${nm(sideOf(defGap))} have the better defense by ${Math.abs(defGap).toFixed(1)}${rk(tm[sideOf(defGap) === h ? 'h' : 'a'], 'rank_def')}`],
    [P.neutral ? 0 : Math.abs(P.parts.edge), P.neutral ? '' : `${S.homeWord || 'home field'} is worth ${P.parts.edge.toFixed(1)} to ${nm(h)}`],
  ].filter(x => x[1]).sort((x, y) => y[0] - x[0]);
  const whyTxt = `${nm(fav)} by ${by.toFixed(1)}: ${drivers.map(x => x[1]).join('; ')}.` +
    (formTxt.length ? ` Recent form: ${formTxt.join('; ')}.` : '') +
    (avTxt.length ? ` Availability: ${avTxt.join('; ')}.` : '') +
    ((offGap >= 0) !== (defGap >= 0) && Math.min(Math.abs(offGap), Math.abs(defGap)) > 1 ? ` It's a strength-on-strength game: one side scores better, the other defends better.` : '');

  // how it plays out
  const tdiff = P.total - P.lg_total;
  const tempo = Math.abs(tdiff) < 0.04 * P.lg_total ? `Expect about league-average scoring: ${P.total.toFixed(dec)} total ${unit} against a ${P.lg_total.toFixed(dec)} average.`
    : tdiff > 0 ? `Expect ${unit}: a projected ${P.total.toFixed(dec)} total, ${tdiff.toFixed(dec)} above the league average, with both offenses ${P.parts.home_off + P.parts.away_def > 0 && P.parts.away_off + P.parts.home_def > 0 ? 'in good spots' : 'getting help from the other defense'}.`
    : `Expect a grind: a projected ${P.total.toFixed(dec)} total, ${(-tdiff).toFixed(dec)} below the league average.`;
  const edges = (o, d) => (S.previewMatch || []).map(([k, dk]) => {
    const r = row(o, 'Offense', k), q = row(d, 'Defense', dk);
    const ro = r?.cell?.rank, rd = q?.cell?.rank;
    return ro && rd ? { label: r.label, ro, rd, e: rd - ro } : null;
  }).filter(Boolean).sort((x, y) => y.e - x.e);
  const ea = edges(a, h), eh = edges(h, a);
  const best = (t, list, skip) => { const x = list.find(y => y.label !== skip) || list[0];
    return x && x.e > 0 ? `${poss(nm(t))} best matchup is ${x.label} (${ord(x.ro)} on offense against a defense ranked ${ord(x.rd)})` : ''; };
  const worst = (t, list) => { const x = list.at(-1); return x && x.e < 0 ? `${nm(t)} will struggle in ${x.label} (${ord(x.ro)} against the ${ord(x.rd)}-ranked defense)` : ''; };
  const keys = [best(a, ea), best(h, eh, ea[0]?.e > 0 ? ea[0].label : null)].filter(Boolean);
  const favList = fav === h ? eh : ea, dogList = fav === h ? ea : eh;
  const script = pf >= 0.75
    ? `${nm(fav)} should control this one. ${dogList[0] && dogList[0].e > 0 ? `${poss(nm(dog))} upset path runs through ${dogList[0].label}, the one area where they hold a clear edge.` : `${nm(dog)} would need ${S.upsetNeed || 'to win the turnover battle'}: there's no matchup where they hold a clear edge.`}`
    : pf >= 0.6
      ? `${nm(fav)} are favored but not safe: in a game like this the underdog wins about ${Math.round(100 * (1 - pf))} times in 100. ${worst(fav, favList) ? cap(worst(fav, favList)) + ', which is where it could turn.' : ''}`
      : `A coin flip. Whoever wins those matchups probably wins the game; the model's lean to ${nm(fav)} is small.`;
  const how = [tempo, keys.length ? cap(keys.join('; ')) + '.' : '', script].filter(Boolean).join(' ');

  const line = g.spread != null ? (() => {
    const lfav = g.spread > 0 ? h : a, ls = Math.abs(g.spread);
    const diff = P.margin - g.spread; // + = model likes home more than the market
    const agree = Math.abs(diff) < 1.5 ? 'The model and the market agree.' : `The model likes ${nm(diff > 0 ? h : a)} ${Math.abs(diff).toFixed(1)} ${unit} more than the market.`;
    return `<p class="note">Betting line: ${ls === 0 ? 'pick’em' : `${esc(lfav)} −${ls}`}${g.total != null ? `, total ${g.total}` : ''}. Model: ${esc(fav)} −${by.toFixed(1)}, total ${P.total.toFixed(1)}. ${agree}</p>`;
  })() : '';

  // who's out / lineup changes
  const outs = P.out || [];
  const outList = t => outs.filter(o => o.team === t).concat((() => {
    const tot = t === h ? avH : avA, listed = outs.filter(o => o.team === t).reduce((x, o) => x - o.pts, 0), rem = Math.round(10 * (tot - listed)) / 10;
    return Math.abs(rem) >= 0.3 ? [{ name: 'Rest of the roster', status: rem > 0 ? 'regulars playing more often than in the games the ratings cover' : 'smaller absences and part-timers', pts: -rem }] : [];
  })()).map(o => `<li><span class="who"><b>${esc(o.name)}</b>${o.pos ? ` <span class="muted">${esc(o.pos)}</span>` : ''} · ${esc(o.status)}${o.next ? ` (next up: ${esc(o.next)})` : ''}</span><span class="opts ${o.pts > 0 ? 'neg' : 'pos'}">${o.pts > 0 ? '−' : '+'}${Math.abs(o.pts).toFixed(1)}</span></li>`).join('');
  const AV = M?.avail;
  const avSec = (outs.length || hasAv) ? `<h3 class="sh">Who's in, who's out</h3>
    <div class="outs">${[a, h].map(t => `<div><h4>${badge(t, T)} ${esc(nm(t))} <span class="muted">${sgn(t === h ? avH : avA)} ${unit}</span></h4><ul>${outList(t) || '<li class="muted">No notable changes</li>'}</ul></div>`).join('')}</div>
    <p class="note">${S.id === 'nfl' ? "From the NFL's official injury report (Out, Doubtful, Questionable) when it's posted, plus snap counts: a starter who has missed the last two games and isn't on the report is treated as out (usually injured reserve)."
      : S.id === 'nba' ? "From ESPN's NBA injury report (Out, Doubtful, Questionable, Day-To-Day, with expected return dates), refreshed each time the data is rebuilt, plus box scores: a player whose last game was for another team counts as traded, and a player missing games but not on the report as out of the rotation more often than not."
      : "College has no injury report: this tracks quarterback changes, assuming last game's starter starts again."}
      Points are what the player's absence (or return) costs (−) or adds (+) to the team's margin versus its usual lineup${AV ? `, using a weight fit to this season's results (it cut the average miss from ${AV.mae_before} to ${AV.mae_after} points)` : ''}.</p>` : '';

  const spanTxt = m => m >= 0 ? `${esc(nm(h))} by ${Math.round(m)}` : `${esc(nm(a))} by ${Math.round(-m)}`;
  const wA = 100 * (1 - P.wp_h);
  return `<section class="card pred" id="prediction"><h2>Prediction</h2>
    <div class="csum"><b>${esc(nm(fav))} by ${by.toFixed(1)}</b> <span class="dim">· win ${pctTxt(pf)} · total ${P.total.toFixed(1)}</span>
      <span class="mmeter" aria-hidden="true"><i style="flex:${wA};background:${esc(ca)}"></i><i style="flex:${100 - wA};background:${esc(ch)}"></i></span></div>
    <div class="pscore">
      <div>${badge(a, T)}<span class="pn">${esc(nm(a))}</span><span class="pv">${pa.toFixed(dec)}</span><span class="rng">${P.range.a[0]}–${P.range.a[1]}</span></div>
      <div class="pmid"><b>${esc(nm(fav))} by ${by.toFixed(1)}</b><span>total ${P.total.toFixed(1)}</span></div>
      <div>${badge(h, T)}<span class="pn">${esc(nm(h))}</span><span class="pv">${ph.toFixed(dec)}</span><span class="rng">${P.range.h[0]}–${P.range.h[1]}</span></div>
    </div>
    <div class="meter" role="img" aria-label="Win chance: ${esc(nm(a))} ${Math.round(wA)}%, ${esc(nm(h))} ${Math.round(100 - wA)}%">
      <span style="width:${wA}%;background:${esc(ca)}">${wA >= 12 ? Math.round(wA) + '%' : ''}</span><span style="width:${100 - wA}%;background:${esc(ch)}">${100 - wA >= 12 ? Math.round(100 - wA) + '%' : ''}</span>
    </div>
    <p class="conf"><b>${confLabel(pf)}</b> · ${esc(nm(fav))} win ${pctTxt(pf)} of the time · 80% of outcomes fall between ${spanTxt(P.range.margin[0])} and ${spanTxt(P.range.margin[1])}</p>
    <p class="note">${track}</p>
    ${line}
    <h3 class="sh">Why</h3>
    <p class="lede">${esc(whyTxt)}</p>
    <div class="scroll"><table class="cmp pbuild"><thead><tr><th class="lbl"></th><th>League avg</th><th>Offense</th><th>Opp. defense</th><th>Home</th>${hasAv ? '<th>Lineup</th>' : ''}<th>Proj.</th></tr></thead><tbody>
      ${build(a, P.parts.away_off, P.parts.home_def, -1)}${build(h, P.parts.home_off, P.parts.away_def, 1)}</tbody></table></div>
    ${avSec}
    <h3 class="sh">How it plays out</h3>
    <p class="lede">${esc(how)}</p>
    <p class="note">How it works: every team has an offense and a defense rating in ${unit} per game, fit to every result this season and adjusted for opponents (a blowout of a weak team counts for less), starting from last season's ratings faded toward average. Recent games count more: a game ${M?.half ? `${S.daily ? M.half + ' days' : M.half + ' weeks'} old counts half as much as the latest one` : 'from earlier in the season counts for less'}, so a team that has turned a corner moves up quickly (on past seasons this helped, but only a little: recent form is noisy). A team's projection is the league average plus its offense plus the opponent's defense (${unit} allowed above average) plus half the home edge. Win chances come from how far off the model's margins have been this season (±${P.sd} ${unit} is one standard deviation).${S.lineupNote ?? " It then adjusts for who's playing (the Lineup column)."} It doesn't know about rest, travel or motivation.</p>
  </section>`;
}
const poss = n => n.endsWith('s') ? n + "'" : n + "'s";
const cap = x => x ? x[0].toUpperCase() + x.slice(1) : x;
