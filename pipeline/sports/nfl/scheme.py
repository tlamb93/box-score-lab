"""How each team plays, for the "Scheme & Strategy" section of game previews:
formations and personnel, offensive identity, the head coach's fourth downs,
and what the defense plays in coverage.

Sources, by how current they are:

* Formations, motion, play action, blitzes and boxes: FTN charting, published
  through nflverse during the season (FTN Data, CC-BY-SA 4.0).
* Receivers, tight ends and backs on the field: nflverse snap counts, weekly.
* Personnel groupings and coverage by play: nflverse participation data, which
  comes out only after a season ends. Until then the previews show last
  season's, labelled as such. (Several stats sites publish them during the
  season, but their terms rule out automated collection.)
"""
import pandas as pd

from prose import Voice, cap, listing
from . import fetch, fourth
from .team_stats import scrimmage

COVERAGES = [("Cover 0", ["COVER_0"]), ("Cover 1", ["COVER_1"]), ("Cover 2", ["COVER_2"]), ("2-Man", ["2_MAN"]), ("Cover 3", ["COVER_3"]),
             ("Cover 4", ["COVER_4"]), ("Cover 6", ["COVER_6"]), ("Cover 9", ["COVER_9"])]
LIVE = (0.05, 0.95)     # win probability kept for fourth downs: outside it the score makes the call
NEUTRAL = (0.20, 0.80)  # for pass rate on early downs and pace
CLEAR = 0.3             # expected points between the best and next-best choice that make a call clear


# --- offense ------------------------------------------------------------------
BACKS = {0: "empty", 1: "1 back", 2: "2 backs"}
SPOT = {"S": "Shotgun", "U": "Under center", "P": "Pistol"}


def _formations(p):
    q = p[p["qb_location"].isin(list(SPOT)) & p["n_offense_backfield"].notna()].copy()
    q["form"] = q["qb_location"].map(SPOT) + ", " + q["n_offense_backfield"].astype(int).map(lambda n: BACKS.get(n, "3+ backs"))
    n = q.groupby("posteam").size()
    g = q.groupby(["posteam", "form"]).agg(n=("epa", "size"), epa=("epa", "mean"), pas=("pass", "mean")).reset_index()
    g["share"] = g["n"] / g["posteam"].map(n)
    lg = q["form"].value_counts(normalize=True)
    return {t: [{"l": r.form, "v": r.share, "lg": lg[r.form], "epa": r.epa, "pass": r.pas} for r in d.sort_values("n", ascending=False).head(5).itertuples()]
            for t, d in g.groupby("posteam")}


def _personnel_label(code):
    rb, te = int(code[0]), int(code[1])
    return f"{code} ({rb} RB, {te} TE, {max(0, 5 - rb - te)} WR)"


def _personnel_from_plays(part, p):
    m = p.merge(part[["game_id", "play_id", "offense_personnel"]], on=["game_id", "play_id"])
    s = m["offense_personnel"].fillna("")
    num = lambda pos: s.str.extract(rf"(\d+) {pos}\b")[0].fillna(0).astype(int)
    m["personnel"] = (num("RB") + num("FB")).astype(str) + num("TE").astype(str)
    m = m[s.str.contains("QB")]
    return m.groupby(["posteam", "personnel"]).size().rename("plays").reset_index().rename(columns={"posteam": "team"})


def _personnel(df):
    g = df
    tot = g.groupby("team")["plays"].sum()
    lg = g.groupby("personnel")["plays"].sum() / g["plays"].sum()
    out = {}
    for t, d in g.groupby("team"):
        d = d.sort_values("plays", ascending=False)
        rows = [{"l": _personnel_label(r.personnel), "v": r.plays / tot[t], "lg": lg[r.personnel]} for r in d.itertuples() if r.plays / tot[t] >= .02][:5]
        rest = 1 - sum(r["v"] for r in rows)
        if rest >= .01:
            rows.append({"l": "Everything else", "v": rest, "lg": None})
        out[t] = rows
    return out


