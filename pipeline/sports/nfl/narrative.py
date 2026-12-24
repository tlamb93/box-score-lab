"""Football game write-ups (NFL and college): what decided the game, how each
offense attacked and what each defense took away. The paragraphs carry the
story; the numbers behind them come back as `stats` for the shaded chips.
See prose.py for how a paragraph is put together."""
import math
import zlib

from prose import Beat, Voice, bestworst, count, names as fillers, num, pair, smooth, stat, tagged, weave  # noqa: F401


def an(word):
    """'a' or 'an' before a word."""
    return "an" if str(word)[:1].upper() in "AEIOU" else "a"


def ordinal(n):
    n = int(round(getattr(n, "shown", n)))
    return f"{n}{'th' if 11 <= n % 100 <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def pct(v):
    return f"{round(v * 100)}%"


def epa(v):
    return f"{'+' if v >= 0 else '−'}{abs(v):.2f}"


def fieldpos(v):
    """v = yards from own goal line."""
    v = round(v)
    return "the 50" if v == 50 else f"their own {v}" if v < 50 else f"the opponent's {100 - v}"


def ok(v):
    return v is not None and not (isinstance(v, float) and math.isnan(v))


def poss(name):
    return name + ("'" if name.endswith("s") else "'s")


def tier(p):
    if p is None:
        return None
    return ("elite" if p >= 90 else "strong" if p >= 70 else "solid" if p >= 50 else
            "below average" if p >= 30 else "poor" if p >= 10 else "one of the worst of the season")


def _n(x):
    return int(round(x)) if ok(x) else 0


def _plural(n, one, many=None):
    return f"{n} {one if n == 1 else (many or one + 's')}"


def _num_word(n):
    return ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"][n] if 0 <= n <= 10 else str(n)


# --- the deciding factor ---------------------------------------------------------
KEY_CLOSE = ["{W} survived by {m}", "{W} hung on, winning by {m}", "{W} edged {L} by {m}", "Only {m} separated them, and {W} had the better of it"]
KEY_MID = ["{W} won by {m}", "{W} took it by {m}", "{W} beat {L} by {m}", "{W} got the job done, winning by {m}"]
KEY_BIG = ["{W} rolled to a {m2} win", "{W} blew it open and won by {m}", "It wasn't close, with {W} winning by {m}", "{W} took {L} apart, {m} the final margin"]


def key_story(F, teams, score, v):
    """How the game was decided. F: team -> facts."""
    a, h = teams
    if score[0] == score[1]:
        return None
    w, l = (a, h) if score[0] > score[1] else (h, a)
    W, L = F[w], F[l]
    ew, el = W["off"]["epa_play"], L["off"]["epa_play"]
    if not (ok(ew) and ok(el)):
        return None
    margin = abs(score[0] - score[1])
    to_w, to_l = _n(W["tg"]["to"]), _n(L["tg"]["to"])
    rz = lambda f: (_n(f["off"]["rz_td"] * f["off"]["rz_n"]) if ok(f["off"]["rz_td"]) else 0, _n(f["off"]["rz_n"]))
    (tw, nw), (tl, nl) = rz(W), rz(L)
    big = lambda f: _n(f["off"]["explosive"] * f["off"]["plays"]) if ok(f["off"]["explosive"]) else 0
    fill = {"W": W["name"], "L": L["name"], "cW": cap(W["name"]), "cL": cap(L["name"]), "m": count(margin, "point"), "m2": f"{num(margin)}-point"}
    say = lambda opts, **kw: v.pick(opts).format(**fill, **kw)
    result = say(KEY_CLOSE if margin <= 4 else KEY_MID if margin < 17 else KEY_BIG)
    P = lambda lab, f, get, p=lambda x: None: pair(lab, f, [(t, get(F[t]), p(F[t])) for t in (a, h)])
    offp = lambda k: lambda x: x["off_p"].get(k)
    S = {"epa": P("EPA/play", "epa", lambda x: x["off"]["epa_play"], offp("epa_play")),
         "to": P("Giveaways", "int", lambda x: _n(x["tg"]["to"]), lambda x: x["tp"].get("to")),
         "rz": P("Red-zone TDs", "text", lambda x: "{}/{}".format(*rz(x)), lambda x: x["off_p"].get("rz_td") if rz(x)[1] else None),
         "big": P("Explosive plays", "pct", lambda x: x["off"]["explosive"], offp("explosive")), "sr": P("Success rate", "pct", lambda x: x["off"]["success"], offp("success")),
         "fp": P("Avg. start", "fieldpos", lambda x: x["tg"].get("start_fp"), lambda x: x["tp"].get("start_fp"))}
    out, keys = [], []
    if el > ew + .03:
        out.append(say(["{L} moved the ball better and lost anyway", "On a play-by-play basis {L} were the better offense, and it didn't matter", "{W} won a game that {L} will feel they gave away" if to_l > to_w else "{W} won without being the better offense",
                        "The better offense lost this one"]))
        why = []
        if to_l > to_w:
            why.append(f"they gave the ball away {num(to_l)} time{'s' if to_l != 1 else ''}" + (" and never got it back" if to_w == 0 else f" to {num(to_w)} for {W['name']}"))
            keys.append("to")
        if nl >= 2 and tl / nl < (tw / nw if nw else 1) - .2:
            why.append("they couldn't finish drives in the red zone")
            keys.append("rz")
        if ok(W["tg"].get("start_fp")) and ok(L["tg"].get("start_fp")) and W["tg"]["start_fp"] - L["tg"]["start_fp"] >= 8:
            why.append("they kept starting with a longer field")
            keys.append("fp")
        if _n(L["tg"].get("fg_miss")):
            why.append(f"they missed {count(_n(L['tg']['fg_miss']), 'field goal')}")
        if why:
            lead = v.pick(["The reasons aren't hard to find", "Here's how that happens", "The explanation is simple enough"]) if len(why) > 1 else None
            txt = _join(why[:3]).replace("they ", L["name"] + " ", 1)
            out.append(f"{lead}: {txt}" if lead else txt)
        else:
            out.append(say(["That doesn't happen often to the team that moves the ball better", "There's no neat explanation for it, just a handful of plays that went the other way"]))
        out.append(result) if v.chance(.5) else out.insert(0, result)
    elif ew - el >= .25 and margin >= 14:
        out = [result, say(["Snap for snap, it was about as lopsided as games get", "{W} were better at nearly everything, and the score reflects it", "The gap between the two offenses was as wide as the scoreboard suggests"])]
        keys = ["sr", "big"]
        if to_w < to_l:
            out.append(say(["The turnovers only made it worse for {L}"]))
            keys.insert(0, "to")
    elif ew - el >= .12:
        out = [say(["{W} were simply the better team down after down", "{W} got more out of nearly every snap", "Play in and play out, {W} had the edge", "{W} moved the ball and {L} mostly didn't" if el < -.02 else "{W} had the better offense and leaned on it"]), result]
        if v.chance(.4):
            out.reverse()
        if to_w < to_l:
            out.append(say(["Winning the turnover battle didn't hurt either", "{L} made it harder on themselves with {n} giveaways"] if to_l > 1 else ["Winning the turnover battle didn't hurt either"], n=num(to_l)))
            keys.append("to")
        keys += ["sr", "big"]
    else:
        bits = []
        if to_w < to_l:
            bits.append((["Turnovers swung it. {cL} gave the ball away {n} to {n2} for {W}", "The difference was the ball itself: {L} lost it {n}, {W} {n2}"], {"n": _times(to_l), "n2": _times(to_w)}, "to"))
        if nw and nl and tw / nw - tl / nl >= .25:
            bits.append((["{W} turned their red-zone trips into touchdowns and {L} didn't", "It was won inside the 20, where {W} finished and {L} stalled"], {}, "rz"))
        if big(W) - big(L) >= 3:
            bits.append((["{W} hit more of the big plays", "The chunk plays belonged to {W}"], {}, "big"))
        even = say(["{W} had a slight edge down after down", "The gap between these two was a small one"] if ew - el >= .06 else ["These offenses played each other about even", "There wasn't much between these two", "Down for down, you couldn't separate them"])
        if bits:
            opts, kw, k = bits[0]
            keys = [b[2] for b in bits]
            out = [even, say(opts, **kw), result] if v.chance(.5) else [result, even, say(opts, **kw)]
            if len(bits) > 1:
                o2, kw2, _ = bits[1]
                out.append(say(o2[:1] if bits[1][2] == "rz" else o2, **kw2))
        else:
            out = [result, say(["{W} made the handful of plays that mattered", "There's no single stat that explains it, just a few plays that went {Ws} way", "A couple of plays the other way and it's a different story"], Ws=poss(W["name"]))]
            out = [even] + out if margin <= 10 and v.chance(.6) else out
    stats = tagged([S["epa"]] + [S[k] for k in keys] + [S["to"], S["sr"], S["rz"]])
    return {"text": smooth(out), "stats": stats}


