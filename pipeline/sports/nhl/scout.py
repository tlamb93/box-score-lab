"""NHL fingerprints, scouting reports, matchups and preview write-ups, from
season totals (see stats.season)."""
import numpy as np

from ..nba.story import cap, ordinal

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


def _tier(r, words):
    return words[0] if r <= 5 else words[1] if r <= 12 else words[2] if r <= 20 else words[3] if r <= 27 else words[4]


def offense_identity(S, R, t, name):
    r, rk, N = S.loc[t], (lambda k: R[k][t]), len(S)
    s = [f"{cap(name)} are {_tier(rk('xgf60_5'), ['one of the best chance-creating teams in the league', 'a good offensive team', 'about average at creating chances', 'below average at creating chances', 'one of the weakest offenses in the league'])} "
         f"({ordinal(rk('xgf60_5'))} in 5-on-5 expected goals per 60, {r['xgf60_5']:.2f}) and score {r['gf_gp']:.2f} goals a game ({ordinal(rk('gf_gp'))})."]
    vol, qual = rk("cf60_5"), rk("quality")
    if vol <= 8 and qual >= N - 10:
        s.append(f"It's a volume attack: lots of attempts ({ordinal(vol)}) but from the outside ({ordinal(qual)} in xG per attempt).")
    elif qual <= 8 and vol >= N - 10:
        s.append(f"They pick their spots: not many attempts ({ordinal(vol)}), but good ones ({ordinal(qual)} in xG per attempt).")
    elif qual <= 8:
        s.append(f"They get to the dangerous areas: {ordinal(qual)} in shot quality and {ordinal(rk('hd60'))} in high-danger chances.")
    if rk("rush60") <= 5:
        s.append(f"They hurt you in transition ({ordinal(rk('rush60'))} in rush chances).")
    fin = rk("finish60")
    if fin <= 5:
        s.append(f"They've also finished well above expectation ({r['finish60']:+.2f} goals per 60, {ordinal(fin)}), which may not last.")
    elif fin >= N - 4:
        s.append(f"Finishing has let them down ({r['finish60']:+.2f} goals per 60 against expected, {ordinal(fin)}), so the goals could come.")
    pp = rk("pp_pct")
    if pp <= 6 or pp >= N - 5:
        s.append(f"The power play is {'a weapon' if pp <= 6 else 'a problem'} ({pc(r['pp_pct'])}, {ordinal(pp)}).")
    return " ".join(s)


def defense_identity(S, R, t, name):
    r, rk, N = S.loc[t], (lambda k: R[k][t]), len(S)
    s = [f"Defensively they're {_tier(rk('xga60_5'), ['elite at limiting chances', 'good at limiting chances', 'average at limiting chances', 'leaky', 'one of the leakiest teams in the league'])} "
         f"({ordinal(rk('xga60_5'))}, {r['xga60_5']:.2f} xG allowed per 60 at 5-on-5) and allow {r['ga_gp']:.2f} goals a game ({ordinal(rk('ga_gp'))})."]
    g = rk("gsax60")
    if g <= 6:
        s.append(f"The goaltending has been a strength: {r['gsax60']:+.2f} goals saved above expected per 60 ({ordinal(g)}, {sv(r['sv_pct'])}).")
    elif g >= N - 5:
        s.append(f"The goaltending has hurt them: {r['gsax60']:+.2f} goals saved above expected per 60 ({ordinal(g)}, {sv(r['sv_pct'])}).")
    if rk("o_hd60") <= 6:
        s.append(f"They keep opponents out of the slot ({ordinal(rk('o_hd60'))} in high-danger chances allowed).")
    elif rk("o_hd60") >= N - 5:
        s.append(f"Opponents get to the net too easily ({ordinal(rk('o_hd60'))} in high-danger chances allowed).")
    pk = rk("pk_pct")
    if pk <= 6 or pk >= N - 5:
        s.append(f"The penalty kill is {'a strength' if pk <= 6 else 'a weakness'} ({pc(r['pk_pct'])}, {ordinal(pk)}).")
    if rk("pen_taken60") >= N - 4:
        s.append(f"They take a lot of penalties ({ordinal(rk('pen_taken60'))} in discipline).")
    return " ".join(s[:4])


