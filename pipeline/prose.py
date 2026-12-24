"""The voice behind every write-up on the site.

A write-up is a handful of facts ("beats") woven into a short paragraph. Each
beat says what happened in several ways, how much it matters, whether it was
good or bad for the team, and which numbers back it up. The words stay light
on numbers; the numbers come back as `stats`, which the page shows as chips
shaded by percentile under the paragraph.

What keeps two write-ups from reading alike: the facts themselves differ, any
strong one can open the paragraph, the wording is picked per game (seeded by
the game and team, so a rebuild gives the same text), nothing is worded the
same way twice within a game, and sentences are joined according to whether
the next fact agrees with the last one or cuts against it."""
import math
import random
import re
import zlib


def ok(x):
    return x is not None and not (isinstance(x, float) and math.isnan(x))


def cap(s):
    return s[:1].upper() + s[1:] if s else s


def poss(name):
    return name + ("'" if name.endswith("s") else "'s")


def num(n):
    n = int(n)
    return ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"][n] if 0 <= n <= 10 else str(n)


def count(n, one, many=None):
    """'one turnover', 'three turnovers', '14 turnovers', 'no turnovers'"""
    return f"{num(n)} {one if int(n) == 1 else (many or one + 's')}"


def listing(xs):
    xs = [x for x in xs if x]
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + (" and " if len(xs) == 2 else ", and ") + xs[-1] if xs else ""


def stat(label, v, fmt, p=None, rank=None, team=None):
    """One supporting number: p is the 0-100 percentile, higher = better."""
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return None
    v = v.item() if hasattr(v, "item") else v
    out = {"l": label, "v": round(v, 4) if isinstance(v, float) else v, "f": fmt}
    if ok(p):
        out["p"] = int(round(float(p)))
    if rank is not None:
        out["r"] = int(getattr(rank, "shown", rank))
    if team:
        out["t"] = team
    return out


def pair(label, fmt, cells):
    """One stat for both teams: cells = [(team, value, percentile), ...]"""
    c = [stat("", v, fmt, p, team=t) for t, v, p in cells]
    if any(x is None for x in c):
        return None
    return {"l": label, "f": fmt, "c": [{k: x[k] for k in ("t", "v", "p") if k in x} for x in c]}


def rank_p(r, n):
    """Percentile of rank r (1 = best) among n teams."""
    r, n = getattr(r, "shown", r), getattr(r, "of", n)
    return round((n - r) / max(1, n - 1) * 100)


class Voice:
    """Seeded wording. Share `used` between the write-ups of one game so they
    don't repeat each other."""
    def __init__(self, seed, used=None):
        self.r = random.Random(zlib.crc32(seed.encode()))
        self.used = set() if used is None else used

    def chance(self, p):
        return self.r.random() < p

    def pick(self, opts):
        opts = [opts] if isinstance(opts, str) else list(opts)
        free = [o for o in opts if o not in self.used] or opts
        o = self.r.choice(free)
        self.used.add(o)
        return o


class Beat:
    """lead: openers that name the team ({T}); follow: clauses that come later
    and say "they". No full stop at the end of either. pol: +1 good for the
    team, -1 bad, 0 neutral. pri: how much it matters (10 = the story).
    group: only one beat per group is used."""
    def __init__(self, key, pri, pol, lead=(), follow=(), stats=(), group=None, after=None):
        self.key, self.pri, self.pol = key, pri, pol
        self.lead, self.follow = lead, follow
        self.stats = [s for s in stats if s]
        self.group = group or key
        self.after = after  # group this beat belongs right behind


FLIP = ["Still, ", "Even so, ", "That said, ", "Then again, "]
OWN = re.compile(r"^(but|still|even|that said|instead|for all|if|the catch|the trouble|the one|where|what|credit|give|though|despite|only|yet)\b", re.I)


