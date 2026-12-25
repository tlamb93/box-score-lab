"""NBA team-game and player-game stats from ESPN box scores."""
import numpy as np
import pandas as pd

TEAM_COLS = {
    "pts": "team_score", "fgm": "field_goals_made", "fga": "field_goals_attempted",
    "fg3m": "three_point_field_goals_made", "fg3a": "three_point_field_goals_attempted",
    "ftm": "free_throws_made", "fta": "free_throws_attempted", "orb": "offensive_rebounds",
    "drb": "defensive_rebounds", "ast": "assists", "stl": "steals", "blk": "blocks",
    "tov": "total_turnovers", "pf": "fouls", "paint": "points_in_paint", "fb": "fast_break_points",
    "pts_off_to": "turnover_points",
}


def _rate(n, d):
    n, d = np.asarray(n, dtype=float), np.asarray(d, dtype=float)
    return np.where(d > 0, n / np.where(d > 0, d, 1), np.nan)


def team_games(tb, minutes):
    """One row per (game_id, team). `minutes` maps game_id to game length in
    minutes (48, 53, ...)."""
    t = pd.DataFrame({"game_id": tb["game_id"].astype(str), "team": tb["team_abbreviation"],
                      "opp": tb["opponent_team_abbreviation"], "home": tb["team_home_away"] == "home",
                      "date": tb["game_date"].astype(str)})
    for k, c in TEAM_COLS.items():
        t[k] = pd.to_numeric(tb[c], errors="coerce").fillna(0).to_numpy()
    o = t.set_index(["game_id", "team"])
    opp = o.reindex(pd.MultiIndex.from_arrays([t["game_id"], t["opp"]]))
    for k in TEAM_COLS:
        t["o_" + k] = opp[k].to_numpy()
    t["min"] = t["game_id"].map(minutes).fillna(48).to_numpy()

    def poss(p):
        orb_rate = _rate(t[p + "orb"], t[p + "orb"] + t[("o_" if p == "" else "") + "drb"])
        return t[p + "fga"] + 0.4 * t[p + "fta"] - 1.07 * orb_rate * (t[p + "fga"] - t[p + "fgm"]) + t[p + "tov"]

    t["poss"] = 0.5 * (poss("") + poss("o_"))
    return derive(t)


BASE = list(TEAM_COLS) + ["o_" + k for k in TEAM_COLS] + ["poss", "min"]


def derive(t):
    """Rates from counting stats; works on team-games or season totals."""
    t["ortg"] = 100 * t["pts"] / t["poss"]
    t["drtg"] = 100 * t["o_pts"] / t["poss"]
    t["nrtg"] = t["ortg"] - t["drtg"]
    t["pace"] = 48 * t["poss"] / t["min"]
    for p in ("", "o_"):
        t[p + "efg"] = _rate(t[p + "fgm"] + 0.5 * t[p + "fg3m"], t[p + "fga"])
        t[p + "fg_pct"] = _rate(t[p + "fgm"], t[p + "fga"])
        t[p + "fg3_pct"] = _rate(t[p + "fg3m"], t[p + "fg3a"])
        t[p + "fg2_pct"] = _rate(t[p + "fgm"] - t[p + "fg3m"], t[p + "fga"] - t[p + "fg3a"])
        t[p + "ft_pct"] = _rate(t[p + "ftm"], t[p + "fta"])
        t[p + "ftr"] = _rate(t[p + "fta"], t[p + "fga"])
        t[p + "tov_pct"] = _rate(t[p + "tov"], t[p + "fga"] + 0.44 * t[p + "fta"] + t[p + "tov"])
        t[p + "fg3_rate"] = _rate(t[p + "fg3a"], t[p + "fga"])
        t[p + "ast_rate"] = _rate(t[p + "ast"], t[p + "fgm"])
        t[p + "ts"] = _rate(t[p + "pts"], 2 * (t[p + "fga"] + 0.44 * t[p + "fta"]))
        for k in ("paint", "fb", "pts_off_to", "stl", "blk", "ast"):
            t[p + k + "_100"] = 100 * t[p + k] / t["poss"]
    t["orb_pct"] = _rate(t["orb"], t["orb"] + t["o_drb"])
    t["drb_pct"] = _rate(t["drb"], t["drb"] + t["o_orb"])
    t["o_orb_pct"] = 1 - t["drb_pct"]
    t["stl_against_100"] = t["o_stl_100"]
    return t


