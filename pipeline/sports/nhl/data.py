"""NHL play-by-play to team-game, skater-game and goalie-game tables.

The source (sportsdataverse's fastRhockey build of the NHL's own feed) lists
every event with its location, the skaters and goalies on the ice and line
changes, which is enough for expected goals, ice time and on-ice numbers.

Expected goals (xG): a logistic regression fit to a full season of unblocked
shot attempts (shots on goal, misses and goals; blocked shots have no usable
location), on shot distance and angle, shot type, rebounds (a shot attempt by
the same team in the previous 3 seconds), rush chances (the previous event, in
the last 4 seconds, was outside the attacking zone), manpower (power play,
short-handed) and empty nets. Shootouts are left out of everything.
"""
import math

import numpy as np
import pandas as pd

ATTEMPTS = ["SHOT", "MISSED_SHOT", "GOAL", "BLOCKED_SHOT"]
FENWICK = ["SHOT", "MISSED_SHOT", "GOAL"]
TYPES = ["snap", "slap", "tip-in", "backhand", "deflected", "wrap-around"]  # wrist (and rare others) is the base
HOME_ON = [f"home_on_{i}_id" for i in range(1, 8)]
AWAY_ON = [f"away_on_{i}_id" for i in range(1, 8)]
HD_XG = 0.15  # a "high-danger" chance: an unblocked attempt worth at least 15% (this app's cut)


def _ids(df, cols):
    return df[cols].to_numpy(dtype=float)


def prep(pbp):
    """Events sorted in game order with shooting team, manpower and duration."""
    pbp = pbp.copy()
    if pbp["game_id"].isna().any():  # some seasons leave it off line changes
        key = pbp["game_date"].astype(str) + pbp["home_abbr"].astype(str) + pbp["away_abbr"].astype(str)
        known = dict(zip(key[pbp["game_id"].notna()], pbp.loc[pbp["game_id"].notna(), "game_id"]))
        pbp["game_id"] = pbp["game_id"].fillna(key.map(known))
    p = pbp[(pbp["period_type"] != "SHOOTOUT") & pbp["season_type"].isin(["R", "P"]) & pbp["game_id"].notna()].copy()
    p["gid"] = p["game_id"].astype("int64").astype(str)
    p = p.sort_values(["gid", "game_seconds", "event_idx"]).reset_index(drop=True)
    # time until the next event, credited to whoever is on the ice now
    nxt = p.groupby("gid")["game_seconds"].shift(-1)
    p["dur"] = (nxt - p["game_seconds"]).fillna(0).clip(lower=0, upper=600)
    home = p["home_abbr"].to_numpy()
    away = p["away_abbr"].to_numpy()
    et = p["event_team_abbr"].to_numpy()
    blocked = (p["event_type"] == "BLOCKED_SHOT").to_numpy()
    # a blocked shot is listed under the blocking team
    shoot = np.where(blocked, np.where(et == home, away, home), et)
    p["shoot"] = np.where(p["event_type"].isin(ATTEMPTS), shoot, None)
    p["att"] = p["event_type"].isin(ATTEMPTS)
    p["fen"] = p["event_type"].isin(FENWICK)
    p["goal"] = p["event_type"] == "GOAL"
    hs = p["home_skaters"].to_numpy(dtype=float)
    as_ = p["away_skaters"].to_numpy(dtype=float)
    hg, ag = p["home_goalie_id"].notna().to_numpy(), p["away_goalie_id"].notna().to_numpy()
    p["s5v5"] = (hs == 5) & (as_ == 5) & hg & ag
    sh_home = p["shoot"].to_numpy() == home
    p["sh_home"] = sh_home
    p["sk_for"] = np.where(sh_home, hs, as_)
    p["sk_against"] = np.where(sh_home, as_, hs)
    p["en"] = np.where(sh_home, ~ag, ~hg)  # the defending net is empty
    p["d_goalie"] = np.where(sh_home, p["away_goalie_id"], p["home_goalie_id"])
    return p


