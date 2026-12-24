"""Unit profiles: the same set of numbers for an offense and for a defense
(what it allowed), per game or per season. Used for fingerprints, team
identities, matchups and the written analysis."""
import numpy as np
import pandas as pd

from common import season_to_date_percentiles
from . import team_stats as ts

# key, label, direction for the OFFENSE (1 higher is better, -1 lower is
# better, 0 neither). A defense wants the opposite.
METRICS = [
    ("epa_play", "EPA/play", 1),
    ("epa_db", "EPA/dropback", 1),
    ("epa_rush", "EPA/rush", 1),
    ("success", "success rate", 1),
    ("pass_sr", "dropback success rate", 1),
    ("rush_sr", "rush success rate", 1),
    ("explosive", "explosive play rate", 1),
    ("expl_pass", "20+ yard pass rate", 1),
    ("expl_rush", "10+ yard run rate", 1),
    ("sack_rate", "sack rate", -1),
    ("stuff_rate", "stuff rate", -1),
    ("havoc_rate", "havoc rate", -1),
    ("give_rate", "turnover rate", -1),
    ("third_sr", "3rd-down success rate", 1),
    ("rz_td", "red-zone TD rate", 1),
    ("ppd", "points per drive", 1),
    ("proe", "pass rate over expected", 0),
    ("pass_share", "dropback share", 0),
    ("adot", "aDOT", 0),
]
DIR = {k: d for k, _, d in METRICS}
LABEL = {k: l for k, l, _ in METRICS}

# Fingerprint spokes, clockwise from the top. Top: big plays. Right: passing.
# Bottom: third down, turnovers, red zone. Left: running. Further out is
# better for the unit, so an offense and a defense read the same way.
FP_OFF = [("explosive", "Big plays"), ("expl_pass", "Deep shots"), ("epa_db", "Pass EPA"), ("sack_rate", "Pass pro"),
          ("pass_sr", "Pass success"), ("third_sr", "3rd down"), ("give_rate", "Ball security"), ("rz_td", "Red zone"),
          ("rush_sr", "Run success"), ("epa_rush", "Run EPA"), ("stuff_rate", "Avoid stuffs"), ("expl_rush", "Long runs")]
FP_DEF = [("explosive", "Big plays"), ("expl_pass", "Deep shots"), ("epa_db", "Pass EPA"), ("sack_rate", "Sacks"),
          ("pass_sr", "Pass success"), ("third_sr", "3rd down"), ("give_rate", "Takeaways"), ("rz_td", "Red zone"),
          ("rush_sr", "Run success"), ("epa_rush", "Run EPA"), ("stuff_rate", "Run stuffs"), ("expl_rush", "Long runs")]


def unit(pbp, by, per_game=True):
    """Metrics grouped by ['game_id', by] (per game) or [by] (season)."""
    p = ts.scrimmage(pbp)
    p = p.assign(
        dropback=(p["pass"] == 1).astype(float),
        run=(p["rush"] == 1).astype(float),
        sackf=p["sack"].fillna(0).astype(float),
        expl=(p["yards_gained"] >= 12).astype(float),
        xpass_ok=p["xpass"].notna(),
        give=((p["interception"] == 1) | (p["fumble_lost"] == 1)).astype(float),
        havoc=((p["tackled_for_loss"] == 1) | (p["sack"] == 1) | (p["interception"] == 1)
               | (p["fumble_forced"] == 1) | p["pass_defense_1_player_id"].notna()).astype(float),
    )
    K = (["game_id", by] if per_game else [by])
    g = p.groupby(K)
    out = pd.DataFrame({
        "plays": g.size(),
        "epa_play": g["epa"].mean(),
        "success": g["success"].mean(),
        "explosive": g["expl"].mean(),
        "give_rate": g["give"].mean(),
        "havoc_rate": g["havoc"].mean(),
        "pass_share": g["dropback"].mean(),
    })
    dp = p[p["pass"] == 1]
    gd = dp.groupby(K)
    out["epa_db"] = gd["epa"].mean()
    out["pass_sr"] = gd["success"].mean()
    out["sack_rate"] = gd["sackf"].mean()
    out["expl_pass"] = (dp["yards_gained"] >= 20).groupby([dp[k] for k in K]).mean()
    att = dp[dp["air_yards"].notna() & (dp["sackf"] == 0)]
    out["adot"] = att.groupby(K)["air_yards"].mean()
    rp = p[p["rush"] == 1]
    gr = rp.groupby(K)
    out["epa_rush"] = gr["epa"].mean()
    out["rush_sr"] = gr["success"].mean()
    out["expl_rush"] = (rp["yards_gained"] >= 10).groupby([rp[k] for k in K]).mean()
    designed = rp[rp["play_type"] == "run"]
    out["stuff_rate"] = (designed["yards_gained"] <= 0).groupby([designed[k] for k in K]).mean()
    out["third_sr"] = p[p["down"] == 3].groupby(K)["success"].mean()
    xp = p[p["xpass_ok"]]
    out["proe"] = ((xp["pass"] - xp["xpass"]) * 100).groupby([xp[k] for k in K]).mean()
    rz = p[p["yardline_100"] <= 20].groupby(K + ["game_id" if not per_game else "fixed_drive"] +
                                             (["fixed_drive"] if not per_game else []))["fixed_drive_result"].first()
    rz = (rz == "Touchdown").groupby(level=list(range(len(K))))
    out["rz_td"] = rz.mean()
    out["rz_n"] = rz.size()
    dr = ts.drives(pbp)
    dk = ["game_id", by] if per_game else [by]
    out["ppd"] = dr.groupby(dk)["pts"].mean()
    out["drives"] = dr.groupby(dk).size()
    if per_game:
        out["week"] = p.groupby(K)["week"].max()
    out.index.names = ["game_id", "team"] if per_game else ["team"]
    return out


