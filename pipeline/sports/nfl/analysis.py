"""Season scouting: a team's identity, strengths, weaknesses, how to beat it,
and which opponents it matches up with best and worst."""
import math

import numpy as np

from .narrative import _sgn, cap, ordinal, epa, pct, poss  # noqa: F401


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


def _rk(r, n=32):
    """'3rd' / 'last' / '2nd-worst' style rank text."""
    if hasattr(r, "shown"):
        r, n = r.shown, r.of
    if r == n:
        return "last"
    if r >= n - 3:
        return f"{ordinal(n - r + 1)}-worst" if r < n else "last"
    return ordinal(r)


# --- identity ---------------------------------------------------------------------
def offense_identity(S, t, name):
    R = lambda k: _r(S, "off", t, k)
    V = lambda k: _v(S, "off", t, k)
    n = S["n"]
    proe = V("proe")
    if math.isnan(proe):  # no expected-pass model (college): compare dropback share with the league
        sh, lg = V("pass_share"), float(S["lg"]["pass_share"])
        lean = ("a pass-first offense" if sh - lg >= 0.04 else "a run-leaning offense" if sh - lg <= -0.04 else "a balanced offense")
        lean_txt = f"{sh * 100:.0f}% of plays are dropbacks"
    else:
        lean = ("a pass-first offense" if proe >= 3 else "a run-leaning offense" if proe <= -3 else "a balanced offense")
        lean_txt = f"{_sgn(proe)}% pass rate over expected"
    s = []
    p, r = R("epa_db"), R("epa_rush")
    if p <= 8 and r <= 8:
        how = f"that can beat you both ways: {ordinal(p)} in EPA per dropback and {ordinal(r)} per rush"
    elif p <= 10 and r >= 20:
        how = f"that runs through the quarterback: {ordinal(p)} in EPA per dropback, but only {ordinal(r)} per rush"
    elif r <= 10 and p >= 20:
        how = f"that wins on the ground ({ordinal(r)} in EPA per rush) and has to, with the passing game {ordinal(p)} per dropback"
    elif p >= 22 and r >= 22:
        how = f"that struggles to move the ball either way: {ordinal(p)} in EPA per dropback, {ordinal(r)} per rush"
    elif r - p >= 10:
        how = f"that leans on the quarterback: {ordinal(p)} in EPA per dropback, {ordinal(r)} per rush"
    elif p - r >= 10:
        how = f"whose run game ({ordinal(r)} in EPA per rush) is ahead of its passing game ({ordinal(p)} per dropback)"
    else:
        how = f"ranked {ordinal(p)} in EPA per dropback and {ordinal(r)} per rush"
    s.append(f"{cap(name)} run {lean} ({lean_txt}) {how}.")

    ex, sr = R("explosive"), R("success")
    if ex <= 8 and sr <= 8:
        s.append(f"They stay on schedule ({ordinal(sr)} in success rate) and still hit chunk plays ({ordinal(ex)} in explosive rate), the combination every defense hates.")
    elif ex <= 10 and sr >= 18:
        s.append(f"It's a big-play operation: {ordinal(ex)} in explosive play rate but {ordinal(sr)} in success rate, so drives tend to live or die on one chunk gain.")
    elif sr <= 10 and ex >= 18:
        s.append(f"They win methodically, {ordinal(sr)} in success rate, without many chunk plays ({ordinal(ex)} in explosive rate); they need long drives to score.")
    elif sr >= 22 and ex >= 22:
        s.append(f"They rarely stay ahead of the chains ({ordinal(sr)} in success rate) and don't make up for it with big plays ({ordinal(ex)} in explosive rate).")
    ad = R("adot") if not math.isnan(V("adot")) else 16
    if ad <= 6:
        s.append(f"The passing game pushes the ball downfield (aDOT {V('adot'):.1f}, " + ("the league's deepest)." if ad == 1 else f"{ordinal(ad)}-deepest)."))
    elif ad >= n - 5:
        sh = n - ad + 1
        s.append(f"The passing game lives underneath (aDOT {V('adot'):.1f}, " + ("the league's shortest)." if sh == 1 else f"{ordinal(sh)}-shortest)."))
    sk = R("sack_rate")
    if sk >= n - 5:
        s.append(f"Protection is a real issue: a sack on {_p1(V('sack_rate'))} of dropbacks ({_rk(sk)}).")
    elif sk <= 5:
        s.append(f"Their quarterback is rarely brought down: sacks on just {_p1(V('sack_rate'))} of dropbacks ({ordinal(sk)}).")
    if len(s) < 3:
        x = _extremes(S, "off", t, " ".join(s))
        if x:
            s.append(x)
    return " ".join(s)


