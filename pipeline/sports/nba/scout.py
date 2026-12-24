"""NBA unit profiles: fingerprints, scouting reports, matchups and preview
write-ups, all from season totals."""
import math
import zlib

import numpy as np
import pandas as pd

from prose import Beat, Voice, bestworst, names as fillers, preview_text, rank_p, stat, weave
from .story import ordinal, pc

# (key, label, direction) for each fingerprint spoke, clockwise from the top.
# Four groups of three, and spoke i of the defense is the answer to spoke i of
# the offense, so one team's offense can be laid over the other's defense.
#   top (11, 0, 1): shooting   right (2-4): ball control
#   bottom (5-7): attacking the basket   left (8-10): extra chances
FP_OFF = [("efg", "eFG%", 1), ("fg2_pct", "2P%", 1),
          ("ast_rate", "Ball movement", 1), ("tov_pct", "Ball security", -1), ("stl_against_100", "Live-ball care", -1),
          ("ftr", "Free throws", 1), ("paint_100", "Paint", 1), ("o_blk_100", "Avoid blocks", -1),
          ("pts_off_to_100", "Points off TOs", 1), ("orb_pct", "Off. rebounds", 1), ("fb_100", "Transition", 1),
          ("fg3_pct", "3P%", 1)]
FP_DEF = [("o_efg", "eFG% allowed", -1), ("o_fg2_pct", "2P% allowed", -1),
          ("o_ast_rate", "Assists allowed", -1), ("o_tov_pct", "Turnovers forced", 1), ("stl_100", "Steals", 1),
          ("o_ftr", "Discipline", -1), ("o_paint_100", "Paint D", -1), ("blk_100", "Blocks", 1),
          ("o_pts_off_to_100", "TO points allowed", -1), ("drb_pct", "Def. rebounds", 1), ("o_fb_100", "Transition D", -1),
          ("o_fg3_pct", "3P% allowed", -1)]


def _pct_rank(s, d):
    """Percentile 0-100 among teams, 100 = best."""
    r = (s * d).rank(method="average")
    return (r - 1) / max(1, len(s) - 1) * 100


def season_fingerprint(S, team):
    out = {}
    for side, spokes in (("offense", FP_OFF), ("defense", FP_DEF)):
        out[side] = {"axes": [l for _, l, _ in spokes],
                     "values": [[round(float(_pct_rank(S[k], d)[team]))] for k, _, d in spokes]}
        out[side]["values"] = [[v[0] for v in out[side]["values"]]]
    out["proe"] = [None]
    return out


def game_fingerprint(tg, pct, idx):
    """pct: {key: list of season-to-date percentiles (higher = better)}."""
    out = {}
    for side, spokes in (("offense", FP_OFF), ("defense", FP_DEF)):
        out[side] = {"axes": [l for _, l, _ in spokes],
                     "values": [[None if i is None else pct[k][i] for k, _, _ in spokes] for i in idx]}
    out["proe"] = [None, None]
    return out


def ranks(S):
    """Rank 1 = best for every key used below."""
    R = {}
    for k, d in RANK_KEYS.items():
        if k in S:
            R[k] = (S[k] * d).rank(ascending=False, method="min").astype(int)
    return R


RANK_KEYS = {"ortg": 1, "drtg": -1, "nrtg": 1, "pace": 1, "efg": 1, "fg3_pct": 1, "fg2_pct": 1, "ft_pct": 1, "ftr": 1, "tov_pct": -1,
             "orb_pct": 1, "ast_rate": 1, "paint_100": 1, "fb_100": 1, "fg3_rate": 1, "o_efg": -1, "o_fg3_pct": -1, "o_fg2_pct": -1,
             "o_ftr": -1, "o_tov_pct": 1, "drb_pct": 1, "o_paint_100": -1, "o_fb_100": -1, "o_fg3_rate": -1, "stl_100": 1, "blk_100": 1,
             "stl_against_100": -1}

