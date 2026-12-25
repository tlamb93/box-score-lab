"""NHL team-game, skater-game and goalie-game tables from prepped play-by-play
(see data.py) and the official box scores."""
import numpy as np
import pandas as pd

from . import data as D


def _rate(n, d):
    n, d = np.asarray(n, dtype=float), np.asarray(d, dtype=float)
    return np.where(d > 0, n / np.where(d > 0, d, 1), np.nan)


def _toi(s):
    try:
        m, sec = str(s).split(":")
        return int(m) + int(sec) / 60
    except ValueError:
        return np.nan


# counting columns per team-game; each also gets an o_ (opponent) twin
COUNTS = ["gf", "xgf", "cf", "ff", "sf", "hd", "reb", "rush", "gf5", "xgf5", "cf5", "ppg", "ppxg", "pp_n", "pen",
          "hits", "blk", "give", "take", "pim", "fow", "sec", "sec5", "sec_pp"]
BASE = COUNTS + ["o_" + k for k in COUNTS]


def team_games(p, tb, state):
    """One row per (game, team)."""
    home, away = p["home_abbr"].to_numpy(), p["away_abbr"].to_numpy()
    hg, ag = p["home_goalie_id"].notna().to_numpy(), p["away_goalie_id"].notna().to_numpy()
    hs = p["home_skaters"].to_numpy(dtype=float) - ~hg
    as_ = p["away_skaters"].to_numpy(dtype=float) - ~ag
    sh_home = p["sh_home"].to_numpy()
    p = p.assign(pp_sh=np.where(sh_home, hs > as_, as_ > hs))
    a = p[p["att"]]
    f = a[a["fen"]]
    key = lambda df: [df["gid"], df["shoot"]]
    G = pd.DataFrame({
        "gf": f.groupby(key(f))["goal"].sum(), "xgf": f.groupby(key(f))["xg"].sum(),
        "cf": a.groupby(key(a)).size(), "ff": f.groupby(key(f)).size(),
        "sf": f[f["event_type"].isin(["SHOT", "GOAL"])].groupby(key(f[f["event_type"].isin(["SHOT", "GOAL"])])).size(),
        "hd": f.groupby(key(f))["hd"].sum(), "reb": f.groupby(key(f))["reb"].sum(), "rush": f.groupby(key(f))["rush"].sum(),
    })
    a5, f5 = a[a["s5v5"]], f[f["s5v5"]]
    G["gf5"] = f5.groupby(key(f5))["goal"].sum()
    G["xgf5"] = f5.groupby(key(f5))["xg"].sum()
    G["cf5"] = a5.groupby(key(a5)).size()
    fp_ = f[f["pp_sh"]]
    G["ppg"] = fp_.groupby(key(fp_))["goal"].sum()
    G["ppxg"] = fp_.groupby(key(fp_))["xg"].sum()
    pen = p[(p["event_type"] == "PENALTY") & p["penalty_severity"].isin(["Minor", "Major", "Bench Minor", "Bench"])]
    G["pen"] = pen.groupby([pen["gid"], pen["event_team_abbr"]]).size()
    fo = p[p["event_type"] == "FACEOFF"]
    G["fow"] = fo.groupby([fo["gid"], fo["event_team_abbr"]]).size()
    G.index.names = ["gid", "team"]
    G = G.join(state[["sec", "sec5", "sec_pp", "pp_n"]], how="outer")
    b = tb.assign(gid=tb["game_id"].astype("int64").astype(str)).set_index(["gid", "team_abbrev"])
    b.index.names = ["gid", "team"]
    for k, c in (("hits", "hits"), ("blk", "blocked_shots"), ("give", "giveaways"), ("take", "takeaways"), ("pim", "pim")):
        G[k] = pd.to_numeric(b[c], errors="coerce").reindex(G.index)
    G = G.fillna(0).reset_index()
    # opponent columns
    games = p.drop_duplicates("gid").set_index("gid")[["home_abbr", "away_abbr"]]
    G["home"] = G["team"].to_numpy() == games.loc[G["gid"], "home_abbr"].to_numpy()
    G["opp"] = np.where(G["home"], games.loc[G["gid"], "away_abbr"].to_numpy(), games.loc[G["gid"], "home_abbr"].to_numpy())
    O = G.set_index(["gid", "team"])
    opp = O.reindex(pd.MultiIndex.from_arrays([G["gid"], G["opp"]]))
    for k in COUNTS:
        G["o_" + k] = opp[k].to_numpy()
    G["sec_pk"] = G["o_sec_pp"]
    return derive(G)


