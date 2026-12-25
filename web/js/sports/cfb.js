// College football (FBS). Same football engine and pages as the NFL; the
// notes say where the college data differs.
import nfl, { FOOTBALL, GLOSSARY as NFL_GLOSSARY } from './nfl.js';

export default {
  ...nfl,
  id: 'cfb',
  name: 'CFB',
  credit: 'Data: cfbfastR play-by-play via sportsdataverse (EPA and win probability by cfbfastR; its win probability does not use the betting line). Air yards, CPOE, YACOE, pass rate over expected, rush yards expected and the fourth-down model are this app’s own, built from college play text.',
  playerNote: 'Comp/Att and Comp% count every official attempt. Air yards come from the catch or target spot written in the play text. Scrambles are recorded as runs in college data, so a quarterback’s scrambles show up in the rushing line and count as designed runs in EPA.',
  playerSections: [
    { key: 'passing', title: 'Passing' },
    { key: 'rushing', title: 'Rushing', note: 'RYE is rush yards expected from the down, distance, field position and formation, from college runs; ROYE is yards over that expectation. College data counts scrambles as runs.' },
    { key: 'receiving', title: 'Receiving', note: 'Target % and Air Yds % are shares of the team’s targets and air yards. aDOT is average depth of target, from the spot in the play text.' },
  ],
  wpNote: 'Uses cfbfastR’s win probability model. Unlike the NFL chart it does not start from the betting line, so a heavy favourite begins near 50–60%.',
  scoutNote: 'Ranks are among the FBS teams this season, all plays, 1 = best for that unit. Games against FCS teams count in a team’s totals but not in the percentile shading.',
  matchupNote: FOOTBALL.matchupNote.replace('among all teams', 'among FBS teams'),
  teamsTable: { ...FOOTBALL.teamsTable },
};

export const GLOSSARY = {
  ...NFL_GLOSSARY,
  'CPOE': 'Completion percentage over expected: completions above what college passes of the same depth, direction, field position and down are completed at (this app’s model from college play text).',
  'YACOE': 'Yards after catch over expected (this app’s model: catches of the same depth, direction and field position), summed over catches.',
  'Pass Rate Over Expected': 'How much more (or less) often a team called a pass than college teams do on the same down, distance, field position, score and quarter (this app’s model). Not shaded: neither is better.',
  'RYE': 'Rush yards expected from the down, distance, field position and formation (this app’s model from college runs). Green means carries came in situations where runs usually gain more.',
  'EPA/Dropback': 'EPA per pass play: attempts and sacks (college data counts scrambles as runs).',
  'EPA/Rush': 'EPA per run, scrambles included (college data counts them as runs).',
  'Penalties': 'Accepted flags against the team, special teams included, read from the play text.',
};
