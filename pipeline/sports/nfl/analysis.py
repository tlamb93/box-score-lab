"""Season scouting: a team's identity, strengths, weaknesses, how to beat it,
and which opponents it matches up with best and worst."""
import math

import numpy as np

from prose import Beat, Voice, bestworst, names as fillers, preview_text, rank_p, stat, weave
from .narrative import cap, ordinal, epa, pct


class Rk(int):
    """A rank compared on a 32-team scale (so the NFL thresholds work for
    leagues of any size) but shown as the real rank."""
    def __new__(cls, r, n):
        o = int.__new__(cls, max(1, min(32, math.ceil(r * 32 / n))))
        o.shown, o.of = r, n
        return o


def _r(S, side, t, k):
    r = int(S[f"{side}_rank"].at[t, k])
    return Rk(r, S["scale"]) if S.get("scale") else r


def _shown(r):
    return int(getattr(r, "shown", r))


def _v(S, side, t, k):
    return float(S[side].at[t, k])


def _p1(v):
    return f"{v * 100:.1f}%"


LAB = {"epa_db": ("EPA/dropback", "epa"), "epa_rush": ("EPA/rush", "epa"), "success": ("Success rate", "pct"), "explosive": ("Explosive plays", "pct1"), "expl_pass": ("20+ yd passes", "pct1"),
       "expl_rush": ("10+ yd runs", "pct1"), "sack_rate": ("Sack rate", "pct1"), "stuff_rate": ("Runs stuffed", "pct1"), "give_rate": ("Turnover rate", "pct1"), "third_sr": ("3rd-down success", "pct"),
       "rz_td": ("Red-zone TD%", "pct"), "ppd": ("Pts/drive", "num2"), "havoc_rate": ("Havoc rate", "pct1"), "adot": ("aDOT", "num1"), "proe": ("Pass rate over exp.", "signedpct1"),
       "pass_share": ("Dropback share", "pct"), "epa_play": ("EPA/play", "epa")}


def _stat(S, side, t, k, team=None):
    lab, f = LAB[k]
    v = _v(S, side, t, k)
    if math.isnan(v):
        return None
    if side == "def":
        lab = {"sack_rate": "Sacks", "stuff_rate": "Run stuffs", "give_rate": "Takeaway rate", "havoc_rate": "Havoc rate"}.get(k, lab + " allowed")
    r = _r(S, side, t, k)
    shade = k not in ("adot", "proe", "pass_share")
    return stat(lab, v, f, rank_p(r, S["n"]) if shade else None, r, team)


# --- identity ---------------------------------------------------------------------
OFF_WORDS = {  # key: (phrases when it's a strength, phrases when it's a weakness)
    "third_sr": (["they keep drives alive on third down", "third down hasn't scared them"], ["third down has been a problem", "too many drives die on third down"]),
    "rz_td": (["they finish drives once they get close", "red-zone trips usually end in touchdowns"], ["they bog down near the goal line", "the red zone has been where drives stall"]),
    "give_rate": (["they protect the ball", "they rarely beat themselves with turnovers"], ["they give the ball away too much", "turnovers keep getting in the way"]),
    "sack_rate": (["the quarterback stays clean", "protection has been a strength"], ["protection is a real issue", "the quarterback takes too many hits"]),
    "explosive": (["they can score from anywhere", "the big plays come regularly"], ["big plays have been scarce", "they have to earn it a few yards at a time"]),
    "success": (["they stay ahead of the sticks", "they rarely waste a down"], ["they fall behind the sticks too often", "too many plays go nowhere"]),
    "stuff_rate": (["the line keeps defenders out of the backfield on runs"], ["runs get blown up in the backfield too often"]),
    "expl_rush": (["they can break a long run at any time"], ["long runs are rare"]),
    "expl_pass": (["they hit the deep ball"], ["they don't threaten anyone deep"]),
}
DEF_WORDS = {
    "third_sr": (["they get off the field on third down", "third down belongs to them"], ["they can't get off the field on third down", "third down keeps extending drives against them"]),
    "rz_td": (["they tighten up near the goal line", "they make teams settle for field goals"], ["they give in too easily near the goal line", "red-zone trips against them usually end in touchdowns"]),
    "give_rate": (["they take the ball away", "they have a knack for turnovers"], ["they almost never take the ball away", "takeaways have been hard to come by"]),
    "sack_rate": (["they get to the quarterback", "the pass rush gets home"], ["the pass rush rarely gets home", "quarterbacks get comfortable against them"]),
    "explosive": (["they keep everything in front of them", "nobody gets much over the top of them"], ["they give up too many big plays", "chunk plays have hurt them"]),
    "success": (["they win most downs", "they put offenses behind the sticks"], ["offenses stay on schedule against them", "they lose too many individual downs"]),
    "stuff_rate": (["they blow up runs in the backfield"], ["they don't make many stops behind the line"]),
    "havoc_rate": (["they cause problems all over the field", "they're disruptive on nearly every series"], ["they don't create much chaos"]),
    "expl_pass": (["they don't get beat deep"], ["they can be beaten deep"]),
}


