"""Helpers shared by every sport."""
import json
import math
import os

import numpy as np


def season_to_date_percentiles(values, weeks, higher_is_better=True, pool_mask=None):
    """For each row i, the percentile (0-100) of values[i] among all rows with
    week <= weeks[i] (that is, every team-game of the season up to and including
    that week). NaN values get None and are left out of every pool."""
    values = np.asarray(values, dtype=float)
    weeks = np.asarray(weeks)
    pm = np.ones(len(values), bool) if pool_mask is None else np.asarray(pool_mask, bool)
    out = [None] * len(values)
    for w in np.unique(weeks):
        pool = values[(weeks <= w) & ~np.isnan(values) & pm]
        if len(pool) == 0:
            continue
        pool = np.sort(pool)
        for i in np.where(weeks == w)[0]:
            v = values[i]
            if math.isnan(v):
                continue
            below = np.searchsorted(pool, v, side="left")
            equal = np.searchsorted(pool, v, side="right") - below
            p = 100.0 * (below + 0.5 * equal) / len(pool)
            out[i] = round(p if higher_is_better else 100.0 - p)
    return out


def clean(x):
    """Make numpy/pandas values JSON friendly."""
    if isinstance(x, dict):
        return {k: clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.floating, float)):
        f = float(x)
        return None if math.isnan(f) or math.isinf(f) else round(f, 4)
    if x is None:
        return None
    try:
        if x != x:  # pandas NA / NaN
            return None
    except (TypeError, ValueError):
        pass
    return x


def write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(clean(obj), f, separators=(",", ":"))


def rank_table(*cols):
    """{team: [value, league rank, ...]}, one pair per (Series by team, higher is better)."""
    out = {}
    for s, high in cols:
        s = s.dropna()
        rank = s.rank(ascending=not high, method="min")
        for t in s.index:
            out.setdefault(t, []).extend([round(float(s[t]), 3), int(rank[t])])
    return {t: v for t, v in out.items() if len(v) == 2 * len(cols)}


def ranks_by_day(dates, before, now):
    """The strip near the top of every game: "now" is the season to date, "days"
    how it stood going into each day with finished games. before(date) gives the
    rank_table from games before that day."""
    dates = sorted(dates)
    return {"now": now, "days": {d: before(d) for d in dates[1:]}}


def season_to_date_stats(values, weeks, pool_mask=None):
    """Median and count of the season-to-date pool for every week."""
    values = np.asarray(values, dtype=float)
    weeks = np.asarray(weeks)
    pm = np.ones(len(values), bool) if pool_mask is None else np.asarray(pool_mask, bool)
    out = {}
    for w in np.unique(weeks):
        pool = values[(weeks <= w) & ~np.isnan(values) & pm]
        out[int(w)] = (float(np.median(pool)) if len(pool) else None, int(len(pool)))
    return out


def season_to_date_rank(values, weeks, higher_is_better=True):
    """Rank (1 = best) of each row within the season-to-date pool, and the
    pool size. NaN rows get (None, n)."""
    values = np.asarray(values, dtype=float)
    weeks = np.asarray(weeks)
    sgn = 1 if higher_is_better else -1
    ranks, sizes = [None] * len(values), [0] * len(values)
    for w in np.unique(weeks):
        pool = np.sort(sgn * values[(weeks <= w) & ~np.isnan(values)])
        for i in np.where(weeks == w)[0]:
            sizes[i] = len(pool)
            if not math.isnan(values[i]):
                ranks[i] = int(len(pool) - np.searchsorted(pool, sgn * values[i], side="right") + 1)
    return ranks, sizes


FORM_SPANS = (5, 10, 15)


def recent_form(tg, team_col, day_col, won, lost, f, a, otl=None, poss=None, spans=FORM_SPANS):
    """Each team's form entering a day: for the last n games played before it,
    the record and a rate. With poss, the rate is net rating (100 x (f - a) /
    poss); otherwise it is the share f / (f + a), e.g. xG%. Returns a function
    form(team, day) -> {"5": {"n", "w", "l", ["otl"], "v"}, ...} or None."""
    by = {}
    cols = [day_col, won, lost, f, a] + ([otl] if otl else []) + ([poss] if poss else [])
    for t, sub in tg.sort_values(day_col).groupby(team_col):
        by[t] = sub[cols].to_numpy(dtype=float)

    def form(team, day):
        arr = by.get(team)
        if arr is None:
            return None
        arr = arr[arr[:, 0] < day]
        if not len(arr):
            return None
        out = {}
        for n in spans:
            x = arr[-n:]
            F, A = x[:, 3].sum(), x[:, 4].sum()
            r = {"n": int(len(x)), "w": int(x[:, 1].sum()), "l": int(x[:, 2].sum())}
            if otl:
                r["otl"] = int(x[:, 5].sum())
            if poss:
                P = x[:, -1].sum()
                r["v"] = round(100 * (F - A) / P, 1) if P else None
            else:
                r["v"] = round(F / (F + A), 4) if F + A else None
            out[str(n)] = r
        return out
    return form


