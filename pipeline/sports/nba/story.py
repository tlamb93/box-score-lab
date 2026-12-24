"""Write-ups for NBA games: how it was decided, each offense and each defense.
Every write-up comes back as {"text", "stats"}: a short paragraph that keeps
to what mattered, and the numbers behind it for the shaded chips under it.
See prose.py for how the paragraphs are put together."""
import math
import zlib

from prose import Beat, Voice, bestworst, cap, count, dedupe, names as fillers, num, ok as _ok, pair, smooth, stat, weave


def ordinal(n):
    n = int(n)
    return f"{n}{'th' if 11 <= n % 100 <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def pc(x, d=0):
    return "–" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x * 100:.{d}f}%"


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


KEY_CAUSE = {
    "threes": ["The three-point line was the difference, worth {gap} more points to {W} than to {L}",
               "{W} built the win from deep, where they outscored {L} by {gap}",
               "Take away the threes and it's a different game: {W} came out {gap} points ahead behind the arc",
               "This one was settled behind the arc, where {W} had a {gap}-point edge"],
    "paint": ["{W} kept getting to the basket, and {L} never found a way to keep them out of the paint",
              "The paint belonged to {W}, and the better looks came with it",
              "{W} won it at the rim, where the easy points were"],
    "shooting": ["{W} simply shot it better, and nothing else on the stat sheet mattered as much",
                 "Shot-making settled it. {cW} got more out of nearly every look than {L} did",
                 "It came down to who put the ball in the basket, and that was {W}",
                 "There was no trick to this one: {W} made their shots and {L} didn't make enough of theirs"],
    "turnovers": ["{L} kept giving the ball away, and {W} kept turning it into points",
                  "Careless hands cost {L}. {cW} cashed in {ptso} points off their mistakes",
                  "{W} won the possession battle by simply holding on to the ball better than {L} did",
                  "The giveaways did in {L}, who handed {W} chance after chance"],
    "rebounding": ["{W} owned the offensive glass, and the second chances were the difference",
                   "Extra possessions decided it: {W} kept rebounding their own misses and {L} couldn't stop them",
                   "{L} got stops, but {W} kept getting the ball back anyway"],
    "even": ["No single thing decided it, and {W} were just a little better at a little of everything", "You could look for a turning point in the numbers and not find one",
             "There wasn't much between them in any one area", "The numbers say this could have gone either way"],
    "free throws": ["The free-throw line was the separator, with {W} making {ftm} to {oftm} for {L}",
                    "{W} did their damage at the stripe, where {L} couldn't keep up",
                    "Trips to the line tipped it toward {W}, who got more out of them than {L} did"],
}
KEY_CLOSE = ["{W} escaped by {m}", "{W} hung on by {m}", "It took everything {W} had to win by {m}", "Only {m} separated them at the end, and {W} were on the right side of it",
             "{W} squeezed out a {m2} win"]
KEY_MID = ["{W} got past {L} by {m}", "{W} came away with a {m2} win", "{W} took this one by {m}", "In the end {W} had {m} to spare", "{W} handled {L} by {m}"]
KEY_BIG = ["{W} ran away with it, {m} the final margin", "This was no contest: {W} by {m}", "{W} routed {L} by {m}", "{W} buried {L}, winning by {m}", "It got out of hand, and {W} won by {m}"]
KEY_REST = {
    "shooting": ["{L} actually shot it better, which makes the loss sting more", "Shooting wasn't the problem for {L}, who had the better percentages"],
    "turnovers": ["{L} took better care of the ball, for all the good it did them", "It wasn't sloppiness from {L}, who had the cleaner game with the ball"],
    "rebounding": ["{L} did their work on the offensive glass, but it only kept them within reach", "The offensive boards went to {L}, and that softened the damage"],
    "free throws": ["{L} got more out of the foul line, and it still wasn't enough", "The free throws favored {L}, which kept the margin from growing"],
}
KEY_BACK = ["They had to climb out of a {n}-point hole to do it", "And they did it after trailing by as many as {n}", "That's all the more impressive given they were down {n} at one point"]
KEY_BLEW = ["{L} will regret this one, having led by as many as {n}", "It got away from {L}, who had been up {n}", "{L} let a {n}-point lead slip"]


