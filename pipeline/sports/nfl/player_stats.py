"""Player-game stats for passers, rushers and receivers."""
import numpy as np
import pandas as pd

from . import rye


def _name(df, id_col, name_col):
    return df.groupby(["game_id", id_col])[name_col].agg(lambda s: s.dropna().mode().iloc[0] if s.notna().any() else "")


def passers(pbp):
    no2pt = pbp["two_point_attempt"].fillna(0) == 0
    att = pbp[(pbp["play_type"] == "pass") & (pbp["sack"] == 0) & pbp["passer_player_id"].notna() & no2pt]
    g = att.groupby(["game_id", "passer_player_id"])
    out = pd.DataFrame({
        "team": g["posteam"].first(),
        "name": g["passer_player_name"].first(),
        "cmp": g["complete_pass"].sum(),
        "att": g.size(),
        "cpoe": g["cpoe"].mean(),
        "cpoe_n": g["cpoe"].count(),
        "pass_yds": g["passing_yards"].sum(),
        "td": g["pass_touchdown"].sum(),
        "int": g["interception"].sum(),
    })
    out.index.names = ["game_id", "pid"]
    out["cmp_pct"] = out["cmp"] / out["att"]

    # EPA: every dropback (qb_epa, which doesn't punish the QB for receiver
    # fumbles after a catch) plus designed runs.
    plays = pbp[((pbp["pass"] == 1) | (pbp["rush"] == 1)) & pbp["epa"].notna()]
    db = plays[(plays["pass"] == 1) & plays["passer_id"].notna()][["game_id", "passer_id", "qb_epa"]]
    db.columns = ["game_id", "pid", "e"]
    runs = plays[(plays["rush"] == 1) & (plays["qb_scramble"].fillna(0) == 0) & plays["rusher_id"].notna()][["game_id", "rusher_id", "epa"]]
    runs.columns = ["game_id", "pid", "e"]
    runs = runs[runs.set_index(["game_id", "pid"]).index.isin(out.index)]
    e = pd.concat([db, runs]).groupby(["game_id", "pid"])["e"].agg(["sum", "size"])
    out["epa"] = e["sum"]
    out["plays"] = e["size"]
    out["epa_play"] = out["epa"] / out["plays"]

    sk = pbp[(pbp["sack"] == 1) & pbp["passer_player_id"].notna()]
    sg = sk.groupby(["game_id", "passer_player_id"])
    sacks = pd.DataFrame({"sacks": sg.size(), "sack_yds": -sg["yards_gained"].sum()})
    sacks.index.names = ["game_id", "pid"]
    out = out.join(sacks)
    out[["sacks", "sack_yds"]] = out[["sacks", "sack_yds"]].fillna(0)

    if "was_pressure" in pbp:
        d = plays[(plays["pass"] == 1) & plays["passer_id"].notna() & plays["was_pressure"].notna()].copy()
        d["pr"] = d["was_pressure"].astype(float)
        dg = d.groupby(["game_id", "passer_id"])
        x = pd.DataFrame({
            "ttt": dg["time_to_throw"].mean(),
            "ttt_n": dg["time_to_throw"].count(),
            "press": dg["pr"].mean(),
            "press_n": dg.size(),
            "epa_press_n": dg["pr"].sum(),
            "epa_clean_n": dg.size() - dg["pr"].sum(),
            "epa_clean": d[d["pr"] == 0].groupby(["game_id", "passer_id"])["qb_epa"].mean(),
            "epa_press": d[d["pr"] == 1].groupby(["game_id", "passer_id"])["qb_epa"].mean(),
        })
        x.index.names = ["game_id", "pid"]
        out = out.join(x)

    ru = pbp[(pbp["play_type"] == "run") & pbp["rusher_player_id"].notna() & no2pt]
    rg = ru.groupby(["game_id", "rusher_player_id"])
    r = pd.DataFrame({"rush": rg.size(), "rush_yds": rg["rushing_yards"].sum()})
    r.index.names = ["game_id", "pid"]
    out = out.join(r)
    out[["rush", "rush_yds"]] = out[["rush", "rush_yds"]].fillna(0)
    return out.reset_index()


def rushers(pbp, model):
    no2pt = pbp["two_point_attempt"].fillna(0) == 0
    ru = pbp[(pbp["play_type"] == "run") & pbp["rusher_player_id"].notna() & no2pt].copy()
    ru["rye"] = rye.predict(model, ru)
    ru["rushing_yards"] = ru["rushing_yards"].fillna(0)
    ru["td"] = ((ru["rush_touchdown"] == 1) & (ru["td_player_id"] == ru["rusher_player_id"])).astype(int)
    ru["fum"] = ((ru["fumble"] == 1) & ((ru["fumbled_1_player_id"] == ru["rusher_player_id"])
                                         | (ru["fumbled_2_player_id"] == ru["rusher_player_id"]))).astype(int)
    g = ru.groupby(["game_id", "rusher_player_id"])
    out = pd.DataFrame({
        "team": g["posteam"].first(),
        "name": g["rusher_player_name"].first(),
        "rush": g.size(),
        "rush_yds": g["rushing_yards"].sum(),
        "td": g["td"].sum(),
        "fum": g["fum"].sum(),
        "rye": g["rye"].sum(),
        "epa": g["epa"].sum(),
    })
    out.index.names = ["game_id", "pid"]
    out["ypc"] = out["rush_yds"] / out["rush"]
    out["roye"] = out["rush_yds"] - out["rye"]
    out["epa_rush"] = out["epa"] / out["rush"]
    return out.reset_index()