def _more(S, side, t, words, n, skip=()):
    out = []
    ks = [k for k in words if k not in skip]
    for i, k in enumerate(sorted(ks, key=lambda k: _r(S, side, t, k))[:3]):
        r = _r(S, side, t, k)
        if r <= 8:
            out.append(Beat("g" + k, 6.8 - .5 * i - r / 20, 1, (), words[k][0], [_stat(S, side, t, k)]))
    for i, k in enumerate(sorted(ks, key=lambda k: -_r(S, side, t, k))[:3]):
        r = _r(S, side, t, k)
        if r >= n - 7:
            out.append(Beat("b" + k, 6.8 - .5 * i - (n - r) / 20, -1, (), words[k][1], [_stat(S, side, t, k)]))
    return out


def offense_identity(S, t, name, v):
    R = lambda k: _r(S, "off", t, k)
    V = lambda k: _v(S, "off", t, k)
    st = lambda *ks: [_stat(S, "off", t, k) for k in ks]
    n = S["n"]
    p, r = R("epa_db"), R("epa_rush")
    two = st("epa_db", "epa_rush")
    if p <= 8 and r <= 8:
        x = (1, ["{T} can beat you through the air or on the ground", "There's no good way to line up against {T}, who throw it and run it well", "{Ts} offense does both things well, and that's what makes it hard to stop"])
    elif p <= 10 and r >= 20:
        x = (1, ["{Ts} offense runs through the quarterback", "{T} throw it well and get very little from the run", "The passing game carries {T}"])
    elif r <= 10 and p >= 20:
        x = (0, ["{T} win on the ground, and they need to, because the passing game lags behind", "The run game is what {T} do well", "{T} would rather run it, and with good reason"])
    elif p >= 22 and r >= 22:
        x = (-1, ["{T} have struggled to move the ball any way they've tried", "Neither the run nor the pass has worked for {T}", "{Ts} offense has been a grind"])
    elif r - p >= 10:
        x = (0, ["{T} lean on the quarterback more than the run game", "The pass is the better half of {Ts} offense"])
    elif p - r >= 10:
        x = (0, ["{T} have run it better than they've thrown it", "The ground game is ahead of the passing game for {T}"])
    elif p + r <= 26:
        x = (1, ["{T} have a solid, balanced offense", "{T} do enough of everything to keep a defense honest"])
    elif p + r >= 42:
        x = (-1, ["{T} haven't found much they can count on, running or throwing", "{Ts} offense has been below average on the ground and through the air"])
    else:
        x = (0, ["{T} are middle of the pack whether they run it or throw it", "{Ts} offense doesn't lean hard on the run or the pass, and neither stands out", "Nothing about {Ts} offense jumps off the page in either direction"])
    verdict = Beat("v", 10, x[0], x[1], ["the balance of it is about average"] if x[0] == 0 else ["it adds up to an offense that works"] if x[0] > 0 else ["it hasn't added up to much"], two)
    b = []
    proe = V("proe")
    gap, ks = (proe / 100, "proe") if not math.isnan(proe) else (V("pass_share") - float(S["lg"]["pass_share"]), "pass_share")
    if gap >= .04:
        b.append(Beat("lean", 6, 0, ["{T} want to throw it"], ["they throw more than the situation calls for" if ks == "proe" else "they throw it more than most", "the pass comes first in the play calling"], st(ks)))
    elif gap <= -.04:
        b.append(Beat("lean", 6, 0, ["{T} want to run it"], ["they run more than the situation calls for" if ks == "proe" else "they run it more than most", "the play calling starts with the run"], st(ks)))
    ex, sr = R("explosive"), R("success")
    skip = []
    if ex <= 8 and sr <= 8:
        b.append(Beat("both", 7.5, 1, (), ["they stay on schedule and still hit big plays, which is about all you can ask for", "they mix steady gains with big ones"], st("success", "explosive")))
        skip = ["success", "explosive"]
    elif ex <= 10 and sr >= 18:
        b.append(Beat("boom", 7, 0, ["{T} live on the big play"], ["drives tend to live or die on one big gain", "they trade steadiness for big plays"], st("explosive", "success")))
        skip = ["success", "explosive"]
    elif sr <= 10 and ex >= 18:
        b.append(Beat("method", 7, 0, ["{T} are patient"], ["they move it a few yards at a time and need long drives to score", "it's steady work without many big plays"], st("success", "explosive")))
        skip = ["success", "explosive"]
    ad = R("adot") if not math.isnan(V("adot")) else 16
    if ad <= 6:
        b.append(Beat("deep", 5.8, 0, (), ["they push the ball down the field", "the throws go deep more often than most teams dare"], st("adot")))
    elif ad >= n - 5:
        b.append(Beat("short", 5.8, 0, (), ["the passing game lives underneath", "most of the throws are short ones"], st("adot")))
    b += _more(S, "off", t, OFF_WORDS, n, skip)
    if len(b) < 2:
        b.append(_mix(S, "off", t, v, b))
    x = weave(v, verdict, b, fillers(name, name), 5, st("epa_db", "epa_rush", "success", "explosive", "third_sr", "give_rate"), open_with=.35)
    return {"text": x["text"], "stats": x["stats"]}