def key_story(R, names, score, flow, v):
    a, h = list(R)
    if score[0] == score[1]:
        return None
    w, l = (a, h) if score[0] > score[1] else (h, a)
    W, L = R[w], R[l]
    margin = abs(score[0] - score[1])
    lg = W["lg"]
    rw, rl = W["r"], L["r"]
    fw, fl = factors(rw, lg), factors(rl, lg)
    diff = {k: fw[k] - fl[k] for k in fw}
    best = max(diff, key=diff.get)
    gap3 = int(3 * (rw["fg3m"] - rl["fg3m"]))
    cause = best
    if best == "shooting":
        cause = "threes" if gap3 >= 9 and gap3 >= 0.5 * diff["shooting"] else "paint" if rw["paint"] - rl["paint"] >= 14 else "shooting"
    elif best == "turnovers" and rl["tov"] <= rw["tov"] + 1:
        cause = "shooting" if diff["shooting"] > 0 else "turnovers"
    if diff[best] < 4:
        cause = "even"
    fill = {"W": W["name"], "L": L["name"], "cW": cap(W["name"]), "m": count(margin, "point"), "m2": f"{num(margin)}-point", "gap": gap3,
            "ptso": int(rw["pts_off_to"]), "ftm": int(rw["ftm"]), "oftm": int(rl["ftm"])}
    say = lambda opts, **kw: v.pick(opts).format(**fill, **kw)
    result = say(KEY_CLOSE if margin <= 5 else KEY_MID if margin < 15 else KEY_BIG)
    why = say(KEY_CAUSE[cause] if not (cause == "turnovers" and rw["pts_off_to"] <= rl["pts_off_to"]) else [KEY_CAUSE["turnovers"][2]])
    if cause == "free throws" and rw["ftm"] <= rl["ftm"]:
        why = say(["{W} did the little things better, and in a game this even that was enough"] if margin <= 8 else KEY_CAUSE["shooting"][:1] if diff["shooting"] > 0 else ["{W} did the little things better, and it added up"])
    out = [why, result] if v.chance(.5) else [result, why]
    swing = None
    if flow and flow.get("comeback", 0) >= 12:
        swing = (KEY_BLEW if v.chance(.5) else KEY_BACK, flow["comeback"])
    if swing:
        # "they" in KEY_BACK is the winner, so it has to follow the result
        i = out.index(result) + 1 if swing[0] is KEY_BACK else len(out)
        out.insert(i, say(swing[0], n=swing[1]))
    rest = sorted(((k, -x) for k, x in diff.items() if k != best and x < -4), key=lambda x: -x[1])
    if rest and len(out) < 4 and not (rest[0][0] == "shooting" and rl["efg"] <= rw["efg"]) and not (rest[0][0] == "turnovers" and rl["tov"] >= rw["tov"]) \
            and not (rest[0][0] == "free throws" and rl["ftm"] <= rw["ftm"]) and not (rest[0][0] == "rebounding" and rl["orb"] <= rw["orb"]):
        out.append(say(KEY_REST[rest[0][0]]))
    pr = lambda lab, f, k: pair(lab, f, [(t, R[t]["r"][k], R[t]["p"].get(k)) for t in (a, h)])
    order = {"threes": ["3PM", "3P%", "eFG%"], "paint": ["Paint pts", "eFG%"], "shooting": ["eFG%", "3P%"], "turnovers": ["TOV", "Pts off TO"], "rebounding": ["OREB%"], "free throws": ["FT made"], "even": ["eFG%", "TOV", "OREB%", "FT made"]}[cause]
    allp = {"3PM": pr("3PM", "int", "fg3m"), "3P%": pr("3P%", "pct1", "fg3_pct"), "eFG%": pr("eFG%", "pct1", "efg"), "Paint pts": pr("Paint pts", "int", "paint"),
            "TOV": pr("TOV%", "pct1", "tov_pct"), "Pts off TO": pr("Pts off TO", "int", "pts_off_to"), "OREB%": pr("OREB%", "pct1", "orb_pct"), "FT made": pr("FT made", "int", "ftm")}
    stats = dedupe([allp[k] for k in order] + [allp[{"shooting": "eFG%", "turnovers": "TOV", "rebounding": "OREB%", "free throws": "FT made"}[k]] for k, _ in rest[:1]]
                   + [allp["eFG%"], allp["TOV"], allp["OREB%"]], 4)
    return {"text": smooth(out), "stats": stats}


# --- offense and defense --------------------------------------------------------
O_VERDICT = [
    (90, "o_great", 1,
     ["{T} got just about anything they wanted on offense", "There was no slowing {T} down", "{Ts} offense was as good as it gets", "Stopping {T} proved close to impossible",
      "{T} scored about as easily as a team can"],
     ["the whole offense hummed", "it added up to a top-shelf scoring game", "good luck finding many empty possessions in there", "the points came from everywhere"]),
    (70, "o_good", 1,
     ["{T} had the offense working", "{T} found good shots all game", "The offense did its part for {T}", "{T} put together a sharp offensive game", "Points weren't hard to come by for {T}"],
     ["the offense as a whole ran well", "it made for an efficient day at the office", "they scored at a rate most teams would sign up for", "possession after possession ended in something useful"]),
    (40, "o_meh", 0,
     ["{T} were fine on offense, no more than that", "{Ts} offense came and went", "It was a middling offensive game from {T}", "{T} scored enough to stay out of trouble without ever really clicking"],
     ["the offense as a whole landed right around average", "the rest of the offense never quite took off", "it all came out to a pretty typical scoring game", "taken together it was a so-so offensive effort"]),
    (15, "o_bad", -1,
     ["{T} had to work for everything", "Scoring was a chore for {T}", "{Ts} offense never found a comfortable gear", "Good looks were hard to come by for {T}", "{T} labored on offense"],
     ["the offense sputtered", "points were hard to find", "too many trips came up empty", "the offense as a whole dragged"]),
    (0, "o_awful", -1,
     ["{T} couldn't score", "It was a miserable game for {Ts} offense", "Nothing worked for {T} with the ball", "{Ts} offense went missing"],
     ["the offense as a whole was a mess",  "it was one of the uglier scoring games you'll see", "the offense never got off the ground"]),
]