def receivers(pbp):
    no2pt = pbp["two_point_attempt"].fillna(0) == 0
    t = pbp[(pbp["play_type"] == "pass") & (pbp["sack"] == 0) & pbp["receiver_player_id"].notna() & no2pt].copy()
    t["td"] = ((t["pass_touchdown"] == 1) & (t["td_player_id"] == t["receiver_player_id"])).astype(int)
    caught = (t["complete_pass"] == 1) & t["yards_after_catch"].notna()
    t["yac"] = np.where(caught, t["yards_after_catch"], 0)
    t["yacoe"] = np.where(caught & t["xyac_mean_yardage"].notna(), t["yards_after_catch"] - t["xyac_mean_yardage"], 0)
    team_tgt = t.groupby(["game_id", "posteam"]).size()
    team_air = t.groupby(["game_id", "posteam"])["air_yards"].sum()
    g = t.groupby(["game_id", "receiver_player_id"])
    out = pd.DataFrame({
        "team": g["posteam"].first(),
        "name": g["receiver_player_name"].first(),
        "tgt": g.size(),
        "rec": g["complete_pass"].sum(),
        "rec_yds": g["receiving_yards"].sum(),
        "adot": g["air_yards"].mean(),
        "adot_n": g["air_yards"].count(),
        "air": g["air_yards"].sum(),
        "yac": g["yac"].sum(),
        "yacoe": g["yacoe"].sum(),
        "td": g["td"].sum(),
        "epa": g["epa"].sum(),
    }).reset_index().rename(columns={"receiver_player_id": "pid"})
    key = pd.MultiIndex.from_frame(out[["game_id", "team"]])
    out["tgt_share"] = out["tgt"].to_numpy() / team_tgt.reindex(key).to_numpy()
    ta = team_air.reindex(key).to_numpy()
    out["epa_tgt"] = out["epa"] / out["tgt"]
    out["air_share"] = np.where(ta > 0, out["air"].to_numpy() / np.where(ta > 0, ta, 1), np.nan)
    return out


def combine(sub, cols):
    """One player's line over several of their player-games (rows of the tables
    above): counts add up, rates are worked out again from what is under them."""
    tot = lambda k: float(sub[k].sum())
    ratio = lambda a, b: tot(a) / tot(b) if tot(b) else None
    share = lambda k, part: _over(tot(part), (sub[part] / sub[k].where(sub[k] > 0)).sum())  # the team's total is part / share
    rate = {
        "cmp_att": lambda: f"{int(tot('cmp'))}/{int(tot('att'))}", "cmp_pct": lambda: ratio("cmp", "att"),
        "epa_play": lambda: ratio("epa", "plays"), "ypc": lambda: ratio("rush_yds", "rush"),
        "epa_rush": lambda: ratio("epa", "rush"), "epa_tgt": lambda: ratio("epa", "tgt"),
        "tgt_share": lambda: share("tgt_share", "tgt"), "air_share": lambda: share("air_share", "air"),
    }
    out = []
    for k, _, _, _ in cols:
        if k not in sub:
            out.append(None)
        elif k in rate:
            out.append(rate[k]())
        elif f"{k}_n" in sub:
            out.append(_over((sub[k] * sub[f"{k}_n"]).sum(), sub[f"{k}_n"].sum()))
        else:
            out.append(tot(k))
    return out


def _over(a, b):
    return float(a) / float(b) if b else None


# (key, label, format, direction)  direction 0 = not coloured
PASSING = [
    ("cmp_att", "Comp/Att", "text", 0), ("cmp_pct", "Comp%", "pct1", 1), ("cpoe", "CPOE", "signedpct1", 1),
    ("epa", "EPA", "signed1", 1), ("epa_play", "EPA/play", "epa", 1), ("pass_yds", "Pass Yds", "int", 1),
    ("td", "TD", "int", 1), ("int", "INT", "int", -1), ("sacks", "Sacks", "int", -1), ("sack_yds", "Sack Yds", "int", -1),
    ("rush", "Rushes", "int", 0), ("rush_yds", "Rush Yds", "int", 1),
]
# Only when the season has nflverse participation data (pressure, time to throw).
PASSING_PRESSURE = [
    ("ttt", "Time to Throw", "sec", 0), ("press", "Pressure %", "pct0", -1),
    ("epa_clean", "EPA/db Clean", "epa", 1), ("epa_press", "EPA/db Pressured", "epa", 1),
]
RUSHING = [
    ("rush", "Rushes", "int", 0), ("rush_yds", "Yards", "int", 1), ("td", "TD", "int", 1), ("fum", "FUM", "int", -1),
    ("ypc", "YPC", "num1", 1), ("rye", "RYE", "num1", 1), ("roye", "ROYE", "signed1", 1),
    ("epa_rush", "EPA/rush", "epa", 1), ("epa", "EPA", "signed1", 1),
]
RECEIVING = [
    ("tgt", "Targets", "int", 0), ("tgt_share", "Target %", "pct0", 1), ("rec", "Rec", "int", 0),
    ("rec_yds", "Yards", "int", 1), ("adot", "aDOT", "num1", 1), ("air", "Air Yds", "int", 1),
    ("air_share", "Air Yds %", "pct0", 1), ("yac", "YAC", "int", 1), ("yacoe", "YACOE", "signed1", 1),
    ("td", "TD", "int", 1), ("epa", "EPA", "signed1", 1),
    ("epa_tgt", "EPA/target", "epa", 1),
]
# Player-games must reach this volume to be coloured and to count in the pool.
QUALIFY = {"passing": ("att", 10), "rushing": ("rush", 5), "receiving": ("tgt", 3)}