def _mix(S, side, t, v, b):
    nm = ({"third_sr": "on third down", "rz_td": "in the red zone", "give_rate": "holding on to the ball", "sack_rate": "protecting the quarterback"} if side == "off"
          else {"third_sr": "on third down", "rz_td": "in the red zone", "give_rate": "forcing turnovers", "sack_rate": "rushing the passer"})
    x = bestworst([(rank_p(_r(S, side, t, k), S["n"]), w, _stat(S, side, t, k)) for k, w in nm.items()], v, b)
    if x:
        x.follow = [y for y in x.follow if y.startswith(("they were better", "their best"))]
        x.follow = [y.replace("they were better", "they've been better").replace("their best work came", "their best work has come") for y in x.follow]
    return x


def defense_identity(S, t, name, v):
    R = lambda k: _r(S, "def", t, k)
    st = lambda *ks: [_stat(S, "def", t, k) for k in ks]
    n = S["n"]
    p, r = R("epa_db"), R("epa_rush")
    if p <= 8 and r <= 8:
        x = (1, ["There's no soft spot in {Ts} defense", "{T} stop the run and the pass", "{T} defend everything well"])
    elif p <= 10 and r >= 20:
        x = (0, ["{T} are built to stop the pass and can be run on", "Teams that try to throw on {T} usually regret it, but the run is there"])
    elif r <= 10 and p >= 20:
        x = (0, ["{T} shut down the run, which is why teams throw on them", "Running on {T} is a waste of a down, but the secondary can be had"])
    elif p >= 22 and r >= 22:
        x = (-1, ["{T} are giving it up on the ground and through the air", "{Ts} defense hasn't stopped much of anything", "{T} have been easy to move the ball on, whatever the plan"])
    elif r - p >= 10:
        x = (0, ["{T} hold up better against the pass than the run", "The run has been the easier way to move the ball on {T}"])
    elif p - r >= 10:
        x = (0, ["{T} are sturdier against the run than the pass", "The secondary is the more vulnerable half of {Ts} defense"])
    elif p + r <= 26:
        x = (1, ["{T} have a sound defense against the run and the pass", "{T} don't make it easy on anyone"])
    elif p + r >= 42:
        x = (-1, ["{Ts} defense has been a little too easy to move the ball on", "{T} have been below average against the run and the pass"])
    else:
        x = (0, ["{Ts} defense lands in the middle of the pack against the run and the pass", "{T} are neither easy nor hard to move the ball on"])
    verdict = Beat("v", 10, x[0], x[1], [], st("epa_db", "epa_rush"))
    b, skip = [], []
    sr, rz, ppd = R("success"), R("rz_td"), R("ppd")
    if sr >= 18 and (rz <= 10 or ppd <= 12):
        b.append(Beat("bend", 7.2, 1, (), ["they give up yards and then get stingy when it counts", "it's a bend-don't-break group"], st("success", "ppd", "rz_td")))
        skip = ["success", "rz_td"]
    elif sr <= 12 and rz >= 22:
        b.append(Beat("leak", 7.2, 0, (), ["they win the middle of the field and leak touchdowns once teams get close"], st("success", "rz_td")))
        skip = ["success", "rz_td"]
    if R("havoc_rate") <= 8 and R("explosive") >= 20:
        b.append(Beat("risk", 7, 0, (), ["they're aggressive, and it costs them a big play now and then", "they create chaos and occasionally pay for it over the top"], st("havoc_rate", "explosive")))
        skip += ["havoc_rate", "explosive", "sack_rate"]
    b += _more(S, "def", t, DEF_WORDS, n, skip)
    if len(b) < 2:
        b.append(_mix(S, "def", t, v, b))
    x = weave(v, verdict, b, fillers(name, name), 4, st("epa_db", "epa_rush", "success", "explosive", "third_sr", "sack_rate"), open_with=0)
    return {"text": x["text"], "stats": x["stats"]}


