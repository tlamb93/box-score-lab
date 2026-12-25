"""Team-game stats: one row per (game_id, team)."""
import numpy as np
import pandas as pd


def scrimmage(pbp):
    """Plays counted for EPA, success and play totals (same filter as rbsdm.com:
    every pass or rush with an EPA, including plays nullified by penalty)."""
    m = ((pbp["pass"] == 1) | (pbp["rush"] == 1)) & pbp["epa"].notna() & pbp["posteam"].notna()
    p = pbp[m].copy()
    p["success"] = (p["epa"] > 0).astype(float)
    p["first_down"] = p["first_down"].fillna(0)
    p["yards_gained"] = p["yards_gained"].fillna(0)
    return p


def _rate(num, den):
    return np.where(den > 0, num / np.where(den > 0, den, 1), np.nan)


def _split(p, mask, prefix):
    g = p[mask].groupby(["game_id", "posteam"])
    return pd.DataFrame({
        f"{prefix}_epa": g["epa"].mean(),
        f"{prefix}_sr": g["success"].mean(),
        f"{prefix}_fd": g["first_down"].mean(),
        f"{prefix}_n": g.size(),
    })


def offense(pbp, p):
    g = p.groupby(["game_id", "posteam"])
    o = pd.DataFrame({
        "epa_play": g["epa"].mean(),
        "success": g["success"].mean(),
        "ypp": g["yards_gained"].mean(),
        "explosive": g["yards_gained"].apply(lambda s: (s >= 12).mean()),
        "plays": g.size(),
    })
    dp = p[p["pass"] == 1].groupby(["game_id", "posteam"])
    o["epa_db"] = dp["epa"].mean()
    o["ypdb"] = dp["yards_gained"].mean()
    o["epa_rush"] = p[p["rush"] == 1].groupby(["game_id", "posteam"])["epa"].mean()
    o["third_sr"] = p[p["down"] == 3].groupby(["game_id", "posteam"])["success"].mean()

    # Series conversion rate: share of series (first-and-ten to first-and-ten)
    # that earn a new first down or touchdown. Split by the series' first play.
    s = p[p["series"].notna() & ~p["series_result"].isin(["QB kneel", "End of half"])]
    s = s.sort_values(["game_id", "play_id"])
    ser = s.groupby(["game_id", "posteam", "series"]).agg(
        first_rush=("rush", "first"), ok=("series_success", "first")).reset_index()
    ser["ok"] = ser["ok"].fillna(0)
    gs = ser.groupby(["game_id", "posteam"])
    o["scr_all"] = gs["ok"].mean()
    o["scr_n"] = gs.size()
    o["scr_rush"] = ser[ser["first_rush"] == 1].groupby(["game_id", "posteam"])["ok"].mean()
    o["scr_pass"] = ser[ser["first_rush"] != 1].groupby(["game_id", "posteam"])["ok"].mean()

    # Red zone TD rate: drives that ran a play at the opponent's 20 or closer.
    rz = p[p["yardline_100"] <= 20].groupby(["game_id", "posteam", "fixed_drive"])["fixed_drive_result"].first()
    rz = (rz == "Touchdown").groupby(["game_id", "posteam"])
    o["rz_td"] = rz.mean()
    o["rz_n"] = rz.size()

    # Breakdown rows
    early = p["down"].isin([1, 2])
    late = p["down"].isin([3, 4])
    for mask, pre in [(p["rush"] == 1, "rush"), (p["pass"] == 1, "pass"),
                      (early, "early"), (early & (p["rush"] == 1), "early_rush"), (early & (p["pass"] == 1), "early_pass"),
                      (late, "late"), (late & (p["rush"] == 1), "late_rush"), (late & (p["pass"] == 1), "late_pass")]:
        o = o.join(_split(p, mask, "bd_" + pre))
    o["bd_all_epa"], o["bd_all_sr"], o["bd_all_fd"], o["bd_all_n"] = o["epa_play"], o["success"], g["first_down"].mean(), o["plays"]
    return o


def _mode(df, keys, col):
    """Most common value of `col` per group (ties: first alphabetically)."""
    n = df.groupby(keys + [col]).size().rename("n").reset_index()
    n = n.sort_values(keys + ["n", col], ascending=[True] * len(keys) + [False, True])
    return n.drop_duplicates(keys).set_index(keys)[col]


