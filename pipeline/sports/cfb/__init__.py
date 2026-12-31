"""College football (FBS) from cfbfastR play-by-play, built with the same
football engine as the NFL (sports.nfl). See adapt.py for how the college
data is mapped and what it lacks.

Games: every game with an FBS team. Percentiles, ranks and team pages use
FBS teams only, and the season-to-date percentile pools hold FBS-vs-FBS
games only, so a blowout of an FCS team doesn't count as a normal game.
"""
import gzip
import os
import time
import json
import urllib.request
from datetime import datetime, timezone

import numpy as np
import pandas as pd

import races
import top_games
from common import write_json
from ..nfl import fourth, luck, profile, rye, team_stats as ts
from .. import nfl
from . import adapt, models

SPORT = {"id": "cfb", "name": "College Football"}
BASE = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download"
FILES = {"pbp": f"{BASE}/cfbfastR_cfb_pbp/play_by_play_{{s}}.parquet",
         "sched": f"{BASE}/espn_cfb_schedules/cfb_schedule_{{s}}.parquet",
         "team_info": "https://raw.githubusercontent.com/sportsdataverse/cfbfastR-data/main/team_info/parquet/cfb_team_info_{s}.parquet"}
FIRST = 2025  # first season cached; models use every season from here on


def _load(kind, season, cache_dir, refresh, current):
    path = os.path.join(cache_dir, "cfb", f"{kind}_{season}.parquet")
    stale = not os.path.exists(path) or refresh or (current and time.time() - os.path.getmtime(path) > 6 * 3600)
    if stale:
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            urllib.request.urlretrieve(FILES[kind].format(s=season), path + ".tmp")
            os.replace(path + ".tmp", path)
        except Exception as e:  # keep the cached copy if the download fails
            print(f"cfb: could not download {kind} {season}: {e}")
            if not os.path.exists(path):
                return None
    return pd.read_parquet(path)


def _info(season, cache_dir, refresh):
    for s in (season, season - 1):
        t = _load("team_info", s, cache_dir, refresh and s == season, False)
        if t is not None:
            return t
    raise SystemExit("cfb: no team info")


POST_URL = "https://site.api.espn.com/apis/site/v2/sports/football/college-football/scoreboard?seasontype=3&groups=80&limit=300&dates={s}"


def _postseason(season, cache_dir):
    """ESPN's bowl and playoff games (FBS), played or not, as schedule rows.
    Cached for 3 hours; offline -> the cached copy, else None."""
    path = os.path.join(cache_dir, "cfb", f"postseason_{season}.json")
    if not os.path.exists(path) or time.time() - os.path.getmtime(path) > 3 * 3600:
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            req = urllib.request.Request(POST_URL.format(s=season), headers={"User-Agent": "box-score-lab"})
            with urllib.request.urlopen(req, timeout=20) as r:
                data = r.read()
            if data[:2] == b"\x1f\x8b":  # sometimes gzipped without being asked
                data = gzip.decompress(data)
            json.loads(data)
            with open(path + ".part", "wb") as fh:
                fh.write(data)
            os.replace(path + ".part", path)
        except Exception as e:
            print("cfb: no postseason schedule from ESPN -", e)
    if not os.path.exists(path):
        return None
    with open(path) as fh:
        events = json.load(fh).get("events", [])
    rows = []
    for e in events:
        c = e["competitions"][0]
        if e["season"]["year"] != season or c["status"]["type"]["name"] in ("STATUS_CANCELED", "STATUS_POSTPONED"):
            continue
        side = {x["homeAway"]: x for x in c["competitors"]}
        h, a = side["home"], side["away"]
        odds = (c.get("odds") or [None])[0] or {}
        final = c["status"]["type"]["name"] == "STATUS_FINAL"
        rows.append({"game_id": int(e["id"]), "season_type": 3, "week": 1, "game_date": e["date"], "status": c["status"]["type"]["name"],
                     "home_id": int(h["team"]["id"]), "away_id": int(a["team"]["id"]),
                     "home_abbreviation": h["team"].get("abbreviation", "TBD"), "away_abbreviation": a["team"].get("abbreviation", "TBD"),
                     "home_score": float(h["score"]) if final else np.nan, "away_score": float(a["score"]) if final else np.nan,
                     "venue": (c.get("venue") or {}).get("fullName"), "neutral_site": bool(c.get("neutralSite")),
                     "bowl": next((n["headline"] for n in c.get("notes", []) if n.get("headline")), None),
                     "line": odds.get("spread"), "total": odds.get("overUnder")})
    return pd.DataFrame(rows) if rows else None


