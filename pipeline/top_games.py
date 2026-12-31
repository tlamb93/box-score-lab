"""The best games and the biggest playoff games of every week or day.

`annotate` adds "top" to each period of a sport's index.json:

    {"next": {"best": [...], "playoff": [...]}, "done": {"best": [...], "playoff": [...]}}

"next" ranks games still to come and "done" finished ones, each list at most
three long, best first. An entry is {"id", "why"} or, for playoff races,
{"id", "lines": [{"t": team, "text"}]}. "next" also has "both": the games to
come that do best on the two lists combined (see _both).

Best games to come: how good the two teams have been this season, by one number
per league (net rating in the NBA, 5-on-5 xG per 60 minutes for minus against in the NHL, EPA
per play for minus allowed in football), the weaker team counting five times
as much. Best results:
how much the win chance moved, how open the ending was, how unlikely the
winner once looked, and how good the teams were coming in.

Playoff games: see pipeline/races.py. In the playoffs themselves, by what the
game settles.
"""
import json
import math
import os
from collections import namedtuple

import numpy as np

import predict
import rooting

TOP = 3
# How much more the weaker team counts in a game to come. At 2, one great team
# lifts too many mismatches; much higher, and two middling teams beat a good
# team against a great one.
WEAKER = 5
MIN_STAKE = 0.02  # a game that moves nobody's chances by this much isn't listed

# What a score model was fit on, so it can be refit as of an earlier date.
# played: finished games with period, home, away, hs, as_, neutral
Fit = namedtuple("Fit", "played prior lam half group pool sd")

# The number games to come are ranked by. value: team -> this season's figure
# (higher is better); label: its name; show: a figure -> text
Quality = namedtuple("Quality", "value label show")


def signed(v, d):
    s = f"{abs(v):.{d}f}"
    return ("" if float(s) == 0 else "+" if v > 0 else "\u2212") + s


def epa_quality(base):
    """EPA per play minus EPA per play allowed, from the numbers on the Teams page."""
    path = os.path.join(base, "teams.json")
    if not os.path.exists(path):
        return None
    with open(path) as fh:
        teams = json.load(fh)["teams"]

    def cell(t, title):
        return next((r["cell"]["v"] for s in t["sections"]["all"] if s["title"] == title for r in s["rows"] if r["key"] == "epa_play"), None)

    both = {t: (cell(d, "Offense"), cell(d, "Defense")) for t, d in teams.items()}
    return Quality({t: o - d for t, (o, d) in both.items() if o is not None and d is not None}, "EPA/play differential", lambda v: signed(v, 2))

# what a chance is for
WORDS = {"in": "Playoffs", "div": "Division title", "bye": "First-round bye", "top6": "Skipping the play-in", "seed1": "First in the conference"}
UNIT = {"nfl": "point", "cfb": "point", "nba": "point", "nhl": "goal"}


def ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def pct(p):
    return "under 1%" if p < 0.01 else "over 99%" if p > 0.99 else f"{100 * p:.0f}%"


class Ratings:
    """The score model as it stood before a period, with each team's rank."""

    def __init__(self, fit, period=None):
        p = fit.played if period is None else fit.played[fit.played["period"] < period]
        self.ok = len(p) > 0 or bool(fit.prior)
        if not self.ok:
            return
        self.model = predict.Model(p, fit.lam, fit.group, fit.prior, fit.half)
        self.sd = fit.sd
        net = {t: self.model.off[t] - self.model.dfn[t] for t in self.model.off if fit.pool is None or t in fit.pool}
        self.rank = {t: i + 1 for i, t in enumerate(sorted(net, key=lambda t: -net[t]))}
        self.fall = max(1.0, len(net) * (0.18 if len(net) > 60 else 0.35))

    def strength(self, g):
        """0-1: how good a pairing this is; the weaker team counts more."""
        s = sorted(math.exp(-(self.rank[t] - 1) / self.fall) if t in self.rank else 0.0 for t in (g["home"], g["away"]))
        return 0.6 * s[0] + 0.4 * s[1]

    def pairing(self, g):
        r = sorted(self.rank[t] for t in (g["home"], g["away"]) if t in self.rank)
        return f"{ordinal(r[0])} vs {ordinal(r[1])} in our ratings" if len(r) == 2 else ""