# ---- standings: where each team would be seeded if the playoffs started today ----
NHL_DIVS = {
    "Atlantic": ("East", ["BOS", "BUF", "DET", "FLA", "MTL", "OTT", "TBL", "TOR"]),
    "Metropolitan": ("East", ["CAR", "CBJ", "NJD", "NYI", "NYR", "PHI", "PIT", "WSH"]),
    "Central": ("West", ["CHI", "COL", "DAL", "MIN", "NSH", "STL", "UTA", "WPG"]),
    "Pacific": ("West", ["ANA", "CGY", "EDM", "LAK", "SEA", "SJS", "VAN", "VGK"]),
}
NBA_CONF = {
    "East": ["ATL", "BKN", "BOS", "CHA", "CHI", "CLE", "DET", "IND", "MIA", "MIL", "NY", "ORL", "PHI", "TOR", "WSH"],
    "West": ["DAL", "DEN", "GS", "HOU", "LAC", "LAL", "MEM", "MIN", "NO", "OKC", "PHX", "POR", "SA", "SAC", "UTAH"],
}
_ORD = lambda n: f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def nhl_standings(rows):
    """rows: one per team-game with team, win, ot (went past regulation), so (shootout).
    Ranks by points, then points %, regulation wins, regulation + overtime wins, wins.
    Playoffs: the top three in each division, then two wild cards per conference."""
    rec = {}
    for r in rows:
        x = rec.setdefault(r["team"], {"gp": 0, "w": 0, "l": 0, "otl": 0, "rw": 0, "row": 0})
        x["gp"] += 1
        if r["win"]:
            x["w"] += 1
            x["rw"] += not r["ot"]
            x["row"] += not r["so"]
        elif r["ot"]:
            x["otl"] += 1
        else:
            x["l"] += 1
    for x in rec.values():
        x["pts"] = 2 * x["w"] + x["otl"]
    key = lambda t: (-rec[t]["pts"], -rec[t]["pts"] / max(1, 2 * rec[t]["gp"]), -rec[t]["rw"], -rec[t]["row"], -rec[t]["w"], t)
    out = {}
    for conf in ("East", "West"):
        divs = {d: sorted([t for t in ts if t in rec], key=key) for d, (c, ts) in NHL_DIVS.items() if c == conf}
        order = sorted([t for d in divs.values() for t in d], key=key)
        top3 = {t: (d, i + 1) for d, ts in divs.items() for i, t in enumerate(ts[:3])}
        wc = [t for t in order if t not in top3]
        for t in order:
            d = next(d for d, ts in divs.items() if t in ts)
            x = rec[t]
            s = {"conf": conf, "div": d, "rank": order.index(t) + 1, "of": len(order), "w": x["w"], "l": x["l"], "otl": x["otl"], "pts": x["pts"], "gp": x["gp"]}
            if t in top3:
                s["spot"] = f"{d} {top3[t][1]}"
                s["in"] = True
            elif wc.index(t) < 2:
                s["spot"] = f"Wild card {wc.index(t) + 1}"
                s["in"] = True
            else:
                gap = rec[wc[1]]["pts"] - x["pts"] if len(wc) > 1 else 0
                s["spot"] = f"{gap} pt{'s' if gap != 1 else ''} out of a wild card" if gap > 0 else "Out on tiebreakers"
                s["in"] = False
            s["text"] = f"{_ORD(s['rank'])} in the {conf} · {s['spot']}"
            out[t] = s
    return out


def nba_standings(rows):
    """rows: team, win, diff (points scored minus allowed). Seeds by win %, then point
    differential (the league's own tiebreakers start with head-to-head, not modelled here).
    1-6 make the playoffs, 7-10 the play-in."""
    rec = {}
    for r in rows:
        x = rec.setdefault(r["team"], {"w": 0, "l": 0, "diff": 0})
        x["w" if r["win"] else "l"] += 1
        x["diff"] += r["diff"]
    key = lambda t: (-rec[t]["w"] / max(1, rec[t]["w"] + rec[t]["l"]), -rec[t]["diff"], t)
    out = {}
    for conf, ts in NBA_CONF.items():
        order = sorted([t for t in ts if t in rec], key=key)
        gb = lambda a, b: ((rec[b]["w"] - rec[a]["w"]) + (rec[a]["l"] - rec[b]["l"])) / 2
        for i, t in enumerate(order):
            n = i + 1
            x = rec[t]
            s = {"conf": conf, "rank": n, "of": len(order), "w": x["w"], "l": x["l"]}
            if n <= 6:
                s["spot"], s["in"] = "Playoffs", True
            elif n <= 10:
                s["spot"], s["in"] = "Play-in", True
            else:
                g = gb(t, order[9]) if len(order) >= 10 else 0
                s["spot"], s["in"] = (f"{g:g} GB of the play-in" if g > 0 else "Out on tiebreakers"), False
            s["text"] = f"{_ORD(n)} in the {conf} · {s['spot']}"
            out[t] = s
    return out
