import { esc, fmt } from '../format.js';
import { get, badge, H, seasonOpts, seasonName } from '../ui.js';

export async function leaders(ctx, season) {
  const { sport, app } = ctx;
  const [idx, pl, data] = await Promise.all([get(`data/${sport}/${season}/index.json`), get(`data/${sport}/${season}/players.json`),
    get(`data/${sport}/${season}/teams.json`)]);
  const T = idx.teams;
  document.title = `${ctx.S.name} leaders ${season} · Box Score Lab`;
  const group = (title, lists) => `<section class="card" id="l-${title.toLowerCase()}"><h2>${esc(title)}</h2><div class="lg">${lists.map(l => `
    <div><h3 class="sh">${esc(l.label)}</h3><p class="dim small">At least ${esc(l.min)}</p><ol class="ldr">${l.rows.map((r, i) => `
      <li><span class="rk">${i + 1}</span><a class="who" href="${H.player(sport, season, r.pid)}">${badge(r.team, T, 'sm')}${esc(r.name)}</a><b>${esc(fmt(r.v, l.fmt))}</b></li>`).join('')}</ol></div>`).join('')}
  </div></section>`;
  app.innerHTML = `
  <section class="hero"><h1>${esc(seasonName(ctx.S, season))} Leaders</h1><p>Season to date through ${esc(data.through)}. ${ctx.S.id === 'nba' ? 'Players need 35% of the most games played and 15 minutes per game.' : 'Players need at least 35% of the league leader’s volume to qualify.'}</p>
    <div class="controls"><label for="season" style="color:#b9c3d3">Season</label><select id="season">${seasonOpts(ctx.S, ctx.info.seasons, season)}</select></div></section>
  ${Object.entries(pl.leaders).map(([k, v]) => group(k[0].toUpperCase() + k.slice(1), v)).join('')}`;
  document.getElementById('season').onchange = e => { location.hash = H.leaders(sport, e.target.value).slice(1); };
}
