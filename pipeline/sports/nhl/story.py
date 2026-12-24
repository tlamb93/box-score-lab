"""Hockey game write-ups: how it was decided, each attack, each defense. The
numbers behind each paragraph come back as `stats` (see prose.py)."""
from prose import Beat, bestworst, cap, count, names as fillers, num, ok, pair, smooth, stat, tagged, weave


def _last(n):
    p = str(n).split()
    return " ".join(p[1:]) if len(p) > 1 else n


NARROW = ["{W} edged {L} {s}{how}", "{W} squeezed past {L} {s}{how}", "One goal was the difference as {W} beat {L} {s}{how}"]
KEY = {
    "earned": ["{W} were the better team and the score says so", "{W} earned it, with the better chances most of the way", "This was no fluke, because {W} had the better of the chances"],
    "goalie": ["{L} had the better of the play, but {g} stood in the way", "{g} stole this one for {W}", "{W} can thank {g}, because {L} had the better chances"],
    "finish": ["{L} created more and {W} finished better, which is how these things go sometimes", "{W} made the most of fewer chances", "{W} didn't need as many looks as {L}, because theirs went in"],
    "bounces": ["{L} had the better chances and nothing to show for it", "{W} got away with one, since {L} had the better chances"],
    "even": ["There wasn't much between them in the quality of the chances", "The chances were about even, so it came down to who buried theirs", "Neither side had a real edge in chances"],
}
CLOSE = ["{W} got past {L} {s}{how}", "It ended {s}{how}, and {W} were on the right side of it", "{W} took it {s}{how}"]
WIDE = ["{W} rolled past {L} {s}", "{W} handled {L} {s}", "{W} put {L} away {s}", "It finished {s} for {W}, and it was that kind of game"]


def key_story(R, order, s, how, v):
    """order: (winner, loser). how: '', ' in overtime', ' in a shootout'."""
    W, L = R[order[0]], R[order[1]]
    rw, rl = W["r"], L["r"]
    xw, xl = rw["xgf"], rl["xgf"]
    g = W["goalie"]
    fill = {"W": W["name"], "L": L["name"], "s": s, "how": how, "g": g["name"] if g else "", "cW": cap(W["name"])}
    say = lambda opts, **kw: v.pick(opts).format(**fill, **kw)
    kind = "earned" if xw >= xl + .75 else "even" if xl < xw + .75 else "goalie" if g and g["gsax"] >= .8 else "finish" if rw["gax"] > .8 else "bounces"
    result = say(NARROW + CLOSE if how or abs(rw["gf"] - rl["gf"]) <= 1 else CLOSE if abs(rw["gf"] - rl["gf"]) <= 2 else WIDE)
    out = [say(KEY[kind]), result] if v.chance(.5) else [result, say(KEY[kind])]
    star = W["star"]
    stats = []
    if star:
        bits = [count(star["g"], "goal") if star["g"] else "", count(star["a"], "assist") if star["a"] else ""]
        bits = " and ".join(b for b in bits if b)
        if bits:
            n = star["name"]
            out.append(f"{n} had a hat trick" + (f" and {count(star['a'], 'assist')}" if star["a"] else "") if star["g"] == 3 else
                       v.pick([f"{n} led the way with {bits}", f"{n} did the most damage, with {bits}", f"{n} had {bits} for {W['name']}", f"The big contribution came from {n}, who had {bits}"]))
            stats = [stat(f"{_last(n)} GameSc", star["gmsc"], "num2", star.get("p_gmsc"))]
    pw, pl = rw["ppg"], rl["ppg"]
    if pw >= 2 and pw > pl:
        out.append(say(["The power play delivered {n} goals", "{W} got {n} on the power play, and that mattered"], n=num(pw)))
    elif pl >= 2 and pl > pw:
        out.append(say(["{L} got {n} on the power play and still came up short"], n=num(pl)))
    ab = R["_order"]
    P = lambda lab, f, k: pair(lab, f, [(t, R[t]["r"][k], R[t]["p"].get(k)) for t in ab])
    gs = [stat(f"{_last(g['name'])} GSAx", g["gsax"], "signed2", g.get("p_gsax"))] if g and kind in ("goalie", "even") else []
    pp = [P("Power-play goals", "int", "ppg")] if max(pw, pl) >= 2 else []
    return {"text": smooth(out), "stats": tagged([P("Expected goals", "num2", "xgf"), P("5v5 xG%", "pct1", "xg_pct5")] + gs + stats + pp + [P("High-danger", "int", "hd"), P("Shots", "int", "sf")], 5)}


