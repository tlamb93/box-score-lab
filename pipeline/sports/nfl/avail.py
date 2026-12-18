"""Who is playing: availability features for football predictions.

Team ratings are built from the lineups a team actually used. These features
measure how a game's lineup differs from that usual lineup, in points-like
units; predict.build fits how much each one is worth from the replayed
season, so the data decide.

  qb   value of the starting quarterback minus the team's usual one. A QB's
       value is his EPA per dropback (this season and last, shrunk toward a
       backup-level rate when he has few dropbacks) times a typical game's
       dropbacks.
  off  non-QB offensive starters (by snap share) present minus usual.
  dfn  defensive starters present minus usual.

"Usual" is weighted like the ratings (same half-life), so a player out for
weeks has mostly left the ratings already and a fresh absence counts in full.

Backtest games use who actually played. Upcoming games use the NFL's injury
report (Out, Doubtful, Questionable) and, without one (college), the last
game's starter.
"""
import re

import numpy as np
import pandas as pd

STATUS_AV = {"Out": 0.0, "Doubtful": 0.25, "Questionable": 0.8}
QB_DB = 35          # dropbacks in a typical game
STARTER = 0.5       # snap share that makes a starter


def _norm(n):
    n = re.sub(r"[^a-z ]", "", str(n).lower().replace(".", ""))
    return re.sub(r"\b(jr|sr|ii|iii|iv|v)\b", "", n).strip()


def _dropbacks(pbp):
    p = pbp[pbp["passer_player_id"].notna() & pbp["posteam"].notna()]
    if "qb_dropback" in p:
        p = p[p["qb_dropback"] == 1]
    elif "pass" in p:
        p = p[p["pass"] == 1]
    return p.groupby(["game_id", "posteam", "passer_player_id"]).agg(
        week=("week", "first"), n=("epa", "size"), epa=("epa", "sum"), name=("passer_player_name", "first")).reset_index()


def football_avail(pbp, sched, half, prev_pbp=None, snaps=None, inj=None, shrink=150, names=None):
    """pbp: this season's plays. sched: games with game_id, week, home_team,
    away_team, home_score (NaN when unplayed). Returns
    (feat {(game_id, team): {qb, off, dfn}}, upcoming {(game_id, team): ({qb, off, dfn}, [who])})."""
    db = _dropbacks(pbp)
    lg = float(db["epa"].sum() / max(1, db["n"].sum()))
    repl = lg - 0.15                      # a backup-level rate
    tot = {}
    name = dict(zip(db["passer_player_id"], db["name"]))
    if prev_pbp is not None:
        pv = _dropbacks(prev_pbp)
        name = {**dict(zip(pv["passer_player_id"], pv["name"])), **name}
        for q, sub in pv.groupby("passer_player_id"):
            tot[q] = [0.5 * float(sub["epa"].sum()), 0.5 * float(sub["n"].sum())]  # last season counts half

    if names:
        name.update({q: names[q] for q in name if q in names})

    def qv(q):
        e, n = tot.get(q, (0.0, 0.0))
        return QB_DB * (e + shrink * repl) / (n + shrink)

    start = db.sort_values("n").drop_duplicates(["game_id", "posteam"], keep="last").set_index(["game_id", "posteam"])["passer_player_id"]

    # snaps: players by team-game
    snap_rows = {}
    pos_of, sname = {}, {}
    if snaps is not None and len(snaps):
        s = snaps[(snaps["offense_pct"] > 0) | (snaps["defense_pct"] > 0)]
        for (g, t), sub in s.groupby(["game_id", "team"]):
            snap_rows[(g, t)] = {r.pfr_player_id: (float(r.offense_pct) if r.position != "QB" else 0.0, float(r.defense_pct)) for r in sub.itertuples()}
        pos_of = dict(zip(s["pfr_player_id"], s["position"]))
        sname = dict(zip(s["pfr_player_id"], s["player"]))
    pct = {}  # pid -> [sum_off, sum_def, games]

    def pv_(p):
        o, d, n = pct.get(p, (0, 0, 0))
        if not n:
            return 0.0, 0.0
        o, d = o / n, d / n
        return (o if o >= STARTER else 0.0), (d if d >= STARTER else 0.0)

    inj_by = {}
    if inj is not None and len(inj):
        for r in inj.dropna(subset=["report_status"]).itertuples():
            inj_by[(int(r.week), r.team, _norm(r.full_name))] = r.report_status
        inj_gsis = {(int(r.week), r.team, r.gsis_id): r.report_status for r in inj.dropna(subset=["report_status"]).itertuples()}
    else:
        inj_gsis = {}

    hist = {}   # team -> list of (week, starter, set of snap pids)
    feat, upc = {}, {}
    games = sched.sort_values("week")
    weeks = sorted(games["week"].unique())

    def usual(team, wk):
        h = hist.get(team, [])
        if not h:
            return None, {}
        W, qb, share = 0.0, 0.0, {}
        for w0, q, ps in h:
            w = 0.5 ** ((wk - w0) / half)
            W += w
            qb += w * (qv(q) if q else QB_DB * repl)
            for p in ps:
                share[p] = share.get(p, 0.0) + w
        return qb / W, {p: v / W for p, v in share.items()}

    def lineup(sh, present):
        o = d = 0.0
        for p, s_ in sh.items():
            vo, vd = pv_(p)
            a = present(p)
            o += vo * (a - s_)
            d += vd * (a - s_)
        return o, d

    for wk in weeks:
        wg = games[games["week"] == wk]
        # rate this week's games with what was known before it
        for r in wg.itertuples():
            for team in (r.home_team, r.away_team):
                uq, sh = usual(team, wk)
                if uq is None:
                    continue
                if pd.notna(r.home_score):
                    q = start.get((r.game_id, team))
                    present = snap_rows.get((r.game_id, team))
                    o, d = lineup(sh, lambda p: 1.0 if (present and p in present) else 0.0) if present else (0.0, 0.0)
                    feat[(r.game_id, team)] = {"qb": (qv(q) if q else QB_DB * repl) - uq, "off": o, "dfn": d}
                else:
                    upc[(r.game_id, team)] = _upcoming(team, wk, hist, sh, uq, qv, repl, db, name, inj_gsis, inj_by,
                                                       pv_, sname, pos_of, lineup)
        # then learn from it
        for r in wg[wg["home_score"].notna()].itertuples():
            for team in (r.home_team, r.away_team):
                q = start.get((r.game_id, team))
                present = snap_rows.get((r.game_id, team), {})
                hist.setdefault(team, []).append((wk, q, set(present)))
                for p, (o, d) in present.items():
                    t = pct.setdefault(p, [0.0, 0.0, 0])
                    t[0] += o; t[1] += d; t[2] += 1
        for r in db[db["week"] == wk].itertuples():
            t = tot.setdefault(r.passer_player_id, [0.0, 0.0])
            t[0] += float(r.epa); t[1] += float(r.n)
    return feat, upc