# --- game level ----------------------------------------------------------------
POOL = None  # optional function(off frame) -> bool mask of rows in the percentile pool


def game_profiles(pbp):
    """Per team-game offense and defense profiles plus season-to-date
    percentile scores (further out = better for the unit)."""
    off = unit(pbp, "posteam").reset_index()
    opp = pbp.groupby(["game_id", "posteam"])["defteam"].agg(lambda s: s.mode().iloc[0])
    off["opp"] = [opp.get((g, t)) for g, t in zip(off["game_id"], off["team"])]
    weeks = off["week"].to_numpy()
    pm = None if POOL is None else POOL(off)
    raw = {k: season_to_date_percentiles(off[k].to_numpy(dtype=float), weeks, True, pm) for k, _, _ in METRICS}
    score = {}
    for k, _, d in METRICS:
        r = raw[k]
        score[k] = [None if v is None else (100 - v if d < 0 else v) for v in r]
    off_score = pd.DataFrame(score, index=off.index)
    key = {(g, t): i for i, (g, t) in enumerate(zip(off["game_id"], off["team"]))}
    return {"off": off, "score": off_score, "key": key}


def game_fingerprint(G, gid, teams):
    """{'offense': {axes, values[2]}, 'defense': {...}, 'proe': [..]}"""
    def off_vals(t):
        i = G["key"].get((gid, t))
        return [None if i is None else G["score"].at[i, k] for k, _ in FP_OFF]

    def def_vals(t):
        o = teams[1] if t == teams[0] else teams[0]
        i = G["key"].get((gid, o))
        return [None if i is None or G["score"].at[i, k] is None else 100 - G["score"].at[i, k] for k, _ in FP_DEF]

    proe = []
    for t in teams:
        i = G["key"].get((gid, t))
        proe.append(None if i is None else G["off"].at[i, "proe"])
    return {"offense": {"axes": [l for _, l in FP_OFF], "values": [off_vals(t) for t in teams]},
            "defense": {"axes": [l for _, l in FP_DEF], "values": [def_vals(t) for t in teams]},
            "proe": proe}


def pregame(G, team, week, side):
    """Average of a team's offense (side='off') or of what its defense allowed
    (side='def') over games before `week`; None with fewer than 2 games."""
    off = G["off"]
    rows = off[(off["team"] == team) if side == "off" else (off["opp"] == team)]
    rows = rows[rows["week"] < week]
    if len(rows) < 2:
        return None
    m = rows[[k for k, _, _ in METRICS]].mean(numeric_only=True).to_dict()
    m["games"] = len(rows)
    # where that average stood among all teams at the time (100 = best for the unit)
    cache = G.setdefault("_pre", {})
    if (week, side) not in cache:
        prior = off[off["week"] < week]
        if POOL is not None:
            prior = prior[POOL(prior)]
        g = prior.groupby("team" if side == "off" else "opp")["epa_play"].agg(["mean", "size"])
        cache[(week, side)] = g.loc[g["size"] >= 2, "mean"].to_numpy()
    vals = cache[(week, side)]
    if len(vals) > 1:
        x = m["epa_play"]
        m["p"] = round(100 * float(((vals < x) if side == "off" else (vals > x)).sum()) / (len(vals) - 1))
        m["p"] = min(100, m["p"])
    return m


# --- season level --------------------------------------------------------------
def season_profiles(pbp, teams=None):
    """Season offense and defense profiles for every team with ranks
    (1 = best for that unit) and percentile scores. `teams` limits the
    ranking to those teams (college: FBS only)."""
    off = unit(pbp, "posteam", per_game=False)
    dfn = unit(pbp, "defteam", per_game=False)
    if teams is not None:
        off, dfn = off[off.index.isin(teams)], dfn[dfn.index.isin(teams)]
    n = len(off)

    def ranks(df, sign):
        r, s = {}, {}
        for k, _, d in METRICS:
            v = df[k].astype(float)
            if d == 0:
                rk = (-v).rank(method="min")          # 1 = most
            else:
                rk = (-(sign * d) * v).rank(method="min")  # 1 = best for the unit
            r[k] = rk
            s[k] = ((n - rk) / max(1, n - 1) * 100).round()
        return pd.DataFrame(r), pd.DataFrame(s)

    off_rank, off_score = ranks(off, 1)
    def_rank, def_score = ranks(dfn, -1)
    return {"off": off, "def": dfn, "off_rank": off_rank, "def_rank": def_rank,
            "off_score": off_score, "def_score": def_score, "n": n,
            "lg": off.mean(numeric_only=True), "sd": off.std(numeric_only=True), "sd_def": dfn.std(numeric_only=True)}


def season_fingerprint(S, team):
    return {"offense": {"axes": [l for _, l in FP_OFF], "values": [[S["off_score"].at[team, k] for k, _ in FP_OFF]]},
            "defense": {"axes": [l for _, l in FP_DEF], "values": [[S["def_score"].at[team, k] for k, _ in FP_DEF]]},
            "proe": [S["off"].at[team, "proe"]]}
