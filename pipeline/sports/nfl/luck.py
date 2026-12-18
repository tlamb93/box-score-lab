"""Luck meter: the score each team 'should' have had.

Expected offensive points come from a linear fit of offensive points on how
well a team moved the ball (successful plays, explosive plays, total plays,
drives, starting field position) and its giveaways (interceptions plus
fumbles lost). Finishing drives, kicking and turnovers on downs are left to
the luck side. For the expected score, each fumble counts
as half a giveaway, since who recovers a fumble is close to a coin flip.
Points not scored by the offense (return and defensive touchdowns, safeties)
are replaced by the league average. The chance each team wins a game like
this comes from the spread of the fit's errors.
"""
import math

import numpy as np
import pandas as pd

FEATURES = ["succ_n", "expl_n", "plays", "drives_off", "start_fp", "giveaways"]


def _X(tg, expected=False):
    g = tg["ints_thrown"] + (0.5 * tg["fum"] if expected else tg["fum_lost"])
    X = tg.assign(giveaways=g, succ_n=tg["success"] * tg["plays"], expl_n=tg["explosive"] * tg["plays"])[FEATURES].astype(float).fillna(0).to_numpy()
    return np.column_stack([np.ones(len(X)), X])


def fit(team_games_frames):
    tg = pd.concat(team_games_frames, ignore_index=True).dropna(subset=["success", "epa_nt"])
    X, y = _X(tg), tg["off_pts"].to_numpy(dtype=float)
    coef, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ coef
    return {"coef": coef.tolist(), "sd": float(resid.std())}


def expected(model, tg):
    return _X(tg, expected=True) @ np.array(model["coef"])


def win_prob(margin, sd):
    """Chance of winning when the expected margin is `margin`."""
    s = sd * math.sqrt(2)
    return 0.5 * (1 + math.erf(margin / (s * math.sqrt(2))))
