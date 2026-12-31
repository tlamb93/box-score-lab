// Settings shared by the football sports (NFL and college).
export const FOOTBALL = {
  periods: { n: 4, len: 900, ot: 600 },
  wpNote: 'Uses nflfastR\'s win probability model, which starts from the betting line.',
  luckNote: 'Expected score comes from how each offense moved the ball (successful and explosive plays, total plays, drives, field position) and its giveaways, with each fumble counted as half a turnover because recoveries are close to a coin flip. It leaves red-zone finishing, kicking and return scores to luck. Win chance: how often a team with these numbers wins.',
  rate: { label: 'EPA/play', fmt: 'epa', offLabel: 'Off EPA/play', defLabel: 'Def EPA/play', lo: -0.3, hi: 0.3, ticks: [-0.2, 0, 0.2], mid: 0 },
  gameRanks: { file: 'epa.json', fmt: 'epa', rows: [{ label: 'Net EPA/play' }, { label: 'Offense EPA/play' }, { label: 'Defense EPA/play', about: 'allowed, lower is better' }] },
  teamsTable: { off: ['Offense', 'epa_play', 'Off EPA/play'], def: ['Defense', 'epa_play', 'Def EPA/play allowed'], netLabel: 'Net', rankBy: 'net EPA per play (offense minus defense allowed)', netFmt: 'epa' },
  teamJumps: [['s-passing', 'Passing'], ['s-rushing', 'Rushing'], ['s-receiving', 'Receiving'], ['s-offense', 'Offense'], ['s-defense', 'Defense'], ['s-field', 'Field & flags'], ['s-turnovers', 'Turnovers']],
  previewMatch: ['epa_play', 'epa_db', 'epa_rush', 'success', 'scr_all', 'ypp', 'explosive', 'third_sr', 'rz_td'].map(k => [k, k]),
  scoutNote: 'Ranks are among all teams this season, all plays, 1 = best for that unit. Rates are per play or per dropback, so they don\'t depend on how many games a team has played.',
  matchupNote: 'Every opponent is scored unit against unit: pass offense vs. pass defense, run vs. run, protection vs. pass rush, ball security vs. takeaways, deep passing, long runs, third down and red zone, with pass and run weighted by how often each team calls them. Half the score is plain team quality; the other half is style fit, where a strength meeting the other team\'s weakness counts extra. So a team can match up well with a good opponent whose strengths it neutralizes. Ranks in brackets are among all teams.',
  gameLabel: g => `Wk ${g.week}`,
  compare: { label: 'EPA', title: 'EPA by Game', note: 'Passing EPA for quarterbacks; rushing plus receiving EPA for everyone else. Bold rows in the tables below mark the better number.' },
  keyNote: 'The quarterback with the most pass attempts, the two running backs with the most carries, and the three most-targeted receivers. EPA/play for running backs is per rush; ROYE/game is rush yards over expected per game played with this team.',
  keyPlayers(L, pl) {
    const fmt1 = (v, f) => v == null ? '–' : f === 'epa' ? (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v).toFixed(2) : f === 'signed1' ? (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v).toFixed(1) : String(Math.round(v));
    const c = (k, label) => pl.columns[k].findIndex(x => x.label === label);
    const pos = pid => pl.players[pid]?.pos;
    const has = k => Object.entries(L).filter(([, v]) => v[k]?.season);
    const lines = [];
    const atts = s => +String(s[c('passing', 'Comp/Att')].v).split('/')[1] || 0;
    const passers = has('passing');
    const qbs = passers.filter(([pid]) => pos(pid) === 'QB');
    const qb = (qbs.length ? qbs : passers).sort((p, q) => atts(q[1].passing.season) - atts(p[1].passing.season))[0];
    if (qb) {
      const s = qb[1].passing.season;
      const cp = c('passing', 'CPOE');
      lines.push([qb[0], `${s[0].v} · ${fmt1(s[c('passing', 'Pass Yds')].v)} yds · ${s[c('passing', 'TD')].v} TD · ${fmt1(s[c('passing', 'EPA/play')].v, 'epa')} EPA/play`]);
    }
    const rushers = has('rushing');
    const rbs = rushers.filter(([pid]) => pos(pid) === 'RB');
    const ri = c('rushing', 'Rushes');
    const roye = c('rushing', 'ROYE');
    for (const [pid, v] of (rbs.length ? rbs : rushers).sort((p, q) => q[1].rushing.season[ri].v - p[1].rushing.season[ri].v).slice(0, 2)) {
      const s = v.rushing.season;
      const games = v.rushing.games.length || 1;
      lines.push([pid, `${s[ri].v} rushes · ${fmt1(s[c('rushing', 'Yards')].v)} yds · ${fmt1(s[c('rushing', 'EPA/rush')].v, 'epa')} EPA/play${roye >= 0 ? ` · ${fmt1(s[roye].v / games, 'signed1')} ROYE/game` : ''}`]);
    }
    const ti = c('receiving', 'Targets');
    for (const [pid, v] of has('receiving').sort((p, q) => q[1].receiving.season[ti].v - p[1].receiving.season[ti].v).slice(0, 3)) {
      const s = v.receiving.season;
      lines.push([pid, `${s[ti].v} tgt · ${fmt1(s[c('receiving', 'Yards')].v)} yds · ${fmt1(s[c('receiving', 'EPA/target')].v, 'epa')} EPA/tgt`]);
    }
    return lines;
  },
};