def drama(wp, home_won=None, jumbled=False):
    """How a finished game went, from its home win chance over time [[x, p], ...]:
    movement, how open the last stretch was, and the winner's lowest chance.
    jumbled: the college feed has plays out of order and stray points from the
    other team's side, so sort by the clock and take a running median. That is
    good enough for how much a game moved, but not to quote a chance from."""
    end = wp[-1:]
    if jumbled:
        body = sorted(wp[:-1], key=lambda q: q[0])
        ps = [q[1] for q in body]
        wp = [[q[0], float(np.median(ps[max(0, i - 3):i + 4]))] for i, q in enumerate(body)] + end
    x = np.array([p[0] for p in wp], dtype=float)
    p = np.array([q[1] for q in wp], dtype=float)
    if len(p) < 10 or x[-1] <= 0:
        return None
    won = p if (p[-1] >= 0.5 if home_won is None else home_won) else 1 - p
    late = (x >= 0.88 * x[-1]) & (np.arange(len(p)) < len(p) - 1)  # the last point is the result itself
    open_ = 4 * p[late] * (1 - p[late])
    return {"move": float(np.abs(np.diff(p[:-1])).sum()), "late": float(open_.mean()) if late.any() else 0.0, "low": float(won[:-1].min())}


def _dramas(base, games, jumbled=False):
    """drama() for every finished game, read from the season's game files."""
    want = {g["id"]: g for g in games if g["status"] == "final"}
    out = {}
    folder = os.path.join(base, "games")
    for f in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        if f.endswith(".json"):
            with open(os.path.join(folder, f)) as fh:
                for gid, g in json.load(fh).items():
                    if gid in want and g.get("wp"):
                        d = drama(g["wp"], want[gid]["home_score"] > want[gid]["away_score"], jumbled)
                        if d:
                            out[gid] = d
    return out


def _matchups(games, quality):
    """Games to come by how good both teams are: [(score, id, why)], best first."""
    rows = []
    for g in games:
        two = [(quality.value[t], t) for t in (g["away"], g["home"]) if t in quality.value]
        if len(two) < 2:  # a team without numbers yet, or an FCS opponent
            continue
        worse, better = sorted(v for v, _ in two)
        why = f"{quality.label}: " + ", ".join(f"{t} {quality.show(v)}" for v, t in two)
        rows.append(((WEAKER * worse + better) / (WEAKER + 1), g["id"], why))
    return sorted(rows, key=lambda r: (-r[0], r[1]))


def _best_done(games, R, dramas, ref, sport, name, behind=None):
    rows = []
    for g in games:
        m = abs(g["home_score"] - g["away_score"])
        d = dramas.get(g["id"])
        down = None if behind is None else behind.get(g["id"], 0)
        if d and down is not None:
            x = 0.4 * min(1, d["move"] / ref) + 0.4 * math.exp(-max(0, m - 1) / 8) + 0.2 * min(1, down / 21)
        elif d:
            x = 0.4 * min(1, d["move"] / ref) + 0.4 * d["late"] + 0.2 * max(0, 1 - 2 * d["low"])
        else:  # no play-by-play yet: go by the score
            x = 0.6 * math.exp(-m / (0.5 * R.sd)) + (0.2 if g["ot"] else 0)
        why = []
        if g.get("so"):
            why.append("shootout")
        elif g["ot"]:
            why.append("overtime")
        if m == 0:
            why.append("ended tied")
        elif not g.get("so"):
            why.append(f"won by {m} {UNIT[sport]}{'s' if m != 1 else ''}")
        if down is not None and down >= 10 and m:
            why.append(f"{name(g['home'] if g['home_score'] > g['away_score'] else g['away'])} came back from {down:.0f} down")
        elif d and down is None and d["low"] < 0.2 and m:
            who = name(g["home"] if g["home_score"] > g["away_score"] else g["away"])
            why.append(f"{who} were {'' if d['low'] < 0.01 else 'at '}{pct(d['low'])} to win at one point")
        elif R.pairing(g):
            why.append(R.pairing(g))
        text = " · ".join(why)
        rows.append((0.6 * x + 0.4 * R.strength(g), g["id"], text[0].upper() + text[1:]))
    return [{"id": i, "why": w} for _, i, w in sorted(rows, key=lambda r: (-r[0], r[1]))[:TOP]]