# (key, side, label, value text) for strengths and weaknesses lists
TRAITS = [
    ("ortg", "Offense", "Overall offense", lambda v: f"{v:.1f} points per 100 possessions"),
    ("efg", "Offense", "Shooting", lambda v: f"{pc(v, 1)} eFG"),
    ("fg3_pct", "Offense", "Three-point shooting", lambda v: f"{pc(v, 1)} from three"),
    ("fg2_pct", "Offense", "Finishing inside the arc", lambda v: f"{pc(v, 1)} on twos"),
    ("tov_pct", "Offense", "Ball security", lambda v: f"turnovers on {pc(v, 1)} of possessions"),
    ("orb_pct", "Offense", "Offensive rebounding", lambda v: f"{pc(v, 1)} of misses rebounded"),
    ("ftr", "Offense", "Getting to the line", lambda v: f"{v * 100:.1f} FTA per 100 shots"),
    ("ast_rate", "Offense", "Ball movement", lambda v: f"{pc(v)} of baskets assisted"),
    ("paint_100", "Offense", "Paint scoring", lambda v: f"{v:.1f} paint points per 100 possessions"),
    ("fb_100", "Offense", "Transition offense", lambda v: f"{v:.1f} fast-break points per 100"),
    ("drtg", "Defense", "Overall defense", lambda v: f"{v:.1f} points allowed per 100 possessions"),
    ("o_efg", "Defense", "Shot defense", lambda v: f"{pc(v, 1)} eFG allowed"),
    ("o_fg3_pct", "Defense", "Three-point defense", lambda v: f"{pc(v, 1)} allowed from three"),
    ("o_fg2_pct", "Defense", "Interior defense", lambda v: f"{pc(v, 1)} allowed on twos"),
    ("o_tov_pct", "Defense", "Forcing turnovers", lambda v: f"turnovers on {pc(v, 1)} of opponent possessions"),
    ("drb_pct", "Defense", "Defensive rebounding", lambda v: f"{pc(v, 1)} of opponent misses rebounded"),
    ("o_ftr", "Defense", "Defending without fouling", lambda v: f"{v * 100:.1f} opponent FTA per 100 shots"),
    ("o_paint_100", "Defense", "Rim protection", lambda v: f"{v:.1f} paint points allowed per 100"),
    ("o_fb_100", "Defense", "Transition defense", lambda v: f"{v:.1f} fast-break points allowed per 100"),
]


def strengths_weaknesses(S, R, t, n=5):
    items = [(R[k][t], side, f"{label} ({fmt(S.at[t, k])})") for k, side, label, fmt in TRAITS]
    N = len(S)
    good = sorted([x for x in items if x[0] <= 6], key=lambda x: x[0])[:n] or sorted(items, key=lambda x: x[0])[:2]
    bad = sorted([x for x in items if x[0] >= N - 5], key=lambda x: -x[0])[:n] or sorted(items, key=lambda x: -x[0])[:2]
    f = lambda xs: [{"rank": int(r), "side": s, "text": txt} for r, s, txt in xs]
    return f(good), f(bad)


def _band(r, cuts=(5, 12, 20, 26)):
    return next((i for i, c in enumerate(cuts) if r <= c), len(cuts))


LABEL = {"ortg": ("ORtg", "num1"), "drtg": ("DRtg", "num1"), "pace": ("Pace", "num1"), "efg": ("eFG%", "pct1"), "fg3_pct": ("3P%", "pct1"), "fg2_pct": ("2P%", "pct1"),
         "ftr": ("FT rate", "pct1"), "tov_pct": ("TOV%", "pct1"), "orb_pct": ("OREB%", "pct1"), "ast_rate": ("Assisted FG", "pct1"), "fg3_rate": ("3PA rate", "pct1"),
         "paint_100": ("Paint pts/100", "num1"), "fb_100": ("Fast-break/100", "num1"), "o_efg": ("Opp. eFG%", "pct1"), "o_fg3_pct": ("Opp. 3P%", "pct1"),
         "o_fg2_pct": ("Opp. 2P%", "pct1"), "o_tov_pct": ("TOV% forced", "pct1"), "drb_pct": ("DREB%", "pct1"), "o_ftr": ("Opp. FT rate", "pct1"), "o_fb_100": ("Opp. fast-break/100", "num1"),
         "o_paint_100": ("Opp. paint/100", "num1")}


