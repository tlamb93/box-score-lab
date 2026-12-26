"""Score predictions shared by every sport.

Each team gets an offensive and a defensive rating in points, fit by ridge
regression on every finished game so far:

    points scored by t against o = league average + off[t] + def[o] + home edge / 2 (minus at the road team)

`def[o]` is points allowed above average, so lower is better. The ridge
penalty pulls ratings toward average when a team has few games. Ratings are
opponent-adjusted: a big win over a weak team counts for less.

Confidence comes from replaying the season: before every period (week or
day), the model is refit on earlier games only and predicts that period. The
spread of those misses gives the margin's standard deviation (so win chances
are calibrated), and the record by confidence bucket is shown next to each
prediction.
"""
import math

import numpy as np
import pandas as pd

BUCKETS = [(50, 60), (60, 70), (70, 80), (80, 90), (90, 101)]


def _phi(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


class Model:
    def __init__(self, games, lam, group=None, prior=None, half=None):
        """games: DataFrame with home, away, hs, as_, neutral. group maps a team
        to the rating it shares (e.g. every FCS team to 'FCS')."""
        g = group or (lambda t: t)
        H = games["home"].map(g).to_numpy()
        A = games["away"].map(g).to_numpy()
        pt = (prior or {}).get("teams", {})
        teams = sorted(set(H) | set(A) | set(pt))
        ix = {t: i for i, t in enumerate(teams)}
        n, N = len(games), len(teams)
        hv = np.where(games["neutral"].to_numpy(bool), 0.0, 1.0)
        rows = 2 * n
        X = np.zeros((rows, 2 * N + 2))
        y = np.empty(rows)
        X[:, 0] = 1.0
        for k in range(n):
            h, a = ix[H[k]], ix[A[k]]
            r = 2 * k  # home team scoring
            X[r, 2 + h] = 1; X[r, 2 + N + a] = 1; X[r, 1] = hv[k] / 2; y[r] = games["hs"].iat[k]
            r += 1     # away team scoring
            X[r, 2 + a] = 1; X[r, 2 + N + h] = 1; X[r, 1] = -hv[k] / 2; y[r] = games["as_"].iat[k]
        P = np.zeros(2 * N + 2)
        P[2:] = lam
        P[:2] = 1e-6
        # shrink toward a prior (last season's ratings, faded) instead of zero
        b0 = np.zeros(2 * N + 2)
        if prior:
            b0[0], b0[1] = prior["mu"], prior["home"]
            P[:2] = 2.0  # about one game's worth: the league mean and home edge settle fast
            for t, i in ix.items():
                o, d = pt.get(t, (0.0, 0.0))
                b0[2 + i], b0[2 + N + i] = o, d
        # recent games count more
        w = np.ones(rows)
        if half and n:
            per = games["period"].to_numpy(dtype=float)
            w = np.repeat(0.5 ** ((per.max() - per) / half), 2)
        XtW = X.T * w
        beta = np.linalg.solve(XtW @ X + np.diag(P), XtW @ y + P * b0)
        self.mu, self.home = float(beta[0]), float(beta[1])
        self.off = {t: float(beta[2 + i]) for t, i in ix.items()}
        self.dfn = {t: float(beta[2 + N + i]) for t, i in ix.items()}
        self.g = g
        cnt = pd.concat([games["home"].map(g), games["away"].map(g)]).value_counts()
        self.games = cnt.to_dict()

    def as_prior(self, fade):
        """Ratings carried into next season, faded toward average."""
        return {"mu": self.mu, "home": self.home,
                "teams": {t: (fade * self.off[t], fade * self.dfn[t]) for t in self.off}}

    def rate(self, t):
        t = self.g(t)
        return self.off.get(t, 0.0), self.dfn.get(t, 0.0)

    def predict(self, home, away, neutral=False):
        oh, dh = self.rate(home)
        oa, da = self.rate(away)
        e = 0.0 if neutral else self.home
        ph = self.mu + oh + da + e / 2
        pa = self.mu + oa + dh - e / 2
        return ph, pa, {"home_off": oh, "home_def": dh, "away_off": oa, "away_def": da, "edge": e}


def build(played, upcoming, lam, sd_floor, group=None, rank_pool=None, min_games=1, prior=None, half=None, features=(), dec=1):
    """played: finished games with columns period, home, away, hs, as_, neutral.
    upcoming: DataFrame with id, home, away, neutral. Returns ({id: pred}, record).

    features: availability features, each a pair of columns f_<name>_h and
    f_<name>_a on both frames, in points of team strength gained (+) or lost
    (-) against the players the ratings were built with. A coefficient per
    feature is fit to the replayed season's misses, so the data decide how
    much a missing player costs.

    dec: decimals kept in each team's projected score."""
    played = played.sort_values("period").reset_index(drop=True)
    for f in features:
        for side in "ha":
            c = f"f_{f}_{side}"
            played[c] = played[c].fillna(0.0) if c in played else 0.0
            if c not in upcoming:
                upcoming = upcoming.assign(**{c: 0.0})
    # replay the season
    errs, picks, rows_f = [], [], []
    for p in sorted(played["period"].unique()):
        prior_ = played[played["period"] < p]
        if len(prior_) < 8 and not prior:
            continue
        m = Model(prior_, lam, group, prior, half)
        cnt = m.games
        for _, r in played[played["period"] == p].iterrows():
            if not prior and min(cnt.get(m.g(r["home"]), 0), cnt.get(m.g(r["away"]), 0)) < min_games:
                continue
            ph, pa, _ = m.predict(r["home"], r["away"], bool(r["neutral"]))
            errs.append((r["hs"] - r["as_"]) - (ph - pa))
            picks.append((ph - pa, r["hs"] - r["as_"]))
            rows_f.append([r[f"f_{f}_h"] - r[f"f_{f}_a"] for f in features])
    errs = np.array(errs, dtype=float)
    # availability: fit one non-negative coefficient per feature to the misses
    coef = np.zeros(len(features))
    if len(features) and len(errs) >= 50:
        F = np.array(rows_f, dtype=float)
        act = list(range(len(features)))
        for _ in range(len(features)):
            if not act:
                break
            sol, *_ = np.linalg.lstsq(F[:, act], errs, rcond=None)
            neg = [a for a, v in zip(act, sol) if v <= 0]
            if not neg:
                coef[act] = np.minimum(sol, 2.0)
                break
            act = [a for a in act if a not in neg]
        adj = F @ coef
        base_mae = float(np.mean(np.abs(errs)))
        errs = errs - adj
        for i in range(len(picks)):
            picks[i] = (picks[i][0] + adj[i], picks[i][1])
        record_avail = {"coef": {f: round(float(c), 2) for f, c in zip(features, coef)}, "mae_before": round(base_mae, 2),
                        "mae_after": round(float(np.mean(np.abs(errs))), 2), "games": int(np.count_nonzero(np.abs(F).sum(1) > 0.05))}
    else:
        record_avail = None
    sd = max(sd_floor, float(np.sqrt(np.mean(errs ** 2)))) if len(errs) >= 30 else sd_floor
    record = {"n": 0, "right": 0, "mae": None, "sd": round(sd, 1), "buckets": [], "avail": record_avail, "half": half}
    if len(picks):
        pk = np.array(picks, dtype=float)
        decided = pk[(pk[:, 1] != 0) & (pk[:, 0] != 0)]
        right = np.sign(decided[:, 0]) == np.sign(decided[:, 1])
        conf = np.array([100 * _phi(abs(x) / sd) for x in decided[:, 0]])
        record.update({"n": int(len(decided)), "right": int(right.sum()), "mae": round(float(np.mean(np.abs(errs))), 1)})
        for lo, hi in BUCKETS:
            m_ = (conf >= lo) & (conf < hi)
            record["buckets"].append({"lo": lo, "hi": min(hi, 100), "n": int(m_.sum()), "won": int(right[m_].sum())})

    if not len(played):
        return {}, record
    m = Model(played, lam, group, prior, half)
    m0 = Model(played, lam, group, prior) if half else m  # unweighted: the gap is recent form
    pool = [t for t in m.off if rank_pool is None or t in rank_pool]
    rk_off = {t: i + 1 for i, t in enumerate(sorted(pool, key=lambda t: -m.off[t]))}
    rk_def = {t: i + 1 for i, t in enumerate(sorted(pool, key=lambda t: m.dfn[t]))}
    rk_net = {t: i + 1 for i, t in enumerate(sorted(pool, key=lambda t: -(m.off[t] - m.dfn[t])))}
    lg_total = float(np.mean(played["hs"] + played["as_"]))

    def team(t):
        g_ = m.g(t)
        o, d = m.rate(t)
        return {"off": round(o, 1), "def": round(d, 1), "net": round(o - d, 1), "games": int(m.games.get(g_, 0)),
                "rank_off": rk_off.get(g_), "rank_def": rk_def.get(g_), "rank_net": rk_net.get(g_), "of": len(pool)}

    out = {}
    z80 = 1.2816
    for _, r in upcoming.iterrows():
        ph, pa, parts = m.predict(r["home"], r["away"], bool(r["neutral"]))
        bh, ba, _ = m0.predict(r["home"], r["away"], bool(r["neutral"]))
        # recent form: how much the recency weighting moves each team's margin
        form_h = (ph - pa) - (bh - ba)
        oh0, dh0 = m0.rate(r["home"]); oa0, da0 = m0.rate(r["away"])
        fh = (parts["home_off"] - oh0) - (parts["home_def"] - dh0)
        fa = (parts["away_off"] - oa0) - (parts["away_def"] - da0)
        # availability, split evenly between scoring more and allowing less
        av_h = float(sum(c * r[f"f_{f}_h"] for f, c in zip(features, coef)))
        av_a = float(sum(c * r[f"f_{f}_a"] for f, c in zip(features, coef)))
        ph += av_h / 2 - av_a / 2
        pa += av_a / 2 - av_h / 2
        margin = ph - pa
        wp = _phi(margin / sd)
        # each team's own score is about as uncertain as the margin / sqrt(2)
        s1 = sd / math.sqrt(2)
        out[r["id"]] = {
            "h": round(ph, dec), "a": round(pa, dec), "wp_h": round(wp, 3), "margin": round(margin, 1), "total": round(ph + pa, 1),
            "sd": round(sd, 1), "lg_total": round(lg_total, 1), "mu": round(m.mu, 1), "neutral": bool(r["neutral"]),
            "range": {"h": [round(ph - z80 * s1), round(ph + z80 * s1)], "a": [round(pa - z80 * s1), round(pa + z80 * s1)],
                      "margin": [round(margin - z80 * sd, 1), round(margin + z80 * sd, 1)]},
            "parts": {**{k: round(v, 1) for k, v in parts.items()}, "form_h": round(fh, 1), "form_a": round(fa, 1),
                      "avail_h": round(av_h, 1), "avail_a": round(av_a, 1)},
            "teams": {"h": team(r["home"]), "a": team(r["away"])},
        }
    return out, record


def attach(path, preds, record, write_json):
    """Add predictions to an existing previews.json (creating entries as needed)."""
    import json
    import os
    pv = {}
    if os.path.exists(path):
        with open(path) as f:
            pv = json.load(f)
    for gid, p in preds.items():
        pv.setdefault(gid, {})["pred"] = p
    pv["_model"] = record
    write_json(path, pv)


def attach_env(path, env, write_json):
    """Add each upcoming game's roof and forecast to previews.json, as "env"."""
    import json
    with open(path) as f:
        pv = json.load(f)
    for gid, e in env.items():
        pv.setdefault(gid, {})["env"] = e
    write_json(path, pv)
