// Favorite teams, kept per sport in this browser. College football has none.
const KEY = 'bsl-favs';
let favs = {};
try { favs = JSON.parse(localStorage.getItem(KEY)) || {}; } catch { /* private mode */ }

export const canFav = sport => sport !== 'cfb';
export const favTeams = sport => canFav(sport) ? favs[sport] || [] : [];
export const isFav = (sport, t) => favTeams(sport).includes(t);
export function toggleFav(sport, t) {
  const cur = favTeams(sport);
  favs = { ...favs, [sport]: cur.includes(t) ? cur.filter(x => x !== t) : [...cur, t] };
  try { localStorage.setItem(KEY, JSON.stringify(favs)); } catch { /* private mode */ }
}