def _times(n):
    return "never" if n == 0 else "once" if n == 1 else "twice" if n == 2 else f"{num(n)} times"


# --- offense ----------------------------------------------------------------------
OFF_LAB = {"epa_play": ("EPA/play", "epa"), "epa_db": ("EPA/dropback", "epa"), "epa_rush": ("EPA/rush", "epa"), "success": ("Success rate", "pct"), "explosive": ("Explosive plays", "pct"),
           "sack_rate": ("Sack rate", "pct1"), "give_rate": ("Turnover rate", "pct1"), "third_sr": ("3rd-down success", "pct"), "rz_td": ("Red-zone TD%", "pct"), "ppd": ("Pts/drive", "num1"),
           "proe": ("Pass rate over exp.", "signedpct1")}
O_TIER = [
    (85, "unstoppable", 1, ["{T} moved the ball at will", "There was no stopping {T}", "{Ts} offense was close to unstoppable", "{T} had an answer for everything on offense", "{Ts} offense put on a clinic"],
     ["the offense as a whole was close to unstoppable", "{O} never figured out how to slow them down", "it all added up to one of the better offensive days you'll see"]),
    (62, "did_job", 1, ["{T} had a good day on offense", "{Ts} offense did its job", "{T} kept the chains moving", "The offense pulled its weight for {T}", "{T} moved it well"],
     ["the offense as a whole had a good day", "it added up to a productive game", "the offense did its part"]),
    (38, "uneven", 0, ["{Ts} offense ran hot and cold", "It was an uneven game for {Ts} offense", "{T} moved it in stretches and stalled in others", "{T} were up and down on offense", "{Ts} offense was a mixed bag"],
     ["the offense as a whole was up and down", "the rest of it was a mixed bag", "in the end the offense was only so-so"]),
    (15, "no_rhythm", -1, ["{T} never found a rhythm on offense", "Yards came hard for {T}", "{Ts} offense spent most of the game stuck", "{T} had trouble getting anything going"],
     ["the offense as a whole couldn't get going", "drives kept stalling", "they never found a rhythm"]),
    (0, "no_rhythm", -1, ["{T} couldn't move the ball", "{Ts} offense went nowhere", "It was a long, frustrating game for {Ts} offense", "{T} had nothing going on offense"],
     ["the offense as a whole went nowhere", "it was a miserable day for the offense"]),
]


def _short(name):
    p = str(name).split()
    return " ".join(p[1:]) if len(p) > 1 else name


