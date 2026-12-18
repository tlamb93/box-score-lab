"""Game write-ups in an analyst's voice: what decided the game, how each
offense attacked, and what each defense took away, with the numbers as
support rather than the subject."""
import math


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
def key_story(F, teams, score):
    """One or two sentences on how the game was decided. F: team -> facts."""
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
    s = []
    if el > ew + 0.03:
        why = []
        if to_l > to_w:
            why.append(f"lost the turnover battle {to_l}–{to_w}")
        tl, nl = rz(L)
        tw, nw = rz(W)
        if nl >= 2 and tl / nl < (tw / nw if nw else 1) - 0.2:
            why.append(f"scored touchdowns on only {tl} of {nl} red-zone trips")
        if ok(W["tg"].get("start_fp")) and ok(L["tg"].get("start_fp")) and W["tg"]["start_fp"] - L["tg"]["start_fp"] >= 8:
            why.append(f"kept starting drives on a longer field ({fieldpos(L['tg']['start_fp'])} on average vs. {fieldpos(W['tg']['start_fp'])})")
        if _n(L["tg"].get("fg_miss")):
            why.append(f"missed {_plural(_n(L['tg']['fg_miss']), 'field goal')}")
        reason = (" because they " + _join(why)) if why else ", which usually doesn't happen to the team that moves the ball better"
        s.append(f"{cap(L['name'])} actually won the efficiency battle ({epa(el)} EPA per play to {epa(ew)}) and still lost{reason}.")
    elif ew - el >= 0.25 and margin >= 14:
        s.append(f"This one was decided at the line of scrimmage: {W['name']} were better by {ew - el:.2f} EPA per play, about as lopsided as games get, and the {margin}-point margin was earned.")
    elif ew - el >= 0.12:
        extra = f", and they won the turnover battle ({to_w} giveaway{'s' if to_w != 1 else ''} to {to_l})" if to_w < to_l else ""
        s.append(f"{cap(W['name'])} were the better team on a snap-by-snap basis ({epa(ew)} EPA per play to {epa(el)}){extra}.")
    else:
        bits = []
        if to_w < to_l:
            bits.append(f"turnovers ({to_w} giveaway{'s' if to_w != 1 else ''} to {to_l})")
        tw, nw = rz(W)
        tl, nl = rz(L)
        if nw and nl and tw / nw - tl / nl >= 0.25:
            bits.append(f"red-zone finishing ({tw} of {nw} vs. {tl} of {nl})")
        if ok(W["off"]["explosive"]) and W["off"]["explosive"] * W["off"]["plays"] - L["off"]["explosive"] * L["off"]["plays"] >= 3:
            bits.append(f"big plays ({_n(W['off']['explosive'] * W['off']['plays'])} gains of 12+ to {_n(L['off']['explosive'] * L['off']['plays'])})")
        if bits:
            s.append(f"Two offenses that moved the ball about equally well ({epa(ew)} vs. {epa(el)} EPA per play); {W['name']} won it on {_join(bits)}.")
        else:
            s.append(f"Little separated these teams ({epa(ew)} vs. {epa(el)} EPA per play), and {W['name']} made the handful of plays that mattered.")
    return " ".join(s)


