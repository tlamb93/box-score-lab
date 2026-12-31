"""NFL: scores, team stats and player stats from nflverse play-by-play."""
import json
import os
import shutil
from datetime import datetime, timezone

import numpy as np
import pandas as pd

import predict
import races
import top_games
import windows
from prose import Voice
from common import rank_table, ranks_by_day, season_to_date_percentiles, season_to_date_rank, season_to_date_stats, write_json
from . import analysis, fetch, fourth, luck, narrative, profile as pf, player_stats as ps, plays, rye, scheme, team_stats as ts, weather
from .teams import as_json as teams_json

SPORT = {"id": "nfl", "name": "NFL"}
WEEK_LABELS = {19: "Wild Card", 20: "Divisional", 21: "Conference", 22: "Super Bowl"}
NEUTRAL = (0.10, 0.90)  # win probability range kept by the neutral filter

# Settings another football sport (college) can swap in; see sports/cfb.
CFG = {"drop": set(), "pool": None, "cols": None, "leaders": None, "player_notable": None}


def _keep(cat):
    return [r for r in cat if r[0] not in CFG["drop"]]


def _pool(tg):
    return None if CFG["pool"] is None else CFG["pool"](tg)


# --- models -----------------------------------------------------------------
def _models(season, cache_dir, current, refresh):
    rp = os.path.join(cache_dir, "nfl", f"rye_model_{season}.json")
    fp = os.path.join(cache_dir, "nfl", f"fourth_model_{season}.json")
    lp = os.path.join(cache_dir, "nfl", f"luck_model_{season}.json")
    if all(os.path.exists(x) for x in (rp, fp, lp)) and not refresh:
        return rye.load(rp), fourth.load(fp), fourth.load(lp)
    frames = [fetch.pbp(s, cache_dir) for s in range(season - 3, season)] + [current]
    r, f = rye.fit(frames), fourth.fit(frames)
    lk = luck.fit([ts.team_games(x[x["season_type"].isin(["REG", "POST"])]) for x in frames if x is not None])
    rye.save(r, rp)
    fourth.save(f, fp)
    fourth.save(lk, lp)
    return r, f, lk


# --- percentiles ------------------------------------------------------------
def _team_percentiles(tg):
    pct = {}
    for key, direction in ts.all_metric_keys():
        if key in tg and direction:
            pct[key] = season_to_date_percentiles(tg[key].to_numpy(dtype=float), tg["week"].to_numpy(), direction > 0, _pool(tg))
    return pct


def _player_percentiles(df, cols, qualify_col, qualify_min):
    q = (df[qualify_col] >= qualify_min).to_numpy()
    pct = {}
    for key, _, _, direction in cols:
        if direction == 0 or key not in df:
            continue
        vals = df[key].to_numpy(dtype=float).copy()
        vals[~q] = np.nan
        pct[key] = season_to_date_percentiles(vals, df["week"].to_numpy(), direction > 0)
    return pct


def _cell(v, p=None):
    return {"v": v, "p": p} if p is not None else {"v": v}


# --- one variant (all plays or neutral situations) --------------------------
def _player_tables(pbp, model, week_of, pressure):
    C = CFG["cols"] or {"passing": ps.PASSING, "rushing": ps.RUSHING, "receiving": ps.RECEIVING}
    pass_cols = C["passing"] + (ps.PASSING_PRESSURE if pressure else [])
    out = {}
    for name, df, cols in [("passing", ps.passers(pbp), pass_cols),
                           ("rushing", ps.rushers(pbp, model), C["rushing"]),
                           ("receiving", ps.receivers(pbp), C["receiving"])]:
        if week_of is not None:
            df["week"] = df["game_id"].map(week_of)
        if name == "passing":
            df["cmp_att"] = df["cmp"].astype(int).astype(str) + "/" + df["att"].astype(int).astype(str)
        df = df.reset_index(drop=True)
        qc, qm = ps.QUALIFY[name]
        pct = _player_percentiles(df, cols, qc, qm) if week_of is not None else {}
        med = {}
        if week_of is not None:
            q = (df[qc] >= qm).to_numpy()
            for k, _, _, d in cols:
                if d and k in df:
                    v = df[k].to_numpy(dtype=float).copy()
                    v[~q] = np.nan
                    med[k] = season_to_date_stats(v, df["week"].to_numpy())
        out[name] = {"df": df, "cols": cols, "pct": pct, "qc": qc, "qm": qm, "med": med}
    return out


def _variant(pbp, model, week_of, pressure):
    tg = ts.team_games(pbp)
    med = {k: season_to_date_stats(tg[k].to_numpy(dtype=float), tg["week"].to_numpy(), _pool(tg)) for k, _ in ts.all_metric_keys() if k in tg}
    return {"tg": tg, "tpct": _team_percentiles(tg), "med": med, "G": pf.game_profiles(pbp),
            "rows": {(r.game_id, r.team): i for i, r in enumerate(tg[["game_id", "team"]].itertuples())},
            "players": _player_tables(pbp, model, week_of, pressure)}


def _neutral(pbp):
    lo, hi = NEUTRAL
    return pbp[(pbp["vegas_wp"] >= lo) & (pbp["vegas_wp"] <= hi)]


# --- game JSON pieces --------------------------------------------------------
def _compare(V, idx, cat, week=None):
    tg, tpct = V["tg"], V["tpct"]
    rows = []
    for key, label, indent, fmt, direction in cat:
        cells = []
        for i in idx:
            v = None if i is None else tg.at[i, key]
            p = tpct[key][i] if (i is not None and direction and key in tpct) else None
            cells.append(_cell(v, p))
        row = {"label": label, "indent": indent, "fmt": fmt, "cells": cells}
        if direction and week is not None and key in V["med"]:
            row["med"], row["n"] = V["med"][key].get(week, (None, 0))
        rows.append(row)
    return rows


def _breakdown(V, i, week=None):
    tg, tpct = V["tg"], V["tpct"]
    rows = []
    for r, label, indent in ts.BREAKDOWN_ROWS:
        cells = []
        for c, _, fmt, direction in ts.BREAKDOWN_COLS:
            key = f"bd_{r}_{c}"
            v = None if i is None else tg.at[i, key]
            p = tpct[key][i] if (i is not None and direction and key in tpct) else None
            if c == "n" and (v is None or pd.isna(v)):
                v = 0
            c_ = _cell(v, p)
            if p is not None and week is not None and key in V["med"]:
                c_["m"], c_["n"] = V["med"][key].get(week, (None, 0))
            cells.append(c_)
        if cells[-1]["v"]:
            rows.append({"label": label, "indent": indent, "cells": cells})
    return {"columns": [{"label": l, "fmt": f} for _, l, f, _ in ts.BREAKDOWN_COLS], "rows": rows}