def derive(t):
    """Rates from counting stats; works on team-games and season totals."""
    s60 = lambda n, d: 3600 * _rate(n, d)
    t["xg_pct"] = _rate(t["xgf"], t["xgf"] + t["o_xgf"])
    t["xg_pct5"] = _rate(t["xgf5"], t["xgf5"] + t["o_xgf5"])
    t["cf_pct5"] = _rate(t["cf5"], t["cf5"] + t["o_cf5"])
    t["xgf60_5"], t["xga60_5"] = s60(t["xgf5"], t["sec5"]), s60(t["o_xgf5"], t["sec5"])
    t["cf60_5"], t["ca60_5"] = s60(t["cf5"], t["sec5"]), s60(t["o_cf5"], t["sec5"])
    t["sf60"], t["sa60"] = s60(t["sf"], t["sec"]), s60(t["o_sf"], t["sec"])
    for k in ("hd", "reb", "rush"):
        t[k + "60"], t["o_" + k + "60"] = s60(t[k], t["sec"]), s60(t["o_" + k], t["sec"])
    t["quality"], t["o_quality"] = _rate(t["xgf"], t["ff"]), _rate(t["o_xgf"], t["o_ff"])
    t["finish60"] = s60(t["gf"] - t["xgf"], t["sec"])
    t["gsax60"] = s60(t["o_xgf"] - t["o_gf"], t["sec"])
    t["sh_pct"], t["sv_pct"] = _rate(t["gf"], t["sf"]), 1 - _rate(t["o_gf"], t["o_sf"])
    t["pdo"] = t["sh_pct"] + t["sv_pct"]
    t["pp_pct"], t["pk_pct"] = _rate(t["ppg"], t["pp_n"]), 1 - _rate(t["o_ppg"], t["o_pp_n"])
    t["ppxg60"], t["pkxga60"] = s60(t["ppxg"], t["sec_pp"]), s60(t["o_ppxg"], t["o_sec_pp"])
    t["pen_drawn60"], t["pen_taken60"] = s60(t["o_pen"], t["sec"]), s60(t["pen"], t["sec"])
    t["fo_pct"] = _rate(t["fow"], t["fow"] + t["o_fow"])
    g = t["games"] if "games" in t else 1
    for k, src in (("gf_gp", "gf"), ("ga_gp", "o_gf"), ("xgf_gp", "xgf"), ("xga_gp", "o_xgf"), ("sf_gp", "sf"), ("sa_gp", "o_sf")):
        t[k] = t[src] / g
    t["gd_gp"] = (t["gf"] - t["o_gf"]) / g
    t["gax"] = t["gf"] - t["xgf"]
    return t


def season(tg):
    s = tg.groupby("team")[BASE].sum()
    s["games"] = tg.groupby("team").size()
    s["o_sec_pp"] = tg.groupby("team")["o_sec_pp"].sum()
    s["sec_pk"] = s["o_sec_pp"]
    if "b_g" in tg:  # player box score totals (see add_box)
        s[BOX_SUMS] = tg.groupby("team")[BOX_SUMS].sum()
    s = derive(s.copy())
    if "b_g" in s:
        for k in BOX_SUMS + ["hits", "blk", "take", "give", "pim"]:
            s[k + "_g"] = s[k] / s["games"]
        s["b_xgd5_g"] = (s["xgf5"] - s["o_xgf5"]) / s["games"]
        s["b_sv_pct"] = _rate(s["b_sv"], s["b_sa"])
        s["b_hd_sv"] = 1 - _rate(s["b_hd_ga"], s["b_hd_sa"])
    return s


BOX_SUMS = ["b_g", "b_a", "b_pts", "b_sog", "b_sa", "b_sv", "b_ga", "b_xga", "b_gsax", "b_hd_sa", "b_hd_ga"]


def add_box(tg, sk, gl):
    """Team totals of the skater and goalie box scores, one column per stat."""
    key = pd.MultiIndex.from_frame(tg[["gid", "team"]])
    for df, cols in ((sk, ("g", "a", "pts", "sog")), (gl, ("sa", "sv", "ga", "xga", "gsax", "hd_sa", "hd_ga"))):
        t = df.groupby(["game_id", "team"])[list(cols)].sum().reindex(key)
        for c in cols:
            tg["b_" + c] = t[c].fillna(0).to_numpy()
    return tg