def features(p):
    """Design matrix for unblocked attempts (rows of p where fen)."""
    f = p[p["fen"]].copy()
    # the previous play (line changes and stoppage bookkeeping don't count)
    play = p[~p["event_type"].isin(["CHANGE", "PERIOD_START", "PERIOD_END", "GAME_END", "DELAYED_PENALTY"])]
    prev = play.groupby("gid").shift(1).reindex(f.index)
    dt = (f["game_seconds"] - prev["game_seconds"]).to_numpy(dtype=float)
    same_period = (f["period"].to_numpy() == prev["period"].to_numpy())
    reb = same_period & (prev["event_type"].to_numpy() == "SHOT") & (prev["shoot"].to_numpy() == f["shoot"].to_numpy()) & (dt <= 3)
    # attack direction: the home team shoots at +x in the "fixed" coordinates
    sgn = np.where(f["sh_home"].to_numpy(), 1.0, -1.0)
    px = prev["x_fixed"].to_numpy(dtype=float) * sgn
    dist = f["shot_distance"].fillna(f["shot_distance"].median()).clip(1, 190).to_numpy(dtype=float)
    # a rush chance: the puck was outside the zone moments ago and the shot
    # comes from inside it (long dump-ins on net don't count). Descriptive
    # only: given distance and angle it doesn't change the odds in this data.
    rush = same_period & ~reb & (dt <= 4) & ~np.isnan(px) & (px < 25) & (dist <= 64)
    ang = np.abs(f["shot_angle"].fillna(0).to_numpy(dtype=float)).clip(0, 90)
    typ = f["secondary_type"].fillna("wrist").to_numpy()
    cols = {"dist": dist / 10, "logd": np.log(dist), "ang": ang / 45, "ang2": (ang / 45) ** 2,
            **{f"t_{t}": (typ == t).astype(float) for t in TYPES},
            "reb": reb.astype(float), "rush": rush.astype(float),
            "pp": (f["sk_for"] > f["sk_against"]).to_numpy(dtype=float),
            "sh": (f["sk_for"] < f["sk_against"]).to_numpy(dtype=float),
            "en": f["en"].to_numpy(dtype=float)}
    X = pd.DataFrame(cols, index=f.index)
    X["en_d"] = X["en"] * X["dist"]
    return X


NOT_IN_MODEL = ["rush"]


def fit_xg(p, l2=1.0):
    """Logistic regression by Newton's method; returns coefficient Series."""
    X = features(p).drop(columns=NOT_IN_MODEL)
    y = p.loc[X.index, "goal"].to_numpy(dtype=float)
    A = np.column_stack([np.ones(len(X)), X.to_numpy()])
    w = np.zeros(A.shape[1])
    w[0] = math.log(y.mean() / (1 - y.mean()))
    R = l2 * np.eye(A.shape[1]); R[0, 0] = 0
    def loss(w):
        z = A @ w
        return float(np.sum(np.logaddexp(0, z) - y * z) + 0.5 * w @ R @ w)
    cur = loss(w)
    for _ in range(50):
        q = 1 / (1 + np.exp(-np.clip(A @ w, -30, 30)))
        g = A.T @ (q - y) + R @ w
        Hs = (A * (q * (1 - q))[:, None]).T @ A + R
        step = np.linalg.solve(Hs, g)
        t = 1.0
        while t > 1e-4 and loss(w - t * step) > cur:  # step halving keeps Newton from overshooting
            t /= 2
        w = w - t * step
        new = loss(w)
        if cur - new < 1e-7:
            break
        cur = new
    return pd.Series(w, index=["const"] + list(X.columns))


def apply_xg(p, coef):
    X = features(p)
    cols = [c for c in X.columns if c in coef.index and c != "const"]
    z = coef["const"] + X[cols].to_numpy() @ coef[cols].to_numpy()
    p["xg"] = 0.0
    p.loc[X.index, "xg"] = 1 / (1 + np.exp(-np.clip(z, -30, 30)))
    p["hd"] = p["fen"] & (p["xg"] >= HD_XG)
    f = X.reindex(p.index)
    p["reb"] = f["reb"].fillna(0).astype(bool)
    p["rush"] = f["rush"].fillna(0).astype(bool)
    return p


# --- on-ice ---------------------------------------------------------------
def _long(p, mask, extra):
    """One row per (event, skater on the ice): side 'h'/'a' plus extra cols."""
    sub = p.loc[mask]
    parts = []
    for side, cols in (("h", HOME_ON), ("a", AWAY_ON)):
        ids = _ids(sub, cols)
        n = ids.shape[1]
        rep = sub.loc[sub.index.repeat(n), ["gid"] + extra].reset_index()
        rep["pid"] = ids.reshape(-1)
        rep["side"] = side
        parts.append(rep[rep["pid"].notna()])
    out = pd.concat(parts, ignore_index=True)
    out["pid"] = out["pid"].astype("int64").astype(str)
    return out