def _add_postseason(s, season, cache_dir):
    """The schedule file lists only finished games: add the bowl and playoff
    games still to come from ESPN, with every bowl's name and betting line."""
    p = _postseason(season, cache_dir)
    if p is None:
        return s
    ids = s["game_id"].astype(int)
    extra = p.set_index("game_id")[["bowl", "line", "total"]]
    s = s.assign(**{k: ids.map(extra[k]).to_numpy() for k in extra})
    new = p[~p["game_id"].isin(set(ids))].copy()
    new["game_date"] = pd.to_datetime(new["game_date"], utc=True)
    if s["game_date"].dtype == object or pd.api.types.is_string_dtype(s["game_date"]):
        new["game_date"] = new["game_date"].dt.strftime("%Y-%m-%dT%H:%MZ")
    return pd.concat([s, new], ignore_index=True)


def _schedule(season, info, cache_dir, refresh, current):
    s = _load("sched", season, cache_dir, refresh, current)
    if current:
        s = _add_postseason(s, season, cache_dir)
    elif (p := _postseason(season, cache_dir)) is not None:  # a finished season only needs its bowl names
        s = s.assign(bowl=s["game_id"].astype(int).map(p.set_index("game_id")["bowl"]).to_numpy())
    fbs = set(info.loc[info["classification"] == "fbs", "team_id"])
    # playoff games whose teams aren't known yet have negative ids at ESPN
    s = s[s["home_id"].isin(fbs) | s["away_id"].isin(fbs) | ((s["home_id"] < 0) & (s["away_id"] < 0))].copy()
    s["game_id"] = s["game_id"].astype(int)
    post = s["season_type"] == 3
    last_reg = int(s.loc[~post, "week"].max())
    s["wk"] = np.where(post, last_reg + 1, s["week"]).astype(int)
    s["type"] = np.where(post, "POST", "REG")
    return s, last_reg


def _frame(season, info, sched, cache_dir, refresh, current):
    raw = _load("pbp", season, cache_dir, refresh, current)
    if raw is None:
        return None
    raw = raw.copy()
    raw["game_id"] = raw["game_id"].astype(int)
    ids = {g: (w, t) for g, w, t in zip(sched["game_id"], sched["wk"], sched["type"])}
    fin = sched[sched["status"] == "STATUS_FINAL"].dropna(subset=["home_score", "away_score"])
    finals = {g: (h, v) for g, h, v in zip(fin["game_id"], fin["home_score"], fin["away_score"])}
    return adapt.adapt(raw, ids, adapt.team_codes(info), season, finals)


def _save(df, path):
    """Write, then rename into place, so another season's build never reads half a file."""
    tmp = f"{path}.{os.getpid()}.tmp"
    df.to_parquet(tmp)
    os.replace(tmp, path)


def _models(season, frame, info, cache_dir, refresh):
    """Fit on every cached season up to this one (adapted frames are cached)."""
    frames = []
    for s in range(FIRST, season):
        path = os.path.join(cache_dir, "cfb", f"adapted_{s}.parquet")
        if os.path.exists(path):
            frames.append(pd.read_parquet(path))
        else:
            sc, _ = _schedule(s, info, cache_dir, False, False)
            f = _frame(s, info, sc, cache_dir, False, False)
            if f is not None:
                _save(f, path)
                frames.append(f)
    frames.append(frame)
    m = models.fit(frames)
    for f in frames:
        models.apply(m, f)
    # formation is only known in the detailed play text; a season without it
    # throughout fits RYE without formation
    if (frame.groupby("game_id")["rich"].first() == 0).mean() > 0.1:
        r = rye.fit([frame])
    else:
        r = rye.fit([x[x["rich"] == 1] for x in frames])
    fm = fourth.fit(frames)
    lk = luck.fit([ts.team_games(f) for f in frames])
    return m, r, fm, lk


