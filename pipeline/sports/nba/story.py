"""Analyst-style write-ups for NBA games: how it was decided, each offense and
defense, a one-line takeaway, the luck meter and notable marks."""
import math
import zlib

import numpy as np


def ordinal(n):
    n = int(n)
    return f"{n}{'th' if 11 <= n % 100 <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def pc(x, d=0):
    return "–" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x * 100:.{d}f}%"


def cap(s):
    return s[:1].upper() + s[1:]


def _ok(x):
    return x is not None and not (isinstance(x, float) and math.isnan(x))


def _pick(cands, n):
    cands = [c for c in cands if c and c[1]]
    top = sorted(enumerate(cands), key=lambda x: (-x[1][0], x[0]))[:n]
    top = sorted(top, key=lambda x: x[0])
    return [c for _, c in top]


def _phrase(n, one, many):
    return f"{n} {one if n == 1 else many}"


# --- how it was decided -------------------------------------------------------
def factors(r, lg):
    """Points above league average from each of the four factors."""
    ppp = lg["ppp"]
    shoot = (r["efg"] - lg["efg"]) * 2 * r["fga"]
    plays = r["fga"] + 0.44 * r["fta"] + r["tov"]
    tov = -(r["tov"] - lg["tov_pct"] * plays) * ppp
    orb = (r["orb"] - lg["orb_pct"] * (r["orb"] + r["o_drb"])) * ppp
    ft = r["ftm"] - lg["ftm_fga"] * r["fga"]
    return {"shooting": shoot, "turnovers": tov, "rebounding": orb, "free throws": ft}


def key_story(R, names, score, flow):
    a, h = list(R)
    if score[0] == score[1]:
        return None
    w, l = (a, h) if score[0] > score[1] else (h, a)
    W, L = R[w], R[l]
    margin = abs(score[0] - score[1])
    lg = W["lg"]
    fw, fl = factors(W["r"], lg), factors(L["r"], lg)
    diff = {k: fw[k] - fl[k] for k in fw}
    best = max(diff, key=diff.get)
    nw, nl = names[w], names[l]
    rw, rl = W["r"], L["r"]
    out = []
    tight = margin <= 5
    lead = (f"The {nw} survived by {margin}." if tight else f"The {nw} won by {margin}." if margin < 15
            else f"The {nw} ran away with it, winning by {margin}.")
    out.append(lead)
    three_gap = 3 * (rw["fg3m"] - rl["fg3m"])
    if best == "shooting":
        if three_gap >= 9 and three_gap >= 0.5 * diff["shooting"]:
            out.append(f"It was decided behind the arc: {int(rw['fg3m'])} of {int(rw['fg3a'])} from three against {int(rl['fg3m'])} of {int(rl['fg3a'])}, "
                       f"a {int(three_gap)}-point edge from deep alone.")
        else:
            out.append(f"They simply made more shots: a {pc(rw['efg'], 1)} effective field goal percentage to {pc(rl['efg'], 1)}, "
                       f"with {int(rw['paint'])} points in the paint to {int(rl['paint'])}.")
    elif best == "turnovers":
        out.append(f"The ball-security battle decided it. The {nl} turned it over {int(rl['tov'])} times to {int(rw['tov'])}, "
                   f"and the {nw} scored {int(rw['pts_off_to'])} points off those mistakes.")
    elif best == "rebounding":
        out.append(f"The glass decided it: {int(rw['orb'])} offensive rebounds to {int(rl['orb'])} gave the {nw} the extra possessions "
                   f"(an offensive rebound rate of {pc(rw['orb_pct'])} to {pc(rl['orb_pct'])}).")
    else:
        out.append(f"The free-throw line decided it: {int(rw['ftm'])} of {int(rw['fta'])} for the {nw} against "
                   f"{int(rl['ftm'])} of {int(rl['fta'])} for the {nl}.")
    # what kept the loser in it
    rest = sorted(((k, -v) for k, v in diff.items() if k != best and v < -3), key=lambda x: -x[1])
    if rest:
        k = rest[0][0]
        what = {"shooting": "shot it better", "turnovers": "took better care of the ball",
                "rebounding": "won the offensive glass", "free throws": "won the free-throw battle"}[k]
        out.append(f"The {nl} {what}, but not by enough to make up for it.")
    if flow:
        if flow.get("comeback", 0) >= 10:
            out.append(f"The {nw} came back from {flow['comeback']} down.")
        elif flow.get("blew", 0) >= 10:
            out.append(f"The {nl} let a {flow['blew']}-point lead get away.")
    return " ".join(out)