def defense_identity(S, t, name):
    R = lambda k: _r(S, "def", t, k)
    V = lambda k: _v(S, "def", t, k)
    n = S["n"]
    p, r = R("epa_db"), R("epa_rush")
    s = []
    if p <= 8 and r <= 8:
        s.append(f"{cap(poss(name))} defense has no obvious soft spot: {ordinal(p)} against the pass and {ordinal(r)} against the run by EPA.")
    elif p <= 10 and r >= 20:
        s.append(f"{cap(poss(name))} defense is built to stop the pass ({ordinal(p)} in EPA per dropback allowed) and can be run on ({ordinal(r)} per rush).")
    elif r <= 10 and p >= 20:
        s.append(f"{cap(poss(name))} defense shuts down the run ({ordinal(r)} in EPA per rush allowed), which is why teams throw on them: they're {ordinal(p)} per dropback.")
    elif p >= 22 and r >= 22:
        s.append(f"{cap(poss(name))} defense is giving it up both ways: {ordinal(p)} against the pass and {ordinal(r)} against the run.")
    elif r - p >= 10:
        s.append(f"{cap(poss(name))} defense holds up better against the pass ({ordinal(p)} in EPA per dropback allowed) than the run ({ordinal(r)} per rush), so expect opponents to lean on the ground game.")
    elif p - r >= 10:
        s.append(f"{cap(poss(name))} defense is sturdier against the run ({ordinal(r)} in EPA per rush allowed) than the pass ({ordinal(p)} per dropback), which pushes opponents to throw.")
    else:
        s.append(f"{cap(poss(name))} defense ranks {ordinal(p)} against the pass and {ordinal(r)} against the run by EPA.")
    hv, sk, ex = R("havoc_rate"), R("sack_rate"), R("explosive")
    if hv <= 8 or sk <= 8:
        tail = (f", though that aggression costs them chunk plays ({ordinal(ex)} in explosive plays allowed)" if ex >= 20 else "")
        s.append(f"They win with disruption: {ordinal(hv)} in havoc rate and {ordinal(sk)} in sack rate{tail}.")
    elif ex <= 8:
        s.append(f"Their calling card is keeping things in front of them: {ordinal(ex)} in explosive plays allowed.")
    elif hv >= n - 7 and sk >= n - 7:
        s.append(f"They don't create much chaos ({ordinal(hv)} in havoc rate, {ordinal(sk)} in sack rate), so quarterbacks get comfortable.")
    sr, rz, ppd = R("success"), R("rz_td"), R("ppd")
    if sr >= 18 and (rz <= 10 or ppd <= 12):
        s.append(f"It's a bend-don't-break group: {ordinal(sr)} in success rate allowed, but {ordinal(rz)} in red-zone touchdown rate and {ordinal(ppd)} in points per drive.")
    elif sr <= 12 and rz >= 22:
        s.append(f"They win the middle of the field ({ordinal(sr)} in success rate allowed) but leak touchdowns in the red zone ({ordinal(rz)}).")
    th = R("third_sr")
    if th <= 5:
        s.append(f"They get off the field, too: {ordinal(th)} on third down.")
    elif th >= n - 4:
        s.append(f"Third down is a problem: they're {_rk(th)} at getting off the field.")
    if len(s) < 3:
        x = _extremes(S, "def", t, " ".join(s))
        if x:
            s.append(x)
    return " ".join(s)


