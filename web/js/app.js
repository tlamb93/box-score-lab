import { SPORTS, COMING, GLOSSARY } from './sports/index.js';
import { esc } from './format.js';
import { get, H, dropCharts, skeleton, setGlossary, enableSorting, tidy } from './ui.js';
import { board } from './views/board.js';
import { game } from './views/game.js';
import { teams, team } from './views/team.js';
import { preview } from './views/preview.js';
import { leaders } from './views/leaders.js';
import { player } from './views/player.js';
import { compare } from './views/compare.js';
import { about } from './views/about.js';

const app = document.getElementById('app');
let manifest;

// Routes (plain #names):
//   #nfl  #nfl-2026  #nfl-2026-w14  #nba-2027-d2026-12-16 (one day, for daily sports)  #nfl-2026-teams  #nfl-2026-leaders
//   #nfl-g-2026-14-ATL-CLE (box score)  #nfl-m-2026-15-SF-LAC (preview)
//   #nfl-t-2026-CLE (team)  #nfl-p-2026-00-0039001 (player)
function parse() {
  const h = decodeURIComponent(location.hash.slice(1));
  let m;
  if ((m = h.match(/^([a-z]+)-([gm])-(.+)$/))) return { view: m[2] === 'g' ? 'game' : 'preview', sport: m[1], id: m[3].replace(/-/g, '_') };
  if ((m = h.match(/^([a-z]+)-t-(\d{4})-([A-Z]+)$/))) return { view: 'team', sport: m[1], season: +m[2], team: m[3] };
  if ((m = h.match(/^([a-z]+)-p-(\d{4})-(.+)$/))) return { view: 'player', sport: m[1], season: +m[2], pid: m[3] };
  if ((m = h.match(/^([a-z]+)-c-(\d{4})-(.+?)(?:-vs-(.+))?$/))) return { view: 'compare', sport: m[1], season: +m[2], a: m[3], b: m[4] };
  if (h === 'how-it-works') return { view: 'about' };
  if ((m = h.match(/^([a-z]+)-how-it-works$/))) return { view: 'about', sport: m[1] };
  if ((m = h.match(/^([a-z]+)(?:-(\d{4}))?(?:-(?:w(\d+)|d(\d{4}-\d\d-\d\d)|(teams|leaders)))?$/)))
    return { view: m[5] || 'board', sport: m[1], season: m[2] && +m[2], week: m[4] || (m[3] && +m[3]) };
  return { view: 'board' };
}

function header(sport, season, view) {
  document.getElementById('sports').innerHTML =
    Object.values(SPORTS).map(s => `<a href="#${s.id}" ${s.id === sport ? 'aria-current="page"' : ''}>${s.name}</a>`).join('') +
    COMING.map(n => `<span title="Coming soon">${n}</span>`).join('');
  const sec = view === 'teams' || view === 'team' ? 'teams' : ['leaders', 'player', 'compare'].includes(view) ? 'leaders' : view === 'about' ? 'about' : 'board';
  document.getElementById('tabs').innerHTML = [
    ['board', 'Scores', H.board(sport, season)], ['teams', 'Teams', H.teams(sport, season)], ['leaders', 'Leaders', H.leaders(sport, season)],
    ['about', 'How it works', H.about(sport)],
  ].map(([k, l, href]) => `<a href="${href}" ${k === sec ? 'aria-current="page"' : ''}>${l}</a>`).join('');
}

async function route() {
  dropCharts();
  try {
    manifest ??= await get('data/manifest.json');
    const r = parse();
    const sport = SPORTS[r.sport] ? r.sport : manifest.sports[0]?.id;
    const info = manifest.sports.find(s => s.id === sport);
    const fromId = r.id ? +r.id.slice(0, 4) : null;
    let season = r.season || fromId;
    season = info.seasons.includes(season) ? season : info.seasons[0];
    const ctx = { sport, S: SPORTS[sport], info, app };
    header(sport, season, r.view);
    setGlossary(GLOSSARY[sport]);
    const ft = document.querySelector('.foot p');
    if (ft && SPORTS[sport].credit) ft.textContent = SPORTS[sport].credit;
    window.scrollTo(0, 0);
    app.innerHTML = skeleton(r.view === 'board' ? 'board' : 'page');
    switch (r.view) {
      case 'game': await game(ctx, r.id); break;
      case 'preview': await preview(ctx, r.id); break;
      case 'teams': await teams(ctx, season); break;
      case 'team': await team(ctx, season, r.team); break;
      case 'leaders': await leaders(ctx, season); break;
      case 'player': await player(ctx, season, r.pid); break;
      case 'compare': await compare(ctx, season, r.a, r.b); break;
      case 'about': await about(ctx); break;
      default: await board(ctx, season, r.week);
    }
    tidy(app);
  } catch (e) {
    console.error(e);
    app.innerHTML = `<p class="err">Couldn’t load this page (${esc(e.message)}).</p>`;
  }
}

addEventListener('hashchange', route);
enableSorting(document.getElementById('app') || document);
route();