def how_to_beat(S, R, t, name):
    r, rk, N = S.loc[t], (lambda k: R[k][t]), len(S)
    cand = [
        ("o_hd60", f"Get to the net. They allow {r['o_hd60']:.1f} high-danger chances per 60 ({ordinal(rk('o_hd60'))})."),
        ("o_rush60", f"Attack in transition. They give up {r['o_rush60']:.1f} rush chances per 60 ({ordinal(rk('o_rush60'))})."),
        ("ca60_5", f"Shoot early and often. They allow {r['ca60_5']:.1f} shot attempts per 60 at 5-on-5 ({ordinal(rk('ca60_5'))})."),
        ("gsax60", f"Test the goalie. Their goaltending is {ordinal(rk('gsax60'))} in goals saved above expected ({r['gsax60']:+.2f} per 60)."),
        ("pen_taken60", f"Draw penalties. They take {r['pen_taken60']:.2f} per 60 ({ordinal(rk('pen_taken60'))}), and their PK kills {pc(r['pk_pct'])}."),
        ("pk_pct", f"Make the power play count: their penalty kill is {ordinal(rk('pk_pct'))} ({pc(r['pk_pct'])})."),
        ("cf60_5", f"Keep the puck. They generate only {r['cf60_5']:.1f} attempts per 60 ({ordinal(rk('cf60_5'))}), so possession starves them."),
        ("quality", f"Let them shoot from distance. Their xG per attempt is {ordinal(rk('quality'))}, so protect the slot and live with perimeter shots."),
        ("pp_pct", f"Play physical without fear: their power play is {ordinal(rk('pp_pct'))} ({pc(r['pp_pct'])}), so a penalty costs less than usual."),
    ]
    out = [txt for k, txt in sorted(cand, key=lambda c: -R[c[0]][t]) if R[k][t] >= N - 9][:3]
    return out or ["There's no glaring hole. Win the 5-on-5 shot battle and get a save or two."]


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
    return {"offense": offense_identity(S, R, t, the[t]), "defense": defense_identity(S, R, t, the[t]),
            "strengths": good, "weaknesses": bad, "beat": how_to_beat(S, R, t, the[t]), "matchups": matchups(S, R, M, t, names)}


PV = {
    "xgf60_5": ("xga60_5", "creating chances at 5-on-5", "5-on-5 chance creation", "limiting chances", "chance suppression",
                "so the looks should be there", "so chances will be hard to come by"),
    "hd60": ("o_hd60", "getting to the net", "net-front offense", "protecting the slot", "slot defense",
             "so expect traffic and rebounds", "so they'll have to win the battles in front"),
    "rush60": ("o_rush60", "attacking off the rush", "rush offense", "defending the rush", "rush defense",
               "so odd-man rushes should come", "so the rush may not be there"),
    "sh_pct": ("sv_pct", "finishing", "finishing", "goaltending", "goaltending",
               "so their shooters should find twine", "so they'll need to beat a hot goalie"),
    "pp_pct": ("pk_pct", "the power play", "power play", "the penalty kill", "penalty kill",
               "so special teams could decide it", "so the power play may not bail them out"),
    "xga60_5": ("xgf60_5", "limiting chances", "chance suppression", "creating chances", "chance creation",
                "so goals should be scarce", "so it'll take structure to keep this close"),
    "gsax60": ("finish60", "goaltending", "goaltending", "finishing", "finishing",
               "so the goalie can steal it", "so the goalie will be tested"),
    "pk_pct": ("pp_pct", "killing penalties", "penalty kill", "the power play", "power play",
               "so penalties shouldn't hurt much", "so staying out of the box matters"),
}


def preview(S, R, t, o, the):
    N = len(S)
    nm, on = the[t], the[o]
    items = sorted(PV, key=lambda k: R[k][t])
    strong = [k for k in items if R[k][t] <= 10][:2]
    weak = [k for k in items[::-1] if R[k][t] >= N - 9][:2]
    rk = lambda k, x: ordinal(R[k][x])
    if strong:
        k = strong[0]
        orank = R[PV[k][0]][o]
        s = f"{cap(nm)} are at their best {PV[k][1]} ({rk(k, t)})" + (f" and {PV[strong[1]][1]} ({rk(strong[1], t)})" if len(strong) > 1 else "") + "."
        if orank >= N - 9:
            s += f" That's the matchup to watch: {on} rank {ordinal(orank)} in {PV[k][4]}, {PV[k][5]}."
        elif orank <= 10:
            s += f" It's strength on strength, though: {on} are {ordinal(orank)} in {PV[k][3]}, {PV[k][6]}."
        else:
            s += f" {cap(on)} are middle of the pack in {PV[k][4]} ({ordinal(orank)})."
    else:
        b = items[:2]
        s = f"Nothing {nm} do is elite, but their best traits are {PV[b[0]][1]} ({rk(b[0], t)}) and {PV[b[1]][1]} ({rk(b[1], t)})."
    if weak:
        k = weak[0]
        orank = R[PV[k][0]][o]
        w = f"The concern is {PV[k][2]} ({rk(k, t)})" + (f", along with {PV[weak[1]][2]} ({rk(weak[1], t)})" if len(weak) > 1 else "") + "."
        if orank <= 10:
            w += f" {cap(on)} are built to exploit it ({ordinal(orank)} in {PV[k][3]})."
        elif orank >= N - 9:
            w += f" The good news: {on} rank {ordinal(orank)} in {PV[k][3]}, so it may not get exposed."
        else:
            w += f" {cap(on)} rank {ordinal(orank)} in {PV[k][3]}, so expect them to test it."
    else:
        w = f"There aren't many holes to pick at. The closest thing is {PV[items[-1]][2]} ({rk(items[-1], t)})."
    return {"strengths": s, "weaknesses": w}