def _rows_for(t, sub, with_game=False):
    df, cols, pct = t["df"], t["cols"], t["pct"]
    rows = []
    for i, r in sub.iterrows():
        cells = [_cell(r[k], pct[k][i] if k in pct else None) if k in r else _cell(None) for k, _, _, _ in cols]
        row = {"pid": r["pid"], "name": r["name"], "team": r["team"], "q": bool(r[t["qc"]] >= t["qm"]), "cells": cells}
        if with_game:
            row["game"] = r["game_id"]
            row["week"] = int(r["week"])
        rows.append(row)
    return rows


def _game_variant(V, gid, teams, week):
    idx = [V["rows"].get((gid, t)) for t in teams]
    players = {}
    for name, t in V["players"].items():
        df = t["df"]
        sub = df[df["game_id"] == gid].copy()
        sort = {"passing": "att", "rushing": "rush", "receiving": "tgt"}[name]
        sub["_t"] = sub["team"].map({teams[0]: 0, teams[1]: 1})
        sub = sub.sort_values(["_t", sort], ascending=[True, False])
        cols = []
        for k, l, f, _ in t["cols"]:
            c_ = {"label": l, "fmt": f}
            if k in t["med"]:
                c_["med"], c_["n"] = t["med"][k].get(week, (None, 0))
            cols.append(c_)
        players[name] = {"columns": cols,
                         "qualify": f"{t['qc']} ≥ {t['qm']}", "rows": _rows_for(t, sub)}
    return {
        "team_sections": [
            {"id": "offensive", "title": "Offensive", "rows": _compare(V, idx, _keep(ts.OFFENSE), week),
             "note": "Explosive plays gain 12+ yards; success is EPA > 0. SCR is the rate a series earns a new first down. Pass rate over expected compares how often a team passed with how often teams pass in the same situations; it is not coloured, since neither is better."},
            {"id": "defensive", "title": "Defensive", "rows": _compare(V, idx, _keep(ts.DEFENSE), week),
             "note": "A havoc play is a tackle for loss, sack, interception, forced fumble or pass breakup, counted once per play. Points allowed per drive counts every opponent drive with a scrimmage play."},
            {"id": "field", "title": "Field Position & Penalties", "rows": _compare(V, idx, _keep(ts.FIELD), week),
             "note": "Starting field position is where each drive's first snap happened. Penalties count every flag against the team, special teams included."},
            {"id": "turnovers", "title": "Turnovers", "rows": _compare(V, idx, _keep(ts.TURNOVERS), week),
             "note": "Turnover EPA is the expected points swung by turnover plays, from each team's point of view."},
        ],
        "breakdowns": [_breakdown(V, i, week) for i in idx],
        "players": players,
        "fp": pf.game_fingerprint(V["G"], gid, teams),
    }


# --- season tables (team pages, previews) ------------------------------------
ALLOWED = [
    ("epa_play", "EPA/Play allowed", 0, "epa", -1),
    ("epa_db", "EPA/Dropback allowed", 1, "epa", -1),
    ("epa_rush", "EPA/Rush allowed", 1, "epa", -1),
    ("success", "Success Rate allowed", 0, "pct", -1),
    ("scr_all", "SCR allowed", 0, "pct", -1),
    ("ypp", "Yards/Play allowed", 0, "num1", -1),
    ("explosive", "Explosive Play Rate allowed", 0, "pct", -1),
    ("third_sr", "3rd Down Success Rate allowed", 0, "pct", -1),
    ("rz_td", "Red Zone TD Rate allowed", 0, "pct", -1),
]
PER_GAME = set(ts.COUNT_COLS) | {"to", "def_plays", "drives", "to_epa_off", "to_epa_def", "to_epa_st", "to_epa_net"}


# Player box score columns that make sense for a whole team: (section, player table, prefix, skipped columns)
TEAM_BOX = [("Passing", "passing", "p_", {"cmp_att", "rush", "rush_yds"}), ("Rushing", "rushing", "r_", set()),
            ("Receiving", "receiving", "c_", {"tgt_share", "air_share"})]
BOX_COUNTS = {"cmp", "att", "epa", "pass_yds", "td", "int", "sacks", "sack_yds", "rush", "rush_yds", "fum", "rye", "roye",
              "tgt", "rec", "rec_yds", "air", "yac", "yacoe"}


def _box_rows(pressure):
    """[(section, [(key, label, indent, fmt, direction)])] for the team box score sections."""
    C = CFG["cols"] or {"passing": ps.PASSING, "rushing": ps.RUSHING, "receiving": ps.RECEIVING}
    out = []
    for title, name, pre, skip in TEAM_BOX:
        cols = C[name] + (ps.PASSING_PRESSURE if name == "passing" and pressure else [])
        rows = [("cmp", "Comp", "int", 1), ("att", "Att", "int", 0)] if name == "passing" else []
        rows += [("epa_play", "EPA/dropback", f, d) if (name, k) == ("passing", "epa_play") else (k, l, f, d)
                 for k, l, f, d in cols if k not in skip]
        out.append((title, [(pre + k, l, 0, "num1" if f == "int" else f, d) for k, l, f, d in rows]))
    return out


def _team_box(sf, model, games):
    """The player passing, rushing and receiving tables with each team as one
    player: totals per game, rates over all plays. Passing EPA is dropbacks only.
    Plays with no player named in the source (some college ones) still count."""
    sf = sf[sf["posteam"].notna()]
    me = sf["posteam"]
    same = lambda col, ref: me.where(sf[col].notna() & (sf[col] == sf[ref]))
    P = ps.passers(sf.assign(passer_player_id=me, passer_id=me, rusher_id=np.nan, rusher_player_id=np.nan))
    ru, rc = "rusher_player_id", "receiver_player_id"
    R = ps.rushers(sf.assign(rusher_player_id=me, td_player_id=me,
                             fumbled_1_player_id=same("fumbled_1_player_id", ru), fumbled_2_player_id=same("fumbled_2_player_id", ru)), model)
    C = ps.receivers(sf.assign(receiver_player_id=me.where(sf[rc].notna() | (sf["complete_pass"] == 1)), td_player_id=me))
    out = []
    for pre, df in (("p_", P), ("r_", R), ("c_", C)):
        df = df.set_index("pid").drop(columns=["game_id", "team", "name"])
        for c in BOX_COUNTS & set(df.columns):
            df[c] = df[c] / games.reindex(df.index)
        out.append(df.add_prefix(pre))
    return pd.concat(out, axis=1)


