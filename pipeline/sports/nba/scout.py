"""NBA unit profiles: fingerprints, scouting reports, matchups and preview
write-ups, all from season totals."""
import math
import zlib

import numpy as np
import pandas as pd

from .story import cap, ordinal, pc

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


def offense_identity(S, R, t, name):
    r = S.loc[t]
    rk = lambda k: R[k][t]
    s = []
    N = len(S)
    o = rk("ortg")
    lead = ("one of the league's best offenses" if o <= 5 else "a good offense" if o <= 12 else "a middle-of-the-pack offense" if o <= 20
            else "a below-average offense" if o <= 26 else "one of the league's worst offenses")
    s.append(f"{cap(name)} are {lead} ({ordinal(o)} at {r['ortg']:.1f} points per 100 possessions).")
    # style: pace and shot profile
    pace = rk("pace")
    style = []
    if pace <= 6:
        style.append(f"they play fast ({ordinal(pace)} in pace)")
    elif pace >= N - 5:
        style.append(f"they grind it out ({ordinal(pace)} in pace)")
    v3 = rk("fg3_rate")
    if v3 <= 6:
        style.append(f"they live behind the arc ({pc(r['fg3_rate'])} of shots are threes, {ordinal(v3)})")
    elif v3 >= N - 5:
        style.append(f"they take fewer threes than almost anyone ({ordinal(v3)} in three-point rate) and attack inside")
    if style:
        s.append(f"Stylistically, {' and '.join(style)}.")
    # how they score
    shoot, tov, orb, ftr = rk("efg"), rk("tov_pct"), rk("orb_pct"), rk("ftr")
    best = min([("efg", shoot), ("tov_pct", tov), ("orb_pct", orb), ("ftr", ftr)], key=lambda x: x[1])
    worst = max([("efg", shoot), ("tov_pct", tov), ("orb_pct", orb), ("ftr", ftr)], key=lambda x: x[1])
    good_txt = {"efg": f"shot-making ({ordinal(shoot)} in effective field goal percentage)",
                "tov_pct": f"taking care of the ball ({ordinal(tov)} in turnover rate)",
                "orb_pct": f"crashing the offensive glass ({ordinal(orb)} in offensive rebound rate)",
                "ftr": f"getting to the line ({ordinal(ftr)} in free throw rate)"}
    bad_txt = {"efg": f"they don't shoot it well ({ordinal(shoot)} in eFG%)",
               "tov_pct": f"they're careless with the ball ({ordinal(tov)} in turnover rate)",
               "orb_pct": f"they rarely get second chances ({ordinal(orb)} in offensive rebounding)",
               "ftr": f"they rarely get to the line ({ordinal(ftr)} in free throw rate)"}
    if best[1] <= 10:
        s.append(f"The offense is built on {good_txt[best[0]]}.")
    if worst[1] >= N - 7:
        s.append(f"The weak spot: {bad_txt[worst[0]]}.")
    if rk("ast_rate") <= 5:
        s.append(f"The ball moves, too: {pc(r['ast_rate'])} of their baskets are assisted.")
    elif rk("ast_rate") >= N - 4:
        s.append("It's an isolation-heavy attack, among the league's lowest in assisted baskets.")
    return " ".join(s)


