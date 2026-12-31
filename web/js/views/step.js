import { esc } from '../format.js';
import { badge, H } from '../ui.js';
import { when } from './board.js';

// Previous and next game, in the order the scoreboard lists them: week by week
// (or day by day), then by start time. Games without a page are skipped.
export function gameStep(sport, idx, id, T) {
  const all = (idx.days || idx.weeks).flatMap(p => [...p.games].sort((a, b) => when(a) - when(b)))
    .filter(g => g.stats || g.preview || g.id === id);
  const i = all.findIndex(g => g.id === id);
  if (i < 0) return '';
  const link = (g, dir) => {
    const label = `${dir === 'prev' ? 'Previous' : 'Next'}<span class="gw"> game</span>`;
    if (!g) return `<span class="gstep ${dir} off"><small>${label}</small><b>None</b></span>`;
    const day = g.date === all[i].date ? '' : ` · ${new Date(g.date + 'T12:00:00').toLocaleDateString(undefined, { month: 'short', day: 'numeric' })}`;
    const text = g.stats ? `${g.away} ${g.away_score}, ${g.home} ${g.home_score}` : `${g.away} ${g.neutral ? 'vs' : '@'} ${g.home}`;
    return `<a class="gstep ${dir}" href="${(g.stats ? H.game : H.preview)(sport, g.id)}" rel="${dir}"><small>${label}${esc(day)}</small><b>${badge(g.away, T, 'sm')}${badge(g.home, T, 'sm')}${esc(text)}</b></a>`;
  };
  return `<nav class="gsteps" aria-label="Previous and next game">${link(all[i - 1], 'prev')}${link(all[i + 1], 'next')}</nav>`;
}
