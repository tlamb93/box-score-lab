# Box Score Lab

A scores app with advanced box scores for the NFL, college football (FBS) and the NBA; other sports plug in
through a sport registry.

* **Scoreboard**: every game of a week with final scores, kickoff times for
  upcoming games, and the week's leaders (passing, rushing and receiving EPA;
  best offensive and defensive games).
* **Deserved to win**: a small meter at the bottom of every finished game's
  card, with each team's share of games played like that one. It is the luck
  meter's number, copied into `index.json` by `pipeline/build.py`. The tile's color comes from
  the winner's share: easily deserved, toss-up, or didn't
  deserve it (yellow blended into red when the game was close).
* **Top games**: above the scores, the three best games and the three with the
  biggest playoff implications, for games to come and for results, plus the
  three games to come that do best on both
  (`pipeline/top_games.py`; playoff odds from `pipeline/races.py`).
* **Cheering guide** (NFL, NBA, NHL): pick favorite teams on the scores page or
  a team page, and see which side to pull for in each game and how far the
  result moves your team's playoff, division or seeding chances
  (`pipeline/rooting.py`, written to `rooting.json`). Favorites are kept in the
  browser. Regular season only.
* **Game page**: win probability chart, top 10 plays by EPA and by win
  probability swing, offensive / defensive / field position & penalties /
  turnover team stats, per-team splits, passing, rushing and receiving tables,
  and every fourth-down decision against the fourth-down model. Each game also
  has a "how it was decided" summary and an analyst-style write-up for both
  offenses and both defenses (judged against what each team had done coming
  in, and whether the play calling followed what was working), a luck meter
  (expected score from success rate, explosive plays, drives, field position
  and expected giveaways, where a fumble counts as half a giveaway), a
  offense and defense fingerprint radars, and notable season bests and worsts.
* **Season numbers with league ranks**: at the top of every box score and
  preview. NFL and college: net, offense and defense EPA/play (`epa.json`); NBA: net
  rating (`netrtg.json`); NHL: 5-on-5 expected goals for minus against per 60
  minutes (`xgd.json`). Previews use the season to date; box scores use the
  numbers going into that game.
* **Previous and next game**: buttons at the top of every box score and preview
  step through the league's games in scoreboard order (`web/js/views/step.js`).
* **Fingerprints**: twelve spokes, the same for offense and defense, so the
  shape shows identity: passing on the right, running on the left, big plays
  at the top, third down / turnovers / red zone at the bottom.
* **Red deciding areas** on the matchup fingerprints: on previews, the spokes
  that could decide the game; on finished games, the winner's fewest edges that
  cover the final margin. Picked by points, not by the widest gap
  (`web/js/deciders.js`; weights in `web/js/fpweights.js`, refit with
  `tools/fit_deciders.py`, checked with `tools/check_deciders.mjs`).
* **Scouting reports** on team pages: offensive and defensive identity,
  strengths, weaknesses, how to beat the team, and its five best and five
  toughest matchups (unit vs. unit, half quality and half style fit).
* **Fourth-down explorer**: tap any fourth-down decision to see the model's
  go / kick / punt call for every distance and field position.
* **Compare**: two players side by side, with an EPA-by-game chart.
* **Tap to explain**: tap any stat chip for its definition, the season median
  and how many team-games are in the pool.
* **How it works**: data sources, models and a glossary.
* **Matchup previews** for upcoming games: each offense against the other
  defense with league ranks, recent form, key players and the betting line,
  plus a short strengths-and-weaknesses write-up for each team that weighs
  what it does well against what the opponent does well or badly.
* **Scheme & Strategy** (NFL previews): each offense's identity, personnel and
  formations, the head coach's fourth-down aggressiveness and decision
  quality, and man/zone and specific coverage rates.
* **Weather and roof** at the top of NFL previews: outdoors, dome, or partial
  dome (retractable roof or open sides), with the kickoff forecast.
* **The takeaway**: under each offensive and defensive game write-up, a
  one-line summary in a coach's or analyst's voice. The lines are generic
  and are not quotes from real people. Each is picked by the main theme of
  the write-up, and no line repeats within a game.
* **Teams**: league table by net EPA/play, and a page per team with an EPA
  trend chart, a season story chart, a fingerprint radar, game log, season stats with league ranks, and player totals.
* **Leaders**: season leaderboards for passing, rushing and receiving.
* **Player pages**: game logs with per-game percentile shading and season totals.
* **Neutral situations only**: a switch that leaves out plays when either team's
  win probability is below 10% or above 90% (garbage time), for game and team
  stats.
* **Percentile colours**: every stat chip is shaded by its percentile against
  **all team-games of the same season up to and including that week**. Purple
  is below the median, green above, and a deeper colour means further from 50.
  Stats where lower is better (points allowed, turnovers, INTs, fumbles) are
  inverted so green is always good. "Show percentiles" swaps values for the
  percentile numbers.

## Run it

```bash
pip install -r requirements.txt
python3 pipeline/build.py nfl --season 2025 2026   # writes web/data/
cd web && python3 -m http.server 8000             # open http://localhost:8000
```

`./update.sh` re-downloads the current season and rebuilds. nflverse updates
play-by-play nightly during the season, so schedule it once a day.

## Data

* Play-by-play: nflverse (`play_by_play_<season>.parquet`), including nflfastR's
  EPA, success, CPOE and series fields.
* Schedule and scores: `nflverse/nfldata` `games.csv`.
* Pressure and time to throw: nflverse participation data (2025 only so far).

