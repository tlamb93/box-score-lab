"""Rush Yards Expected (RYE).

A situational model, not tracking data: expected rushing yards are the
average gain of every rush from the same situation, using a hierarchy of
situations that shrinks small cells toward their broader parent:

    scramble? -> field position -> down -> distance -> shotgun?

Trained on the previous three seasons plus the current one.
"""
import json
import os

import numpy as np
import pandas as pd

K = 60  # shrinkage strength (pseudo-carries pulled toward the parent cell)
YDL_BINS = [0, 2, 5, 10, 20, 40, 60, 80, 100]
DIST_BINS = [0, 1, 3, 6, 10, 100]


def _features(df):
    f = pd.DataFrame(index=df.index)
    f["scr"] = df["qb_scramble"].fillna(0).astype(int)
    f["ydl"] = pd.cut(df["yardline_100"], YDL_BINS, labels=False, include_lowest=True).fillna(4).astype(int)
    f["down"] = df["down"].fillna(1).clip(1, 4).astype(int)
    f["dist"] = pd.cut(df["ydstogo"], DIST_BINS, labels=False, include_lowest=True).fillna(3).astype(int)
    f["sg"] = df["shotgun"].fillna(0).astype(int)
    return f


LEVELS = [["scr"], ["scr", "ydl"], ["scr", "ydl", "down"], ["scr", "ydl", "down", "dist"],
          ["scr", "ydl", "down", "dist", "sg"]]


def rush_rows(pbp):
    m = (pbp["play_type"] == "run") & (pbp["two_point_attempt"].fillna(0) == 0) & pbp["rusher_player_id"].notna()
    return pbp[m]


def fit(frames):
    runs = pd.concat([rush_rows(f) for f in frames if f is not None], ignore_index=True)
    X = _features(runs)
    X["y"] = runs["rushing_yards"].fillna(0).to_numpy()
    tables = []
    parent = None
    for keys in LEVELS:
        g = X.groupby(keys)["y"].agg(["sum", "count"]).reset_index()
        if parent is None:
            g["mean"] = g["sum"] / g["count"]
        else:
            pk = keys[:-1]
            g = g.merge(parent[pk + ["mean"]].rename(columns={"mean": "pmean"}), on=pk, how="left")
            g["mean"] = (g["sum"] + K * g["pmean"]) / (g["count"] + K)
        tables.append(g[keys + ["mean"]])
        parent = g[keys + ["mean"]]
    return tables


def predict(tables, df):
    X = _features(df)
    pred = pd.Series(np.nan, index=df.index)
    for keys, t in zip(LEVELS, tables):  # finest level wins
        m = X[keys].merge(t, on=keys, how="left")["mean"].to_numpy()
        pred = pd.Series(np.where(np.isnan(m), pred, m), index=df.index)
    # can't expect more yards than the distance to the end zone
    return np.minimum(pred, df["yardline_100"].fillna(100))


def save(tables, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump([t.to_dict(orient="records") for t in tables], f)


def load(path):
    with open(path) as f:
        return [pd.DataFrame(t) for t in json.load(f)]
