// NHL: expected goals, on-ice shot share, skater and goalie box scores.
export default {
  id: 'nhl',
  name: 'NHL',
  periodName: 'Week',
  daily: true,
  neutral: false,
  unit: 'goals',
  unitDec: 1,
  projDec: 2,
  homeWord: 'home ice',
  swingWord: 'goals',
  upsetNeed: 'a hot goalie',
  lineupNote: ' It does not know who is in goal or who is injured.',
  rateText: 'Expected goals per game',
  form: { label: 'xG%', fmt: 'pct1', mid: 0.5, span: 0.08, about: 'share of expected goals, all situations' },
  gameRanks: { file: 'xgd.json', fmt: 'signed2', rows: [{ label: 'xG/60 differential', about: '5-on-5' }] },
  rosterNote: 'Season totals with this team; TOI, xGameSc and GameSc are per game.',
  seasonRow: 'Season',
  playerLogNote: 'Shading needs 8 minutes in the game for skaters (3 at 5-on-5 for the on-ice columns) and 40 for goalies. The season row is not shaded.',
  leadersNote: 'Rate stats need 35% of the most games played (and 10 minutes a game for skaters). Totals count everyone.',
  profileBoxTitle: 'Season totals and percentiles',
  profileNote: 'Grey bars are volume stats, where more isn’t better or worse. Giveaways, penalty minutes and on-ice goals against are flipped so a long green bar is always good. xG% On-Ice and Off-Ice are at 5-on-5.',
  credit: 'Data: NHL play-by-play and box scores via sportsdataverse (fastRhockey). Expected goals, win probability, write-ups and scouting are this app’s own.',
  seasonLabel: y => `${y - 1}–${String(y).slice(2)}`,
  playerSections: [
    { key: 'forwards', title: 'Forwards', perTeam: true },
    { key: 'defense', title: 'Defense', perTeam: true },
    { key: 'goalies', title: 'Goalies', perTeam: true },
  ],
  playerNote: 'TOI is time on ice. xG is the skater’s own expected goals: the chance each of the skater’s unblocked shots goes in, from where and how it was taken. xG% is the team’s share of expected goals with the player on the ice (all situations). xG% On-Ice and Off-Ice are the same share at 5-on-5 with the player on and off the ice; Rel xG% is the gap. xGameSc is this app’s expected-goals Game Score (tap the column for the formula). Adj xG% is that 5-on-5 share with one xG of average play blended in, so short nights are pulled toward 50%; xG Diff is 5-on-5 xG for minus against with the player on the ice.',
  wpNote: 'Win probability from the score, the period and the time left, using how often teams score in this season’s games (this app’s model; it ignores power plays and pulled goalies). Regular-season ties go to a 3-on-3 overtime and then a shootout, which is treated as a coin flip.',
  luckNote: 'Expected goals add up the chance of every unblocked shot going in. The bar is how often a team with those chances would have won, if both teams scored at their xG. Goaltending is the biggest gap between goals and expected goals.',
  periods: { n: 3, len: 1200, ot: 300, label: 'P' },
  rate: { label: 'xG', fmt: 'num2', offLabel: 'xGF', defLabel: 'xGA', lo: 2, hi: 4, ticks: [1, 2, 3, 4, 5], mid: 3 },
  teamsTable: { off: ['Offense', 'xgf60_5', '5v5 xGF/60'], def: ['Defense', 'xga60_5', '5v5 xGA/60'], netLabel: '5v5 xG diff/60', rankBy: '5-on-5 expected goal differential per 60 minutes', netFmt: 'signed2' },
  teamJumps: [['s-skaters', 'Skaters'], ['s-goalies', 'Goalies'], ['s-offense', 'Offense'], ['s-defense', 'Defense'], ['s-overall', 'Overall']],
  previewMatch: [['gf_gp', 'ga_gp'], ['xgf60_5', 'xga60_5'], ['cf60_5', 'ca60_5'], ['quality', 'o_quality'], ['hd60', 'o_hd60'], ['rush60', 'o_rush60'], ['reb60', 'o_reb60'], ['sh_pct', 'sv_pct'], ['finish60', 'gsax60'], ['pp_pct', 'pk_pct'], ['pen_drawn60', 'pen_taken60']],
  scoutNote: 'Ranks are among all 32 teams this season, 1 = best for that unit. Rates are per 60 minutes, at 5-on-5 where noted.',
  matchupNote: 'Every opponent is scored phase against phase: 5-on-5 chance creation against suppression, net-front offense against slot defense, the rush against rush defense, finishing against goaltending, the power play against the penalty kill and penalty drawing against discipline. Overall quality (5-on-5 xG% and goal differential) counts too, but a pairing that is good for a team beyond what quality alone predicts rises up the list.',
  gameLabel: g => new Date(g.date + 'T12:00:00').toLocaleDateString(undefined, { month: 'short', day: 'numeric' }),
  compare: { label: 'GameSc', col: 'xGameSc', sec: ['forwards', 'defense', 'goalies'], title: 'xGameSc by Game', note: 'This app’s expected-goals Game Score in each game, in order.' },
  keyPlayers(L, pl) {
    const n = v => v == null ? '–' : Math.round(v);
    const pct = v => v == null ? '–' : (100 * v).toFixed(1) + '%';
    const out = [];
    for (const [key, k] of [['forwards', 3], ['defense', 2]]) {
      const cols = pl.season_columns?.[key] || pl.columns[key];
      if (!cols) continue;
      const c = l => cols.findIndex(x => x.label === l);
      const rows = Object.entries(L).filter(([, v]) => v[key]?.season).map(([pid, v]) => ({ pid, s: v[key].season, g: v[key].games.length }));
      rows.sort((a, b) => b.s[c('P')].v - a.s[c('P')].v || b.s[c('G')].v - a.s[c('G')].v);
      rows.slice(0, k).forEach(({ pid, s, g }) => out.push([pid, `${key === 'defense' ? 'D · ' : ''}${g} GP · ${n(s[c('G')].v)} G · ${n(s[c('A')].v)} A · ${n(s[c('P')].v)} P · ${pct(s[c('xG% On-Ice')].v)} 5v5 xG%`]));
    }
    const gc = pl.season_columns?.goalies || pl.columns.goalies;
    const gi = l => gc.findIndex(x => x.label === l);
    const gs = Object.entries(L).filter(([, v]) => v.goalies?.season).map(([pid, v]) => ({ pid, s: v.goalies.season, g: v.goalies.games.length })).sort((a, b) => b.g - a.g);
    if (gs[0]) {
      const { pid, s, g } = gs[0], sv = s[gi('SV%')].v, gx = s[gi('GSAx')].v;
      out.push([pid, `${g} GP in goal · ${sv == null ? '–' : sv.toFixed(3).replace(/^0/, '')} SV% · ${gx == null ? '–' : (gx >= 0 ? '+' : '−') + Math.abs(gx).toFixed(1)} GSAx`]);
    }
    return out;
  },
  keyNote: 'The three leading scorers among forwards, the two among defensemen, and the goalie with the most games.',
  fpGroups: [
    { name: 'Finishing', where: '(top)', color: '#d97706', spokes: [11, 0, 1] },
    { name: 'Shot volume', where: '(right)', color: '#2563eb', spokes: [2, 3, 4] },
    { name: 'Danger', where: '(bottom)', color: '#9333ea', spokes: [5, 6, 7] },
    { name: 'Special teams', where: '(left)', color: '#059669', spokes: [8, 9, 10] },
  ],
  fpGuide: 'Reading the shape: each side of the wheel is one part of the game, and further out is always better. Top: finishing (shooting %, shot quality, goals above expected), or on defense goaltending and keeping shots to the outside. Right: shot volume at 5-on-5 (attempts, shots on goal, expected goals), or suppressing it. Bottom: the most dangerous chances (high-danger shots, rebounds, the rush), or denying them. Left: special teams (drawing penalties, power-play chances, power-play %), or discipline and the penalty kill. A team that is big on the right but small at the top shoots a lot without finishing; big at the top but small on the right is finishing hot on few shots, which rarely lasts.',
};