def _stat(S, R, k, t, team=None):
    lab, f = LABEL[k]
    shade = k not in ("pace", "fg3_rate")
    return stat(lab, float(S.at[t, k]), f, rank_p(R[k][t], len(S)) if shade else None, R[k][t], team)


def offense_identity(S, R, t, name, v):
    rk = lambda k: R[k][t]
    st = lambda *ks: [_stat(S, R, k, t) for k in ks]
    N = len(S)
    o = _band(rk("ortg"))
    lead = [["{T} score as well as anyone in the league", "{T} have one of the league's best offenses", "{Ts} offense can win them games on its own", "Few teams put up points like {T}"],
            ["{T} have a good offense", "{Ts} offense is comfortably better than most", "Scoring hasn't been much of a problem for {T}", "{T} can score with most teams"],
            ["{T} are a middle-of-the-road offense", "{Ts} offense sits right in the middle of the league", "{Ts} offense is neither a strength nor a liability", "{T} score about as well as the average team"],
            ["{T} have had trouble scoring", "{Ts} offense has been a step behind most of the league", "Points don't come easily for {T}"],
            ["{T} have one of the league's worst offenses", "Scoring is a nightly struggle for {T}", "{T} are near the bottom of the league at putting the ball in the basket"]][o]
    follow = [["it adds up to one of the best offenses around"], ["the results have been good"], ["it all nets out to an average offense"], ["the results have lagged behind most of the league"], ["it hasn't led to many points"]][o]
    verdict = Beat("v", 10, [1, 1, 0, -1, -1][o], lead, follow, st("ortg"))
    b = []
    fast, slow = rk("pace") <= 6, rk("pace") >= N - 5
    if fast or slow:
        b.append(Beat("pace", 6.2, 0, ["{T} want to run"] if fast else ["{T} would rather walk it up"],
                      ["they play fast", "they push the ball whenever they can"] if fast else ["they slow the game down and grind", "they play at one of the slowest paces around"], st("pace")))
    if rk("fg3_rate") <= 6:
        good = rk("fg3_pct") <= 10
        b.append(Beat("threes", 6.4, 0, ["{T} live behind the three-point line", "Everything {T} do is built around the three"],
                      ["they fire away from deep, and they make enough to keep doing it" if good else "they take threes in bulk", "a big share of their shots come from behind the arc"], st("fg3_rate", "fg3_pct")))
    elif rk("fg3_rate") >= N - 5:
        b.append(Beat("threes", 6.4, 0, ["{T} are a throwback, content to score inside the arc"], ["they take fewer threes than almost anyone", "they do most of their work inside the arc"], st("fg3_rate", "paint_100")))
    good = {"efg": ["shot-making is the foundation", "they shoot it better than most", "the ball goes in when they shoot it, simple as that"],
            "tov_pct": ["they rarely beat themselves with turnovers", "they take good care of the ball"],
            "orb_pct": ["they hunt their own misses", "the offensive glass is a steady source of extra chances"],
            "ftr": ["they get to the line as well as anyone" if rk("ftr") <= 3 else "they know how to get to the line", "they put pressure on defenses until somebody fouls"],
            "paint_100": ["they do a lot of damage in the paint", "they get to the rim and finish there"],
            "fb_100": ["they're dangerous in transition", "easy baskets on the break keep the offense going"],
            "ast_rate": ["the ball moves", "nearly everything comes off a pass"]}
    bad = {"efg": ["they simply don't shoot it well enough", "the shots haven't been falling"], "tov_pct": ["they're careless with the ball", "turnovers keep getting in the way"],
           "orb_pct": ["a miss usually ends the possession", "they get very little from the offensive glass"], "ftr": ["they hardly ever get to the line", "free throws aren't part of the plan"],
           "paint_100": ["they don't get much at the rim"], "fb_100": ["they get very little in transition"], "ast_rate": ["it's a lot of one-on-one basketball", "few of their baskets come off a pass"]}
    for i, k in enumerate(sorted(good, key=lambda k: R[k][t])[:3]):
        if rk(k) <= 10:
            b.append(Beat("g" + k, 7 - i - (rk(k) > 5), 1, (), good[k], st(k)))
    for i, k in enumerate(sorted(bad, key=lambda k: -R[k][t])[:2]):
        if rk(k) >= N - 8:
            b.append(Beat("b" + k, 6.8 - i, -1, (), bad[k], st(k)))
    x = weave(v, verdict, b, fillers(name, name), 5, st("ortg", "efg", "tov_pct", "orb_pct", "ftr", "fg3_pct"))
    return {"text": x["text"], "stats": x["stats"]}