def _roster(f):
    """Player names and positions from the play-by-play."""
    out = {}
    for idc, nmc, pos in [("passer_player_id", "passer_player_name", "QB"), ("rusher_player_id", "rusher_player_name", None),
                          ("receiver_player_id", "receiver_player_name", None)]:
        s = f[f[idc].notna()]
        for pid, nm in s.groupby(idc)[nmc].agg(lambda x: x.dropna().mode().iloc[0] if x.notna().any() else "").items():
            out.setdefault(pid, {"name": nm, "pos": None})
    return out


def _positions(raw, roster):
    cols = [("completion_player_id", "position_completion"), ("incompletion_player_id", "position_incompletion"),
            ("rush_player_id", "position_rush"), ("reception_player_id", "position_reception")]
    rows = []
    for idc, pc in cols:
        if idc in raw and pc in raw:
            s = raw[[idc, pc]].dropna()
            s.columns = ["pid", "pos"]
            rows.append(s)
    if not rows:
        return
    allp = pd.concat(rows)
    allp["pid"] = allp["pid"].map(adapt._pid)
    mode = allp.groupby("pid")["pos"].agg(lambda x: x.mode().iloc[0])
    for pid, r in roster.items():
        if pid in mode.index:
            r["pos"] = mode[pid]


def _teams_json(info, codes, present):
    out = {}
    for r in info.itertuples():
        c = codes.get(r.school)
        if c not in present:
            continue
        col = r.color if isinstance(r.color, str) and r.color.startswith("#") and len(r.color) == 7 else "#555555"
        alt = r.alt_color if isinstance(r.alt_color, str) and r.alt_color.startswith("#") and len(r.alt_color) == 7 else "#999999"
        out[c] = {"city": r.school, "name": r.mascot if isinstance(r.mascot, str) else "", "color": col, "alt": alt,
                  "conf": r.conference if isinstance(r.conference, str) else None, "fbs": r.classification == "fbs"}
    return out


def _label(last_reg):
    return lambda w: "Bowls & Playoff" if w > last_reg else f"Week {w}"


def _shard_name(conf):
    import re
    return re.sub(r"[^A-Za-z0-9]+", "-", conf or "Other").strip("-").lower()