def offense_paragraph(f, o, v):
    """f: facts for this team; o: facts for the opponent."""
    off, P = f["off"], f["off_p"]
    e = off["epa_play"]
    if not ok(e):
        return None
    p = lambda k: P.get(k) if ok(P.get(k)) else 50
    def S(k):
        return stat(*((OFF_LAB[k][0], off.get(k), OFF_LAB[k][1])), P.get(k) if k != "proe" else None)
    pe = p("epa_play")
    pre_self, pre_opp = f["pre_off"], o["pre_def"]
    pts, drives = f["pts"], _n(f["tg"].get("drives_off")) or _n(off.get("drives"))
    won = f["pts"] > o["pts"]
    _, key, pol, lead, follow = next(t for t in O_TIER if pe >= t[0])
    verdict = Beat(key, 10, pol, lead, follow, [S("epa_play")])
    b = []
    # context: the defense they faced, or their own norm
    if pre_opp and pe >= 65 and pre_opp["epa_play"] < -.03:
        b.append(Beat("vs_good", 7, 1, ["{T} did what few teams have managed against {O}"], ["{O} had been one of the tougher defenses to move the ball on" if pre_opp["epa_play"] < -.08 else "{O} had been playing good defense until this one", "that's against a defense that doesn't give up much"],
                      [stat("Opp. usual allowed", pre_opp["epa_play"], "epa", pre_opp.get("p"))], "ctx"))
    elif pre_opp and pe <= 35 and pre_opp["epa_play"] > .05:
        b.append(Beat("vs_bad", 7, -1, ["{T} couldn't take advantage of a defense most teams have moved the ball on"], ["{O} had been generous to just about everyone else, so this one is on the offense", "it's hard to excuse against a defense that had been giving up yards to everybody"],
                      [stat("Opp. usual allowed", pre_opp["epa_play"], "epa", pre_opp.get("p"))], "ctx"))
    elif pre_opp and pe <= 35 and pre_opp["epa_play"] < -.05:
        b.append(Beat("vs_wall", 5.5, 0, (), ["in fairness, {O} have done that to plenty of offenses", "to be fair, this is one of the harder defenses to solve"], [stat("Opp. usual allowed", pre_opp["epa_play"], "epa", pre_opp.get("p"))], "ctx"))
    elif pre_self:
        d = e - pre_self["epa_play"]
        if d >= .15 and pe >= 45:
            b.append(Beat("above", 6.2, 1, ["{T} haven't looked like this on offense very often"], ["it was a real step up from what they'd shown so far", "they hadn't been nearly this sharp coming in"], [S("epa_play"), stat("Usual EPA/play", pre_self["epa_play"], "epa", pre_self.get("p"))], "ctx"))
        elif d <= -.15 and pe <= 60:
            b.append(Beat("below", 6.2, -1, ["{T} didn't look like themselves on offense"], ["they're normally a good deal better than this", "it was well short of what they usually do"], [S("epa_play"), stat("Usual EPA/play", pre_self["epa_play"], "epa", pre_self.get("p"))], "ctx"))
    # pass and run
    db, ru, proe = off["epa_db"], off["epa_rush"], off["proe"]
    n_db, n_ru = _n(off["plays"] * off["pass_share"]), _n(off["plays"] * (1 - off["pass_share"]))
    pr = [S("epa_db"), S("epa_rush")]
    if ok(db) and ok(ru) and n_ru >= 8 and n_db >= 10:
        if db - ru >= .25 and ok(proe) and proe <= -4:
            b.append(Beat("kept_running", 8, -1, ["{T} kept handing it off on a day when the passing game was working"], ["the frustrating part is that they kept running when the passing game was working", "they stuck with the run even though throwing it was the better idea"], pr + [S("proe")], "mix"))
        elif ru - db >= .25 and ok(proe) and proe >= 4:
            b.append(Beat("kept_throwing", 8, -1, ["{T} kept throwing when the run was there"], ["they kept dropping back even though the run game was the better bet", "the ground game was working, and they went away from it"], [pr[1], pr[0], S("proe")], "mix"))
        elif db >= .15 and ru >= .05:
            b.append(Beat("both_ways", 7.5, 1, ["{T} did damage on the ground and through the air", "{T} could run it or throw it and it didn't seem to matter"], ["the run and the pass both worked", "they could hurt {O} either way"], pr, "mix"))
        elif db <= -.15 and ru <= -.1:
            b.append(Beat("no_rhythm", 7.5, -1, ["{T} couldn't run it and couldn't throw it"], ["neither the run nor the pass gave them anything", "the run went nowhere and the pass was worse" if db < ru else "the pass went nowhere and the run was worse"], pr, "mix"))
        elif db - ru >= .15:
            b.append(Beat("pass_carried", 6, 1 if db > .05 else 0, ["{T} went as far as the passing game took them", "Whatever {T} got, they got through the air"], ["most of it came through the air", "the passing game did the heavy lifting", "they needed the pass, because the run didn't give them much" if ru < -.05 else "the pass was the better half of it"], pr, "mix"))
        elif ru - db >= .15:
            b.append(Beat("ground_tone", 6, 1 if ru > 0 else 0, ["{T} did their best work on the ground", "The run game led the way for {T}"], ["the ground game carried more of the load", "running it worked better than throwing it"], [pr[1], pr[0]], "mix"))
    qb = f.get("qb")
    if qb and qb["att"] >= 12:
        q, n = qb["epa_play"], qb["name"]
        line = [stat(f"{_short(n)} EPA/play", q, "epa", qb.get("p_epa")), stat(f"{_short(n)} CPOE", qb.get("cpoe"), "signedpct1", qb.get("p_cpoe"))]
        yds, td, it = qb["yds"], qb["td"], qb["int"]
        haul = f"{yds} yards" + (f" and {count(td, 'touchdown')}" if td else "")
        if q >= .35:
            b.append(Beat("qb_hot", 8.5, 1, [f"{n} was in total command for {{T}}", f"{{T}} put it in {poss(n)} hands and got {haul} back", f"{n} picked {{O}} apart for {{T}}"], [f"{n} was terrific, throwing for {haul}", f"{n} barely put a foot wrong", f"{n} picked them apart for {haul}"], line, "qb"))
        elif q >= .12:
            b.append(Beat("qb_good", 6, 1, [f"{n} gave {{T}} a steady hand", f"{n} threw for {haul} and kept {{T}} moving"], [f"{n} was sharp, with {haul}", f"{n} made good decisions most of the way", f"{n} ran the show well, throwing for {haul}"], line, "qb"))
        elif qb["sacks"] >= 4:
            b.append(Beat("sacks", 7.8, -1, [f"{n} spent the game running for cover behind {{Ts}} line", f"{{T}} couldn't protect {n}"], [f"{n} was sacked {_times(qb['sacks'])}, and the offense never recovered" if pe < 38 else f"{n} was sacked {_times(qb['sacks'])}", f"{n} never had a clean pocket for long"], line + [S("sack_rate")], "qb"))
        elif q <= -.12:
            b.append(Beat("qb_bad", 7, -1, [f"{n} had a rough one for {{T}}"], [f"{n} struggled" + (f", throwing {count(it, 'interception')}" if it else ""), f"{n} couldn't get going" + (f" and was picked off {_times(it)}" if it else "")], line, "qb"))
        elif it >= 2:
            b.append(Beat("qb_bad", 6.5, -1, (), [f"{n} threw {count(it, 'interception')}"], line, "qb"))
        elif yds >= 280:
            b.append(Beat("qb_vol", 5, 0, (), [f"{n} threw for {yds} yards, though not all that efficiently"], line, "qb"))
    rb = f.get("rb")
    if rb and ok(rb.get("roye")) and rb["rush"] >= 8:
        n = rb["name"]
        ss = [stat(f"{_short(n)} rush yds", rb["yds"], "int", rb.get("p_yds")), stat(f"{_short(n)} yds over exp.", rb["roye"], "signed1", rb.get("p_roye"))]
        if rb["yds"] >= 120 or rb["roye"] >= 40:
            b.append(Beat("back", 7.5, 1, [f"{n} was a load for {{T}}, running for {rb['yds']} yards", f"{{T}} rode {n} for {rb['yds']} yards on the ground"], [f"{n} ran for {rb['yds']} and earned a lot of it without much blocking" if rb["roye"] >= 30 else f"{n} ran for {rb['yds']}", f"{n} made plenty happen on the ground, finishing with {rb['yds']} yards"], ss, "rb"))
        elif rb["rush"] >= 14 and rb["roye"] <= -15:
            b.append(Beat("back_bad", 5, -1, (), [f"{n} left yards out there, getting only {rb['yds']} on {rb['rush']} carries", f"{n} couldn't find much room, with {rb['yds']} yards on {rb['rush']} carries"], ss, "rb"))
        elif rb["yds"] >= 75 and rb["roye"] > 0:
            b.append(Beat("back_ok", 4.6, 1, (), [f"{n} added {rb['yds']} yards on the ground", f"{n} chipped in with {rb['yds']} rushing yards"], ss, "rb"))
    wr = f.get("wr")
    if wr and wr["yds"] >= 70 and wr["epa"] >= 5:
        n = wr["name"]
        ss = [stat(f"{_short(n)} rec yds", wr["yds"], "int", wr.get("p_yds")), stat(f"{_short(n)} EPA", wr["epa"], "signed1", wr.get("p_epa"))]
        huge = wr["yds"] >= 120 or wr["epa"] >= 10
        b.append(Beat("wr", 7 if huge else 5, 1, [f"{{O}} never found an answer for {n}, who had {wr['yds']} yards for {{T}}", f"{n} was the big problem for {{O}}, going for {wr['yds']} yards for {{T}}"] if huge else (),
                      [f"{n} was open all game, piling up {wr['yds']} yards" if huge else f"{n} was the favorite target with {wr['yds']} yards", f"{n} led the receivers with {wr['yds']} yards"], ss))
    # finishing
    ex, sr = p("explosive"), p("success")
    if ex >= 75 and sr <= 40:
        b.append(Beat("boom", 6.8, 0, ["It was boom or bust for {T}"], ["it was feast or famine, with big gains covering for a lot of empty downs", "they lived on the big play"], [S("explosive"), S("success")], "style"))
    elif sr >= 70 and ex <= 35:
        b.append(Beat("methodical", 6.8, 1, ["{T} went the patient route", "{T} took what was there, a few yards at a time"], ["they did it without many big plays, just by staying ahead of the sticks", "it was slow and steady more than anything flashy"], [S("success"), S("explosive")], "style"))
    elif ex >= 85 and pe >= 50:
        b.append(Beat("chunk_off", 5.5, 1, ["{T} kept hitting big plays"], ["the big plays kept coming", "they ripped off one chunk gain after another"], [S("explosive")], "style"))
    rzn = _n(off.get("rz_n"))
    rzt = _n(off["rz_td"] * rzn) if ok(off.get("rz_td")) else 0
    ppd = pts / drives if drives else None
    rzs = [stat("Red-zone TDs", f"{rzt}/{rzn}", "text", P.get("rz_td"))] if rzn else []
    to, toe = _n(f["tg"].get("to")), f["tg"].get("to_epa_off") or 0
    tos = [stat("Giveaways", to, "int", f["tp"].get("to")), stat("Turnover EPA", toe, "signed1", f["tp"].get("to_epa_off"))]
    if rzn >= 3 and rzt / rzn <= .34:
        b.append(Beat("rz_fail", 7.5, -1, ["{T} kept getting close and kept coming up short"], [f"they got to the red zone {num(rzn)} times and came away with " + ("no touchdowns" if rzt == 0 else "just one touchdown" if rzt == 1 else f"just {num(rzt)} touchdowns"), "the red zone is where drives went to die"], rzs, "finish"))
    elif rzn >= 3 and rzt == rzn:
        b.append(Beat("finished", 6.5, 1, ["Every time {T} got close, they finished"], ["they cashed in every trip to the red zone", f"{'all three' if rzn == 3 else 'all ' + num(rzn)} red-zone trips ended in touchdowns"], rzs, "finish"))
    elif pe >= 60 and ppd is not None and ppd < 1.6:
        b.append(Beat("empty_yards", 7.5, -1, ["{T} moved the ball without much to show for it"], ["the yards didn't turn into points", "for all the movement, the scoreboard barely noticed"], [stat("Pts/drive", ppd, "num1", P.get("ppd"))], "finish"))
    elif pe <= 40 and ppd is not None and ppd >= 2.6:
        help_ = "short fields" if ok(f["tg"].get("start_fp")) and f["tg"]["start_fp"] >= 38 else "takeaways from the defense" if _n(o["tg"].get("to")) >= 2 else None
        b.append(Beat("flattered", 7.5, 0, ["The scoreboard was kinder to {T} than the offense deserved"], ["the points flatter them" + (f", since {help_} did a lot of the work" if help_ else ""), "they scored more than they earned" + (f", with plenty of help from {help_}" if help_ else "")], [stat("Pts/drive", ppd, "num1", P.get("ppd"))], "finish"))
    if p("third_sr") >= 88:
        b.append(Beat("third_good", 5.5, 1, (), ["they kept converting on third down", "third down belonged to them"], [S("third_sr")]))
    elif p("third_sr") <= 12:
        b.append(Beat("third_bad", 5.5, -1, (), ["third down kept ending drives", "they couldn't convert on third down"], [S("third_sr")]))
    if to >= 3 or toe <= -9:
        b.append(Beat("turnovers", 8, -1, [f"{{T}} gave the ball away {_times(to)}, and it cost them dearly" if to > 1 else "One giveaway cost {T} dearly", "{T} kept giving the ball back" if to > 2 else "{T} paid for their mistakes"], [f"{count(to, 'turnover')} did real damage", "the giveaways undid a lot of good work" if pe >= 50 else "the giveaways made everything harder"], tos))
    elif to == 2 or toe <= -6:
        b.append(Beat("turnovers", 5.8, -1, (), ["a pair of turnovers hurt" if to == 2 else "one costly turnover hurt" if to == 1 else "the giveaways hurt", "the turnovers didn't help" if to > 1 else "the one turnover was an expensive one"], tos))
    elif to == 0 and pe >= 40:
        b.append(Beat("no_to", 4.4, 1, (), ["they never gave the ball away", "they didn't turn it over once"], tos[:1], "turnovers"))
    if pe >= 70 and not won:
        b.append(Beat("wasted", 6.8, -1, (), ["it still wasn't enough to win", "the other side of the ball let it go to waste"], [stat("Pts/drive", ppd, "num1", P.get("ppd"))], "result"))
    elif pe <= 25 and won:
        b.append(Beat("won_ugly", 6.8, 1, ["{T} won in spite of the offense"], ["they won anyway", "it didn't end up costing them the game"], [stat("Pts/drive", ppd, "num1", P.get("ppd"))], "result"))
    if len(b) < 2:
        b.append(bestworst([(P.get("third_sr"), "on third down", S("third_sr")), (P.get("epa_rush"), "running the ball", S("epa_rush")), (P.get("epa_db"), "throwing it", S("epa_db"))], v, b))
    core = [S(k) for k in ("epa_play", "success", "epa_db", "epa_rush", "third_sr", "explosive")]
    return weave(v, verdict, b, fillers(f["name"], o["name"]), 5 if v.chance(.5) else 4, core)


