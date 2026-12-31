"""NBA: scores, four factors, team and player box scores from ESPN data
(sportsdataverse), with win probability from play-by-play."""
import gzip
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
from common import nba_standings, rank_table, ranks_by_day, recent_form, season_to_date_percentiles, season_to_date_rank, season_to_date_stats, write_json
from prose import Voice, stat
from . import flow, scout, stats as st, story

SPORT = {"id": "nba", "name": "NBA"}
BASE = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download"
FILES = {"team_box": "espn_nba_team_boxscores/team_box_{s}.parquet",
         "player_box": "espn_nba_player_boxscores/player_box_{s}.parquet",
         "schedule": "espn_nba_schedules/nba_schedule_{s}.parquet",
         "pbp": "espn_nba_pbp/play_by_play_{s}.parquet"}
TYPES = (2, 3, 5)  # regular season, playoffs, play-in


def _load(kind, season, cache_dir, refresh, current):
    path = os.path.join(cache_dir, "nba", f"{kind}_{season}.parquet")
    stale = not os.path.exists(path) or refresh or (current and time.time() - os.path.getmtime(path) > 6 * 3600)
    if stale:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        url = f"{BASE}/{FILES[kind].format(s=season)}"
        print("downloading", url)
        try:
            urllib.request.urlretrieve(url, path + ".part")
            os.replace(path + ".part", path)
        except Exception as e:  # keep the cached copy if there is one
            if not os.path.exists(path):
                raise
            print("  using cached copy:", e)
    return pd.read_parquet(path)


SCORE_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates={d}"


def _live_finals(waiting):
    """Final scores from ESPN's scoreboard for games that have tipped off but
    aren't in the box score files yet (those come out once a day):
    {game id: (away score, home score, overtime)}. Offline -> {}."""
    out = {}
    # only the last few days: an older game without a box score won't get one
    for d in sorted(waiting)[-3:]:
        try:
            req = urllib.request.Request(SCORE_URL.format(d=d.replace("-", "")), headers={"User-Agent": "box-score-lab"})
            with urllib.request.urlopen(req, timeout=20) as r:
                data = r.read()
            if data[:2] == b"\x1f\x8b":  # sometimes gzipped without being asked
                data = gzip.decompress(data)
            for e in json.loads(data).get("events", []):
                c = e["competitions"][0]
                if e["id"] in waiting[d] and e["status"]["type"]["name"] == "STATUS_FINAL":
                    side = {x["homeAway"]: int(x["score"]) for x in c["competitors"]}
                    out[e["id"]] = (side["away"], side["home"], e["status"].get("period", 4) > 4)
        except Exception as e:
            print("no NBA scores from ESPN for", d, "-", e)
    return out


def _et(iso):
    t = pd.Timestamp(iso)
    if t.tzinfo is None:
        t = t.tz_localize("UTC")
    return t.tz_convert("America/New_York")


def _cell(v, p=None):
    return {"v": v, "p": p} if p is not None else {"v": v}


def _num(x):
    try:
        f = float(x)
        return None if math.isnan(f) else f
    except (TypeError, ValueError):
        return None


# percentile keys for the story and fingerprint beyond the table rows:
# key -> direction (higher = better for the unit it describes)
EXTRA_KEYS = {"paint": 1, "fb": 1, "ast_rate": 1, "o_paint": -1, "o_tov_pct": 1, "o_ftr": -1, "o_fb": -1, "drb_pct": 1,
              "fg2_pct": 1, "stl_against_100": -1, "paint_100": 1, "fb_100": 1, "fg3_rate": 1, "o_efg": -1, "o_fg2_pct": -1,
              "o_ast_rate": -1, "stl_100": 1, "o_paint_100": -1, "o_fb_100": -1, "o_fg3_rate": -1, "blk_100": 1, "o_fg3_pct": -1,
              "o_blk_100": -1, "pts_off_to_100": 1, "o_pts_off_to_100": -1, "o_pts_off_to": -1, "fg3m": 1, "ast": 1}