def build(season, out_dir, cache_dir, refresh=False):
    import shutil
    current = season >= (datetime.now() - pd.Timedelta(days=212)).year  # a season runs into January
    info = _info(season, cache_dir, refresh)
    codes = adapt.team_codes(info)
    sched, last_reg = _schedule(season, info, cache_dir, refresh, current)
    base = os.path.join(out_dir, "cfb", str(season))
    for sub in ("games", "players"):
        shutil.rmtree(os.path.join(base, sub), ignore_errors=True)
    raw = _load("pbp", season, cache_dir, refresh, current)
    f = _frame(season, info, sched, cache_dir, refresh, current)
    os.makedirs(os.path.join(cache_dir, "cfb"), exist_ok=True)
    _save(f, os.path.join(cache_dir, "cfb", f"adapted_{season}.parquet"))
    # Part of the season in plain play text (2025 weeks 1-8): no air yards or
    # formation, so those stats are left out for the whole season.
    partial = bool((f.groupby("game_id")["rich"].first() == 0).mean() > 0.1)
    if partial:
        f["air_yards"] = np.nan
        f["yards_after_catch"] = np.nan
        f["shotgun"] = 0
    m, r, fm, lk = _models(season, f, info, cache_dir, refresh)

    fbs_codes = {codes[s] for s in info.loc[info["classification"] == "fbs", "school"]}
    present = set(f["posteam"]) | set(f["defteam"])
    teams = _teams_json(info, codes, present)
    for t in present - set(teams):
        teams[t] = {"city": t, "name": "", "color": "#555555", "alt": "#999999", "conf": None, "fbs": False}
    fbs = sorted(t for t in present if t in fbs_codes)
    names = {t: v["city"] for t, v in teams.items()}
    the = {t: ("the " + v["name"]) if v["name"] else names[t] for t, v in teams.items()}

    # sched in the nflverse shape the engine reads
    pg = f.groupby("game_id").agg(espn=("espn_id", "first"), date=("game_date", "first"), ot=("qtr", "max"))
    sp = raw.groupby("game_id")[["spread", "over_under"]].first() if raw is not None else pd.DataFrame()
    ss = sched.set_index("game_id")
    rows = []
    for gid, row in ss.iterrows():
        g = f"{season}_{int(row['wk']):02d}_{gid}"
        h, a = codes.get(info.set_index("team_id")["school"].get(row["home_id"]), adapt.code_of(row["home_abbreviation"])), \
            codes.get(info.set_index("team_id")["school"].get(row["away_id"]), adapt.code_of(row["away_abbreviation"]))
        when = pd.Timestamp(row["game_date"]).tz_convert("America/New_York")
        final = row["status"] == "STATUS_FINAL" and not pd.isna(row["home_score"])
        spread = sp["spread"].get(gid) if len(sp) else np.nan
        tot = sp["over_under"].get(gid) if len(sp) else np.nan
        if pd.isna(spread):
            spread = row.get("line", np.nan)
        if pd.isna(tot):
            tot = row.get("total", np.nan)
        bowl = row.get("bowl")
        rows.append({"game_id": g, "bowl": bowl if isinstance(bowl, str) else None, "season": season, "week": int(row["wk"]), "gameday": when.strftime("%Y-%m-%d"),
                     "gametime": when.strftime("%H:%M"), "away_team": a, "home_team": h,
                     "home_score": float(row["home_score"]) if final else np.nan,
                     "away_score": float(row["away_score"]) if final else np.nan,
                     "overtime": int(pg["ot"].get(g, 4) >= 5), "spread_line": -spread if pd.notna(spread) else np.nan,
                     "total_line": tot, "stadium": row["venue"] if isinstance(row["venue"], str) else None,
                     "game_type": "REG" if row["type"] == "REG" else "POST", "neutral": bool(row["neutral_site"]),
                     "iso": pd.Timestamp(row["game_date"]).strftime("%Y-%m-%dT%H:%MZ")})
    S = pd.DataFrame(rows)

    # engine settings for college
    from ..nfl import player_stats as ps
    AIR = {"cpoe", "adot", "air", "air_share", "yac", "yacoe"}
    nfl.CFG.update({
        "cols": None if not partial else {"passing": [c for c in ps.PASSING if c[0] not in AIR],
                                          "rushing": ps.RUSHING,
                                          "receiving": [c for c in ps.RECEIVING if c[0] not in AIR]},
        "leaders": None if not partial else {k: [x for x in v if x[0] not in AIR] for k, v in nfl.LEADERS.items()},
        "player_notable": None if not partial else [x for x in nfl.PLAYER_NOTABLE if x[1] not in AIR],
        "drop": {"qb_hits"},
        "pool": lambda tg: (tg["team"].isin(fbs) & tg["opp"].isin(fbs)).to_numpy(),
        "the": the,
    })
    profile.POOL = lambda off: (off["team"].isin(fbs) & off["opp"].isin(fbs)).to_numpy()
    conf = {t: v.get("conf") for t, v in teams.items()}
    X = {"sport": "cfb", "label": _label(last_reg), "models": (r, fm, lk), "roster": _roster(f), "names": names,
         "the": the, "teams": fbs, "shard": lambda t: _shard_name(conf.get(t)) if t in fbs_codes else "fcs"}
    if raw is not None:
        _positions(raw, X["roster"])

    played = set(f["game_id"])
    wl = {}
    try:
        wl, _ = nfl._build_stats(season, f, S, base, cache_dir, refresh, X)
    finally:
        nfl.CFG.update({"drop": set(), "pool": None, "the": None, "cols": None, "leaders": None, "player_notable": None})
        profile.POOL = None

    label = X["label"]
    fbs_set = set(fbs)
    from ..nfl import avail as av_
    pp = os.path.join(cache_dir, "cfb", f"adapted_{season - 1}.parquet")
    pp = pd.read_parquet(pp, columns=["game_id", "week", "posteam", "passer_player_id", "passer_player_name", "pass", "epa"]) if os.path.exists(pp) else None
    avail = av_.football_avail(f, S, nfl.PRED["cfb"]["half"], prev_pbp=pp, shrink=100)
    preds, rec, fit = nfl.football_predictions(S, "cfb", season, cache_dir, group=lambda t: t if t in fbs_set else "FCS", rank_pool=fbs_set,
                                          avail=avail)
    preds = {k: v for k, v in preds.items() if v["teams"]["h"]["rank_net"] or v["teams"]["a"]["rank_net"]}
    nfl.predict.attach(os.path.join(base, "previews.json"), preds, rec, write_json)
    weeks = {}
    for _, g in S.sort_values(["week", "iso"]).iterrows():
        w = int(g["week"])
        fin = not pd.isna(g["home_score"])
        weeks.setdefault(w, []).append({
            "id": g["game_id"], "date": g["gameday"], "time": g["gametime"], "iso": g["iso"],
            "away": g["away_team"], "home": g["home_team"],
            "away_score": int(g["away_score"]) if fin else None, "home_score": int(g["home_score"]) if fin else None,
            "ot": bool(g["overtime"]), "status": "final" if fin else "scheduled",
            "stats": g["game_id"] in played,
            "preview": not fin and g["home_team"] in fbs_set and g["away_team"] in fbs_set,
            "spread": None if pd.isna(g["spread_line"]) else float(g["spread_line"]),
            "total": None if pd.isna(g["total_line"]) else float(g["total_line"]),
            "venue": g["stadium"], "bowl": g["bowl"], "neutral": g["neutral"], **nfl._proj(preds.get(g["game_id"])),
        })
    idx = {
        "sport": "cfb", "season": season,
        "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "current_week": nfl._current_week(weeks),
        "teams": teams, "has_teams": True, "bundled": True, "rankings": _rankings(season, info, codes, cache_dir),
        "weeks": [{"week": w, "label": label(w), "dates": _dates(weeks[w]), "games": weeks[w], "leaders": wl.get(w)} for w in sorted(weeks)],
    }
    _top_games(idx, base, S, fit, conf, fbs, last_reg, _behind(f, S))
    write_json(os.path.join(base, "index.json"), idx)
    print(f"cfb {season}: {sum(len(v) for v in weeks.values())} games, {len(played)} with stats, {len(fbs)} FBS teams")


