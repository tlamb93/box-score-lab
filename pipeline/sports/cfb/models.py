"""College models that nflverse supplies for the NFL but cfbfastR does not.

All are situational lookup tables fit on college plays (this season and the
ones before it that are cached), with small cells shrunk toward their
broader parent cell, the same way as Rush Yards Expected:

* Completion probability, for CPOE: air yards, then pass direction (middle
  or outside), then field position, then down.
* Expected yards after catch, for YACOE: air yards, direction, field
  position. Capped at the yards left to the goal line.
* Expected pass rate, for pass rate over expected: down, distance, field
  position, score margin, then quarter. Scrambles are runs in college data,
  so this is a designed-pass rate on both sides of the comparison.
"""
import json
import os

import numpy as np
import pandas as pd

K = 60
AIR_BINS = [-100, -1, 2, 5, 8, 11, 15, 20, 30, 45, 100]
YDL_BINS = [0, 5, 10, 20, 40, 60, 80, 100]
DIST_BINS = [0, 1, 2, 4, 7, 10, 15, 100]
SCORE_BINS = [-100, -17, -9, -4, -1, 3, 8, 16, 100]


def _cut(s, bins, default):
    return pd.cut(s, bins, labels=False, include_lowest=True).fillna(default).astype(int)


def _fit(X, y, levels):
    X = X.copy()
    X["y"] = np.asarray(y, dtype=float)
    tables, parent = [], None
    for keys in levels:
        g = X.groupby(keys)["y"].agg(["sum", "count"]).reset_index()
        if parent is None:
            g["mean"] = g["sum"] / g["count"]
        else:
            pk = keys[:-1]
            g = g.merge(parent[pk + ["mean"]].rename(columns={"mean": "pmean"}), on=pk, how="left")
            g["mean"] = (g["sum"] + K * g["pmean"]) / (g["count"] + K)
        parent = g[keys + ["mean"]]
        tables.append(parent)
    return {"levels": levels, "tables": [t.to_dict(orient="list") for t in tables]}


def _predict(m, X):
    pred = np.full(len(X), np.nan)
    for keys, t in zip(m["levels"], m["tables"]):
        t = pd.DataFrame(t)
        v = X[keys].reset_index(drop=True).merge(t, on=keys, how="left")["mean"].to_numpy()
        pred = np.where(np.isnan(v), pred, v)
    return pred


def _pass_X(df):
    return pd.DataFrame({
        "air": _cut(df["air_yards"], AIR_BINS, 4),
        "mid": (df["pass_location"] == "middle").astype(int),
        "ydl": _cut(df["yardline_100"], YDL_BINS, 4),
        "down": df["down"].fillna(1).clip(1, 4).astype(int),
    }, index=df.index)


def _xpass_X(df):
    return pd.DataFrame({
        "down": df["down"].fillna(1).clip(1, 4).astype(int),
        "dist": _cut(df["ydstogo"], DIST_BINS, 5),
        "ydl": _cut(df["yardline_100"], YDL_BINS, 4),
        "sd": _cut(df["score_diff"], SCORE_BINS, 4),
        "q": df["qtr"].fillna(1).clip(1, 5).astype(int),
    }, index=df.index)


def _attempts(f):
    return f[(f["pass"] == 1) & (f["sack"] == 0) & f["air_yards"].notna() & (f["two_point_attempt"] == 0)]


def _plays(f):
    return f[((f["pass"] == 1) | (f["rush"] == 1)) & f["down"].notna() & (f["two_point_attempt"] == 0)]


def fit(frames):
    f = pd.concat(frames, ignore_index=True)
    a = _attempts(f)
    cp = _fit(_pass_X(a), a["complete_pass"], [["air"], ["air", "mid"], ["air", "mid", "ydl"], ["air", "mid", "ydl", "down"]])
    c = a[(a["complete_pass"] == 1) & a["yards_after_catch"].notna()]
    yac = _fit(_pass_X(c), c["yards_after_catch"], [["air"], ["air", "mid"], ["air", "mid", "ydl"]])
    p = _plays(f)
    xp = _fit(_xpass_X(p), p["pass"], [["down"], ["down", "dist"], ["down", "dist", "ydl"], ["down", "dist", "ydl", "sd"],
                                        ["down", "dist", "ydl", "sd", "q"]])
    return {"cp": cp, "yac": yac, "xpass": xp}


def apply(m, f):
    """Fill cpoe, xyac_mean_yardage and xpass in place."""
    a = _attempts(f)
    cp = _predict(m["cp"], _pass_X(a))
    f.loc[a.index, "cpoe"] = (a["complete_pass"].to_numpy() - cp) * 100
    c = a[a["complete_pass"] == 1]
    x = _predict(m["yac"], _pass_X(c))
    room = (c["yardline_100"] - c["air_yards"]).clip(lower=0).to_numpy()
    f.loc[c.index, "xyac_mean_yardage"] = np.minimum(x, room)
    p = _plays(f)
    f.loc[p.index, "xpass"] = _predict(m["xpass"], _xpass_X(p))
    return f


def save(m, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        json.dump(m, fh)


def load(path):
    with open(path) as fh:
        return json.load(fh)
