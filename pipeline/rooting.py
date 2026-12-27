"""The cheering guide: for every team, which side to pull for in each game.

Each game's result is flipped in every simulated season (pipeline/races.py) and
all the teams' chances are worked out again, so a game between two other teams
gets a number for yours too. Written to rooting.json:

    words    {outcome: what it is called}
    end      the last period of the regular season
    periods  {week or date: {
        now    {team: {outcome: chance}} with every finished game counted (games to come)
        before, after  the same, from before and after the period (results)
        next   {team: [[game, side to cheer for, outcome, chance if they win, chance if they lose], ...]}
        done   {team: [[game, side to cheer for, outcome, chance before, chance after], ...]}
        range  {team: [outcome, chance if every game goes right, if every game goes wrong]}}}

A row's outcome is the one the game moves most; rows are ordered by how much
all of them move together (weighted as in Race.PRIZES).
"""
MIN_GAP = 0.003  # a game that moves a team's chance by less is lost in the noise
RECENT = {"weeks": 2, "days": 7}  # finished periods that keep their guide
RANGES = 2  # upcoming periods that get a best and worst case


class Guide:
    def __init__(self, race, words, periods):
        """periods: (key, period number, games) for each week or day, in order."""
        self.race = race.finer()
        self.words = {k: words[k] for k in ("in", *race.PRIZES)}
        self.weight = {"in": 1.0, **race.PRIZES}
        reg = [(k, n, gs) for k, n, gs in periods if any(g["id"] in race.col for g in gs)]
        self.end = reg[-1][0] if reg else None
        played = [n for _, n, gs in reg if any(g["status"] == "final" for g in gs)]
        self.recent = set(played[-RECENT["weeks" if isinstance(self.end, int) else "days"]:])
        self.periods, self.current = {}, None

    def odds(self):
        return {t: {k: round(float(v[i]), 4) for k, v in self._odds.items()} for t, i in self.race.ix.items()}

    def add(self, key, when, games):
        """Work out one period's games from where the race stands. Returns each game's swing."""
        race = self.race
        games = [g for g in games if g["id"] in race.col]
        swings = {g["id"]: race.swing(g["id"]) for g in games}
        self._odds = race.odds()
        p = self.periods.setdefault(key, {})
        p["now" if when == "next" else "before"] = self.odds()
        if when == "next" and self.current is None:
            self.current = p["now"]
        p[when] = {t: rows for t in race.teams if (rows := self.rows(t, games, swings, when))}
        if when == "next" and sum("range" in x for x in self.periods.values()) < RANGES:
            p["range"] = {t: self.range(t, rows[0][2], swings) for t, rows in p["next"].items()}
        return swings

    def rows(self, t, games, swings, when):
        i, out = self.race.ix[t], []
        for g in games:
            moves = {k: float(home[i] - road[i]) for k, (_, home, road) in swings[g["id"]].items()}
            total = sum(self.weight[k] * v for k, v in moves.items())
            home = total > 0
            k = max(moves, key=lambda k: self.weight[k] * moves[k] * (1 if home else -1))
            if abs(moves[k]) < MIN_GAP:
                continue
            now, h, a = (float(x[i]) for x in swings[g["id"]][k])
            side = g["home"] if home else g["away"]
            if when == "done":
                if g["home_score"] == g["away_score"]:
                    continue
                x, y = now, h if g["home_score"] > g["away_score"] else a
            else:
                x, y = (h, a) if home else (a, h)
            out.append((abs(total), [g["id"], side, k, round(x, 4), round(y, 4)]))
        return [r for _, r in sorted(out, key=lambda r: (-r[0], r[1][0]))]

    def range(self, t, k, swings):
        """A team's chance if every game goes its way, and if none does."""
        i = self.race.ix[t]
        good = {gid: bool(s[k][1][i] > s[k][2][i]) for gid, s in swings.items() if s[k][1][i] != s[k][2][i]}
        return [k, round(self.race.given(good, t, k), 4), round(self.race.given({g: not h for g, h in good.items()}, t, k), 4)]

    def data(self):
        """Everything, with each finished period's odds afterwards: those before the next one."""
        done = [p for p in self.periods.values() if "before" in p]
        for p, q in zip(done, done[1:] + [None]):
            after = p.get("now") or (q["before"] if q else self.current)
            if after:
                p["after"] = after
        return {"words": self.words, "end": self.end, "periods": self.periods}