def _stakes(games, race, name, words, swings=None):
    """Regular-season games by how far they move both teams' chances: [(total, id, lines)], biggest first."""
    weight = {"in": 1.0, **race.PRIZES}
    rows = []
    for g in games:
        if g["id"] not in race.col:
            continue
        o = race.game(g["id"], (swings or {}).get(g["id"]))
        sides = []
        for t in (g["home"], g["away"]):
            if t not in o["in"]:  # an FCS opponent
                continue
            parts = {k: weight[k] * abs(o[k][t][1] - o[k][t][2]) for k in o}
            k = max(parts, key=parts.get)
            sides.append((sum(parts.values()), abs(o[k][t][1] - o[k][t][2]), t, k, o[k][t]))
        sides.sort(key=lambda s: -s[0])
        if sides[0][1] < MIN_STAKE:
            continue
        lines = []
        for total, gap, t, k, (now, win, lose) in sides:
            if lines and (gap < MIN_STAKE or total < 0.25 * sides[0][0]):
                continue
            what = words[k]
            if g["status"] == "final":
                us, them = (g["home_score"], g["away_score"]) if t == g["home"] else (g["away_score"], g["home_score"])
                if us == them:
                    continue
                lines.append({"t": t, "text": f"{what}: {'up' if us > them else 'down'} from {pct(now)} to {pct(win if us > them else lose)}"})
            else:
                lines.append({"t": t, "text": f"{what}: {pct(win)} with a win, {pct(lose)} with a loss"})
        if lines:
            rows.append((sum(s[0] for s in sides), g["id"], lines))
    return sorted(rows, key=lambda r: (-r[0], r[1]))


def _knockout(games, R, post):
    """Playoff games, by what they settle: [(weight, id, lines)], biggest first.
    post maps id -> (weight, text before, text after)."""
    rows = [(post[g["id"]][0], R.strength(g), g["id"], post[g["id"]][2 if g["status"] == "final" else 1]) for g in games if g["id"] in post]
    return [(w, i, [{"t": None, "text": t}]) for w, _, i, t in sorted(rows, key=lambda r: (-r[0], -r[1], r[2]))]


def _both(matchups, stakes, quality):
    """Games to come that are good and matter: the matchup score (as a share
    of a bell curve of the league's teams, 0-1) times the square root of what is at
    stake. The root keeps one huge swing between poor teams from outranking
    everything; multiplying means a game needs some of both."""
    v = list(quality.value.values())
    mean, sd = float(np.mean(v)), float(np.std(v)) or 1.0
    stake = {i: (x, lines) for x, i, lines in stakes}
    rows = [(predict._phi((s - mean) / sd) * math.sqrt(stake[i][0]), i, [{"t": None, "text": why}, *stake[i][1]]) for s, i, why in matchups if i in stake]
    return [{"id": i, "lines": lines} for _, i, lines in sorted(rows, key=lambda r: (-r[0], r[1]))[:TOP]]