# --- offense ----------------------------------------------------------------------
def offense_paragraph(f, o):
    """f: facts for this team; o: facts for the opponent."""
    off, P = f["off"], f["off_p"]
    e = off["epa_play"]
    if not ok(e):
        return None
    pe = P.get("epa_play") or 50
    pre_self, pre_opp = f["pre_off"], o["pre_def"]
    pts, drives = f["pts"], _n(f["tg"].get("drives_off")) or _n(off.get("drives"))
    s = []

    # lead: verdict with context
    ctx = ""
    if pre_opp:
        od = pre_opp["epa_play"]
        if pe >= 65 and od < -0.03:
            ctx = f", and that came against {an(o['nick'])} {o['nick']} defense that had been allowing just {epa(od)} per play"
        elif pe <= 35 and od > 0.05:
            ctx = f", against {an(o['nick'])} {o['nick']} defense that had been giving up {epa(od)} per play, so this one is on the offense"
        elif pe <= 35 and od < -0.05:
            ctx = f"; to be fair, {o['name']} came in allowing only {epa(od)} per play"
    if not ctx and pre_self:
        d = e - pre_self["epa_play"]
        if d >= 0.12:
            ctx = f", well above their {epa(pre_self['epa_play'])} average coming in"
        elif d <= -0.12:
            ctx = f", well off their {epa(pre_self['epa_play'])} average coming in"
    if pe >= 85:
        s.append((10, f"{cap(poss(f['name']))} offense was close to unstoppable: {epa(e)} EPA per play and {pts} points on {_plural(drives, 'drive')}{ctx}."))
    elif pe >= 62:
        s.append((10, f"{cap(poss(f['name']))} offense did its job, {epa(e)} EPA per play ({ordinal(pe)} percentile){ctx}."))
    elif pe >= 38:
        s.append((10, f"{cap(poss(f['name']))} offense was uneven, {epa(e)} EPA per play{ctx}."))
    else:
        s.append((10, f"{cap(poss(f['name']))} offense never found a rhythm: {epa(e)} EPA per play ({ordinal(pe)} percentile){ctx}."))

    # game plan: pass vs run, and whether the play calling followed what worked
    db, ru, proe = off["epa_db"], off["epa_rush"], off["proe"]
    n_db, n_ru = _n(off["plays"] * off["pass_share"]), _n(off["plays"] * (1 - off["pass_share"]))
    if ok(db) and ok(ru) and n_ru >= 8 and n_db >= 10:
        if db - ru >= 0.25 and ok(proe) and proe <= -4:
            s.append((8, f"The frustrating part: the passing game was working ({epa(db)} per dropback), yet they kept handing it off ({_sgn(proe, 0)}% pass rate over expected) for {epa(ru)} per carry."))
        elif ru - db >= 0.25 and ok(proe) and proe >= 4:
            s.append((8, f"They kept throwing ({_sgn(proe, 0)}% pass rate over expected) even though the run game was the better bet ({epa(ru)} per carry vs. {epa(db)} per dropback)."))
        elif db >= 0.15 and ru >= 0.05:
            s.append((8, f"They hurt the defense both ways: {epa(db)} per dropback and {epa(ru)} per carry."))
        elif db <= -0.15 and ru <= -0.1:
            s.append((8, f"Nothing worked: {epa(db)} per dropback and {epa(ru)} per carry."))
        elif db >= ru:
            lean = f" with a {_sgn(proe, 0)}% pass rate over expected" if ok(proe) and abs(proe) >= 4 else ""
            s.append((8, f"The passing game carried them ({epa(db)} per dropback vs. {epa(ru)} per carry){lean}."))
        else:
            s.append((8, f"The ground game set the tone ({epa(ru)} per carry vs. {epa(db)} per dropback)."))

    qb = f.get("qb")
    if qb and qb["att"] >= 12:
        q = qb["epa_play"]
        adj = ("surgical" if q >= 0.35 else "efficient" if q >= 0.12 else "steady" if q >= -0.02
               else "under siege" if qb["sacks"] >= 4 else "off")
        line = f"{qb['cmp_att']}, {qb['yds']} yards, {_plural(qb['td'], 'TD', 'TD')}" + (f", {_plural(qb['int'], 'INT', 'INTs')}" if qb["int"] else "")
        cp = f" and a {_sgn(qb['cpoe'])}% CPOE" if ok(qb.get("cpoe")) else ""
        sk = f", taking {_plural(qb['sacks'], 'sack')}" if qb["sacks"] >= 3 else ""
        s.append((7, f"{qb['name']} was {adj}: {line}, {epa(q)} EPA per play{cp}{sk}."))
    rb = f.get("rb")
    if rb and (rb["rush"] >= 15 or abs(rb["roye"]) >= 20) and ok(rb.get("roye")):
        verdict = ("made more than was blocked" if rb["roye"] >= 15 else "got what was blocked" if rb["roye"] >= -10 else "left yards on the field")
        s.append((4, f"{rb['name']} {verdict}: {rb['rush']} carries, {rb['yds']} yards, {_sgn(rb['roye'], 0)} over expected."))
    wr = f.get("wr")
    if wr and wr["epa"] >= 6:
        s.append((3, f"{wr['name']} was the go-to target ({wr['rec']} catches, {wr['yds']} yards on {wr['tgt']} targets, {_sgn(wr['epa'])} EPA)."))

    # style and finishing
    ex, sr = P.get("explosive") or 50, P.get("success") or 50
    nx = _n(off["explosive"] * off["plays"])
    if ex >= 75 and sr <= 40:
        s.append((6, f"It was boom-or-bust: just {pct(off['success'])} of plays were successful, but {_num_word(nx)} went for 12 or more."))
    elif sr >= 70 and ex <= 35:
        s.append((6, f"They did it by staying on schedule ({pct(off['success'])} success rate) rather than with big plays ({_num_word(nx)} gains of 12+)."))
    rzn = _n(off.get("rz_n"))
    rzt = _n(off["rz_td"] * rzn) if ok(off.get("rz_td")) else 0
    fgm = _n(f["tg"].get("fg_miss"))
    ppd = pts / drives if drives else None
    if rzn >= 3 and rzt / rzn <= 0.34:
        s.append((6, f"The red zone was where it fell apart: {_plural(rzt, 'touchdown')} on {rzn} trips."))
    elif rzn >= 3 and rzt == rzn:
        s.append((6, f"And they finished, {rzt} for {rzn} in the red zone."))
    elif pe >= 60 and ppd is not None and ppd < 1.6:
        why = []
        to = _n(f["tg"].get("to"))
        if to:
            why.append(_plural(to, "turnover"))
        if fgm:
            why.append(f"{_plural(fgm, 'missed field goal')}")
        if rzn and rzt < rzn:
            why.append(f"{rzn - rzt} red-zone trip{'s' if rzn - rzt != 1 else ''} without a touchdown")
        s.append((6, f"The yardage didn't turn into points ({ppd:.1f} per drive)" + (f": {_join(why)}." if why else ".")))
    elif pe <= 40 and ppd is not None and ppd >= 2.6:
        why = []
        if ok(f["tg"].get("start_fp")) and f["tg"]["start_fp"] >= 38:
            why.append(f"short fields (average start at {fieldpos(f['tg']['start_fp'])})")
        if _n(o["tg"].get("to")) >= 2:
            why.append(f"{_n(o['tg']['to'])} takeaways by their defense")
        s.append((6, f"The scoreboard flattered them ({pts} points)" + (f", thanks to {_join(why)}." if why else ".")))
    th = P.get("third_sr")
    if th is not None and ok(off.get("third_sr")):
        if th >= 88:
            s.append((4, f"Third down was a weapon: {pct(off['third_sr'])} success."))
        elif th <= 12:
            s.append((4, f"Third down killed drives: {pct(off['third_sr'])} success."))

    to, toe = _n(f["tg"].get("to")), f["tg"].get("to_epa_off") or 0
    if to >= 2 or toe <= -7:
        s.append((6, f"{cap(_num_word(to))} turnover{'s' if to != 1 else ''} cost them {abs(toe):.1f} expected points."))
    return _pick(s, 6)