def _last(name):
    p = name.split()
    return " ".join(p[1:]) if len(p) > 1 else name


def offense(F, O, v):
    """F: this team, O: the opponent. Returns weave()'s {text, stats, keys}."""
    r, p, pre = F["r"], F["p"], F.get("pre") or {}
    P = lambda k: p.get(k) if p.get(k) is not None else 50
    S = lambda lab, k, f="pct1": stat(lab, r[k], f, p.get(k))
    op = P("ortg")
    won = F["won"]
    _, theme, pol, lead, follow = next(t for t in O_VERDICT if op >= t[0])
    ORTG = S("ORtg", "ortg", "num1")
    verdict = Beat(theme, 10, pol, lead, follow, [ORTG])
    b = []
    if _ok(pre.get("ortg")):
        d = r["ortg"] - pre["ortg"]
        usual = stat("Usual ORtg", pre["ortg"], "num1", pre.get("p_ortg"))
        if d >= 10 and op >= 40:
            b.append(Beat("above", 6.5, 1, ["Nobody saw this kind of scoring coming from {T}" if d >= 18 else "{T} haven't scored like this very often", "This was a step up from the usual for {T}"],
                          ["it was a clear step up from what they'd been doing", "they don't usually score this easily", "by their own standards it was a very good day"], [ORTG, usual], "norm"))
        elif d <= -10 and op <= 60:
            b.append(Beat("below", 6.5, -1, ["This wasn't the offense {T} usually bring", "{T} looked nothing like their usual selves with the ball"],
                          ["they're usually a good deal better than this", "it was well short of their normal standard", "this group normally scores with far less trouble"], [ORTG, usual], "norm"))
    star, sup = F.get("star"), F.get("support")
    if star:
        n, pts = star["name"], int(star["pts"])
        sl = _last(n)
        ss = [stat(f"{sl} PTS", pts, "int", star.get("p_pts")), stat(f"{sl} TS%", star["ts"], "pct1", star.get("p_ts"))]
        F2 = {"n": n, "pts": pts, "fga": int(star["fga"]), "ast": int(star["ast"])}
        x = lambda opts: [o.format(**F2, T="{T}", Ts="{Ts}", O="{O}") for o in opts]
        eff = star["ts"] if _ok(star["ts"]) else 0
        if sup:
            two = f"{sup['name']} chipped in {int(sup['pts'])}" if sup["pts"] < 20 else f"{sup['name']} matched that with {int(sup['pts'])}" if sup["pts"] == pts else f"{sup['name']} was right behind with {int(sup['pts'])}" if pts - sup["pts"] <= 6 else f"{sup['name']} added {int(sup['pts'])}"
            sst = [stat(f"{_last(sup['name'])} PTS", int(sup["pts"]), "int", sup.get("p_pts"))]
        if pts >= 40:
            b.append(Beat("star", 9.5, 1, x(["{n} took over for {T}, pouring in {pts}", "This was the {n} show: {pts} points, and {T} rode every one of them", "{n} went for {pts}, and {T} were happy to get out of the way"]),
                          x(["{n} was the engine with {pts}", "{n} carried the load, scoring {pts}", "{n} couldn't be kept off the scoreboard, finishing with {pts}"]), ss))
        elif pts >= 25 and eff >= .62:
            b.append(Beat("star", 8, 1, x(["{n} led the way for {T} with an efficient {pts}", "It started with {n}, who gave {T} {pts} points without forcing much"]),
                          x(["{n} did the heavy lifting with {pts} on just {fga} shots", "{n} was terrific, scoring {pts} without wasting many shots", "{n} made it look easy on the way to {pts}"] if pts > star["fga"] * 1.35 else ["{n} did the heavy lifting with {pts}", "{n} was terrific, scoring {pts}"]), ss))
        elif star["fga"] >= 18 and eff and eff < .48:
            b.append(Beat("volume", 8, -1, x(["{n} kept shooting for {T}, but {pts} points took {fga} shots", "{T} asked a lot of {n}, and {fga} shots brought back only {pts} points"]),
                          x(["{n} needed {fga} shots to get to {pts}", "{n} never got in rhythm, taking {fga} shots for {pts} points"]), ss, "star"))
        elif pts >= 28:
            b.append(Beat("scorer", 7, 1, x(["{n} gave {T} {pts}", "{T} ran it through {n}, who finished with {pts}"]), x(["{n} led the scoring with {pts}", "{n} put up {pts}"]), ss, "star"))
        elif pts >= 18:
            b.append(Beat("scorer", 4.5, 0, (), x(["{n} led them with {pts}", "{n} paced the group with {pts}", "no one scored more than {n}'s {pts}", "{n} was the top scorer with {pts}"]), ss, "star"))
        elif pts:
            b.append(Beat("noscorer", 5.5, 0, x(["Nobody carried the scoring for {T}, with {n}'s {pts} the team high"]), x(["{n}'s {pts} led the team, so nobody really carried them", "the scoring was spread thin, with {n} leading at {pts}"]), ss, "star"))
        if sup and pts >= 18:
            b.append(Beat("support", 4 + (1.5 if sup["pts"] >= 25 else 0), 0, (), [two], sst, after="star"))
    # threes against their norm
    if r["fg3a"] >= 20 and _ok(r["fg3_pct"]) and _ok(pre.get("fg3_pct")):
        d3 = r["fg3_pct"] - pre["fg3_pct"]
        st3 = [S("3P%", "fg3_pct"), stat("Usual 3P%", pre["fg3_pct"], "pct1", pre.get("p_fg3_pct"))]
        F3 = {"m": int(r["fg3m"]), "a": int(r["fg3a"])}
        x = lambda opts: [o.format(**F3, T="{T}", Ts="{Ts}", O="{O}") for o in opts]
        if d3 >= .08:
            b.append(Beat("hot3", 7.5, 1, x(["{T} couldn't miss from deep", "The threes were falling for {T}, {m} of them in all", "{T} caught fire from outside"]),
                          x(["the threes fell far more often than they normally do", "they were red hot from outside", "they hit {m} threes, a better clip than they're used to"]), st3, "three"))
        elif d3 <= -.08:
            b.append(Beat("cold3", 7.5, -1, x(["{T} went ice cold from three", "The outside shot deserted {T}", "{T} kept firing from deep and kept missing"]),
                          x(["the threes wouldn't fall, and some of that is just bad luck", "they went cold from outside, making only {m} of {a}", "the long ball let them down in a way it usually doesn't"]), st3, "three"))
    if P("paint") >= 85:
        b.append(Beat("paint", 6.5, 1, ["{T} lived in the paint", "{T} went at the rim and kept going", "Everything {T} did started inside"],
                      ["they got to the rim almost at will", "the paint was where most of it came from", "they punished {O} inside"], [S("Paint pts", "paint", "int")], "paint"))
    elif P("paint") <= 15 and r["fg3_rate"] < .5:
        b.append(Beat("no_rim", 6, -1, ["{T} never put any pressure on the rim", "{T} settled for jumpers most of the way"],
                      ["easy baskets at the rim never came", "they couldn't get inside", "there was next to nothing in the paint"], [S("Paint pts", "paint", "int")], "paint"))
    if P("ftr") >= 85:
        b.append(Beat("line", 6, 1, ["{T} got to the line again and again", "{T} attacked until the whistle blew, and it blew a lot"],
                      ["they earned plenty of trips to the line", "they kept drawing fouls", "a steady march to the foul line helped"], [S("FTA", "fta", "int"), S("FT rate", "ftr")], "ft"))
    elif P("ftr") <= 10:
        b.append(Beat("no_line", 4.8, -1, (), ["they hardly ever got to the line", "free throws were nowhere to be found"], [S("FTA", "fta", "int"), S("FT rate", "ftr")], "ft"))
    if r["fta"] >= 15 and _ok(r["ft_pct"]) and r["ft_pct"] < .68:
        miss = int(r["fta"] - r["ftm"])
        b.append(Beat("ft_miss", 6.2, -1, (), [f"they left {num(miss)} points at the foul line", f"{num(miss)} missed free throws didn't help", f"the foul line was unkind, with {num(miss)} free throws missed"], [S("FT%", "ft_pct")], "ftp"))
    if P("tov_pct") <= 15:
        off = int(O["r"]["pts_off_to"])
        b.append(Beat("tov", 8, -1, ["{T} couldn't hang on to the ball", "Turnovers got {T} in trouble", "{T} were their own worst enemy, giving the ball away far too often"],
                      ["they threw the ball away too often" + (f", and {{O}} turned it into {off} points" if off >= 18 else ""), "the giveaways piled up", "they kept handing possessions back"], [S("TOV%", "tov_pct"), stat("Pts off TO allowed", off, "int", p.get("o_pts_off_to"))]))
    elif P("tov_pct") >= 88:
        b.append(Beat("clean", 5.5, 1, ["{T} barely wasted a possession"], ["they almost never gave the ball away", "they took great care of the ball", "turnovers were a non-issue"], [S("TOV%", "tov_pct")], "tov"))
    if P("orb_pct") >= 88:
        b.append(Beat("boards", 6.5, 1, ["{T} kept their own misses alive", "{T} went to work on the offensive glass"],
                      ["when they missed, they often got it back", "second chances kept coming", "they hammered the offensive glass"], [S("OREB%", "orb_pct")]))
    elif P("orb_pct") <= 10:
        b.append(Beat("one_shot", 4.8, -1, (), ["second chances were rare", "it was one shot and done most trips"], [S("OREB%", "orb_pct")], "boards"))
    if P("ast_rate") >= 88 and r["ast"] >= 27:
        b.append(Beat("share", 6, 1, ["The ball never stopped moving for {T}", "{T} shared it beautifully"],
                      ["the ball kept finding the open shooter", "nearly every basket came off a pass", "they shared the ball as well as anyone"], [stat("Assists", int(r["ast"]), "int", p.get("ast")), S("Assisted FG", "ast_rate")]))
    elif P("ast_rate") <= 10:
        b.append(Beat("iso", 5, 0 if op >= 60 else -1, (), ["there was a lot of one-on-one in it", "the ball stuck, with few baskets coming off passes", "it was mostly players creating for themselves"], [S("Assisted FG", "ast_rate")], "share"))
    if P("fb") >= 90:
        b.append(Beat("run", 6, 1, ["{T} ran {O} off the floor in transition", "{T} got out and ran every chance they had"], ["they got plenty of easy ones on the break", "they kept beating {O} down the floor"], [S("Fast-break pts", "fb", "int")]))
    have3 = any(x.group in ("three", "paint") for x in b)
    if not have3:
        if P("efg") >= 72:
            b.append(Beat("shotmaking", 5.2, 1, ["{T} knocked down their shots"], ["the shots they took went in", "good shooting was at the heart of it", "they shot it well from the field"], [S("eFG%", "efg")]))
        elif P("efg") <= 28:
            b.append(Beat("misses", 5.2, -1, ["{T} missed a lot of shots they'd like back"], ["the shots just didn't fall", "poor shooting was the heart of the problem", "they couldn't find the range from the field"], [S("eFG%", "efg")]))
    if op >= 75 and not won:
        b.append(Beat("wasted", 7, -1, (), ["none of it was enough to win", "it went to waste because of what happened at the other end", "scoring wasn't why they lost"], [ORTG], "result"))
    elif op <= 25 and won:
        b.append(Beat("won_ugly", 7, 1, ["{T} won without much help from the offense"], ["they won anyway, which says plenty about the defense", "the defense made sure it didn't matter"], [ORTG], "result"))
    if len(b) < 3:
        b.append(bestworst([(p.get("efg"), "shooting the ball", S("eFG%", "efg")), (p.get("tov_pct"), "taking care of the ball", S("TOV%", "tov_pct")),
                            (p.get("orb_pct"), "on the offensive glass", S("OREB%", "orb_pct")), (p.get("ftr"), "getting to the line", S("FT rate", "ftr"))], v, b))
    core = [ORTG, S("eFG%", "efg"), S("3P%", "fg3_pct"), S("TOV%", "tov_pct"), S("OREB%", "orb_pct"), S("FT rate", "ftr")]
    return weave(v, verdict, b, fillers(F["name"], O["name"]), 4 if v.chance(.6) else 5, core)