# --- defense ----------------------------------------------------------------------
D_WORDS = {
    "dominated": (1, ["{T} dominated on defense", "{Ts} defense took over the game", "{T} gave {O} nothing", "{T} smothered {O}"], ["{O} never had a chance to get comfortable", "it was a dominant effort from the whole unit"]),
    "held": (1, ["{Ts} defense held up well", "{T} did solid work on defense", "{T} made {O} earn it", "The defense gave {T} what they needed"], ["the defense as a whole did its job", "it was a solid effort overall"]),
    "bent": (1, ["{T} gave up yards but not points", "{T} let {O} move the ball and then slammed the door"], ["they gave up yards but not points", "{O} moved the ball and still had trouble scoring"]),
    "better_than_pts": (0, ["{T} played better defense than the scoreboard says", "Don't blame the defense for all the points {T} gave up"], ["the points allowed make it look worse than it was"]),
    "ordinary": (0, ["{Ts} defense was nothing special either way", "It was an ordinary game for {Ts} defense", "{T} won some snaps on defense and lost about as many" , "{Ts} defense was passable"], ["the defense as a whole was so-so", "the rest of the work was unremarkable"]),
    "no_answers": (-1, ["{T} had no answers on defense", "{T} couldn't get {O} off the field", "{Ts} defense was overmatched", "{T} let {O} do just about whatever they wanted"], ["they never slowed {O} down", "the defense as a whole was overmatched"]),
}