# --- strengths, weaknesses, game plan ---------------------------------------------
OFF_PHRASES = {
    "epa_db": lambda v: f"passing game ({epa(v)} EPA/dropback)",
    "epa_rush": lambda v: f"run game ({epa(v)} EPA/rush)",
    "success": lambda v: f"staying on schedule ({pct(v)} success rate)",
    "explosive": lambda v: f"big plays ({pct(v)} of plays gain 12+)",
    "expl_pass": lambda v: f"deep passing ({_p1(v)} of dropbacks gain 20+)",
    "expl_rush": lambda v: f"long runs ({pct(v)} of carries gain 10+)",
    "sack_rate": lambda v: f"pass protection ({_p1(v)} sack rate)",
    "stuff_rate": lambda v: f"run blocking ({pct(v)} of runs stuffed)",
    "give_rate": lambda v: f"ball security ({_p1(v)} of plays end in a turnover)",
    "third_sr": lambda v: f"3rd-down offense ({pct(v)} success)",
    "rz_td": lambda v: f"red-zone offense ({pct(v)} TD rate)",
}
DEF_PHRASES = {
    "epa_db": lambda v: f"pass defense ({epa(v)} EPA/dropback allowed)",
    "epa_rush": lambda v: f"run defense ({epa(v)} EPA/rush allowed)",
    "success": lambda v: f"down-to-down defense ({pct(v)} success allowed)",
    "explosive": lambda v: f"limiting big plays ({pct(v)} of plays allowed gain 12+)",
    "expl_pass": lambda v: f"deep coverage ({_p1(v)} of dropbacks allowed gain 20+)",
    "sack_rate": lambda v: f"pass rush ({_p1(v)} sack rate)",
    "stuff_rate": lambda v: f"run stuffs ({pct(v)} of runs stopped at or behind the line)",
    "havoc_rate": lambda v: f"havoc ({pct(v)} of snaps)",
    "give_rate": lambda v: f"takeaways ({_p1(v)} of snaps)",
    "third_sr": lambda v: f"3rd-down defense ({pct(v)} success allowed)",
    "rz_td": lambda v: f"red-zone defense ({pct(v)} TD rate allowed)",
}