def defense_identity(S, R, t, name, v):
    rk = lambda k: R[k][t]
    st = lambda *ks: [_stat(S, R, k, t) for k in ks]
    N = len(S)
    d = _band(rk("drtg"))
    lead = [["{T} defend at an elite level", "{Ts} defense is among the very best", "{T} get stops as reliably as anyone", "The defense is what makes {T} dangerous", "Scoring on {T} is miserable work"],
            ["{T} have a good defense", "{T} are tougher to score on than most", "{T} can get stops", "{T} hold up well on this end"],
            ["{Ts} defense is about average", "{T} are ordinary on defense", "{T} land in the middle of the pack on defense", "{Ts} defense won't win or lose many games by itself"],
            ["{T} leak points", "Stops have been hard to find for {T}", "{Ts} defense has been below par"],
            ["{T} have one of the league's worst defenses", "Just about everyone scores on {T}", "{T} can't keep teams off the scoreboard"]][d]
    verdict = Beat("v", 10, [1, 1, 0, -1, -1][d], lead, [], st("drtg"))
    ins, out_ = rk("o_fg2_pct"), rk("o_fg3_pct")
    b = []
    if ins <= 8 and out_ >= N - 9:
        b.append(Beat("split", 8, 0, (), ["they protect the paint and pay for it at the three-point line", "nothing comes easy inside, but shooters get their looks"], st("o_fg2_pct", "o_fg3_pct"), "shot"))
    elif out_ <= 8 and ins >= N - 9:
        b.append(Beat("split", 8, 0, (), ["they run shooters off the line, but the paint is there for the taking", "they take away the three and give up the drive"], st("o_fg3_pct", "o_fg2_pct"), "shot"))
    elif ins <= 8:
        b.append(Beat("ins", 7, 1, (), ["the paint is their territory", "finishing over them inside is hard work"], st("o_fg2_pct", "o_paint_100"), "shot"))
    elif out_ <= 8:
        b.append(Beat("outs", 6.5, 1, (), ["teams don't shoot it well from deep against them", "shooters have had a hard time against them"], st("o_fg3_pct"), "shot"))
    elif ins >= N - 6:
        b.append(Beat("ins", 7, -1, (), ["teams get what they want inside", "the paint is too easy to score in"], st("o_fg2_pct", "o_paint_100"), "shot"))
    elif out_ >= N - 6:
        b.append(Beat("outs", 6.5, -1, (), ["they get hurt from three", "opponents have shot it very well from deep"], st("o_fg3_pct"), "shot"))
    for k, hi, lo in [("o_tov_pct", ["they create turnovers better than most", "their hands are always active, and the turnovers follow"], ["they almost never take the ball away", "opponents can run their offense without worrying about steals"]),
                      ("drb_pct", ["they finish the job with the rebound", "one shot is usually all an opponent gets"], ["rebounding undoes a lot of their good work", "they give up too many second chances"]),
                      ("o_ftr", ["they do it without fouling", "they stay out of foul trouble"], ["they foul far too much", "they put teams on the line too often"]),
                      ("o_fb_100", ["they get back", "nobody gets much on the break against them"], ["teams run on them", "getting back in transition has been a problem"])]:
        if rk(k) <= 6:
            b.append(Beat(k, 6 - rk(k) / 10, 1, (), hi, st(k)))
        elif rk(k) >= N - 5:
            b.append(Beat(k, 6 - (N - rk(k)) / 10, -1, (), lo, st(k)))
    if len(b) < 2:
        b.append(bestworst([(rank_p(rk("o_efg"), N), "contesting shots", st("o_efg")[0]), (rank_p(rk("o_tov_pct"), N), "forcing turnovers", st("o_tov_pct")[0]),
                            (rank_p(rk("drb_pct"), N), "on the glass", st("drb_pct")[0]), (rank_p(rk("o_ftr"), N), "avoiding fouls", st("o_ftr")[0])], v, b))
        if b[-1]:
            b[-1].follow = [x.replace("they were better", "they've been better").replace("they did fine", "they've done fine").replace("their best work came", "their best work has come").replace("their worst ", "their worst ").replace("the good came", "the good has come")
                            .replace("came up short", "come up short").replace("what they gained", "what they gain").replace("they gave back", "they give back").replace("of the trouble came", "of the trouble has come")
                            for x in b[-1].follow]
    x = weave(v, verdict, b, fillers(name, name), 4, st("drtg", "o_efg", "o_tov_pct", "drb_pct", "o_ftr", "o_fg3_pct"), open_with=0)
    return {"text": x["text"], "stats": x["stats"]}