def smooth(sentences, only=None):
    """Capitalise, close and join sentences; a team named twice in a row
    becomes "they" the second time (just the team `only`, when given)."""
    out, last = [], None
    team = re.compile(r"\b[Tt]he ((?:[A-Z0-9][\w.'’&-]*)(?: [A-Z0-9][\w.'’&-]*)*)")
    for x in sentences:
        x = re.sub(r"\ba (?=eight|8|11|18)", "an ", re.sub(r"\balso (are(?!n)|can(?!')|have(?= (?:been|gone|left)))\b", r"\1 also", cap(x)))
        m = team.match(x)
        if m and last:
            nm, tail = m.group(1), x[m.end():]
            own = nm.endswith("'") or nm.endswith("'s")
            if nm.rstrip("'").removesuffix("'s") == last and (not only or "the " + last == only) and (own or tail.startswith(" ")) and not tail.startswith(" and "):
                x = ("Their" if own else "They") + tail
        found = [t.rstrip("'").removesuffix("'s") for t in team.findall(x)]
        # only carry "they" over when the sentence was about one team
        last = m.group(1).rstrip("'").removesuffix("'s") if m and not m.group(1).endswith("s'") and "'s" not in m.group(1) else found[0] if len(set(found)) == 1 else (None if found else last)
        out.append(x + ".")
    return " ".join(out)


def weave(v, verdict, beats, fill, n=4, core=(), nstats=6, open_with=.6):
    """-> {"text", "stats", "keys"}: the verdict beat and the best n-1 others."""
    rest, seen = [], {verdict.group}
    for b in sorted([b for b in beats if b and b.follow], key=lambda b: -b.pri):
        if b.group not in seen:
            seen.add(b.group)
            rest.append(b)
    rest = rest[:n - 1]
    have = {b.group for b in rest}
    rest = [b for b in rest if not b.after or b.after in have]
    # any strong fact can open; the verdict then comes second
    openers = [b for b in rest if b.lead and b.pri >= 6][:2]
    if openers and v.chance(open_with):
        first = v.r.choice(openers)
        rest.remove(first)
        head = [(first, True), (verdict, False)] if verdict.follow else [(first, True)]
    else:
        head = [(verdict, True)]
    # facts that agree with the last sentence come next, so the turn happens once
    pol = next((b.pol for b, _ in reversed(head) if b.pol), 0) or next((b.pol for b in rest if b.pol), 0)
    rest.sort(key=lambda b: (b.pol != 0 and pol != 0 and b.pol != pol, -b.pri))
    seq = head + [(b, False) for b in rest]
    # opening on the exception: let anything that backs it up follow before the turn
    if len(head) == 2 and head[0][0].pol * verdict.pol < 0:
        i = next((i for i, (b, _) in enumerate(seq) if i > 1 and b.pol * head[0][0].pol > 0 and not b.after), None)
        if i:
            seq.insert(1, seq.pop(i))
    for b in [b for b in rest if b.after]:
        seq.remove((b, False))
        seq.insert(next(i for i, (x, _) in enumerate(seq) if x.group == b.after) + 1, (b, False))
    parts, last, before, turned = [], 0, None, set()
    chosen = []
    for b, lead in seq:
        # one change of direction per paragraph: a second is dropped once there's enough to say
        if turned and b.pol * last < 0 and len(chosen) >= 3:
            continue
        chosen.append(b)
        s = v.pick(b.lead if lead else b.follow).format(**fill)
        # right after a sentence about the opponent, say who "they" is
        if parts and fill["T"] != fill["O"] and s.startswith("they ") and re.split(r", (?:but|and) ", parts[-1])[-1].lower().startswith(fill["O"].lower()):
            s = fill["T"] + s[4:]
        flip = b.pol * last < 0
        prev = parts[-1] if parts else ""
        plain = prev and "," not in prev and ";" not in prev and ":" not in prev and ". " not in prev and " and " not in prev and "," not in s and ":" not in s and ";" not in s \
            and ". " not in s and " and " not in s and len(prev) + len(s) < 125 and not OWN.match(s)
        if flip and not OWN.match(s):
            if plain and v.chance(.6):
                turned.add("but")
                parts[-1] = prev + ", but " + s
            else:
                turn = v.pick([f for f in FLIP if f not in turned] or FLIP)
                turned.add(turn)
                parts.append(turn + s)
        elif plain and b.pol * before >= 0 and v.chance(.55):
            parts[-1] = prev + ", and " + s
        else:
            parts.append(cap(s))
        before = b.pol
        if b.pol:
            last = b.pol
    stats, labels = [], set()
    for x in [s for b in chosen for s in b.stats] + [s for s in core if s]:
        if x["l"] not in labels and len(stats) < nstats:
            labels.add(x["l"])
            stats.append(x)
    return {"text": smooth(parts, fill["T"]).replace("s's ", "s' "), "stats": stats, "keys": [b.key for b in sorted(chosen, key=lambda b: -b.pri)]}