# --- offense and defense --------------------------------------------------------
TIERS_O = [(90, "scored at will"), (70, "played efficient offense"), (40, "had an ordinary night on offense"),
           (15, "struggled to score"), (0, "could not buy a bucket")]


def offense(F, O):
    """F: this team, O: the opponent. Returns (text, theme)."""
    r, p, pre = F["r"], F["p"], F.get("pre") or {}
    nm = F["name"]
    s = []  # (priority, text, theme)
    op = p.get("ortg")
    verb = next(v for t, v in TIERS_O if (op or 0) >= t)
    ctx = ""
    if _ok(pre.get("ortg")):
        dlt = r["ortg"] - pre["ortg"]
        if abs(dlt) >= 6:
            ctx = f", {'well above' if dlt > 0 else 'well below'} their {pre['ortg']:.1f} average coming in"
    theme = {"scored at will": "o_great", "played efficient offense": "o_good", "had an ordinary night on offense": "o_meh",
             "struggled to score": "o_bad", "could not buy a bucket": "o_awful"}[verb]
    s.append((10, f"{cap(nm)} {verb}: {r['ortg']:.1f} points per 100 possessions{ctx}.", theme))

    # star line (with the second scorer folded in)
    st = F.get("star")
    sup = F.get("support")
    if st:
        eff = st["ts"]
        tail = ""
        if sup:
            tail = f" {sup['name']} added {int(sup['pts'])}{', with ' + str(int(sup['ast'])) + ' assists' if sup['ast'] >= 7 else ''}."
        if st["pts"] >= 25 and _ok(eff) and eff >= 0.62:
            s.append((8, f"{st['name']} was the engine, with {int(st['pts'])} points on {int(st['fgm'])}-of-{int(st['fga'])} shooting"
                         f" ({pc(eff, 1)} true shooting).{tail}", "star"))
        elif st["fga"] >= 18 and _ok(eff) and eff < 0.48:
            s.append((8, f"{st['name']} scored {int(st['pts'])} but needed {int(st['fga'])} shots to get there"
                         f" ({pc(eff, 1)} true shooting).{tail}", "volume"))
        elif st["pts"] >= 15:
            s.append((6, f"{st['name']} led them with {int(st['pts'])} points on {int(st['fgm'])}-of-{int(st['fga'])} shooting.{tail}", None))

    # three-point shooting vs. their norm
    p3 = r["fg3_pct"]
    if r["fg3a"] >= 20 and _ok(p3) and _ok(pre.get("fg3_pct")):
        d3 = p3 - pre["fg3_pct"]
        if d3 >= 0.08:
            s.append((7, f"The threes fell: {int(r['fg3m'])} of {int(r['fg3a'])} ({pc(p3)}), far better than their usual {pc(pre['fg3_pct'])}.", "hot3"))
        elif d3 <= -0.08:
            s.append((7, f"The threes did not fall: {int(r['fg3m'])} of {int(r['fg3a'])} ({pc(p3)}), against {pc(pre['fg3_pct'])} coming in. "
                         "Some of that is variance, but it sank the offense.", "cold3"))
    # paint / rim
    if (p.get("paint") or 0) >= 85:
        s.append((6, f"They lived in the paint: {int(r['paint'])} points inside.", "paint"))
    elif (p.get("paint") or 100) <= 15 and r["fg3_rate"] < 0.5:
        s.append((5, f"They never got anything easy at the rim, just {int(r['paint'])} points in the paint.", "no_rim"))
    # free throws
    if (p.get("ftr") or 0) >= 85:
        s.append((5, f"They got to the line {int(r['fta'])} times, a {pc(r['ftr'])} free throw rate.", "line"))
    if r["fta"] >= 15 and _ok(r["ft_pct"]) and r["ft_pct"] < 0.68:
        s.append((6, f"They left points at the stripe, making {int(r['ftm'])} of {int(r['fta'])} free throws.", "ft_miss"))
    # turnovers
    tp = p.get("tov_pct")
    if tp is not None and tp <= 15:
        s.append((8, f"Ball security was the problem: {int(r['tov'])} turnovers ({pc(r['tov_pct'])} of possessions) became "
                     f"{int(O['r']['pts_off_to'])} points the other way.", "tov"))
    elif tp is not None and tp >= 88 and r["tov"] <= 9:
        s.append((4, f"They took care of the ball, with only {int(r['tov'])} turnovers.", "clean"))
    # offensive rebounds
    if (p.get("orb_pct") or 0) >= 88:
        s.append((6, f"They manufactured extra chances with {int(r['orb'])} offensive rebounds ({pc(r['orb_pct'])} of their misses).", "boards"))
    # ball movement
    if (p.get("ast_rate") or 0) >= 90 and r["ast"] >= 28:
        s.append((5, f"The ball moved: {int(r['ast'])} assists on {int(r['fgm'])} made shots.", "share"))
    elif (p.get("ast_rate") or 100) <= 10:
        s.append((4, f"It was a lot of one-on-one, with assists on only {pc(r['ast_rate'])} of their baskets.", "iso"))
    # transition
    if (p.get("fb") or 0) >= 90:
        s.append((5, f"They pushed the pace and got {int(r['fb'])} fast-break points.", "run"))
    used = {c[2] for c in s}
    fac = {"efg": ("hot3", "cold3", "paint", "no_rim"), "tov_pct": ("tov", "clean"), "orb_pct": ("boards",), "ftr": ("line", "ft_miss")}
    good = {"efg": f"The foundation was shot-making: a {pc(r['efg'], 1)} effective field goal percentage.",
            "tov_pct": f"They took care of the ball, with {_phrase(int(r['tov']), 'turnover', 'turnovers')}.",
            "orb_pct": f"They won extra possessions with {int(r['orb'])} offensive rebounds.",
            "ftr": f"They were aggressive, getting to the line {int(r['fta'])} times."}
    bad = {"efg": f"The shots weren't there: a {pc(r['efg'], 1)} effective field goal percentage, {int(r['fg3m'])} of {int(r['fg3a'])} from three.",
           "tov_pct": f"{_phrase(int(r['tov']), 'turnover', 'turnovers')} cost them, turning into {int(O['r']['pts_off_to'])} points the other way.",
           "orb_pct": f"They got few second chances, with only {int(r['orb'])} offensive rebounds.",
           "ftr": f"They settled, getting to the line only {int(r['fta'])} times."}
    ranked = sorted((k for k in fac if p.get(k) is not None and not (used & set(fac[k]))), key=lambda k: p[k])
    if ranked:
        hi, lo = ranked[-1], ranked[0]
        if p[hi] >= 70:
            s.append((5, good[hi], None))
        if p[lo] <= 30:
            s.append((5, bad[lo], None))
    chosen = _pick(s, 5)
    best = max((c for c in chosen if c[2]), key=lambda c: c[0], default=None)
    return " ".join(c[1] for c in chosen), (best[2] if best else theme)