O_TIER = [
    (85, "o_great", 1, ["{T} swarmed {O}", "{T} created chances all game", "{Ts} attack was relentless", "{T} spent the game around {Os} net"], ["they piled up quality chances", "it was a terrific attacking game"]),
    (62, "o_good", 1, ["{T} generated plenty", "{T} had a good attacking game", "{T} found their looks", "{Ts} attack did its part"], ["they created more than enough", "the attack as a whole was good"]),
    (38, "o_ok", 0, ["{T} created a fair amount without tilting the ice", "{Ts} attack was about average", "{T} had their moments up front", "It was an ordinary attacking game for {T}"], ["the chances came at about the usual rate", "the attack as a whole was ordinary"]),
    (15, "o_bad", -1, ["{T} didn't create much", "Chances were hard to find for {T}", "{Ts} attack was quiet", "{T} had trouble getting to good ice"], ["they didn't create much overall", "good looks were rare"]),
    (0, "o_awful", -1, ["{T} barely threatened", "{T} generated next to nothing", "{Ts} attack never showed up"], ["they created next to nothing"]),
]


def offense(F, O, v):
    r, p = F["r"], F["p"]
    P = lambda k: p.get(k) if ok(p.get(k)) else 50
    S = lambda lab, k, f: stat(lab, r[k], f, p.get(k))
    won, gf = F["won"], int(r["gf"])
    xg = P("xgf")
    _, key, pol, lead, follow = next(t for t in O_TIER if xg >= t[0])
    XG = S("Expected goals", "xgf", "num2")
    verdict = Beat(key, 10, pol, lead, follow, [XG])
    b = []
    fin = [stat("Goals", gf, "int", p.get("gf")), S("Goals above exp.", "gax", "signed2")]
    if r["gax"] >= 1.5:
        b.append(Beat("finish", 7.6, 1, ["{T} buried just about everything", "{T} finished like a team that couldn't miss"], ["they finished far better than the chances said they should", f"they turned a modest set of chances into {count(gf, 'goal')}" if xg < 60 else "they made good on their looks"], fin))
    elif r["gax"] <= -1.5 and gf == 0:
        b.append(Beat("cold", 7.8, -1, ["{T} did a lot right and still got shut out" if xg >= 50 else "{T} were shut out"], ["nothing went in", "they couldn't solve {Os} goalie"], fin, "finish"))
    elif r["gax"] <= -1.3:
        b.append(Beat("cold", 7.4, -1, ["{T} deserved more than they got"], [f"only {count(gf, 'goal')} came of it", "they couldn't finish what they created", "the finishing let them down"], fin, "finish"))
    elif gf == 0:
        b.append(Beat("cold", 7, -1, ["{T} were shut out"], ["they were shut out", "nothing went in"], fin, "finish"))
    star = F["star"]
    if star and star["pts"] >= 2 and (star["pts"] >= 3 or star["g"] >= 2):
        n = star["name"]
        bits = " and ".join(x for x in (count(star["g"], "goal") if star["g"] else "", count(star["a"], "assist") if star["a"] else "") if x)
        b.append(Beat("star", 7.8 if star["pts"] >= 4 or star["g"] >= 3 else 6.4, 1, [f"{n} was the engine for {{T}}", f"{{T}} followed the lead of {n}"], [f"{n} was in the middle of everything with {bits}", f"{n} finished with {bits}", f"{n} drove it, putting up {bits}"],
                      [stat(f"{_last(n)} points", star["pts"], "int", star.get("p_pts")), stat(f"{_last(n)} GameSc", star["gmsc"], "num2", star.get("p_gmsc"))]))
    x5 = r["xg_pct5"]
    X5 = S("5v5 xG%", "xg_pct5", "pct1")
    if ok(x5):
        if P("xg_pct5") >= 85:
            b.append(Beat("tilt", 6.8, 1, ["{T} owned the puck at 5-on-5", "The ice was tilted toward {T}"], ["they controlled the play at even strength", "at 5-on-5 it was mostly one-way traffic"], [X5]))
        elif P("xg_pct5") <= 15:
            b.append(Beat("tilt", 6.8, -1, ["{T} got outplayed at 5-on-5", "{T} spent most of the game chasing the puck" if P("cf_pct5") <= 25 else "{T} lost the battle at 5-on-5"], ["they were second best at even strength", "at 5-on-5 it was mostly {O}"], [X5]))
    if P("quality") >= 85 and P("cf") <= 45:
        b.append(Beat("quality", 6.2, 1, ["{T} didn't shoot much, but they made the shots count"], ["they were choosy, and the looks were good", "it was quality over quantity"], [S("xG per attempt", "quality", "num2"), S("Shot attempts", "cf", "int")], "style"))
    elif P("cf") >= 80 and P("quality") <= 35:
        b.append(Beat("volume", 6.2, 0, ["{T} threw everything at the net"], ["there were a lot of shots, most of them from places that don't scare a goalie", "it was more quantity than quality"], [S("Shot attempts", "cf", "int"), S("xG per attempt", "quality", "num2")], "style"))
    elif P("hd") >= 88:
        b.append(Beat("net", 6, 1, ["{T} got to the front of the net and stayed there"], ["they kept getting to the front of the net", "a lot of it came from in tight"], [S("High-danger", "hd", "int")], "style"))
    elif P("hd") <= 12:
        b.append(Beat("outside", 5.8, -1, (), ["almost everything came from the outside", "they never got to the front of the net"], [S("High-danger", "hd", "int")], "style"))
    if P("rush") >= 92:
        b.append(Beat("rush", 5.6, 1, ["{T} kept catching {O} in transition"], ["they were dangerous off the rush", "the rush kept producing looks"], [S("Rush chances", "rush", "int")]))
    n, g = int(r["pp_n"]), int(r["ppg"])
    pps = [stat("Power play", f"{g}/{n}", "text", p.get("pp_pct")), S("Power-play xG", "ppxg", "num2")] if n else []
    if g >= 2:
        b.append(Beat("pp", 7, 1, ["The power play did the work for {T}"], [f"the power play struck {('twice' if g == 2 else num(g) + ' times')}", f"they got {num(g)} on the power play"], pps))
    elif n >= 4 and g == 0:
        b.append(Beat("pp", 6, -1, (), [f"the power play went nowhere in {num(n)} tries", f"{num(n)} power plays came and went without a goal"], pps))
    elif g == 1:
        b.append(Beat("pp", 4.6, 1, (), ["the power play chipped in with one", "they got one on the power play"], pps))
    if P("give") <= 8 and v.chance(.6):
        b.append(Beat("give", 4.8, -1, (), ["they were careless with the puck", "the giveaways piled up"], [S("Giveaways", "give", "int")]))
    if not b or len(b) < 2:
        b.append(bestworst([(p.get("hd"), "around the net", S("High-danger", "hd", "int")), (p.get("cf"), "getting shots away", S("Shot attempts", "cf", "int")), (p.get("rush"), "off the rush", S("Rush chances", "rush", "int")),
                            (p.get("reb"), "on rebounds", S("Rebound chances", "reb", "int"))], v, b))
    core = [XG, stat("Goals", gf, "int", p.get("gf")), X5, S("High-danger", "hd", "int"), S("Shots", "sf", "int"), S("Shot attempts", "cf", "int")]
    return weave(v, verdict, b, fillers(F["name"], O["name"]), 4, core)


