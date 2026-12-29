#!/usr/bin/env node
/* How often the red marks on a preview match what later decided the game.

     node tools/check_deciders.mjs nfl      # needs web/data built

   For every finished game it makes the preview marks from season numbers as
   they stood before kickoff, then compares them with the marks made from the
   result. "gaps only" marks the same number of spokes by widest season gap,
   "chance" is what picking spokes at random would score. */
import fs from 'node:fs';
import zlib from 'node:zlib';
import { previewDeciders, gameDeciders } from '../web/js/deciders.js';

const sport = process.argv[2] || 'nfl';
const root = new URL(`../web/data/${sport}/`, import.meta.url);
let games = 0, chance = 0, marks = 0, hits = 0, gapHits = 0, after = 0, finals = 0;
const mix = [Array(12).fill(0), Array(12).fill(0)];
let axes = [];
for (const y of fs.readdirSync(root)) {
  const dir = new URL(`${y}/games/`, root);
  if (!fs.existsSync(dir)) continue;
  const all = fs.readdirSync(dir).flatMap(f => {
    const b = fs.readFileSync(new URL(f, dir));
    const j = JSON.parse(f.endsWith('.gz') ? zlib.gunzipSync(b) : b);
    return j.teams && j.score ? [j] : Object.values(j);
  }).sort((a, b) => a.date < b.date ? -1 : a.date > b.date ? 1 : 0);
  const last = {}, n = {};
  for (const g of all) {
    const V = g.variants.all, [a, h] = g.teams;
    if (V.fp && V.fp.offense.values.every(v => v[0] != null)) {
      axes = V.fp.offense.axes;
      const D = gameDeciders(sport, V.fp, g.score), truth = new Set(D.map(m => m.k * 12 + m.i));
      if (D.length) { finals++; after += D.length; D.forEach(m => mix[1][m.i]++); }
      if (D.length && n[a] >= 4 && n[h] >= 4 && last[a] && last[h]) {
        const P = previewDeciders(sport, last, a, h);
        const gaps = [[a, h], [h, a]].flatMap(([o, d], k) => last[o].offense.values[0].map((v, i) => ({ id: k * 12 + i, gap: Math.abs((v ?? 50) - (last[d].defense.values[0][i] ?? 50)) })))
          .sort((x, z) => z.gap - x.gap).slice(0, P.length);
        games++; chance += P.length * truth.size / 24; marks += P.length;
        hits += P.filter(m => truth.has(m.k * 12 + m.i)).length;
        gapHits += gaps.filter(x => truth.has(x.id)).length;
        P.forEach(m => mix[0][m.i]++);
      }
    }
    for (const t of g.teams) { n[t] = (n[t] || 0) + 1; last[t] = V.fp_season?.[t]; }
  }
}
const pc = x => (100 * x).toFixed(1) + '%';
console.log(`${sport}: ${games} games. Preview marks that later decided the game: ${pc(hits / marks)}; gaps only ${pc(gapHits / marks)}; chance ${pc(chance / marks)}.`);
console.log(`  marks per preview ${(marks / games).toFixed(1)}, per final ${(after / finals).toFixed(1)}`);
axes.forEach((x, i) => console.log(`  ${x.padEnd(18)} preview charts ${pc(mix[0][i] / games / 2).padStart(6)}   finals ${pc(mix[1][i] / finals / 2).padStart(6)}`));