def bestworst(factors, v, beats=()):
    """A closing beat for a middling game: what went best and worst.
    factors: [(percentile, "doing this well" phrase, stat), ...]"""
    said = {s["l"] for b in beats if b for s in b.stats}
    f = sorted([x for x in factors if ok(x[0]) and x[2] and x[2]["l"] not in said], key=lambda x: -x[0])
    if len(f) < 2:
        return None
    hi, lo = f[0], f[-1]
    if hi[0] >= 55 and lo[0] <= 45:
        return Beat("mix", 4.5, 0, (), [f"their best work came {hi[1]} and their worst {lo[1]}", f"they were better {hi[1]} than {lo[1]}",
                                        f"the good came {hi[1]}, the bad {lo[1]}", f"they did fine {hi[1]} but came up short {lo[1]}", f"what they gained {hi[1]} they gave back {lo[1]}"], [hi[2], lo[2]])
    if hi[0] >= 55:
        return Beat("mix", 4.5, 1, (), [f"their best work came {hi[1]}"], [hi[2]])
    return Beat("mix", 4.5, -1, (), [f"they came up short {lo[1]}", f"most of the trouble came {lo[1]}"], [lo[2]])


def dedupe(stats, n=6):
    out, seen = [], set()
    for s in stats:
        if s and s["l"] not in seen and len(out) < n:
            seen.add(s["l"])
            out.append(s)
    return out


def names(t, o, nick=None, onick=None):
    """Fill values for the team and its opponent ("the Hawks", "the Heat")."""
    return {"T": t, "Ts": poss(t), "O": o, "Os": poss(o), "N": nick or t, "ON": onick or o}


# --- game previews: a team's strengths and weaknesses against this opponent ---------
# An item is one unit of the team set against the opponent's answer to it. The
# phrases are verb phrases that fit any plural subject ("shoot the three well"):
#   good / bad      the unit when it's a strength / a weakness
#   vgood / vbad    the opponent's side of it, likewise
#   noun            its plain name
#   edge / risk     a sentence for what follows if the matchup helps / hurts
#   r, ro, n        ranks of the unit and of the opponent's unit, of n
#   stats           [mine, theirs]
PV_EDGE = ["{T} {g}, and {O} {ob}. {Edge}", "{T} {g}. {cO} {ob}, so this is where they can do some damage", "{O} {ob}, which suits {T} just fine, because they {g}",
           "The best thing {T} have going for them is that they {g}, and {O} {ob}", "Here's the matchup to circle: {T} {g}, while {O} {ob}. {Edge}", "{T} {g}. That should travel well against a team like {O}, who {ob}"]
PV_CLASH = ["{T} {g}, but {O} {og}, so something has to give", "Strength meets strength here. {cT} {g}, and {O} {og}", "{T} {g}. The catch is that {O} {og}",
            "{T} {g}, though it'll be harder than usual against {O}, who {og}"]