def defense_identity(S, R, t, name):
    r = S.loc[t]
    rk = lambda k: R[k][t]
    s = []
    N = len(S)
    d = rk("drtg")
    lead = ("an elite defense" if d <= 5 else "a good defense" if d <= 12 else "an average defense" if d <= 20
            else "a leaky defense" if d <= 26 else "one of the league's worst defenses")
    s.append(f"On the other end they're {lead} ({ordinal(d)}, {r['drtg']:.1f} allowed per 100).")
    ins, out_ = rk("o_fg2_pct"), rk("o_fg3_pct")
    if ins <= 8 and out_ >= N - 9:
        s.append(f"They protect the paint ({ordinal(ins)} on twos allowed) but give up threes ({ordinal(out_)} in three-point percentage allowed), so expect opponents to bomb away.")
    elif out_ <= 8 and ins >= N - 9:
        s.append(f"They run teams off the line ({ordinal(out_)} in three-point defense) but are soft inside ({ordinal(ins)} on twos allowed).")
    elif ins <= 8:
        s.append(f"The interior is the strength: opponents make just {pc(r['o_fg2_pct'], 1)} of their twos ({ordinal(ins)}).")
    if rk("o_tov_pct") <= 6:
        s.append(f"They're disruptive, forcing turnovers on {pc(r['o_tov_pct'], 1)} of possessions ({ordinal(rk('o_tov_pct'))}).")
    if rk("drb_pct") >= N - 5:
        s.append(f"Finishing possessions is a problem: they're {ordinal(rk('drb_pct'))} in defensive rebounding.")
    elif rk("drb_pct") <= 5:
        s.append(f"They end possessions with the rebound ({ordinal(rk('drb_pct'))} in defensive rebound rate).")
    if rk("o_ftr") >= N - 4:
        s.append(f"They foul too much ({ordinal(rk('o_ftr'))} in opponent free throw rate).")
    if rk("o_fb_100") >= N - 4:
        s.append("Transition defense is a weakness; teams run on them.")
    return " ".join(s[:4])


def how_to_beat(S, R, t, name):
    r = S.loc[t]
    rk = lambda k: R[k][t]
    lg = S.mean(numeric_only=True)
    N = len(S)
    out = []
    cand = [
        ("o_fg3_pct", f"Let it fly. They allow {pc(r['o_fg3_pct'], 1)} from three ({ordinal(rk('o_fg3_pct'))}; league average {pc(lg['o_fg3_pct'], 1)}), so spacing and ball movement should create open looks."),
        ("o_fg2_pct", f"Attack the basket. Opponents make {pc(r['o_fg2_pct'], 1)} of their twos ({ordinal(rk('o_fg2_pct'))}; league {pc(lg['o_fg2_pct'], 1)}), so drive and post rather than settle."),
        ("drb_pct", f"Crash the offensive glass. They rebound only {pc(r['drb_pct'], 1)} of opponent misses ({ordinal(rk('drb_pct'))})."),
        ("o_ftr", f"Draw fouls. They send opponents to the line {r['o_ftr'] * 100:.1f} times per 100 shots ({ordinal(rk('o_ftr'))})."),
        ("o_fb_100", f"Run. They allow {r['o_fb_100']:.1f} fast-break points per 100 possessions ({ordinal(rk('o_fb_100'))})."),
        ("tov_pct", f"Pressure the ball. They turn it over on {pc(r['tov_pct'], 1)} of possessions ({ordinal(rk('tov_pct'))}; league {pc(lg['tov_pct'], 1)})."),
        ("efg", f"Make them beat you with jumpers. They're {ordinal(rk('efg'))} in eFG% ({pc(r['efg'], 1)}), so pack the paint and live with contested shots."),
        ("orb_pct", "Gang-rebound and get out in transition. They don't chase their own misses, so you can leak out."),
        ("fg3_pct", f"Run them off the three-point line; they shoot it {pc(r['fg3_pct'], 1)} ({ordinal(rk('fg3_pct'))}), so make them prove it."),
    ]
    for k, txt in sorted(cand, key=lambda c: -R[c[0]][t]):
        if rk(k) >= N - 9:
            out.append(txt)
        if len(out) == 3:
            break
    if not out:
        out.append("There's no glaring hole. Win the possession game: limit turnovers and offensive rebounds, and make your open threes.")
    return out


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
    return {"offense": offense_identity(S, R, t, the[t]), "defense": defense_identity(S, R, t, the[t]),
            "strengths": good, "weaknesses": bad, "beat": how_to_beat(S, R, t, the[t]),
            "matchups": matchups(S, R, M, t, names)}