D_VERDICT = [
    (90, "d_great", 1,
     ["{T} smothered {O}", "{Ts} defense was suffocating", "{T} shut {O} down", "{T} made scoring look impossible"],
     ["they simply shut the door", "it was a suffocating effort", "open looks were nearly impossible to find against them", "that's as stingy as a defense gets"]),
    (70, "d_good", 1,
     ["{T} defended well", "{T} made {O} work for their points", "{Ts} defense held up its end", "{T} got the stops they needed more often than not"],
     ["they got stops at a rate most coaches would take", "overall it was strong work at that end", "the defense as a whole was solid"]),
    (40, "d_meh", 0,
     ["{T} were neither good nor bad on defense", "{Ts} defense was passable", "It was a so-so defensive game from {T}", "{T} got some stops and gave some back"],
     ["the defense as a whole came out about average", "in total it was an ordinary defensive effort", "the rest of the defensive work was unremarkable"]),
    (15, "d_bad", -1,
     ["{T} had trouble getting stops", "{Ts} defense had holes in it", "{T} let {O} get comfortable", "Stops were hard to come by for {T}"],
     ["they couldn't string stops together", "the defense sprang too many leaks", "{O} got comfortable against them"]),
    (0, "d_awful", -1,
     ["{T} couldn't guard anyone", "{T} had no answer for {O}", "{Ts} defense fell apart", "{T} let {O} score practically at will"],
     ["they were torched", "the defense offered little resistance", "they never slowed {O} down"]),
]


