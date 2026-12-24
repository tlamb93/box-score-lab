"""NHL fingerprints, scouting reports, matchups and preview write-ups, from
season totals (see stats.season)."""
import numpy as np

from prose import Beat, Voice, bestworst, names as fillers, preview_text, rank_p, stat, weave
from ..nba.story import ordinal

# (key, label, direction) for each spoke, clockwise from the top. Four groups
# of three; defense spoke i is the answer to offense spoke i.
#   top (11, 0, 1): finishing   right (2-4): shot volume
#   bottom (5-7): dangerous chances   left (8-10): special teams
FP_OFF = [("quality", "Shot quality", 1), ("finish60", "Finishing", 1),
          ("cf60_5", "Shot attempts", 1), ("sf60", "Shots on goal", 1), ("xgf60_5", "5v5 xG", 1),
          ("hd60", "High danger", 1), ("reb60", "Rebounds", 1), ("rush60", "Rush chances", 1),
          ("pen_drawn60", "Drawing penalties", 1), ("ppxg60", "PP chances", 1), ("pp_pct", "Power play", 1),
          ("sh_pct", "Shooting %", 1)]
FP_DEF = [("o_quality", "Shot quality allowed", -1), ("gsax60", "Goaltending", 1),
          ("ca60_5", "Attempts allowed", -1), ("sa60", "Shots allowed", -1), ("xga60_5", "5v5 xG allowed", -1),
          ("o_hd60", "High danger allowed", -1), ("o_reb60", "Rebounds allowed", -1), ("o_rush60", "Rush allowed", -1),
          ("pen_taken60", "Discipline", -1), ("pkxga60", "PK chances allowed", -1), ("pk_pct", "Penalty kill", 1),
          ("sv_pct", "Save %", 1)]
RANK_KEYS = {k: d for k, _, d in FP_OFF + FP_DEF}
RANK_KEYS.update({"xg_pct5": 1, "xg_pct": 1, "cf_pct5": 1, "gf_gp": 1, "ga_gp": -1, "gd_gp": 1, "xgf_gp": 1, "xga_gp": -1})


def _pct_rank(s, d):
    r = (s * d).rank(method="average")
    return (r - 1) / max(1, len(s) - 1) * 100


def season_fingerprint(S, team):
    out = {}
    for side, spokes in (("offense", FP_OFF), ("defense", FP_DEF)):
        out[side] = {"axes": [l for _, l, _ in spokes],
                     "values": [[round(float(_pct_rank(S[k], d)[team])) if S[k].notna()[team] else None for k, _, d in spokes]]}
    out["proe"] = [None]
    return out


def game_fingerprint(pct, idx):
    out = {}
    for side, spokes in (("offense", FP_OFF), ("defense", FP_DEF)):
        out[side] = {"axes": [l for _, l, _ in spokes],
                     "values": [[None if i is None else pct[k][i] for k, _, _ in spokes] for i in idx]}
    out["proe"] = [None, None]
    return out


def ranks(S):
    return {k: (S[k] * d).rank(ascending=False, method="min").fillna(len(S)).astype(int) for k, d in RANK_KEYS.items() if k in S}