def on_ice(p):
    """Per (game, player): TOI (all, 5v5) and on-ice shot and xG counts."""
    hs, as_ = p["home_skaters"].to_numpy(dtype=float), p["away_skaters"].to_numpy(dtype=float)
    both = (p["home_goalie_id"].notna() & p["away_goalie_id"].notna()).to_numpy()
    p = p.assign(hpp=(hs > as_) & (hs <= 5) & both, app=(as_ > hs) & (as_ <= 5) & both,
                 spp=((p["sk_for"] > p["sk_against"]) & (p["sk_for"] <= 5) & ~p["en"].astype(bool)).to_numpy())
    t = _long(p, p["dur"] > 0, ["dur", "s5v5", "hpp", "app"])
    toi = t.groupby(["gid", "pid", "side"]).agg(toi=("dur", "sum")).reset_index()
    toi5 = t[t["s5v5"]].groupby(["gid", "pid"])["dur"].sum().rename("toi5")
    home = (t["side"] == "h").to_numpy()
    on_pp, on_pk = np.where(home, t["hpp"], t["app"]).astype(bool), np.where(home, t["app"], t["hpp"]).astype(bool)
    toipp = t[on_pp].groupby(["gid", "pid"])["dur"].sum().rename("toipp")
    toipk = t[on_pk].groupby(["gid", "pid"])["dur"].sum().rename("toipk")
    s = _long(p, p["att"], ["sh_home", "fen", "goal", "xg", "s5v5", "hd", "spp"])
    s["for"] = (s["side"] == "h") == s["sh_home"]
    # power-play xG for (my team shooting with the extra man) and penalty-kill xG against
    xpp = s[s["spp"] & s["for"]].groupby(["gid", "pid"])["xg"].sum().rename("xfpp")
    xpk = s[s["spp"] & ~s["for"]].groupby(["gid", "pid"])["xg"].sum().rename("xapk")
    agg = {}
    for st, m in (("", np.ones(len(s), bool)), ("5", s["s5v5"].to_numpy())):
        x = s[m]
        for side, sel in (("f", x["for"]), ("a", ~x["for"])):
            y = x[sel.to_numpy()]
            g = y.groupby(["gid", "pid"])
            agg[f"c{side}{st}"] = g.size()
            agg[f"x{side}{st}"] = g["xg"].sum()
            agg[f"g{side}{st}"] = g["goal"].sum()
    O = toi.set_index(["gid", "pid"]).join(toi5).join([toipp, toipk, xpp, xpk]).join(pd.DataFrame(agg)).fillna(0)
    return O.reset_index()


def team_state_time(p):
    """Per (game, team): 5v5, power-play and short-handed seconds."""
    rows = []
    hs, as_ = p["home_skaters"].to_numpy(dtype=float), p["away_skaters"].to_numpy(dtype=float)
    hg, ag = p["home_goalie_id"].notna().to_numpy(), p["away_goalie_id"].notna().to_numpy()
    # count an extra attacker as a skater, but a pulled goalie doesn't make a power play
    for side, me, op, mg, og, team in (("h", hs, as_, hg, ag, p["home_abbr"]), ("a", as_, hs, ag, hg, p["away_abbr"])):
        mine = me - (~mg)  # skaters without the extra attacker
        theirs = op - (~og)
        df = pd.DataFrame({"gid": p["gid"], "team": team, "dur": p["dur"],
                           "t5": p["s5v5"].to_numpy(), "pp": mine > theirs, "pk": mine < theirs})
        rows.append(df)
    d = pd.concat(rows)
    g = d.groupby(["gid", "team"])
    out = pd.DataFrame({"sec": g["dur"].sum(),
                        "sec5": d[d["t5"]].groupby(["gid", "team"])["dur"].sum(),
                        "sec_pp": d[d["pp"]].groupby(["gid", "team"])["dur"].sum(),
                        "sec_pk": d[d["pk"]].groupby(["gid", "team"])["dur"].sum()}).fillna(0)
    # power-play chances: stretches of power play lasting at least 20 seconds
    # (shorter blips are line changes or two penalties overlapping)
    pp_n = {}
    for (gid, team), sub in d.groupby(["gid", "team"], sort=False):
        a, du = sub["pp"].to_numpy(), sub["dur"].to_numpy()
        seg = np.cumsum(np.r_[True, a[1:] != a[:-1]])
        lens = pd.Series(du[a]).groupby(seg[a]).sum()
        pp_n[(gid, team)] = int((lens >= 20).sum())
    out["pp_n"] = pd.Series(pp_n)
    return out.fillna(0)