CFP_ROUNDS = [("First Round", 1, "goes to the quarterfinals", "on to the quarterfinals"), ("Quarterfinal", 2, "goes to the semifinals", "on to the semifinals"),
              ("Semifinal", 3, "plays for the national title", "on to the national championship"), ("National Championship", 4, "is the national champion", None)]


def _behind(f, S):
    """The most each winner trailed by: {game id: points}. The third-largest
    deficit of any play, so a stray score on one or two plays doesn't count."""
    p = f.dropna(subset=["total_home_score", "total_away_score"])
    lead = dict(tuple((p["total_home_score"] - p["total_away_score"]).groupby(p["game_id"])))
    out = {}
    for r in S[S["home_score"].notna()].itertuples():
        x = lead.get(r.game_id)
        if x is not None and len(x) >= 3 and r.home_score != r.away_score:
            down = -x if r.home_score > r.away_score else x
            out[r.game_id] = max(0.0, float(down.nlargest(3).iloc[-1]))
    return out


def _top_games(idx, base, S, fit, conf, fbs, last_reg, behind):
    """The best games and biggest playoff games of each week (pipeline/top_games.py)."""
    every = {g["id"]: g for w in idx["weeks"] for g in w["games"]}
    reg = S[S["game_type"] == "REG"]
    fbs_ = set(fbs)
    # league games in the last full weekend are the title games (Army-Navy has a week to itself after it)
    size = reg.groupby("week").size()
    title = next((int(w) for w in sorted(size.index, reverse=True) if size[w] > 2), last_reg)
    # The schedule file only lists finished games, so in mid-season the rest of
    # it is unknown and the race can't be played out until everyone's 12 games are in.
    race = None
    games = pd.concat([reg["home_team"], reg["away_team"]]).value_counts()
    if games.reindex(fbs).median() >= 12:
        race = races.CFBRace([{"id": r.game_id, "period": int(r.week), "neutral": r.neutral, "hs": every[r.game_id]["home_score"],
                               "as_": every[r.game_id]["away_score"], "home": r.home_team if r.home_team in fbs_ else "FCS",
                               "away": r.away_team if r.away_team in fbs_ else "FCS"} for r in reg.itertuples()],
                             sorted(fbs) + ["FCS"], fit.sd, conf, idx["season"], title)
    post = {}
    for g in every.values():
        rnd = next((x for x in CFP_ROUNDS if isinstance(g["bowl"], str) and "College Football Playoff" in g["bowl"] and x[0] in g["bowl"]), None)
        if not rnd:
            continue
        before = after = f"The winner {rnd[2]}"
        if g["status"] == "final":
            won = idx["teams"][g["home"] if g["home_score"] > g["away_score"] else g["away"]]["city"]
            lost = idx["teams"][g["away"] if g["home_score"] > g["away_score"] else g["home"]]["city"]
            after = f"{won} {rnd[3]}, {lost} out" if rnd[3] else f"{won} won the national title"
        post[g["id"]] = (rnd[1], before, after)
    top_games.annotate(idx, base, fit, race, post, behind=behind, quality=top_games.epa_quality(base))