pc = lambda v, d=1: f"{v * 100:.{d}f}%"
sv = lambda v: f"{v:.3f}".lstrip("0")
TRAITS = [
    ("xg_pct5", "Overall", "Controlling play", lambda v: f"{pc(v)} of 5-on-5 expected goals"),
    ("xgf60_5", "Offense", "Creating chances", lambda v: f"{v:.2f} xG per 60 at 5-on-5"),
    ("cf60_5", "Offense", "Shot volume", lambda v: f"{v:.1f} attempts per 60 at 5-on-5"),
    ("quality", "Offense", "Shot quality", lambda v: f"{v:.3f} xG per unblocked attempt"),
    ("hd60", "Offense", "Getting to the net", lambda v: f"{v:.1f} high-danger chances per 60"),
    ("rush60", "Offense", "Rush offense", lambda v: f"{v:.1f} rush chances per 60"),
    ("finish60", "Offense", "Finishing", lambda v: f"{v:+.2f} goals above expected per 60"),
    ("pp_pct", "Offense", "Power play", lambda v: f"{pc(v)} conversion"),
    ("pen_drawn60", "Offense", "Drawing penalties", lambda v: f"{v:.2f} penalties drawn per 60"),
    ("xga60_5", "Defense", "Limiting chances", lambda v: f"{v:.2f} xG allowed per 60 at 5-on-5"),
    ("ca60_5", "Defense", "Suppressing shots", lambda v: f"{v:.1f} attempts allowed per 60 at 5-on-5"),
    ("o_hd60", "Defense", "Protecting the slot", lambda v: f"{v:.1f} high-danger chances allowed per 60"),
    ("o_rush60", "Defense", "Rush defense", lambda v: f"{v:.1f} rush chances allowed per 60"),
    ("sv_pct", "Defense", "Goaltending", lambda v: f"{sv(v)} save percentage"),
    ("gsax60", "Defense", "Saves above expected", lambda v: f"{v:+.2f} goals saved above expected per 60"),
    ("pk_pct", "Defense", "Penalty kill", lambda v: f"{pc(v)} killed"),
    ("pen_taken60", "Defense", "Discipline", lambda v: f"{v:.2f} penalties taken per 60"),
]


def strengths_weaknesses(S, R, t, n=5):
    N = len(S)
    items = [(R[k][t], side, f"{label} ({f(S.at[t, k])})") for k, side, label, f in TRAITS if k in R and S[k].notna()[t]]
    good = sorted([x for x in items if x[0] <= 6], key=lambda x: x[0])[:n] or sorted(items, key=lambda x: x[0])[:2]
    bad = sorted([x for x in items if x[0] >= N - 5], key=lambda x: -x[0])[:n] or sorted(items, key=lambda x: -x[0])[:2]
    f = lambda xs: [{"rank": int(r), "side": s, "text": txt} for r, s, txt in xs]
    return f(good), f(bad)


LAB = {"xg_pct5": ("5v5 xG%", "pct1"), "xgf60_5": ("5v5 xG/60", "num2"), "cf60_5": ("5v5 attempts/60", "num1"), "quality": ("xG per attempt", "num2"), "hd60": ("High-danger/60", "num1"),
       "rush60": ("Rush chances/60", "num1"), "finish60": ("Goals above exp./60", "signed2"), "sh_pct": ("Shooting %", "pct1"), "pp_pct": ("Power play", "pct1"), "pen_drawn60": ("Penalties drawn/60", "num1"),
       "gf_gp": ("Goals/game", "num2"), "ga_gp": ("Goals allowed/game", "num2"), "xga60_5": ("5v5 xG allowed/60", "num2"), "ca60_5": ("5v5 attempts allowed/60", "num1"),
       "o_hd60": ("High-danger allowed/60", "num1"), "o_rush60": ("Rush chances allowed/60", "num1"), "sv_pct": ("Save %", "sv"), "gsax60": ("GSAx/60", "signed2"), "pk_pct": ("Penalty kill", "pct1"),
       "pen_taken60": ("Penalties taken/60", "num1")}


def _stat(S, R, k, t, team=None):
    lab, f = LAB[k]
    v = S.at[t, k]
    return None if v != v else stat(lab, float(v), f, rank_p(R[k][t], len(S)), R[k][t], team)


def _band(r):
    return next((i for i, c in enumerate((5, 12, 20, 27)) if r <= c), 4)