def season(tg):
    """Season totals per team, with rates recomputed from the totals."""
    s = tg.groupby("team")[BASE].sum()
    s["games"] = tg.groupby("team").size()
    s = derive(s.copy())
    # the player box score's columns for a whole team, per game
    s["trb"] = s["orb"] + s["drb"]
    s["gmsc"] = (s["pts"] + 0.4 * s["fgm"] - 0.7 * s["fga"] - 0.4 * (s["fta"] - s["ftm"]) + 0.7 * s["orb"] + 0.3 * s["drb"]
                 + s["stl"] + 0.7 * s["ast"] + 0.7 * s["blk"] - 0.4 * s["pf"] - s["tov"])
    s["blk_pct"] = _rate(s["blk"], s["o_fga"] - s["o_fg3a"])
    for k in ("gmsc", "pts", "trb", "ast", "blk", "stl", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "orb", "drb", "tov"):
        s[k + "_g"] = s[k] / s["games"]
    return s


def player_games(pb, tg):
    p = pb[(pb["did_not_play"] != True) & pb["minutes"].notna() & (pd.to_numeric(pb["minutes"], errors="coerce") > 0)].copy()  # noqa: E712
    d = pd.DataFrame({"game_id": p["game_id"].astype(str), "pid": p["athlete_id"].astype("Int64").astype(str),
                      "name": p["athlete_display_name"], "short": p["athlete_short_name"], "pos": p["athlete_position_abbreviation"],
                      "team": p["team_abbreviation"], "starter": p["starter"].fillna(False)})
    m = {"mp": "minutes", "pts": "points", "fgm": "field_goals_made", "fga": "field_goals_attempted",
         "fg3m": "three_point_field_goals_made", "fg3a": "three_point_field_goals_attempted",
         "ftm": "free_throws_made", "fta": "free_throws_attempted", "orb": "offensive_rebounds",
         "drb": "defensive_rebounds", "trb": "rebounds", "ast": "assists", "stl": "steals", "blk": "blocks",
         "tov": "turnovers", "pf": "fouls"}
    for k, c in m.items():
        d[k] = pd.to_numeric(p[c], errors="coerce").fillna(0).to_numpy()
    T = tg.set_index(["game_id", "team"])
    tm = T.reindex(pd.MultiIndex.from_arrays([d["game_id"], d["team"]]))
    tmp = tm["min"].to_numpy() * 5  # team minutes
    mp = d["mp"].to_numpy()
    d["fg_pct"] = _rate(d["fgm"], d["fga"])
    d["fg3_pct"] = _rate(d["fg3m"], d["fg3a"])
    d["ft_pct"] = _rate(d["ftm"], d["fta"])
    d["efg"] = _rate(d["fgm"] + 0.5 * d["fg3m"], d["fga"])
    d["ts"] = _rate(d["pts"], 2 * (d["fga"] + 0.44 * d["fta"]))
    share = _rate(mp, tmp / 5)
    d["orb_pct"] = _rate(d["orb"], share * (tm["orb"].to_numpy() + tm["o_drb"].to_numpy()))
    d["drb_pct"] = _rate(d["drb"], share * (tm["drb"].to_numpy() + tm["o_orb"].to_numpy()))
    d["ast_pct"] = _rate(d["ast"], share * tm["fgm"].to_numpy() - d["fgm"])
    d["blk_pct"] = _rate(d["blk"], share * (tm["o_fga"].to_numpy() - tm["o_fg3a"].to_numpy()))
    d["tov_pct"] = _rate(d["tov"], d["fga"] + 0.44 * d["fta"] + d["tov"])
    d["gmsc"] = (d["pts"] + 0.4 * d["fgm"] - 0.7 * d["fga"] - 0.4 * (d["fta"] - d["ftm"]) + 0.7 * d["orb"]
                 + 0.3 * d["drb"] + d["stl"] + 0.7 * d["ast"] + 0.7 * d["blk"] - 0.4 * d["pf"] - d["tov"])
    _ratings(d, tm, tmp)
    # Usage rate (for write-ups and leaders, not the box score)
    d["usg"] = _rate((d["fga"] + 0.44 * d["fta"] + d["tov"]) * (tmp / 5),
                     mp * (tm["fga"].to_numpy() + 0.44 * tm["fta"].to_numpy() + tm["tov"].to_numpy()))
    _carry(d, tm["poss"].to_numpy(dtype=float), tmp)
    return d


CARRY_GAP = 0.05  # replacement shooter: league TS% minus 5 points
CARRY_PRIOR = 5   # possessions of league-average scoring blended into each game's efficiency