def defense(F, O, v):
    r, p = F["r"], F["p"]
    P = lambda k: p.get(k) if p.get(k) is not None else 50
    S = lambda lab, k, f="pct1": stat(lab, r[k], f, p.get(k))
    dp, won = P("drtg"), F["won"]
    _, theme, pol, lead, follow = next(t for t in D_VERDICT if dp >= t[0])
    DRTG = S("DRtg", "drtg", "num1")
    verdict = Beat(theme, 10, pol, lead, follow, [DRTG])
    b = []
    rk = O.get("pre_rank")
    if rk:
        rs = [stat("Opp. usual ORtg", (O.get("pre") or {}).get("ortg"), "num1", (O.get("pre") or {}).get("p_ortg"))]
        if rk <= 8 and dp >= 65:
            b.append(Beat("tough", 7.5, 1, ["{T} took on one of the league's best offenses and won the matchup", "{T} put the clamps on an offense that had been scoring on everyone"],
                          ["that's no small thing against an offense this good", "{O} usually score on everybody, which makes it more impressive"], rs, "opp"))
        elif rk <= 6 and dp <= 35:
            b.append(Beat("excuse", 6, 0, (), ["in fairness, {O} do this to a lot of teams", "to be fair, this is one of the league's best offenses"], rs, "opp"))
        elif rk >= 23 and dp <= 35:
            b.append(Beat("noexcuse", 7.5, -1, ["{T} let a struggling offense get well", "{T} made one of the league's weaker offenses look good"],
                          ["it's harder to excuse against an offense that had been struggling", "{O} don't usually score like that"], rs, "opp"))
        elif rk >= 25 and dp >= 70:
            b.append(Beat("easy", 4.8, 0, (), ["{O} haven't scored well on many teams, so temper the praise a little", "the opponent helped, since {O} have had trouble scoring all season"], rs, "opp"))
    ost = O.get("star")
    if ost:
        sl, pts = _last(ost["name"]), int(ost["pts"])
        ss = [stat(f"{sl} PTS", pts, "int", 100 - ost["p_pts"] if ost.get("p_pts") is not None else None)]
        if pts >= 32:
            b.append(Beat("star_d", 7.8, -1, [f"{{T}} never solved {ost['name']}, who went for {pts}", f"{{T}} let {ost['name']} get loose for {pts}"],
                          [f"{ost['name']} was too much to handle, scoring {pts}", f"they had no answer for {ost['name']}, who scored {pts}"], ss, "ostar"))
        elif ost["fga"] >= 16 and _ok(ost["ts"]) and ost["ts"] < .46:
            b.append(Beat("star_stop", 7, 1, [f"{{T}} made life hard on {ost['name']}"], [f"{ost['name']} needed {int(ost['fga'])} shots to score {pts}", f"they made {ost['name']} work for every one of those {pts} points"], ss + [stat(f"{sl} TS%", ost["ts"], "pct1", 100 - ost["p_ts"] if ost.get("p_ts") is not None else None)], "ostar"))
    o3 = r["o_fg3_pct"]
    if r["o_fg3a"] >= 20 and _ok(o3):
        m3 = int(r["o_fg3m"])
        st3 = [S("Opp. 3P%", "o_fg3_pct")]
        if o3 >= .45:
            b.append(Beat("open3", 7.2, -1, ["{T} got buried from three", f"{{T}} watched {m3} threes go in over them"],
                          ["the threes kept going in over them, though some of that is out of a defense's hands", f"they gave up {m3} threes", "{O} got hot from outside"], st3, "o3"))
        elif o3 <= .27:
            b.append(Beat("cold3d", 6.4, 1, ["{T} gave {O} nothing from deep"], ["{O} missed badly from outside, which was part defense and part luck", "it helped that {O} couldn't buy a three", "the outside shots never fell for {O}"], st3, "o3"))
    if P("o_paint") <= 12:
        b.append(Beat("soft_paint", 7, -1, ["{T} left the paint wide open", "{T} let {O} walk into the lane"], ["the rim was unprotected", "{O} got whatever they wanted inside", "they couldn't keep {O} out of the paint"], [S("Paint pts allowed", "o_paint", "int")], "paint"))
    elif P("o_paint") >= 88:
        b.append(Beat("rim", 6.6, 1, ["{T} walled off the rim", "Nothing came easy inside against {T}"], ["they kept {O} out of the paint", "the rim was off limits", "very little got through to the basket"], [S("Paint pts allowed", "o_paint", "int"), stat("Blocks", int(r["blk"]), "int", p.get("blk"))], "paint"))
    if P("o_tov_pct") >= 85:
        off = int(r["pts_off_to"])
        b.append(Beat("havoc", 8, 1, ["{T} turned {O} over and turned the mistakes into points" if off >= 18 else "{T} made {O} cough it up all game", "{Ts} hands were everywhere", "{T} caused chaos"],
                      [f"they forced {int(r['o_tov'])} turnovers" + (f" and scored {off} points off them" if off >= 18 else ""), "they were a menace to anyone with the ball", "they kept taking the ball away"], [S("TOV% forced", "o_tov_pct"), S("Steals", "stl", "int")]))
    elif P("o_tov_pct") <= 12:
        b.append(Beat("passive", 5, -1, (), ["they hardly bothered the ball", "{O} rarely had to worry about turning it over", "there was almost no pressure on the ball"], [S("TOV% forced", "o_tov_pct")], "havoc"))
    if P("drb_pct") <= 12:
        n = int(r["o_orb"])
        b.append(Beat("glass", 7, -1, ["{T} got stops and then gave them back on the glass" if dp >= 30 else "{T} got pushed around on the glass", "{T} couldn't finish possessions"],
                      [f"they let {{O}} grab {n} offensive rebounds", "too many good possessions ended with {O} getting it back", "the defensive glass was a problem"], [S("DREB%", "drb_pct")]))
    elif P("drb_pct") >= 88:
        b.append(Beat("finish", 5.2, 1, (), ["they cleaned the glass and moved on", "{O} got almost no second chances", "one shot was all {O} usually got"], [S("DREB%", "drb_pct")], "glass"))
    if P("o_ftr") <= 12:
        b.append(Beat("fouls", 6.2, -1, ["{T} couldn't stop fouling"], ["they kept bailing {O} out with fouls", f"all the fouling sent {{O}} to the line {int(r['o_fta'])} times", "they put {O} on the line far too often"], [S("Opp. FT rate", "o_ftr")]))
    elif P("o_ftr") >= 90:
        b.append(Beat("no_foul", 4.9, 1, (), ["they did it without fouling" if dp >= 60 else "at least they kept their hands to themselves", "{O} rarely got to the line"], [S("Opp. FT rate", "o_ftr")], "fouls"))
    if P("o_fb") <= 10:
        b.append(Beat("transition", 6.2, -1, ["{T} didn't get back"], ["they were slow getting back, and {O} ran on them", "transition defense let them down"], [S("Fast-break pts allowed", "o_fb", "int")]))
    if not any(x.group in ("o3", "paint") for x in b):
        if P("o_efg") >= 72:
            b.append(Beat("contest", 5.2, 1, ["{T} contested shots well"], ["{O} shot poorly against them", "good looks were scarce for {O}"], [S("Opp. eFG%", "o_efg")]))
        elif P("o_efg") <= 28:
            b.append(Beat("clean_looks", 5.2, -1, ["{T} gave up too many good looks"], ["{O} shot it well over them", "the shots {O} got were too comfortable"], [S("Opp. eFG%", "o_efg")]))
    if dp >= 75 and not won:
        b.append(Beat("d_wasted", 7, -1, (), ["the offense let that effort go to waste", "they deserved more help from the other end"], [DRTG], "result"))
    if len(b) < 2:
        b.append(bestworst([(p.get("o_efg"), "contesting shots", S("Opp. eFG%", "o_efg")), (p.get("o_tov_pct"), "forcing turnovers", S("TOV% forced", "o_tov_pct")),
                            (p.get("drb_pct"), "on the defensive glass", S("DREB%", "drb_pct")), (p.get("o_ftr"), "avoiding fouls", S("Opp. FT rate", "o_ftr"))], v, b))
    core = [DRTG, S("Opp. eFG%", "o_efg"), S("TOV% forced", "o_tov_pct"), S("DREB%", "drb_pct"), S("Opp. FT rate", "o_ftr"), S("Paint pts allowed", "o_paint", "int")]
    return weave(v, verdict, b, fillers(F["name"], O["name"]), 4 if v.chance(.5) else 3, core)