def strengths_weaknesses(S, t, k=4):
    n = S["n"]
    items = []
    for side, ph in (("off", OFF_PHRASES), ("def", DEF_PHRASES)):
        for key, f in ph.items():
            r = _r(S, side, t, key)
            items.append({"rank": r, "side": "Offense" if side == "off" else "Defense", "text": cap(f(_v(S, side, t, key)))})
    items.sort(key=lambda x: x["rank"])
    good = [x for x in items if x["rank"] <= 8][:k] or [x for x in items if x["rank"] <= 12][:2]
    bad = [x for x in items[::-1] if x["rank"] >= n - 7][:k] or [x for x in items[::-1] if x["rank"] >= n - 11][:2]
    fix = lambda xs, rev: sorted([{**x, "rank": _shown(x["rank"])} for x in xs], key=lambda x: x["rank"], reverse=rev)
    return fix(good, False), fix(bad, True)


def how_to_beat(S, t, name, v):
    """Game-plan notes, worst weaknesses first."""
    n = S["n"]
    R = lambda side, k: _r(S, side, t, k)
    c = []  # (severity, note, stats)
    def add(sev, opts, *ks):
        c.append((sev, v.pick(opts), [_stat(S, sd, t, k) for sd, k in ks]))
    D, O = "def", "off"
    if R(D, "epa_rush") >= 20:
        add(R(D, "epa_rush"), ["Run the ball. A patient ground game should keep you ahead of the chains all day.", "Line up and run at them. They haven't held up against it.", "Commit to the run early and see if they can stop it."], (D, "epa_rush"), (D, "stuff_rate"))
    if R(D, "epa_db") >= 20:
        add(R(D, "epa_db"), ["Throw on them." + (" The deep shots are there too." if R(D, "expl_pass") >= 18 else " The windows have been open."), "Put it in the air. The coverage hasn't been good enough to scare anyone."], (D, "epa_db"), (D, "expl_pass"))
    elif R(D, "expl_pass") >= 22:
        add(R(D, "expl_pass"), ["Take your shots. They can be beaten deep.", "Test them over the top a few times. It tends to work."], (D, "expl_pass"))
    if R(D, "sack_rate") >= n - 6:
        add(R(D, "sack_rate") - 2, ["Let routes develop. The pass rush rarely gets home.", "Hold the ball an extra beat. There isn't much of a rush to worry about."], (D, "sack_rate"))
    if R(D, "third_sr") >= n - 6:
        add(R(D, "third_sr") - 2, ["Just stay manageable on early downs, because they struggle to get off the field on third."], (D, "third_sr"))
    if R(D, "rz_td") >= n - 6:
        add(R(D, "rz_td") - 3, ["Get inside the 20 and go for the touchdown. They give in more often than not.", "Don't settle near the goal line. That's where they break."], (D, "rz_td"))
    pr, rr = R(O, "epa_db"), R(O, "epa_rush")
    if rr >= 20 and pr < rr - 6:
        add(rr, ["Make them one-dimensional. The run isn't a threat, so put the extra defender in coverage.", "Play the pass first. Their run game won't make you pay for it."], (O, "epa_rush"))
    if pr >= 20 and rr < pr - 6:
        add(pr, ["Load the box. The passing game isn't built to punish you for it.", "Make the quarterback beat you. Stop the run first and live with the rest."], (O, "epa_db"))
    if pr >= 22 and rr >= 22:
        add(min(pr, rr), ["Play it straight. This offense rarely beats a sound defense on its own."], (O, "epa_db"), (O, "epa_rush"))
    if R(O, "sack_rate") >= n - 7:
        add(R(O, "sack_rate"), ["Get after the quarterback. The protection doesn't hold up.", "Bring pressure. They have trouble keeping the pocket clean."], (O, "sack_rate"))
    if R(O, "give_rate") >= n - 7:
        add(R(O, "give_rate") - 1, ["Go after the ball. They'll give you chances.", "Be patient and wait for the mistake. It usually comes."], (O, "give_rate"))
    if R(O, "explosive") <= 12 and R(O, "success") >= 16:
        add(n - R(O, "explosive") - 4, ["Keep everything in front. Without the big play, their drives tend to stall."], (O, "explosive"), (O, "success"))
    if R(O, "third_sr") >= n - 6:
        add(R(O, "third_sr") - 2, ["Win first and second down. Third-and-long is where their drives end."], (O, "third_sr"))
    if R(O, "stuff_rate") >= n - 6:
        add(R(O, "stuff_rate") - 3, ["Shoot the gaps. Their runs get blown up in the backfield too often."], (O, "stuff_rate"))
    if R(O, "rz_td") >= n - 6:
        add(R(O, "rz_td") - 3, ["Bend if you have to. They have trouble punching it in."], (O, "rz_td"))
    c.sort(key=lambda x: -x[0])
    return [{"text": t_, "stats": [x for x in st if x]} for _, t_, st in c[:4]] or [
        {"text": "There's no glaring hole. Win the turnover battle and don't give up the big play.", "stats": [x for x in (_stat(S, O, t, "give_rate"), _stat(S, O, t, "explosive"), _stat(S, D, t, "give_rate")) if x]}]