* Formations, motion, play action, box and blitz: FTN charting via nflverse.
* Personnel groupings and coverage by play: nflverse participation, which comes
  out after the season; until then previews show last season's, labelled.
  Receivers, tight ends and backs per snap come from this season's snap counts.
* Kickoff weather: NOAA's National Blend of Models text bulletins, plus ESPN's
  scoreboard for the sky and games more than three days out.

Output goes to `web/data/<sport>/<season>/`. A season still being played gets
one file per game (`games/<game_id>.json`). A finished season gets one file per
week (`games/week_NN.json`), which keeps the file count low; `index.json` says
which layout a season uses (`bundled`).

## Stat definitions

**Team (offense)**: plays are every pass or rush with an EPA, including plays
nullified by penalty (rbsdm.com's filter). Success = EPA > 0. SCR = share of
series that earn a new first down or TD, split by the series' first play.
Explosive = 12+ yards. Red zone TD rate = drives with a snap at the opponent's
20 or closer that end in a TD.

**Team (defense)**: havoc = tackle for loss, sack, INT, forced fumble or pass
breakup, once per play. Runs stuffed = designed runs for 0 or fewer yards.
Three-and-outs = opponent drives with no first down, 3 or fewer snaps, ending in
a punt. Points allowed/drive counts every opponent drive with a scrimmage play.

**Passing**: Comp/Att, Comp%, CPOE (nflfastR), EPA and EPA/play (dropbacks use
`qb_epa`, plus designed runs), pass yards, TD, INT, sacks, sack yards, rushes,
rush yards. When nflverse has published the season's participation file
(usually after the season), also time to throw, pressure rate and EPA per
dropback when clean vs. pressured.

**Team extras**: pass rate over expected (nflfastR `xpass`), average starting
field position for and against, penalties and penalty yards.

**Fourth downs** (`pipeline/sports/nfl/fourth.py`): expected points of going
for it, kicking and punting from league results of the last three seasons plus
the current one. It ignores score and clock, so late-game calls are flagged.

**Rushing**: rushes, yards, TD, fumbles, YPC, RYE (rush yards expected), ROYE
(yards over expected), EPA/rush, EPA. RYE comes from `pipeline/sports/nfl/rye.py`.
It is a situational model trained on the last three seasons plus the current
one: the average gain from the same field position, down, distance, formation
and scramble/designed run, with small samples shrunk toward broader situations.
It is not tracking data, unlike NFL Next Gen Stats.

**Receiving**: targets, target % (share of team targets), receptions, yards,
aDOT, air yards, air yards % (share of team air yards), YAC, YAC over expected
(nflfastR `xyac_mean_yardage`), TD, EPA, EPA/target.

Player chips are shaded only for player-games with at least 10 attempts, 5
rushes or 3 targets, against every such player-game of the season so far.

## Adding a sport

1. `pipeline/sports/<id>/__init__.py` exposing `SPORT` and
   `build(season, out_dir, cache_dir, refresh)`, writing
   `web/data/<id>/<season>/index.json` and `games/week_<n>.json` (an object of game id → game) in the same
   shape as the NFL (compare sections + player tables of `{v, p}` cells).
2. Register it in `pipeline/sports/__init__.py`.
3. Add `web/js/sports/<id>.js` and register it in `web/js/sports/index.js`.

The front end renders sections, columns, formats and percentiles straight from
the JSON, so a new sport mostly needs only its pipeline.


## College football (`pipeline/sports/cfb`)

Built from cfbfastR play-by-play (sportsdataverse releases) with the NFL
football engine. `adapt.py` maps the college columns onto the nflverse names
and reads what's missing from the play text: catch and target spots (air
yards, aDOT, YAC), targets on incompletions, shotgun, and penalties.
`models.py` fits college completion probability (CPOE), expected YAC and
expected pass rate. Percentile pools are FBS-vs-FBS games; team pages are FBS
only. Player logs are written one file per conference (`players.json`
`shards`). Early 2025 (weeks 1-8) has plain play text, so the 2025 season
leaves out air-yards stats and fits RYE without formation.

    python3 pipeline/build.py cfb --season 2025 2026

## NBA (`pipeline/sports/nba`)

ESPN team and player box scores, schedules and play-by-play from the
sportsdataverse releases. Ratings per 100 possessions, four factors, player
rates (Basketball-Reference formulas) and Game Score.

    python3 pipeline/build.py nba --season 2026 2027

## Daily update

The app is served as a Claude artifact (slug `cca4d435-c211-46cc-ad4c-babb93c3fa07`).
A scheduled Claude session refreshes it every morning:

1. `./update.sh` downloads the current seasons' data (nflverse, sportsdataverse,
   ESPN's NBA injury report) into `.cache/` and rebuilds the NFL, college
   football and NBA JSON into `web/data/`. Last season's rating seeds come from `seed/`.
2. `python3 tools/changed.py` lists the files under `web/` whose contents
   differ from what the artifact has (`tools/uploaded.json` holds the hashes
   from the last upload), split into upload-sized batches.
3. Each batch is uploaded to the artifact (patch mode, so other files stay).
4. `python3 tools/changed.py --mark` records the upload; `tools/uploaded.json`
   and `web/data/manifest.json` are committed so the next run starts from them.

### Copy without a sign-in

`.github/workflows/pages.yml` also puts the app on GitHub Pages
(https://tlamb93.github.io/box-score-lab/), which anyone can open. It builds
both seasons of every sport itself, each morning and after every change on
`main`, so it doesn't depend on the artifact. Last season is kept in the
Actions cache until the pipeline changes. If any build fails, the site stays
as it was. Pages must be set to deploy from GitHub Actions in the repository
settings.

Built JSON (`web/data/*`) and downloads (`.cache/`) are not committed.
