import { esc, fmt } from '../format.js';
import { get, badge, H, seasonOpts, seasonName } from '../ui.js';

export async function leaders(ctx, season) {
  const { sport, app } = ctx;
  const [idx, pl, data] = await Promise.all([get(`data/${sport}/${season}/index.json`), get(`data/${sport}/${season}/players.json`),
    get(`data/${sport}/${season}/teams.json`)]);
  const T = idx.teams;
  document.title = `${ctx.S.name} leaders ${season} · Box Score Lab`;
  const FIRST = matchMedia('(max-width:600px)').matches ? 5 : 20;  // phones start with short lists
  const all = {};
  const li = (l, r, i) => `${r.u && !l.rows[i - 1]?.u ? `<li class="under">Below the minimum of ${esc(l.min)}</li>` : ''}
      <li${r.u ? ' class="ub"' : ''}><span class="rk">${r.u ? '–' : i + 1}</span><a class="who" href="${H.player(sport, season, r.pid)}">${badge(r.team, T, 'sm')}${esc(r.name)}</a><b>${esc(fmt(r.v, l.fmt))}</b></li>`;
  const more = l => `Show ${l.rows.length >= 100 ? 'top 100' : `all ${l.rows.length}`}`;
  const list = (l, id) => { all[id] = l; return `
    <div><h3 class="sh">${esc(l.label)}</h3><p class="dim small">${l.min ? `At least ${esc(l.min)}` : 'No minimum'}</p>
      <ol class="ldr" id="${id}">${l.rows.slice(0, FIRST).map((r, i) => li(l, r, i)).join('')}</ol>
      ${l.rows.length > FIRST ? `<button type="button" class="lmore" aria-expanded="false" aria-controls="${id}">${more(l)}</button>` : ''}</div>`; };
  const group = (title, lists) => `<section class="card" id="l-${title.toLowerCase()}"><h2>${esc(title)}</h2><div class="lg">${lists.map((l, i) => list(l, `ld-${title.toLowerCase()}-${i}`)).join('')}
  </div></section>`;
  app.innerHTML = `
  <section class="hero"><h1>${esc(seasonName(ctx.S, season))} Leaders</h1><p>Season to date through ${esc(data.through)}. ${esc(ctx.S.leadersNote || 'Per-play stats need 35% of the league leader’s volume. Totals rank everyone.')}</p>
    <div class="controls"><label for="season" style="color:#b9c3d3">Season</label><select id="season">${seasonOpts(ctx.S, ctx.info.seasons, season)}</select></div></section>
  ${Object.entries(pl.leaders).map(([k, v]) => group(k[0].toUpperCase() + k.slice(1), v)).join('')}`;
  app.querySelectorAll('.lmore').forEach(b => b.addEventListener('click', () => {
    const ol = document.getElementById(b.getAttribute('aria-controls')), l = all[ol.id];
    const open = b.getAttribute('aria-expanded') !== 'true';
    ol.innerHTML = l.rows.slice(0, open ? l.rows.length : FIRST).map((r, i) => li(l, r, i)).join('');
    b.setAttribute('aria-expanded', open);
    b.textContent = open ? `Show top ${FIRST}` : more(l);
    if (!open) b.parentNode.scrollIntoView({ block: 'nearest' });
  }));
  document.getElementById('season').onchange = e => { location.hash = H.leaders(sport, e.target.value).slice(1); };
}
