"""Win probability through an NHL game, from the score and the time left.

Goals arrive like a Poisson process: each team scores at its league rate
(home and road fitted separately from the season's play-by-play), so the goals
still to come in regulation are two Poisson counts and the chance of each
final margin follows. A tie after regulation goes to overtime: in the regular
season, five minutes of sudden death (at the 3-on-3 scoring rate) and then a
shootout (a coin flip); in the playoffs, sudden death until someone scores.
"""
import math

import numpy as np

REG = 3600


def _pois(lam, n=16):
    k = np.arange(n)
    lg = np.array([math.lgamma(i + 1) for i in k])
    return np.exp(k * math.log(max(lam, 1e-12)) - lam - lg)


class WP:
    def __init__(self, p):
        """p: prepped play-by-play of the season (for the scoring rates)."""
        reg = p[p["period"] <= 3]
        secs = reg.groupby("gid")["dur"].sum().sum() or 1.0
        g = reg[reg["goal"]]
        self.rh = max(1e-5, g["sh_home"].sum() / secs)
        self.ra = max(1e-5, (~g["sh_home"]).sum() / secs)
        ot = p[p["period"] > 3]
        osec = ot.groupby("gid")["dur"].sum().sum()
        og = ot[ot["goal"]]
        self.ot_h = len(og) and og["sh_home"].sum() / max(1.0, osec) or self.rh * 1.6
        self.ot_a = len(og) and (~og["sh_home"]).sum() / max(1.0, osec) or self.ra * 1.6

    def home(self, margin, t, period, playoff=False):
        """Home win chance with home lead `margin` after t seconds."""
        if period <= 3:
            left = max(0.0, REG - t)
            ph, pa = _pois(self.rh * left), _pois(self.ra * left)
            win = tie = 0.0
            for i, x in enumerate(ph):
                for j, y in enumerate(pa):
                    d = margin + i - j
                    if d > 0:
                        win += x * y
                    elif d == 0:
                        tie += x * y
            return win + tie * self._ot(0, playoff)
        if margin:
            return 1.0 if margin > 0 else 0.0
        return self._ot(t - REG - (period - 4) * (1200 if playoff else 300), playoff)

    def _ot(self, used, playoff):
        s = self.ot_h / (self.ot_h + self.ot_a)
        if playoff:
            return s
        left = max(0.0, 300 - used)
        p_goal = 1 - math.exp(-(self.ot_h + self.ot_a) * left)
        return s * p_goal + 0.5 * (1 - p_goal)


def clock(period, remaining, playoff=False):
    name = f"P{period}" if period <= 3 else ("OT" if period == 4 or not playoff else f"{period - 3}OT")
    return f"{name} {remaining}" if remaining else name


def series(gp, model, playoff=False):
    """[(seconds, home WP)], the ten biggest swings (goals), game length."""
    gp = gp.sort_values(["game_seconds", "event_idx"])
    h = a = 0
    pts = [(0, round(model.home(0, 0, 1, playoff), 4))]
    swings = []
    prev = pts[0][1]
    last_t = 0
    for r in gp.itertuples(index=False):
        t = int(r.game_seconds)
        last_t = max(last_t, t)
        if r.goal:
            if pts[-1][0] < t:  # hold the line flat up to the goal, then step
                pts.append((t, round(prev, 4)))
            if r.sh_home:
                h += 1
            else:
                a += 1
        w = model.home(h - a, t, int(r.period), playoff)
        if r.goal or abs(w - pts[-1][1]) >= 0.004:
            pts.append((t, round(w, 4)))
        if r.goal:
            d = w - prev
            swings.append({"x": t, "v": abs(d), "home": d > 0, "desc": r.description,
                           "clock": clock(int(r.period), r.period_time_remaining if isinstance(r.period_time_remaining, str) else None, playoff),
                           "score": f"{a}–{h}"})
        prev = w
    total = max(REG, last_t)
    pts.append((total, 1.0 if h > a else 0.0 if a > h else pts[-1][1]))
    swings.sort(key=lambda x: -x["v"])
    return pts, swings[:10], total
