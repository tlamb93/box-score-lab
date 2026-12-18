"""Fourth-down decisions.

An expected-points (EP) model, not a win-probability one: for each fourth
down it estimates the EP of going for it, kicking a field goal and punting,
using league results from the previous three seasons plus this one.

* Go: chance to convert at that distance (3rd and 4th downs) times the EP of
  a first down at the average spot after a conversion, plus the chance to fail
  times the opponent's EP taking over at the spot.
* Field goal: make probability by kick distance (logistic fit) times
  3 points less the EP the opponent gets from the kickoff, plus a miss giving
  the opponent the ball at the spot of the kick.
* Punt: average result of real punts from that spot.

Score and clock are ignored, so late, close games are flagged.
"""
import json
import os

import numpy as np
import pandas as pd


def _smooth(series, index, window=7):
    s = series.reindex(index).interpolate(limit_direction="both")
    return s.rolling(window, center=True, min_periods=1).mean()


def fit(frames):
    f = pd.concat([x for x in frames if x is not None], ignore_index=True)
    yl = pd.Index(range(1, 100))

    first = f[(f["down"] == 1) & f["ep"].notna() & ((f["ydstogo"] == 10) | (f["goal_to_go"] == 1))]
    ep = _smooth(first.groupby("yardline_100")["ep"].mean(), yl)

    latest = frames[-1] if frames[-1] is not None else f
    kick = latest[(latest["play_type"] == "kickoff") & latest["ep"].notna()]["ep"].mean()

    tries = f[f["down"].isin([3, 4]) & f["play_type"].isin(["pass", "run"]) & f["ydstogo"].notna()].copy()
    tries["conv"] = ((tries["first_down"] == 1) | (tries["touchdown"] == 1)).astype(float)
    tries["togo"] = tries["ydstogo"].clip(1, 20).astype(int)
    togo = pd.Index(range(1, 21))
    conv = _smooth(tries.groupby("togo")["conv"].mean(), togo, 3)
    gain = _smooth(tries[tries["conv"] == 1].groupby("togo")["yards_gained"].mean(), togo, 3)

    fg = f[(f["field_goal_attempt"] == 1) & f["kick_distance"].notna()]
    x = fg["kick_distance"].to_numpy(dtype=float)
    y = (fg["field_goal_result"] == "made").to_numpy(dtype=float)
    a, b = _logistic(x, y)

    pu = f[(f["punt_attempt"] == 1) & f["yardline_100"].notna()].copy()
    land = pu["yardline_100"] - pu["kick_distance"].fillna(40) + pu["return_yards"].fillna(0)
    land = np.where(pu["touchback"] == 1, 20, land)
    opp_yl = (100 - pd.Series(land, index=pu.index)).clip(1, 99).round().astype(int)
    pu["val"] = -ep.reindex(opp_yl.to_numpy()).to_numpy()
    punt = _smooth(pu.groupby("yardline_100")["val"].mean(), yl, 9)
    punt_n = pu.groupby("yardline_100").size().reindex(yl).fillna(0)

    return {"ep": ep.round(3).tolist(), "kick": round(float(kick), 3),
            "conv": conv.round(3).tolist(), "gain": gain.round(2).tolist(),
            "fg": [a, b], "punt": punt.round(3).tolist(), "punt_n": punt_n.astype(int).tolist()}


def _logistic(x, y, iters=50):
    X = np.column_stack([np.ones_like(x), x])
    w = np.array([5.0, -0.1])
    for _ in range(iters):
        p = 1 / (1 + np.exp(-X @ w))
        W = p * (1 - p) + 1e-9
        w = w + np.linalg.solve(X.T @ (X * W[:, None]), X.T @ (y - p))
    return [float(w[0]), float(w[1])]


def save(m, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        json.dump(m, fh)


def load(path):
    with open(path) as fh:
        return json.load(fh)


def _ep(m, yl):
    return m["ep"][int(min(99, max(1, round(yl)))) - 1]


def options(m, yl, togo):
    yl, togo = float(yl), float(togo)
    t = int(min(20, max(1, round(togo))))
    td = 7 - m["kick"]
    p = m["conv"][t - 1]
    spot = yl - max(m["gain"][t - 1], togo)
    succ = td if (spot <= 0 or togo >= yl) else _ep(m, spot)
    if togo >= yl:  # goal to go: converting is a touchdown
        succ = td
    go = p * succ + (1 - p) * -_ep(m, 100 - yl)
    out = {"go": go, "go_p": p}
    dist = yl + 17
    if dist <= 66:
        a, b = m["fg"]
        pm = 1 / (1 + np.exp(-(a + b * dist)))
        miss_opp = min(80, 100 - (yl + 7))
        out["fg"] = pm * (3 - m["kick"]) + (1 - pm) * -_ep(m, miss_opp)
        out["fg_p"] = float(pm)
    if yl >= 30 and m["punt_n"][int(yl) - 1] >= 3:
        out["punt"] = m["punt"][int(yl) - 1]
    return out


CHOICE = {"pass": "go", "run": "go", "field_goal": "fg", "punt": "punt"}
NAMES = {"go": "Go for it", "fg": "Field goal", "punt": "Punt"}


def decisions(g, m):
    rows = []
    q = g[(g["down"] == 4) & g["play_type"].isin(list(CHOICE)) & g["yardline_100"].notna()]
    for _, r in q.iterrows():
        o = options(m, r["yardline_100"], r["ydstogo"])
        vals = {k: o[k] for k in ("go", "fg", "punt") if k in o}
        rec = max(vals, key=vals.get)
        choice = CHOICE[r["play_type"]]
        alt = sorted(vals.values(), reverse=True)
        margin = alt[0] - alt[1] if len(alt) > 1 else 0
        if choice == "go":
            res = "Converted" if (r["first_down"] == 1 or r["touchdown"] == 1) else "Failed"
        elif choice == "fg":
            res = {"made": "Good", "missed": "Missed", "blocked": "Blocked"}.get(r["field_goal_result"], "")
        else:
            res = "Punted"
        late = (r["qtr"] >= 4 and r["game_seconds_remaining"] <= 300) or r["qtr"] >= 5
        d = int(r["ydstogo"])
        rows.append({
            "team": r["posteam"], "clock": ("OT" if r["qtr"] >= 5 else f"Q{int(r['qtr'])}") + " " + str(r["time"] or ""),
            "sit": f"4th & {'Goal' if r['goal_to_go'] == 1 else d} at {r['yrdln']}",
            "choice": NAMES[choice], "rec": NAMES[rec], "agree": choice == rec,
            "lost": vals[rec] - vals[choice] if choice in vals else None,
            "margin": margin, "vals": {NAMES[k]: v for k, v in vals.items()},
            "go_p": o["go_p"], "fg_p": o.get("fg_p"), "result": res, "late": bool(late),
            "yl": int(r["yardline_100"]), "togo": d,
        })
    return rows