# --- matchups ---------------------------------------------------------------------
PHASES = [
    # key, offense noun, defense noun, weight (None: by pass/run share)
    ("epa_db", "passing game", "pass defense", "pass"),
    ("epa_rush", "run game", "run defense", "run"),
    ("expl_pass", "deep passing game", "deep coverage", 0.5),
    ("expl_rush", "big-play run game", "run fits", 0.3),
    ("sack_rate", "pass protection", "pass rush", 0.5),
    ("give_rate", "ball security", "takeaway ability", 0.4),
    ("third_sr", "3rd-down offense", "3rd-down defense", 0.4),
    ("rz_td", "red-zone offense", "red-zone defense", 0.3),
]
OFF_DIR = {"epa_db": 1, "epa_rush": 1, "expl_pass": 1, "expl_rush": 1, "sack_rate": -1, "give_rate": -1, "third_sr": 1, "rz_td": 1}


def _z(S):
    off, dfn = S["off"], S["def"]
    zo, zd = {}, {}
    for k, d in OFF_DIR.items():
        zo[k] = d * (off[k] - off[k].mean()) / off[k].std()
        zd[k] = -d * (dfn[k] - dfn[k].mean()) / dfn[k].std()
    return zo, zd


def _weight(S, t, w):
    share = float(S["off"].at[t, "pass_share"])
    return 1.5 * share if w == "pass" else 1.5 * (1 - share) if w == "run" else w


def _pos(x):
    return x if x > 0 else 0.0


def _describe(S, side_team, opp, k, mine_off):
    """Text for one phase. mine_off: side_team's offense vs opp's defense."""
    ok = [p for p in PHASES if p[0] == k][0]
    if mine_off:
        mr, orr = _r(S, "off", side_team, k), _r(S, "def", opp, k)
        return f"{ok[1]} ({ordinal(mr)}) vs. their {ok[2]} ({ordinal(orr)})"
    mr, orr = _r(S, "def", side_team, k), _r(S, "off", opp, k)
    return f"{ok[2]} ({ordinal(mr)}) vs. their {ok[1]} ({ordinal(orr)})"


def matchup_table(S):
    """Score every ordered pair (team, opponent). Half of the score is plain
    quality (unit vs. unit edges), half is style fit: a strength meeting the
    opponent's weakness counts extra, beyond what quality alone predicts."""
    zo, zd = _z(S)
    T = list(S["off"].index)
    rows = []
    for t in T:
        for o in T:
            if o == t:
                continue
            qual, style, parts = 0.0, 0.0, []
            for key, _, _, w in PHASES:
                wa, wb = _weight(S, t, w), _weight(S, o, w)
                ao, bd = zo[key][t], zd[key][o]
                ad, bo = zd[key][t], zo[key][o]
                e_off, e_def = wa * (ao - bd), wb * (ad - bo)
                s_off = wa * (_pos(ao) * _pos(-bd) - _pos(-ao) * _pos(bd))
                s_def = wb * (_pos(ad) * _pos(-bo) - _pos(-ad) * _pos(bo))
                qual += e_off + e_def
                style += s_off + s_def
                parts.append((e_off + 2 * s_off, key, True))
                parts.append((e_def + 2 * s_def, key, False))
            rows.append({"t": t, "o": o, "q": qual, "s": style, "parts": parts})
    q = np.array([r["q"] for r in rows])
    st = np.array([r["s"] for r in rows])
    b = np.polyfit(q, st, 1)
    res = st - np.polyval(b, q)
    for r, qq, rr in zip(rows, q / q.std(), res / res.std()):
        r["score"] = qq + rr
    return rows