D_TIER = [
    (85, "d_great", 1, ["{T} gave up almost nothing", "{T} shut {O} down", "{T} kept a lid on {O}"], ["the whole team defended", "very little got through"]),
    (62, "d_good", 1, ["{T} defended well", "{T} kept {O} under control", "{T} limited the damage", "{T} were tidy in their own end"], ["they defended well as a group", "they were tidy in their own end"]),
    (38, "d_ok", 0, ["{T} gave up about what you'd expect", "{T} were ordinary in their own end", "{Ts} defending was fine, not much more", "{T} bent a little without breaking down"], ["the defending in front was ordinary", "they gave up a normal share of chances"]),
    (15, "d_bad", -1, ["{T} gave up too much", "{T} were loose in their own end", "{T} let {O} get to good spots"], ["the defending in front was loose", "they gave up too many chances"]),
    (0, "d_awful", -1, ["{T} were under siege", "{T} were a mess in their own end", "{T} gave up chance after chance"], ["they were hemmed in and gave up chance after chance", "the team in front was a mess"]),
]


def defense(F, O, v):
    r, p, op = F["r"], F["p"], O["p"]
    flip = lambda k: None if not ok(op.get(k)) else 100 - op[k]
    S = lambda lab, k, f: stat(lab, O["r"][k], f, flip(k))
    xa = flip("xgf") if flip("xgf") is not None else 50
    _, key, pol, lead, follow = next(t for t in D_TIER if xa >= t[0])
    XGA = S("xG allowed", "xgf", "num2")
    verdict = Beat(key, 10, pol, lead, follow, [XGA])
    b, g = [], F["goalie"]
    ga = int(O["r"]["gf"])
    if g:
        n, x = g["name"], g["gsax"]
        gs = [stat(f"{_last(n)} GSAx", x, "signed2", g.get("p_gsax")), stat(f"{_last(n)} SV%", g["sv_pct"], "sv", g.get("p_sv_pct"))]
        saves = f"{int(g['sv'])} of {int(g['sa'])}"
        if ga == 0 and int(g["ga"]) == 0 and g["sa"] >= 15:
            b.append(Beat("shutout", 9, 1, [f"{n} pitched a shutout for {{T}}", f"{n} stopped everything {{O}} sent at {{T}}"], [f"{n} stopped all {int(g['sa'])}", f"{n} did the rest in a shutout"], gs, "goalie"))
        elif x >= 1.5:
            b.append(Beat("stole", 8.5, 1, [f"{n} was outstanding for {{T}}", f"{n} held {{T}} together"], [f"{n} was outstanding, turning away {saves}", f"{n} made save after save", f"{n} took goals off the board"], gs, "goalie"))
        elif x >= .4:
            b.append(Beat("solid", 6, 1, [f"{n} gave {{T}} a good game in net"], [f"{n} was solid in net", f"{n} stopped {saves}, a little better than expected", f"{n} made the saves that were there to be made and a few that weren't"], gs, "goalie"))
        elif x > -.6:
            b.append(Beat("par", 4.8, 0, (), [f"{n} made the saves you'd expect", f"{n} was neither the problem nor the hero", f"{n} did a normal job in net"], gs, "goalie"))
        elif x > -1.6:
            b.append(Beat("leaky", 6.4, -1, (), [f"{n} would like one or two back", f"{n} let in more than the shots called for"], gs, "goalie"))
        else:
            b.append(Beat("rough", 8, -1, [f"{n} had a rough game in net for {{T}}"], [f"{n} had a rough game, stopping only {saves}", f"{n} couldn't come up with the saves"], gs, "goalie"))
    hd = flip("hd")
    if hd is not None and hd >= 88:
        b.append(Beat("slot", 6, 1, ["{T} kept the front of their net clear"], ["{O} never got to the front of the net", "the slot was off limits"], [S("High-danger allowed", "hd", "int")]))
    elif hd is not None and hd <= 12:
        b.append(Beat("slot", 6.2, -1, ["{T} couldn't keep {O} out of the slot"], ["{O} kept getting to the front of the net", "too much came from right in front"], [S("High-danger allowed", "hd", "int")]))
    if (flip("rush") or 50) <= 8:
        b.append(Beat("rush", 5.4, -1, (), ["they got caught in transition too often"], [S("Rush chances allowed", "rush", "int")]))
    n, gg = int(O["r"]["pp_n"]), int(O["r"]["ppg"])
    pk = [stat("Penalty kill", f"{n - gg}/{n}", "text", flip("pp_pct"))] if n else []
    if n >= 4 and gg == 0:
        b.append(Beat("pk", 6.4, 1, (), [f"the penalty kill went a perfect {n} for {n}", f"they killed off all {num(n)} penalties"], pk))
    elif gg >= 2:
        b.append(Beat("pk", 6.4, -1, (), [f"the penalty kill gave up {num(gg)}", f"they were hurt on the penalty kill, allowing {num(gg)}"], pk))
    if n >= 6:
        b.append(Beat("box", 5, -1, (), ["they spent too much time in the penalty box"], [S("Times shorthanded", "pp_n", "int")]))
    if ok(p.get("blk")) and p["blk"] >= 92:
        b.append(Beat("blocks", 5, 1, (), [f"they threw themselves in front of shots, blocking {int(r['blk'])}", "they blocked shots all game"], [stat("Blocks", int(r["blk"]), "int", p["blk"])]))
    if len(b) < 2:
        b.append(bestworst([(hd, "protecting the slot", S("High-danger allowed", "hd", "int")), (flip("cf"), "limiting shot attempts", S("Attempts allowed", "cf", "int")), (flip("rush"), "defending the rush", S("Rush chances allowed", "rush", "int"))], v, b))
    core = [XGA, stat("Goals allowed", ga, "int", flip("gf")), S("High-danger allowed", "hd", "int"), S("Shots allowed", "sf", "int"), S("Attempts allowed", "cf", "int")]
    return weave(v, verdict, b, fillers(F["name"], O["name"]), 4, core)