def defense_paragraph(f, o, v):
    """f: the defense's team facts; o: the opponent (offense) facts."""
    A, AP, tg, tp = o["off"], o["off_p"], f["tg"], f["tp"]   # what this defense allowed
    ae = A["epa_play"]
    if not ok(ae):
        return None
    flip = lambda k: None if not ok(AP.get(k)) else 100 - AP[k]
    p = lambda k: 50 if flip(k) is None else flip(k)
    def S(k, lab=None):
        return stat(lab or OFF_LAB[k][0] + " allowed", A.get(k), OFF_LAB[k][1], flip(k))
    pd_ = p("epa_play")
    norm = o["pre_off"]
    pts, won = o["pts"], f["pts"] > o["pts"]
    drives = _n(o["tg"].get("drives_off")) or _n(A.get("drives"))
    pp = f.get("ppd_p") or 50
    PPD = stat("Pts/drive allowed", pts / drives if drives else None, "num1", f.get("ppd_p"))
    key = ("dominated" if pd_ >= 78 and pp >= 60 else "bent" if pd_ < 45 and pp >= 60 else "better_than_pts" if pd_ >= 55 and pp < 40 else "held" if pd_ >= 58 and pp >= 40
           else "ordinary" if pd_ >= 38 else "no_answers")
    pol, lead, follow = D_WORDS[key]
    verdict = Beat(key, 10, pol, lead, follow, [S("epa_play"), PPD])
    b = []
    if norm:
        us = [stat("Opp. usual EPA/play", norm["epa_play"], "epa", norm.get("p"))]
        if pd_ >= 65 and norm["epa_play"] > .06:
            b.append(Beat("vs_good", 7.3, 1, ["{T} shut down an offense that had been rolling"], ["{O} had been moving it on just about everyone", "few teams have slowed {O} down like that"], us, "ctx"))
        elif pd_ <= 35 and norm["epa_play"] > .08:
            b.append(Beat("excuse", 5.2, 0, (), ["to be fair, {O} have done this to a lot of teams", "in fairness, this is one of the better offenses around"], us, "ctx"))
        elif pd_ <= 35 and norm["epa_play"] < -.04:
            b.append(Beat("noexcuse", 7.3, -1, ["{T} let a struggling offense get healthy"], ["{O} hadn't been doing that to anybody", "it's harder to excuse against an offense that had been struggling"], us, "ctx"))
    db, ru = A["epa_db"], A["epa_rush"]
    if ok(db) and ok(ru):
        dp, dr = db - (norm["epa_db"] if norm else .03), ru - (norm["epa_rush"] if norm else -.05)
        pw, pl = db <= -.05 and dp <= -.05, db >= .12 and dp >= .05
        rw, rl = ru <= -.12 and dr <= -.03, ru >= .05 and dr >= .05
        two = [S("epa_db"), S("epa_rush")]
        if pw and rw:
            b.append(Beat("both_halves", 7.8, 1, ["{T} took away the run and the pass"], ["they took away both the run and the pass", "{O} couldn't run it or throw it"], two, "mix"))
        elif rw and pl:
            b.append(Beat("run_stop_pass_beat", 7.8, 0, ["{T} stuffed the run and got burned through the air"], ["they shut down the run, but the coverage didn't hold up", "they won up front and lost in the secondary"], [two[1], two[0]], "mix"))
        elif pw and rl:
            b.append(Beat("cover_held_run_beat", 7.8, 0, ["{T} covered well and got run over"], ["the coverage held, but they got pushed around on the ground", "they handled the pass and had no such luck against the run"], two, "mix"))
        elif pl and rl:
            b.append(Beat("nothing", 7.5, -1, ["{T} couldn't stop the run or the pass"], ["the run hurt them and the pass hurt them more" if db > ru else "they got hurt on the ground and through the air", "{O} could do whatever they felt like"], two, "mix"))
        elif pw:
            b.append(Beat("coverage", 6.8, 1, ["{T} won it in the secondary" if won else "{Ts} coverage was the bright spot"], ["the coverage was the strength of it", "throwing on them was a losing proposition"], two[:1], "mix"))
        elif rw:
            b.append(Beat("run_stop", 6.8, 1, ["{T} shut down the run"], ["the run was never an option for {O}", "they made the run game disappear"], [two[1], stat("Runs stuffed", _n(tg.get("stuffs")), "int", tp.get("stuffs"))], "mix"))
        elif pl:
            b.append(Beat("pass_issue", 6.8, -1, ["{T} couldn't cover anyone" if p("epa_db") <= 15 else "{T} had trouble against the pass"], ["the pass defense was the problem", "{O} threw on them all game"], two[:1], "mix"))
        elif rl:
            b.append(Beat("run_issue", 6.8, -1, ["{T} got pushed around up front"], ["the run defense was the problem", "{O} ran right at them and it worked"], two[1:], "mix"))
    sacks, hv, hp = _n(tg.get("sacks")), _n(tg.get("havoc")), f["havoc_p"]
    ss = [stat("Sacks", sacks, "int", tp.get("sacks")), stat("Havoc plays", hv, "int", hp)]
    qbn = (o.get("qb") or {}).get("name")
    if sacks >= 4 or (hp is not None and hp >= 85):
        b.append(Beat("front", 7.4, 1, ["{T} lived in the backfield", f"{{T}} made {qbn} miserable" if qbn and sacks >= 4 else "{T} caused problems everywhere"], [f"they got to {qbn} {_times(sacks)}" if qbn and sacks >= 4 else "they were disruptive all over the field", "the front made life miserable for {O}"], ss, "rush"))
    elif sacks == 0 and hp is not None and hp <= 25:
        b.append(Beat("no_pressure", 6.6, -1, ["{T} never got near the quarterback"], [f"they never got {qbn} on the ground" if qbn else "they never got home", "the pass rush was missing"], ss, "rush"))
    rzn = _n(A.get("rz_n"))
    rzt = _n(A["rz_td"] * rzn) if ok(A.get("rz_td")) else 0
    rzs = [stat("Red-zone TDs allowed", f"{rzt}/{rzn}", "text", flip("rz_td"))] if rzn else []
    if p("explosive") <= 20:
        b.append(Beat("chunks", 6.4, -1, ["{T} kept giving up big plays"], ["the damage came in chunks", "too many of the gains were big ones"], [S("explosive")], "style"))
    elif p("explosive") >= 88 and pd_ >= 45:
        b.append(Beat("lid", 5.6, 1, (), ["they kept everything in front of them", "{O} never hit the big one"], [S("explosive")], "style"))
    if key != "bent" and p("success") <= 40 and rzn >= 2 and rzt / rzn <= .5:
        b.append(Beat("bent", 6.5, 1, ["{T} bent without breaking"], ["they stiffened near the goal line", "when {O} got close, they usually held up"], rzs, "rz"))
    elif rzn >= 3 and rzt == rzn:
        b.append(Beat("rz_leak", 6.2, -1, (), ["once {O} got inside the 20, it was over", "every red-zone trip ended in a touchdown"], rzs, "rz"))
    take, tno = _n(tg.get("ints")) + _n(tg.get("fr")), _n(tg.get("tno"))
    if take >= 2:
        b.append(Beat("takeaways", 7.6 if take >= 3 else 6, 1, [f"{{T}} took the ball away {_times(take)}", "{T} kept coming up with the ball"] if take >= 3 else (), [f"{count(take, 'takeaway')} changed the game" if take >= 3 else f"{count(take, 'takeaway')} helped", f"they took the ball away {_times(take)}"],
                      [stat("Turnover EPA", tg.get("to_epa_def"), "signed1", tp.get("to_epa_def"))]))
    elif tno >= 5:
        b.append(Beat("tno", 5.5, 1, (), [f"they forced {num(tno)} three-and-outs", "a lot of drives were over before they started"], [stat("3-and-outs", tno, "int", tp.get("tno"))], "takeaways"))
    if p("third_sr") >= 88:
        b.append(Beat("third_d", 5.4, 1, (), ["third down was theirs", "they got off the field on third down"], [S("third_sr")]))
    elif p("third_sr") <= 12:
        b.append(Beat("third_leak", 5.4, -1, (), ["they couldn't get off the field on third down", "third down kept extending drives"], [S("third_sr")]))
    if ok(tg.get("opp_start")) and tg["opp_start"] >= 40:
        b.append(Beat("short_field", 5.6, 0, (), ["their own offense didn't help, handing {O} short fields" if _n(tg.get("to")) else "they kept having to defend short fields", "field position worked against them all game"], [stat("Opp. avg. start", tg["opp_start"], "fieldpos", tp.get("opp_start"))]))
    if pd_ >= 70 and not won:
        b.append(Beat("wasted", 6.4, -1, (), ["they got no help from the offense", "it deserved a better result"], [PPD], "result"))
    if len(b) < 2:
        b.append(bestworst([(flip("epa_db"), "against the pass", S("epa_db")), (flip("epa_rush"), "against the run", S("epa_rush")), (flip("third_sr"), "on third down", S("third_sr"))], v, b))
    core = [S("epa_play"), PPD, S("epa_db"), S("epa_rush"), S("success"), S("third_sr")]
    return weave(v, verdict, b, fillers(f["name"], o["name"]), 4, core)