def _onfield(snaps):
    """Receivers, tight ends and backs on the field on an average snap."""
    q = snaps[(snaps["offense_snaps"] > 0) & (snaps["offense_pct"] > 0)].copy()
    q["all"] = q["offense_snaps"] / q["offense_pct"]
    # the share is rounded to a hundredth, so the busiest players give the best team total
    total = q.sort_values("offense_snaps").groupby(["team", "game_id"])["all"].last().groupby("team").sum()
    group = q["position"].map({"WR": "wr", "TE": "te", "RB": "rb", "HB": "rb", "FB": "rb"})
    n = q["offense_snaps"].groupby([q["team"], group]).sum().unstack()
    return n.div(total, axis=0)


def _pace(p):
    """Seconds of game clock from one snap to the next in the same drive."""
    q = p.sort_values(["game_id", "play_id"])
    nxt = q.groupby(["game_id", "posteam", "fixed_drive"])["game_seconds_remaining"].shift(-1)
    gap = q["game_seconds_remaining"] - nxt
    ok = q["wp"].between(*NEUTRAL) & (q["half_seconds_remaining"] > 120) & gap.between(5, 60)
    return gap[ok].groupby(q["posteam"][ok]).mean()


OFFENSE = [  # key, label, format
    ("proe", "Pass rate over expected", "signedpct1"), ("early", "Pass rate, early downs, close game", "pct"),
    ("gun", "Shotgun or pistol", "pct"), ("pa", "Play action (of dropbacks)", "pct"),
    ("motion", "Motion", "pct"), ("rpo", "Run-pass options", "pct"), ("screen", "Screens (of passes)", "pct"),
    ("adot", "Average throw depth", "num1"), ("deep", "Throws of 20+ air yards", "pct"),
    ("nohud", "No huddle", "pct"), ("pace", "Seconds between plays", "num1")]
ONFIELD = [("wr", "Wide receivers on the field", "num2"), ("te", "Tight ends on the field", "num2"), ("rb", "Running backs and fullbacks on the field", "num2")]
DEFENSE = [("blitz", "Blitz rate (of dropbacks)", "pct"), ("rush", "Average pass rushers", "num1"),
           ("heavy", "8+ in the box against runs", "pct"), ("light", "6 or fewer in the box against runs", "pct")]


def _tendencies(p, f):
    t = p["posteam"]
    rate = lambda num, mask, by=t: num[mask].astype(float).groupby(by[mask]).mean()
    charted = f["qb_location"].isin(list(SPOT))
    drop, att = (p["qb_dropback"] == 1) & charted, p["air_yards"].notna() & (p["pass_attempt"] == 1)
    early = p["down"].isin([1, 2]) & p["wp"].between(*NEUTRAL) & (p["half_seconds_remaining"] > 120)
    off = pd.DataFrame({
        "proe": p["pass_oe"].groupby(t).mean(),
        "early": rate(p["pass"], early), "gun": rate(f["qb_location"].isin(["S", "P"]), charted),
        "pa": rate(f["is_play_action"] == True, drop), "motion": rate(f["is_motion"] == True, charted),  # noqa: E712
        "rpo": rate(f["is_rpo"] == True, charted), "screen": rate(f["is_screen_pass"] == True, att & charted),  # noqa: E712
        "adot": rate(p["air_yards"], att), "deep": rate(p["air_yards"] >= 20, att),
        "nohud": rate(p["no_huddle"] == 1, charted), "pace": _pace(p)})
    d = p["defteam"]
    run = charted & (p["rush"] == 1) & (f["n_defense_box"] > 0)
    rushers = drop & f["n_pass_rushers"].between(2, 8)
    de = pd.DataFrame({"blitz": rate(f["n_blitzers"] > 0, rushers, d), "rush": rate(f["n_pass_rushers"], rushers, d),
                       "heavy": rate(f["n_defense_box"] >= 8, run, d), "light": rate(f["n_defense_box"] <= 6, run, d)})
    return off, de