def _reason(S, t, o, k, mine_off, names):
    ok_ = [p for p in PHASES if p[0] == k][0]
    if mine_off:
        return f"{names[t]} {ok_[1]} ({ordinal(_r(S, 'off', t, k))}) vs. {names[o]} {ok_[2]} ({ordinal(_r(S, 'def', o, k))})"
    return f"{names[t]} {ok_[2]} ({ordinal(_r(S, 'def', t, k))}) vs. {names[o]} {ok_[1]} ({ordinal(_r(S, 'off', o, k))})"


def matchups(S, M, t, names, k=5):
    rows = sorted([r for r in M if r["t"] == t], key=lambda r: -r["score"])

    def reasons(r, good):
        ps = sorted(r["parts"], key=lambda x: -x[0] if good else x[0])
        keep = [p for p in ps if (p[0] > 0.1 if good else p[0] < -0.1)][:3]
        if keep:
            return [_reason(S, t, r["o"], p[1], p[2], names) for p in keep]
        return ["Closest battle: " + _reason(S, t, r["o"], p[1], p[2], names) for p in ps[:2]]

    best = [{"team": r["o"], "why": reasons(r, True)} for r in rows[:k]]
    worst = [{"team": r["o"], "why": reasons(r, False)} for r in rows[::-1][:k]]
    return {"best": best, "worst": worst}


def scouting(S, M, t, name, names):
    good, bad = strengths_weaknesses(S, t)
    said = set()
    return {
        "offense": offense_identity(S, t, name, Voice(t + "o", said)),
        "defense": defense_identity(S, t, name, Voice(t + "d", said)),
        "strengths": good,
        "weaknesses": bad,
        "beat": how_to_beat(S, t, name, Voice(t + "b", said)),
        "matchups": matchups(S, M, t, names),
    }