def drives(pbp):
    """One row per offensive drive with the points it scored."""
    d = pbp[pbp["posteam"].notna() & pbp["fixed_drive"].notna()
            & ~pbp["play_type"].isin(["kickoff"]) & pbp["play_type"].notna()]
    d = d.copy()
    d["pts"] = (d["posteam_score_post"] - d["posteam_score"]).clip(lower=0).fillna(0)
    scrim = d[(d["pass"] == 1) | (d["rush"] == 1)]
    dk = ["game_id", "fixed_drive"]
    keys = pd.DataFrame({"posteam": _mode(scrim, dk, "posteam"), "defteam": _mode(scrim, dk, "defteam"),
                         "start": scrim.groupby(dk)["yardline_100"].first()}).reset_index()
    pts = d.merge(keys, on=["game_id", "fixed_drive", "posteam"]).groupby(["game_id", "fixed_drive", "posteam"]).agg(
        pts=("pts", "sum"), result=("fixed_drive_result", "first"), fds=("drive_first_downs", "first"),
        defteam=("defteam_y", "first"), start=("start", "first")).reset_index()
    nplays = scrim.groupby(["game_id", "fixed_drive", "posteam"]).size().rename("n").reset_index()
    return pts.merge(nplays, on=["game_id", "fixed_drive", "posteam"], how="left")


def defense(pbp, p, dr):
    """Indexed by (game_id, defteam)."""
    havoc = ((p["tackled_for_loss"] == 1) | (p["sack"] == 1) | (p["interception"] == 1)
             | (p["fumble_forced"] == 1) | p["pass_defense_1_player_id"].notna())
    p = p.assign(havoc=havoc.astype(int), pbu=p["pass_defense_1_player_id"].notna().astype(int),
                 stuff=((p["play_type"] == "run") & (p["rush"] == 1) & (p["yards_gained"] <= 0)).astype(int))
    g = p.groupby(["game_id", "defteam"])
    d = pd.DataFrame({
        "def_plays": g.size(),
        "havoc": g["havoc"].sum(),
        "havoc_pass": p[p["pass"] == 1].groupby(["game_id", "defteam"])["havoc"].sum(),
        "havoc_rush": p[p["rush"] == 1].groupby(["game_id", "defteam"])["havoc"].sum(),
        "sacks": g["sack"].sum(),
        "qb_hits": g["qb_hit"].sum(),
        "stuffs": g["stuff"].sum(),
        "pbu": g["pbu"].sum(),
        "ints": g["interception"].sum(),
        "ff": g["fumble_forced"].sum(),
        "fr": g["fumble_lost"].sum(),
    })
    d[["havoc_pass", "havoc_rush"]] = d[["havoc_pass", "havoc_rush"]].fillna(0)

    opp = dr.groupby(["game_id", "defteam"]).agg(drives=("pts", "size"), pts=("pts", "sum"),
                                                 opp_start=("start", "mean"))
    three_out = dr[(dr["result"] == "Punt") & (dr["fds"].fillna(0) == 0) & (dr["n"].fillna(0) <= 3)]
    opp["tno"] = three_out.groupby(["game_id", "defteam"]).size()
    opp["tno"] = opp["tno"].fillna(0)
    opp["ppd"] = opp["pts"] / opp["drives"]
    opp["opp_start"] = 100 - opp["opp_start"]
    return d, opp


def turnovers(pbp, p):
    to = p[(p["interception"] == 1) | (p["fumble_lost"] == 1)]
    g = to.groupby(["game_id", "posteam"])
    off = pd.DataFrame({"to": g.size(), "to_epa_off": g["epa"].sum()})
    dfn = to.groupby(["game_id", "defteam"])["epa"].sum().mul(-1).rename("to_epa_def")

    st = pbp[(pbp["special"] == 1) & (pbp["fumble_lost"] == 1) & pbp["epa"].notna()]
    rows = []
    for _, r in st.iterrows():
        rows.append((r["game_id"], r["posteam"], r["epa"]))
        rows.append((r["game_id"], r["defteam"], -r["epa"]))
    st_epa = pd.DataFrame(rows, columns=["game_id", "team", "to_epa_st"]).groupby(["game_id", "team"])["to_epa_st"].sum() \
        if rows else pd.Series(dtype=float, name="to_epa_st")
    st_cnt = pd.Series(dtype=float)
    if len(st):
        loser = np.where(st["fumbled_1_team"] == st["posteam"], st["posteam"], st["defteam"])
        st_cnt = pd.Series(1, index=pd.MultiIndex.from_arrays([st["game_id"], loser])).groupby(level=[0, 1]).sum()
    return off, dfn, st_epa, st_cnt