def _season_team(pbp, model, teams=None):
    """(team stats, stats allowed), one row per team; `teams` limits who is ranked."""
    sf = ts.season_frame(pbp)
    st = ts.team_games(sf).set_index("team")
    al = ts.allowed(sf).reset_index().set_index("team")
    games = pbp.groupby("posteam")["game_id"].nunique()
    for c in PER_GAME:
        if c in st:
            st[c] = st[c] / games.reindex(st.index)
    st = st.join(_team_box(sf, model, games))
    if teams is not None:
        st, al = st[st.index.isin(teams)], al[al.index.isin(teams)]
    return st, al


def _window_frame(pbp, tg, n):
    """Play-by-play of every team's last n games. A game can be inside one
    team's window and not the other's, so each game is copied once per team
    whose window holds it, with the opponent renamed "x:ABBR" in that copy:
    the team's own offense and defense are counted, the opponent's aren't."""
    w = tg.sort_values(["week", "game_id"]).groupby("team").tail(n)[["game_id", "team"]].rename(columns={"team": "_me"})
    f = pbp.merge(w, on="game_id")
    me = f["_me"]
    f["game_id"] = f["game_id"] + "|" + me
    for c in ("posteam", "defteam", "penalty_team", "fumbled_1_team"):
        f[c] = f[c].where((f[c] == me) | f[c].isna(), "x:" + f[c].astype(str))
    return f.sort_values(["game_id", "play_id"]).reset_index(drop=True)


def _recent(base, pbp, tg, model, pressure, teams, layout):
    """Each team's last 5, 10 and 15 games: team stats, fingerprint, player totals."""
    teams = sorted(teams)
    out, players = {}, {}
    mine = tg[tg["team"].isin(teams)]
    for n in windows.active(mine.groupby("team").size().tolist()):
        W = _window_frame(pbp, mine, n)
        out[n], players[n] = {t: {"fp": {}} for t in teams}, {}
        for k, src in (("all", W), ("neutral", _neutral(W))):
            st, al = _season_team(src, model, teams)
            sec = _split_by_team(_team_season_sections(st, al, pressure))
            S_ = pf.season_profiles(src, teams)
            for t in teams:
                if t in sec and t in S_["off_score"].index:
                    out[n][t][k] = windows.pack_cells(sec[t])
                    out[n][t]["fp"][k] = windows.pack_fp(pf.season_fingerprint(S_, t))
        tables = _player_tables(ts.season_frame(W[W["posteam"].isin(teams)]), model, None, pressure)
        for name, top in (("passing", 5), ("rushing", 5), ("receiving", 8)):
            tb = tables[name]
            for t, d in tb["df"].groupby("team"):
                for _, r in d.nlargest(top, tb["qc"]).iterrows():
                    players[n].setdefault(t, {}).setdefault(r["pid"], {})[name] = {"v": [r.get(c) for c, _, _, _ in tb["cols"]]}
    windows.write(base, layout, out, players)


def _ranked(df, cat, per_game_label=True):
    rows = []
    for key, label, indent, fmt, direction in cat:
        if key not in df:
            continue
        s = df[key].astype(float)
        if key in PER_GAME:
            fmt = "num1" if fmt == "int" else fmt
            label = label + " / game" if per_game_label else label
        if direction:
            rank = (s * direction).rank(ascending=False, method="min")
            pct = ((len(s) - rank) / max(1, len(s) - 1) * 100).round()
        cells = {}
        for t in df.index:
            c = {"v": s[t]}
            if direction and not pd.isna(s[t]):
                c["rank"] = int(rank[t])
                c["p"] = int(pct[t])
            cells[t] = c
        rows.append({"key": key, "label": label, "indent": indent, "fmt": fmt, "cells": cells})
    return rows


def _team_season_sections(st, al, pressure):
    return [{"title": title, "rows": _ranked(st, rows)} for title, rows in _box_rows(pressure)] + [
        {"title": "Offense", "rows": _ranked(st, _keep(ts.OFFENSE))},
        {"title": "Defense", "rows": _ranked(al, ALLOWED) + _ranked(st, [r for r in _keep(ts.DEFENSE) if r[0] not in ("def_plays", "drives")])},
        {"title": "Field Position & Penalties", "rows": _ranked(st, _keep(ts.FIELD))},
        {"title": "Turnovers", "rows": _ranked(st, _keep(ts.TURNOVERS))},
    ]


def _split_by_team(sections):
    """Section rows hold a cell for every team; give each team its own copy."""
    teams = set()
    for s in sections:
        for r in s["rows"]:
            teams |= set(r["cells"])
    out = {}
    for t in teams:
        out[t] = [{"title": s["title"], "rows": [{k: v for k, v in r.items() if k != "cells"} | {"cell": r["cells"].get(t, {"v": None})}
                                                for r in s["rows"]]} for s in sections]
    return out


# --- players ------------------------------------------------------------------
LEADERS = {
    "passing": [("epa_play", "EPA/play", "epa"), ("cpoe", "CPOE", "signedpct1"), ("epa", "Total EPA", "signed1")],
    "rushing": [("roye", "Rush yards over expected", "signed1"), ("epa_rush", "EPA/rush", "epa"), ("rush_yds", "Rush yards", "int")],
    "receiving": [("epa", "Receiving EPA", "signed1"), ("epa_tgt", "EPA/target", "epa"), ("yacoe", "YAC over expected", "signed1")],
}
VOLUME = {"passing": ("att", "attempts"), "rushing": ("rush", "rushes"), "receiving": ("tgt", "targets")}


def _season_players(pbp, model, pressure):
    sf = ts.season_frame(pbp)
    return _player_tables(sf, model, None, pressure)


TOTALS = {"epa", "roye", "rush_yds", "yacoe"}  # counting stats: everyone is ranked, no minimum


def _leaders(season_tables, roster, teams=None):
    out = {}
    for name, stats in (CFG["leaders"] or LEADERS).items():
        df = season_tables[name]["df"]
        vcol, vlabel = VOLUME[name]
        need = max(1, 0.35 * df[vcol].max())
        if teams is not None:
            df = df[df["team"].isin(teams)]
        q, below = df[df[vcol] >= need], df[df[vcol] >= 0.1 * df[vcol].max()]
        lists = []
        for key, label, fmt in stats:
            rows = windows.leader_rows(df, key) if key in TOTALS else windows.leader_rows(q, key, below=below)
            lists.append({"label": label, "fmt": fmt, "min": "" if key in TOTALS else f"{int(np.ceil(need))} {vlabel}",
                          "rows": [{"pid": r["pid"], "name": roster.get(r["pid"], {}).get("name", r["name"]), "team": r["team"],
                                    "v": r[key], "n": r[vcol], **({"u": 1} if u else {})} for _, r, u in rows]})
        out[name] = lists
    return out