def _rows(df, cat, t):
    """Each stat with the league average and rank, 1 = highest (not best)."""
    return [{"k": k, "l": l, "f": f, "v": df.at[t, k], "lg": df[k].mean(), "r": int(df[k].rank(ascending=False, method="min")[t])}
            for k, l, f in cat if k in df and t in df.index and pd.notna(df.at[t, k])]


def _identity(name, rows, field, v):
    """Two to four sentences on what the offense is trying to do."""
    R = {r["k"]: r["r"] for r in rows + field}
    hi, lo = lambda k, n=7: R.get(k, 16) <= n, lambda k, n=7: R.get(k, 16) >= 33 - n
    The = cap(name)
    if hi("proe", 8):
        s = [v.pick([f"{The} are a pass-first offense, throwing more than the situation calls for", f"{The} want the ball in the quarterback's hands and throw more than most teams would"])]
    elif lo("proe", 8):
        s = [v.pick([f"{The} are a run-first offense, handing it off in spots where most teams throw", f"{The} build the offense around the run and keep at it when others would pass"])]
    else:
        s = [v.pick([f"{The} keep a normal balance of run and pass for the situations they face", f"{The} don't lean far toward the run or the pass"])]
    look = []
    if hi("gun"):
        look.append("work mostly from the shotgun")
    elif lo("gun"):
        look.append("go under center more than most")
    more = [w for k, w in (("wr", "receivers"), ("te", "tight ends"), ("rb", "backs")) if hi(k)]
    if more:
        look.append(f"put more {listing(more)} on the field than most teams")
    if look:
        s.append("They " + listing(look))
    tools = [w for k, w in (("motion", "motion"), ("pa", "play action"), ("rpo", "run-pass options"), ("screen", "screens")) if hi(k)]
    few = [w for k, w in (("motion", "motion"), ("pa", "play action"), ("rpo", "run-pass options"), ("screen", "screens")) if lo(k)]
    if tools:
        s.append(f"Expect plenty of {listing(tools)}" + (f", but not much {listing(few[:1])}" if few and few[0] != "screens" and few[0] != "run-pass options" else ""))
    elif few:
        s.append(f"They rarely lean on {listing(few).replace(' and ', ' or ')}")
    tail = []
    if hi("adot") or hi("deep", 5):
        tail.append("the throws go downfield")
    elif lo("adot"):
        tail.append("most throws are short")
    if lo("pace", 6):
        tail.append("they play fast")
    elif hi("pace", 6):
        tail.append("they take their time between snaps")
    if tail:
        s.append(cap(listing(tail)))
    return ". ".join(s) + "."


# --- fourth downs ---------------------------------------------------------------
def _fourth_plays(pbp, model):
    """Every fourth-down decision that the score and clock didn't make: win
    probability between 5% and 95%, not the last five minutes or overtime, not the
    last minute of the first half."""
    q = pbp[(pbp["down"] == 4) & pbp["play_type"].isin(list(fourth.CHOICE)) & pbp["yardline_100"].notna() & pbp["wp"].between(*LIVE)]
    q = q[(q["qtr"] <= 4) & ~((q["qtr"] == 4) & (q["game_seconds_remaining"] <= 300)) & ~((q["qtr"] == 2) & (q["half_seconds_remaining"] <= 60))]
    rows = []
    for r in q.itertuples():
        o = fourth.options(model, r.yardline_100, r.ydstogo)
        val = {k: o[k] for k in ("go", "fg", "punt") if k in o}
        ch = fourth.CHOICE[r.play_type]
        if ch not in val or len(val) < 2:
            continue
        kick = max(x for k, x in val.items() if k != "go")
        rows.append({"team": r.posteam, "opp": r.defteam, "coach": r.home_coach if r.posteam == r.home_team else r.away_coach,
                     "game": r.game_id, "week": int(r.week), "choice": ch, "go": ch == "go",
                     "edge": val["go"] - kick, "lost": max(val.values()) - val[ch], "right": val[ch] >= max(val.values()) - 1e-9,
                     "conv": ch == "go" and (r.first_down == 1 or r.touchdown == 1), "togo": int(r.ydstogo), "yl": int(r.yardline_100), "goal": r.goal_to_go == 1, "spot": r.yrdln})
    d = pd.DataFrame(rows)
    # how often the league goes for it at that distance and part of the field
    d["_t"] = pd.cut(d["togo"], [0, 1, 2, 3, 5, 9, 99], labels=False)
    d["_z"] = pd.cut(d["yl"], [0, 10, 30, 40, 60, 100], labels=False)
    base = d.groupby("_t")["go"].transform("mean")
    g = d.groupby(["_t", "_z"])["go"]
    d["xgo"] = (g.transform("sum") + 8 * base) / (g.transform("size") + 8)
    return d


