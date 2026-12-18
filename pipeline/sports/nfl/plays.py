"""Win probability series and top plays for one game."""
import numpy as np
import pandas as pd


def _elapsed(g):
    reg = g["season_type"].iloc[0] == "REG"
    ot = 600 if reg else 900
    q = g["qtr"].fillna(1)
    return np.where(q <= 4, 3600 - g["game_seconds_remaining"],
                    3600 + (q - 5) * ot + (ot - g["quarter_seconds_remaining"]))


def wp_series(g):
    g = g[g["vegas_home_wp"].notna() & g["game_seconds_remaining"].notna() & g["quarter_seconds_remaining"].notna()]
    x = _elapsed(g)
    pts = [[int(a), round(float(b), 3)] for a, b in zip(x, g["vegas_home_wp"])]
    last = g.iloc[-1]
    hs, as_ = last["total_home_score"], last["total_away_score"]
    end = 1.0 if hs > as_ else 0.0 if hs < as_ else 0.5
    pts.append([int(max(x.max(), 3600)), end])
    return pts


def _desc(s):
    s = str(s)
    return s if len(s) <= 260 else s[:257] + "…"


def _clock(r):
    q = int(r["qtr"]) if not pd.isna(r["qtr"]) else 0
    return ("OT" if q >= 5 else f"Q{q}") + " " + str(r["time"] or "")


def _situation(r):
    if pd.isna(r["down"]) or r["play_type"] in ("kickoff", "extra_point"):
        return {"kickoff": "Kickoff", "extra_point": "Extra point"}.get(r["play_type"], "")
    d = int(r["down"])
    togo = "Goal" if r["goal_to_go"] == 1 else int(r["ydstogo"])
    return f"{d}{['', 'st', 'nd', 'rd', 'th'][d]} & {togo} at {r['yrdln'] or ''}"


def top_plays(g, n=10):
    g = g[g["desc"].notna() & (g["play_type"] != "qb_kneel")]
    out = {}
    home, away = g["home_team"].iloc[0], g["away_team"].iloc[0]
    e = g[g["epa"].notna() & g["posteam"].notna()].copy()
    e["abs"] = e["epa"].abs()
    out["epa"] = [{
        "team": r["posteam"] if r["epa"] > 0 else r["defteam"], "v": abs(r["epa"]),
        "clock": _clock(r), "sit": _situation(r), "desc": _desc(r["desc"]),
    } for _, r in e.nlargest(n, "abs").iterrows()]
    w = g[g["vegas_home_wpa"].notna()].copy()
    w["x"] = _elapsed(w)
    w["abs"] = w["vegas_home_wpa"].abs()
    out["wp"] = [{
        "team": home if r["vegas_home_wpa"] > 0 else away, "v": abs(r["vegas_home_wpa"]),
        "x": None if pd.isna(r["x"]) else int(r["x"]),
        "clock": _clock(r), "sit": _situation(r), "desc": _desc(r["desc"]),
    } for _, r in w.nlargest(n, "abs").iterrows()]
    return out