def _week_leaders(V, week, roster, n=3):
    out = []
    for name, key, label, fmt in [("passing", "epa", "Passing EPA", "signed1"), ("rushing", "epa", "Rushing EPA", "signed1"),
                                  ("receiving", "epa", "Receiving EPA", "signed1")]:
        t = V["players"][name]
        df = t["df"]
        top = df[(df["week"] == week) & (df[t["qc"]] >= t["qm"])].nlargest(n, key)
        out.append({"label": label, "fmt": fmt, "rows": [
            {"pid": r["pid"], "name": roster.get(r["pid"], {}).get("name", r["name"]), "team": r["team"], "game": r["game_id"], "v": r[key]}
            for _, r in top.iterrows()]})
    tg = V["tg"]
    wk = tg[tg["week"] == week]
    opp = wk.set_index(["game_id", "team"])["epa_play"]
    wk = wk.assign(allowed=[opp.get((g, o)) for g, o in zip(wk["game_id"], wk["opp"])])
    out.append({"label": "Offense EPA/play", "fmt": "epa", "rows": [
        {"team": r["team"], "name": f"vs {r['opp']}", "game": r["game_id"], "v": r["epa_play"]} for _, r in wk.nlargest(n, "epa_play").iterrows()]})
    out.append({"label": "Defense EPA/play allowed", "fmt": "epa", "rows": [
        {"team": r["team"], "name": f"vs {r['opp']}", "game": r["game_id"], "v": r["allowed"]} for _, r in wk.nsmallest(n, "allowed").iterrows()]})
    return out


# --- story, luck, notable ---------------------------------------------------------
def _players_for(V, gid, team, roster):
    """Main passer, rusher and receiver lines for the write-up."""
    out = {}
    nm = lambda r: roster.get(r["pid"], {}).get("name") or r["name"]
    P = V["players"]
    pc = lambda name, k, r: (P[name]["pct"].get(k) or {r.name: None})[r.name]
    df = P["passing"]["df"]
    sub = df[(df["game_id"] == gid) & (df["team"] == team)]
    if len(sub):
        r = sub.loc[sub["att"].idxmax()]
        out["qb"] = {"name": nm(r), "att": int(r["att"]), "cmp_att": r["cmp_att"], "yds": int(r["pass_yds"]), "td": int(r["td"]),
                     "int": int(r["int"]), "epa_play": float(r["epa_play"]), "cpoe": None if pd.isna(r["cpoe"]) else float(r["cpoe"]),
                     "sacks": int(r.get("sacks") or 0), "p_epa": pc("passing", "epa_play", r), "p_cpoe": pc("passing", "cpoe", r)}
    df = P["rushing"]["df"]
    sub = df[(df["game_id"] == gid) & (df["team"] == team)]
    if len(sub):
        r = sub.loc[sub["rush"].idxmax()]
        if not out.get("qb") or nm(r) != out["qb"]["name"]:
            out["rb"] = {"name": nm(r), "rush": int(r["rush"]), "yds": int(r["rush_yds"]), "roye": None if pd.isna(r["roye"]) else float(r["roye"]),
                         "p_yds": pc("rushing", "rush_yds", r), "p_roye": pc("rushing", "roye", r)}
    df = P["receiving"]["df"]
    sub = df[(df["game_id"] == gid) & (df["team"] == team)]
    if len(sub):
        r = sub.loc[sub["epa"].idxmax()]
        out["wr"] = {"name": nm(r), "rec": int(r["rec"]), "yds": int(r["rec_yds"]), "tgt": int(r["tgt"]), "epa": float(r["epa"]),
                     "p_yds": pc("receiving", "rec_yds", r), "p_epa": pc("receiving", "epa", r)}
    return out


def _story(V, gid, teams, score, names, roster, week):
    tg, tpct, G = V["tg"], V["tpct"], V["G"]
    F = {}
    for k, t in enumerate(teams):
        i = V["rows"].get((gid, t))
        j = G["key"].get((gid, t))
        if i is None or j is None:
            return None
        F[t] = {"name": (CFG.get("the") or {}).get(t, "the " + names[t]), "nick": names[t], "pts": int(score[k]), "tg": tg.loc[i].to_dict(),
                "tp": {k_: x[i] for k_, x in tpct.items()}, "ppd_p": tpct["ppd"][i] if "ppd" in tpct else None,
                "off": G["off"].loc[j].to_dict(), "off_p": G["score"].loc[j].to_dict(),
                "havoc_p": tpct["havoc"][i] if "havoc" in tpct else None,
                "pre_off": pf.pregame(G, t, week, "off"), "pre_def": pf.pregame(G, t, week, "def"),
                **_players_for(V, gid, t, roster)}
    a, h = teams
    order = [a, h] if score[0] >= score[1] else [h, a]
    opp = {a: h, h: a}
    if F[a]["name"] == F[h]["name"]:  # college: two teams with one nickname
        for t in teams:
            F[t]["name"] = names[t]
    used, said = set(), set()  # quotes and phrasings already used in this game

    def item(write, t, side):
        x = write(F[t], F[opp[t]], Voice(gid + t + side, said))
        if x:
            x["quote"] = narrative.quote_for(x.pop("keys"), side, gid + t + side, used)
            used.add(x["quote"])
        return x

    return {"key": narrative.key_story(F, teams, score, Voice(gid + "k", said)),
            "offense": [x for x in (item(narrative.offense_paragraph, t, "o") for t in order) if x],
            "defense": [x for x in (item(narrative.defense_paragraph, t, "d") for t in order) if x]}


def _luck(V, gid, teams, score, model, nonoff):
    tg = V["tg"]
    idx = [V["rows"].get((gid, t)) for t in teams]
    if None in idx:
        return None
    sub = tg.loc[idx]
    exp = luck.expected(model, sub) + nonoff
    out = {"expected": [round(float(x), 1) for x in exp], "teams": []}
    margin = exp[0] - exp[1]
    out["win_prob"] = [round(luck.win_prob(margin, model["sd"]), 3), round(luck.win_prob(-margin, model["sd"]), 3)]
    for k, (i, t) in enumerate(zip(idx, teams)):
        r = tg.loc[i]
        opp = tg.loc[idx[1 - k]]
        out["teams"].append({
            "fum": int(r["fum"]), "fum_lost": int(r["fum_lost"]),
            "nonoff": max(0, int(score[k] - r["off_pts"])),
            "opp_fg_miss": int(opp["fg_miss"]), "opp_xp_miss": int(opp["xp_miss"]),
            "to_epa_net": float(r["to_epa_net"]),
        })
    return out