EXTRA_OFF = {"third_sr": "on third down", "rz_td": "in the red zone", "give_rate": "at protecting the ball", "sack_rate": "in pass protection",
             "explosive": "at creating big plays", "success": "at staying on schedule", "stuff_rate": "at avoiding run stuffs",
             "expl_rush": "at breaking long runs", "expl_pass": "at hitting deep passes"}
EXTRA_DEF = {"third_sr": "on third down", "rz_td": "in the red zone", "give_rate": "at forcing takeaways", "sack_rate": "at getting to the quarterback",
             "explosive": "at limiting big plays", "success": "at winning snap to snap", "stuff_rate": "at stuffing runs", "havoc_rate": "at creating havoc",
             "expl_pass": "in deep coverage"}
MENTION = {"third_sr": ["third down", "3rd"], "rz_td": ["red-zone", "red zone"], "give_rate": ["turnover", "takeaway", "ball security"],
           "sack_rate": ["sack"], "explosive": ["explosive", "chunk"], "success": ["success rate"], "stuff_rate": ["stuff"],
           "havoc_rate": ["havoc"], "expl_rush": ["long run"], "expl_pass": ["deep", "aDOT"]}


def _extremes(S, side, t, text_so_far):
    phr = EXTRA_OFF if side == "off" else EXTRA_DEF
    cand = {k: _r(S, side, t, k) for k in phr if not any(m in text_so_far for m in MENTION[k])}
    if not cand:
        return None
    best = min(cand, key=cand.get)
    worst = max(cand, key=cand.get)
    n = S["n"]
    parts = []
    if cand[best] <= 10:
        parts.append(f"at their best {phr[best]} ({ordinal(cand[best])})")
    if cand[worst] >= n - 9 and worst != best:
        parts.append(f"at their worst {phr[worst]} ({ordinal(cand[worst])})")
    if not parts:
        return None
    return f"They're {' and '.join(parts)}."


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