# --- game preview: strengths and weaknesses in this matchup ----------------------
# unit: (plain name, phrases when good, phrases when bad, what follows when it
# meets a weak answer, what follows when it meets a strong one)
UNITS = {
    "off": {
        "epa_db": ("the passing game", ["throw the ball well", "move it through the air"], ["have trouble throwing the ball", "don't get much out of the passing game"],
                   ["expect plenty of passes", "the secondary could be in for a long day"], ["falling behind and having to throw could get ugly", "it could be a hard day for the quarterback"]),
        "epa_rush": ("the run game", ["run the ball well", "win on the ground"], ["can't get the run going", "rarely get much on the ground"],
                     ["they should be able to lean on the run", "the ground game could set the terms"], ["don't expect the run to bail them out", "it may be up to the passing game"]),
        "explosive": ("big plays", ["hit a lot of big plays", "can score from anywhere"], ["don't make many big plays", "have to grind out every yard"],
                      ["the big plays should be there", "one or two long gains could decide it"], ["they'll need long, clean drives to score", "points could be scarce"]),
        "sack_rate": ("pass protection", ["protect the quarterback", "keep the pocket clean"], ["have trouble protecting the quarterback", "give up too many sacks"],
                      ["there should be time to throw", "the quarterback ought to be comfortable"], ["the pass rush could wreck a few drives", "protection could decide the game"]),
        "give_rate": ("ball security", ["take care of the ball", "rarely turn it over"], ["turn the ball over too often", "are careless with the ball"],
                      ["don't expect many gifts", "they shouldn't beat themselves"], ["giveaways could decide this one", "one bad throw could swing it"]),
        "third_sr": ("third down", ["convert on third down", "keep drives alive"], ["struggle on third down", "can't stay on the field on third down"],
                     ["the drives could be long ones", "the chains should keep moving"], ["the punter could be busy", "third-and-long could be a theme"]),
        "rz_td": ("the red zone", ["finish drives with touchdowns", "cash in near the goal line"], ["stall in the red zone", "settle for too many field goals"],
                  ["trips inside the 20 should end in touchdowns", "getting close may be enough"], ["they may be kicking field goals", "points could get left on the field"]),
        "success": ("staying on schedule", ["stay ahead of the sticks", "win most downs on offense"], ["fall behind the sticks too often", "waste too many downs"],
                    ["they should be able to stay on schedule", "third downs should be short ones"], ["expect a lot of second-and-long", "playing from behind the sticks could be the story"])},
    "def": {
        "epa_db": ("pass defense", ["take away the pass", "cover well"], ["can be thrown on", "have a leaky pass defense"],
                   ["moving the ball through the air won't be easy", "the other side may have to win it on the ground"], ["that secondary will get tested all day", "it could be a big day for the other quarterback"]),
        "epa_rush": ("run defense", ["shut down the run", "are stout against the run"], ["can be run on", "have been soft against the run"],
                     ["the other offense could end up one-dimensional", "the run may not be an option"], ["they could spend a long time on the field", "it could get physical in a way they won't enjoy"]),
        "explosive": ("limiting big plays", ["keep everything in front of them", "don't give up big plays"], ["give up too many big plays", "let too many plays get behind them"],
                      ["nothing should come cheap", "every yard will have to be earned"], ["one blown coverage could swing it", "they'll be a missed tackle away from trouble"]),
        "sack_rate": ("the pass rush", ["get after the quarterback", "rack up sacks"], ["don't get to the quarterback", "have a quiet pass rush"],
                      ["it could be a long day for the other quarterback", "that pocket may not hold"], ["the other quarterback should have time", "coverage will have to hold up longer than usual"]),
        "give_rate": ("takeaways", ["take the ball away", "come up with turnovers"], ["rarely force turnovers", "don't take the ball away"],
                      ["short fields are in play", "a takeaway or two could tilt it"], ["they'll need to win without any gifts", "stops will have to come the hard way"]),
        "third_sr": ("third-down defense", ["get off the field on third down", "win on third down"], ["can't get off the field on third down", "let teams convert on third down"],
                     ["there could be a lot of punts", "short drives should be the theme"], ["those drives could go on and on", "they could wear down"]),
        "rz_td": ("red-zone defense", ["tighten up in the red zone", "make teams settle for field goals"], ["give up touchdowns in the red zone", "break near the goal line"],
                  ["field goals may be the best the other side can do", "getting close won't be enough"], ["any drive that gets close is likely to end in six", "they can't afford to let drives get deep"]),
        "success": ("down-to-down defense", ["win down to down on defense", "put offenses behind the sticks"], ["let offenses stay on schedule", "lose too many downs on defense"],
                    ["the other side could be behind the sticks all day", "long third downs should follow"], ["it could be death by a thousand cuts", "stops could be hard to string together"])},
}


def preview(S, t, o, names, said=None):
    """Strengths and weaknesses of team t, framed against opponent o."""
    n = S["n"]
    T, O = names[t], names[o]
    items = []
    for side, oside in (("off", "def"), ("def", "off")):
        for k, (noun, good, bad, edge, risk) in UNITS[side].items():
            y = UNITS[oside][k]
            items.append({"k": k, "side": side, "noun": noun, "good": good, "bad": bad, "vgood": y[1], "vbad": y[2], "edge": edge, "risk": risk,
                          "r": _r(S, side, t, k), "ro": _r(S, oside, o, k), "n": n, "stats": [_stat(S, side, t, k, t), _stat(S, oside, o, k, o)]})
    # strengths that meet a weakness first, and weaknesses the opponent can exploit
    good = sorted([x for x in items if x["r"] <= 10], key=lambda x: -((n + 1 - x["r"]) + .7 * x["ro"]))[:2]
    bad = sorted([x for x in items if x["r"] >= n - 9], key=lambda x: -(x["r"] + .7 * (n + 1 - x["ro"])))[:2]
    by = sorted(items, key=lambda x: x["r"])
    return preview_text(T, O, good, bad, by[:2], by[-1], Voice(t + o, said))