TEAM_NOTABLE = [("epa_play", "EPA per play", "epa", 1, "offense"), ("success", "success rate", "pct", 1, "offense"),
                ("ypp", "yards per play", "num1", 1, "offense"), ("explosive", "explosive play rate", "pct", 1, "offense"),
                ("third_sr", "third-down success rate", "pct", 1, "offense"),
                ("havoc", "havoc plays", "int", 1, "defense"), ("sacks", "sacks", "int", 1, "defense"),
                ("ppd", "points allowed per drive", "num2", -1, "defense")]
PLAYER_NOTABLE = [("passing", "epa", "passing EPA", "signed1"), ("passing", "pass_yds", "passing yards", "int"),
                  ("passing", "cpoe", "CPOE", "signedpct1"), ("rushing", "epa", "rushing EPA", "signed1"),
                  ("rushing", "rush_yds", "rushing yards", "int"), ("rushing", "roye", "rush yards over expected", "signed1"),
                  ("receiving", "epa", "receiving EPA", "signed1"), ("receiving", "rec_yds", "receiving yards", "int"),
                  ("receiving", "yacoe", "YAC over expected", "signed1")]


def _place(n):
    return "the best" if n == 1 else f"the {narrative.ordinal(n)}-best"


def _notable(V, roster):
    out = {}
    tg = V["tg"]
    weeks = tg["week"].to_numpy()
    for key, label, fmt, d, unit in TEAM_NOTABLE:
        vals = tg[key].to_numpy(dtype=float)
        best, n = season_to_date_rank(vals, weeks, d > 0)
        worst, _ = season_to_date_rank(vals, weeks, d < 0)
        for i, r in tg.iterrows():
            if n[i] < 20:
                continue
            if best[i] == 1:
                out.setdefault(r["game_id"], []).append({"pri": 2, "team": r["team"], "v": r[key], "fmt": fmt, "good": True,
                    "text": f"Best {label} by any {unit} this season" + (f" (through Week {int(r['week'])})" if r["week"] < weeks.max() else "")})
            elif worst[i] == 1 and key in ("epa_play", "success", "ppd"):
                out.setdefault(r["game_id"], []).append({"pri": 3, "team": r["team"], "v": r[key], "fmt": fmt, "good": False,
                    "text": f"Worst {label} by any {unit} this season" + (f" (through Week {int(r['week'])})" if r["week"] < weeks.max() else "")})
    for name, key, label, fmt in (CFG["player_notable"] or PLAYER_NOTABLE):
        t = V["players"][name]
        df = t["df"]
        vals = df[key].to_numpy(dtype=float).copy()
        vals[(df[t["qc"]] < t["qm"]).to_numpy()] = np.nan
        rk, n = season_to_date_rank(vals, df["week"].to_numpy(), True)
        for i, r in df.iterrows():
            if rk[i] is not None and rk[i] <= 3 and n[i] >= 30:
                who = roster.get(r["pid"], {}).get("name") or r["name"]
                out.setdefault(r["game_id"], []).append({"pri": rk[i] - 1, "team": r["team"], "pid": r["pid"], "v": r[key], "fmt": fmt, "good": True,
                    "text": f"{who}: {_place(rk[i])} single-game {label} this season"})
    for gid in out:
        out[gid] = sorted(out[gid], key=lambda x: x["pri"])[:6]
        for x in out[gid]:
            x.pop("pri")
    return out


# --- build ----------------------------------------------------------------------
def build(season, out_dir, cache_dir, refresh=False):
    sched = fetch.schedule(cache_dir, refresh)
    sched = sched[sched["season"] == season].copy()
    pbp = fetch.pbp(season, cache_dir, refresh)
    base = os.path.join(out_dir, "nfl", str(season))
    for sub in ("games", "players"):
        shutil.rmtree(os.path.join(base, sub), ignore_errors=True)

    played, wl, have_teams, bundled = set(), {}, False, False
    if pbp is not None and len(pbp):
        pbp = pbp[pbp["season_type"].isin(["REG", "POST"])]
        played = set(pbp["game_id"].unique())
        wl, bundled = _build_stats(season, pbp, sched, base, cache_dir, refresh)
        have_teams = True

    preds, fit = {}, None
    if have_teams:
        prev = fetch.schedule(cache_dir)
        from . import avail as av_
        pp = fetch.pbp(season - 1, cache_dir)
        sc = sched[sched["game_type"].isin(["REG", "POST"])] if "game_type" in sched else sched
        avail = av_.football_avail(pbp, sc, PRED["nfl"]["half"], prev_pbp=pp, snaps=fetch.snaps(season, cache_dir, refresh),
                                   inj=fetch.injuries(season, cache_dir, refresh), names=fetch.players(cache_dir)["display_name"].to_dict())
        preds, rec, fit = football_predictions(sched, "nfl", season, cache_dir, prev=prev[prev["season"] == season - 1], avail=avail)
        predict.attach(os.path.join(base, "previews.json"), preds, rec, write_json)
        if sched["home_score"].isna().any():  # previews still to come: how each team plays, and the weather
            _, fmodel, _ = _models(season, cache_dir, pbp, False)
            sc = scheme.build(season, pbp, sched, fmodel, {t: v["name"] for t, v in teams_json().items()}, cache_dir, refresh)
            if sc:
                write_json(os.path.join(base, "scheme.json"), sc)
            predict.attach_env(os.path.join(base, "previews.json"), weather.build(sched), write_json)
    weeks = {}
    for _, g in sched.sort_values(["week", "gameday", "gametime"]).iterrows():
        w = int(g["week"])
        final = not pd.isna(g["home_score"])
        weeks.setdefault(w, []).append({
            "id": g["game_id"],
            "date": g["gameday"], "time": None if pd.isna(g["gametime"]) else g["gametime"],
            "away": g["away_team"], "home": g["home_team"],
            "away_score": None if not final else int(g["away_score"]),
            "home_score": None if not final else int(g["home_score"]),
            "ot": bool(g.get("overtime") == 1),
            "status": "final" if final else "scheduled",
            "stats": g["game_id"] in played,
            "preview": (not final) and have_teams,
            "spread": None if pd.isna(g["spread_line"]) else float(g["spread_line"]),
            "total": None if pd.isna(g["total_line"]) else float(g["total_line"]),
            "venue": None if pd.isna(g.get("stadium")) else g["stadium"],
            **_proj(preds.get(g["game_id"])),
        })
    idx = {
        "sport": "nfl", "season": season,
        "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "current_week": _current_week(weeks),
        "teams": teams_json(),
        "has_teams": have_teams,
        "bundled": bundled,
        "weeks": [{"week": w, "label": WEEK_LABELS.get(w, f"Week {w}"), "games": weeks[w], "leaders": wl.get(w)}
                  for w in sorted(weeks)],
    }
    if fit:
        _top_games(idx, base, sched, fit)
    write_json(os.path.join(base, "index.json"), idx)
    print(f"nfl {season}: {sum(len(v) for v in weeks.values())} games, {len(played)} with stats")