# --- defense ----------------------------------------------------------------------
def defense_paragraph(f, o):
    """f: the defense's team facts; o: the opponent (offense) facts."""
    A, AP = o["off"], o["off_p"]   # what this defense allowed
    ae = A["epa_play"]
    if not ok(ae):
        return None
    pd_ = 100 - (AP.get("epa_play") or 50)
    norm = o["pre_off"]
    allowed_pts = o["pts"]
    drives = _n(o["tg"].get("drives_off")) or _n(A.get("drives"))
    s = []
    pp = f.get("ppd_p") or 50   # points per drive allowed, percentile for the defense
    ppd = allowed_pts / drives if drives else None
    O = o["name"]
    ctx = ""
    if norm:
        ne = norm["epa_play"]
        if pd_ >= 65 and ne > 0.05:
            ctx = f" That's an offense that had been averaging {epa(ne)} per play."
        elif pd_ <= 35 and ae - ne >= 0.12:
            ctx = f" {cap(O)} had been averaging {epa(ne)} per play coming in."
        elif pd_ <= 35 and ne > 0.08:
            ctx = f" To be fair, {O} have done this to a lot of teams ({epa(ne)} per play coming in)."
    bent = False
    D = cap(poss(f["name"])) + " defense"
    if pd_ >= 75 and pp >= 60:
        s.append((10, f"{D} dominated, holding {O} to {epa(ae)} EPA per play and {allowed_pts} points on {_plural(drives, 'drive')}.{ctx}"))
    elif pd_ >= 55 and pp >= 45:
        s.append((10, f"{D} held up well: {epa(ae)} EPA per play and {allowed_pts} points allowed.{ctx}"))
    elif pd_ < 45 and pp >= 60:
        bent = True
        s.append((10, f"{D} gave up yards but not points: {O} moved it at {epa(ae)} EPA per play yet scored just {allowed_pts} on {_plural(drives, 'drive')}."))
    elif pd_ >= 55 and pp < 40:
        s.append((10, f"{D} played better than the {allowed_pts} points suggest, allowing {epa(ae)} EPA per play."))
    elif pd_ >= 40:
        s.append((10, f"{D} was ordinary: {epa(ae)} EPA per play and {allowed_pts} points allowed.{ctx}"))
    else:
        s.append((10, f"{D} had no answers: {O} put up {epa(ae)} EPA per play and {allowed_pts} points.{ctx}"))

    # what they took away vs. what hurt them, relative to the opponent's norm
    db, ru = A["epa_db"], A["epa_rush"]
    bdb = norm["epa_db"] if norm else 0.03
    bru = norm["epa_rush"] if norm else -0.05
    if ok(db) and ok(ru):
        dp, dr = db - bdb, ru - bru
        nxr = _n(A["expl_rush"] * A["plays"] * (1 - A["pass_share"])) if ok(A.get("expl_rush")) else 0
        nxp = _n(A["expl_pass"] * A["plays"] * A["pass_share"]) if ok(A.get("expl_pass")) else 0
        stuffs, ints = _n(f["tg"].get("stuffs")), _n(f["tg"].get("ints"))
        pw, pl = db <= -0.05 and dp <= -0.05, db >= 0.12 and dp >= 0.05
        rw, rl = ru <= -0.12 and dr <= -0.03, ru >= 0.05 and dr >= 0.05
        st = f", {_plural(stuffs, 'run')} stuffed" if stuffs >= 4 else ""
        it = f", {_plural(ints, 'interception')}" if ints else ""
        if pw and rw:
            s.append((8, f"They took away both halves of the offense: {epa(db)} per dropback{it} and {epa(ru)} per carry{st}."))
        elif rw and pl:
            tail = f", including {_plural(nxp, 'completion')} of 20+" if nxp >= 2 else ""
            s.append((8, f"They took away the run ({epa(ru)} per carry{st}), but the coverage didn't hold up ({epa(db)} per dropback{tail})."))
        elif pw and rl:
            tail = f" with {_plural(nxr, 'run')} of 10+" if nxr >= 2 else ""
            s.append((8, f"The coverage held ({epa(db)} per dropback{it}), but they got pushed around on the ground: {epa(ru)} per carry{tail}."))
        elif pl and rl and pd_ >= 30:
            s.append((8, f"Nothing slowed them down: {epa(db)} per dropback and {epa(ru)} per carry."))
        elif pw:
            s.append((7, f"The coverage was the strength: {epa(db)} per dropback{it}, well below the {epa(bdb)} {O} usually manage." if norm else f"The coverage was the strength: {epa(db)} per dropback{it}."))
        elif rw:
            s.append((7, f"They shut down the run: {epa(ru)} per carry{st}."))
        elif pl and pd_ >= 30:
            s.append((7, f"The pass defense was the issue: {epa(db)} per dropback" + (f", {_plural(nxp, 'completion')} of 20+." if nxp >= 2 else ".")))
        elif not rl and not pl:
            s.append((3, f"{cap(O)} averaged {epa(db)} per dropback and {epa(ru)} per carry."))
        if rl and pd_ >= 30 and not (pw or pl or rw):
            s.append((7, f"The run defense was the issue: {epa(ru)} per carry" + (f", {_plural(nxr, 'run')} of 10+." if nxr >= 2 else ".")))

    # how: disruption, big plays, bend-don't-break
    sacks, hv = _n(f["tg"].get("sacks")), _n(f["tg"].get("havoc"))
    hp = f["havoc_p"]
    qbn = o.get("qb", {}).get("name") if o.get("qb") else None
    if sacks >= 4 or (hp is not None and hp >= 85):
        s.append((6, f"The front lived in the backfield: {_plural(sacks, 'sack')} and {_plural(hv, 'havoc play')}."))
    elif sacks == 0 and hp is not None and hp <= 20:
        s.append((6, f"They never got home: no sacks and just {_plural(hv, 'havoc play')}" + (f", leaving {qbn} comfortable in the pocket." if qbn else ".")))
    nx = _n(A["explosive"] * A["plays"])
    rzn = _n(A.get("rz_n"))
    rzt = _n(A["rz_td"] * rzn) if ok(A.get("rz_td")) else 0
    if nx >= 8 and (AP.get("explosive") or 0) >= 75:
        s.append((6, f"The damage came in chunks: {nx} plays of 12+ yards."))
    elif (AP.get("success") or 50) >= 60 and rzn >= 2 and rzt / rzn <= 0.5 and not bent:
        s.append((6, f"They bent without breaking: {O} succeeded on {pct(A['success'])} of snaps, but scored " + (f"no touchdowns on {rzn} red-zone trips." if rzt == 0 else f"touchdowns on only {rzt} of {rzn} red-zone trips.") + ""))
    elif rzn >= 3 and rzt == rzn:
        s.append((6, f"The red zone was a problem: {rzt} touchdowns in {rzn} trips."))

    take = _n(f["tg"].get("ints")) + _n(f["tg"].get("fr"))
    tno = _n(f["tg"].get("tno"))
    if take >= 2:
        s.append((5, f"{cap(_num_word(take))} takeaways swung {abs(f['tg'].get('to_epa_def') or 0):.1f} expected points their way."))
    elif tno >= 4:
        s.append((5, f"They forced {_num_word(tno)} three-and-outs."))
    if ok(f["tg"].get("opp_start")) and f["tg"]["opp_start"] >= 40:
        s.append((4, f"Their offense didn't help: {cap(o['name']) if False else o['name']} started drives at {fieldpos(f['tg']['opp_start'])} on average."))
    return _pick(s, 5)


