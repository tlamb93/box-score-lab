"""Win probability through an NBA game from the score, the time left and the
pregame point spread, plus the plays that moved it most.

The model is the classic one for basketball: the final margin is normally
distributed around the current margin plus the share of the pregame spread
still to be played, with a spread that shrinks with the square root of the
time remaining. SIGMA is fitted from the season's results."""
import math

import numpy as np
import pandas as pd

REG = 48 * 60


def _phi(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def elapsed(df):
    p = df["period_number"].to_numpy()
    clock = df["clock_minutes"].fillna(0).to_numpy() * 60 + df["clock_seconds"].fillna(0).to_numpy()
    reg = (p - 1) * 720 + (720 - clock)
    ot = REG + (p - 5) * 300 + (300 - clock)
    return np.where(p <= 4, reg, ot)


def fit_sigma(pbp):
    """SD of (final home margin - pregame expected home margin)."""
    g = pbp.groupby("game_id").agg(h=("home_score", "last"), a=("away_score", "last"), s=("game_spread", "first"))
    g = g.dropna()
    if len(g) < 30:
        return 13.0
    return float(np.std((g["h"] - g["a"]) - (-g["s"])))


def wp_home(margin, t, total, mu, sigma):
    left = max(0.0, total - t)
    if left <= 0:
        return 1.0 if margin > 0 else 0.0 if margin < 0 else 0.5
    frac = left / REG
    return _phi((margin + mu * frac) / (sigma * math.sqrt(frac)))


def series(gp, sigma):
    """[(seconds elapsed, home WP)] and the ten biggest WP swings."""
    gp = gp.sort_values("game_play_number")
    t = elapsed(gp)
    total = REG + max(0, int(gp["period_number"].max()) - 4) * 300
    s = gp["game_spread"].dropna()
    mu = -float(s.iloc[0]) if len(s) else 0.0
    h, a = gp["home_score"].to_numpy(), gp["away_score"].to_numpy()
    pts = [(0, round(wp_home(0, 0, total, mu, sigma), 4))]
    swings = []
    prev = pts[0][1]
    home_id = gp["home_team_id"].iloc[0]
    for i in range(len(gp)):
        w = wp_home(h[i] - a[i], t[i], total, mu, sigma)
        if abs(w - pts[-1][1]) >= 0.004 or i == len(gp) - 1:
            pts.append((int(t[i]), round(w, 4)))
        d = w - prev
        row = gp.iloc[i]
        if bool(row["scoring_play"]) and abs(d) > 0:
            helped_home = d > 0
            swings.append({"x": int(t[i]), "v": abs(d), "home": helped_home, "desc": row["text"],
                           "q": int(row["period_number"]), "clock": row["clock_display_value"],
                           "score": f"{a[i]}–{h[i]}"})
        prev = w
    # merge free throws in one trip into a single moment
    swings.sort(key=lambda x: -x["v"])
    return pts, swings[:10], total


def clock_label(q, clock):
    period = f"Q{q}" if q <= 4 else ("OT" if q == 5 else f"{q - 4}OT")
    c = str(clock)
    if ":" in c:
        m, s = c.split(":")
        try:
            c = f"{int(m)}:{int(float(s)):02d}"
        except ValueError:
            pass
    return f"{period} {c}"