# --- players ------------------------------------------------------------------
def skater_games(p, pb, names, tg):
    """Skater-games: official box plus xG, on-ice and Game Score parts."""
    b = pb[pb["shots_against"].isna()].copy()
    b["gid"] = b["game_id"].astype("int64").astype(str)
    b["pid"] = b["player_id"].astype("int64").astype(str)
    d = pd.DataFrame({"game_id": b["gid"], "pid": b["pid"], "team": b["team_abbrev"], "pos": b["position"],
                      "name": b["pid"].map(names).fillna(b["player_name"])})
    for k, c in (("g", "goals"), ("a", "assists"), ("pts", "points"), ("pm", "plus_minus"), ("pim", "pim"), ("hits", "hits"),
                 ("sog", "shots_on_goal"), ("blk", "blocked_shots"), ("give", "giveaways"), ("take", "takeaways"), ("shifts", "shifts")):
        d[k] = pd.to_numeric(b[c], errors="coerce").fillna(0).to_numpy()
    d["toi"] = b["toi"].map(_toi).to_numpy()
    d = d[d["toi"] > 0].reset_index(drop=True)
    key = list(zip(d["game_id"], d["pid"]))
    pid1 = p["event_player_1_id"].astype("Int64").astype(str)
    pid2 = p["event_player_2_id"].astype("Int64").astype(str)
    pid3 = p["event_player_3_id"].astype("Int64").astype(str)
    f = p["fen"].to_numpy()
    ix = lambda m, ids: pd.Series(1, index=pd.MultiIndex.from_arrays([p.loc[m, "gid"], ids[m]])).groupby(level=[0, 1]).sum()
    ixg = pd.Series(p.loc[f, "xg"].to_numpy(), index=pd.MultiIndex.from_arrays([p.loc[f, "gid"], pid1[f]])).groupby(level=[0, 1]).sum()
    goal = (p["event_type"] == "GOAL").to_numpy()
    pen = (p["event_type"] == "PENALTY").to_numpy()
    fo = (p["event_type"] == "FACEOFF").to_numpy()
    take = lambda s: np.array([s.get(k, 0.0) for k in key], dtype=float)
    d["ixg"] = take(ixg)
    d["iff"] = take(ix(f, pid1))
    d["a1"] = take(ix(goal & (p["event_player_2_type"] == "Assist").to_numpy(), pid2))
    d["a2"] = take(ix(goal & (p["event_player_3_type"] == "Assist").to_numpy(), pid3))
    d["pt"] = take(ix(pen & (p["event_player_1_type"] == "PenaltyOn").to_numpy(), pid1))
    d["pd_"] = take(ix(pen & (p["event_player_2_type"] == "DrewBy").to_numpy(), pid2))
    d["fow"] = take(ix(fo, pid1))
    d["fol"] = take(ix(fo, pid2))
    O = D.on_ice(p).set_index(["gid", "pid"])
    O = O[~O.index.duplicated()]
    for c in ("toi", "toi5", "cf", "ca", "xf", "xa", "gf", "ga", "cf5", "ca5", "xf5", "xa5", "gf5", "ga5", "toipp", "toipk", "xfpp", "xapk"):
        src = {"toi": "toi"}.get(c, c)
        d["on_" + c] = O[src].reindex(pd.MultiIndex.from_tuples(key)).fillna(0).to_numpy()
    T = tg.set_index(["gid", "team"])
    tt = T.reindex(pd.MultiIndex.from_arrays([d["game_id"], d["team"]]))
    d["xg_pct"] = _rate(d["on_xf"], d["on_xf"] + d["on_xa"])
    d["on5"] = _rate(d["on_xf5"], d["on_xf5"] + d["on_xa5"])
    off_f = tt["xgf5"].to_numpy() - d["on_xf5"].to_numpy()
    off_a = tt["o_xgf5"].to_numpy() - d["on_xa5"].to_numpy()
    d["off5"] = _rate(off_f, off_f + off_a)
    d["rel5"] = 100 * (d["on5"] - d["off5"])
    d["adj5"] = adj_xg_pct(d["on_xf5"], d["on_xa5"])
    d["xgd5"] = d["on_xf5"] - d["on_xa5"]
    d["cf_pct5"] = _rate(d["on_cf5"], d["on_cf5"] + d["on_ca5"])
    # Game Score (Dom Luszczyszyn's weights)
    d["gmsc"] = (0.75 * d["g"] + 0.7 * d["a1"] + 0.55 * d["a2"] + 0.075 * d["sog"] + 0.05 * d["blk"]
                 + 0.15 * d["pd_"] - 0.15 * d["pt"] + 0.01 * d["fow"] - 0.01 * d["fol"]
                 + 0.05 * d["on_cf5"] - 0.05 * d["on_ca5"] + 0.15 * d["on_gf5"] - 0.15 * d["on_ga5"])
    d["xgs"] = xgame_score(d)
    return d