def cap(x):
    return x[:1].upper() + x[1:] if x else x


def _sgn(v, d=1):
    return f"{'+' if v >= 0 else '−'}{abs(v):.{d}f}"


def _join(items):
    items = list(items)
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


# --- the quote under each write-up -------------------------------------------------
QUOTES = {
    # offense
    "kept_running": ["You can't keep handing it off when the quarterback is carving them up. Call what's working.",
                     "The film tells you to throw it, and they kept running into a wall. That's on the game plan."],
    "kept_throwing": ["The run game was there all day. Sometimes you have to be stubborn enough to take what they give you.",
                      "They had the defense on its heels on the ground and kept dropping back. That's leaving yards on the table."],
    "rz_fail": ["Moving the ball is half the job. Inside the 20 you have to come away with seven, and they didn't.",
                "Field goals don't win you games like this. The red zone is where this one slipped away."],
    "empty_yards": ["Between the 20s it looked great. The scoreboard is the only stat that matters, though.",
                    "That's a lot of good football with nothing to show for it. Yards are nice; points pay the bills."],
    "sacks": ["You can't run an offense from your back. Protection was the story of this game.",
              "When the pocket keeps collapsing, nothing else in the playbook matters.",
        "Too many hits on the quarterback. You can't call your offense when you're worried about the rush."],
    "flattered": ["Don't let the points fool you. The offense got a lot of help.",
                  "Short fields and gifts from the other side. The offense itself never really got going."],
    "boom": ["They lived on the big play. That works right up until it doesn't.",
             "Feast or famine. When the chunk plays hit, they looked great; the rest of the time they were behind the sticks."],
    "methodical": ["No home runs, just a lot of singles. Stay ahead of the sticks and the defense eventually breaks.",
                   "That's grown-man football: four, five, six yards at a time until you're in the end zone."],
    "turnovers": ["You can't hand a good team extra possessions. The turnovers wiped out everything else.",
                  "Ball security is job one, and they failed it. That's the game right there.",
        "Giveaways erase good football. They did enough to win and handed it right back."],
    "no_rhythm": ["Three plays and out isn't an identity.",
        'Everything looked hard. When it looks hard, it usually is.',
        "Nothing was clean. No rhythm, no push up front, and no answers from the first series on.",
                  "They never got into a groove. Every drive felt like a fight for every inch.",
        "No timing, no rhythm, no flow. They were playing catch-up from the first snap."],
    "unstoppable": ["When you're that efficient on every down, there isn't a call in the book that slows you down.",
                    "That's about as close to perfect as an offense gets. The defense was guessing all day.",
        "They had an answer for everything. Every call looked like it was drawn up for that exact look."],
    "qb_hot": ["You blitz, the ball's gone. You sit back, it's a completion. Pick one.",
        "The quarterback was in complete command. Every read, every answer, right on time.",
               "When your quarterback is seeing it like that, you just stay out of the way.",
        "The ball was out on time, every time. That's a quarterback in a zone."],
    "finished": ["Every time they got close, they punched it in. That's what good offenses do.",
                 "Perfect in the red zone. You can't ask for more than that."],
    "third_bad": ["Third down killed them. You can't keep handing the ball back like that.",
                  "They lived on the wrong side of the sticks, and third down was a graveyard."],
    "third_good": ["Third down is the money down, and they cashed in all day.",
                   "Every time the defense had them in a corner, they found a way to move the chains."],
    "both_ways": ["They made the defense defend everything. Run, pass, it didn't matter.",
                  "Balance is the hardest thing to defend, and they had it."],
    "did_job": ["Good on early downs, good enough on the rest. You'll take it every week.",
        'They stayed out of their own way. That wins more games than people think.',
        "Not flashy, but they did what they had to do.",
                "Workmanlike. Nobody will put it in a highlight reel, but it got the job done."],
    "uneven": ['You could make a highlight tape or a blooper reel out of that one.',
        "The good drives were good. There just weren't enough of them.",
        "Some good drives, some bad ones. They'll have plenty to clean up on the film.",
               "Inconsistent. They showed you enough to win and enough to lose.",
        "Flashes of good and flashes of bad. Consistency is the next step for this group."],
    "pass_carried": ["The ball went where the coverage wasn't. That's quarterbacking.",
        "They put the game on the quarterback's shoulders.",
                     "It was a passing-game day. The run was just there to keep the defense honest."],
    "ground_tone": ["They won it at the line of scrimmage. Everything worked off the run.",
                    "Run the ball, control the clock, control the game."],
    # defense
    "bent": ["They gave up yards, but when it mattered they got stops. Points are the only stat that counts.",
             "Bend, don't break. Not pretty, but it works."],
    "better_than_pts": ["The defense deserved better. Their offense kept putting them in bad spots.",
                        "Don't judge that unit by the scoreboard. They were playing on short fields all day."],
    "run_stop_pass_beat": ["They loaded up to stop the run and paid for it on the back end.",
                           "They won the battle up front and lost it in the secondary. Pick your poison."],
    "cover_held_run_beat": ["They won on the back end, but if you can't stop the run you'll be on the field all day.",
                            "The coverage held up. The problem was they never got the offense into passing downs."],
    "both_halves": ["That's suffocating. They took away the run and the pass, and there was nowhere left to go.",
                    "When you can stop both the run and the pass, the other team has no plan B."],
    "no_pressure": ["You can't let a quarterback sit back there all day. Somebody has to win a one-on-one.",
                    "No pressure, no chance. Any quarterback in this league will pick you apart with that much time.",
        "Clean pocket, easy throws. They have to find a way to affect the quarterback."],
    "front": ['When the pocket caves in like that, coverage gets easy.',
        "The front took over the game. Everything on defense starts with pressure.",
              "They lived in the backfield. The offense never had time to breathe.",
        "Four guys getting home changes everything. They didn't need to blitz to wreck this game."],
    "takeaways": ["Takeaways are the great equalizer, and they came up with them.",
                  "Get the ball back for your offense and you'll win a lot of games. They did exactly that.",
        "The ball was on the ground and in the air, and they kept coming up with it. That flips games."],
    "dominated": ['Good defenses make you one-dimensional. Great ones take that away too.',
        "That's as complete a defensive performance as you'll see. They won every phase.",
                  "They imposed their will. The offense never had a chance to get comfortable.",
        "That's a defense playing on the other side of the line of scrimmage all day."],
    "nothing": ["Whatever they called, it was the wrong call.",
                "They were a step behind all game. Run, pass, it didn't matter."],
    "chunks": ["You can live with the short stuff. The explosives are what beat you.",
               "Too many big plays. You can't make an offense earn it only half the time."],
    "short_field": ["The defense was set up to fail. Their offense kept handing the other side great field position.",
                    "Hard to play defense when you're always defending a short field."],
    "no_answers": ['You could see the frustration. Nobody could get a stop.',
        'At some point you have to win a down.',
        "They never found an answer. Every adjustment came one series too late.",
                   "A long day. Nothing they tried slowed that offense down.",
        "When you can't get off the field, you can't win. They never did."],
    "coverage": ["The secondary won this game. Nothing was open.",
                 "Tight coverage all day. The quarterback had nowhere to go with the ball."],
    "run_stop": ["They shut down the run and made the offense one-dimensional. That's the blueprint.",
                 "Stop the run first, then go get the quarterback. They checked the first box."],
    "pass_issue": ["The pass defense has to be better. Too many easy completions.",
                   "They couldn't cover anybody. That's the part of the film that will sting."],
    "run_issue": ["If you can't stop the run, you can't control the game.",
                  "They got pushed around up front. That has to be fixed before anything else."],
    "tno": ["Three-and-outs are a defense's best friend. They kept getting their offense the ball back.",
            "Quick stops, short series. That's how a defense controls a game."],
    "held": ['Assignment football. Nobody tried to be a hero.',
        'Good tackling covers up a lot, and they tackled.',
        "Solid. They did their job and gave the offense a chance.",
             "Nothing spectacular, but they held their own.",
        "They kept the game manageable. That's all you can ask of a defense some weeks."],
    "ordinary": ["They weren't the reason for the result, one way or the other.",
        "You'd like to see somebody make a play in a game like that.",
        "Nothing special, nothing disastrous. Middle of the road.",
                 "An average day at the office. They'll want more from this unit."],
}

# themes without quotes of their own borrow a close one
ALIAS = {"vs_good": "did_job", "vs_bad": "no_rhythm", "above": "did_job", "below": "uneven", "qb_good": "pass_carried", "qb_bad": "no_rhythm", "back": "ground_tone", "chunk_off": "both_ways",
         "wasted": "empty_yards", "won_ugly": "uneven"}
D_ALIAS = {"vs_good": "dominated", "noexcuse": "no_answers", "rz_leak": "no_answers", "third_d": "tno", "third_leak": "no_answers", "lid": "held", "wasted": "better_than_pts"}


def quote_for(keys, side, seed, used=()):
    """A line for the strongest theme in the write-up that hasn't been quoted yet."""
    al = ALIAS if side == "o" else D_ALIAS
    for k in keys:
        opts = [q for q in QUOTES.get(al.get(k, k)) or [] if q not in used]
        if opts:
            return opts[zlib.crc32(seed.encode()) % len(opts)]
    return None