def _upcoming(team, wk, hist, sh, uq, qv, repl, db, name, inj_gsis, inj_by, pv_, sname, pos_of, lineup):
    who = []
    h = hist[team]
    last_q = h[-1][1]
    have_report = any(k[0] == wk and k[1] == team for k in inj_by)
    # quarterback: last starter unless the report rules him out
    st_ = inj_gsis.get((wk, team, last_q))
    av = STATUS_AV.get(st_, 1.0)
    mine = db[(db["posteam"] == team) & (db["passer_player_id"] != last_q)].groupby("passer_player_id")["n"].sum().sort_values(ascending=False)
    backup = next((q for q in mine.index if STATUS_AV.get(inj_gsis.get((wk, team, q)), 1.0) > 0.5), None)
    exp_q = av * qv(last_q) + (1 - av) * (qv(backup) if backup else QB_DB * repl)
    fq = exp_q - uq
    if av < 1:
        who.append({"name": name.get(last_q, "QB"), "pos": "QB", "status": st_, "value": round(qv(last_q) - exp_q, 2),
                    "next": name.get(backup) if backup else None})
    elif fq <= -1.0 or fq >= 1.0:
        who.append({"name": name.get(last_q, "QB"), "pos": "QB", "status": "back at QB" if fq > 0 else "backup QB starting",
                    "value": round(-fq, 2)})
    # other starters
    last = h[-1][2]
    prev = h[-2][2] if len(h) > 1 else set()

    def present(p):
        st = inj_by.get((wk, team, _norm(sname.get(p, ""))))
        if st in STATUS_AV:
            return STATUS_AV[st]
        if p in last:
            return 1.0
        if have_report and p in prev:
            return 0.7      # missed one game and isn't on the report
        return 0.0          # missed two or more (often injured reserve, which the report leaves out)

    o, d = lineup(sh, present)
    for p, s_ in sh.items():
        vo, vd = pv_(p)
        a = present(p)
        v = (vo + vd) * (s_ - a)
        if v >= 0.35:
            st = inj_by.get((wk, team, _norm(sname.get(p, ""))))
            if not st:
                miss = 0
                for _, _, ps in reversed(h):
                    if p in ps:
                        break
                    miss += 1
                st = f"missed last {miss} games" if miss > 1 else "missed last game"
            who.append({"name": sname.get(p, p), "pos": pos_of.get(p, ""), "status": st, "value": round(v, 2), "side": "off" if vo else "dfn"})
    return {"qb": fq, "off": o, "dfn": d}, who
