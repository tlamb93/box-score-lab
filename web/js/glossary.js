// Finds the definition for any stat label on the page. Each sport's GLOSSARY
// holds the definitions; labels vary around them ("Opp. 3P%", "eFG% allowed",
// "Porter Jr. PTS", "Paint pts/100"), so this works out what a label is about.
const norm = s => String(s).toLowerCase().replace(/[’']/g, '').replace(/\s*\/\s*/g, '/').replace(/-/g, ' ').replace(/\.(?=\s|$)/g, '').replace(/\s+/g, ' ').trim();
const cap = s => s[0].toUpperCase() + s.slice(1);

// "<player> <stat>" chips under write-ups
const PLAYER_STATS = {
  'EPA/play': 'EPA/play', CPOE: 'CPOE', EPA: 'EPA', 'rec yds': 'Rec Yds', 'rush yds': 'Rush Yds', 'yds over exp.': 'ROYE',
  PTS: 'PTS', 'TS%': 'TS%', GSAx: 'GSAx', 'SV%': 'SV%', GameSc: 'GameSc', points: 'P',
};
const cache = new WeakMap();
function index(G) {
  if (!cache.has(G)) cache.set(G, new Map(Object.entries(G).map(([k, v]) => [norm(k), v])));
  return cache.get(G);
}

export function define(G, label) {
  if (!G || !label) return '';
  if (G[label]) return G[label];
  const I = index(G);
  const look = l => I.get(norm(l)) || '';
  const direct = look(label);
  if (direct) return direct;
  let m;
  if ((m = label.match(/^(.+?) ?\/ ?game$/i)) && define(G, m[1])) return `${define(G, m[1])} Per game.`;
  if ((m = label.match(/^Opp\. usual (.+)$/i))) {
    const d = define(G, m[1] === 'allowed' ? 'EPA/play' : m[1]);
    return `What the opponent usually ${m[1] === 'allowed' ? 'allows' : 'does'}, on average coming into this game.${d ? ' ' + d : ''}`;
  }
  if ((m = label.match(/^Usual (.+)$/i))) return `The team’s own average coming into this game.${define(G, m[1]) ? ' ' + define(G, m[1]) : ''}`;
  if ((m = label.match(/^Opp\. (.+)$/i)) && define(G, m[1])) return `The opponents’ number against this team. ${define(G, m[1])}`;
  // "X allowed", "X allowed / 100", "X Allowed / 60"
  if ((m = label.match(/^(.+?) allowed( ?\/ ?\w+)?$/i))) {
    const d = define(G, m[1] + (m[2] || '')) || define(G, m[1]);
    if (d) return `What opponents did against this team; lower is better. ${d}`;
  }
  if ((m = label.match(/^(.+?) ?\/ ?(60|100)$/)) && define(G, m[1])) return `${define(G, m[1])} Per ${m[2] === '60' ? '60 minutes' : '100 possessions'}.`;
  for (const [end, key] of Object.entries(PLAYER_STATS)) {
    if (label.endsWith(' ' + end)) { const d = look(key); if (d) return `${cap(label.slice(0, -end.length - 1))}: ${d}`; }
  }
  return '';
}