export const GLOSSARY = {
  'TOI': 'Time on ice, minutes:seconds. Not shaded.',
  'xGameSc': 'This app’s expected-goals Game Score, on the same scale as Game Score (about 0.5 is an average game). Skaters: 0.92 × goals + 0.84 × primary assists + 0.68 × secondary assists + 0.65 × individual xG + 0.07 × shots + 0.06 × penalties drawn + 0.07 × 5-on-5 on-ice goal differential + 0.18 × power-play xG above an average unit + 0.19 × penalty-kill xG prevented, minus 0.15. The weights were fit to last season so that one game’s score tracks both that night’s results and how the player does the rest of the season; tested on this season it beats Game Score on both. Goalies: 0.75 × GSAx + 0.21.',
  'Adj GSAx / 60': 'Goals saved above expected per 60 minutes with 85 games of average goaltending blended in. One season of GSAx is mostly luck, so small samples are pulled hard toward 0.',
  'GameSc': 'Game Score (Dom Luszczyszyn): one number for a skater’s game from goals, assists, shots, blocks, penalties, faceoffs and 5-on-5 shot attempts and goals for and against with the player on the ice. For goalies, 0.1 × saves − 0.75 × goals allowed. About 0.5 is an average skater game.',
  'G': 'Goals.', 'A': 'Assists.', 'P': 'Points: goals plus assists.',
  'xG': 'Expected goals: the summed chance of each of the player’s unblocked shot attempts going in, from distance, angle, shot type, rebounds, the rush and the manpower (this app’s model, fit to a full season of NHL shots).',
  'xG%': 'The team’s share of all expected goals (both teams, all situations) while the player was on the ice.',
  'xG% On-Ice': 'The team’s share of expected goals at 5-on-5 while the player was on the ice.',
  'xG% Off-Ice': 'The team’s share of expected goals at 5-on-5 while the player was on the bench. Shaded in reverse: a low number means the team was worse without the player.',
  'Adj xG%': 'Ice-time-adjusted 5-on-5 xG%: (xG for + 0.5) ÷ (xG for + xG against + 1). The extra 1 xG is about 12 minutes of league-average 5-on-5 play, so a player with a few minutes is pulled toward 50% and one with big minutes keeps their own number.',
  'xG Diff': '5-on-5 expected goals for minus against with the player on the ice. A count, so it grows with ice time: who moved the needle most.',
  'Rel xG%': 'On-ice minus off-ice 5-on-5 xG%, in percentage points: how much better the team’s shot share was with the player than without.',
  'SOG': 'Shots on goal.', '+/-': 'Plus-minus: even-strength and short-handed goals for minus against while on the ice.',
  'HIT': 'Hits. Not shaded: teams without the puck hit more.', 'BLK': 'Blocked shots.', 'TK': 'Takeaways.', 'GV': 'Giveaways. Lower is better.',
  'PIM': 'Penalty minutes. Lower is better.',
  'SA': 'Shots against.', 'SV': 'Saves.', 'GA': 'Goals allowed. Lower is better.', 'SV%': 'Save percentage: saves / shots on goal.',
  'xGA': 'Expected goals against: the summed xG of the unblocked shots the goalie faced.',
  'GSAx': 'Goals saved above expected: xGA minus goals allowed. Positive means more stops than an average goalie would on those shots.',
  'HD SV%': 'Save percentage on high-danger shots (xG of 15% or more).',
  'Goals': 'Goals scored (shootout goals are not included).',
  'Expected Goals (xG)': 'Summed chance of every unblocked shot attempt going in (this app’s model).',
  'Goals Above Expected': 'Goals minus expected goals: finishing (and the other goalie). Mostly noise over one game.',
  '5v5 xG%': 'Share of expected goals at 5-on-5, both goalies in.',
  'High-Danger Chances': 'Unblocked shot attempts worth 15% or more.',
  'Rebound Chances': 'Shots within 3 seconds of a save on a shot by the same team.',
  'Rush Chances': 'Shots within 4 seconds of play outside the attacking zone.',
  'xG per Unblocked Attempt': 'Average shot quality: expected goals per shot on goal or miss.',
  'Shots on Goal': 'Shots that reached the goalie or went in.',
  'Shot Attempts (Corsi)': 'Shots on goal, misses and blocked shots, all situations.',
  '5v5 CF%': 'Share of 5-on-5 shot attempts.',
  'Shooting %': 'Goals per shot on goal.', 'Save %': 'Saves per shot on goal faced.',
  'PDO': 'Shooting % plus save %. Drifts back toward 1.00, so it is mostly luck. Not shaded.',
  'Faceoff %': 'Share of faceoffs won.',
  'Power-Play Goals': 'Goals with more skaters than the opponent.',
  'Power-Play Chances': 'Stretches of 20+ seconds with more skaters than the opponent (a pulled goalie doesn’t count).',
  'Power Play %': 'Power-play goals per power-play chance.',
  'Power-Play xG': 'Expected goals on the power play.',
  'Penalties Taken': 'Penalties called on the team. Lower is better.',
  'Penalty Minutes': 'Penalty minutes. Lower is better.',
  'Hits': 'Hits. Not shaded: teams without the puck hit more.',
  'Blocked Shots': 'Opponent shot attempts blocked.', 'Takeaways': 'Takeaways (arena scorers vary).', 'Giveaways': 'Giveaways (arena scorers vary). Lower is better.',
  'Goals / Game': 'Goals per game, overtime included, shootouts not.',
  'xG / Game': 'Expected goals per game.',
  '5v5 xGF / 60': 'Expected goals for per 60 minutes at 5-on-5.',
  '5v5 xGA / 60': 'Expected goals against per 60 minutes at 5-on-5. Lower is better.',
  'Goals Saved Above Expected / 60': 'Expected goals against minus goals against, per 60 minutes: the goaltending.',
  'Goals Above Expected / 60': 'Goals minus expected goals, per 60 minutes: the finishing.',
  '5v5 xG/60': 'Expected goals per 60 minutes at 5-on-5.',
  '5v5 xG allowed/60': 'Expected goals against per 60 minutes at 5-on-5. Lower is better.',
  'Goals above exp.': 'Goals minus expected goals: finishing.',
  'Power play': 'Power-play goals per power-play chance.',
  'Penalty kill': 'Share of opponent power plays that ended without a goal.',
  'Penalty Kill %': 'Share of opponent power plays that ended without a goal.',
  'High-danger': 'Unblocked shot attempts worth 15% or more.',
  'Attempts': 'Shots on goal, misses and blocked shots.',
  '5v5 attempts': 'Shots on goal, misses and blocked shots at 5-on-5.',
  '5v5 Shot Attempts': 'Shots on goal, misses and blocked shots at 5-on-5.',
  'Shot attempts': 'Shots on goal, misses and blocked shots.',
  'Shots': 'Shots on goal.',
  'Penalties Drawn': 'Penalties called on opponents.',
  'Short-Handed xGA': 'Expected goals against while short-handed. Lower is better.',
  'Times shorthanded': 'Opponent power-play chances.',
  'Blocks': 'Opponent shot attempts blocked.',
  'xG per attempt': 'Average shot quality: expected goals per shot on goal or miss.',
  'xG (all situations)': 'Expected goals.',
  'xG% (all situations)': 'Share of expected goals in all situations.',
  'Goal Differential / Game': 'Goals for minus goals against, per game.',
  'Expected goals': 'Summed chance of every unblocked shot attempt going in (this app’s model).',
};