FOURTH = [  # key, label, format, direction (0: a style, neither is better)
    ("go", "Goes for it", "pct", 0), ("over", "Go rate vs. a typical coach in the same spots", "signedpct1", 0),
    ("should", "Goes when the model clearly says go", "pct", 1), ("right", "Picks the model's best choice", "pct", 1),
    ("lost", "Expected points lost per 4th down", "num2", -1)]


def _fourth(d, coach):
    """Fourth downs under each team's current head coach."""
    d = d[d["coach"] == d["team"].map(coach)]
    g = d.groupby("team")
    clear = d[d["edge"] >= CLEAR].groupby("team")["go"]
    T = pd.DataFrame({"n": g.size(), "games": g["game"].nunique(), "went": g["go"].sum(), "conv": g["conv"].sum(), "go": g["go"].mean(),
                      "over": (g["go"].mean() - g["xgo"].mean()) * 100, "right": g["right"].mean(), "lost": g["lost"].mean(),
                      "should": clear.mean(), "should_n": clear.size(), "should_go": clear.sum()})
    n, out = len(T), {}
    ranks = {k: (T[k] if s >= 0 else -T[k]).rank(ascending=False, method="min") for k, _, _, s in FOURTH}
    for t, r in T.iterrows():
        rows = []
        for k, l, f, s in FOURTH:
            if pd.isna(r[k]):
                continue
            c = {"k": k, "l": l, "f": f, "v": r[k], "lg": T[k].mean(), "r": int(ranks[k][t])}
            if s:
                c["p"] = round((n - c["r"]) / max(1, n - 1) * 100)
            if k in ("go", "should"):
                c["of"] = [int(r["went"]), int(r["n"])] if k == "go" else [int(r["should_go"]), int(r["should_n"])]
            rows.append(c)
        ag, q = ranks["over"][t], ranks["lost"][t]
        style = "Very aggressive" if ag <= 5 else "Aggressive" if ag <= 11 else "About average" if ag <= n - 11 else "Conservative" if ag <= n - 5 else "Very conservative"
        grade = "Among the best" if q <= 6 else "Good" if q <= 12 else "Average" if q <= n - 12 else "Below average" if q <= n - 6 else "Among the worst"
        w = d[d["team"] == t].nlargest(1, "lost").iloc[0]
        did = {"go": "went for it", "fg": "tried a field goal", "punt": "punted"}[w["choice"]]
        out[t] = {"coach": coach[t], "games": int(r["games"]), "style": style, "grade": grade, "rows": rows, "conv": [int(r["conv"]), int(r["went"])],
                  "worst": {"game": w["game"], "week": int(w["week"]), "opp": w["opp"], "lost": w["lost"],
                            "text": f"{did} on 4th and {'goal' if w['goal'] else w['togo']} at {w['spot']}"} if w["lost"] >= .3 else None}
    return out