def _top_games(idx, base, sched, fit):
    """The best games and biggest playoff games of each week (pipeline/top_games.py)."""
    every = {g["id"]: g for w in idx["weeks"] for g in w["games"]}
    reg = sched[sched["game_type"] == "REG"]
    race = races.NFLRace([{"id": r.game_id, "period": int(r.week), "home": r.home_team, "away": r.away_team, "neutral": r.location == "Neutral",
                           "hs": every[r.game_id]["home_score"], "as_": every[r.game_id]["away_score"]} for r in reg.itertuples()],
                         sorted(teams_json()), fit.sd)
    names = {t: v["name"] for t, v in teams_json().items()}
    post = {}
    for r in sched[sched["game_type"].isin(ROUNDS)].itertuples():
        g = every[r.game_id]
        n, prize = ROUNDS[r.game_type]
        after = f"The winner {prize}"
        if g["status"] == "final":
            won, lost = (r.home_team, r.away_team) if g["home_score"] > g["away_score"] else (r.away_team, r.home_team)
            after = f"{names[won]} {PAST[r.game_type]}, {names[lost]} out" if r.game_type != "SB" else f"{names[won]} won the Super Bowl"
        post[r.game_id] = (n, f"The winner {prize}", after)
    guide = top_games.annotate(idx, base, fit, race, post, words={"bye": "No. 1 seed"}, quality=top_games.epa_quality(base))
    write_json(os.path.join(base, "rooting.json"), guide)


ROUNDS = {"WC": (1, "goes to the divisional round"), "DIV": (2, "goes to the conference championship"),
          "CON": (3, "goes to the Super Bowl"), "SB": (4, "takes the title")}
PAST = {"WC": "on to the divisional round", "DIV": "on to the conference championship", "CON": "on to the Super Bowl"}


# --- score predictions (pipeline/predict.py) ------------------------------------
# half: half-life in weeks for recent form (tuned on past seasons: a mild edge)
PRED = {"nfl": {"lam": 8, "fade": 0.6, "sd": 12.0, "half": 16}, "cfb": {"lam": 2, "fade": 0.7, "sd": 14.0, "half": 8}}


def _pred_frame(s):
    neutral = s["neutral"].astype(bool) if "neutral" in s else s["location"].eq("Neutral")
    return pd.DataFrame({"gid": s["game_id"].to_numpy(), "period": s["week"].astype(int), "home": s["home_team"], "away": s["away_team"],
                         "hs": s["home_score"].astype(float), "as_": s["away_score"].astype(float), "neutral": neutral.to_numpy()})


def football_predictions(sched, sport, season, cache_dir, prev=None, group=None, rank_pool=None, avail=None):
    """Projected scores for every unplayed game. The prior is last season's
    ratings, faded: from `prev` (last season's schedule) or from the ratings
    saved by last season's build."""
    cfg = PRED[sport]
    fin = sched[sched["home_score"].notna()]
    played = _pred_frame(fin)
    prior = None
    saved = os.path.join(cache_dir, sport, f"pred_ratings_{season - 1}.json")
    if prev is not None and len(prev.dropna(subset=["home_score"])):
        prior = predict.Model(_pred_frame(prev.dropna(subset=["home_score"])), cfg["lam"], group).as_prior(cfg["fade"])
    elif os.path.exists(saved):
        with open(saved) as fh:
            full = json.load(fh)
        prior = {"mu": full["mu"], "home": full["home"], "teams": {t: (cfg["fade"] * o, cfg["fade"] * d) for t, (o, d) in full["teams"].items()}}
    up = sched[sched["home_score"].isna()]
    upf = _pred_frame(up).assign(id=up["game_id"].to_numpy())
    feats = ()
    if avail:
        feat, upc = avail
        feats = ("qb", "off", "dfn") if any(v["off"] or v["dfn"] for v in feat.values()) else ("qb",)
        for f in feats:
            played[f"f_{f}_h"] = [feat.get((g, t), {}).get(f, 0.0) for g, t in zip(played["gid"], played["home"])]
            played[f"f_{f}_a"] = [feat.get((g, t), {}).get(f, 0.0) for g, t in zip(played["gid"], played["away"])]
            upf[f"f_{f}_h"] = [upc.get((g, t), ({}, []))[0].get(f, 0.0) for g, t in zip(upf["gid"], upf["home"])]
            upf[f"f_{f}_a"] = [upc.get((g, t), ({}, []))[0].get(f, 0.0) for g, t in zip(upf["gid"], upf["away"])]
    preds, rec = predict.build(played, upf, cfg["lam"], cfg["sd"], group=group, rank_pool=rank_pool, prior=prior,
                               half=cfg["half"], features=feats)
    if avail:
        coef = (rec.get("avail") or {}).get("coef", {})
        for r in upf.itertuples():
            p = preds.get(r.id)
            if not p:
                continue
            out = []
            for t in (r.home, r.away):
                for w in upc.get((r.gid, t), ({}, []))[1]:
                    k = coef.get("qb" if w["pos"] == "QB" else w.get("side", "off"), 0.0)
                    pts = round(w["value"] * k, 1)
                    if abs(pts) >= 0.3:
                        out.append({**w, "team": t, "pts": pts})
            p["out"] = sorted(out, key=lambda x: -abs(x["pts"]))
    if len(played):
        full = predict.Model(played, cfg["lam"], group, prior).as_prior(1.0)
        os.makedirs(os.path.dirname(saved), exist_ok=True)
        with open(os.path.join(cache_dir, sport, f"pred_ratings_{season}.json"), "w") as fh:
            json.dump({"mu": full["mu"], "home": full["home"], "teams": {t: list(v) for t, v in full["teams"].items()}}, fh)
    return preds, rec, top_games.Fit(played, prior, cfg["lam"], cfg["half"], group, rank_pool, rec["sd"])