def how_to_beat(S, R, t, name, v):
    """Up to three game-plan notes, the worst weakness first."""
    N = len(S)
    cand = {
        "o_fg3_pct": ["Let it fly. Shooters have found plenty of room against them, so move the ball and take the open three.", "Bomb away. They haven't been able to run people off the three-point line."],
        "o_fg2_pct": ["Attack the basket. They don't stop much inside, so drive and post up rather than settle.", "Get to the rim. Jumpers let them off the hook."],
        "drb_pct": ["Send people to the offensive glass. They don't finish possessions with a rebound often enough.", "Crash the boards, because a miss against them isn't always the end of the trip."],
        "o_ftr": ["Drive into bodies and draw fouls. They reach.", "Get to the line early and often. They foul too much to hold up against pressure."],
        "o_fb_100": ["Run on them. They're slow to get back.", "Push it off every miss, since their transition defense has been a weak spot."],
        "tov_pct": ["Get into the ball. They'll turn it over if you make them uncomfortable.", "Pressure pays off here. They cough it up more than most."],
        "efg": ["Make them beat you with jumpers. Pack the paint and live with the contested ones.", "Load up inside and dare them to shoot, because the shots haven't been falling."],
        "orb_pct": ["Rebound and go. They don't chase their own misses, so there's room to leak out."],
        "fg3_pct": ["Give help off their shooters. The three hasn't been a weapon for them.", "Let them prove it from deep before you send anyone out there."],
    }
    out = [{"text": v.pick(cand[k]), "stats": [_stat(S, R, k, t)]} for k in sorted(cand, key=lambda k: -R[k][t]) if R[k][t] >= N - 9][:3]
    return out or [{"text": "There's no glaring hole. Win the possession game: limit turnovers, keep them off the offensive glass, and make your open threes.",
                    "stats": [_stat(S, R, k, t) for k in ("tov_pct", "orb_pct", "o_fg3_pct")]}]


# matchups: (offense key of team A, defense key of team B, label A, label B, weight)
PHASES = [
    ("efg", "o_efg", "shooting", "shot defense", 1.0),
    ("fg3_pct", "o_fg3_pct", "three-point shooting", "three-point defense", 0.5),
    ("fg2_pct", "o_fg2_pct", "inside scoring", "interior defense", 0.5),
    ("tov_pct", "o_tov_pct", "ball security", "ball pressure", 0.6),
    ("orb_pct", "drb_pct", "offensive rebounding", "defensive rebounding", 0.5),
    ("ftr", "o_ftr", "free-throw attack", "foul discipline", 0.3),
    ("fb_100", "o_fb_100", "transition game", "transition defense", 0.3),
]