def team_games(pbp):
    p = scrimmage(pbp)
    tg = pd.DataFrame({"week": p.groupby(["game_id", "posteam"])["week"].max(), "opp": _mode(p, ["game_id", "posteam"], "defteam")})
    tg.index.names = ["game_id", "team"]

    off = offense(pbp, p)
    off.index.names = ["game_id", "team"]
    tg = tg.join(off)
    # pass rate over expected (percentage points)
    xp = p[p["xpass"].notna()]
    tg["proe"] = ((xp["pass"] - xp["xpass"]) * 100).groupby([xp["game_id"], xp["posteam"]]).mean().rename_axis(["game_id", "team"])

    dr = drives(pbp)
    tg["start_fp"] = (100 - dr.groupby(["game_id", "posteam"])["start"].mean()).rename_axis(["game_id", "team"])
    dfn, opp_drives = defense(pbp, p, dr)
    dfn.index.names = ["game_id", "team"]
    opp_drives.index.names = ["game_id", "team"]
    tg = tg.join(dfn).join(opp_drives[["drives", "ppd", "tno", "opp_start"]])

    pen = pbp[(pbp["penalty"] == 1) & pbp["penalty_team"].notna()]
    pg = pen.groupby(["game_id", "penalty_team"])
    tg["pens"] = pg.size().rename_axis(["game_id", "team"])
    tg["pen_yds"] = pg["penalty_yards"].sum().rename_axis(["game_id", "team"])

    to_off, to_def, st_epa, st_cnt = turnovers(pbp, p)
    to_off.index.names = ["game_id", "team"]
    to_def.index.names = ["game_id", "team"]
    tg = tg.join(to_off).join(to_def)
    tg["to_epa_st"] = st_epa.reindex(tg.index).fillna(0).to_numpy() if len(st_epa) else 0.0
    tg["to"] = tg["to"].fillna(0) + (st_cnt.reindex(tg.index).fillna(0).to_numpy() if len(st_cnt) else 0)
    for c in ["to_epa_off", "to_epa_def"]:
        tg[c] = tg[c].fillna(0)
    tg["to_epa_net"] = tg["to_epa_off"] + tg["to_epa_def"] + tg["to_epa_st"]
    # Luck inputs: offensive points, fumbles (recovering one is a coin flip),
    # interceptions thrown, EPA/play without turnover plays, kicking misses.
    key = ["game_id", "posteam"]
    ix = lambda s: s.rename_axis(["game_id", "team"])
    tg["off_pts"] = ix(dr.groupby(key)["pts"].sum())
    tg["drives_off"] = ix(dr.groupby(key).size())
    own_fum = p[(p["fumble"] == 1) & (p["fumbled_1_team"] == p["posteam"])]
    tg["fum"] = ix(own_fum.groupby(key).size())
    tg["fum_lost"] = ix(own_fum.groupby(key)["fumble_lost"].sum())
    tg["ints_thrown"] = ix(p.groupby(key)["interception"].sum())
    nt = p[(p["interception"] != 1) & (p["fumble_lost"] != 1)]
    tg["epa_nt"] = ix(nt.groupby(key)["epa"].mean())
    k = pbp[pbp["posteam"].notna()]
    tg["fg_miss"] = ix(k[k["field_goal_result"].isin(["missed", "blocked"])].groupby(key).size())
    tg["xp_miss"] = ix(k[k["extra_point_result"].isin(["failed", "blocked"])].groupby(key).size())
    tg[COUNT_COLS + ["off_pts", "fum", "fum_lost", "ints_thrown", "fg_miss", "xp_miss"]] = \
        tg[COUNT_COLS + ["off_pts", "fum", "fum_lost", "ints_thrown", "fg_miss", "xp_miss"]].fillna(0)
    return tg.reset_index()


COUNT_COLS = ["havoc", "havoc_pass", "havoc_rush", "sacks", "qb_hits", "stuffs", "pbu", "ints", "ff", "fr", "tno",
              "pens", "pen_yds"]


def season_frame(pbp):
    """Rewrite a season of play-by-play so every team's season looks like one
    'game' (game_id='season'); drive and series ids stay unique per game."""
    f = pbp.copy()
    code = pd.Series(pd.factorize(f["game_id"])[0], index=f.index)
    f["fixed_drive"] = code * 1000 + f["fixed_drive"]
    f["series"] = code * 1000 + f["series"]
    f["play_id"] = code * 100000 + f["play_id"]
    f["game_id"] = "season"
    return f