RANK_URL = "https://site.api.espn.com/apis/site/v2/sports/football/college-football/rankings"


def _rankings(season, info, codes, cache_dir):
    """ESPN's current polls -> {"poll", "date", "ranks": {code: n}, "ap": {code: n}, "seeds": [code, ...]}.
    The CFP committee ranking when there is one, else the AP poll. Only for
    the season the polls are about; cached for 3 hours; offline -> None."""
    path = os.path.join(cache_dir, "cfb", "rankings_live.json")
    try:
        if not os.path.exists(path) or time.time() - os.path.getmtime(path) > 3 * 3600:
            req = urllib.request.Request(RANK_URL, headers={"User-Agent": "box-score-lab"})
            with urllib.request.urlopen(req, timeout=20) as r:
                data = r.read()
            with open(path + ".part", "wb") as fh:
                fh.write(data)
            os.replace(path + ".part", path)
        with open(path) as fh:
            d = json.load(fh)
    except Exception as e:
        print("no CFB rankings -", e)
        return None
    by_id = {int(r.team_id): codes.get(r.school) for r in info.itertuples() if not pd.isna(r.team_id)}
    polls = {r.get("type"): r for r in d.get("rankings", [])}
    def ranks(r):
        out = {}
        for x in (r or {}).get("ranks", []):
            c = by_id.get(int(x["team"]["id"])) if str(x.get("team", {}).get("id", "")).isdigit() else None
            if c:
                out[c] = int(x["current"])
        return out
    main = polls.get("cfp") or polls.get("ap")
    dt = str((main or {}).get("date", ""))
    if not main or not (dt.startswith(str(season)) or dt.startswith(f"{season + 1}-01")):
        return None
    seeds = sorted(ranks(polls.get("tournament")).items(), key=lambda kv: kv[1])
    return {"poll": "CFP" if main is polls.get("cfp") else "AP", "headline": main.get("shortHeadline") or main.get("headline"),
            "date": main.get("date"), "ranks": ranks(main), "ap": ranks(polls.get("ap")), "seeds": [c for c, _ in seeds]}


def _dates(games):
    ds = sorted(g["date"] for g in games)
    if not ds:
        return None
    a, b = pd.Timestamp(ds[0]), pd.Timestamp(ds[-1])
    if a == b:
        return a.strftime("%b %-d")
    return f"{a.strftime('%b %-d')} – {b.strftime('%b %-d') if a.month != b.month else b.strftime('%-d')}"