# --- coverage --------------------------------------------------------------------
def _coverage_from_plays(part, p):
    m = p[p["qb_dropback"] == 1].merge(part[["game_id", "play_id", "defense_man_zone_type", "defense_coverage_type"]], on=["game_id", "play_id"])
    m = m[m["defense_man_zone_type"].isin(["MAN_COVERAGE", "ZONE_COVERAGE"])]
    man = (m["defense_man_zone_type"] == "MAN_COVERAGE").astype(float)
    lgman, n = man.mean(), len(m)
    out = {}
    for t, d in m.groupby("defteam"):
        mt = man[d.index].mean()
        types = [{"l": l, "v": d["defense_coverage_type"].isin(ks).mean(), "lg": m["defense_coverage_type"].isin(ks).sum() / n} for l, ks in COVERAGES]
        out[t] = {"split": [{"l": "Man", "v": mt, "lg": lgman}, {"l": "Zone", "v": 1 - mt, "lg": 1 - lgman}],
                  "types": sorted(types, key=lambda x: -x["v"])}
    return out


# --- all of it -------------------------------------------------------------------
def build(season, pbp, sched, model, names, cache_dir, refresh=False):
    """{"teams": {team: {"off", "fourth", "def"}}, "src": {...}} for the previews."""
    p = scrimmage(pbp)
    ftn = fetch.ftn(season, cache_dir, refresh)
    if ftn is None:
        return None
    f = p[["game_id", "play_id"]].merge(ftn, on=["game_id", "play_id"], how="left").set_index(p.index)
    p = p.join(f[["qb_location", "n_offense_backfield"]])
    forms, (off, de) = _formations(p), _tendencies(p, f)
    charted = int(p.loc[f["qb_location"].notna(), "week"].max())
    src = {"through": charted}

    snaps = fetch.snaps(season, cache_dir)
    field = _onfield(snaps) if snaps is not None else pd.DataFrame()

    # this season's groupings and coverages once they are out, last season's until then
    part, plays, year = fetch.participation_scheme(season, cache_dir, refresh), p, season
    if part is None:
        year = season - 1
        part, lp = fetch.participation_scheme(year, cache_dir), fetch.pbp(year, cache_dir)
        plays = scrimmage(lp[lp["season_type"] == "REG"]) if part is not None and lp is not None else None
    have = part is not None and plays is not None
    pers = _personnel(_personnel_from_plays(part, plays)) if have else {}
    cov = _coverage_from_plays(part, plays) if have else {}
    src["year"] = year

    # the head coach now is the one listed for the team's next game
    s = sched.sort_values(["week", "gameday"])
    coach, before = {}, {}
    for r in s[s["home_score"].notna()].itertuples():
        coach[r.home_team], coach[r.away_team] = r.home_coach, r.away_coach
    ahead = s[s["home_score"].isna()]
    for r in ahead.iloc[::-1].itertuples():
        for t, c in ((r.home_team, r.home_coach), (r.away_team, r.away_coach)):
            if isinstance(c, str):
                coach[t] = c
    lp = fetch.schedule(cache_dir)
    for r in lp[(lp["season"] == season - 1) & lp["home_score"].notna()].sort_values("week").itertuples():
        before[r.home_team], before[r.away_team] = r.home_coach, r.away_coach
    d4 = _fourth(_fourth_plays(pbp, model), coach) if model else {}

    teams = {}
    for t in sorted(off.index):
        rows = _rows(off, OFFENSE, t)
        fr = _rows(field, ONFIELD, t)
        teams[t] = {"off": {"text": _identity("the " + names[t], rows, fr, Voice(t + "scheme")),
                            "rows": rows, "field": fr, "forms": forms.get(t), "pers": pers.get(t)},
                    "fourth": d4.get(t),
                    "def": {"rows": _rows(de, DEFENSE, t), **(cov.get(t) or {})},
                    "new_coach": year != season and before.get(t) != coach.get(t)}
    return {"season": season, "src": src, "teams": teams}