def _carry(d, t_poss, team_mp):
    """Carry: points added over a replacement-level player handling the same
    load. Load = possessions used = team possessions x USG% x share of the
    game played (shots, free-throw trips and turnovers). Efficiency is points
    per possession used, with CARRY_PRIOR possessions of league-average scoring
    blended in so a 2-for-2 cameo can't look like a star game. Replacement is
    league points per possession scaled down by 5 points of TS%.
    Carry = load x (blended points per possession - replacement)."""
    att = d["fga"] + 0.44 * d["fta"]
    lg = d["pts"].sum() / (2 * att.sum()) if att.sum() else 0.55
    load = np.nan_to_num(t_poss * d["usg"].fillna(0).to_numpy() * _rate(d["mp"].to_numpy(), team_mp / 5))
    pts = d["pts"].to_numpy(dtype=float)
    lg_ppp = pts.sum() / load.sum() if load.sum() else 1.1
    repl = lg_ppp * (lg - CARRY_GAP) / lg
    d.attrs["carry_repl"] = repl
    d["carry_load"] = load
    d["carry"] = load * ((pts + CARRY_PRIOR * lg_ppp) / (load + CARRY_PRIOR) - repl)


def _ratings(d, tm, team_mp):
    """Individual offensive and defensive ratings (Dean Oliver's formulas as
    Basketball-Reference applies them), per player-game."""
    g = lambda c: tm[c].to_numpy(dtype=float)
    f = lambda c: d[c].to_numpy(dtype=float)
    div = _rate
    MP, PTS, FGM, FGA, FG3M, FTM, FTA = f("mp"), f("pts"), f("fgm"), f("fga"), f("fg3m"), f("ftm"), f("fta")
    ORB, DRB, AST, STL, BLK, TOV, PF = f("orb"), f("drb"), f("ast"), f("stl"), f("blk"), f("tov"), f("pf")
    tPTS, tFGM, tFGA, tFG3M, tFTM, tFTA = g("pts"), g("fgm"), g("fga"), g("fg3m"), g("ftm"), g("fta")
    tORB, tDRB, tAST, tSTL, tBLK, tTOV, tPF = g("orb"), g("drb"), g("ast"), g("stl"), g("blk"), g("tov"), g("pf")
    oPTS, oFGM, oFGA, oFTM, oFTA, oORB, oDRB, oTOV = g("o_pts"), g("o_fgm"), g("o_fga"), g("o_ftm"), g("o_fta"), g("o_orb"), g("o_drb"), g("o_tov")
    TMP = team_mp
    z = lambda x: np.nan_to_num(x, nan=0.0)
    share = div(MP, TMP / 5)
    q_ast = z(share * (1.14 * div(tAST - AST, tFGM))) + z(div(div(tAST, TMP) * MP * 5 - AST, div(tFGM, TMP) * MP * 5 - FGM) * (1 - share))
    sh = z(div(PTS - FTM, 2 * FGA))
    fg_part = FGM * (1 - 0.5 * sh * q_ast)
    ast_part = 0.5 * z(div((tPTS - tFTM) - (PTS - FTM), 2 * (tFGA - FGA))) * AST
    ft_miss2 = z((1 - div(FTM, FTA)) ** 2)
    ft_part = (1 - ft_miss2) * 0.4 * FTA
    t_ft2 = z((1 - div(tFTM, tFTA)) ** 2)
    t_scposs = tFGM + (1 - t_ft2) * tFTA * 0.4
    t_orb_pct = div(tORB, tORB + oDRB)
    t_play = div(t_scposs, tFGA + tFTA * 0.4 + tTOV)
    t_orb_w = div((1 - t_orb_pct) * t_play, (1 - t_orb_pct) * t_play + t_orb_pct * (1 - t_play))
    orb_part = ORB * t_orb_w * t_play
    adj = 1 - div(tORB, t_scposs) * t_orb_w * t_play
    sc_poss = (fg_part + ast_part + ft_part) * adj + orb_part
    tot_poss = sc_poss + (FGA - FGM) * (1 - 1.07 * t_orb_pct) + ft_miss2 * 0.4 * FTA + TOV
    pp_fg = 2 * (FGM + 0.5 * FG3M) * (1 - 0.5 * sh * q_ast)
    pp_ast = 2 * z(div(tFGM - FGM + 0.5 * (tFG3M - FG3M), tFGM - FGM)) * 0.5 * z(div((tPTS - tFTM) - (PTS - FTM), 2 * (tFGA - FGA))) * AST
    pp_orb = ORB * t_orb_w * t_play * div(tPTS, t_scposs)
    pprod = (pp_fg + pp_ast + FTM) * adj + pp_orb
    d["ortg_p"] = 100 * div(pprod, tot_poss)
    d["poss_used"] = tot_poss
    d["pprod"] = pprod
    # defense
    dor = div(oORB, oORB + tDRB)
    dfg = div(oFGM, oFGA)
    fmwt = div(dfg * (1 - dor), dfg * (1 - dor) + (1 - dfg) * dor)
    stops1 = STL + BLK * fmwt * (1 - 1.07 * dor) + DRB * (1 - fmwt)
    stops2 = (div(oFGA - oFGM - tBLK, TMP) * fmwt * (1 - 1.07 * dor) + div(oTOV - tSTL, TMP)) * MP \
        + z(div(PF, tPF)) * 0.4 * oFTA * z((1 - div(oFTM, oFTA)) ** 2)
    t_poss = g("poss")
    stop_pct = div((stops1 + stops2) * TMP, t_poss * MP)
    t_drtg = 100 * div(oPTS, t_poss)
    d_pts_sc = div(oPTS, oFGM + (1 - z((1 - div(oFTM, oFTA)) ** 2)) * oFTA * 0.4)
    d["drtg_p"] = t_drtg + 0.2 * (100 * d_pts_sc * (1 - stop_pct) - t_drtg)