def offense_identity(S, R, t, name, v):
    rk, N = (lambda k: R[k][t]), len(S)
    st = lambda *ks: [_stat(S, R, k, t) for k in ks]
    i = _band(rk("xgf60_5"))
    lead = [["{T} create chances as well as anyone in the league", "Few teams spend as much time around the net as {T}", "{Ts} attack is one of the best around"],
            ["{T} have a good offense", "{T} create more than their share of chances", "{Ts} attack is better than most"],
            ["{T} are about average at creating chances", "{Ts} attack is middle of the road", "{T} generate about as much as the typical team"],
            ["{T} don't create quite enough", "Chances have been a little scarce for {T}", "{Ts} attack has been a step behind most of the league"],
            ["{T} have trouble creating anything", "{Ts} attack is one of the weakest in the league", "Good chances are rare for {T}"]][i]
    verdict = Beat("v", 10, [1, 1, 0, -1, -1][i], lead, ["the overall chance creation is " + ["excellent", "good", "average", "below average", "near the bottom of the league"][i]], st("xgf60_5", "gf_gp"))
    b = []
    vol, qual = rk("cf60_5"), rk("quality")
    if vol <= 8 and qual >= N - 10:
        b.append(Beat("volume", 7, 0, ["{T} shoot from everywhere"], ["they throw a lot of pucks at the net, though many come from the outside", "it's a volume approach, with more shots than great looks"], st("cf60_5", "quality"), "style"))
    elif qual <= 8 and vol >= N - 10:
        b.append(Beat("quality", 7, 0, ["{T} pick their spots"], ["they don't shoot a lot, but the shots they take are good ones", "they'd rather wait for the right look than pile up shots"], st("quality", "cf60_5"), "style"))
    elif qual <= 8:
        b.append(Beat("danger", 6.8, 1, (), ["they get to the dangerous areas", "the looks they get are good ones"], st("quality", "hd60"), "style"))
    elif rk("hd60") >= N - 5:
        b.append(Beat("outside", 6.6, -1, (), ["too much of the offense stays on the outside", "they don't get to the net enough"], st("hd60", "quality"), "style"))
    if rk("rush60") <= 5:
        b.append(Beat("rush", 6, 1, ["{T} are dangerous off the rush"], ["they hurt teams in transition", "they're a threat every time the puck turns over"], st("rush60")))
    elif rk("rush60") >= N - 3:
        b.append(Beat("rush", 4.5, -1, (), ["the rush gives them almost nothing", "they rarely catch anyone in transition"], st("rush60")))
    fin = rk("finish60")
    if fin <= 5:
        b.append(Beat("finish", 6.6, 1, (), ["they've been finishing at a rate that may be hard to keep up", "the puck has been going in more often than the chances suggest it should"], st("finish60", "sh_pct")))
    elif fin >= N - 5:
        b.append(Beat("finish", 6.6, -1, (), ["they haven't finished their chances, so more goals could be on the way", "the goals haven't matched the chances, and some of that is bad luck"], st("finish60", "sh_pct")))
    pp = rk("pp_pct")
    if pp <= 6:
        b.append(Beat("pp", 6.2, 1, ["The power play drives {T}"] if i > 1 else (), ["the power play is a weapon", "taking a penalty against them is asking for trouble"], st("pp_pct")))
    elif pp >= N - 5:
        b.append(Beat("pp", 6.2, -1, (), ["the power play has been a problem", "the power play hasn't given them much"], st("pp_pct")))
    if len(b) < 2:
        b.append(_tense(bestworst([(rank_p(rk(k), N), w, st(k)[0]) for k, w in {"hd60": "around the net", "cf60_5": "in shot volume", "pp_pct": "on the power play", "rush60": "off the rush"}.items()], v, b)))
    x = weave(v, verdict, b, fillers(name, name), 5, st("xgf60_5", "gf_gp", "hd60", "cf60_5", "finish60", "pp_pct"), open_with=.4)
    return {"text": x["text"], "stats": x["stats"]}


def _tense(x):
    if x:
        x.follow = [y.replace("they were better", "they've been better").replace("their best work came", "their best work has come") for y in x.follow if y.startswith(("they were better", "their best"))] \
            or [y.replace("came up short", "have come up short").replace("trouble came", "trouble has come") for y in x.follow]
    return x