export default {
  id: 'nfl',
  scheme: true,  // previews have a Scheme & Strategy section
  credit: 'Data: nflverse play-by-play (EPA, CPOE and win-probability models by nflfastR) and FTN Data charting via nflverse (CC-BY-SA 4.0). Weather: NOAA and ESPN. Rush yards expected and the fourth-down model are this app’s own.',
  name: 'NFL',
  periodName: 'Week',
  playerSections: [
    { key: 'passing', title: 'Passing' },
    { key: 'rushing', title: 'Rushing', note: 'RYE is rush yards expected from the down, distance, field position, formation and whether the run was a scramble; ROYE is yards over that expectation.' },
    { key: 'receiving', title: 'Receiving', note: 'Target % and Air Yds % are shares of the team’s targets and air yards. aDOT is average depth of target.' },
  ],
  playerNote: 'Comp/Att and Comp% count every official attempt; CPOE leaves out spikes and throwaways. QB EPA includes dropbacks and designed runs, without blame for receiver fumbles after a catch.',
  // Fingerprint spoke groups (spokes are numbered clockwise from the top; the
  // axes themselves come with the data).
  fpGroups: [
    { name: 'Big plays', where: '(top)', color: '#d97706', spokes: [11, 0, 1] },
    { name: 'Passing', where: '(right)', color: '#2563eb', spokes: [2, 3, 4] },
    { name: 'Situational', where: '(bottom)', color: '#9333ea', spokes: [5, 6, 7] },
    { name: 'Running', where: '(left)', color: '#059669', spokes: [8, 9, 10] },
  ],
  fpGuide: 'Reading the shape: a bulge to the right is a unit that wins through the air, to the left on the ground. Top-heavy means big plays; bottom-heavy means winning third downs, the turnover battle and the red zone. Big and round means good at everything.',
  ...FOOTBALL,
};

