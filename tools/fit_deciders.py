#!/usr/bin/env python3
"""Fit the numbers behind the red "deciding area" on the fingerprint charts.

    python3 tools/fit_deciders.py       # reads web/data, writes web/js/fpweights.js

Run it after building the seasons to learn from (about once a year is plenty).
For each sport and each fingerprint spoke it estimates, from every built game:

  w     points one percentile of that spoke is worth to the offense, with all
        twelve spokes in one ridge regression (hockey: see LAST) so spokes that tell the same
        story (pass EPA and pass success) share the credit. Never negative.
  o, d  how much of the two teams' season percentiles carries over to the
        spoke in their next game (offense's own, and the defense's answer).
        Season numbers are taken from before the game being predicted.
  s     how far that spoke still lands from the expectation in one game.
"""
import glob
import gzip
import json
import os
import zlib
from concurrent.futures import ProcessPoolExecutor

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "web", "data")
LAMS = [2, 5, 10, 20, 50, 100, 200]   # in standardized units, per 100 rows

# Hockey finishing and shooting % are close to goals restated, so in one fit they
# would take all the credit. They only get what the other spokes leave unexplained.
LAST = {"nhl": [1, 11]}


def games(sport):
    """Every built game, oldest first within a season."""
    for sdir in sorted(glob.glob(os.path.join(DATA, sport, "*"))):
        out = []
        for p in glob.glob(os.path.join(sdir, "games", "*.json*")):
            with (gzip.open if p.endswith(".gz") else open)(p, "rt") as f:
                g = json.load(f)
            out += [g] if "teams" in g and "score" in g else list(g.values())
        yield sorted(out, key=lambda g: (g["date"], g["id"]))


def nnridge(X, y, lam, it=300):
    """Ridge with coefficients >= 0, by coordinate descent."""
    A, b = X.T @ X + lam * len(y) / 100 * np.eye(X.shape[1]), X.T @ y
    w = np.zeros(X.shape[1])
    for _ in range(it):
        for j in range(len(w)):
            w[j] = max(0.0, (b[j] - A[j] @ w + A[j, j] * w[j]) / A[j, j])
    return w


def weights(sport, Z, y, lam):
    last = LAST.get(sport, [])
    first = [j for j in range(Z.shape[1]) if j not in last]
    w = np.zeros(Z.shape[1])
    w[first] = nnridge(Z[:, first], y, lam)
    if last:
        w[last] = nnridge(Z[:, last], y - Z @ w, lam)
    return w


def fit(sport):
    X, y, P, Q, grp = [], [], [], [], []
    fill = lambda v: [50.0 if x is None else float(x) for x in v]
    for season in games(sport):
        last, n = {}, {}
        for g in season:
            V = g["variants"]["all"]
            fp = V.get("fp")
            if not fp:
                continue
            for k, t in enumerate(g["teams"]):
                o = g["teams"][1 - k]
                v = fp["offense"]["values"][k]
                if v[0] is None:
                    continue
                X.append(fill(v)); y.append(g["score"][k]); grp.append(g["id"])
                if n.get(t, 0) >= 4 and n.get(o, 0) >= 4 and last.get(t) and last.get(o):
                    P.append([fill(last[t]["offense"]["values"][0]), fill(last[o]["defense"]["values"][0])])
                    Q.append([np.nan if x is None else x for x in v])
            for t in g["teams"]:
                n[t] = n.get(t, 0) + 1
                last[t] = (V.get("fp_season") or {}).get(t)
    X, y = np.array(X) - 50, np.array(y, float)
    sd = X.std(0)
    Z, yc = X / sd, y - y.mean()
    fold = np.array([zlib.crc32(str(i).encode()) % 5 for i in grp])
    def cv(lam):
        miss = np.empty(len(yc))
        for f in range(5):
            te = fold == f
            miss[te] = yc[te] - Z[te] @ weights(sport, Z[~te], yc[~te], lam)
        return float((miss ** 2).mean())

    err = [cv(lam) for lam in LAMS]
    # the strongest shrinkage that costs next to nothing in accuracy: it keeps look-alike spokes sharing credit
    lam = max(l for l, e in zip(LAMS, err) if e <= min(err) * 1.03)
    w = weights(sport, Z, yc, lam) / sd
    P, Q = np.array(P) - 50, np.array(Q, float) - 50
    o, d, s = [], [], []
    for i in range(X.shape[1]):
        ok = ~np.isnan(Q[:, i])
        A = np.c_[P[ok, 0, i], -P[ok, 1, i]]
        b = nnridge(A, Q[ok, i] - Q[ok, i].mean(), 0)
        o.append(b[0]); d.append(b[1]); s.append((Q[ok, i] - Q[ok, i].mean() - A @ b).std())
    r2 = 1 - min(err) / yc.var()
    print(f"{sport}: {len(y) // 2} games, lambda {lam}, out-of-sample R2 {r2:.2f} (at lambda: {1 - err[LAMS.index(lam)] / yc.var():.2f})")
    axes = fp["offense"]["axes"]
    for i, a in enumerate(axes):
        print(f"  {a:18s} w*sd {w[i] * sd[i]:5.2f}  o {o[i]:.2f} d {d[i]:.2f} s {s[i]:.0f}")
    rd = lambda v, k: [round(float(x), k) for x in v]
    return {"w": rd(w, 4), "o": rd(o, 2), "d": rd(d, 2), "s": rd(s, 1)}


def main():
    sports = [s for s in ("nfl", "cfb", "nba", "nhl") if os.path.isdir(os.path.join(DATA, s))]
    with ProcessPoolExecutor() as ex:
        out = dict(zip(sports, ex.map(fit, sports)))
    with open(os.path.join(ROOT, "web", "js", "fpweights.js"), "w") as f:
        f.write("// Written by tools/fit_deciders.py (see there for what each number means). Spokes run clockwise from the top.\n")
        f.write("export const FPW = " + json.dumps(out, indent=1).replace("\n   ", " ").replace("\n  ]", "]") + ";\n")


if __name__ == "__main__":
    main()