def defense_identity(S, R, t, name, v):
    rk, N = (lambda k: R[k][t]), len(S)
    st = lambda *ks: [_stat(S, R, k, t) for k in ks]
    i, g = _band(rk("xga60_5")), rk("gsax60")
    lead = [["{T} don't give up much of anything", "{T} are among the best in the league at shutting teams down", "Chances against {T} are hard to come by"],
            ["{T} defend well", "{T} do a good job of limiting chances", "{T} keep most games under control defensively"],
            ["{T} are average defensively", "{Ts} team defense is neither a strength nor a weakness", "{T} give up about as much as the typical team"],
            ["{T} give up a little too much", "{Ts} team defense has been leaky", "Opponents find their chances against {T}"],
            ["{T} give up chances in bunches", "{T} have one of the leakiest defenses in the league", "{T} spend far too much time defending"]][i]
    verdict = Beat("v", 10, [1, 1, 0, -1, -1][i], lead, [], st("xga60_5", "ga_gp"))
    b = []
    if g <= 6:
        b.append(Beat("goalie", 7.4, 1, (), ["the goaltending has covered for a lot of it" if i >= 3 else "the goaltending makes it even harder" if i <= 1 else "the goaltending has been the difference", "the goalies have been stopping pucks they had no business stopping"], st("gsax60", "sv_pct")))
    elif g >= N - 5:
        b.append(Beat("goalie", 7.4, -1, (), ["the goaltending has let them down", "the goalies haven't made enough saves", "too many stoppable shots have gone in"], st("gsax60", "sv_pct")))
    if rk("o_hd60") <= 6:
        b.append(Beat("slot", 6, 1, (), ["they keep people away from the front of the net", "the slot is well guarded"], st("o_hd60")))
    elif rk("o_hd60") >= N - 5:
        b.append(Beat("slot", 6, -1, (), ["opponents get to the net too easily", "the front of the net is too open"], st("o_hd60")))
    if rk("o_rush60") <= 5:
        b.append(Beat("rush", 5.2, 1, (), ["nobody gets much off the rush against them"], st("o_rush60")))
    elif rk("o_rush60") >= N - 4:
        b.append(Beat("rush", 5.2, -1, (), ["they get caught in transition", "they give up too much off the rush"], st("o_rush60")))
    pk = rk("pk_pct")
    if pk <= 6:
        b.append(Beat("pk", 5.8, 1, (), ["the penalty kill is a strength", "they can kill a penalty"], st("pk_pct")))
    elif pk >= N - 5:
        b.append(Beat("pk", 5.8, -1, (), ["the penalty kill has cost them", "they've had trouble killing penalties"], st("pk_pct")))
    if rk("pen_taken60") >= N - 4:
        b.append(Beat("disc", 5, -1, (), ["they take too many penalties", "discipline has been an issue"], st("pen_taken60")))
    elif rk("pen_taken60") <= 4:
        b.append(Beat("disc", 4.6, 1, (), ["they stay out of the box"], st("pen_taken60")))
    if len(b) < 2:
        b.append(_tense(bestworst([(rank_p(rk(k), N), w, st(k)[0]) for k, w in {"o_hd60": "protecting the slot", "ca60_5": "limiting shots", "pk_pct": "on the penalty kill", "sv_pct": "in net"}.items()], v, b)))
    x = weave(v, verdict, b, fillers(name, name), 4, st("xga60_5", "ga_gp", "sv_pct", "o_hd60", "pk_pct", "ca60_5"), open_with=0)
    return {"text": x["text"], "stats": x["stats"]}


def how_to_beat(S, R, t, name, v):
    N = len(S)
    cand = {
        "o_hd60": ["Get to the net. They have trouble keeping people out of the slot.", "Crash the crease. Bodies in front have caused them problems all season."],
        "o_rush60": ["Attack in transition. They get caught up ice.", "Move it up quickly. They're at their worst defending the rush."],
        "ca60_5": ["Shoot early and often. They let teams fire away.", "Keep the pucks coming. They don't do much to slow down shot volume."],
        "gsax60": ["Test the goalie. The saves haven't been there.", "Put pucks on net, even the ordinary ones. Some have been going in."],
        "pen_taken60": ["Make them chase. They'll take a penalty sooner or later.", "Keep your feet moving and draw the call. They take plenty."],
        "pk_pct": ["Make the power play count. Their penalty kill has been shaky.", "Win a power play and be patient with it. Their kill gives up looks."],
        "cf60_5": ["Hang on to the puck. They don't generate many shots as it is.", "Play in their end. They need a lot of zone time to threaten anyone."],
        "quality": ["Let them shoot from distance. Protect the slot and live with the rest."],
        "pp_pct": ["Play physical. Their power play hasn't made teams pay."],
    }
    out = [{"text": v.pick(cand[k]), "stats": [_stat(S, R, k, t)]} for k in sorted(cand, key=lambda k: -R[k][t]) if R[k][t] >= N - 9 and S[k].notna()[t]][:3]
    return out or [{"text": "There's no glaring hole. Win the 5-on-5 shot battle and get a save or two.", "stats": [_stat(S, R, "xg_pct5", t)]}]


