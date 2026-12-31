"""NHL: scores, expected goals, on-ice shot share, skater and goalie box scores,
win probability, luck, stories, scouting and predictions, from the NHL's
play-by-play and box scores (sportsdataverse's fastRhockey data)."""
import json
import math
import os
import shutil
import time
import urllib.request
from datetime import datetime, timezone

import numpy as np
import pandas as pd

import predict
import races
import top_games
import windows
from common import nhl_standings, recent_form, season_to_date_percentiles, season_to_date_rank, season_to_date_stats, write_json
from prose import Voice, count, stat
from ..nba.story import ordinal
from . import data as D, flow, scout, stats as st, story
from .teams import TEAMS

SPORT = {"id": "nhl", "name": "NHL"}
BASE = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download"
FILES = {"pbp": "nhl_pbp_full/play_by_play_{s}.parquet", "schedule": "nhl_schedules/nhl_schedule_{s}.parquet",
         "player_box": "nhl_player_boxscores/player_box_{s}.parquet", "team_box": "nhl_team_boxscores/team_box_{s}.parquet",
         "rosters": "nhl_rosters/rosters_{s}.parquet"}


def _load(kind, season, cache_dir, refresh, current, required=True):
    path = os.path.join(cache_dir, "nhl", f"{kind}_{season}.parquet")
    stale = not os.path.exists(path) or refresh or (current and time.time() - os.path.getmtime(path) > 6 * 3600)
    if stale:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        url = f"{BASE}/{FILES[kind].format(s=season)}"
        print("downloading", url)
        try:
            urllib.request.urlretrieve(url, path + ".part")
            os.replace(path + ".part", path)
        except Exception as e:
            if not os.path.exists(path):
                if required:
                    raise
                return None
            print("  using cached copy:", e)
    return pd.read_parquet(path)


def _sg(v, d=1):
    """Signed number without a negative zero: +2.4, −0.8, 0.0."""
    r = round(float(v), d)
    return f"{0:.{d}f}" if r == 0 else f"{'+' if r > 0 else '−'}{abs(r):.{d}f}"


def _cell(v, p=None):
    return {"v": v, "p": p} if p is not None else {"v": v}


def _num(x):
    try:
        f = float(x)
        return None if math.isnan(f) else f
    except (TypeError, ValueError):
        return None


def _xg_model(season, cache_dir, p_now, refresh):
    """Fit on the previous season when it's available (cached), else this one."""
    path = os.path.join(cache_dir, "nhl", f"xg_model_{season}.json")
    if os.path.exists(path) and not refresh:
        with open(path) as f:
            return pd.Series(json.load(f))
    prev = _load("pbp", season - 1, cache_dir, False, False, required=False)
    src = D.prep(prev) if prev is not None else p_now
    coef = D.fit_xg(src)
    if prev is not None:  # a model from a finished season never changes
        with open(path, "w") as f:
            json.dump(coef.to_dict(), f)
    return coef


EXTRA_KEYS = {k: d for k, _, d in scout.FP_OFF + scout.FP_DEF}