def _proj(p):
    return {"proj": {"a": p["a"], "h": p["h"], "wp_h": p["wp_h"]}} if p else {}


def _current_week(weeks):
    """Latest week with a final score; move on to the next week from the day
    before its first game."""
    if not weeks:
        return None
    ws = sorted(weeks)
    done = [w for w in ws if any(g["status"] == "final" for g in weeks[w])]
    if not done:
        return ws[0]
    cur = done[-1]
    nxt = [w for w in ws if w > cur]
    if all(g["status"] == "final" for g in weeks[cur]) and nxt:
        first = min(g["date"] for g in weeks[nxt[0]])
        if (pd.Timestamp(first) - pd.Timestamp.now().normalize()).days <= 1:
            return nxt[0]
    return cur


def _record(sched, team):
    g = sched[((sched["home_team"] == team) | (sched["away_team"] == team)) & sched["home_score"].notna() & (sched["game_type"] == "REG")]
    us = np.where(g["home_team"] == team, g["home_score"], g["away_score"])
    them = np.where(g["home_team"] == team, g["away_score"], g["home_score"])
    w, l, t = int((us > them).sum()), int((us < them).sum()), int((us == them).sum())
    return f"{w}-{l}" + (f"-{t}" if t else "")


def _epa_ranks(pbp, teams=None):
    """Net, offense and defense EPA/play (as on the Teams page), each with its league
    rank, for the top of every game; `teams` limits who is ranked."""
    p = ts.scrimmage(pbp)

    def table(x):
        off, dfn = (x.groupby(c)["epa"].mean() for c in ("posteam", "defteam"))
        if teams is not None:
            off, dfn = off[off.index.isin(teams)], dfn[dfn.index.isin(teams)]
        return rank_table((off - dfn, True), (off, True), (dfn, False))
    return ranks_by_day(pbp["game_date"].unique(), lambda d: table(p[p["game_date"] < d]), table(p))