PHASES = [
    ("xgf60_5", "xga60_5", "5-on-5 chance creation", "5-on-5 chance suppression", 1.0),
    ("hd60", "o_hd60", "net-front offense", "slot defense", 0.6),
    ("rush60", "o_rush60", "rush offense", "rush defense", 0.4),
    ("sh_pct", "sv_pct", "finishing", "goaltending", 0.5),
    ("pp_pct", "pk_pct", "power play", "penalty kill", 0.4),
    ("pen_drawn60", "pen_taken60", "drawing penalties", "discipline", 0.2),
]


def _z(s, d):
    s = s * d
    return (s - s.mean()) / (s.std() or 1)


def matchup_table(S):
    teams = list(S.index)
    Z = {}
    for ok, dk, _, _, _ in PHASES:
        Z[ok], Z[dk] = _z(S[ok].fillna(S[ok].mean()), RANK_KEYS[ok]), _z(S[dk].fillna(S[dk].mean()), RANK_KEYS[dk])
    q = _z(S["xg_pct5"], 1) * 0.6 + _z(S["gd_gp"], 1) * 0.4
    M = {}
    for a in teams:
        M[a] = {}
        for b in teams:
            if a != b:
                style = sum(w * ((Z[ok][a] - Z[dk][b]) + (Z[dk][a] - Z[ok][b])) for ok, dk, _, _, w in PHASES)
                M[a][b] = (q[a] - q[b], style)
    xs = np.array([v[0] for a in M for v in M[a].values()])
    ys = np.array([v[1] for a in M for v in M[a].values()])
    beta = float(np.polyfit(xs, ys, 1)[0]) if len(xs) > 2 else 0
    res = ys - beta * xs
    sq, sr = xs.std() or 1, res.std() or 1
    return {a: {b: v[0] / sq + (v[1] - beta * v[0]) / sr for b, v in M[a].items()} for a in M}


def matchups(S, R, M, t, names, n=5):
    order = sorted(M[t].items(), key=lambda x: -x[1])

    def reasons(b, good):
        out = []
        for ok, dk, ol, dl, w in PHASES:
            for x, y in ((t, b), (b, t)):
                rx, ry = R[ok][x], R[dk][y]
                gap = ry - rx
                mine = x == t
                if good and ((mine and gap >= 10 and rx <= 12) or (not mine and -gap >= 10 and ry <= 12)):
                    out.append((abs(gap) * w, f"{names[x]} {ol} ({ordinal(rx)}) vs. {names[y]} {dl} ({ordinal(ry)})"))
                if not good and ((mine and -gap >= 10 and ry <= 12) or (not mine and gap >= 10 and rx <= 12)):
                    out.append((abs(gap) * w, f"{names[x]} {ol} ({ordinal(rx)}) vs. {names[y]} {dl} ({ordinal(ry)})"))
        out = [x for _, x in sorted(out, key=lambda z: -z[0])][:3]
        return out or [f"5-on-5 xG%: {names[t]} {ordinal(R['xg_pct5'][t])}, {names[b]} {ordinal(R['xg_pct5'][b])}"]

    return {"best": [{"team": b, "why": reasons(b, True)} for b, _ in order[:n]],
            "worst": [{"team": b, "why": reasons(b, False)} for b, _ in order[::-1][:n]]}


def scouting(S, R, M, t, the, names):
    good, bad = strengths_weaknesses(S, R, t)
    said = set()
    return {"offense": offense_identity(S, R, t, the[t], Voice(t + "o", said)), "defense": defense_identity(S, R, t, the[t], Voice(t + "d", said)),
            "strengths": good, "weaknesses": bad, "beat": how_to_beat(S, R, t, the[t], Voice(t + "b", said)), "matchups": matchups(S, R, M, t, names)}