def build(season, out_dir, cache_dir, refresh=False):
    current = season >= 2027 or datetime.now().year <= season
    sched = _load("schedule", season, cache_dir, refresh, current)
    pbp = _load("pbp", season, cache_dir, refresh, current)
    pb = _load("player_box", season, cache_dir, refresh, current)
    tb = _load("team_box", season, cache_dir, refresh, current)
    ro = _load("rosters", season, cache_dir, refresh, current, required=False)
    base = os.path.join(out_dir, "nhl", str(season))
    for sub in ("games", "players"):
        shutil.rmtree(os.path.join(base, sub), ignore_errors=True)

    names = {}
    if ro is not None:
        names = dict(zip(ro["player_id"].astype("int64").astype(str), ro["full_name"]))
        pos_of = dict(zip(ro["player_id"].astype("int64").astype(str), ro["position_code"]))
    else:
        pos_of = {}
    sched = sched[sched["game_type"].isin(["R", "P"])].copy()
    sched["gid"] = sched["game_id"].astype("int64").astype(str)
    sched["et"] = pd.to_datetime(sched["game_time"], utc=True).dt.tz_convert("America/New_York")
    sched = sched.sort_values("et")
    first = sched["et"].min().normalize()
    monday0 = first - pd.Timedelta(days=first.weekday())
    sched["week"] = ((sched["et"].dt.normalize() - monday0).dt.days // 7 + 1).astype(int)
    sched["day"] = ((sched["et"].dt.normalize() - first).dt.days + 1).astype(int)
    week_of, day_of = dict(zip(sched["gid"], sched["week"])), dict(zip(sched["gid"], sched["day"]))
    playoff = dict(zip(sched["gid"], sched["game_type"] == "P"))
    day_label = {int(d): _day_label(e, pl) for d, e, pl in zip(sched["day"], sched["et"], sched["game_type"] == "P")}
    gid_of = {g: f"{season}_{w:02d}_{g}" for g, w in week_of.items()}
    T = {a: {"city": c, "name": n, "color": col, "alt": alt} for a, (c, n, col, alt) in TEAMS.items()}
    teams_ok = set(TEAMS)

    p = D.prep(pbp)
    p = p[p["gid"].isin(week_of)]
    coef = _xg_model(season, cache_dir, p, refresh)
    p = D.apply_xg(p, coef).reset_index(drop=True)
    state = D.team_state_time(p)
    tg = st.team_games(p, tb, state)
    tg = tg[tg["team"].isin(teams_ok) & tg["opp"].isin(teams_ok)]
    finals = sched[sched["game_state"].isin(["OFF", "FINAL"])]
    tg = tg[tg["gid"].isin(set(finals["gid"]))]
    tg = tg[tg.groupby("gid")["team"].transform("size") == 2]
    tg["week"] = tg["gid"].map(week_of).astype(int)
    tg["day"] = tg["gid"].map(day_of).astype(int)
    tg["date"] = tg["gid"].map(dict(zip(sched["gid"], sched["et"].dt.strftime("%Y-%m-%d"))))
    tg = tg.sort_values(["day", "gid", "home"]).reset_index(drop=True)
    tg["game_id"] = tg["gid"]
    played = set(tg["gid"])
    fin = finals.set_index("gid")
    # final score (shootouts included) and how it ended
    tg["score"] = [int(fin.at[g, "home_score"] if h else fin.at[g, "away_score"]) for g, h in zip(tg["gid"], tg["home"])]
    tg["o_score"] = [int(fin.at[g, "away_score"] if h else fin.at[g, "home_score"]) for g, h in zip(tg["gid"], tg["home"])]
    maxper = p.groupby("gid")["period"].max()
    so = set(pbp.loc[pbp["period_type"] == "SHOOTOUT", "game_id"].dropna().astype("int64").astype(str))
    tg["ot"] = tg["gid"].map(maxper).fillna(3) > 3
    tg["so"] = tg["gid"].isin(so)

    tg["_w"] = (tg["score"] > tg["o_score"]).astype(int)
    tg["_l"] = ((tg["score"] < tg["o_score"]) & ~tg["ot"]).astype(int)
    tg["_otl"] = ((tg["score"] < tg["o_score"]) & tg["ot"]).astype(int)
    form = recent_form(tg, "team", "day", "_w", "_l", "xgf", "o_xgf", otl="_otl")
    # standings as they stood after each day, for the game pages
    st_rows = [{"team": r["team"], "win": r["score"] > r["o_score"], "ot": bool(r["ot"]), "so": bool(r["so"]), "day": r["day"]}
               for _, r in tg[~tg["gid"].map(playoff)].iterrows()]
    st_day = {}
    def stand_on(dy):
        if dy not in st_day:
            st_day[dy] = nhl_standings([r for r in st_rows if r["day"] <= dy])
        return st_day[dy]

    sk = st.skater_games(p[p["gid"].isin(played)], pb, names, tg)
    sk = sk[sk["game_id"].isin(played)].reset_index(drop=True)
    gl = st.goalie_games(p[p["gid"].isin(played)], pb, names)
    gl = gl[gl["game_id"].isin(played)].reset_index(drop=True)
    for d_ in (sk, gl):
        d_["week"] = d_["game_id"].map(week_of).astype(int)
        d_["day"] = d_["game_id"].map(day_of).astype(int)
        d_["date_et"] = d_["game_id"].map(dict(zip(tg["gid"], tg["date"])))
        d_["pos"] = [pos_of.get(x, y) for x, y in zip(d_["pid"], d_["pos"])]
    sk["grp"] = np.where(sk["pos"].eq("D"), "defense", "forwards")

    the = {a: "the " + v["name"] for a, v in T.items()}
    nm = {a: v["name"] for a, v in T.items()}
    days_arr = tg["day"].to_numpy()

    # season-to-date percentiles for team-games
    keys = dict(st.all_team_keys())
    keys.update(EXTRA_KEYS)
    TP, MED = {}, {}
    for k, d in keys.items():
        if k in tg and d:
            vals = tg[k].to_numpy(dtype=float)
            TP[k] = season_to_date_percentiles(vals, days_arr, d > 0)
            MED[k] = season_to_date_stats(vals, days_arr)
    row_of = {(g, t): i for i, (g, t) in enumerate(zip(tg["gid"], tg["team"]))}

    # forwards and defensemen are shaded against their own position
    isD = sk["grp"].eq("defense").to_numpy()
    q_sk = (sk["toi"] >= st.MIN_TOI).to_numpy()
    PF, MF = _player_pct(sk, st.SKATER_BOX, q_sk & ~isD)
    PD, MD = _player_pct(sk, st.SKATER_BOX, q_sk & isD)
    PP = {k: [d if isD[i] else f for i, (f, d) in enumerate(zip(PF[k], PD[k]))] for k in PF}
    PMED = {"forwards": MF, "defense": MD}
    GP, GMED = _player_pct(gl, st.GOALIE_BOX, gl["toi"] >= st.MIN_G_TOI)
    model = flow.WP(p)
    notable = _notable(tg, sk, gl, days_arr, day_label)
    p_by = dict(tuple(p[p["gid"].isin(played)].groupby("gid")))
    sk_by = dict(tuple(sk.groupby("game_id")))
    gl_by = dict(tuple(gl.groupby("game_id")))
    by_week, fp_day = {}, {}
    for gid in sorted(played, key=lambda g: (day_of[g], g)):
        s = fin.loc[gid]
        away, home = s["away_team_abbr"], s["home_team_abbr"]
        teams = [away, home]
        idx = [row_of.get((gid, t)) for t in teams]
        if None in idx:
            continue
        score = [int(s["away_score"]), int(s["home_score"])]
        wk, dy = week_of[gid], day_of[gid]
        wp, swings, total = flow.series(p_by[gid], model, playoff[gid])
        if wp:
            wp[-1] = (wp[-1][0], 1.0 if score[1] > score[0] else 0.0)
        top = [{"team": home if x["home"] else away, "v": x["v"], "x": x["x"], "clock": x["clock"], "sit": x["score"], "desc": x["desc"]} for x in swings]
        ot_len = 1200 if playoff[gid] else 300
        so_ = bool(tg.at[idx[0], "so"])
        game = {
            "id": gid_of[gid], "sport": "nhl", "season": season, "week": wk, "week_label": day_label[dy],
            "day": s["et"].strftime("%Y-%m-%d"), "date": s["et"].strftime("%Y-%m-%d"), "teams": teams, "score": score,
            "venue": None if pd.isna(s.get("venue")) else s["venue"], "ot": bool(tg.at[idx[0], "ot"]), "so": so_,
            "periods": {"n": 3, "len": 1200, "ot": ot_len, "total": total, "label": "P"},
            "wp": wp, "top": {"wp": top}, "fourth": [],
            "variants": {"all": _game_variant(tg, TP, MED, idx, teams, gid, dy, sk_by.get(gid), gl_by.get(gid), PP, PMED, GP, GMED)},
            "story": _story(tg, idx, teams, score, the, sk_by.get(gid), gl_by.get(gid), so_, TP, PP, GP, gid),
            "luck": _luck(tg, TP, GP, idx, teams, gl_by.get(gid)),
            "notable": notable.get(gid, []),
            "form": {t: form(t, dy) for t in teams},
            "standings": {t: stand_on(dy).get(t) for t in teams},
        }
        if dy not in fp_day:
            fp_day[dy] = st.season(tg[tg["day"] <= dy])
        game["variants"]["all"]["fp_season"] = {t: scout.season_fingerprint(fp_day[dy], t) if t in fp_day[dy].index else None for t in teams}
        by_week.setdefault(wk, {})[gid_of[gid]] = game
    for w, gs in by_week.items():
        write_json(os.path.join(base, "games", f"week_{int(w):02d}.json"), gs)

    # schedule / index
    now = pd.Timestamp.now(tz="America/New_York")
    horizon = now + pd.Timedelta(days=9)
    days = {}
    tgi = tg.set_index(["gid", "team"])
    for _, s in sched.iterrows():
        g = s["gid"]
        final = g in played
        et = s["et"]
        a_, h_ = s["away_team_abbr"], s["home_team_abbr"]
        if a_ not in teams_ok or h_ not in teams_ok:
            continue
        days.setdefault(et.strftime("%Y-%m-%d"), []).append({
            "id": gid_of[g], "date": et.strftime("%Y-%m-%d"), "time": et.strftime("%H:%M"), "iso": et.isoformat(),
            "away": a_, "home": h_,
            "away_score": int(s["away_score"]) if final else None, "home_score": int(s["home_score"]) if final else None,
            "ot": bool(final and tgi.at[(g, h_), "ot"]), "so": bool(final and tgi.at[(g, h_), "so"]),
            "status": "final" if final else "scheduled", "stats": final,
            "preview": (not final) and et <= horizon and et >= now - pd.Timedelta(hours=6),
            "spread": None, "total": None, "venue": None if pd.isna(s.get("venue")) else s["venue"],
        })
    for d in days:
        days[d].sort(key=lambda x: x["iso"])
    preds, model_rec, fit = _predictions(season, sched, days, day_of, cache_dir, teams_ok, tg)
    for d in days.values():
        for g in d:
            pr = preds.get(g["id"])
            if pr:
                g["proj"] = {"a": pr["a"], "h": pr["h"], "wp_h": pr["wp_h"]}
    dl = _day_leaders(sk, gl, gid_of)
    reg = set(sched.loc[sched["game_type"] == "R", "gid"])
    stand = nhl_standings([{"team": r["team"], "win": r["score"] > r["o_score"], "ot": bool(r["ot"]), "so": bool(r["so"])}
                           for _, r in tg[tg["gid"].isin(reg)].iterrows()])
    for t_, s_ in stand.items():
        if t_ in T:
            T[t_]["st"] = s_
    idx = {
        "sport": "nhl", "season": season, "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "current_day": _current_day(days), "teams": T, "has_teams": True, "bundled": True,
        "days": [{"date": d, "label": _day_label(pd.Timestamp(d), any(playoff.get(x["id"].split("_")[-1]) for x in days[d]), True),
                  "short": pd.Timestamp(d).strftime("%b %-d"), "dow": pd.Timestamp(d).strftime("%a"),
                  "games": days[d], "leaders": dl.get(d)} for d in sorted(days)],
    }
    tg = st.add_box(tg, sk, gl)
    S = st.season(tg)
    _top_games(idx, base, sched, day_of, fit, S)
    write_json(os.path.join(base, "xgd.json"), _xgd(tg, S))
    write_json(os.path.join(base, "index.json"), idx)

    # teams
    R = scout.ranks(S)
    M = scout.matchup_table(S)
    sections = _team_sections(S)
    teams_out = {}
    for t in sorted(S.index):
        mine = tg[tg["team"] == t]
        games = [{"game": gid_of[r["gid"]], "week": int(r["week"]), "date": r["date"], "opp": r["opp"], "home": bool(r["home"]),
                  "us": int(r["score"]), "them": int(r["o_score"]), "off": r["xgf"], "def": r["o_xgf"],
                  "ot": bool(r["ot"]), "so": bool(r["so"])} for _, r in mine.iterrows()]
        w_ = int((mine["score"] > mine["o_score"]).sum())
        l_ = int(((mine["score"] < mine["o_score"]) & ~mine["ot"]).sum())
        otl = int(((mine["score"] < mine["o_score"]) & mine["ot"]).sum())
        teams_out[t] = {"record": f"{w_}-{l_}-{otl}", "points": 2 * w_ + otl, "games": games,
                        "fp": {"all": scout.season_fingerprint(S, t)},
                        "report": scout.scouting(S, R, M, t, the, nm),
                        "sections": {"all": sections[t]}}
    write_json(os.path.join(base, "teams.json"), {"through": pd.Timestamp(tg["date"].max()).strftime("%b %-d"), "teams": teams_out})
    _recent(base, tg, sk, gl, sections)

    pv = {}
    for dd in days.values():
        for g in dd:
            if g["preview"] and g["away"] in S.index and g["home"] in S.index:
                a_, h_ = g["away"], g["home"]
                said = set()
                pv[g["id"]] = {a_: scout.preview(S, R, a_, h_, the, said), h_: scout.preview(S, R, h_, a_, the, said),
                               "form": {t: form(t, day_of[g["id"].split("_")[-1]]) for t in (a_, h_)}}
            if g["id"] in preds:
                pv.setdefault(g["id"], {})["pred"] = preds[g["id"]]
    pv["_model"] = model_rec
    write_json(os.path.join(base, "previews.json"), pv)

    _players(base, sk, gl, PP, GP, tg, gid_of)
    print(f"nhl {season}: {len(sched)} games, {len(played)} with stats")


def _player_pct(df, box, qual):
    P, MED = {}, {}
    q = np.asarray(qual)
    for k, _, _, d, qq in box:
        if not d:
            continue
        v = df[k].to_numpy(dtype=float).copy()
        m = q.copy()
        if qq:
            m &= (df[qq[0]] >= qq[1]).to_numpy()
        v[~m] = np.nan
        P[k] = season_to_date_percentiles(v, df["day"].to_numpy(), d > 0)
        MED[k] = season_to_date_stats(v, df["day"].to_numpy())
    return P, MED


def _day_label(ts, playoff, long=False):
    d = ts.strftime("%A, %B %-d" if long else "%b %-d")
    return f"Playoffs · {d}" if playoff else d


def _current_day(days):
    ds = sorted(days)
    if not ds:
        return None
    today = pd.Timestamp.now(tz="America/New_York").strftime("%Y-%m-%d")
    if today in days:
        return today
    done = [d for d in ds if d <= today and any(g["status"] == "final" for g in days[d])]
    return done[-1] if done else ds[0]


# --- game pieces -----------------------------------------------------------------
def _rows(tg, TP, MED, idx, cat, day):
    rows = []
    for key, label, indent, fmt, d in cat:
        row = {"label": label, "indent": indent, "fmt": fmt,
               "cells": [_cell(tg.at[i, key], TP[key][i] if (d and key in TP) else None) for i in idx]}
        if d and key in MED:
            row["med"], row["n"] = MED[key].get(day, (None, 0))
        rows.append(row)
    return rows


def _box(sub, box, P, MED, day, teams, sort, qual_min):
    cols = []
    for k, l, f, d, q in box:
        c = {"label": l, "fmt": f}
        if k in MED:
            c["med"], c["n"] = MED[k].get(day, (None, 0))
        cols.append(c)
    rows = []
    if sub is not None and len(sub):
        sub = sub.assign(_t=sub["team"].map({teams[0]: 0, teams[1]: 1})).sort_values(["_t", sort], ascending=[True, False])
        for i, r in sub.iterrows():
            rows.append({"pid": r["pid"], "name": r["name"], "team": r["team"], "starter": False, "q": bool(r["toi"] >= qual_min),
                         "cells": [_cell(r[k], P[k][i] if k in P else None) for k, _, _, _, _ in box]})
    return {"columns": cols, "rows": rows}


def _game_variant(tg, TP, MED, idx, teams, gid, day, sk, gl, PP, PMED, GP, GMED):
    grp = (lambda g: sk[sk["grp"] == g]) if sk is not None else (lambda g: None)
    forwards = _box(grp("forwards"), st.SKATER_BOX, PP, PMED["forwards"], day, teams, "toi", st.MIN_TOI)
    defense = _box(grp("defense"), st.SKATER_BOX, PP, PMED["defense"], day, teams, "toi", st.MIN_TOI)
    note = (f"Shaded for {{}} with {st.MIN_TOI}+ minutes, against every such game by a {{}} this season. xGameSc is this app's "
                       "expected-goals Game Score (see the glossary). xG is the player's own expected goals; "
                       "xG% is the share of expected goals the team had while the player was on the ice (all situations); xG% On-Ice and Off-Ice are the same "
                       "share at 5-on-5 with the player on and off the ice (shaded with 3+ minutes at 5-on-5; Off-Ice is flipped, since a weak team without "
                       "a player flatters that player), and Rel xG% is the difference. Adj xG% is the 5-on-5 on-ice xG% with one xG of league-average play (about 12 "
                       "minutes) blended in, so a few lucky shifts can't top the list; xG Diff is 5-on-5 xG for minus against with the player on the ice. GameSc is Dom Luszczyszyn's Game Score. TOI and HIT are not shaded.")
    forwards["note"], defense["note"] = note.format("forwards", "forward"), note.format("defensemen", "defenseman")
    goalies = _box(gl, st.GOALIE_BOX, GP, GMED, day, teams, "toi", st.MIN_G_TOI)
    goalies["note"] = (f"Shaded for goalies with {st.MIN_G_TOI}+ minutes. xGA is the expected goals of the unblocked shots faced; GSAx (goals saved "
                       "above expected) is xGA minus goals allowed. HD SV% is the save percentage on high-danger shots (xG of 15% or more).")
    return {
        "team_sections": [
            {"id": "xg", "title": "Expected Goals", "rows": _rows(tg, TP, MED, idx, st.XG_ROWS, day),
             "note": "Expected goals (xG) add up the chance that each unblocked shot attempt becomes a goal, from where and how it was taken (this app's model, fit to a full season of NHL shots). High-danger chances are attempts worth 15% or more; rebound chances follow a save within 3 seconds; rush chances come within 4 seconds of play outside the attacking zone."},
            {"id": "shots", "title": "Shots & Possession", "rows": _rows(tg, TP, MED, idx, st.SHOT_ROWS, day),
             "note": "Shot attempts (Corsi) count shots on goal, misses and blocked shots. CF% is a team's share of 5-on-5 attempts. PDO adds shooting and save percentage; it drifts back toward 1.00 over time, so it's mostly luck (not shaded)."},
            {"id": "special", "title": "Special Teams", "rows": _rows(tg, TP, MED, idx, st.SPECIAL_ROWS, day),
             "note": "A power-play chance is a stretch of 20+ seconds with more skaters on the ice than the opponent (a pulled goalie doesn't count)."},
            {"id": "puck", "title": "Puck Battles", "rows": _rows(tg, TP, MED, idx, st.PUCK_ROWS, day),
             "note": "Hits are not shaded: teams without the puck hit more. Giveaways and takeaways are counted by each arena's scorers, so compare them with care."},
        ],
        "breakdowns": [],
        "players": {"forwards": forwards, "defense": defense, "goalies": goalies},
        "fp": scout.game_fingerprint(TP, idx),
    }


def _goalie_line(g):
    if g is None or not len(g):
        return None
    r = g.sort_values("toi", ascending=False).iloc[0]
    return r


def _luck(tg, TP, GP, idx, teams, gl):
    xs = [float(tg.at[i, "xgf"]) for i in idx]
    pa, ph = flow._pois(xs[0], 20), flow._pois(xs[1], 20)
    win_a = sum(x * y for i, x in enumerate(pa) for j, y in enumerate(ph) if i > j)
    tie = sum(x * y for i, x in enumerate(pa) for j, y in enumerate(ph) if i == j)
    wa = win_a + tie / 2
    facts, said = [], set()
    for k, i in enumerate(idx):
        r = tg.loc[i]
        say = Voice(f"{r['gid']}{r['team']}luck", said)
        d, gf = float(r["gf"] - r["xgf"]), count(int(r["gf"]), "goal")
        f = say.pick([f"made the most of it, with {gf} from chances worth about {r['xgf']:.1f}", f"scored more than the looks were worth, with {gf} on {r['xgf']:.1f} expected"] if d >= 1
                     else [f"had chances worth about {r['xgf']:.1f} goals and got {gf} out of them", f"deserved better than {gf} from what they created"] if d <= -1
                     else ["scored about what their chances were worth", f"got a fair return, with {gf} from the looks they had"])
        fs = [stat("Goals", int(r["gf"]), "int", TP["gf"][i]), stat("Goals above exp.", d, "signed2", TP["gax"][i]), stat("Shooting %", float(r["sh_pct"]), "pct1", TP["sh_pct"][i])]
        g = _goalie_line(gl[gl["team"] == teams[k]] if gl is not None else None)
        if g is not None:
            x = g["gsax"]
            f += (f", while {g['name']} took a goal or more off the board" if x >= 1 else f", while {g['name']} let in more than expected" if x <= -1 else f", while {g['name']} was about average in net")
            fs.append(stat(f"{g['name'].split(' ', 1)[-1]} GSAx", float(x), "signed2", GP["gsax"][g.name]))
        facts.append({"text": f, "stats": [x for x in fs if x]})
    return {"expected": [round(x, 1) for x in xs], "win_prob": [round(wa, 3), round(1 - wa, 3)], "facts": facts, "teams": [{}, {}]}


def _story(tg, idx, teams, score, the, sk, gl, so, TP, PP, GP, gid):
    w = 0 if score[0] > score[1] else 1
    R = {"_order": teams}
    for k, t in enumerate(teams):
        star = goalie = None
        if sk is not None and (sk["team"] == t).any():
            m = sk[sk["team"] == t].sort_values(["pts", "gmsc"], ascending=False).iloc[0]
            star = {"name": m["name"], "g": int(m["g"]), "a": int(m["a"]), "pts": int(m["g"] + m["a"]), "gmsc": float(m["gmsc"]), "p_pts": PP["pts"][m.name], "p_gmsc": PP["gmsc"][m.name]}
        g = _goalie_line(gl[gl["team"] == t]) if gl is not None else None
        if g is not None:
            goalie = {**{c: g[c] for c in ("name", "sv", "sa", "ga", "gsax", "sv_pct")}, "p_gsax": GP["gsax"][g.name], "p_sv_pct": GP["sv_pct"][g.name]}
        R[t] = {"name": the[t], "r": tg.loc[idx[k]], "p": {c: TP[c][idx[k]] for c in TP}, "won": k == w, "star": star, "goalie": goalie}
    W, L = teams[w], teams[1 - w]
    how = " in a shootout" if so else " in overtime" if tg.at[idx[w], "ot"] else ""
    said = set()
    def item(write, t, side):
        x = write(R[t], R[L if t == W else W], Voice(gid + t + side, said))
        x.pop("keys")
        return {**x, "quote": None}
    return {"key": story.key_story(R, (W, L), f"{max(score)}–{min(score)}", how, Voice(gid + "k", said)),
            "offense": [item(story.offense, t, "o") for t in (W, L)], "defense": [item(story.defense, t, "d") for t in (W, L)]}


TEAM_NOTABLE = [("xgf", "expected goals", "num2", 1, "team"), ("sf", "shots on goal", "int", 1, "team"),
                ("xg_pct5", "5-on-5 xG share", "pct1", 1, "team")]


def _notable(tg, sk, gl, days, day_label):
    out = {}
    last = days.max()
    for key, label, fmt, d, _ in TEAM_NOTABLE:
        best, n = season_to_date_rank(tg[key].to_numpy(dtype=float), days, d > 0)
        for i, r in tg.iterrows():
            if n[i] >= 60 and best[i] == 1:
                out.setdefault(r["gid"], []).append({"pri": 2, "team": r["team"], "v": r[key], "fmt": fmt, "good": True,
                                                     "text": f"Most {label} by any team in a game this season" + (f" (through {day_label[int(r['day'])]})" if r["day"] < last else "")})
    for df, items in ((sk, [("g", "goals", "int"), ("pts", "points", "int"), ("gmsc", "Game Score", "num2"), ("ixg", "individual expected goals", "num2")]),
                      (gl, [("sv", "saves", "int"), ("gsax", "goals saved above expected", "signed2")])):
        dw = df["day"].to_numpy()
        for key, label, fmt in items:
            rk, n = season_to_date_rank(df[key].to_numpy(dtype=float), dw, True)
            for i, r in df.iterrows():
                if rk[i] is not None and rk[i] <= 3 and n[i] >= 150 and r[key] > 0:
                    place = "the most" if rk[i] == 1 else f"the {ordinal(rk[i])}-most"
                    if key in ("gmsc",):
                        place = "the best" if rk[i] == 1 else f"the {ordinal(rk[i])}-best"
                    out.setdefault(r["game_id"], []).append({"pri": rk[i] - 1, "team": r["team"], "pid": r["pid"], "v": r[key], "fmt": fmt,
                                                             "good": True, "text": f"{r['name']}: {place} {label} in a game this season"})
        if df is sk:
            for i, r in df[df["g"] >= 3].iterrows():
                out.setdefault(r["game_id"], []).append({"pri": 0, "team": r["team"], "pid": r["pid"], "v": r["g"], "fmt": "int", "good": True,
                                                         "text": f"{r['name']}: hat trick"})
    for g in out:
        seen, keep = set(), []
        for x in sorted(out[g], key=lambda x: x["pri"]):
            k = (x.get("pid"), x["text"])
            if k not in seen:
                seen.add(k)
                keep.append({k2: v for k2, v in x.items() if k2 != "pri"})
        out[g] = keep[:6]
    return out


# --- season tables ---------------------------------------------------------------
SEASON_SECTIONS = [
    # the skater and goalie box score columns that make sense for a whole team
    ("Skaters", [("b_g_g", "G", "num2", 1), ("b_a_g", "A", "num2", 1), ("b_pts_g", "P", "num2", 1), ("xgf_gp", "xG", "num2", 1),
                 ("xg_pct", "xG%", "pct1", 1), ("xg_pct5", "5v5 xG%", "pct1", 1), ("b_xgd5_g", "xG Diff", "signed2", 1),
                 ("b_sog_g", "SOG", "num1", 1), ("hits_g", "HIT", "num1", 0), ("blk_g", "BLK", "num1", 1), ("take_g", "TK", "num1", 1),
                 ("give_g", "GV", "num1", -1), ("pim_g", "PIM", "num1", -1)]),
    ("Goalies", [("b_sa_g", "SA", "num1", 0), ("b_sv_g", "SV", "num1", 0), ("b_ga_g", "GA", "num2", -1), ("b_sv_pct", "SV%", "sv", 1),
                 ("b_xga_g", "xGA", "num2", 0), ("b_gsax_g", "GSAx", "signed2", 1), ("b_hd_sv", "HD SV%", "sv", 1)]),
    ("Offense", [("gf_gp", "Goals / Game", "num2", 1), ("xgf_gp", "xG / Game", "num2", 1), ("xgf60_5", "5v5 xGF / 60", "num2", 1),
                 ("cf60_5", "5v5 Shot Attempts / 60", "num1", 1), ("sf60", "Shots on Goal / 60", "num1", 1),
                 ("quality", "xG per Unblocked Attempt", "num2", 1), ("hd60", "High-Danger Chances / 60", "num1", 1),
                 ("reb60", "Rebound Chances / 60", "num1", 1), ("rush60", "Rush Chances / 60", "num1", 1),
                 ("sh_pct", "Shooting %", "pct1", 1), ("finish60", "Goals Above Expected / 60", "signed2", 1),
                 ("pp_pct", "Power Play %", "pct1", 1), ("ppxg60", "Power-Play xG / 60", "num2", 1),
                 ("pen_drawn60", "Penalties Drawn / 60", "num2", 1), ("fo_pct", "Faceoff %", "pct1", 1)]),
    ("Defense", [("ga_gp", "Goals Allowed / Game", "num2", -1), ("xga_gp", "xG Allowed / Game", "num2", -1),
                 ("xga60_5", "5v5 xGA / 60", "num2", -1), ("ca60_5", "5v5 Shot Attempts Allowed / 60", "num1", -1),
                 ("sa60", "Shots Allowed / 60", "num1", -1), ("o_quality", "xG per Attempt Allowed", "num2", -1),
                 ("o_hd60", "High-Danger Chances Allowed / 60", "num1", -1), ("o_reb60", "Rebound Chances Allowed / 60", "num1", -1),
                 ("o_rush60", "Rush Chances Allowed / 60", "num1", -1), ("sv_pct", "Save %", "sv", 1),
                 ("gsax60", "Goals Saved Above Expected / 60", "signed2", 1), ("pk_pct", "Penalty Kill %", "pct1", 1),
                 ("pkxga60", "Short-Handed xGA / 60", "num2", -1), ("pen_taken60", "Penalties Taken / 60", "num2", -1)]),
    ("Overall", [("xg_pct5", "5v5 xG%", "pct1", 1), ("xg_pct", "xG% (all situations)", "pct1", 1), ("cf_pct5", "5v5 CF%", "pct1", 1),
                 ("gd_gp", "Goal Differential / Game", "signed2", 1), ("pdo", "PDO", "num2", 0)]),
]


def _recent(base, tg, sk, gl, sections):
    """Each team's last 5, 10 and 15 games: team stats, fingerprint, player totals."""
    T = tg.set_index(["gid", "team"])
    tt = T.reindex(pd.MultiIndex.from_arrays([sk["game_id"], sk["team"]]))
    sk = sk.assign(on5_team_f=tt["xgf5"].to_numpy(), on5_team_a=tt["o_xgf5"].to_numpy())
    teams, players = {}, {}
    for n in windows.active(tg.groupby("team").size().tolist()):
        w = tg.groupby("team").tail(n)
        S = st.season(w)
        sec = _team_sections(S)
        teams[n] = {t: {"all": windows.pack_cells(sec[t]), "fp": {"all": windows.pack_fp(scout.season_fingerprint(S, t))}} for t in S.index}
        wi = pd.MultiIndex.from_frame(w[["gid", "team"]])
        players[n] = {}
        for df, key, box, fn, top in ((sk[sk["grp"] == "forwards"], "forwards", st.SKATER_BOX, _skater_season, 14),
                                      (sk[sk["grp"] == "defense"], "defense", st.SKATER_BOX, _skater_season, 9),
                                      (gl, "goalies", st.GOALIE_BOX, _goalie_season, 5)):
            mine = df[pd.MultiIndex.from_frame(df[["game_id", "team"]]).isin(wi)]
            for t, tp in mine.groupby("team"):
                for pid in tp.groupby("pid")["toi"].sum().nlargest(top).index:
                    v, k = fn(tp[tp["pid"] == pid])
                    players[n].setdefault(t, {}).setdefault(pid, {})[key] = {"n": k, "v": [v.get(c) for c, _, _, _, _ in box]}
    windows.write(base, {"all": windows.pack_layout(next(iter(sections.values())))}, teams, players)


def _team_sections(S):
    out = {t: [] for t in S.index}
    n = len(S)
    for title, rows in SEASON_SECTIONS:
        built = {t: [] for t in S.index}
        for key, label, fmt, d in rows:
            s = S[key].astype(float)
            if d:
                rank = (s * d).rank(ascending=False, method="min")
                pct = ((n - rank) / max(1, n - 1) * 100).round()
            for t in S.index:
                c = {"v": s[t]}
                if d and not math.isnan(rank[t]):
                    c["rank"], c["p"] = int(rank[t]), int(pct[t])
                built[t].append({"key": key, "label": label, "indent": 0, "fmt": fmt, "cell": c})
        for t in S.index:
            out[t].append({"title": title, "rows": built[t]})
    return out


# --- predictions ------------------------------------------------------------------
PRED_LAM, PRED_FADE, PRED_HALF = 20, 0.6, 60


def _played_frame(rows):
    return pd.DataFrame(rows, columns=["gid", "period", "home", "away", "hs", "as_", "neutral"])


def _predictions(season, sched, days, day_of, cache_dir, teams_ok, tg):
    """Projected goals for previewable games (see pipeline/predict.py). Ratings
    are fit to regulation and overtime goals (shootout goals are left out)."""
    gf = tg.set_index(["gid", "team"])["gf"]
    rows = []
    for d in days.values():
        for g in d:
            if g["status"] == "final":
                gid = g["id"].split("_")[-1]
                rows.append({"gid": gid, "period": day_of[gid], "home": g["home"], "away": g["away"],
                             "hs": float(gf.get((gid, g["home"]), g["home_score"])), "as_": float(gf.get((gid, g["away"]), g["away_score"])), "neutral": False})
    played = _played_frame(rows)
    prior = None
    ps = _load("schedule", season - 1, cache_dir, False, False, required=False)
    if ps is not None:
        ps = ps[ps["game_type"].isin(["R", "P"]) & ps["home_score"].notna()]
        if len(ps):
            et = pd.to_datetime(ps["game_time"], utc=True)
            d0 = et.min().normalize()
            pr = [{"gid": str(g), "period": int((e.normalize() - d0).days), "home": h, "away": a, "hs": float(hs), "as_": float(as_), "neutral": False}
                  for g, e, h, a, hs, as_ in zip(ps["game_id"], et, ps["home_team_abbr"], ps["away_team_abbr"], ps["home_score"], ps["away_score"])]
            prior = predict.Model(_played_frame(pr), PRED_LAM).as_prior(PRED_FADE)
    up = pd.DataFrame([{"id": g["id"], "day": g["date"], "home": g["home"], "away": g["away"], "neutral": False}
                       for d in days.values() for g in d if g["preview"]], columns=["id", "day", "home", "away", "neutral"])
    preds, rec = predict.build(played, up, PRED_LAM, 1.5, prior=prior, rank_pool=set(teams_ok), half=PRED_HALF, dec=2)
    for v in preds.values():
        v["out"] = []
    return preds, rec, top_games.Fit(played, prior, PRED_LAM, PRED_HALF, None, set(teams_ok), rec["sd"])


NHL_ROUNDS = {1: "First round", 2: "Second round", 3: "Conference final", 4: "Stanley Cup Final"}


def _top_games(idx, base, sched, day_of, fit, S):
    """The best games and biggest playoff games of each day (pipeline/top_games.py)."""
    raw = lambda g: g["id"].split("_")[-1]
    every = [g for d in idx["days"] for g in d["games"]]
    rnd = {r.gid: int(r.playoff_round) for r in sched.itertuples() if r.game_type == "P"}
    race = races.NHLRace([{"id": g["id"], "period": day_of[raw(g)], "home": g["home"], "away": g["away"], "hs": g["home_score"], "as_": g["away_score"],
                           "ot": g["ot"]} for g in every if raw(g) not in rnd], sorted(TEAMS), fit.sd)
    rounds = {g["id"]: (rnd[raw(g)], NHL_ROUNDS.get(rnd[raw(g)], "Playoffs")) for g in every if raw(g) in rnd}
    post = top_games.series([g for g in every if g["id"] in rounds], rounds)
    guide = top_games.annotate(idx, base, fit, race, post, period_of=lambda d: day_of[raw(d["games"][0])],
                               quality=top_games.Quality((S["xgf60_5"] - S["xga60_5"]).dropna().to_dict(), "5-on-5 xG/60 differential", lambda v: top_games.signed(v, 2)))
    write_json(os.path.join(base, "rooting.json"), guide)


def _xgd(tg, S):
    """Each team's 5-on-5 xG/60 differential and its league rank, for the top of
    every game: "now" is the season to date, "days" how it stood going into each
    day with finished games. Both are {team: [differential, rank]}."""
    def table(s):
        d = (s["xgf60_5"] - s["xga60_5"]).dropna()
        rank = d.rank(ascending=False, method="min")
        return {t: [round(float(d[t]), 3), int(rank[t])] for t in d.index}
    days = {}
    for date in sorted(tg["date"].unique()):
        before = tg[tg["date"] < date]
        if len(before):
            days[date] = table(st.season(before))
    return {"now": table(S), "days": days}


# --- players -------------------------------------------------------------------
def _sum(sub, k):
    return float(sub[k].sum())


def _skater_season(sub):
    n = len(sub)
    t = lambda k: _sum(sub, k)
    r = lambda a, b: a / b if b else None
    toi = t("toi")
    on_f5, on_a5 = t("on_xf5"), t("on_xa5")
    v = {"toi": toi / n, "xgs": sub["xgs"].mean(), "gmsc": sub["gmsc"].mean(), "g": t("g"), "a": t("a"), "pts": t("pts"), "ixg": t("ixg"),
         "xg_pct": r(t("on_xf"), t("on_xf") + t("on_xa")), "on5": r(on_f5, on_f5 + on_a5),
         "sog": t("sog"), "pm": t("pm"), "hits": t("hits"), "blk": t("blk"), "take": t("take"), "give": t("give"), "pim": t("pim")}
    off_f = (sub["on5_team_f"] - sub["on_xf5"]).sum()
    off_a = (sub["on5_team_a"] - sub["on_xa5"]).sum()
    v["off5"] = r(off_f, off_f + off_a)
    v["rel5"] = 100 * (v["on5"] - v["off5"]) if v["on5"] is not None and v["off5"] is not None else None
    v["adj5"] = st.adj_xg_pct(on_f5, on_a5)
    v["xgd5"] = on_f5 - on_a5
    return v, n


def _goalie_season(sub):
    n = len(sub)
    t = lambda k: _sum(sub, k)
    sa, svs = t("sa"), t("sv")
    return {"toi": t("toi") / n, "xgs": sub["xgs"].mean(), "gmsc": sub["gmsc"].mean(), "sa": sa, "sv": svs, "ga": t("ga"), "sv_pct": svs / sa if sa else None,
            "xga": t("xga"), "gsax": t("gsax"), "hd_sv": 1 - t("hd_ga") / t("hd_sa") if t("hd_sa") else None}, n


SEASON_FMT = {"toi": "toi", "gmsc": "num2", "xgs": "num2"}

# Skill wheels: (name, [(stat, direction)], blurb) -- spokes average their parts' percentiles
SK_WHEEL = [
    ("Goal scoring", [("g60", 1), ("g_gp", 1)], "Goals per 60 minutes and per game."),
    ("Shooting", [("ixg60", 1), ("sog60", 1), ("gax", 1)], "Getting chances and burying them: individual xG and shots per 60, and goals above expected."),
    ("Playmaking", [("a1_60", 1), ("a60", 1)], "Primary assists and all assists per 60."),
    ("Play driving", [("on5", 1), ("cf_pct5", 1)], "The team's share of 5-on-5 expected goals and shot attempts with the skater on the ice."),
    ("Impact", [("rel5", 1), ("xgs", 1)], "5-on-5 xG% with the skater on the ice minus without, and xGameSc per game."),
    ("Defense", [("xga60_on", -1), ("blk60", 1)], "Expected goals allowed per 60 with the skater on the ice at 5-on-5 (lower is better) and blocked shots per 60."),
    ("Puck winning", [("take60", 1), ("give60", -1)], "Takeaways per 60, and giveaways per 60 (fewer is better)."),
    ("Discipline", [("pen_diff60", 1)], "Penalties drawn minus penalties taken, per 60."),
]
SK_GROUPS = [("Offense", "#d97706", [0, 1, 2]), ("Possession", "#2563eb", [3, 4]), ("Without the puck", "#059669", [5, 6, 7])]
SK_EXTRA = [("g60", "Goals / 60", "num2", 1), ("a60", "Assists / 60", "num2", 1), ("a1_60", "Primary assists / 60", "num2", 1),
            ("p60", "Points / 60", "num2", 1), ("ixg60", "xG / 60", "num2", 1), ("gax", "Goals above expected", "signed1", 1),
            ("sog60", "Shots / 60", "num1", 1), ("cf_pct5", "5v5 CF%", "pct1", 1), ("xga60_on", "5v5 on-ice xGA / 60", "num2", -1),
            ("blk60", "Blocks / 60", "num2", 1), ("take60", "Takeaways / 60", "num2", 1), ("give60", "Giveaways / 60", "num2", -1),
            ("pen_diff60", "Penalty differential / 60", "signed2", 1), ("toi5", "5v5 TOI / game", "toi", 0)]
G_WHEEL = [
    ("Save %", [("sv_pct", 1)], "Share of shots on goal stopped."),
    ("Above expected", [("adj_gsax60", 1)], "Goals saved above expected per 60 (with 85 games of average goaltending blended in, since it's noisy): saves beyond what the quality of the shots faced predicts."),
    ("Big saves", [("hd_sv", 1)], "Save percentage on high-danger shots (xG of 15% or more)."),
    ("Routine saves", [("ld_sv", 1)], "Save percentage on everything else."),
    ("Rebound control", [("reb_rate", -1)], "Rebound chances allowed per save (fewer is better)."),
    ("Reliability", [("qs_pct", 1)], "Quality starts: share of starts with a save percentage of .900 or better."),
]
G_GROUPS = [("Stopping", "#d97706", [0, 1]), ("Danger", "#9333ea", [2, 3]), ("Control", "#2563eb", [4]), ("Consistency", "#059669", [5])]
G_EXTRA = [("adj_gsax60", "Adj GSAx / 60", "signed2", 1), ("gsax60", "GSAx / 60", "signed2", 1), ("ld_sv", "Non-HD SV%", "sv", 1), ("reb_rate", "Rebounds per save", "pct1", -1),
           ("qs_pct", "Quality starts", "pct1", 1), ("sa60", "Shots faced / 60", "num1", 0), ("xga60", "xGA / 60", "num2", 0)]


def _pct_vs(values, pool, d):
    pool = np.sort(pool[~np.isnan(pool)])
    out = []
    for v in values:
        if v is None or (isinstance(v, float) and math.isnan(v)) or not len(pool):
            out.append(None)
            continue
        lo, hi = np.searchsorted(pool, v, "left"), np.searchsorted(pool, v, "right")
        p = 100.0 * (lo + 0.5 * (hi - lo)) / len(pool)
        out.append(round(100 - p if d < 0 else p))
    return out


def _profiles(df, season_fn, extra_fn, box, extra, wheel, groups, qual_fn, need_txt):
    rows = {}
    for pid, sub in df.groupby("pid"):
        v, n = season_fn(sub)
        v.update(extra_fn(sub))
        v["n"] = n
        rows[pid] = v
    P = pd.DataFrame(rows).T.apply(pd.to_numeric, errors="coerce")
    qual = qual_fn(P)
    Q = P[qual]
    stats = [(k, l, SEASON_FMT.get(k, f), d) for k, l, f, d, _ in box] + extra
    PCT = {}
    for k, _, _, d in stats:
        PCT[k] = dict(zip(P.index, _pct_vs(P[k].astype(float).to_numpy(), Q[k].astype(float).to_numpy(), d if d else 1)))
    raw = {name: {pid: (np.mean(ps) if (ps := [PCT[k][pid] for k, _ in parts if PCT.get(k, {}).get(pid) is not None]) else np.nan) for pid in P.index}
           for name, parts, _ in wheel}
    wp = {}
    for name, _, _ in wheel:
        arr = np.array([raw[name][pid] for pid in P.index], dtype=float)
        pool = np.array([raw[name][pid] for pid in Q.index], dtype=float)
        wp[name] = dict(zip(P.index, _pct_vs(arr, pool, 1)))
    out = {}
    for pid in P.index:
        r = P.loc[pid]
        out[pid] = {"q": bool(qual[pid]), "n": int(r["n"]), "pool": int(len(Q)), "need": need_txt, "split": len(box),
                    "stats": [{"label": l, "fmt": f, "v": _num(r[k]), "p": PCT[k][pid], **({"vol": True} if d == 0 else {})} for k, l, f, d in stats],
                    "wheel": [{"name": name, "p": wp[name][pid], "about": about} for name, _, about in wheel],
                    "groups": [{"name": g, "color": c, "spokes": s} for g, c, s in groups]}
    return out, P, Q


def _sk_extra(sub):
    toi = sub["toi"].sum() / 60 or np.nan  # hours
    toi5 = sub["on_toi5"].sum() / 3600 or np.nan
    n = len(sub)
    return {"g60": sub["g"].sum() / toi, "a60": sub["a"].sum() / toi, "a1_60": sub["a1"].sum() / toi, "p60": sub["pts"].sum() / toi,
            "ixg60": sub["ixg"].sum() / toi, "gax": sub["g"].sum() - sub["ixg"].sum(), "sog60": sub["sog"].sum() / toi,
            "g_gp": sub["g"].sum() / n,
            "cf_pct5": sub["on_cf5"].sum() / (sub["on_cf5"].sum() + sub["on_ca5"].sum()) if (sub["on_cf5"].sum() + sub["on_ca5"].sum()) else np.nan,
            "xga60_on": sub["on_xa5"].sum() / toi5, "blk60": sub["blk"].sum() / toi, "take60": sub["take"].sum() / toi,
            "give60": sub["give"].sum() / toi, "pen_diff60": (sub["pd_"].sum() - sub["pt"].sum()) / toi, "toi5": sub["on_toi5"].sum() / 60 / n}


def _g_extra(sub):
    toi = sub["toi"].sum() / 60 or np.nan
    starts = sub[sub["starter"]]
    return {"gsax60": sub["gsax"].sum() / toi, "adj_gsax60": sub["gsax"].sum() / (sub["toi"].sum() / 60 + st.GSAX_PRIOR_GAMES), "ld_sv": 1 - (sub["ga"].sum() - sub["hd_ga"].sum()) / max(1, sub["sa"].sum() - sub["hd_sa"].sum()),
            "reb_rate": sub["reb_a"].sum() / max(1, sub["sv"].sum()), "qs_pct": (starts["sv_pct"] >= 0.9).mean() if len(starts) else np.nan,
            "sa60": sub["sa"].sum() / toi, "xga60": sub["xga"].sum() / toi}


def _players(base, sk, gl, PP, GP, tg, gid_of):
    T = tg.set_index(["gid", "team"])
    tt = T.reindex(pd.MultiIndex.from_arrays([sk["game_id"], sk["team"]]))
    sk = sk.assign(on5_team_f=tt["xgf5"].to_numpy(), on5_team_a=tt["o_xgf5"].to_numpy())
    opp_of = T["opp"]
    date_of = dict(zip(tg["gid"], tg["date"]))
    logs, index = {}, {}
    fw, de = sk[sk["grp"] == "forwards"], sk[sk["grp"] == "defense"]
    for df, key, box, P, season_fn in ((fw, "forwards", st.SKATER_BOX, PP, _skater_season), (de, "defense", st.SKATER_BOX, PP, _skater_season),
                                       (gl, "goalies", st.GOALIE_BOX, GP, _goalie_season)):
        for (pid, team), sub in df.sort_values(["day", "game_id"]).groupby(["pid", "team"], sort=False):
            info = index.setdefault(pid, {"name": sub["name"].iloc[-1], "pos": sub["pos"].iloc[-1], "teams": []})
            if team not in info["teams"]:
                info["teams"].append(team)
            games = [{"game": gid_of[r["game_id"]], "week": int(r["week"]), "day": int(r["day"]), "date": date_of[r["game_id"]],
                      "opp": opp_of.get((r["game_id"], team)),
                      "cells": [_cell(r[k], P[k][i] if k in P else None) for k, _, _, _, _ in box]} for i, r in sub.iterrows()]
            v, n = season_fn(sub)
            logs.setdefault(team, {}).setdefault(pid, {})[key] = {"games": games, "season": [{"v": v.get(k)} for k, _, _, _, _ in box]}
        # traded players: "season" is with one team, "total" (on the latest team) covers all of them
        for pid, sub in df.sort_values(["day", "game_id"]).groupby("pid", sort=False):
            line = lambda d: [{"v": v.get(k)} for v in season_fn(d)[:1] for k, _, _, _, _ in box]
            tbl = logs[sub["team"].iloc[-1]][pid][key]
            if sub["team"].nunique() > 1:
                tbl["total"] = line(sub)
            # the player's last 5/10/15 games, whoever they were with
            tbl["recent"] = {str(n): line(sub.tail(n)) for n in windows.active([len(sub)])}
    last_team = pd.concat([sk[["pid", "team", "day"]], gl[["pid", "team", "day"]]]).sort_values("day").groupby("pid")["team"].last()
    for pid, info in index.items():
        lt = last_team.get(pid)
        if lt in info["teams"]:
            info["teams"] = [t for t in info["teams"] if t != lt] + [lt]
    gmax = sk.groupby("pid").size().max()
    sk_need = max(1, int(0.35 * gmax))
    # profiles compare each forward with forwards and each defenseman with defensemen
    sk_q = lambda P: (P["n"] >= sk_need) & (P["toi"] >= 10)
    fwp, FWP, FWQ = _profiles(fw, _skater_season, _sk_extra, st.SKATER_BOX, SK_EXTRA, SK_WHEEL, SK_GROUPS, sk_q, f"{sk_need} games, 10 minutes per game")
    dep, DEP, DEQ = _profiles(de, _skater_season, _sk_extra, st.SKATER_BOX, SK_EXTRA, SK_WHEEL, SK_GROUPS, sk_q, f"{sk_need} games, 10 minutes per game")
    for prof, word in ((fwp, "forwards"), (dep, "defensemen")):
        for pr in prof.values():
            pr["among"] = word
    skp = {**fwp, **{k: v for k, v in dep.items() if k not in fwp or v["n"] > fwp[k]["n"]}}
    ggmax = gl.groupby("pid").size().max()
    g_need = max(1, int(0.35 * ggmax))
    glp, GLP, GLQ = _profiles(gl, _goalie_season, _g_extra, st.GOALIE_BOX, G_EXTRA, G_WHEEL, G_GROUPS,
                              lambda P: P["n"] >= g_need, f"{g_need} games")
    for prof in (skp, glp):
        for pid, pr in prof.items():
            lt = last_team.get(pid)
            if lt in logs and pid in logs[lt]:
                logs[lt][pid]["profile"] = pr
    for team, players in logs.items():
        write_json(os.path.join(base, "players", f"{team}.json"), players)

    def lst(P, Q, key, label, fmt, low=False, min_txt="", extra=None):
        d = Q if extra is None else Q[extra(Q)]
        floor = P["n"] >= P["n"].max() * 0.1
        return {"label": label, "fmt": fmt, "min": min_txt,
                "rows": [{"pid": p, "name": index[p]["name"], "team": last_team.get(p), "v": r[key], "n": int(r["n"]), **({"u": 1} if u else {})}
                         for p, r, u in windows.leader_rows(d, key, low, P[floor])]}
    anyg = lambda P: P["n"] >= 1
    skmin, gmin = f"{sk_need} games, 10 minutes per game", f"{g_need} games"

    def sk_lists(P, Q):
        return [lst(P, P, "pts", "Points", "int", min_txt="1 game"), lst(P, P, "g", "Goals", "int", min_txt="1 game"),
                lst(P, P, "a", "Assists", "int", min_txt="1 game"), lst(P, Q, "xgs", "xGameSc per game", "num2", min_txt=skmin),
                lst(P, P, "ixg", "Individual xG", "num1", min_txt="1 game"), lst(P, P, "gax", "Goals above expected", "signed1", min_txt="1 game"),
                lst(P, Q, "ixg60", "Individual xG / 60", "num2", min_txt=skmin), lst(P, Q, "on5", "5v5 on-ice xG%", "pct1", min_txt=skmin),
                lst(P, Q, "rel5", "Rel xG% (on minus off)", "signedpct1", min_txt=skmin),
                lst(P, P, "xgd5", "5v5 on-ice xG differential", "signed1", min_txt="1 game"),
                lst(P, Q, "gmsc", "Game Score per game", "num2", min_txt=skmin)]
    leaders = {
        "Forwards": sk_lists(FWP, FWQ),
        "Defense": sk_lists(DEP, DEQ),
        "Goalies": [lst(GLP, GLQ, "sv_pct", "Save %", "sv", min_txt=gmin), lst(GLP, GLP[anyg(GLP)], "gsax", "Goals saved above expected", "signed1", min_txt="1 game"),
                    lst(GLP, GLQ, "adj_gsax60", "Adj GSAx / 60 (small samples pulled to 0)", "signed2", min_txt=gmin),
                    lst(GLP, GLQ, "gsax60", "GSAx / 60", "signed2", min_txt=gmin), lst(GLP, GLQ, "xgs", "xGameSc per game", "num2", min_txt=gmin)],
    }
    cols = {k: [{"label": l, "fmt": f} for _, l, f, _, _ in box] for k, box in (("forwards", st.SKATER_BOX), ("defense", st.SKATER_BOX), ("goalies", st.GOALIE_BOX))}
    write_json(os.path.join(base, "players.json"), {"columns": cols, "season_columns": cols, "players": index, "leaders": leaders})


def _day_leaders(sk, gl, gid_of, n=15):
    out = {}
    gl_by = dict(tuple(gl.groupby("date_et")))
    for d, sub in sk.groupby("date_et"):
        def rows(df, key, low=False):
            df = df.dropna(subset=[key])
            top = df.nsmallest(n, key) if low else df.nlargest(n, key)
            return [{"pid": r["pid"], "name": r["name"], "team": r["team"], "game": gid_of[r["game_id"]], "v": r[key]} for _, r in top.iterrows()]
        g = gl_by.get(d, gl.iloc[:0])
        fw, de = sub[sub["grp"] == "forwards"], sub[sub["grp"] == "defense"]
        out[d] = [
            {"label": "Forwards: xGameSc", "fmt": "num2", "rows": rows(fw, "xgs")},
            {"label": "Defense: xGameSc", "fmt": "num2", "rows": rows(de, "xgs")},
            {"label": "Forwards: Points", "fmt": "int", "rows": rows(fw[fw["pts"] > 0], "pts")},
            {"label": "Defense: Points", "fmt": "int", "rows": rows(de[de["pts"] > 0], "pts")},
            {"label": "Forwards: Adj xG%", "fmt": "pct1", "rows": rows(fw[fw["on_toi5"] > 0], "adj5")},
            {"label": "Defense: Adj xG%", "fmt": "pct1", "rows": rows(de[de["on_toi5"] > 0], "adj5")},
            {"label": "Goalies: GSAx", "fmt": "signed2", "rows": rows(g[g["toi"] >= st.MIN_G_TOI], "gsax")},
        ]
    return out