def _z(s, d):
    s = s * d
    return (s - s.mean()) / (s.std() or 1)


def matchup_table(S):
    """M[a][b]: how well team a matches up with team b (both ends)."""
    teams = list(S.index)
    Z = {}
    for ok, dk, _, _, _ in PHASES:
        Z[ok] = _z(S[ok], RANK_KEYS[ok])
        Z[dk] = _z(S[dk], RANK_KEYS[dk])
    q = _z(S["nrtg"], 1)
    M = {}
    for a in teams:
        M[a] = {}
        for b in teams:
            if a == b:
                continue
            style = 0.0
            for ok, dk, _, _, w in PHASES:
                style += w * (Z[ok][a] - Z[dk][b])  # my offense vs their defense
                style += w * (Z[dk][a] - Z[ok][b])  # my defense vs their offense
            M[a][b] = (q[a] - q[b], style)
    # regress style on quality so the style part is what quality doesn't explain
    xs = np.array([v[0] for a in M for v in M[a].values()])
    ys = np.array([v[1] for a in M for v in M[a].values()])
    beta = float(np.polyfit(xs, ys, 1)[0]) if len(xs) > 2 else 0
    res = ys - beta * xs
    sd_q, sd_r = xs.std() or 1, res.std() or 1
    out = {}
    for a in M:
        out[a] = {b: v[0] / sd_q + (v[1] - beta * v[0]) / sd_r for b, v in M[a].items()}
    return out


def matchups(S, R, M, t, names, n=5):
    order = sorted(M[t].items(), key=lambda x: -x[1])

    def reasons(b, good):
        out = []
        for ok, dk, ol, dl, w in PHASES:
            for x, xk, y, yk, xl, yl in ((t, ok, b, dk, ol, dl), (b, ok, t, dk, ol, dl)):
                # x's offense phase vs y's defense phase
                rx, ry = R[xk][x], R[yk][y]
                gap = ry - rx  # positive = offense better ranked than defense
                if x == t and good and gap >= 10 and rx <= 12:
                    out.append((gap * w, f"{names[t]} {xl} ({ordinal(rx)}) vs. {names[b]} {yl} ({ordinal(ry)})"))
                if x == b and good and -gap >= 10 and ry <= 12:
                    out.append((-gap * w, f"{names[t]} {yl} ({ordinal(ry)}) vs. {names[b]} {xl} ({ordinal(rx)})"))
                if x == t and not good and -gap >= 10 and ry <= 12:
                    out.append((-gap * w, f"{names[t]} {xl} ({ordinal(rx)}) vs. {names[b]} {yl} ({ordinal(ry)})"))
                if x == b and not good and gap >= 10 and rx <= 12:
                    out.append((gap * w, f"{names[b]} {xl} ({ordinal(rx)}) vs. {names[t]} {yl} ({ordinal(ry)})"))
        out = [x for _, x in sorted(out, key=lambda z: -z[0])][:3]
        if not out:
            out = [f"Net rating: {names[t]} {ordinal(R['nrtg'][t])}, {names[b]} {ordinal(R['nrtg'][b])}"]
        return out

    return {"best": [{"team": b, "why": reasons(b, True)} for b, _ in order[:n]],
            "worst": [{"team": b, "why": reasons(b, False)} for b, _ in order[::-1][:n]]}


def scouting(S, R, M, t, the, names):
    good, bad = strengths_weaknesses(S, R, t)
    said = set()
    return {"offense": offense_identity(S, R, t, the[t], Voice(t + "o", said)), "defense": defense_identity(S, R, t, the[t], Voice(t + "d", said)),
            "strengths": good, "weaknesses": bad, "beat": how_to_beat(S, R, t, the[t], Voice(t + "b", said)),
            "matchups": matchups(S, R, M, t, names)}