def annotate(idx, base, fit, race=None, post=None, period_of=None, words=None, behind=None, quality=None):
    """idx: a season's index.json as a dict (changed in place). race: a
    races.Race or None. post: see _knockout. period_of: a period of idx -> the
    model's period number (the week by default). behind: id -> the winner's
    biggest deficit, for a sport whose win chances can't be quoted. quality: a
    Quality, to rank the games to come by.
    Returns the cheering guide (pipeline/rooting.py), or None for a sport without one."""
    sport, teams = idx["sport"], idx["teams"]
    periods = idx.get("days") or idx["weeks"]
    period_of = period_of or (lambda p: p["week"])
    words = {**WORDS, **(words or {})}
    # colleges go by school, the rest by nickname
    name = lambda t: (teams.get(t) or {}).get("city" if sport == "cfb" else "name") or t
    dramas = _dramas(base, [g for p in periods for g in p["games"]], jumbled=sport == "cfb")
    ref = float(np.percentile([d["move"] for d in dramas.values()], 95)) if dramas else 1.0
    now, racing = Ratings(fit), None
    # the cheering guide, for the games ahead and the latest results
    guide = rooting.Guide(race, words, [(p.get("date") or p["week"], period_of(p), p["games"]) for p in periods]) if race is not None and race.GUIDE_SIMS else None
    for p in periods:
        top = {}
        done = [g for g in p["games"] if g["status"] == "final"]
        nxt = [g for g in p["games"] if g["status"] != "final" and g.get("proj")]
        for key, games in (("next", nxt), ("done", done)):
            if not games:
                continue
            per = period_of(p)
            R = Ratings(fit, per) if key == "done" else now
            if not R.ok:
                continue
            ahead = _matchups(games, quality) if key == "next" and quality else []
            out = {"best": _best_done(games, R, dramas, ref, sport, name, behind) if key == "done" else [{"id": i, "why": w} for _, i, w in ahead[:TOP]]}
            big = _knockout(games, R, post or {})
            if race is not None and any(g["id"] in race.col for g in games) and (len(big) < TOP or guide):
                recent = guide and per in guide.recent
                r = guide.race if guide and (key == "next" or recent) else race
                if key == "done":
                    r.start(R.model, per)
                    racing = None if r is racing else racing  # the shared race now stands at an earlier date
                elif racing is None:
                    racing = r.start(R.model, float("inf"))  # every finished game counts
                swings = guide.add(p.get("date") or p["week"], key, games) if guide and (key == "next" or recent) else None
                if len(big) < TOP:
                    big += _stakes(games, r, name, words, swings)
            if big or race is not None:  # with no race to play out there is nothing to say about the regular season
                out["playoff"] = [{"id": i, "lines": lines} for _, i, lines in big[:TOP]]
                if ahead:
                    out["both"] = _both(ahead, big, quality)
            top[key] = out
        if top:
            p["top"] = top
    return guide.data() if guide else None


def series(games, rounds, best_of=7):
    """Best-of-seven playoff games -> {id: (weight, before, after)}. games: every
    playoff game in date order. rounds: id -> (number, name)."""
    need = best_of // 2 + 1
    won, out = {}, {}

    def chance(w, l):  # of taking an even series from w-l
        if w == need or l == need:
            return float(w == need)
        return 0.5 * chance(w + 1, l) + 0.5 * chance(w, l + 1)

    for g in games:
        n, label = rounds[g["id"]]
        w = won.setdefault((n, *sorted((g["home"], g["away"]))), {g["home"]: 0, g["away"]: 0})
        h, a = w[g["home"]], w[g["away"]]
        played = h + a + 1
        lead, hi, lo = (g["home"], h, a) if h >= a else (g["away"], a, h)
        if h == a == need - 1:
            before = f"Game {played}: the winner takes the series"
        elif hi == need - 1:
            before = f"Game {played}: {lead} can win the series, up {hi}–{lo}"
        elif h == a:
            before = f"Game {played}, series tied {h}–{a}" if h else "Game 1"
        else:
            before = f"Game {played}, {lead} leads {hi}–{lo}"
        after = before
        weight = n + 4 * (chance(h + 1, a) - chance(h, a + 1))
        if g["status"] == "final" and g["home_score"] != g["away_score"]:
            t = g["home"] if g["home_score"] > g["away_score"] else g["away"]
            o = g["away"] if t == g["home"] else g["home"]
            w[t] += 1
            x, y = w[t], w[o]
            after = f"{t} won the series {x}–{y}" if x == need else f"Series tied {x}–{y}" if x == y else f"{t} leads {x}–{y}" if x > y else f"{o} still leads {y}–{x}"
        out[g["id"]] = (weight, f"{label} · {before}", f"{label} · {after}")
    return out