TIERS_D = [(90, "locked down"), (70, "defended well"), (40, "were ordinary on defense"), (15, "struggled to get stops"),
           (0, "had no answers on defense")]


def defense(F, O):
    r, p = F["r"], F["p"]
    nm = F["name"]
    on = O["name"]
    s = []
    dp = p.get("drtg")
    verb = next(v for t, v in TIERS_D if (dp or 0) >= t)
    theme = {"locked down": "d_great", "defended well": "d_good", "were ordinary on defense": "d_meh",
             "struggled to get stops": "d_bad", "had no answers on defense": "d_awful"}[verb]
    opre = (O.get("pre") or {}).get("ortg")
    ctx = ""
    if _ok(opre) and O.get("pre_rank"):
        rk = O["pre_rank"]
        if rk <= 8 and dp is not None and dp >= 60:
            ctx = f", impressive against an offense that came in {ordinal(rk)} in the league"
        elif rk >= 23 and dp is not None and dp <= 40:
            ctx = f", and that was against an offense that came in {ordinal(rk)}"
    s.append((10, f"{cap(nm)} {verb}, allowing {r['drtg']:.1f} points per 100 possessions{ctx}.", theme))
    ost = O.get("star")
    if ost and ost["pts"] >= 30:
        s.append((7, f"They had no answer for {ost['name']}, who scored {int(ost['pts'])}.", "star_d"))
    # opponent shooting
    o3 = r["o_fg3_pct"]
    if r["o_fg3a"] >= 20 and _ok(o3):
        if o3 >= 0.45:
            s.append((7, f"{cap(on)} made {int(r['o_fg3m'])} of {int(r['o_fg3a'])} threes. Some of that is shot-making a defense can't control, "
                         "but too many looks were open.", "open3"))
        elif o3 <= 0.27:
            s.append((6, f"{cap(on)} shot {int(r['o_fg3m'])} of {int(r['o_fg3a'])} from three, a mix of good closeouts and some luck.", "cold3d"))
    if (p.get("o_paint") or 50) <= 12:
        s.append((7, f"The paint was open all night: {int(r['o_paint'])} points allowed inside.", "soft_paint"))
    elif (p.get("o_paint") or 50) >= 88:
        s.append((6, f"They walled off the rim, allowing just {int(r['o_paint'])} points in the paint"
                     f"{' with ' + str(int(r['blk'])) + ' blocks' if r['blk'] >= 7 else ''}.", "rim"))
    # turnovers forced
    if (p.get("o_tov_pct") or 0) >= 85:
        s.append((8, f"They were disruptive, forcing {int(r['o_tov'])} turnovers"
                     f"{' with ' + str(int(r['stl'])) + ' steals' if r['stl'] >= 9 else ''} and scoring {int(r['pts_off_to'])} off them.", "havoc"))
    # defensive rebounding
    if (p.get("drb_pct") or 50) <= 12:
        s.append((7, f"They couldn't finish possessions: {on} grabbed {int(r['o_orb'])} offensive rebounds.", "glass"))
    elif (p.get("drb_pct") or 0) >= 88:
        s.append((4, f"They ended possessions, allowing only {int(r['o_orb'])} offensive rebounds.", "finish"))
    # fouling
    if (p.get("o_ftr") or 50) <= 12:
        s.append((6, f"They fouled too much, sending {on} to the line {int(r['o_fta'])} times.", "fouls"))
    # transition
    if (p.get("o_fb") or 50) <= 10:
        s.append((6, f"Transition defense let them down: {int(r['o_fb'])} fast-break points allowed.", "transition"))
    used = {c[2] for c in s}
    fac = {"o_efg": ("open3", "cold3d", "soft_paint", "rim"), "o_tov_pct": ("havoc",), "drb_pct": ("glass", "finish"), "o_ftr": ("fouls",)}
    good = {"o_efg": f"The shot defense held up: {on} managed a {pc(r['o_efg'], 1)} effective field goal percentage.",
            "o_tov_pct": f"They made {on} work, forcing {_phrase(int(r['o_tov']), 'turnover', 'turnovers')}.",
            "drb_pct": f"They finished possessions, allowing only {int(r['o_orb'])} offensive rebounds.",
            "o_ftr": f"They defended without fouling; {on} took only {int(r['o_fta'])} free throws."}
    bad = {"o_efg": f"The problem was shot defense: {on} posted a {pc(r['o_efg'], 1)} effective field goal percentage.",
           "o_tov_pct": f"They rarely disrupted anything, forcing just {_phrase(int(r['o_tov']), 'turnover', 'turnovers')}.",
           "drb_pct": f"They gave up {int(r['o_orb'])} offensive rebounds, and the second chances added up.",
           "o_ftr": f"They fouled too much, sending {on} to the line {int(r['o_fta'])} times."}
    ranked = sorted((k for k in fac if p.get(k) is not None and not (used & set(fac[k]))), key=lambda k: p[k])
    if ranked:
        hi, lo = ranked[-1], ranked[0]
        if p[hi] >= 70:
            s.append((5, good[hi], None))
        if p[lo] <= 30:
            s.append((5, bad[lo], None))
    chosen = _pick(s, 4)
    best = max((c for c in chosen if c[2]), key=lambda c: c[0], default=None)
    return " ".join(c[1] for c in chosen), (best[2] if best else theme)