def how_to_beat(S, t, name):
    """Game-plan bullets, worst weaknesses first."""
    n = S["n"]
    R = lambda side, k: _r(S, side, t, k)
    V = lambda side, k: _v(S, side, t, k)
    c = []  # (severity, text)
    # attacking their defense
    if R("def", "epa_rush") >= 20:
        c.append((R("def", "epa_rush"), f"Run the ball. They allow {epa(V('def', 'epa_rush'))} EPA per rush ({ordinal(R('def', 'epa_rush'))}; league average {epa(S['lg']['epa_rush'])}) and a {pct(V('def', 'rush_sr'))} rush success rate, so a patient ground game keeps you ahead of the chains."))
    if R("def", "epa_db") >= 20:
        c.append((R("def", "epa_db"), f"Throw on them. Opponents average {epa(V('def', 'epa_db'))} EPA per dropback ({ordinal(R('def', 'epa_db'))}; league average {epa(S['lg']['epa_db'])})" + (f" and hit 20+ yards on {_p1(V('def', 'expl_pass'))} of dropbacks." if R("def", "expl_pass") >= 18 else ".")))
    elif R("def", "expl_pass") >= 22:
        c.append((R("def", "expl_pass"), f"Take shots. They give up 20+ yard passes on {_p1(V('def', 'expl_pass'))} of dropbacks ({_rk(R('def', 'expl_pass'))})."))
    if R("def", "sack_rate") >= n - 6:
        c.append((R("def", "sack_rate") - 2, f"Let routes develop: their pass rush gets home on only {_p1(V('def', 'sack_rate'))} of dropbacks ({_rk(R('def', 'sack_rate'))})."))
    if R("def", "third_sr") >= n - 6:
        c.append((R("def", "third_sr") - 2, f"Stay on schedule: they allow {pct(V('def', 'third_sr'))} success on third down ({_rk(R('def', 'third_sr'))})."))
    if R("def", "rz_td") >= n - 6:
        c.append((R("def", "rz_td") - 3, f"Get into the red zone: {pct(V('def', 'rz_td'))} of trips against them end in touchdowns ({_rk(R('def', 'rz_td'))})."))
    # stopping their offense
    pr, rr = R("off", "epa_db"), R("off", "epa_rush")
    if rr >= 20 and pr < rr - 6:
        c.append((rr, f"Make them one-dimensional. Their run game is {ordinal(rr)} in EPA per rush, so you can commit extra defenders to coverage."))
    if pr >= 20 and rr < pr - 6:
        c.append((pr, f"Load the box. Their passing game ({ordinal(pr)} in EPA per dropback) isn't built to punish you for it."))
    if pr >= 22 and rr >= 22:
        c.append((min(pr, rr), f"Play it straight: they're {ordinal(pr)} per dropback and {ordinal(rr)} per rush, so they rarely beat a sound defense."))
    if R("off", "sack_rate") >= n - 7:
        c.append((R("off", "sack_rate"), f"Get after the quarterback: they allow a sack on {_p1(V('off', 'sack_rate'))} of dropbacks ({_rk(R('off', 'sack_rate'))})."))
    if R("off", "give_rate") >= n - 7:
        c.append((R("off", "give_rate") - 1, f"Be opportunistic: they turn it over on {_p1(V('off', 'give_rate'))} of plays ({_rk(R('off', 'give_rate'))})."))
    if R("off", "explosive") <= 12 and R("off", "success") >= 16:
        c.append((n - R("off", "explosive") - 4, f"Keep everything in front. They depend on chunk plays ({ordinal(R('off', 'explosive'))} in explosive rate) but are only {ordinal(R('off', 'success'))} in success rate, so taking away the big play stalls drives."))
    if R("off", "third_sr") >= n - 6:
        c.append((R("off", "third_sr") - 2, f"Win first and second down: they're {_rk(R('off', 'third_sr'))} on third down ({pct(V('off', 'third_sr'))} success)."))
    if R("off", "stuff_rate") >= n - 6:
        c.append((R("off", "stuff_rate") - 3, f"Penetrate against the run: {pct(V('off', 'stuff_rate'))} of their runs are stopped at or behind the line ({_rk(R('off', 'stuff_rate'))})."))
    if R("off", "rz_td") >= n - 6:
        c.append((R("off", "rz_td") - 3, f"Bend, don't break: they score touchdowns on only {pct(V('off', 'rz_td'))} of red-zone trips ({_rk(R('off', 'rz_td'))})."))
    c.sort(key=lambda x: -x[0])
    out = [x[1] for x in c[:4]]
    if not out:
        weakest = sorted([(R(side, k), side, k) for side in ("off", "def") for k in ("epa_db", "epa_rush", "explosive", "third_sr", "rz_td")], key=lambda x: -x[0])[0]
        r, side, k = weakest
        ph = (OFF_PHRASES if side == "off" else DEF_PHRASES)[k](V(side, k))
        out.append(f"There's no glaring hole. The least-bad spot to attack is their {ph}, {ordinal(r)}; otherwise you need to win the turnover battle.")
    return out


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
    return {
        "offense": offense_identity(S, t, name),
        "defense": defense_identity(S, t, name),
        "strengths": good,
        "weaknesses": bad,
        "beat": how_to_beat(S, t, name),
        "matchups": matchups(S, M, t, names),
    }


