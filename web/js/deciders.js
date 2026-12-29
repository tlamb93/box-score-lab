/* Which fingerprint spokes could decide a game (previews) or did (finished
   games). Not the widest gaps: every spoke is first turned into points, with
   weights fit on real games (tools/fit_deciders.py), so a big gap on
   something that rarely moves the score stays unmarked.

   Both functions return [{k, i, pts, team, clash}]: k is the chart (0: away
   offense vs home defense, 1: home offense vs away defense), i the spoke, pts
   the points involved, and team who it favors (0 away, 1 home). */
import { FPW } from './fpweights.js';

const mean50 = v => v == null ? 0 : v - 50;
const MAX = 5;

/* Before the game. Points riding on a spoke (stakes) = what a typical
   game-to-game swing in it is worth. A spoke is marked when it has real stakes
   and this matchup makes it stand out, in one of two ways:
     - push: one side should win it. How far the two teams' season numbers move
       the expected result, given how little of that spoke carries over from
       game to game (turnovers barely do).
     - clash: strength meets strength. Both units are good at it, and one has
       to give.
   Checked on past games (tools/check_deciders.mjs): marks made from the
   season gaps alone match what later decided the game about as often as
   chance; these match about twice as often (1.5 to 2.3 times, by sport). */
function rate(sport, O, D) {
  const F = FPW[sport];
  const top = Math.max(...F.w.map((w, i) => w * F.s[i]));
  const own = F.o.map((o, i) => Math.hypot(o, F.d[i]));
  const best = Math.max(...own);
  return O.map((ov, i) => {
    if (ov == null || D[i] == null) return { i, score: 0 };
    const o = mean50(ov), d = mean50(D[i]);
    const mu = F.o[i] * o - F.d[i] * d;                              // expected percentile shift for the offense
    const push = Math.abs(mu) / (29 * Math.sqrt(own[i] * best) || 1);  // about 1 = a clear edge on a dependable spoke
    const clash = 0.9 * Math.max(0, Math.min(o, d)) / 50;
    const special = push + clash;
    return { i, pts: F.w[i] * mu, clash: clash > 0.25 && clash > push,
      score: special < 0.6 ? 0 : (F.w[i] * F.s[i] / top) ** 0.75 * (0.2 + special) };
  });
}
export function previewDeciders(sport, fps, a, h) {
  if (!FPW[sport]) return [];
  const all = [[a, h], [h, a]].flatMap(([o, d], k) => rate(sport, fps[o].offense.values[0], fps[d].defense.values[0]).map(x => ({ ...x, k })))
    .filter(x => x.score > 0).sort((x, y) => y.score - x.score);
  return all.filter((x, n) => n < MAX && x.score >= 0.3 * all[0].score).map(x => ({ ...x, team: x.pts >= 0 ? x.k : 1 - x.k }));
}

/* After the game. Each spoke's points = its distance from an average game times
   its weight. The deciders are the winner's biggest edges, just enough of them
   to cover the final margin: take those away and the winner doesn't win. */
export function gameDeciders(sport, fp, score) {
  const F = FPW[sport];
  if (!F || !fp || score[0] === score[1]) return [];
  const win = score[0] > score[1] ? 0 : 1, margin = Math.abs(score[0] - score[1]);
  const all = [0, 1].flatMap(k => fp.offense.values[k].map((v, i) => {
    const pts = F.w[i] * mean50(v);
    return { i, k, pts: Math.abs(pts), team: pts >= 0 ? k : 1 - k };
  })).filter(x => x.team === win).sort((x, y) => y.pts - x.pts);
  const out = [];
  let sum = 0;
  for (const x of all) {
    if (out.length >= MAX || (out.length && (sum >= margin || x.pts < 0.3 * all[0].pts))) break;
    out.push(x); sum += x.pts;
  }
  return out;
}
