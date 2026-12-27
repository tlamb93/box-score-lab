import { esc } from '../format.js';
import { badge, get, H, teamName, redraw } from '../ui.js';
import { canFav, favTeams, isFav, toggleFav } from '../favs.js';

const SHOWN = 5;  // rows before "more games"

// The cheering guide's numbers (pipeline/rooting.py): this season only.
export const loadGuide = (ctx, season) => canFav(ctx.sport) && season === ctx.info.seasons[0]
  ? get(`data/${ctx.sport}/${season}/rooting.json`).catch(() => null) : null;

// A chance, to a tenth where the numbers being compared are close.
function pct(p, fine) {
  const lim = fine ? 0.001 : 0.01, d = fine ? 1 : 0;
  return p < lim ? `under ${100 * lim}%` : p > 1 - lim ? `over ${100 - 100 * lim}%` : `${(100 * p).toFixed(d)}%`;
}
const pair = (a, b) => { const fine = Math.abs(a - b) < 0.05; return [pct(a, fine), pct(b, fine)]; };
const pts = d => { const s = Math.abs(100 * d).toFixed(1); return s === '0.0' ? '0.0' : (d > 0 ? '+' : '−') + s; };
const low = s => s === 'No. 1 seed' ? s : s[0].toLowerCase() + s.slice(1);

// key: the week number or date shown. statusText comes from the board.
export function cheering(ctx, guide, period, key, teams, statusText) {
  if (!guide) return '';
  const { sport } = ctx;
  const P = guide.periods[key];
  const over = guide.end != null && key > guide.end;
  if (!P && !over) return '';
  const nm = t => teams[t]?.name || t;
  const span = period.week ? 'this week' : 'on this day';
  const favs = favTeams(sport).filter(t => teams[t]);

  const row = (r, fin) => {
    const [id, side, k, x, y] = r;
    const g = period.games.find(z => z.id === id);
    if (!g) return '';
    const other = side === g.home ? g.away : g.home;
    const href = g.stats ? H.game(sport, id) : g.preview ? H.preview(sport, id) : null;
    const [a, b] = pair(x, y);
    const won = fin && (side === g.home) === (g.home_score > g.away_score);
    const d = fin ? y - x : x - y;
    const head = fin ? `${won ? '✓' : '✗'} You wanted the <b>${esc(nm(side))}</b> over the ${esc(nm(other))}` : `Cheer for the <b>${esc(nm(side))}</b> over the ${esc(nm(other))}`;
    const text = fin ? `${esc(guide.words[k])}: ${a} before, ${b} after` : `${esc(guide.words[k])}: ${a} if ${esc(side)} wins, ${b} if not`;
    const status = fin ? `${g.away} ${g.away_score}, ${g.home} ${g.home_score} · ${statusText(g)}` : statusText(g);
    const body = `${badge(side, teams, 'sm')}<span class="rgm"><span>${head}</span><span class="rgx">${text}</span><span class="rgx dim">${esc(status)}</span></span>
      <span class="rgn ${!fin ? '' : d > 0 ? 'ok' : d < 0 ? 'no' : ''}"><b>${pts(d)}</b><small>pts</small></span>`;
    return `<li>${href ? `<a href="${href}">${body}</a>` : `<div>${body}</div>`}</li>`;
  };
  const list = (rows, fin) => `<ul>${rows.slice(0, SHOWN).map(r => row(r, fin)).join('')}</ul>${rows.length > SHOWN
    ? `<details><summary>${rows.length - SHOWN} more game${rows.length - SHOWN === 1 ? '' : 's'} that matter a little</summary><ul>${rows.slice(SHOWN).map(r => row(r, fin)).join('')}</ul></details>` : ''}`;

  const team = t => {
    const now = P.now?.[t], before = P.before?.[t], after = P.after?.[t];
    const cur = now || before;
    if (!cur) return '';
    const next = P.next?.[t] || [], done = P.done?.[t] || [];
    const odds = Object.keys(guide.words).filter(k => k === 'in' || cur[k] >= 0.005 || after?.[k] >= 0.005).map(k => {
      const [a, b] = now || !after ? [pct(cur[k])] : pair(before[k], after[k]);
      return `<span>${esc(guide.words[k])} <b>${b && a !== b ? `${a} → ${b}` : a}</b></span>`;
    }).join('');
    const R = P.next && next.length > 1 && P.range?.[t];
    const range = R ? `<p class="rgr">If every game goes your way: ${esc(low(guide.words[R[0]]))} ${pair(R[1], R[2])[0]}. If none do: ${pair(R[1], R[2])[1]}.</p>` : '';
    const settled = cur.in < 0.005 ? `The ${esc(nm(t))} miss the playoffs in nearly every simulation, so no game ${span} changes their chances.`
      : `No game ${span} moves the ${esc(nm(t))}’ chances by a noticeable amount.`;
    return `<div class="tgc rgt"><h3>${badge(t, teams, 'sm')}<a href="${H.team(sport, ctx.season, t)}">${esc(teamName(t, teams))}</a></h3>
      <p class="rgo">${odds}</p>${range}
      ${next.length ? list(next, false) : ''}
      ${done.length ? `${next.length || P.next ? '<h4>Already played</h4>' : ''}${list(done, true)}` : ''}
      ${next.length || done.length ? '' : `<p class="note">${settled}</p>`}</div>`;
  };

  const all = Object.keys(Object.values(guide.periods).map(p => p.now || p.before)[0] || {})
    .filter(t => teams[t] && !isFav(sport, t)).sort((a, b) => teamName(a, teams).localeCompare(teamName(b, teams)));
  const pick = `<div class="rgp">${favs.map(t => `<button type="button" class="toggle" data-unfav="${esc(t)}" aria-label="Remove ${esc(teamName(t, teams))} from favorites">★ ${esc(nm(t))} <span aria-hidden="true">×</span></button>`).join('')}
    <select id="favpick" aria-label="Add a favorite ${esc(ctx.S.name)} team"><option value="">${favs.length ? 'Add another team' : 'Pick your team'}</option>${all.map(t => `<option value="${esc(t)}">${esc(teamName(t, teams))}</option>`).join('')}</select></div>`;
  const how = P?.next ? 'Points are how much more likely it is if your side wins than if it loses.' : 'Points are how much each result moved your team’s chance.';
  const body = over ? '<p class="note">The cheering guide covers the regular season.</p>'
    : favs.length ? `<div class="tgrid">${favs.map(team).join('')}</div><p class="note">${how} <a href="${H.about(sport)}">How it works</a></p>`
      : '<p class="note">Pick a favorite team to see who to cheer for in every game, and how much each result changes your team’s playoff chances.</p>';
  return `<section class="topg rg"><h2 class="gh2">Cheering guide</h2>${pick}${body}</section>`;
}

export function bindCheering(ctx, rerender) {
  const change = t => { toggleFav(ctx.sport, t); redraw(rerender, 'favpick'); };
  document.getElementById('favpick')?.addEventListener('change', e => { if (e.target.value) change(e.target.value); });
  ctx.app.querySelectorAll('[data-unfav]').forEach(b => b.addEventListener('click', () => change(b.dataset.unfav)));
}