def _build_stats(season, pbp, sched, base, cache_dir, refresh, X=None):
    """X: settings from another football sport (college) -- sport id, week
    labels, models, roster, team names, the teams that get team pages and a
    function grouping teams into player files."""
    if X is None:
        part = fetch.participation(season, cache_dir, refresh)
        pressure = part is not None
        if pressure:
            pbp = pbp.merge(part, on=["game_id", "play_id"], how="left")
        model, fmodel, lmodel = _models(season, cache_dir, pbp, refresh)
        roster = fetch.players(cache_dir, refresh)
        roster = {pid: {"name": r["display_name"], "pos": None if pd.isna(r["position"]) else r["position"]} for pid, r in roster.iterrows()}
        from .teams import TEAMS
        ts_names = {k: v[1] for k, v in TEAMS.items()}
        X = {"sport": "nfl", "label": lambda w: WEEK_LABELS.get(w, f"Week {w}"), "the": None, "teams": None, "shard": None}
    else:
        pressure = False
        model, fmodel, lmodel = X["models"]
        roster, ts_names = X["roster"], X["names"]
    label = X["label"]
    week_of = pbp.groupby("game_id")["week"].first()

    variants = {"all": _variant(pbp, model, week_of, pressure)}
    variants["neutral"] = _variant(_neutral(pbp), model, week_of, pressure)
    sched_by_id = sched.set_index("game_id")

    # games
    names = {t: ts_names[t] for t in ts_names}
    tgA = variants["all"]["tg"]
    score_of = {}
    for _, g in sched.iterrows():
        if not pd.isna(g["home_score"]):
            score_of[(g["game_id"], g["away_team"])] = g["away_score"]
            score_of[(g["game_id"], g["home_team"])] = g["home_score"]
    scored = tgA.apply(lambda r: score_of.get((r["game_id"], r["team"]), np.nan), axis=1)
    nonoff = float((scored - tgA["off_pts"]).mean())
    notable = _notable(variants["all"], roster)
    # Games are stored one file per week to keep the file count small.
    bundled = True
    by_week = {}
    # season fingerprints through each week, for the game pages' "season" view
    fp_src = {"all": pbp, "neutral": _neutral(pbp)}
    fp_week = {}

    def fp_through(k, wk, team):
        if (k, wk) not in fp_week:
            src = fp_src[k]
            fp_week[(k, wk)] = pf.season_profiles(src[src["week"] <= wk], X["teams"])
        S_ = fp_week[(k, wk)]
        return pf.season_fingerprint(S_, team) if team in S_["off_score"].index else None
    for gid in sorted(pbp["game_id"].unique()):
        s = sched_by_id.loc[gid] if gid in sched_by_id.index else None
        gp = pbp[pbp["game_id"] == gid]
        away, home = gp["away_team"].iloc[0], gp["home_team"].iloc[0]
        teams = [away, home]
        if s is not None and not pd.isna(s["home_score"]):
            score = [int(s["away_score"]), int(s["home_score"])]
        else:
            last = gp.dropna(subset=["total_home_score"]).iloc[-1]
            score = [int(last["total_away_score"]), int(last["total_home_score"])]
        wk = int(week_of[gid])
        game = {
            "id": gid, "sport": X["sport"], "season": season, "week": wk,
            "week_label": label(wk),
            "date": gp["game_date"].iloc[0], "teams": teams, "score": score,
            "venue": None if s is None or pd.isna(s.get("stadium")) else s["stadium"],
            "ot": bool(gp["qtr"].max() >= 5),
            "wp": plays.wp_series(gp),
            "top": plays.top_plays(gp),
            "fourth": fourth.decisions(gp, fmodel) if fmodel else [],
            "variants": {k: _game_variant(V, gid, teams, wk) for k, V in variants.items()},
            "story": _story(variants["all"], gid, teams, score, names, roster, wk),
            "luck": _luck(variants["all"], gid, teams, score, lmodel, nonoff),
            "notable": notable.get(gid, []),
        }
        for k, gv in game["variants"].items():
            gv["fp_season"] = {t: fp_through(k, wk, t) for t in teams}
        if bundled:
            by_week.setdefault(wk, {})[gid] = game
        else:
            write_json(os.path.join(base, "games", f"{gid}.json"), game)
    for w, gs in by_week.items():
        write_json(os.path.join(base, "games", f"week_{int(w):02d}.json"), gs)
    if fmodel:
        write_json(os.path.join(base, "fourth_model.json"), fmodel)

    # teams
    tg = variants["all"]["tg"]
    write_json(os.path.join(base, "epa.json"), _epa_ranks(pbp, X["teams"]))
    opp_epa = tg.set_index(["game_id", "team"])["epa_play"]
    team_sections, SP = {}, {}
    for k, src in [("all", pbp), ("neutral", _neutral(pbp))]:
        st, al = _season_team(src, model, X["teams"])
        team_sections[k] = _split_by_team(_team_season_sections(st, al, pressure))
        SP[k] = pf.season_profiles(src, X["teams"])
        if X["teams"] is not None:  # rank thresholds are on a 32-team scale
            SP[k]["scale"], SP[k]["n"] = SP[k]["n"], 32
    MT = analysis.matchup_table(SP["all"])
    the = X["the"] or {t: "the " + n for t, n in names.items()}
    teams_out = {}
    for team in sorted(t for t in tg["team"].unique() if X["teams"] is None or t in X["teams"]):
        mine = tg[tg["team"] == team].sort_values("week")
        games = []
        for _, r in mine.iterrows():
            s = sched_by_id.loc[r["game_id"]]
            home = s["home_team"] == team
            us, them = (s["home_score"], s["away_score"]) if home else (s["away_score"], s["home_score"])
            games.append({"game": r["game_id"], "week": int(r["week"]), "opp": r["opp"], "home": bool(home),
                          "us": None if pd.isna(us) else int(us), "them": None if pd.isna(them) else int(them),
                          "off": r["epa_play"], "def": opp_epa.get((r["game_id"], r["opp"]))})
        teams_out[team] = {"record": _record(sched, team), "games": games,
                           "fp": {k: pf.season_fingerprint(S_, team) for k, S_ in SP.items()},
                           "report": analysis.scouting(SP["all"], MT, team, the[team], names),
                           "sections": {k: v.get(team, []) for k, v in team_sections.items()}}
    # previews for games not yet played: each team's strengths and weaknesses
    # in this matchup
    pv = {}
    for _, g in sched[sched["home_score"].isna()].iterrows():
        a_, h_ = g["away_team"], g["home_team"]
        if a_ in SP["all"]["off"].index and h_ in SP["all"]["off"].index:
            nm, said = the, set()
            if the[a_] == the[h_]:  # college: two teams with one nickname
                nm = names
            pv[g["game_id"]] = {a_: analysis.preview(SP["all"], a_, h_, nm, said), h_: analysis.preview(SP["all"], h_, a_, nm, said)}
    write_json(os.path.join(base, "previews.json"), pv)
    write_json(os.path.join(base, "teams.json"), {"through": label(int(tg["week"].max())),
                                                  "teams": teams_out})
    one = next(iter(teams_out.values()))["sections"]
    _recent(base, pbp, tg, model, pressure, list(teams_out), {k: windows.pack_layout(v) for k, v in one.items()})

    # players: index, per-team game logs with season totals, leaders
    season_tables = _season_players(pbp, model, pressure)
    V = variants["all"]
    index, logs = {}, {}
    for name, t in V["players"].items():
        df = t["df"].sort_values("week")
        for pid, sub in df.groupby("pid", sort=False):
            info = index.setdefault(pid, {"name": roster.get(pid, {}).get("name") or sub["name"].iloc[0],
                                          "pos": roster.get(pid, {}).get("pos"), "teams": []})
            for tm in sub["team"]:
                if tm not in info["teams"]:
                    info["teams"].append(tm)
            rows = _rows_for(t, sub, with_game=True)
            for r in rows:
                logs.setdefault(r["team"], {}).setdefault(pid, {}).setdefault(name, {"games": []})["games"].append(
                    {"game": r["game"], "week": r["week"], "opp": None, "cells": r["cells"]})
    opp_of = tg.set_index(["game_id", "team"])["opp"]
    by_pid = {name: dict(list(t["df"].sort_values("week").groupby("pid"))) for name, t in V["players"].items()}
    whole = V["players"]["receiving"]["df"].groupby("team")[["tgt", "air"]].sum()  # each team's season targets and air yards
    for t in season_tables.values():  # list a traded player under the team they play for now
        t["df"]["team"] = [index[p]["teams"][-1] if p in index else tm for p, tm in zip(t["df"]["pid"], t["df"]["team"])]
    for team, players in logs.items():
        for pid, tables in players.items():
            for name, tbl in tables.items():
                for g in tbl["games"]:
                    g["opp"] = opp_of.get((g["game"], team))
                st = season_tables[name]
                srow = st["df"][st["df"]["pid"] == pid]
                if len(srow):
                    r = srow.iloc[0]
                    tbl["season"] = [{"v": r[k]} if k in r else {"v": None} for k, _, _, _ in st["cols"]]
                    mine = by_pid[name][pid]
                    line = lambda d: [{"v": v} for v in ps.combine(d, st["cols"])]
                    if mine["team"].nunique() > 1:  # "season" is with one team, "total" covers all of them
                        here = mine[mine["team"] == team]
                        tbl["total"], tbl["season"] = tbl["season"], line(here)
                        for j, (k, _, _, _) in enumerate(st["cols"]):
                            if k in ("tgt_share", "air_share"):  # of each team's passes: this team's season, and all games played
                                tbl["total"][j] = line(mine)[j]
                                n = k[:3]
                                tbl["season"][j] = {"v": float(here[n].sum() / whole.at[team, n]) if whole.at[team, n] > 0 else None}
                    if mine["team"].iloc[-1] == team:
                        tbl["recent"] = {str(n): line(mine.tail(n)) for n in windows.active([len(mine)])}
        if X["shard"] is None:
            write_json(os.path.join(base, "players", f"{team}.json"), players)
    shards = {}
    if X["shard"] is not None:  # many teams: one player file per group of teams
        groups = {}
        for team, players in logs.items():
            sh = X["shard"](team)
            if sh:
                shards[team] = sh
                groups.setdefault(sh, {})[team] = players
        for sh, g in groups.items():
            write_json(os.path.join(base, "players", f"{sh}.json"), g)
    write_json(os.path.join(base, "players.json"), {
        "shards": shards or None,
        "columns": {n: [{"label": l, "fmt": f} for _, l, f, _ in t["cols"]] for n, t in V["players"].items()},
        "players": index,
        "leaders": _leaders(season_tables, {p: {"name": i["name"]} for p, i in index.items()}, X["teams"]),
    })

    names = {p: {"name": i["name"]} for p, i in index.items()}
    return {int(w): _week_leaders(V, int(w), names) for w in sorted(tg["week"].unique())}, bundled