# Box score: (key, label, format, direction, qualify) where qualify is
# (column, minimum) needed for the cell to be shaded; None = minutes only.
BOX = [
    ("mp", "MIN", "int", 0, None), ("gmsc", "GameSc", "num1", 1, None), ("carry", "Carry", "signed1", 1, None),
    ("usg", "USG%", "pct1", 0, None), ("efg", "eFG%", "pct1", 1, ("fga", 5)), ("ts", "TS%", "pct1", 1, ("fga", 5)),
    ("ortg_p", "ORtg", "num1", 1, ("poss_used", 5)), ("drtg_p", "DRtg", "num1", -1, None),
    ("pts", "PTS", "int", 1, None),
    ("trb", "TREB", "int", 1, None), ("ast", "AST", "int", 1, None),
    ("blk", "BLK", "int", 1, None), ("stl", "STL", "int", 1, None),
    ("fgm", "FGM", "int", 1, None), ("fga", "FGA", "int", 0, None),
    ("fg3m", "3PM", "int", 1, None), ("fg3a", "3PA", "int", 0, None),
    ("ftm", "FTM", "int", 1, None), ("fta", "FTA", "int", 1, None),
    ("fg_pct", "FG%", "pct1", 1, ("fga", 5)), ("fg3_pct", "3P%", "pct1", 1, ("fg3a", 3)),
    ("ft_pct", "FT%", "pct1", 1, ("fta", 3)),
    ("orb", "OREB", "int", 1, None), ("drb", "DREB", "int", 1, None),
    ("tov", "TOV", "int", -1, None),
    ("orb_pct", "OREB%", "pct1", 1, None), ("drb_pct", "DREB%", "pct1", 1, None),
    ("ast_pct", "AST%", "pct1", 1, None), ("blk_pct", "BLK%", "pct1", 1, None),
    ("tov_pct", "TOV%", "pct1", -1, ("fga", 5)),
]
MIN_MINUTES = 12  # player-games below this are not shaded and not in the pool

# Team sections: (key, label, indent, format, direction)
FOUR_FACTORS = [
    ("efg", "eFG%", 0, "pct1", 1), ("orb_pct", "OREB%", 0, "pct1", 1),
    ("ftr", "Free Throw Attempt Rate", 0, "pct1", 1), ("tov_pct", "TOV%", 0, "pct1", -1),
]
TEAM_STATS = [
    ("ortg", "ORTG", 0, "num1", 1), ("drtg", "DRTG", 0, "num1", -1), ("nrtg", "NRTG", 0, "signed1", 1),
    ("pace", "PACE", 0, "num1", 0), ("efg", "eFG%", 0, "pct1", 1), ("fg_pct", "FG%", 0, "pct1", 1),
    ("fg3_pct", "3P%", 0, "pct1", 1), ("ft_pct", "FT%", 0, "pct1", 1),
    ("ftr", "Free Throw Attempt Rate", 0, "pct1", 1), ("ftm", "Free Throws Made", 0, "int", 1),
    ("fta", "Free Throw Attempts", 0, "int", 1), ("orb_pct", "ORB%", 0, "pct1", 1), ("tov_pct", "TOV%", 0, "pct1", -1),
]
SCORING = [
    ("paint", "Points in the Paint", 0, "int", 1), ("fb", "Fast-Break Points", 0, "int", 1),
    ("pts_off_to", "Points off Turnovers", 0, "int", 1), ("fg3_rate", "3PA Rate", 0, "pct1", 0),
    ("ast_rate", "Assisted FGM", 0, "pct1", 1), ("stl", "Steals", 0, "int", 1), ("blk", "Blocks", 0, "int", 1),
    ("drb_pct", "DREB%", 0, "pct1", 1),
]


def all_team_keys():
    seen = {}
    for cat in (FOUR_FACTORS, TEAM_STATS, SCORING):
        for k, _, _, _, d in cat:
            seen[k] = d
    return list(seen.items())