# --- preview blurbs -------------------------------------------------------------
PV = {
    # key: (opposing key, strength phrase, weakness phrase, opponent-good phrase, opponent-bad phrase, edge text, risk text)
    "efg": ("o_efg", "making shots", "shooting the ball", "contesting shots", "defending shots",
            "so the looks should be there", "and they make you earn every look"),
    "fg3_pct": ("o_fg3_pct", "shooting threes", "three-point shooting", "running teams off the line", "closing out on shooters",
                "so this could be a big night from deep", "so the long ball may not bail them out"),
    "tov_pct": ("o_tov_pct", "taking care of the ball", "ball security", "forcing turnovers", "creating turnovers",
                "so expect clean, possession-by-possession basketball", "so expect pressure and live-ball turnovers"),
    "orb_pct": ("drb_pct", "crashing the offensive glass", "offensive rebounding", "finishing possessions with the rebound", "defensive rebounding",
                "so second chances should be there", "so one shot may be all they get"),
    "ftr": ("o_ftr", "getting to the free-throw line", "drawing fouls", "defending without fouling", "foul discipline",
            "so expect a parade to the line", "so the whistle may not help them"),
    "o_efg": ("efg", "contesting shots", "shot defense", "shot-making", "shooting",
              "so the shots should be tough", "so they need to be sharp on closeouts"),
    "o_tov_pct": ("tov_pct", "forcing turnovers", "creating turnovers", "ball security", "taking care of the ball",
                  "so they should get some easy points", "so they'll need to get stops the hard way"),
    "drb_pct": ("orb_pct", "finishing possessions", "defensive rebounding", "offensive rebounding", "crashing the glass",
                "so one shot and done should be the theme", "so boxing out is the priority"),
}


def preview(S, R, t, o, the):
    N = len(S)
    nm, on = the[t], the[o]
    items = sorted(PV, key=lambda k: R[k][t])
    strong = [k for k in items if R[k][t] <= 10][:2]
    weak = [k for k in items[::-1] if R[k][t] >= N - 9][:2]
    def rk(k, x):
        return ordinal(R[k][x])
    if strong:
        k = strong[0]
        ok = PV[k][0]
        orank = R[ok][o]
        parts = [f"{cap(nm)} are at their best {PV[k][1]} ({rk(k, t)})"]
        if len(strong) > 1:
            parts[0] += f" and {PV[strong[1]][1]} ({rk(strong[1], t)})"
        s = parts[0] + "."
        if orank >= N - 9:
            s += f" That's the matchup to watch: {on} rank {ordinal(orank)} in {PV[k][4]}, {PV[k][5]}."
        elif orank <= 10:
            s += f" It's strength on strength, though: {on} are {ordinal(orank)} in {PV[k][3]}, {PV[k][6]}."
        else:
            s += f" {cap(on)} are middle of the pack in {PV[k][4]} ({ordinal(orank)})."
    else:
        best = items[:2]
        s = f"Nothing {nm} do is elite, but their best traits are {PV[best[0]][1]} ({rk(best[0], t)}) and {PV[best[1]][1]} ({rk(best[1], t)})."
    if weak:
        k = weak[0]
        ok = PV[k][0]
        orank = R[ok][o]
        w = f"The concern is {PV[k][2]} ({rk(k, t)})"
        if len(weak) > 1:
            w += f", along with {PV[weak[1]][2]} ({rk(weak[1], t)})"
        w += "."
        if orank <= 10:
            w += f" {cap(on)} are built to exploit it ({ordinal(orank)} in {PV[k][3]}), so expect them to test it early."
        elif orank >= N - 9:
            w += f" The good news: {on} rank {ordinal(orank)} in {PV[k][3]}, so it may not get exposed."
        else:
            w += f" {cap(on)} rank {ordinal(orank)} in {PV[k][3]}, so expect them to test it."
    else:
        worst = items[-1]
        w = f"There aren't many holes to pick at. The closest thing is {PV[worst][2]} ({rk(worst, t)})."
    return {"strengths": s, "weaknesses": w}