def build(season, out_dir, cache_dir, refresh=False):
    current = season >= 2027 or datetime.now().year <= season
    sched = _load("schedule", season, cache_dir, refresh, current)
    tb = _load("team_box", season, cache_dir, refresh, current)
    pb = _load("player_box", season, cache_dir, refresh, current)
    pbp = _load("pbp", season, cache_dir, refresh, current)
    base = os.path.join(out_dir, "nba", str(season))
    for sub in ("games", "players"):
        shutil.rmtree(os.path.join(base, sub), ignore_errors=True)

    sched = sched[sched["season_type"].isin(TYPES)].copy()
    # All-Star squads are listed as regular-season teams; real teams host dozens of games
    hosts = sched.loc[sched["season_type"] == 2, "home_abbreviation"].value_counts()
    teams_ok = set(hosts[hosts >= 10].index)
    sched = sched[sched["home_abbreviation"].isin(teams_ok) & sched["away_abbreviation"].isin(teams_ok)]
    sched["gid"] = sched["game_id"].astype(str)
    sched["et"] = sched["date"].map(_et)
    sched = sched.sort_values("et")
    first = sched["et"].min().normalize()
    monday0 = first - pd.Timedelta(days=first.weekday())
    sched["week"] = ((sched["et"].dt.normalize() - monday0).dt.days // 7 + 1).astype(int)
    week_of = dict(zip(sched["gid"], sched["week"]))
    # day ordinal: the scoreboard and every season-to-date pool go day by day
    sched["day"] = ((sched["et"].dt.normalize() - first).dt.days + 1).astype(int)
    day_of = dict(zip(sched["gid"], sched["day"]))
    day_label = {int(d): _day_label(e, t) for d, e, t in zip(sched["day"], sched["et"], sched["season_type"])}
    stype = dict(zip(sched["gid"], sched["season_type"]))
    gid_of = {g: f"{season}_{w:02d}_{g}" for g, w in week_of.items()}

    # team colours and names
    T = {}
    for _, r in tb.drop_duplicates("team_abbreviation").iterrows():
        a = r["team_abbreviation"]
        if a in teams_ok:
            T[a] = {"city": r["team_location"], "name": r["team_name"], "color": "#" + str(r["team_color"] or "555555"),
                    "alt": "#" + str(r["team_alternate_color"] or "999999")}
    for _, r in sched.drop_duplicates("home_abbreviation").iterrows():
        a = r["home_abbreviation"]
        T.setdefault(a, {"city": r["home_location"], "name": r["home_name"], "color": "#" + str(r["home_color"] or "555555"),
                         "alt": "#" + str(r["home_alternate_color"] or "999999")})

    tb = tb[tb["season_type"].isin(TYPES) & tb["team_abbreviation"].isin(teams_ok)].copy()
    tb = tb[tb["game_id"].astype(str).isin(week_of)]
    pbp = pbp[pbp["game_id"].astype(str).isin(week_of)].copy()
    pbp["gid"] = pbp["game_id"].astype(str)
    maxp = pbp.groupby("gid")["period_number"].max()
    minutes = (48 + 5 * (maxp - 4).clip(lower=0)).to_dict()
    tg = st.team_games(tb, minutes)
    # keep games with both teams' rows
    both = tg.groupby("game_id")["team"].transform("size") == 2
    tg = tg[both].reset_index(drop=True)
    tg["week"] = tg["game_id"].map(week_of).astype(int)
    tg["day"] = tg["game_id"].map(day_of).astype(int)
    tg = tg.sort_values(["week", "date", "game_id", "home"]).reset_index(drop=True)
    played = set(tg["game_id"])
    pg = st.player_games(pb[pb["game_id"].astype(str).isin(played)], tg)
    pg["week"] = pg["game_id"].map(week_of).astype(int)
    pg["day"] = pg["game_id"].map(day_of).astype(int)
    pg["date_et"] = pg["game_id"].map(dict(zip(sched["gid"], sched["et"].dt.strftime("%Y-%m-%d"))))
    pg = pg.reset_index(drop=True)

    names = {a: v["name"] for a, v in T.items()}
    the = {a: "the " + n for a, n in names.items()}
    weeks_arr = tg["day"].to_numpy()

    # season-to-date percentiles for team-games
    keys = dict(st.all_team_keys())
    keys.update(EXTRA_KEYS)
    TP, MED = {}, {}
    for k, d in keys.items():
        if k in tg:
            vals = tg[k].to_numpy(dtype=float)
            if d:
                TP[k] = season_to_date_percentiles(vals, weeks_arr, d > 0)
                MED[k] = season_to_date_stats(vals, weeks_arr)
    row_of = {(r.game_id, r.team): i for i, r in enumerate(tg[["game_id", "team"]].itertuples())}

    # player percentiles: qualified player-games only
    PP, PMED = {}, {}
    qual = (pg["mp"] >= st.MIN_MINUTES).to_numpy()
    for k, _, _, d, q in st.BOX:
        if not d:
            continue
        v = pg[k].to_numpy(dtype=float).copy()
        mask = qual.copy()
        if q:
            mask &= (pg[q[0]] >= q[1]).to_numpy()
        v[~mask] = np.nan
        PP[k] = season_to_date_percentiles(v, pg["day"].to_numpy(), d > 0)
        PMED[k] = season_to_date_stats(v, pg["day"].to_numpy())

    # league context
    S_all = st.season(tg)
    lgsum = tg[st.BASE].sum()
    lg = {"ppp": lgsum["pts"] / lgsum["poss"], "efg": (lgsum["fgm"] + 0.5 * lgsum["fg3m"]) / lgsum["fga"],
          "tov_pct": lgsum["tov"] / (lgsum["fga"] + 0.44 * lgsum["fta"] + lgsum["tov"]),
          "orb_pct": lgsum["orb"] / (lgsum["orb"] + lgsum["drb"]), "ftm_fga": lgsum["ftm"] / lgsum["fga"],
          "fg3": lgsum["fg3m"] / lgsum["fg3a"]}
    # pregame context by week: season table from earlier weeks
    pre_by_week = {}
    for w in sorted(tg["day"].unique()):
        prior = tg[tg["day"] < w]
        if len(prior) and prior.groupby("team").size().min() >= 3 and prior["team"].nunique() == len(teams_ok):
            P = st.season(prior)
            pre_by_week[w] = (P, P["ortg"].rank(ascending=False, method="min").astype(int))
    # luck model: 3-point and free-throw shooting regressed to normal
    ft_season = S_all["ft_pct"]
    tg["xpts"] = tg["pts"] - 3 * (tg["fg3m"] - tg["fg3a"] * lg["fg3"]) - (tg["ftm"] - tg["fta"] * tg["team"].map(ft_season))
    xo = tg.set_index(["game_id", "team"])["xpts"]
    tg["o_xpts"] = [xo.get((g, o)) for g, o in zip(tg["game_id"], tg["opp"])]
    lp = {"three": season_to_date_percentiles((3 * (tg["fg3m"] - tg["fg3a"] * lg["fg3"])).to_numpy(dtype=float), weeks_arr, True),
          "ft": season_to_date_percentiles((tg["ftm"] - tg["fta"] * tg["team"].map(ft_season)).to_numpy(dtype=float), weeks_arr, True)}
    luck_sd = float(np.std((tg["pts"] - tg["o_pts"]) - (tg["xpts"] - tg["o_xpts"]))) or 8.0
    sigma = flow.fit_sigma(pbp)
    tg["_w"] = (tg["pts"] > tg["o_pts"]).astype(int)
    tg["_l"] = (tg["pts"] < tg["o_pts"]).astype(int)
    form = recent_form(tg, "team", "day", "_w", "_l", "pts", "o_pts", poss="poss")
    # standings as they stood after each day, for the game pages
    st_rows = [{"team": r["team"], "win": r["pts"] > r["o_pts"], "diff": r["pts"] - r["o_pts"], "day": r["day"]}
               for _, r in tg[tg["game_id"].map(lambda g: stype.get(g, 2) == 2)].iterrows()]
    st_day = {}
    def stand_on(dy):
        if dy not in st_day:
            st_day[dy] = nba_standings([r for r in st_rows if r["day"] <= dy])
        return st_day[dy]

    notable = _notable(tg, pg, weeks_arr, day_label)
    pbp_by = dict(tuple(pbp.groupby("gid")))
    sched_by = sched.set_index("gid")
    by_week = {}
    box_cols = []
    for k, l, f, d, q in st.BOX:
        box_cols.append({"label": l, "fmt": f})

    fp_day = {}  # season fingerprints through each day, for the game pages' "season" view
    for gid in sorted(played, key=lambda g: (week_of[g], g)):
        s = sched_by.loc[gid]
        away, home = s["away_abbreviation"], s["home_abbreviation"]
        teams = [away, home]
        idx = [row_of.get((gid, t)) for t in teams]
        if None in idx:
            continue
        score = [int(tg.at[idx[0], "pts"]), int(tg.at[idx[1], "pts"])]
        wk, dy = week_of[gid], day_of[gid]
        gp = pbp_by.get(gid)
        wp, top, total, fl = [], [], 2880, {}
        if gp is not None and len(gp) > 20:
            wp, swings, total = flow.series(gp, sigma)
            top = [{"team": home if x["home"] else away, "v": x["v"], "x": x["x"], "clock": flow.clock_label(x["q"], x["clock"]),
                    "sit": x["score"], "desc": x["desc"]} for x in swings]
            m = (gp["home_score"] - gp["away_score"]).to_numpy()
            win_home = score[1] > score[0]
            fl = {"comeback": int(max(0, -(m.min() if win_home else -m.max()))),
                  "blew": int(max(0, (-m.min()) if win_home else m.max()))}
        et = s["et"]
        game = {
            "id": gid_of[gid], "sport": "nba", "season": season, "week": wk, "week_label": day_label[dy], "day": et.strftime("%Y-%m-%d"),
            "date": et.strftime("%Y-%m-%d"), "teams": teams, "score": score,
            "venue": None if pd.isna(s.get("venue_full_name")) else s["venue_full_name"],
            "ot": bool(total > 2880), "periods": {"n": 4, "len": 720, "ot": 300, "total": total},
            "wp": wp, "top": {"wp": top}, "fourth": [],
            "variants": {"all": _game_variant(tg, pg, TP, MED, PP, PMED, idx, teams, gid, dy, box_cols)},
            "story": _story(tg, pg, PP, TP, idx, teams, score, the, gid, dy, lg, pre_by_week, fl, names),
            "luck": _luck(tg, TP, lp, idx, teams, luck_sd, lg, ft_season),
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
    waiting = {}
    for g, s in sched_by.iterrows():
        if g not in played and now - pd.Timedelta(days=4) < s["et"] < now:
            waiting.setdefault(s["et"].strftime("%Y-%m-%d"), set()).add(g)
    live = _live_finals(waiting) if waiting else {}
    days = {}
    for g, s in sched_by.iterrows():
        final = g in played or g in live
        sc = {}
        if g in live:
            sc = {"away_score": live[g][0], "home_score": live[g][1]}
        elif final:
            i0, i1 = row_of[(g, s["away_abbreviation"])], row_of[(g, s["home_abbreviation"])]
            sc = {"away_score": int(tg.at[i0, "pts"]), "home_score": int(tg.at[i1, "pts"])}
        et = s["et"]
        days.setdefault(s["et"].strftime("%Y-%m-%d"), []).append({
            "id": gid_of[g], "date": et.strftime("%Y-%m-%d"), "time": et.strftime("%H:%M"), "iso": et.isoformat(),
            "away": s["away_abbreviation"], "home": s["home_abbreviation"],
            "away_score": sc.get("away_score"), "home_score": sc.get("home_score"),
            "ot": live[g][2] if g in live else bool(final and minutes.get(g, 48) > 48), "status": "final" if final else "scheduled",
            "stats": g in played, "preview": (not final) and et <= horizon and et >= now - pd.Timedelta(hours=6),
            "spread": None, "total": None,
            "venue": None if pd.isna(s.get("venue_full_name")) else s["venue_full_name"],
        })
    for d in days:
        days[d].sort(key=lambda x: x["iso"])
    preds, model_rec, fit = _predictions(season, sched_by, days, day_of, cache_dir, teams_ok, pg)
    for d in days.values():
        for g in d:
            p = preds.get(g["id"])
            if p:
                g["proj"] = {"a": p["a"], "h": p["h"], "wp_h": p["wp_h"]}
    dl = _day_leaders(pg, gid_of)
    reg = tg[tg["game_id"].map(lambda g: stype.get(g, 2) == 2)]
    stand = nba_standings([{"team": r["team"], "win": r["pts"] > r["o_pts"], "diff": r["pts"] - r["o_pts"]} for _, r in reg.iterrows()])
    for t_, s_ in stand.items():
        if t_ in T:
            T[t_]["st"] = s_
    idx = {
        "sport": "nba", "season": season, "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "current_day": _current_day(days), "teams": T, "has_teams": True, "bundled": True,
        "days": [{"date": d, "label": _day_label(pd.Timestamp(d), max(stype.get(x["id"].split("_")[-1], 2) for x in days[d]), True),
                  "short": pd.Timestamp(d).strftime("%b %-d"), "dow": pd.Timestamp(d).strftime("%a"),
                  "games": days[d], "leaders": dl.get(d)} for d in sorted(days)],
    }
    S = st.season(tg)
    _top_games(idx, base, sched_by, stype, day_of, fit, S)
    net = lambda s: rank_table((s["nrtg"], True))
    write_json(os.path.join(base, "netrtg.json"), ranks_by_day(tg["date"].unique(), lambda d: net(st.season(tg[tg["date"] < d])), net(S)))
    write_json(os.path.join(base, "index.json"), idx)

    # teams
    R = scout.ranks(S)
    M = scout.matchup_table(S)
    sections = _team_sections(S, R)
    teams_out = {}
    for t in sorted(S.index):
        mine = tg[tg["team"] == t]
        games = [{"game": gid_of[r["game_id"]], "week": int(r["week"]), "date": r["date"], "opp": r["opp"], "home": bool(r["home"]),
                  "us": int(r["pts"]), "them": int(r["o_pts"]), "off": r["ortg"], "def": r["drtg"]} for _, r in mine.iterrows()]
        w_, l_ = int((mine["pts"] > mine["o_pts"]).sum()), int((mine["pts"] < mine["o_pts"]).sum())
        teams_out[t] = {"record": f"{w_}-{l_}", "games": games,
                        "fp": {"all": scout.season_fingerprint(S, t)},
                        "report": scout.scouting(S, R, M, t, the, names),
                        "sections": {"all": sections[t]}}
    through = tg["date"].max()
    write_json(os.path.join(base, "teams.json"), {"through": pd.Timestamp(through).strftime("%b %-d"), "teams": teams_out})
    _recent(base, tg, pg, sections)

    pv = {}
    for wk in days.values():
        for g in wk:
            if g["preview"] and g["away"] in S.index and g["home"] in S.index:
                a_, h_ = g["away"], g["home"]
                said = set()
                pv[g["id"]] = {a_: scout.preview(S, R, a_, h_, the, said), h_: scout.preview(S, R, h_, a_, the, said),
                               "form": {t: form(t, day_of[g["id"].split("_")[-1]]) for t in (a_, h_)}}
            if g["id"] in preds:
                pv.setdefault(g["id"], {})["pred"] = preds[g["id"]]
    pv["_model"] = model_rec
    write_json(os.path.join(base, "previews.json"), pv)

    _players(base, pg, PP, tg, gid_of, box_cols)
    print(f"nba {season}: {len(sched)} games, {len(played)} with stats, {len(live)} more final")


PRED_LAM, PRED_FADE, PRED_HALF = 8, 0.6, 60  # half-life in days: recent games count more
AV_SHRINK = 150    # minutes of replacement-level play mixed into each player's rate
AV_REPL = 6.0      # Game Score per 36 of a replacement player
AV_MIN_MPG, AV_MIN_G = 10, 3


INJ_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries"
INJ_AV = {"Out": 0.0, "Doubtful": 0.25, "Questionable": 0.6, "Day-To-Day": 0.6, "Probable": 0.9}


def _injuries(cache_dir):
    """ESPN's current NBA injury report: {pid: (status, detail, return date)}.
    Cached for an hour; missing (offline) -> {}."""
    path = os.path.join(cache_dir, "nba", "injuries_live.json")
    try:
        if not os.path.exists(path) or time.time() - os.path.getmtime(path) > 3600:
            req = urllib.request.Request(INJ_URL, headers={"User-Agent": "box-score-lab"})
            with urllib.request.urlopen(req, timeout=20) as r:
                data = r.read()
            with open(path + ".part", "wb") as fh:
                fh.write(data)
            os.replace(path + ".part", path)
        with open(path) as fh:
            d = json.load(fh)
    except Exception as e:
        print("no NBA injury report -", e)
        return {}
    out = {}
    for t in d.get("injuries", []):
        for x in t.get("injuries", []):
            a = x.get("athlete", {})
            href = next((l["href"] for l in a.get("links", []) if "/id/" in l.get("href", "")), "")
            pid = href.split("/id/")[1].split("/")[0] if href else None
            det = x.get("details") or {}
            if pid:
                out[pid] = (x.get("status"), " ".join(v for v in (det.get("side"), det.get("type")) if v and v != "Not Specified"),
                            det.get("returnDate"))
    return out


def _availability(pg, sched_by, upcoming_days, inj=None):
    """Per team-game: value of who played minus value of who usually plays.

    A player's value is his Game Score per 36 above replacement, shrunk toward
    replacement when his minutes are few, times his minutes per game; it uses
    only games before the one being rated. "Usually plays" is a recency-weighted
    share of the team's earlier games, so a player out for weeks has mostly
    left the ratings already and a fresh absence counts in full. For upcoming
    games availability is inferred from the box scores: missed the team's last
    two games (or last played for another team) -> out; missed only the last
    one -> half.
    Returns ({(gid, team): points}, {(day, team): [players]})."""
    pg = pg[pg["mp"] > 0].sort_values(["date_et", "game_id"])
    tot = {}       # pid -> [gmsc, mp, games]
    hist = {}      # team -> list of (date, set of pids)
    last_team = {}  # pid -> (date, team)
    came_from = {}  # (pid, new team) -> old team
    name = dict(zip(pg["pid"], pg["name"]))

    def value(p):
        g, m, n = tot.get(p, (0.0, 0.0, 0))
        if n < AV_MIN_G or m / n < AV_MIN_MPG:
            return 0.0
        per36 = 36 * (g + AV_REPL * AV_SHRINK / 36) / (m + AV_SHRINK)
        return max(0.0, per36 - AV_REPL) * (m / n) / 36

    def share(team, now):
        # weighted like the team ratings, so "usual" means the lineups the
        # ratings were built from
        h = hist.get(team, [])
        if not h:
            return {}
        sh, W = {}, 0.0
        for dd, ps in h:
            w = 0.5 ** ((now - dd) / PRED_HALF)
            W += w
            for p in ps:
                sh[p] = sh.get(p, 0.0) + w
        return {p: v / W for p, v in sh.items()}

    def day_n(d):
        return pd.Timestamp(d).toordinal()

    feat = {}
    by_date = {d: sub for d, sub in pg.groupby("date_et", sort=True)}

    def upcoming(day):
        out = {}
        for team in sorted({t for (dd, t) in upcoming_days if dd == day}):
            h = hist.get(team, [])
            if not h:
                continue
            sh = share(team, day_n(day))
            last = h[-1][1]
            prev = h[-2][1] if len(h) > 1 else set()
            f, who = 0.0, []
            for p, s_ in sh.items():
                v = value(p)
                if v <= 0:
                    continue
                lt = last_team.get(p)
                rep = (inj or {}).get(p)
                if rep and rep[0] in INJ_AV and rep[2] and day >= rep[2]:
                    rep = None if day > rep[2] else (rep[0] if rep[0] != "Out" else "Day-To-Day", rep[1], rep[2])  # expected back
                if lt and lt[1] != team:
                    av, why = 0.0, "now with " + lt[1]
                elif rep and rep[0] in INJ_AV:
                    av = INJ_AV[rep[0]]
                    why = rep[0] + (f" ({rep[1].lower()})" if rep[1] else "") + (f", expected back {pd.Timestamp(rep[2]).strftime('%b %-d')}" if rep[2] and rep[0] == "Out" else "")
                elif p in last:
                    # in and out of the lineup lately: no surer than usual
                    av, why = (1.0 if all(p in ps for _, ps in h[-3:]) else max(s_, 0.8)), None
                elif p in prev:
                    av, why = (0.8, "missed last game, not on injury report") if inj else (0.5, "missed last game")
                else:
                    miss = 0
                    for _, ps in reversed(h):
                        if p in ps:
                            break
                        miss += 1
                    # with a report, someone missing games but not listed is
                    # usually out of the rotation rather than hurt
                    av, why = (0.3, f"missed last {miss} games, not on injury report") if inj else (0.0, f"missed last {miss} games")
                f += v * (av - s_)
                if not why and av - s_ >= 0.3 and v * (av - s_) >= 0.4:
                    fr = came_from.get((p, team))
                    why = f"joined from {fr}" if fr else "back in the lineup"
                if why and abs(v * (s_ - av)) >= 0.4:
                    who.append({"pid": p, "name": name.get(p, p), "value": round(v * (s_ - av), 2), "status": why})
            out[team] = (f, sorted(who, key=lambda x: -abs(x["value"]))[:6])
        return out

    upc = {}
    pending = sorted({d for d, _ in upcoming_days})
    for d, sub in by_date.items():
        while pending and pending[0] <= d:
            upc[pending[0]] = upcoming(pending.pop(0))
        # rate today's games before learning from them
        for (gid, team), gp in sub.groupby(["game_id", "team"]):
            sh = share(team, day_n(d))
            ps = set(gp["pid"])
            f = sum(value(p) * ((p in ps) - s_) for p, s_ in sh.items())
            f += sum(value(p) for p in ps if p not in sh)  # arrivals: played before, but not here
            feat[(gid, team)] = f
        for (gid, team), gp in sub.groupby(["game_id", "team"]):
            hist.setdefault(team, []).append((day_n(d), set(gp["pid"])))
        for _, r in sub.iterrows():
            t = tot.setdefault(r["pid"], [0.0, 0.0, 0])
            t[0] += float(r["gmsc"]); t[1] += float(r["mp"]); t[2] += 1
            lt = last_team.get(r["pid"])
            if lt and lt[1] != r["team"]:
                came_from[(r["pid"], r["team"])] = lt[1]
            last_team[r["pid"]] = (d, r["team"])
    for d in pending:
        upc[d] = upcoming(d)
    return feat, {(d, t): v for d, m in upc.items() for t, v in m.items()}


def _played_frame(sched_df, finals, day_of):
    rows = []
    for gid, (hs, as_) in finals.items():
        s = sched_df.loc[gid]
        rows.append({"gid": gid, "period": day_of[gid], "home": s["home_abbreviation"], "away": s["away_abbreviation"], "hs": float(hs), "as_": float(as_),
                     "neutral": bool(s.get("neutral_site")) if pd.notna(s.get("neutral_site")) else False})
    return pd.DataFrame(rows, columns=["gid", "period", "home", "away", "hs", "as_", "neutral"])


def _predictions(season, sched_by, days, day_of, cache_dir, teams_ok, pg):
    """Projected scores for previewable games (see pipeline/predict.py)."""
    finals = {g["id"].split("_")[-1]: (g["home_score"], g["away_score"]) for d in days.values() for g in d if g["status"] == "final"}
    played = _played_frame(sched_by, finals, day_of)
    prior = None
    prev = os.path.join(cache_dir, "nba", f"schedule_{season - 1}.parquet")
    if os.path.exists(prev):
        ps = pd.read_parquet(prev)
        ps = ps[ps["season_type"].isin(TYPES) & ps["status_type_completed"].astype(bool)]
        if len(ps):
            ps = ps.assign(gid=ps["game_id"].astype(str)).set_index("gid")
            ps["et"] = ps["date"].map(_et)
            d0 = ps["et"].min().normalize()
            pd_of = {g: int((e.normalize() - d0).days) for g, e in ps["et"].items()}
            prior = predict.Model(_played_frame(ps, {g: (r["home_score"], r["away_score"]) for g, r in ps.iterrows()}, pd_of),
                                  PRED_LAM).as_prior(PRED_FADE)
    up = [{"id": g["id"], "day": g["date"], "home": g["home"], "away": g["away"],
           "neutral": bool(sched_by.loc[g["id"].split("_")[-1]].get("neutral_site")) if pd.notna(sched_by.loc[g["id"].split("_")[-1]].get("neutral_site")) else False}
          for d in days.values() for g in d if g["preview"]]
    up = pd.DataFrame(up, columns=["id", "day", "home", "away", "neutral"])
    inj = _injuries(cache_dir) if len(up) else {}
    feat, upc = _availability(pg, sched_by, {(r["day"], t) for _, r in up.iterrows() for t in (r["home"], r["away"])}, inj)
    played["f_avail_h"] = [feat.get((g, t), 0.0) for g, t in zip(played["gid"], played["home"])]
    played["f_avail_a"] = [feat.get((g, t), 0.0) for g, t in zip(played["gid"], played["away"])]
    up["f_avail_h"] = [upc.get((d, t), (0.0, []))[0] for d, t in zip(up["day"], up["home"])]
    up["f_avail_a"] = [upc.get((d, t), (0.0, []))[0] for d, t in zip(up["day"], up["away"])]
    preds, rec = predict.build(played, up, PRED_LAM, 10, prior=prior, rank_pool=set(teams_ok), half=PRED_HALF, features=("avail",))
    k = (rec.get("avail") or {}).get("coef", {}).get("avail", 0.0)
    for _, r in up.iterrows():
        p = preds.get(r["id"])
        if p:
            p["out"] = [{**w, "team": t, "pts": round(w["value"] * k, 1)} for t in (r["home"], r["away"])
                        for w in upc.get((r["day"], t), (0, []))[1] if abs(w["value"] * k) >= 0.3]
    return preds, rec, top_games.Fit(played, prior, PRED_LAM, PRED_HALF, None, set(teams_ok), rec["sd"])


def _top_games(idx, base, sched_by, stype, day_of, fit, S):
    """The best games and biggest playoff games of each day (pipeline/top_games.py)."""
    raw = lambda g: g["id"].split("_")[-1]
    every = [g for d in idx["days"] for g in d["games"]]
    note = sched_by["notes_headline"].fillna("").to_dict() if "notes_headline" in sched_by else {}
    # the NBA Cup final is the one game that doesn't count in the standings
    reg = [g for g in every if stype.get(raw(g), 2) == 2 and not ("NBA Cup" in note.get(raw(g), "") and note[raw(g)].endswith(("Championship", "Final")))]
    race = races.NBARace([{"id": g["id"], "period": day_of[raw(g)], "home": g["home"], "away": g["away"], "hs": g["home_score"], "as_": g["away_score"]}
                          for g in reg], sorted(t for ts in races.NBA_CONF.values() for t in ts), fit.sd)
    rounds = {}
    for g in every:
        if stype.get(raw(g)) == 3:
            label = note.get(raw(g), "").split(" - ")[0]
            n = 4 if "NBA Finals" in label else 3 if "Conf" in label or "Finals" in label else 2 if "Semi" in label else 1
            rounds[g["id"]] = (n, label.replace("1st Round", "first round").replace("Semifinals", "semifinals") or "Playoffs")
    post = top_games.series([g for g in every if g["id"] in rounds], rounds)
    for g in every:
        if stype.get(raw(g)) == 5:
            n = note.get(raw(g), "")
            w, t = (0.8, "Play-in · The winner takes the 8th seed, the loser is out") if "8th Seed" in n else \
                (0.6, "Play-in · The winner takes the 7th seed") if "7th Place" in n else (0.4, "Play-in · The loser is out") if "9th Place" in n else (0.5, "Play-in game")
            post[g["id"]] = (w, t, t)
    guide = top_games.annotate(idx, base, fit, race, post, period_of=lambda d: day_of[raw(d["games"][0])],
                               quality=top_games.Quality(S["nrtg"].dropna().to_dict(), "Net rating", lambda v: top_games.signed(v, 1)))
    write_json(os.path.join(base, "rooting.json"), guide)


def _range(games):
    ds = sorted(g["date"] for g in games)
    a, b = pd.Timestamp(ds[0]), pd.Timestamp(ds[-1])
    return f"{a.strftime('%b %-d')}–{b.strftime('%b %-d') if a.month != b.month else b.strftime('%-d')}" if a != b else a.strftime("%b %-d")


def _day_label(ts, stype, long=False):
    d = ts.strftime("%A, %B %-d" if long else "%b %-d")
    return {3: f"Playoffs · {d}", 5: f"Play-In · {d}"}.get(int(stype), d)


def _current_day(days):
    """Today if there are games today; otherwise the latest day with a final
    (or the first day of the season before it starts)."""
    ds = sorted(days)
    if not ds:
        return None
    today = pd.Timestamp.now(tz="America/New_York").strftime("%Y-%m-%d")
    if today in days:
        return today
    done = [d for d in ds if d <= today and any(g["status"] == "final" for g in days[d])]
    return done[-1] if done else ds[0]


# --- game pieces -------------------------------------------------------------
def _rows(tg, TP, MED, idx, cat, week):
    rows = []
    for key, label, indent, fmt, d in cat:
        cells = [_cell(tg.at[i, key], TP[key][i] if (d and key in TP) else None) for i in idx]
        row = {"label": label, "indent": indent, "fmt": fmt, "cells": cells}
        if d and key in MED:
            row["med"], row["n"] = MED[key].get(week, (None, 0))
        rows.append(row)
    return rows


def _game_variant(tg, pg, TP, MED, PP, PMED, idx, teams, gid, week, box_cols):
    sub = pg[pg["game_id"] == gid].copy()
    sub["_t"] = sub["team"].map({teams[0]: 0, teams[1]: 1})
    sub = sub.sort_values(["_t", "starter", "mp"], ascending=[True, False, False])
    cols = []
    for (k, l, f, d, q), c in zip(st.BOX, box_cols):
        c = dict(c)
        if k in PMED:
            c["med"], c["n"] = PMED[k].get(week, (None, 0))
        cols.append(c)
    rows = []
    for i, r in sub.iterrows():
        rows.append({"pid": r["pid"], "name": r["name"], "team": r["team"], "starter": bool(r["starter"]),
                     "q": bool(r["mp"] >= st.MIN_MINUTES),
                     "cells": [_cell(r[k], PP[k][i] if k in PP else None) for k, _, _, _, _ in st.BOX]})
    pct = {k: TP[k] for k in TP}
    return {
        "team_sections": [
            {"id": "factors", "title": "Four Factors", "rows": _rows(tg, TP, MED, idx, st.FOUR_FACTORS, week),
             "note": "Dean Oliver's four factors: shooting (eFG%), offensive rebounding, getting to the line (free throw attempts per field goal attempt) and turnovers (per possession). Together they explain almost all of the gap between two teams' efficiency."},
            {"id": "teamstats", "title": "Team Stats", "rows": _rows(tg, TP, MED, idx, st.TEAM_STATS, week),
             "note": "ORTG and DRTG are points scored and allowed per 100 possessions; NRTG is the difference. PACE is possessions per 48 minutes (not shaded: neither is better). eFG% counts a three as 1.5 makes."},
            {"id": "scoring", "title": "Scoring & Defense", "rows": _rows(tg, TP, MED, idx, st.SCORING, week),
             "note": "3PA Rate is the share of shots taken from three (not shaded). DREB% is the share of the opponent's misses rebounded."},
        ],
        "breakdowns": [],
        "players": {"box": {"columns": cols, "rows": rows,
                            "note": f"Shaded only for players with {st.MIN_MINUTES}+ minutes (shooting percentages also need 5 field goal attempts, 3 three-point attempts or 3 free throw attempts), compared with every such player-game this season. MIN, FGA, 3PA and USG% are not shaded: more isn't better or worse. USG% is the share of team possessions a player used (shots, free throws and turnovers) while on the floor."}},
        "fp": scout.game_fingerprint(tg, pct, idx),
    }


def _star(pg, PP, gid, team):
    sub = pg[(pg["game_id"] == gid) & (pg["team"] == team)].sort_values("pts", ascending=False)
    out = {}
    if len(sub):
        r = sub.iloc[0]
        out["star"] = {"name": r["name"], "pts": r["pts"], "fgm": r["fgm"], "fga": r["fga"], "ts": _num(r["ts"]), "ast": r["ast"],
                       "p_pts": PP["pts"][r.name], "p_ts": PP["ts"][r.name]}
    if len(sub) > 1 and sub.iloc[1]["pts"] >= 15:
        r = sub.iloc[1]
        out["support"] = {"name": r["name"], "pts": r["pts"], "ast": r["ast"], "p_pts": PP["pts"][r.name]}
    return out


def _story(tg, pg, PP, TP, idx, teams, score, the, gid, week, lg, pre_by_week, fl, names):
    R = {}
    for k, t in enumerate(teams):
        i = idx[k]
        r = tg.loc[i].to_dict()
        p = {key: TP[key][i] for key in TP}
        pre, pre_rank = {}, None
        if week in pre_by_week:
            P, rk = pre_by_week[week]
            if t in P.index:
                pre = {"ortg": float(P.at[t, "ortg"]), "fg3_pct": float(P.at[t, "fg3_pct"])}
                pre.update({"p_" + c: round(float((P[c] < P.at[t, c]).sum()) / max(1, len(P) - 1) * 100) for c in ("ortg", "fg3_pct")})
                pre_rank = int(rk[t])
        R[t] = {"name": the[t], "r": r, "p": p, "pre": pre, "pre_rank": pre_rank, "lg": lg, "won": score[k] > score[1 - k], **_star(pg, PP, gid, t)}
    a, h = teams
    order = [a, h] if score[0] >= score[1] else [h, a]
    opp = {a: h, h: a}
    used, said = set(), set()  # quotes and phrasings already used in this game

    def item(write, t, side):
        x = write(R[t], R[opp[t]], Voice(gid + t + side, said))
        q = story.quote(x.pop("keys"), gid + t + side, used)
        used.add(q)
        return {**x, "quote": q}

    return {"key": story.key_story(R, names, score, fl, Voice(gid + "k", said)),
            "offense": [item(story.offense, t, "o") for t in order],
            "defense": [item(story.defense, t, "d") for t in order]}


def _luck(tg, TP, lp, idx, teams, sd, lg, ft_season):
    out = {"expected": [], "teams": [], "facts": []}
    said = set()
    for k, i in enumerate(idx):
        r = tg.loc[i]
        out["expected"].append(round(float(r["xpts"]), 1))
        three = 3 * (r["fg3m"] - r["fg3a"] * lg["fg3"])
        ft = r["ftm"] - r["fta"] * ft_season[r["team"]]
        fs = []
        say = Voice(f"{r['game_id']}{r['team']}luck", said)
        if abs(three) >= 6 or abs(ft) >= 3:
            big, what = (three, "threes") if abs(three) >= abs(ft) else (ft, "free throws")
            how = (["got a gift from the shooting gods", "ran hot", "had the bounces go their way"] if big > 0 else ["ran cold", "got no favors from the rim", "left points out there"])
            f = f"{say.pick(how)}: their {what} were worth about {abs(round(big))} points {'more' if big > 0 else 'fewer'} than expected"
            other, ow = (ft, "free throws") if what == "threes" else (three, "threes")
            if abs(other) >= 3:
                f += f", {'and' if other * big > 0 else 'though'} the {ow} {'added' if other > 0 else 'cost them'} another {abs(round(other))}" if other * big > 0 else f", though the {ow} {'gave back' if other > 0 else 'took back'} {abs(round(other))}"
        else:
            f = say.pick(["shot about the way you'd expect, so luck had little to do with their score", "got what their shots deserved", "had no real shooting luck either way", "shot close to the usual percentages, no breaks in either direction"])
        if r["fg3a"]:
            fs += [stat("3PT", f"{int(r['fg3m'])}/{int(r['fg3a'])}", "text", TP["fg3_pct"][i]), stat("3PT luck", float(three), "signed1", lp["three"][i])]
        if r["fta"]:
            fs += [stat("FT", f"{int(r['ftm'])}/{int(r['fta'])}", "text", TP["ft_pct"][i]), stat("FT luck", float(ft), "signed1", lp["ft"][i])]
        out["facts"].append({"text": f, "stats": [x for x in fs if x]})
    m = out["expected"][0] - out["expected"][1]
    phi = lambda x: 0.5 * (1 + math.erf(x / math.sqrt(2)))
    out["win_prob"] = [round(phi(m / sd), 3), round(phi(-m / sd), 3)]
    return out


TEAM_NOTABLE = [("ortg", "offensive rating", "num1", 1, "offense"), ("efg", "effective FG%", "pct1", 1, "offense"),
                ("fg3m", "threes made", "int", 1, "team"), ("ast", "assists", "int", 1, "team"),
                ("drtg", "defensive rating", "num1", -1, "defense")]
PLAYER_NOTABLE = [("pts", "points", "int"), ("gmsc", "Game Score", "num1"), ("ast", "assists", "int"), ("trb", "rebounds", "int"),
                  ("blk", "blocks", "int"), ("fg3m", "threes", "int")]


def _notable(tg, pg, weeks, day_label):
    out = {}
    last = weeks.max()
    for key, label, fmt, d, unit in TEAM_NOTABLE:
        best, n = season_to_date_rank(tg[key].to_numpy(dtype=float), weeks, d > 0)
        for i, r in tg.iterrows():
            if n[i] >= 40 and best[i] == 1:
                text = (f"Best {label} by any {unit} this season" if unit != "team" else f"Most {label} by any team this season")
                out.setdefault(r["game_id"], []).append({"pri": 2, "team": r["team"], "v": r[key], "fmt": fmt, "good": True,
                                                         "text": text + (f" (through {day_label[int(r['day'])]})" if r["day"] < last else "")})
    pw = pg["day"].to_numpy()
    for key, label, fmt in PLAYER_NOTABLE:
        rk, n = season_to_date_rank(pg[key].to_numpy(dtype=float), pw, True)
        for i, r in pg.iterrows():
            if rk[i] is not None and rk[i] <= 3 and n[i] >= 200 and r[key] > 0:
                place = "the most" if rk[i] == 1 else f"the {story.ordinal(rk[i])}-most"
                if key == "gmsc":
                    place = "the best" if rk[i] == 1 else f"the {story.ordinal(rk[i])}-best"
                out.setdefault(r["game_id"], []).append({"pri": rk[i] - 1, "team": r["team"], "pid": r["pid"], "v": r[key], "fmt": fmt,
                                                         "good": True, "text": f"{r['name']}: {place} {label} in a game this season"})
    for g in out:
        out[g] = [{k: v for k, v in x.items() if k != "pri"} for x in sorted(out[g], key=lambda x: x["pri"])[:6]]
    return out


# --- season tables -------------------------------------------------------------
SEASON_SECTIONS = [
    # the player box score's columns that make sense for a whole team (no minutes, usage or Carry)
    ("Box Score", [("gmsc_g", "GameSc", "num1", 1), ("efg", "eFG%", "pct1", 1), ("ts", "TS%", "pct1", 1), ("ortg", "ORtg", "num1", 1),
                   ("drtg", "DRtg", "num1", -1), ("pts_g", "PTS", "num1", 1), ("trb_g", "TREB", "num1", 1), ("ast_g", "AST", "num1", 1),
                   ("blk_g", "BLK", "num1", 1), ("stl_g", "STL", "num1", 1), ("fgm_g", "FGM", "num1", 1), ("fga_g", "FGA", "num1", 0),
                   ("fg3m_g", "3PM", "num1", 1), ("fg3a_g", "3PA", "num1", 0), ("ftm_g", "FTM", "num1", 1), ("fta_g", "FTA", "num1", 1),
                   ("fg_pct", "FG%", "pct1", 1), ("fg3_pct", "3P%", "pct1", 1), ("ft_pct", "FT%", "pct1", 1),
                   ("orb_g", "OREB", "num1", 1), ("drb_g", "DREB", "num1", 1), ("tov_g", "TOV", "num1", -1),
                   ("orb_pct", "OREB%", "pct1", 1), ("drb_pct", "DREB%", "pct1", 1), ("ast_rate", "AST%", "pct1", 1),
                   ("blk_pct", "BLK%", "pct1", 1), ("tov_pct", "TOV%", "pct1", -1)]),
    ("Offense", [("ortg", "Offensive Rating", "num1", 1), ("pace", "Pace", "num1", 0), ("efg", "eFG%", "pct1", 1),
                 ("fg_pct", "FG%", "pct1", 1), ("fg3_pct", "3P%", "pct1", 1), ("fg2_pct", "2P%", "pct1", 1),
                 ("ft_pct", "FT%", "pct1", 1), ("ftr", "Free Throw Attempt Rate", "pct1", 1), ("orb_pct", "OREB%", "pct1", 1),
                 ("tov_pct", "TOV%", "pct1", -1), ("fg3_rate", "3PA Rate", "pct1", 0), ("ast_rate", "Assisted FGM", "pct1", 1),
                 ("paint_100", "Paint Points / 100", "num1", 1), ("fb_100", "Fast-Break Points / 100", "num1", 1)]),
    ("Defense", [("drtg", "Defensive Rating", "num1", -1), ("o_efg", "eFG% allowed", "pct1", -1),
                 ("o_fg3_pct", "3P% allowed", "pct1", -1), ("o_fg2_pct", "2P% allowed", "pct1", -1),
                 ("o_ftr", "Free Throw Attempt Rate allowed", "pct1", -1), ("drb_pct", "DREB%", "pct1", 1),
                 ("o_tov_pct", "Opponent TOV%", "pct1", 1), ("o_fg3_rate", "3PA Rate allowed", "pct1", -1),
                 ("o_paint_100", "Paint Points allowed / 100", "num1", -1), ("o_fb_100", "Fast-Break Points allowed / 100", "num1", -1),
                 ("stl_100", "Steals / 100", "num1", 1), ("blk_100", "Blocks / 100", "num1", 1)]),
    ("Overall", [("nrtg", "Net Rating", "signed1", 1)]),
]


def _recent(base, tg, pg, sections):
    """Each team's last 5, 10 and 15 games: team stats, fingerprint, player averages."""
    teams, players = {}, {}
    for n in windows.active(tg.groupby("team").size().tolist()):
        w = tg.groupby("team").tail(n)
        S = st.season(w)
        sec = _team_sections(S, None)
        teams[n] = {t: {"all": windows.pack_cells(sec[t]), "fp": {"all": windows.pack_fp(scout.season_fingerprint(S, t))}} for t in S.index}
        mine = pg[pd.MultiIndex.from_frame(pg[["game_id", "team"]]).isin(pd.MultiIndex.from_frame(w[["game_id", "team"]]))]
        players[n] = {}
        for t, tp in mine.groupby("team"):
            top = tp.groupby("pid")["mp"].sum().nlargest(12).index
            players[n][t] = {}
            for pid in top:
                vals, _, k = _season_row(tp[tp["pid"] == pid])
                players[n][t][pid] = {"box": {"n": k, "v": [vals[c] for c, _, _, _, _ in st.BOX]}}
    windows.write(base, {"all": windows.pack_layout(next(iter(sections.values())))}, teams, players)


def _team_sections(S, R):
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
                if d:
                    c["rank"], c["p"] = int(rank[t]), int(pct[t])
                built[t].append({"key": key, "label": label, "indent": 0, "fmt": fmt, "cell": c})
        for t in S.index:
            out[t].append({"title": title, "rows": built[t]})
    return out


# --- players -------------------------------------------------------------------
def _season_row(sub):
    tot = sub[["mp", "pts", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "orb", "drb", "trb", "ast", "blk", "tov", "stl"]].sum()
    n = len(sub)
    w = sub["mp"].to_numpy()
    wavg = lambda k: float(np.nansum(sub[k].to_numpy() * w) / w.sum()) if w.sum() else None
    r = lambda a, b: tot[a] / tot[b] if tot[b] else None
    vals = {"mp": tot["mp"] / n, "pts": tot["pts"] / n, "fgm": tot["fgm"] / n, "fga": tot["fga"] / n,
            "fg3m": tot["fg3m"] / n, "fg3a": tot["fg3a"] / n, "ftm": tot["ftm"] / n, "fta": tot["fta"] / n,
            "fg_pct": r("fgm", "fga"), "fg3_pct": r("fg3m", "fg3a"), "ft_pct": r("ftm", "fta"),
            "efg": (tot["fgm"] + 0.5 * tot["fg3m"]) / tot["fga"] if tot["fga"] else None,
            "ts": tot["pts"] / (2 * (tot["fga"] + 0.44 * tot["fta"])) if tot["fga"] + tot["fta"] else None,
            "orb": tot["orb"] / n, "drb": tot["drb"] / n, "trb": tot["trb"] / n, "ast": tot["ast"] / n, "blk": tot["blk"] / n, "stl": tot["stl"] / n,
            "tov": tot["tov"] / n, "orb_pct": wavg("orb_pct"), "drb_pct": wavg("drb_pct"), "ast_pct": wavg("ast_pct"),
            "blk_pct": wavg("blk_pct"), "tov_pct": tot["tov"] / (tot["fga"] + 0.44 * tot["fta"] + tot["tov"]) if tot["fga"] + tot["fta"] + tot["tov"] else None,
            "gmsc": sub["gmsc"].mean(), "carry": sub["carry"].mean(), "usg": wavg("usg"),
            # Oliver ratings over the season: points produced per 100 possessions used,
            # and the minutes-weighted defensive rating
            "ortg_p": 100 * sub["pprod"].sum() / sub["poss_used"].sum() if sub["poss_used"].sum() else None,
            "drtg_p": wavg("drtg_p")}
    return vals, tot, n


AVG_FMT = {"int": "num1"}

# Season profile: extra stats beyond the box score (key, label, fmt, direction)
PROFILE_EXTRA = [("ast_tov", "AST/TOV", "num2", 1),
                 ("pts36", "PTS per 36", "num1", 1), ("trb36", "TREB per 36", "num1", 1), ("ast36", "AST per 36", "num1", 1),
                 ("stl36", "STL per 36", "num1", 1), ("blk36", "BLK per 36", "num1", 1),
                 ("fta_rate", "FTA per FGA", "pct1", 1), ("fg3a_rate", "3PA rate", "pct1", 0)]
# Skill wheel: (name, [(stat, direction)], blurb). Each spoke is the average of
# its parts' percentiles, re-ranked among qualified players.
WHEEL = [
    ("Scoring", [("pts", 1), ("pts36", 1)], "How many points: per game and per 36 minutes."),
    ("Efficiency", [("ts", 1), ("efg", 1), ("ortg_p", 1)], "Points per shot and per possession used: TS%, eFG% and offensive rating."),
    ("Shooting", [("fg3m", 1), ("fg3_pct", 1), ("ft_pct", 1)], "Shot-making touch: threes made, 3P% and FT%."),
    ("Creation", [("usg", 1), ("ast_pct", 1), ("fta_rate", 1)], "Making things happen: usage, the share of teammates' baskets assisted and getting to the line."),
    ("Teamwork", [("ast36", 1), ("ast_tov", 1), ("tov_pct", -1)], "Sharing and caring for the ball: assists per 36, assist-to-turnover ratio and turnover rate."),
    ("Rebounding", [("orb_pct", 1), ("drb_pct", 1), ("trb36", 1)], "Share of available offensive and defensive rebounds, and rebounds per 36."),
    ("Defense", [("stl36", 1), ("blk_pct", 1), ("drtg_p", -1)], "Steals per 36, block rate and individual defensive rating."),
    ("Impact", [("gmsc", 1), ("net", 1)], "Overall production: Game Score and individual offensive minus defensive rating."),
]
WHEEL_GROUPS = [("Offense", "#d97706", [0, 1, 2, 3]), ("Teamwork", "#2563eb", [4]), ("Glass & defense", "#059669", [5, 6]),
                ("Overall", "#9333ea", [7])]


def _pct_vs(values, pool, d):
    """Percentile of each value within `pool` (NaN-free), flipped when lower is better."""
    pool = np.sort(pool[~np.isnan(pool)])
    out = []
    for v in values:
        if v is None or (isinstance(v, float) and math.isnan(v)) or not len(pool):
            out.append(None)
            continue
        lo = np.searchsorted(pool, v, "left"); hi = np.searchsorted(pool, v, "right")
        p = 100.0 * (lo + 0.5 * (hi - lo)) / len(pool)
        out.append(round(100 - p if d < 0 else p))
    return out


def _profiles(pg):
    """Season percentiles for every box-score stat plus a skill wheel, for each
    player, compared with every qualified player this season."""
    rows = {}
    for pid, sub in pg.groupby("pid"):
        vals, tot, n = _season_row(sub)
        mp = tot["mp"]
        per36 = lambda k: 36 * tot[k] / mp if mp else None
        poss = sub["poss_used"].sum()
        vals.update({
            "n": n, "ortg": 100 * sub["pprod"].sum() / poss if poss else None,
            "drtg": float(np.nansum(sub["drtg_p"] * sub["mp"]) / mp) if mp else None,
            "ast_tov": tot["ast"] / tot["tov"] if tot["tov"] else (float(tot["ast"]) if tot["ast"] else None),
            "pts36": per36("pts"), "trb36": per36("trb"), "ast36": per36("ast"), "stl36": per36("stl"), "blk36": per36("blk"),
            "fta_rate": tot["fta"] / tot["fga"] if tot["fga"] else None, "fg3a_rate": tot["fg3a"] / tot["fga"] if tot["fga"] else None,
        })
        vals["net"] = vals["ortg"] - vals["drtg"] if vals["ortg"] is not None and vals["drtg"] is not None else None
        rows[pid] = vals
    P = pd.DataFrame(rows).T.apply(pd.to_numeric, errors="coerce")
    need_g = max(1, int(0.35 * P["n"].max()))
    qual = (P["n"] >= need_g) & (P["mp"] >= 15)
    Q = P[qual]
    # a shooting percentage only counts for the pool (and for its own
    # percentile) with real volume behind it
    vol = {"fg3_pct": ("fg3a", 1.0), "ft_pct": ("fta", 1.0), "fg_pct": ("fga", 4.0), "efg": ("fga", 4.0), "ts": ("fga", 4.0)}
    stats = [(k, l, AVG_FMT.get(f, f), d) for k, l, f, d, _ in st.BOX] + PROFILE_EXTRA + [("net", "Net rating", "signed1", 1)]
    PCT = {}
    for k, _, _, d in stats:
        pool = Q[k]
        if k in vol:
            c, m = vol[k]
            pool = pool[Q[c] >= m]
        vals = P[k].astype(float).to_numpy()
        PCT[k] = dict(zip(P.index, _pct_vs(vals, pool.astype(float).to_numpy(), d if d else 1)))
        if k in vol:
            c, m = vol[k]
            for pid in P.index[P[c] < m]:
                PCT[k][pid] = None
    # wheel: average part percentiles, then rank that among qualified players
    raw = {}
    for name, parts, _ in WHEEL:
        raw[name] = {pid: (np.mean(ps) if (ps := [PCT[k][pid] for k, _ in parts if PCT[k][pid] is not None]) else np.nan) for pid in P.index}
    wheel_p = {}
    for name, _, _ in WHEEL:
        arr = np.array([raw[name][pid] for pid in P.index], dtype=float)
        pool = np.array([raw[name][pid] for pid in Q.index], dtype=float)
        wheel_p[name] = dict(zip(P.index, _pct_vs(arr, pool, 1)))
    out = {}
    for pid in P.index:
        r = P.loc[pid]
        out[pid] = {
            "q": bool(qual[pid]), "n": int(r["n"]), "split": len(st.BOX), "pool": int(len(Q)), "need": f"{need_g} games, 15 minutes per game",
            "stats": [{"label": l, "fmt": f, "v": _num(r[k]), "p": PCT[k][pid], **({"vol": True} if d == 0 else {})} for k, l, f, d in stats],
            "wheel": [{"name": name, "p": wheel_p[name][pid], "about": about} for name, _, about in WHEEL],
            "groups": [{"name": g, "color": c, "spokes": s} for g, c, s in WHEEL_GROUPS],
        }
    return out


def _players(base, pg, PP, tg, gid_of, box_cols):
    opp_of = tg.set_index(["game_id", "team"])["opp"]
    date_of = dict(zip(tg["game_id"], tg["date"]))
    logs, index, seasonal = {}, {}, []
    for (pid, team), sub in pg.sort_values(["day", "game_id"]).groupby(["pid", "team"], sort=False):
        info = index.setdefault(pid, {"name": sub["name"].iloc[-1], "pos": sub["pos"].iloc[-1], "teams": []})
        if team not in info["teams"]:
            info["teams"].append(team)
        games = [{"game": gid_of[r["game_id"]], "week": int(r["week"]), "day": int(r["day"]), "date": date_of[r["game_id"]],
                  "opp": opp_of.get((r["game_id"], team)),
                  "cells": [_cell(r[k], PP[k][i] if k in PP else None) for k, _, _, _, _ in st.BOX]} for i, r in sub.iterrows()]
        vals, tot, n = _season_row(sub)
        logs.setdefault(team, {})[pid] = {"box": {"games": games, "season": [{"v": vals[k]} for k, _, _, _, _ in st.BOX]}}
        seasonal.append({"pid": pid, "team": team, "n": n, **{k: vals[k] for k in vals},
                         "fga_tot": tot["fga"], "mp_tot": tot["mp"], "stl": tot["stl"] / n, "usg": sub["usg"].mean()})
    # order teams list by the most recent game
    last_team = pg.sort_values("day").groupby("pid")["team"].last()
    for pid, info in index.items():
        lt = last_team.get(pid)
        if lt in info["teams"]:
            info["teams"] = [t for t in info["teams"] if t != lt] + [lt]
    # traded players: "season" is with one team, "total" (on the latest team) covers all of them
    # "recent" is the player's last 5/10/15 games, whoever they were with
    line = lambda d: [{"v": v[k]} for v in _season_row(d)[:1] for k, _, _, _, _ in st.BOX]
    for pid, sub in pg.sort_values(["day", "game_id"]).groupby("pid", sort=False):
        box = logs[index[pid]["teams"][-1]][pid]["box"]
        if sub["team"].nunique() > 1:
            box["total"] = line(sub)
        box["recent"] = {str(n): line(sub.tail(n)) for n in windows.active([len(sub)])}
    for pid, prof in _profiles(pg).items():
        lt = last_team.get(pid)
        if lt in logs and pid in logs[lt]:
            logs[lt][pid]["profile"] = prof
    for team, players in logs.items():
        write_json(os.path.join(base, "players", f"{team}.json"), players)
    sd = pd.DataFrame(seasonal)
    # one row per player for leaders: combine teams
    agg = pg.groupby("pid")
    L = pd.DataFrame({"n": agg.size(), "mp": agg["mp"].mean(), "pts": agg["pts"].mean(), "ast": agg["ast"].mean(),
                      "trb": agg["trb"].mean(), "blk": agg["blk"].mean(), "stl": agg["stl"].mean(), "gmsc": agg["gmsc"].mean(), "carry": agg["carry"].mean(),
                      "fga": agg["fga"].sum(), "fta": agg["fta"].sum(), "ptot": agg["pts"].sum(),
                      "fg3m": agg["fg3m"].sum(), "fg3a": agg["fg3a"].sum()})
    L["ts"] = L["ptot"] / (2 * (L["fga"] + 0.44 * L["fta"]))
    L["fg3_pct"] = L["fg3m"] / L["fg3a"]
    L["ortg_p"] = 100 * agg["pprod"].sum() / agg["poss_used"].sum()
    L["drtg_p"] = (pg["drtg_p"].fillna(0) * pg["mp"]).groupby(pg["pid"]).sum() / agg["mp"].sum()
    L["usg_w"] = agg["usg"].mean()
    w = pg.assign(_w=pg["mp"])
    for k in ("ast_pct", "orb_pct", "drb_pct", "blk_pct", "usg"):
        L[k] = (w[k].fillna(0) * w["_w"]).groupby(w["pid"]).sum() / w.groupby("pid")["_w"].sum()
    L["team"] = last_team
    need_g = max(1, int(0.35 * L["n"].max()))
    q = L[(L["n"] >= need_g) & (L["mp"] >= 15)]
    def lst(key, label, fmt, extra=None, min_txt=None, low=False):
        d = q if extra is None else q[extra(q)]
        return {"label": label, "fmt": fmt, "min": min_txt or f"{need_g} games, 15 minutes per game",
                "rows": [{"pid": p, "name": index[p]["name"], "team": r["team"], "v": r[key], "n": int(r["n"]), **({"u": 1} if u else {})}
                         for p, r, u in windows.leader_rows(d, key, low, L[(L["n"] >= need_g / 2) & (L["mp"] >= 10)])]}
    shooters = lambda d: d["fga"] >= 8 * d["n"]
    leaders = {
        "Scoring": [lst("pts", "Points per game", "num1"), lst("ts", "True shooting %", "pct1", shooters, f"{need_g} games, 8 FGA per game"),
                    lst("fg3_pct", "3P%", "pct1", lambda d: d["fg3a"] >= 3 * d["n"], f"{need_g} games, 3 3PA per game")],
        "Efficiency": [lst("ortg_p", "Offensive rating", "num1", lambda d: d["usg_w"] >= 0.18, f"{need_g} games, 18% usage"),
                       lst("drtg_p", "Defensive rating", "num1", lambda d: d["mp"] >= 24, f"{need_g} games, 24 minutes per game · lower is better", low=True)],
        "Impact": [lst("gmsc", "Game Score per game", "num1"), lst("carry", "Carry per game", "signed1"), lst("usg", "Usage rate", "pct1")],
        "Playmaking": [lst("ast", "Assists per game", "num1"), lst("ast_pct", "Assist %", "pct1")],
        "Rebounding": [lst("trb", "Rebounds per game", "num1"), lst("orb_pct", "Offensive rebound %", "pct1"),
                       lst("drb_pct", "Defensive rebound %", "pct1")],
        "Defense": [lst("blk", "Blocks per game", "num1"), lst("blk_pct", "Block %", "pct1"), lst("stl", "Steals per game", "num1")],
    }
    season_cols = [{"label": c["label"], "fmt": AVG_FMT.get(c["fmt"], c["fmt"])} for c in box_cols]
    write_json(os.path.join(base, "players.json"), {"columns": {"box": box_cols}, "season_columns": {"box": season_cols},
                                                     "players": index, "leaders": leaders})


DAY_MIN_RTG = 20  # minutes for the daily ORtg / DRtg lists
DAY_MIN_POSS = 10  # individual possessions used, for the daily ORtg list
DAY_MIN_FGA = 8   # field goal attempts for the daily eFG% list


def _day_leaders(pg, gid_of, n=15):
    """Top player-games for every date: Game Score, points, individual
    offensive and defensive rating and eFG%."""
    out = {}
    for d, sub in pg.groupby("date_et"):
        def rows(df, key, low=False):
            df = df.dropna(subset=[key])
            top = df.nsmallest(n, key) if low else df.nlargest(n, key)
            return [{"pid": r["pid"], "name": r["name"], "team": r["team"], "game": gid_of[r["game_id"]], "v": r[key]} for _, r in top.iterrows()]
        rt = sub[sub["mp"] >= DAY_MIN_RTG]
        out[d] = [
            {"label": "Game Score", "fmt": "num1", "rows": rows(sub, "gmsc")},
            {"label": "Carry", "fmt": "signed1", "rows": rows(sub, "carry")},
            {"label": "Points", "fmt": "int", "rows": rows(sub, "pts")},
            {"label": "Offensive rating", "fmt": "num1", "min": f"{DAY_MIN_RTG}+ minutes, {DAY_MIN_POSS}+ possessions used", "rows": rows(rt[rt["poss_used"] >= DAY_MIN_POSS], "ortg_p")},
            {"label": "Defensive rating", "fmt": "num1", "min": f"{DAY_MIN_RTG}+ minutes · lower is better", "rows": rows(rt, "drtg_p", low=True)},
            {"label": "eFG%", "fmt": "pct1", "min": f"{DAY_MIN_FGA}+ FGA", "rows": rows(sub[sub["fga"] >= DAY_MIN_FGA], "efg")},
        ]
    return out