def cap(x):
    return x[:1].upper() + x[1:] if x else x


def _sgn(v, d=1):
    return f"{'+' if v >= 0 else '−'}{abs(v):.{d}f}"


def _pick(cands, n):
    """cands: (priority, text) in reading order; keep the n most important."""
    cands = [(p, i, t) for i, (p, t) in enumerate(cands) if t]
    keep = sorted(sorted(cands, key=lambda x: (-x[0], x[1]))[:n], key=lambda x: x[1])
    return " ".join(cap(t) for _, _, t in keep)


def _join(items):
    items = list(items)
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


# --- the quote under each write-up -------------------------------------------------
# (substring of a sentence in the write-up, theme, priority)
OFF_THEMES = [
    ("The frustrating part", "kept_running", 10), ("They kept throwing", "kept_throwing", 10),
    ("The red zone was where it fell apart", "rz_fail", 9), ("The yardage didn't turn into points", "empty_yards", 9),
    ("under siege", "sacks", 8), ("The scoreboard flattered", "flattered", 8), ("boom-or-bust", "boom", 7),
    ("staying on schedule", "methodical", 7), ("cost them", "turnovers", 6.8), ("Nothing worked", "no_rhythm", 6.5),
    ("close to unstoppable", "unstoppable", 8.5), ("never found a rhythm", "no_rhythm", 6), ("was surgical", "qb_hot", 6),
    ("And they finished", "finished", 6), ("Third down killed drives", "third_bad", 5.5), ("Third down was a weapon", "third_good", 5),
    ("hurt the defense both ways", "both_ways", 5), ("did its job", "did_job", 4), ("was uneven", "uneven", 4),
    ("passing game carried", "pass_carried", 3), ("ground game set the tone", "ground_tone", 3),
]
DEF_THEMES = [
    ("gave up yards but not points", "bent", 9), ("played better than the", "better_than_pts", 9),
    ("coverage didn't hold up", "run_stop_pass_beat", 9), ("got pushed around on the ground", "cover_held_run_beat", 9),
    ("bent without breaking", "bent", 8), ("took away both halves", "both_halves", 8), ("never got home", "no_pressure", 8),
    ("lived in the backfield", "front", 8), ("takeaways swung", "takeaways", 8), ("dominated", "dominated", 8.5),
    ("Nothing slowed them down", "nothing", 7), ("damage came in chunks", "chunks", 7), ("didn't help", "short_field", 7),
    ("had no answers", "no_answers", 6), ("The coverage was the strength", "coverage", 6), ("shut down the run", "run_stop", 6),
    ("pass defense was the issue", "pass_issue", 6), ("run defense was the issue", "run_issue", 6), ("three-and-outs", "tno", 6),
    ("held up well", "held", 4), ("was ordinary", "ordinary", 3),
]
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
    "no_rhythm": ["Nothing was clean. No rhythm, no push up front, and no answers from the first series on.",
                  "They never got into a groove. Every drive felt like a fight for every inch.",
        "No timing, no rhythm, no flow. They were playing catch-up from the first snap."],
    "unstoppable": ["When you're that efficient on every down, there isn't a call in the book that slows you down.",
                    "That's about as close to perfect as an offense gets. The defense was guessing all day.",
        "They had an answer for everything. Every call looked like it was drawn up for that exact look."],
    "qb_hot": ["The quarterback was in complete command. Every read, every answer, right on time.",
               "When your quarterback is seeing it like that, you just stay out of the way.",
        "He was seeing it before the snap and delivering on time. That's a quarterback in a zone."],
    "finished": ["Every time they got close, they punched it in. That's what good offenses do.",
                 "Perfect in the red zone. You can't ask for more than that."],
    "third_bad": ["Third down killed them. You can't keep handing the ball back like that.",
                  "They lived on the wrong side of the sticks, and third down was a graveyard."],
    "third_good": ["Third down is the money down, and they cashed in all day.",
                   "Every time the defense had them in a corner, they found a way to move the chains."],
    "both_ways": ["They made the defense defend everything. Run, pass, it didn't matter.",
                  "Balance is the hardest thing to defend, and they had it."],
    "did_job": ["Not flashy, but they did what they had to do.",
                "Workmanlike. Nobody will put it in a highlight reel, but it got the job done."],
    "uneven": ["Some good drives, some bad ones. They'll have plenty to clean up on the film.",
               "Inconsistent. They showed you enough to win and enough to lose.",
        "Flashes of good and flashes of bad. Consistency is the next step for this group."],
    "pass_carried": ["They put the game on the quarterback's shoulders.",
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
    "front": ["The front took over the game. Everything on defense starts with pressure.",
              "They lived in the backfield. The offense never had time to breathe.",
        "Four guys getting home changes everything. They didn't need to blitz to wreck this game."],
    "takeaways": ["Takeaways are the great equalizer, and they came up with them.",
                  "Get the ball back for your offense and you'll win a lot of games. They did exactly that.",
        "The ball was on the ground and in the air, and they kept coming up with it. That flips games."],
    "dominated": ["That's as complete a defensive performance as you'll see. They won every phase.",
                  "They imposed their will. The offense never had a chance to get comfortable.",
        "That's a defense playing on the other side of the line of scrimmage all day."],
    "nothing": ["Whatever they called, it was the wrong call.",
                "They were a step behind all game. Run, pass, it didn't matter."],
    "chunks": ["You can live with the short stuff. The explosives are what beat you.",
               "Too many big plays. You can't make an offense earn it only half the time."],
    "short_field": ["The defense was set up to fail. Their offense kept handing the other side great field position.",
                    "Hard to play defense when you're always defending a short field."],
    "no_answers": ["They never found an answer. Every adjustment came one series too late.",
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
    "held": ["Solid. They did their job and gave the offense a chance.",
             "Nothing spectacular, but they held their own.",
        "They kept the game manageable. That's all you can ask of a defense some weeks."],
    "ordinary": ["Nothing special, nothing disastrous. Middle of the road.",
                 "An average day at the office. They'll want more from this unit."],
}


def quote_for(text, themes, seed, avoid=()):
    """Pick the quote for the strongest theme found in a write-up."""
    if not text:
        return None
    import zlib
    best = None
    for sub, key, pr in themes:
        if sub in text and (best is None or pr > best[1]):
            best = (key, pr)
    if not best:
        return None
    opts = QUOTES[best[0]]
    i = zlib.crc32(seed.encode()) % len(opts)
    for j in range(len(opts)):
        q = opts[(i + j) % len(opts)]
        if q not in avoid:
            return q
    return opts[i]