# --- preview blurbs -------------------------------------------------------------
# unit: (the opponent's answer to it, plain name, phrases when good, phrases when bad)
UNITS = {
    "efg": ("o_efg", "shooting", ["shoot it well", "make a lot of their shots"], ["don't shoot it well", "miss too many shots"]),
    "fg3_pct": ("o_fg3_pct", "three-point shooting", ["shoot the three well", "can beat you from deep"], ["have trouble making threes", "don't get much from the three-point line"]),
    "tov_pct": ("o_tov_pct", "ball security", ["take good care of the ball", "rarely turn it over"], ["turn the ball over too much", "are loose with the ball"]),
    "orb_pct": ("drb_pct", "offensive rebounding", ["go get their own misses", "are a handful on the offensive glass"], ["rarely get second chances", "don't do much on the offensive glass"]),
    "ftr": ("o_ftr", "getting to the line", ["get to the foul line a lot", "draw plenty of fouls"], ["seldom get to the foul line", "don't draw many fouls"]),
    "o_efg": ("efg", "shot defense", ["make opponents take tough shots", "contest nearly everything"], ["give up too many good looks", "let opponents shoot a high percentage"]),
    "o_fg3_pct": ("fg3_pct", "three-point defense", ["defend the three-point line well", "don't get beat from deep very often"], ["get hurt by the three", "leave shooters open"]),
    "o_tov_pct": ("tov_pct", "forcing turnovers", ["force a lot of turnovers", "pressure the ball and come away with it"], ["rarely take the ball away", "don't force many turnovers"]),
    "drb_pct": ("orb_pct", "defensive rebounding", ["clean up the defensive glass", "end possessions with a rebound"], ["give up too many offensive rebounds", "have trouble finishing possessions with a rebound"]),
    "o_ftr": ("ftr", "defending without fouling", ["defend without fouling", "keep opponents off the foul line"], ["foul too much", "send teams to the line too often"]),
}
# what follows when a unit meets a weak answer (edge) or a strong one (risk)
THEN = {
    "efg": (["good looks shouldn't be hard to find", "the shots ought to be there"], ["points could be hard to come by", "every basket may have to be earned"]),
    "fg3_pct": (["this could be a big game from deep", "expect the threes to go up early and often"], ["the three may not bail them out", "they'll need to find points closer in"]),
    "tov_pct": (["they should get a shot up nearly every trip", "wasted possessions shouldn't be an issue"], ["live-ball turnovers could swing this one", "sloppy stretches could get expensive"]),
    "orb_pct": (["second chances should be there", "misses may not matter as much as usual"], ["one shot may be all they get each trip", "they'll have to make the first one count"]),
    "ftr": (["it could be a long parade to the line", "foul trouble is a real possibility"], ["easy points at the line may not come", "they'll have to score from the field"]),
    "o_efg": (["points should be hard to come by", "it could be a frustrating game for those shooters"], ["the closeouts will have to be sharper than usual", "this could turn into a shootout they don't want"]),
    "o_tov_pct": (["there should be some easy points off mistakes", "a few steals could turn into a run"], ["they'll need to get their stops the hard way", "don't count on many extra possessions"]),
    "drb_pct": (["one and done should be the theme", "second chances should be scarce"], ["boxing out has to be the priority", "second chances could pile up"]),
}


def preview(S, R, t, o, the, said=None):
    """Strengths and weaknesses of team t against opponent o."""
    N = len(S)
    def item(k):
        ok, noun, good, bad = UNITS[k]
        return {"noun": noun, "good": good, "bad": bad, "vgood": UNITS[ok][2], "vbad": UNITS[ok][3], "edge": THEN[k][0], "risk": THEN[k][1],
                "r": R[k][t], "ro": R[ok][o], "n": N, "stats": [_stat(S, R, k, t, t), _stat(S, R, ok, o, o)]}
    items = sorted(THEN, key=lambda k: R[k][t])
    strong = [item(k) for k in items if R[k][t] <= 10][:2]
    weak = [item(k) for k in items[::-1] if R[k][t] >= N - 9][:2]
    return preview_text(the[t], the[o], strong, weak, [item(k) for k in items[:2]], item(items[-1]), Voice(t + o, said))