# xGameSc: weights fit on 2025-26 to predict a blend of 25% the game's own results and 75% the
# player's results in the rest of the season, then put on Game Score's scale. Tested on 2026-27.
XGS_W = {"g": 0.92, "a1": 0.84, "a2": 0.68, "sog": 0.07, "pd_": 0.06, "ixg": 0.65}
XGS_ONGD5, XGS_PP, XGS_PK, XGS_CONST = 0.07, 0.18, 0.19, -0.154
PP_RATE, PK_RATE = 0.002132, 0.002078  # league xG per second for / against on the PP / PK (2025-26)


def xgame_score(d):
    pp_net = d["on_xfpp"] - PP_RATE * d["on_toipp"]   # power-play chances above an average unit
    pk_net = PK_RATE * d["on_toipk"] - d["on_xapk"]   # penalty-kill chances prevented
    return (sum(w * d[k] for k, w in XGS_W.items()) + XGS_ONGD5 * (d["on_gf5"] - d["on_ga5"])
            + XGS_PP * pp_net + XGS_PK * pk_net + XGS_CONST)


G_XGS_CONST = 0.21     # goalie xGameSc = 0.75 x GSAx + this, so an average goalie night matches Game Score
GSAX_PRIOR_GAMES = 85  # games of league-average goaltending blended into Adj GSAx/60 (fit on 2025-26)


ADJ_PRIOR = 1.0  # xG of league-average play (about 12 minutes of 5-on-5) blended into Adj xG%


def adj_xg_pct(xf, xa):
    """5v5 on-ice xG% pulled toward 50% by ADJ_PRIOR xG, so a few minutes can't top the list."""
    return (xf + ADJ_PRIOR / 2) / (xf + xa + ADJ_PRIOR)


def goalie_games(p, pb, names):
    b = pb[pb["shots_against"].notna()].copy()
    b["gid"] = b["game_id"].astype("int64").astype(str)
    b["pid"] = b["player_id"].astype("int64").astype(str)
    b["toi_m"] = b["toi"].map(_toi)
    b = b[b["toi_m"] > 0]
    d = pd.DataFrame({"game_id": b["gid"].to_numpy(), "pid": b["pid"].to_numpy(), "team": b["team_abbrev"].to_numpy(), "pos": "G",
                      "name": b["pid"].map(names).fillna(b["player_name"]).to_numpy(), "toi": b["toi_m"].to_numpy(),
                      "sa": pd.to_numeric(b["shots_against"], errors="coerce").fillna(0).to_numpy(),
                      "sv": pd.to_numeric(b["saves"], errors="coerce").fillna(0).to_numpy(),
                      "ga": pd.to_numeric(b["goals_against"], errors="coerce").fillna(0).to_numpy(),
                      "dec": b["decision"].fillna("").to_numpy(), "starter": b["starter"].fillna(False).astype(bool).to_numpy()})
    f = p[p["fen"] & p["d_goalie"].notna()]
    gk = pd.MultiIndex.from_arrays([f["gid"], f["d_goalie"].astype("int64").astype(str)])
    xga = pd.Series(f["xg"].to_numpy(), index=gk).groupby(level=[0, 1]).sum()
    gal = pd.Series(f["goal"].to_numpy(dtype=float), index=gk).groupby(level=[0, 1]).sum()
    hd = f["hd"].to_numpy()
    hd_sa = pd.Series((hd & f["event_type"].isin(["SHOT", "GOAL"]).to_numpy()).astype(float), index=gk).groupby(level=[0, 1]).sum()
    hd_ga = pd.Series((hd & f["goal"].to_numpy()).astype(float), index=gk).groupby(level=[0, 1]).sum()
    # rebounds allowed: a shot this goalie saved followed by another attempt within 3 seconds
    key = list(zip(d["game_id"], d["pid"]))
    take = lambda s: np.array([s.get(k, 0.0) for k in key], dtype=float)
    d["xga"] = take(xga)
    d["ga_pbp"] = take(gal)
    d["hd_sa"], d["hd_ga"] = take(hd_sa), take(hd_ga)
    reb = p[p["reb"] & p["d_goalie"].notna()]
    d["reb_a"] = take(pd.Series(1.0, index=pd.MultiIndex.from_arrays([reb["gid"], reb["d_goalie"].astype("int64").astype(str)])).groupby(level=[0, 1]).sum())
    d["sv_pct"] = _rate(d["sv"], d["sa"])
    d["gsax"] = d["xga"] - d["ga_pbp"]
    d["hd_sv"] = 1 - _rate(d["hd_ga"], d["hd_sa"])
    ld_sa, ld_ga = d["sa"] - d["hd_sa"], d["ga"] - d["hd_ga"]
    d["ld_sv"] = 1 - _rate(ld_ga, ld_sa)
    d["gmsc"] = -0.75 * d["ga"] + 0.1 * d["sv"]
    d["xgs"] = 0.75 * d["gsax"] + G_XGS_CONST
    return d.reset_index(drop=True)