# --- game preview: strengths and weaknesses in this matchup ----------------------
# Per unit key: phrases for my offense/defense being good or bad, the label of the
# opponent's matching unit, and what it means when they meet.
PV = {
    "epa_db": dict(
        og="throwing the ball ({r} in EPA per dropback)", ob="a passing game that hasn't found its footing ({r} in EPA per dropback)",
        dg="taking away the pass ({r} in EPA per dropback allowed)", db="a leaky pass defense ({r} in EPA per dropback allowed)",
        ol="in passing offense", dl="against the pass",
        edge_o="expect {T} to put it in the air early and often", edge_d="they'll struggle to throw their way into this game",
        risk_o="if {T} fall behind and have to throw, it could get ugly", risk_d="their passing attack will test that secondary all day"),
    "epa_rush": dict(
        og="running the ball ({r} in EPA per carry)", ob="a run game that rarely gets going ({r} in EPA per carry)",
        dg="shutting down the run ({r} in EPA per carry allowed)", db="a soft run defense ({r} in EPA per carry allowed)",
        ol="in rushing offense", dl="against the run",
        edge_o="expect {T} to lean on the ground game and shorten the game", edge_d="they could end up one-dimensional",
        risk_o="don't expect the run game to bail them out", risk_d="they can grind out drives and keep {T}' offense on the sideline"),
    "explosive": dict(
        og="hitting big plays ({r} in explosive play rate)", ob="a lack of big plays ({r} in explosive play rate)",
        dg="keeping everything in front of them ({r} in explosive plays allowed)", db="giving up chunk plays ({r} in explosive plays allowed)",
        ol="in explosive plays", dl="in big plays allowed",
        edge_o="the shots downfield should be there", edge_d="they'll have to earn every yard",
        risk_o="they'll need long, mistake-free drives to score", risk_d="one blown coverage could swing this game"),
    "sack_rate": dict(
        og="keeping the quarterback clean (sacked on just {v} of dropbacks, {r})", ob="protection (a sack on {v} of dropbacks, {r})",
        dg="getting after the quarterback ({v} sack rate, {r})", db="a pass rush that rarely gets home ({v} sack rate, {r})",
        ol="in pass protection", dl="in sack rate",
        edge_o="the quarterback should have time to let routes develop", edge_d="it could be a long day for their quarterback",
        risk_o="the pass rush could wreck drives before they start", risk_d="their quarterback should have all day to throw"),
    "give_rate": dict(
        og="taking care of the ball ({r} in turnover rate)", ob="ball security (turnovers on {v} of plays, {r})",
        dg="taking the ball away ({r} in takeaway rate)", db="a lack of takeaways ({r} in takeaway rate)",
        ol="in ball security", dl="in takeaways",
        edge_o="they won't get many free possessions", edge_d="short fields are in play",
        risk_o="giveaways could decide this one", risk_d="they'll need to win this without turnover luck"),
    "third_sr": dict(
        og="moving the chains on third down ({r})", ob="third down ({r} in success rate)",
        dg="getting off the field on third down ({r})", db="third-down defense ({r})",
        ol="on third down", dl="in third-down defense",
        edge_o="drives should stay alive", edge_d="expect plenty of punts",
        risk_o="third-and-long could be a theme", risk_d="they'll extend drives they have no business extending"),
    "rz_td": dict(
        og="finishing drives ({r} in red-zone touchdown rate)", ob="red-zone finishing ({r} in touchdown rate)",
        dg="tightening up in the red zone ({r})", db="red-zone defense ({r} in touchdown rate allowed)",
        ol="in the red zone", dl="in red-zone defense",
        edge_o="trips inside the 20 should turn into touchdowns", edge_d="they may be settling for field goals",
        risk_o="red-zone trips may turn into field goals", risk_d="drives that reach the 20 are likely to end in touchdowns"),
    "success": dict(
        og="staying ahead of the sticks ({r} in success rate)", ob="staying on schedule ({r} in success rate)",
        dg="winning down to down ({r} in success rate allowed)", db="down-to-down defense ({r} in success rate allowed)",
        ol="in success rate", dl="in success rate allowed",
        edge_o="{T} should be able to stay on schedule all day", edge_d="they'll be playing behind the chains",
        risk_o="expect a lot of second-and-long", risk_d="they should be able to stay on schedule"),
}


def _pv_items(S, t, o):
    out = []
    for k, P in PV.items():
        for side, oside in (("off", "def"), ("def", "off")):
            r = _r(S, side, t, k)
            ro = _r(S, oside, o, k)
            v = _v(S, side, t, k)
            out.append({"k": k, "side": side, "r": r, "ro": ro, "v": v, "P": P})
    return out


def _fmt_pv(x, which):
    v = x["v"]
    vt = f"{v * 100:.1f}%" if x["k"] in ("sack_rate", "give_rate") else f"{v:.2f}"
    return x["P"][which].format(r=ordinal(x["r"]), v=vt)