def allowed(pbp):
    """Offensive stats allowed by each defense (season frame or game)."""
    sw = pbp.copy()
    sw["posteam"], sw["defteam"] = pbp["defteam"], pbp["posteam"]
    o = offense(sw, scrimmage(sw))
    xp = scrimmage(sw)
    xp = xp[xp["xpass"].notna()]
    o["proe"] = ((xp["pass"] - xp["xpass"]) * 100).groupby([xp["game_id"], xp["posteam"]]).mean()
    o.index.names = ["game_id", "team"]
    return o


# --- metric catalogue -------------------------------------------------------
# (key, label, indent, format, direction)  direction: 1 higher is better,
# -1 lower is better, 0 no colour.
OFFENSE = [
    ("epa_play", "EPA/Play", 0, "epa", 1),
    ("epa_db", "EPA/Dropback", 1, "epa", 1),
    ("epa_rush", "EPA/Rush", 1, "epa", 1),
    ("success", "Success Rate", 0, "pct", 1),
    ("scr_all", "SCR, all series", 0, "pct", 1),
    ("scr_rush", "After rush", 1, "pct", 1),
    ("scr_pass", "After pass", 1, "pct", 1),
    ("ypp", "Yards/Play", 0, "num1", 1),
    ("ypdb", "Yards/Dropback", 1, "num1", 1),
    ("explosive", "Explosive Play Rate", 0, "pct", 1),
    ("third_sr", "3rd Down Success Rate", 0, "pct", 1),
    ("rz_td", "Red Zone TD Rate", 0, "pct", 1),
    ("proe", "Pass Rate Over Expected", 0, "signedpct1", 0),
]
DEFENSE = [
    ("def_plays", "Scrimmage Plays", 0, "int", 0),
    ("drives", "Drives Faced", 0, "int", 0),
    ("ppd", "Points Allowed/Drive", 0, "num2", -1),
    ("tno", "Three-and-Outs Forced", 0, "int", 1),
    ("havoc", "Havoc Plays Created", 0, "int", 1),
    ("havoc_pass", "Passing", 1, "int", 1),
    ("havoc_rush", "Rushing", 1, "int", 1),
    ("sacks", "Sacks Generated", 0, "int", 1),
    ("qb_hits", "QB Hits", 0, "int", 1),
    ("stuffs", "Runs Stuffed", 0, "int", 1),
    ("pbu", "Pass Breakups", 0, "int", 1),
    ("ints", "Interceptions", 0, "int", 1),
    ("ff", "Fumbles Forced", 0, "int", 1),
    ("fr", "Fumbles Recovered", 0, "int", 1),
]
FIELD = [
    ("start_fp", "Avg Starting Field Position", 0, "fieldpos", 1),
    ("opp_start", "Opponent Avg Starting Field Position", 0, "fieldpos", -1),
    ("pens", "Penalties", 0, "int", -1),
    ("pen_yds", "Penalty Yards", 0, "int", -1),
]
TURNOVERS = [
    ("to", "Turnovers", 0, "int", -1),
    ("to_epa_off", "Turnover EPA, offense", 0, "signed1", 1),
    ("to_epa_def", "Turnover EPA, defense", 0, "signed1", 1),
    ("to_epa_st", "Turnover EPA, special teams", 0, "signed1", 1),
    ("to_epa_net", "Turnover EPA, net", 0, "signed1", 1),
]
BREAKDOWN_ROWS = [
    ("all", "All plays", 0), ("rush", "Rush", 1), ("pass", "Pass", 1),
    ("early", "Early downs (1st & 2nd)", 0), ("early_rush", "Early rush", 1), ("early_pass", "Early pass", 1),
    ("late", "Late downs (3rd & 4th)", 0), ("late_rush", "Late rush", 1), ("late_pass", "Late pass", 1),
]
BREAKDOWN_COLS = [("epa", "EPA/play", "epa", 1), ("sr", "SR", "pct0", 1), ("fd", "1st%", "pct0", 1), ("n", "Plays", "int", 0)]


def all_metric_keys():
    keys = [(k, d) for k, _, _, _, d in OFFENSE + DEFENSE + FIELD + TURNOVERS]
    for r, _, _ in BREAKDOWN_ROWS:
        for c, _, _, d in BREAKDOWN_COLS:
            keys.append((f"bd_{r}_{c}", d))
    return keys
