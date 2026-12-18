import { esc, fmt } from '../format.js';
import { badge } from '../ui.js';

// Port of pipeline/sports/nfl/fourth.py options().
export function options(m, yl, togo) {
  const ep = y => m.ep[Math.min(99, Math.max(1, Math.round(y))) - 1];
  const t = Math.min(20, Math.max(1, Math.round(togo)));
  const td = 7 - m.kick;
  const p = m.conv[t - 1];
  const spot = yl - Math.max(m.gain[t - 1], togo);
  const succ = (togo >= yl || spot <= 0) ? td : ep(spot);
  const out = { go: p * succ + (1 - p) * -ep(100 - yl) };
  const dist = yl + 17;
  if (dist <= 66) {
    const [a, b] = m.fg;
    const pm = 1 / (1 + Math.exp(-(a + b * dist)));
    out.fg = pm * (3 - m.kick) + (1 - pm) * -ep(Math.min(80, 100 - (yl + 7)));
  }
  if (yl >= 30 && m.punt_n[Math.round(yl) - 1] >= 3) out.punt = m.punt[Math.round(yl) - 1];
  return out;
}

const NAME = { go: 'Go', fg: 'FG', punt: 'Punt' };
const COLS = Array.from({ length: 19 }, (_, i) => 95 - i * 5); // yardline_100: own 5 … opp 5
const ROWS = Array.from({ length: 10 }, (_, i) => i + 1);
const ydl = y => y === 50 ? '50' : y > 50 ? `Own ${100 - y}` : `Opp ${y}`;

export function explorer(m, d, teams) {
  const cell = (yl, togo) => {
    if (togo > yl) return '<td class="hx na"></td>';
    const o = options(m, yl, togo);
    const ks = Object.keys(o).sort((p, q) => o[q] - o[p]);
    const best = ks[0], margin = ks.length > 1 ? o[ks[0]] - o[ks[1]] : 1;
    const t = Math.min(1, margin / 1.2);
    const here = Math.abs(yl - d.yl) <= 2.5 && togo === Math.min(10, d.togo);
    return `<td class="hx ${best}${here ? ' here' : ''}" style="--t:${(0.25 + t * 0.75).toFixed(2)}" title="${ydl(yl)}, 4th & ${togo}: ${ks.map(k => `${NAME[k]} ${fmt(o[k], 'epa')}`).join(', ')}">${NAME[best][0]}</td>`;
  };
  const o = options(m, d.yl, d.togo);
  return `<div class="fx">
    <h3 class="sh">${badge(d.team, teams, 'sm')} ${esc(d.sit)} · ${esc(d.clock)}</h3>
    <p class="dim">The model's expected points here: ${Object.entries(o).map(([k, v]) => `${NAME[k]} ${fmt(v, 'epa')}`).join(' · ')}. Below, the best call for every distance and spot; the outlined square is this play.</p>
    <div class="scroll"><table class="hm"><thead><tr><th></th>${COLS.filter((_, i) => i % 3 === 0).map((y, i) => (n => `<th colspan="${n}" class="hl">${n === 3 ? esc(ydl(y)) : ''}</th>`)(Math.min(3, COLS.length - i * 3))).join('')}</tr></thead>
    <tbody>${ROWS.map(r => `<tr><th>4th & ${r}${r === 10 ? '+' : ''}</th>${COLS.map(y => cell(y, r)).join('')}</tr>`).join('')}</tbody></table></div>
    <p class="legend2"><span><span class="hx go">G</span> Go for it</span><span><span class="hx fg">F</span> Field goal</span><span><span class="hx punt">P</span> Punt</span><span>Deeper colour = clearer call</span></p>
  </div>`;
}