def preview(S, t, o, names):
    """Strengths and weaknesses of team t, framed against opponent o."""
    n = S["n"]
    T, O = names[t], names[o]
    fill = lambda txt: txt.format(T=T, O=O)
    items = _pv_items(S, t, o)

    # strengths: good units, preferring ones that meet an opponent weakness
    good = sorted([x for x in items if x["r"] <= 10], key=lambda x: -((n + 1 - x["r"]) + 0.7 * x["ro"]))
    s = []
    if good:
        g = good[:2]
        ph = [_fmt_pv(x, "og" if x["side"] == "off" else "dg") for x in g]
        s.append(f"{cap(T)} are at their best " + (f"{ph[0]} and {ph[1]}." if len(ph) > 1 else f"{ph[0]}."))
        x = g[0]
        lab = x["P"]["dl" if x["side"] == "off" else "ol"]
        if x["ro"] >= 20:
            s.append(f"That's the matchup to watch: {O} rank {ordinal(x['ro'])} {lab}, so {fill(x['P']['edge_o' if x['side'] == 'off' else 'edge_d'])}.")
        elif x["ro"] <= 10:
            s.append(f"It's strength on strength, though: {O} rank {ordinal(x['ro'])} {lab}, and whoever wins that battle probably wins the game.")
        elif len(g) > 1 and g[1]["ro"] >= 20:
            y = g[1]
            lab = y["P"]["dl" if y["side"] == "off" else "ol"]
            s.append(f"The edge is in the second part: {O} rank {ordinal(y['ro'])} {lab}, so {fill(y['P']['edge_o' if y['side'] == 'off' else 'edge_d'])}.")
        else:
            s.append(f"{cap(O)} are middle of the pack there ({ordinal(x['ro'])} {lab}), so it's {T}' game to impose.")
    else:
        best = sorted(items, key=lambda x: x["r"])[:2]
        ph = [_fmt_pv(x, "og" if x["side"] == "off" else "dg") for x in best]
        s.append(f"Nothing {T} do is elite, but their best traits are {ph[0]} and {ph[1]}.")
    strengths = cap(" ".join(s))

    # weaknesses: bad units, preferring ones the opponent is built to exploit
    bad = sorted([x for x in items if x["r"] >= n - 9], key=lambda x: -(x["r"] + 0.7 * (n + 1 - x["ro"])))
    w = []
    if bad:
        b = bad[:2]
        ph = [_fmt_pv(x, "ob" if x["side"] == "off" else "db") for x in b]
        w.append("The concern is " + (f"{ph[0]}, along with {ph[1]}." if len(ph) > 1 else f"{ph[0]}."))
        x = b[0]
        lab = x["P"]["dl" if x["side"] == "off" else "ol"]
        risk = fill(x["P"]["risk_o" if x["side"] == "off" else "risk_d"])
        if x["ro"] <= 10:
            w.append(f"{cap(O)} are built to exploit it ({ordinal(x['ro'])} {lab}), so {risk}.")
        elif x["ro"] >= 22:
            w.append(f"The good news: {O} rank just {ordinal(x['ro'])} {lab}, so it may not get exposed this week.")
        else:
            w.append(f"{cap(O)} rank {ordinal(x['ro'])} {lab}, so expect them to test it.")
    else:
        worst = sorted([x for x in items if x["r"] >= n - 14], key=lambda x: -x["r"])[:1]
        if worst:
            x = worst[0]
            lab = x["P"]["dl" if x["side"] == "off" else "ol"]
            w.append(f"There aren't many holes to pick at. The closest thing is {_fmt_pv(x, 'ob' if x['side'] == 'off' else 'db')}, and {O} rank {ordinal(x['ro'])} {lab}.")
        else:
            w.append(f"It's hard to find a weakness: {T} rank in the top half in everything here. Beating them likely takes turnovers or a big day from the quarterback.")
    return {"strengths": strengths, "weaknesses": " ".join(w)}