# unit: (the opponent's answer to it, plain name, phrases when good, phrases when bad)
UNITS = {
    "xgf60_5": ("xga60_5", "5-on-5 offense", ["create a lot at 5-on-5", "drive play and generate chances"], ["don't create much at 5-on-5", "have trouble generating chances"]),
    "hd60": ("o_hd60", "getting to the net", ["get to the front of the net", "live around the crease"], ["rarely get to the front of the net", "do most of their shooting from the outside"]),
    "rush60": ("o_rush60", "the rush", ["are dangerous off the rush", "strike quickly in transition"], ["don't get much off the rush", "are quiet in transition"]),
    "sh_pct": ("sv_pct", "finishing", ["bury their chances", "finish what they create"], ["haven't been finishing their chances", "have gone cold around the net"]),
    "pp_pct": ("pk_pct", "the power play", ["have a dangerous power play", "make teams pay on the power play"], ["have a power play that isn't scaring anyone", "don't get much from the power play"]),
    "xga60_5": ("xgf60_5", "limiting chances", ["don't give up many chances", "keep things quiet in their own end"], ["give up too many chances", "spend too much time in their own end"]),
    "o_hd60": ("hd60", "protecting the slot", ["protect the slot", "keep the front of the net clear"], ["let teams get to the net", "leave the slot open"]),
    "o_rush60": ("rush60", "defending the rush", ["defend the rush well", "don't get caught up ice"], ["give up too much off the rush", "get caught up ice"]),
    "sv_pct": ("sh_pct", "goaltending", ["have been getting saves", "have been strong in net"], ["haven't been getting enough saves", "have been shaky in net"]),
    "gsax60": ("finish60", "goaltending", ["have been getting big saves", "have goalies who are stealing goals"], ["haven't been getting enough saves", "have been let down by their goaltending"]),
    "finish60": ("gsax60", "finishing", ["finish better than their chances suggest", "bury their looks"], ["haven't been finishing their chances", "have left goals on the table"]),
    "pk_pct": ("pp_pct", "the penalty kill", ["kill penalties well", "have a stingy penalty kill"], ["have trouble killing penalties", "have a leaky penalty kill"]),
}
# what follows when a unit meets a weak answer, and a strong one
THEN = {
    "xgf60_5": (["the chances should be there", "expect them to have the puck a lot"], ["chances could be hard to come by", "it may take a greasy goal or two"]),
    "hd60": (["expect traffic and rebounds", "it could get busy around that crease"], ["they'll have to win battles in front to get anything", "a lot of shots may come from distance"]),
    "rush60": (["odd-man rushes should come", "one bad pinch could end up in the net"], ["they may have to grind for their looks", "the easy ones in transition may not be there"]),
    "sh_pct": (["a few should go in", "it could be a long day for the goalie"], ["they'll need to beat a hot goalie", "one goal could feel like three"]),
    "pp_pct": (["special teams could decide it", "one trip to the box could be costly"], ["the power play may not bail them out", "they'll have to do it at even strength"]),
    "xga60_5": (["goals should be scarce", "it could be a quiet game at that end"], ["it'll take structure to keep this close", "they could be hemmed in for long stretches"]),
    "gsax60": (["the goalie could steal it", "it'll take something special to score"], ["the goalie is going to be tested", "they'll need better in net than they've been getting"]),
    "pk_pct": (["penalties shouldn't hurt much", "they can afford a trip to the box"], ["staying out of the box matters", "a parade to the penalty box would be trouble"]),
}


def preview(S, R, t, o, the, said=None):
    N = len(S)
    def item(k):
        ok, noun, good, bad = UNITS[k]
        return {"noun": noun, "good": good, "bad": bad, "vgood": UNITS[ok][2], "vbad": UNITS[ok][3], "edge": THEN[k][0], "risk": THEN[k][1],
                "r": R[k][t], "ro": R[ok][o], "n": N, "stats": [_stat(S, R, k, t, t), _stat(S, R, ok, o, o)]}
    items = sorted(THEN, key=lambda k: R[k][t])
    strong = [item(k) for k in items if R[k][t] <= 10][:2]
    weak = [item(k) for k in items[::-1] if R[k][t] >= N - 9][:2]
    return preview_text(the[t], the[o], strong, weak, [item(k) for k in items[:2]], item(items[-1]), Voice(t + o, said))