// Definitions shown when a stat is tapped. Keys are table labels.
export const GLOSSARY = {
  'EPA': 'Expected points added: how much a play changed the number of points the offense can expect to score on the drive, given down, distance, field position and time.',
  'EPA/Play': 'Average expected points added per scrimmage play (passes and rushes, including plays wiped out by penalties).',
  'EPA/play': 'Average expected points added per play.',
  'EPA/Dropback': 'EPA per pass play: attempts, sacks and scrambles.',
  'EPA/Rush': 'EPA per designed run (scrambles count as dropbacks).',
  'EPA/rush': 'EPA per carry.',
  'EPA/target': 'Receiving EPA divided by targets.',
  'Success Rate': 'Share of plays with positive EPA.',
  'SR': 'Success rate: share of plays with positive EPA.',
  'SCR, all series': 'Series conversion rate: share of first-and-ten series that earn a new first down or a touchdown.',
  'After rush': 'Series conversion rate for series that began with a run.',
  'After pass': 'Series conversion rate for series that began with a pass.',
  'SCR': 'Series conversion rate: share of first-and-ten series that earn a new first down or a touchdown.',
  'Yards/Play': 'Average yards gained per scrimmage play.',
  'Yards/Dropback': 'Average yards per pass play, sacks included.',
  'Explosive Play Rate': 'Share of plays that gain 12 or more yards.',
  '3rd Down Success Rate': 'Share of third-down plays with positive EPA.',
  'Red Zone TD Rate': 'Share of drives reaching the opponent’s 20 that end in a touchdown.',
  'Pass Rate Over Expected': 'How much more (or less) often a team passed than teams usually do in the same down, distance, field position, score and time. Not shaded: neither is better.',
  'Scrimmage Plays': 'Plays the defense faced.',
  'Drives Faced': 'Opponent drives with at least one scrimmage play.',
  'Points Allowed/Drive': 'Points scored by the opponent’s offense divided by its drives. Lower is better.',
  'Three-and-Outs Forced': 'Opponent drives with no first down, three or fewer snaps, ending in a punt.',
  'Havoc Plays Created': 'Plays with a tackle for loss, sack, interception, forced fumble or pass breakup, counted once per play.',
  'Passing': 'Havoc plays on pass plays.',
  'Rushing': 'Havoc plays on runs.',
  'Sacks Generated': 'Sacks by the defense.',
  'QB Hits': 'Hits on the quarterback, sacks included.',
  'Runs Stuffed': 'Designed runs stopped for no gain or a loss.',
  'Pass Breakups': 'Passes defensed.',
  'Interceptions': 'Interceptions by the defense.',
  'Fumbles Forced': 'Fumbles the defense forced.',
  'Fumbles Recovered': 'Opponent fumbles the defense recovered.',
  'Avg Starting Field Position': 'Average yard line of the first snap of each drive. Higher is better.',
  'Opponent Avg Starting Field Position': 'Where opponents’ drives started on average. Lower is better.',
  'Penalties': 'Flags against the team, special teams included.',
  'Penalty Yards': 'Yards from penalties against the team.',
  'Turnovers': 'Interceptions thrown plus fumbles lost. Lower is better.',
  'Turnover EPA, offense': 'Expected points lost on the offense’s own turnovers.',
  'Turnover EPA, defense': 'Expected points gained from takeaways.',
  'Turnover EPA, special teams': 'Expected points swung by fumbles on kicks and returns.',
  'Turnover EPA, net': 'All turnover EPA added together.',
  '1st%': 'Share of plays that earned a first down.',
  'Plays': 'Number of plays.',
  'Comp%': 'Completion percentage on official attempts.',
  'CPOE': 'Completion percentage over expected: how much more often passes were completed than expected from throw depth, location, down, distance and other game situation factors (nflfastR model).',
  'Pass Yds': 'Passing yards.',
  'TD': 'Touchdowns.',
  'INT': 'Interceptions thrown. Lower is better.',
  'Sacks': 'Times sacked. Lower is better.',
  'Sack Yds': 'Yards lost to sacks. Lower is better.',
  'Rush Yds': 'Rushing yards.',
  'Yards': 'Yards gained.',
  'FUM': 'Fumbles on rushing plays. Lower is better.',
  'YPC': 'Yards per carry.',
  'RYE': 'Rush yards expected from the down, distance, field position, formation and whether the run was a scramble (this app’s model). Green means carries came in situations where runs usually gain more.',
  'ROYE': 'Rush yards over expected: actual rush yards minus RYE.',
  'Target %': 'Share of the team’s targets.',
  'aDOT': 'Average depth of target: how far past the line of scrimmage passes to the receiver travelled. Green means deeper targets, which is a role more than a grade.',
  'Air Yds': 'Total air yards on targets.',
  'Air Yds %': 'Share of the team’s air yards.',
  'YAC': 'Yards after the catch.',
  'YACOE': 'Yards after catch over expected (nflfastR model), summed over catches.',
  'Time to Throw': 'Average seconds from snap to throw.',
  'Pressure %': 'Share of dropbacks with pressure. Lower is better.',
  'EPA/db Clean': 'EPA per dropback without pressure.',
  'EPA/db Pressured': 'EPA per dropback under pressure.',
  'Explosive plays': 'Plays that gain 12 or more yards, as a share of all plays.',
  '10+ yd runs': 'Share of designed runs that gain 10 or more yards.',
  '20+ yd passes': 'Share of dropbacks that gain 20 or more yards.',
  'Red-zone TD%': 'Share of drives reaching the opponent’s 20 that end in a touchdown.',
  '3rd-down success': 'Share of third-down plays with positive EPA.',
  'Turnover rate': 'Turnovers per play. Lower is better for the offense.',
  'Takeaway rate': 'Takeaways per play the defense faced. Higher is better.',
  'Run stuffs': 'Designed runs stopped for no gain or a loss.',
  'Havoc rate': 'Share of plays with a tackle for loss, sack, interception, forced fumble or pass breakup.',
  'Havoc plays': 'Plays with a tackle for loss, sack, interception, forced fumble or pass breakup, counted once per play.',
  'Pts/drive': 'Points scored by the offense divided by its drives.',
  'Sack rate': 'Share of dropbacks that end in a sack.',
  'Pass rate over exp.': 'How much more (or less) often a team passed than teams usually do in the same situations. Not shaded: neither is better.',
  'Comp': 'Passes completed.',
  'Att': 'Pass attempts.',
  'Comp/Att': 'Completions and official attempts. Not shaded.',
  'Rushes': 'Rushing attempts. Not shaded.',
  'Targets': 'Passes thrown to the player. Not shaded.',
  'Rec': 'Receptions. Not shaded.',
  'Rec Yds': 'Receiving yards.',
  'Giveaways': 'Interceptions thrown plus fumbles lost. Lower is better.',
  'Red-zone TDs': 'Drives reaching the opponent’s 20 that ended in a touchdown.',
  'Turnover EPA': 'Expected points swung by turnovers.',
  '3-and-outs': 'Drives with no first down, three or fewer snaps, ending in a punt.',
  'Avg. start': 'Average yard line where drives began.',
  'All plays': 'Every scrimmage play.',
  'Rush': 'Rushing plays.',
  'Pass': 'Pass plays.',
  'Early downs (1st & 2nd)': 'First- and second-down plays.',
  'Early rush': 'Runs on first and second down.',
  'Early pass': 'Passes on first and second down.',
  'Late downs (3rd & 4th)': 'Third- and fourth-down plays.',
  'Late rush': 'Runs on third and fourth down.',
  'Late pass': 'Passes on third and fourth down.',
};