PV_EVEN = ["{T} {g}, and there's nothing about {O} that says they can take it away", "{T} {g}. {cO} are about average on the other side of it", "Look for {T} to lean on what they do best: they {g}",
           "It starts with this for {T}: they {g}", "{T} {g}, and {O} have been neither good nor bad at stopping that"]
PV_ALSO = ["{T} also {g2}", "{T} {g2}, too", "On top of that, {T} {g2}"]
PV_NOTHING = ["{T} don't have one thing they do better than everyone else, though {n1} and {n2} have been their better areas", "There's no obvious hammer for {T} to swing. The closest things are {n1} and {n2}",
              "{T} win by committee more than by any single strength, with {n1} and {n2} leading the way"]
PV_RISK = ["{T} {b}, and {O} {og}. {Risk}", "{O} {og}, and that's bad news for {T}, because they {b}", "The worry for {T} is that they {b}, and {O} {og}. {Risk}",
           "{T} {b}. That's a bad habit to bring against {O}, who {og}"]
PV_SAFE = ["{T} {b}, but {O} {ob}, so it may not cost them", "{T} {b}. Luckily for them, {O} {ob}", "Another opponent might make {T} pay for this: they {b}. {cO} {ob}, so it could go unpunished"]
PV_TEST = ["{T} {b}. {cO} aren't especially built to punish it, but it's worth watching", "If it goes wrong for {T}, it may be because they {b}", "What holds {T} back is that they {b}", "{T} {b}, which gives {O} something to work with"]
PV_WEAK2 = ["{T} also {b2}", "It doesn't help that {T} {b2}", "On top of that, {T} {b2}"]
PV_SOLID = ["There isn't much to pick at with {T}. The closest thing to a weak spot is {n1}", "{T} don't give opponents an obvious way in, though {n1} has been the least of their strengths", "You have to squint to find a hole in {T}, but {n1} would be the place to look"]


def preview_text(T, O, strong, weak, best, worst, v):
    """strong / weak: up to two items each (most telling first); best (two
    items) / worst (one): fallbacks for a team with no real strength or
    weakness."""
    base = {**names(T, O), "cT": cap(T), "cO": cap(O)}
    say = lambda opts, **kw: v.pick(opts).format(**base, **kw)
    def side(items, up):
        x = items[0]
        n = x["n"]
        hot, cold = x["ro"] <= n / 3, x["ro"] > n * 2 / 3
        mine = v.pick(x["good" if up else "bad"])
        kw = {"g": mine, "b": mine, "og": v.pick(x["vgood"]), "ob": v.pick(x["vbad"]), "Edge": cap(v.pick(x["edge"])), "Risk": cap(v.pick(x["risk"]))}
        out = [say((PV_EDGE if cold else PV_CLASH if hot else PV_EVEN) if up else (PV_RISK if hot else PV_SAFE if cold else PV_TEST), **kw)]
        if len(items) > 1:
            y = v.pick(items[1]["good" if up else "bad"])
            out.append(say(PV_ALSO if up else PV_WEAK2, g2=y, b2=y))
        return out, [z for y in items for z in y["stats"]]
    if strong:
        s, ss = side(strong[:2], True)
    else:
        s, ss = [say(PV_NOTHING, n1=best[0]["noun"], n2=best[1]["noun"])], [z for y in best for z in y["stats"]]
    if weak:
        w, ws = side(weak[:2], False)
    else:
        w, ws = [say(PV_SOLID, n1=worst["noun"])], worst["stats"]
    return {"strengths": {"text": smooth(s, T), "stats": tagged(ss)}, "weaknesses": {"text": smooth(w, T), "stats": tagged(ws)}}


def tagged(stats, n=4):
    """Drop repeats where the label and the team are both the same."""
    out, seen = [], set()
    for s in stats:
        if s and (s["l"], s.get("t")) not in seen and len(out) < n:
            seen.add((s["l"], s.get("t")))
            out.append(s)
    return out
