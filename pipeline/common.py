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