QUOTES = {
    "o_great": ['You could have run anything for them and it would have worked.',
        'Good luck drawing up a defense for that.',
        "When the ball moves like that and the shots fall, there's no scheme that stops you.",
                "That's as good as an offense looks in this league. Every possession had a purpose.",
                "They got whatever they wanted, wherever they wanted it."],
    "o_good": ["They took what was there and didn't force the rest.",
        'Sound offense. You can win a lot of games playing that way.',
        "Good shots, good spacing, good decisions. That's a winning formula.",
               "Nothing flashy, just efficient basketball possession after possession."],
    "o_meh": ["Fine isn't a compliment in this league. There's another gear in there.",
        'They hung around on that end without ever taking over.',
        "Some good stretches, some empty ones. They'll want more consistency.",
              "An average night. Not enough to worry about, not enough to brag about."],
    "o_bad": ['You can guard anyone in this league when the ball sticks like that.',
        "Hard work for every point. That's no way to live.",
        "Every basket was a grind. They never found a rhythm.",
              "Too many possessions ended with a tough shot late in the clock."],
    "o_awful": ['Some games the rim has a lid on it. This was one of them.',
        "There's no scheme fix for missing that much.",
        "Nothing went in and nothing came easy. You flush that one and move on.",
                "When you can't score, everything else gets harder. That was a long night."],
    "star": ["Get your star going downhill and everyone else's job gets easier.",
        'Great players bail out a lot of ordinary possessions.',
        "When your best player is that efficient, you just keep feeding the hot hand.",
             "That's what stars do. They make the game look simple."],
    "volume": ["Getting shots up isn't the same as getting good shots. The offense needed more balance.",
               "The shots kept going up, but the offense got predictable. The ball has to move."],
    "hot3": ['You can guard it perfectly and still lose to that kind of shooting.',
        "This is a make-or-miss league, and they made them.",
             "When the threes are falling like that, the math is on your side."],
    "cold3": ["Same shots tomorrow, probably a different result. That's threes for you.",
        "Live by the three, die by the three. Tonight they died by it.",
              "Good looks that didn't go down. You can live with that, but it costs you games."],
    "paint": ["They attacked the basket all night. That's where easy points come from.",
              "Paint touches win. They broke the defense down and finished at the rim."],
    "no_rim": ["Settling for jumpers makes for a long night. They have to get downhill.",
               "No pressure on the rim, no easy points. Everything was contested."],
    "line": ["Getting to the line stops the clock and gets the other team in foul trouble. Smart basketball.",
             "Aggression gets rewarded. They attacked and lived at the stripe."],
    "ft_miss": ["Free throws are free for a reason. You can't leave those points on the floor.",
                "The free throws will haunt them on the film."],
    "tov": ["You can't score if you don't get a shot up.",
        'They spent the whole game running back on defense.',
        "You can't give a good team extra possessions. The turnovers were the story.",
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
    "d_great": ["Five players on a string. That's what it looks like when a defense trusts itself.",
        'They made every catch uncomfortable.',
        "That's championship-level defense. Every shot was contested.",
                "They took away the first option, then the second. Nothing came easy."],
    "d_good": ['Not perfect, but they made the other team earn it.',
        "Get stops like that and the offense doesn't have to be special.",
        "Solid on the ball, good rotations, and they finished possessions.",
               "A good defensive night. They made them work for everything."],
    "d_meh": ['They got stops in bunches and gave them back in bunches.',
        "That's a C-plus on defense. It's enough some games.",
        "Some good possessions, some breakdowns. They'll be watching film on the rotations.",
              "Not bad, not great. They have more in them on that end."],
    "d_bad": ["You can't trade baskets all game and expect to like the ending.",
        'The first line of defense kept getting beaten, and nobody cleaned it up.',
        "Too many breakdowns. Somebody was always a step late.",
              "They couldn't string stops together, and that's the whole game."],
    "d_awful": ['You could see the confidence building on the other side with every make.',
        'That tape is going to be a long watch.',
        "They got torched. Whatever the game plan was, it didn't survive the first quarter.",
                "No resistance at all. That's an effort and communication problem."],
    "open3": ["You can't give a shooting team that many clean looks.",
              "Closeouts were late all night. In this league, that's three points."],
    "cold3d": ["They contested well, and the shots didn't fall. You'll take it.",
               "Some of it was the defense, some of it was luck. They'll take both."],
    "soft_paint": ["If you give up the paint, the rest of the scheme doesn't matter.",
        "Nobody protected the rim. You can't let teams walk into layups.",
                   "No resistance inside. The help defense never came."],
    "rim": ['Nobody wanted to go in there after a while.',
        "They shut down the paint. Everything had to be a jumper over a hand.",
            "Rim protection changes everything. Drivers saw bodies all night."],
    "havoc": ['Pressure like that speeds everybody up. Mistakes follow.',
        "Active hands, live-ball turnovers, easy points. That's how a defense changes a game.",
              "They turned defense into offense. That's the blueprint."],
    "glass": ["You can't play good defense for 22 seconds and then give up the offensive rebound.",
              "Finishing the possession is part of defense. They didn't do it."],
    "finish": ["Get the stop, get the rebound, go. They finished possessions.",
               "One shot and done. That's how you defend."],
    "fouls": ['Hands down, feet moving. They did it the other way around.',
        "You can't foul that much. You're giving away free points and stopping your own transition.",
              "Too many bailouts. Defend without fouling."],
    "star_d": ["When a star gets going like that, you have to send help earlier and make someone else beat you.",
               "You can't let one guy beat you. They needed a second body over there every time."],
    "transition": ["Transition defense is effort. They didn't get back.",
                   "They lost the race back down the floor too many times."],
}
# write-up themes without quotes of their own borrow a close one
ALIAS = {"above": "o_good", "scorer": "star", "one_shot": "o_bad", "no_line": "no_rim", "shotmaking": "o_good", "misses": "o_bad", "wasted": "d_bad", "won_ugly": "o_bad",
         "tough": "d_great", "noexcuse": "d_bad", "star_stop": "d_good", "passive": "d_meh", "contest": "d_good", "clean_looks": "open3", "d_wasted": "d_good"}


def quote(keys, seed, used=()):
    """A line for the strongest theme in the write-up that hasn't been quoted yet."""
    for k in keys:
        opts = [q for q in QUOTES.get(k) or QUOTES.get(ALIAS.get(k)) or [] if q not in used]
        if opts:
            return opts[zlib.crc32(seed.encode()) % len(opts)]
    return None