# Box scores: (key, label, format, direction, qualify) -- qualify (col, min) to be shaded
SKATER_BOX = [
    ("toi", "TOI", "toi", 0, None), ("xgs", "xGameSc", "num2", 1, None), ("gmsc", "GameSc", "num2", 1, None), ("adj5", "Adj xG%", "pct1", 1, None), ("xgd5", "xG Diff", "signed2", 1, None),
    ("g", "G", "int", 1, None), ("a", "A", "int", 1, None), ("pts", "P", "int", 1, None),
    ("ixg", "xG", "num2", 1, None), ("xg_pct", "xG%", "pct1", 1, None),
    ("on5", "xG% On-Ice", "pct1", 1, ("on_toi5", 180)), ("off5", "xG% Off-Ice", "pct1", -1, ("on_toi5", 180)),
    ("rel5", "Rel xG%", "signedpct1", 1, ("on_toi5", 180)),
    ("sog", "SOG", "int", 1, None), ("pm", "+/-", "signed0", 1, None),
    ("hits", "HIT", "int", 0, None), ("blk", "BLK", "int", 1, None), ("take", "TK", "int", 1, None),
    ("give", "GV", "int", -1, None), ("pim", "PIM", "int", -1, None),
]
GOALIE_BOX = [
    ("toi", "TOI", "toi", 0, None), ("xgs", "xGameSc", "num2", 1, None), ("gmsc", "GameSc", "num2", 1, None), ("sa", "SA", "int", 0, None),
    ("sv", "SV", "int", 1, None), ("ga", "GA", "int", -1, None), ("sv_pct", "SV%", "sv", 1, None),
    ("xga", "xGA", "num2", 0, None), ("gsax", "GSAx", "signed2", 1, None),
    ("hd_sv", "HD SV%", "sv", 1, ("hd_sa", 3)),
]
MIN_TOI = 8     # skater-games below this many minutes aren't shaded or pooled
MIN_G_TOI = 40  # goalie-games

# Team sections: (key, label, indent, format, direction)
XG_ROWS = [("gf", "Goals", 0, "int", 1), ("xgf", "Expected Goals (xG)", 0, "num2", 1), ("gax", "Goals Above Expected", 0, "signed2", 1),
           ("xg_pct", "xG%", 0, "pct1", 1), ("xg_pct5", "5v5 xG%", 0, "pct1", 1),
           ("hd", "High-Danger Chances", 0, "int", 1), ("reb", "Rebound Chances", 0, "int", 1), ("rush", "Rush Chances", 0, "int", 1),
           ("quality", "xG per Unblocked Attempt", 0, "num2", 1)]
SHOT_ROWS = [("sf", "Shots on Goal", 0, "int", 1), ("cf", "Shot Attempts (Corsi)", 0, "int", 1), ("cf_pct5", "5v5 CF%", 0, "pct1", 1),
             ("sh_pct", "Shooting %", 0, "pct1", 1), ("sv_pct", "Save %", 0, "sv", 1), ("pdo", "PDO", 0, "num2", 0),
             ("fo_pct", "Faceoff %", 0, "pct1", 1)]
SPECIAL_ROWS = [("ppg", "Power-Play Goals", 0, "int", 1), ("pp_n", "Power-Play Chances", 0, "int", 1), ("pp_pct", "Power Play %", 0, "pct1", 1),
                ("ppxg", "Power-Play xG", 0, "num2", 1), ("pen", "Penalties Taken", 0, "int", -1), ("pim", "Penalty Minutes", 0, "int", -1)]
PUCK_ROWS = [("hits", "Hits", 0, "int", 0), ("blk", "Blocked Shots", 0, "int", 1), ("take", "Takeaways", 0, "int", 1),
             ("give", "Giveaways", 0, "int", -1)]


def all_team_keys():
    seen = {}
    for cat in (XG_ROWS, SHOT_ROWS, SPECIAL_ROWS, PUCK_ROWS):
        for k, _, _, _, d in cat:
            seen[k] = d
    return list(seen.items())