QUOTES = {
    "o_great": ["When the ball moves like that and the shots fall, there's no scheme that stops you.",
                "That's as good as an offense looks in this league. Every possession had a purpose.",
                "They got whatever they wanted, wherever they wanted it."],
    "o_good": ["Good shots, good spacing, good decisions. That's a winning formula.",
               "Nothing flashy, just efficient basketball possession after possession."],
    "o_meh": ["Some good stretches, some empty ones. They'll want more consistency.",
              "An average night. Not enough to worry about, not enough to brag about."],
    "o_bad": ["Every basket was a grind. They never found a rhythm.",
              "Too many possessions ended with a tough shot late in the clock."],
    "o_awful": ["Nothing went in and nothing came easy. You flush that one and move on.",
                "When you can't score, everything else gets harder. That was a long night."],
    "star": ["When your best player is that efficient, you just keep giving him the ball.",
             "That's what stars do. He made the game look simple."],
    "volume": ["Getting shots up isn't the same as getting good shots. The offense needed more balance.",
               "He kept firing, but the offense got predictable. The ball has to move."],
    "hot3": ["This is a make-or-miss league, and they made them.",
             "When the threes are falling like that, the math is on your side."],
    "cold3": ["Live by the three, die by the three. Tonight they died by it.",
              "Good looks that didn't go down. You can live with that, but it costs you games."],
    "paint": ["They attacked the basket all night. That's where easy points come from.",
              "Paint touches win. They broke the defense down and finished at the rim."],
    "no_rim": ["Settling for jumpers makes for a long night. They have to get downhill.",
               "No pressure on the rim, no easy points. Everything was contested."],
    "line": ["Getting to the line stops the clock and gets the other team in foul trouble. Smart basketball.",
             "Aggression gets rewarded. They attacked and lived at the stripe."],
    "ft_miss": ["Free throws are free for a reason. You can't leave those points on the floor.",
                "The free throws will haunt them on the film."],
    "tov": ["You can't give a good team extra possessions. The turnovers were the story.",
            "Live-ball turnovers are layups the other way. That has to get cleaned up."],
    "clean": ["Take care of the ball and you'll get a shot every possession. They did that.",
              "Clean, mistake-free basketball."],
    "boards": ["Effort plays. Offensive rebounds are about wanting it more.",
               "Second chances add up. They outworked people on the glass."],
    "share": ["That's unselfish basketball. The extra pass was there and they made it.",
              "When the ball moves, everybody eats."],
    "iso": ["Too much one-on-one. The offense got stagnant.",
            "The ball stuck. You need movement to beat a set defense."],
    "run": ["They got out and ran. Easy baskets before the defense can set up.",
            "Pace kills when you have the legs. They wore them down in transition."],
    # defense
    "d_great": ["That's championship-level defense. Every shot was contested.",
                "They took away the first option, then the second. Nothing came easy."],
    "d_good": ["Solid on the ball, good rotations, and they finished possessions.",
               "A good defensive night. They made them work for everything."],
    "d_meh": ["Some good possessions, some breakdowns. They'll be watching film on the rotations.",
              "Not bad, not great. They have more in them on that end."],
    "d_bad": ["Too many breakdowns. Somebody was always a step late.",
              "They couldn't string stops together, and that's the whole game."],
    "d_awful": ["They got torched. Whatever the game plan was, it didn't survive the first quarter.",
                "No resistance at all. That's an effort and communication problem."],
    "open3": ["You can't give a shooting team that many clean looks.",
              "Closeouts were late all night. In this league, that's three points."],
    "cold3d": ["They contested well, and the shots didn't fall. You'll take it.",
               "Some of it was the defense, some of it was luck. They'll take both."],
    "soft_paint": ["Nobody protected the rim. You can't let teams walk into layups.",
                   "No resistance inside. The help defense never came."],
    "rim": ["They shut down the paint. Everything had to be a jumper over a hand.",
            "Rim protection changes everything. Drivers saw bodies all night."],
    "havoc": ["Active hands, live-ball turnovers, easy points. That's how a defense changes a game.",
              "They turned defense into offense. That's the blueprint."],
    "glass": ["You can't play good defense for 22 seconds and then give up the offensive rebound.",
              "Finishing the possession is part of defense. They didn't do it."],
    "finish": ["Get the stop, get the rebound, go. They finished possessions.",
               "One shot and done. That's how you defend."],
    "fouls": ["You can't foul that much. You're giving away free points and stopping your own transition.",
              "Too many bailouts. Defend without fouling."],
    "star_d": ["When a star gets going like that, you have to send help earlier and make someone else beat you.",
               "You can't let one guy beat you. They needed a second body on him all night."],
    "transition": ["Transition defense is effort. They didn't get back.",
                   "They lost the race back down the floor too many times."],
}


def quote(theme, seed, avoid=()):
    opts = QUOTES.get(theme) or []
    if not opts:
        return None
    i = zlib.crc32(seed.encode()) % len(opts)
    for j in range(len(opts)):
        q = opts[(i + j) % len(opts)]
        if q not in avoid:
            return q
    return opts[i]
