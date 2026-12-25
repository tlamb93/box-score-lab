"""Turn cfbfastR play-by-play into the nflverse-shaped frame the football
engine (sports.nfl) reads.

cfbfastR has EPA, success, win probability, drives and the player on most
plays, but not everything nflverse has. What the play text gives back:

* Air yards: the text gives the catch spot ("caught at FIU48"), the spot an
  incomplete pass was thrown to ("thrown to CLT16") and where a pass was
  intercepted. Each team's field-spot code ("FIU", "Mizzou") is learned per
  game from where plays ended, so a spot can be put on the right side of the
  50. Air yards = line of scrimmage to that spot; YAC = yards gained less
  air yards.
* Targets on incompletions: the intended receiver ("to #4 J.Richardson") is
  matched to the same jersey and name on that team's catches.
* Shotgun: the formation is written at the start of most plays.
* Penalties: "PENALTY <team code> ..." with the yards, skipping declined and
  offsetting flags.

Not available: QB hits, pressures (only some hurries are written), and
scrambles (college data records a scramble as a run).
"""
import re

import numpy as np
import pandas as pd

SPOT = r"[`]?([A-Za-z&\.']*) ?(\d{1,2})\b"
END_RE = re.compile(r"to the " + SPOT)
AIR_RE = re.compile(r"(?:caught at|thrown to|intercepted by #\d+ [^ ]+(?: [A-Z][a-z]*\.?)? at) " + SPOT)
TGT_RE = re.compile(r" to (#\d+ [A-Z][\w\.'\-]+)")
WHO = r"(#\d+ [A-Z][\w\.'’\-]+(?:,? (?!PENALTY|1ST)[A-Z][\w\.'’\-]*){0,3})"  # "#7 C.Del Rio-Wilson", "#3 M.Van Buren Jr."
PASS_RE = re.compile(WHO + r" (?:pass|sacked) ")
CATCH_RE = re.compile(r" to " + WHO)
RUN_RE = re.compile(WHO + r" rush ")
DIR_RE = re.compile(r"\b(short|deep) (left|middle|right)\b")
PEN_RE = re.compile(r"PENALTY ([A-Za-z&\.']+) (.+?) (\d+) yards? from")
FUM_RE = re.compile(r"recovered by ([A-Za-z&\.']+)")
OLD_PEN_RE = re.compile(r"([A-Z][A-Za-z&\.' \-]*?) Penalty, ([^()]*?)(?: \(([^)]*)\))?(?: to the| declined|$| \w)")
OLD_TGT_RE = re.compile(r"pass (?:in)?complete to ([A-Z][^,]*?)(?:,| broken| for |$)")


def code_of(abbr):
    return re.sub(r"[^A-Za-z]", "", str(abbr)).upper()


def team_codes(info):
    return {r.school: code_of(r.abbreviation) for r in info.itertuples()}


def _sort(p):
    return p.sort_values(["game_id", "game_play_number", "id_play"], kind="stable").reset_index(drop=True)


def _token_map(p):
    """(game_id, spot code) -> school whose side of the field the code names."""
    m = p[((p["rush"] == 1) | (p["pass"] == 1)) & p["yards_gained"].notna() & p["yards_to_goal"].notna()]
    x = m["play_text"].fillna("").str.extract(END_RE)
    x.columns = ["tok", "n"]
    x["n"] = pd.to_numeric(x["n"], errors="coerce")
    end = m["yards_to_goal"] - m["yards_gained"]
    ok = x["tok"].fillna("").str.len().gt(0) & x["n"].notna() & (x["n"] != 50)
    d = pd.DataFrame({"game_id": m["game_id"], "tok": x["tok"],
                      "side": np.where(x["n"] == end, "def", np.where(100 - x["n"] == end, "off", None)),
                      "off": m["pos_team"], "dfn": m["def_pos_team"]})[ok]
    d = d[d["side"].notna()]
    d["team"] = np.where(d["side"] == "def", d["dfn"], d["off"])
    votes = d.groupby(["game_id", "tok", "team"]).size().reset_index(name="n")
    votes = votes.sort_values("n", ascending=False).drop_duplicates(["game_id", "tok"])
    return {(g, t): s for g, t, s in zip(votes["game_id"], votes["tok"], votes["team"])}


def _spot_ytg(game, tok, n, off, dfn, tokmap):
    """Yards to the offense's goal line for a text spot."""
    if pd.isna(n):
        return np.nan
    n = float(n)
    if n == 50:
        return 50.0
    team = tokmap.get((game, tok))
    if team == dfn:
        return n
    if team == off:
        return 100 - n
    return np.nan


TRY_RE = re.compile(r"#\d+ [^#]*?(?:kick|pass|rush) attempt")
YDS_RE = r"for (?:loss of )?(\d+) yards?( loss)?"


def _squad(p):
    """Every offensive name the feed gives an id: team and name, written both
    "Carlos Del Rio-Wilson" and "C.Del Rio-Wilson" -> (id, full name).
    Short names two teammates share are left out."""
    cols = ["completion", "incompletion", "interception_thrown", "sack_taken", "rush", "reception", "target", "fumble", "touchdown"]
    d = pd.concat([p[["pos_team", f"{c}_player_id", f"{c}_player"]].set_axis(["t", "id", "nm"], axis=1) for c in cols]).dropna()
    d = d.groupby(["t", "id"], as_index=False)["nm"].first()
    first = d["nm"].str.split(" ", n=1)
    short = d.assign(key=first.str[0].str[0] + "." + first.str[1].fillna(""))
    d = pd.concat([d.assign(key=d["nm"]), short]).drop_duplicates(["t", "id", "key"])
    return d[~d.duplicated(["t", "key"], keep=False)].set_index(["t", "key"])


def _named(squad, team, name):
    hit = squad.reindex(pd.MultiIndex.from_arrays([team, name]))
    return hit["id"].to_numpy(), hit["nm"].to_numpy()


def _rulings(p):
    """Undo results the feed credits but the officials took away.

    After a replay reversal the text gives the final call and then "(Original
    Play: ...)", and a score lost to a flag reads "TOUCHDOWN nullified by
    penalty", but the feed's touchdown flag, completion and EPA can still be
    the original play's. (Plays wiped out entirely are typed "Penalty" and
    were never counted. The yards the feed gives a nullified touchdown are the
    official ones, up to the spot of the foul.)"""
    txt = p["play_text"].fillna("")
    review = txt.str.contains("(Original Play", regex=False)
    final = txt.str.split("(Original Play", regex=False).str[0].str.strip()
    play = final.map(lambda t: TRY_RE.split(t)[0])  # without the extra-point try
    scrim = (p["rush"] == 1) | (p["pass"] == 1)
    p["play_text"] = final.where(review, p["play_text"])
    # wiped-out plays aren't counted as a run or a pass, but some keep the interception, sack or fumble
    wiped = ~scrim & play.str.contains("NO PLAY")
    p.loc[wiped, ["int", "sack", "fumble_vec"]] = 0
    nullified = play.str.contains("TOUCHDOWN nullified")
    lost_td = scrim & ((p["pass_td"] == 1) | (p["rush_td"] == 1)) & (nullified | (review & ~play.str.contains("TOUCHDOWN")))
    p.loc[lost_td, ["pass_td", "rush_td"]] = 0
    inc = scrim & review & play.str.contains("pass incomplete")
    p.loc[inc & (p["completion"] == 1), "completion"] = 0
    p.loc[inc, "yards_gained"] = 0
    p.loc[scrim & review & ~play.str.contains("fumble", case=False), "fumble_vec"] = 0
    # the final call's yards, where the text is plain about them
    plain = scrim & review & ~inc & ~play.str.contains("intercepted|sacked|fumble|PENALTY|TOUCHDOWN", case=False)
    y = play.where(plain).str.extract(YDS_RE)
    yards = pd.to_numeric(y[0]) * np.where(y[1].notna(), -1, 1)
    p["yards_gained"] = yards.where(yards.notna(), p["yards_gained"])
    # the feed's EPA for a lost touchdown still has the seven points: use the next snap's value
    real = ~p["play_type"].fillna("").str.contains("Timeout|End|Kickoff") & p["ep_before"].notna()
    half = [p["game_id"], p["period"].clip(upper=5).map({1: 1, 2: 1, 3: 2, 4: 2, 5: 3})]
    nxt = p["ep_before"].where(real).groupby(half).bfill().groupby(half).shift(-1)
    team = p["pos_team"].where(real).groupby(half).bfill().groupby(half).shift(-1)
    value = np.where(team == p["pos_team"], nxt, -nxt)
    p["lost_td"] = lost_td
    p.loc[lost_td, "EPA"] = (pd.Series(value, index=p.index).fillna(0) - p["ep_before"])[lost_td]
    return p


def adapt(raw, sched_ids, codes, season, finals):
    """raw: cfbfastR pbp for one season. sched_ids: ESPN ids -> (week, type).
    finals: ESPN ids -> (home, away) final score."""
    p = raw[raw["game_id"].isin(sched_ids)].copy()
    p = p[p["pos_team"].notna()]
    p = _rulings(_sort(p))
    tokmap = _token_map(p)
    # Early in 2025 the feed used a plainer text with no spots, jersey
    # numbers or formation; those games get no air yards or shotgun flag.
    sc_ = (p["rush"] == 1) | (p["pass"] == 1)
    rich = p[sc_]["play_text"].fillna("").str.contains("#").groupby(p.loc[sc_, "game_id"]).mean() > 0.5
    rich = p["game_id"].map(rich).fillna(False).astype(bool)
    code = lambda s: codes.get(s) or code_of(s)[:6]

    out = pd.DataFrame(index=p.index)
    wk = p["game_id"].map(lambda g: sched_ids[g][0])
    post = p["game_id"].map(lambda g: sched_ids[g][1] == "POST")
    out["season"] = season
    out["season_type"] = np.where(post, "POST", "REG")
    out["week"] = wk.astype(int)
    out["espn_id"] = p["game_id"]
    out["game_id"] = [f"{season}_{w:02d}_{g}" for w, g in zip(out["week"], p["game_id"])]
    out["play_id"] = np.arange(len(p))
    out["posteam"] = p["pos_team"].map(code)
    out["defteam"] = p["def_pos_team"].map(code)
    out["home_team"] = p["home"].map(code)
    out["away_team"] = p["away"].map(code)
    out["posteam_school"] = p["pos_team"]
    out["defteam_school"] = p["def_pos_team"]
    out["desc"] = p["play_text"]
    pt = p["play_type"].fillna("")
    passf = p["pass"].fillna(0).astype(int)
    rushf = p["rush"].fillna(0).astype(int)
    two = pt.str.startswith("Two Point")
    passf[two] = 0
    rushf[two] = 0
    out["pass"] = passf
    out["rush"] = rushf
    out["two_point_attempt"] = two.astype(int)
    kick = pt.str.contains("Kickoff")
    punt = pt.str.contains("Punt")
    fg = pt.str.contains("Field Goal")
    out["play_type"] = np.select(
        [passf == 1, rushf == 1, kick, punt, fg, pt == "Penalty"],
        ["pass", "run", "kickoff", "punt", "field_goal", "no_play"], default=None)
    out["special"] = (kick | punt | fg).astype(int)
    out["down"] = p["down"].where(p["down"].between(1, 4))
    out["ydstogo"] = p["distance"]
    out["yardline_100"] = p["yards_to_goal"]
    out["goal_to_go"] = p["Goal_To_Go"].fillna(False).astype(int)
    out["yards_gained"] = p["yards_gained"]
    out["epa"] = p["EPA"]
    out["qb_epa"] = p["EPA"]
    out["ep"] = p["ep_before"]
    out["qtr"] = p["period"]
    secs = p["clock_minutes"].fillna(0) * 60 + p["clock_seconds"].fillna(0)
    out["time"] = [f"{int(m):02d}:{int(s):02d}" for m, s in zip(p["clock_minutes"].fillna(0), p["clock_seconds"].fillna(0))]
    # College overtime has no clock: spread each OT period's plays over a
    # nominal period so charts can place them.
    ot_len = np.where(post, 900, 600)
    in_ot = p["period"] >= 5
    rank = p[in_ot].groupby(["game_id", "period"]).cumcount() + 1
    size = p[in_ot].groupby(["game_id", "period"])["period"].transform("size")
    qsr = secs.astype(float).copy()
    qsr[in_ot] = ot_len[in_ot.to_numpy()] * (1 - rank / (size + 1))
    out["quarter_seconds_remaining"] = qsr
    out["game_seconds_remaining"] = np.where(p["period"] <= 4, (4 - p["period"]) * 900 + secs, 0)

    ph = p["pos_team"] == p["home"]
    out["vegas_wp"] = p["wp_before"]
    out["vegas_home_wp"] = p["home_wp_before"]
    out["vegas_home_wpa"] = p["home_wp_after"] - p["home_wp_before"]

    # running score (the feed's score can dip for a play when plays are out
    # of order; the running maximum ignores those dips). Points for a score
    # that was taken away, or beyond the final score, never counted.
    def running(ours, theirs, side):
        v = pd.Series(np.where(ph, p[ours], p[theirs]), index=p.index).astype(float)
        most = p["game_id"].map({g: s[side] for g, s in finals.items()})
        g = v.mask(p["lost_td"] | (v > most)).groupby(p["game_id"])
        return g.cummax().groupby(p["game_id"]).ffill().fillna(0)
    hs = running("pos_team_score", "def_pos_team_score", 0)
    as_ = running("def_pos_team_score", "pos_team_score", 1)
    out["total_home_score"] = hs
    out["total_away_score"] = as_
    prev_h = hs.groupby(p["game_id"]).shift(1).fillna(0)
    prev_a = as_.groupby(p["game_id"]).shift(1).fillna(0)
    out["posteam_score"] = np.where(ph, prev_h, prev_a)
    out["posteam_score_post"] = np.where(ph, hs, as_)

    # result flags
    sack = p["sack"].fillna(0).astype(int)
    intc = p["int"].fillna(0).astype(int)
    out["sack"] = sack
    out["interception"] = intc
    out["complete_pass"] = ((p["completion"].fillna(0) == 1) & (passf == 1)).astype(int)
    out["pass_touchdown"] = ((p["pass_td"].fillna(0) == 1) & (out["complete_pass"] == 1)).astype(int)
    out["rush_touchdown"] = p["rush_td"].fillna(0).astype(int)
    out["touchdown"] = ((out["pass_touchdown"] == 1) | (out["rush_touchdown"] == 1)).astype(int)
    gained = p["yards_gained"].fillna(0)
    scrim = (passf == 1) | (rushf == 1)
    out["first_down"] = (scrim & (sack == 0) & (intc == 0) & ((gained >= p["distance"]) | (out["touchdown"] == 1))
                         & ~pt.str.contains("Fumble Recovery \\(Opponent\\)|Fumble Return")).astype(int)
    out["tackled_for_loss"] = ((rushf == 1) & (gained < 0)).astype(int)
    out["fumble"] = p["fumble_vec"].fillna(0).astype(int)
    out["fumble_forced"] = p["fumble_forced_player_id"].notna().astype(int)
    lost_scrim = pt.str.contains("Fumble Recovery \\(Opponent\\)|Fumble Return Touchdown")
    out["fumble_lost"] = (lost_scrim & scrim).astype(int)
    out["fumbled_1_team"] = out["posteam"]
    out["fumbled_1_player_id"] = p["fumble_player_id"]
    out["fumbled_2_player_id"] = None
    out["pass_defense_1_player_id"] = p["pass_breakup_player_id"]
    out["qb_hit"] = 0
    out["qb_scramble"] = 0
    out["qb_kneel"] = 0
    # special-teams fumbles: the recovering team's code names who gained it
    stf = (out["special"] == 1) & (out["fumble"] == 1)
    if stf.any():
        rec = p.loc[stf, "play_text"].fillna("").str.extract(FUM_RE)[0]
        for i, tok in rec.items():
            team = tokmap.get((p.at[i, "game_id"], tok)) if isinstance(tok, str) else None
            if team is None and isinstance(tok, str):
                team = next((s for s in (p.at[i, "pos_team"], p.at[i, "def_pos_team"]) if code(s) == code_of(tok)), None)
            if team is None:
                continue
            lost_by = p.at[i, "def_pos_team"] if team == p.at[i, "pos_team"] else p.at[i, "pos_team"]
            out.at[i, "fumble_lost"] = 1
            out.at[i, "fumbled_1_team"] = code(lost_by)

    # kicking
    out["field_goal_attempt"] = fg.astype(int)
    out["field_goal_result"] = np.select([pt == "Field Goal Good", pt.str.contains("Blocked Field Goal"), pt == "Field Goal Missed"],
                                         ["made", "blocked", "missed"], default=None)
    out["field_goal_result"] = out["field_goal_result"].where(fg)
    txt = p["play_text"].fillna("")
    td_play = out["touchdown"] == 1
    xp_try = td_play & txt.str.contains("kick", case=False) & ~txt.str.contains("nullified", case=False)
    xp_bad = txt.str.contains(r"kick (?:attempt )?(?:missed|blocked|failed|no good)|KICK MISSED|KICK BLOCKED|PAT (?:MISSED|BLOCKED)", case=False)
    out["extra_point_result"] = np.where(xp_try, np.where(xp_bad, "failed", "good"), None)
    out["kick_distance"] = np.where(fg, p["yds_fg"], np.where(punt, p["yds_punted"], np.nan))
    out["punt_attempt"] = (p["punt"].fillna(0) == 1).astype(int)
    out["return_yards"] = p["yds_punt_return"]
    out["touchback"] = p["punt_tb"].fillna(0).astype(int)

    # players
    out["passer_player_id"] = p["completion_player_id"].fillna(p["incompletion_player_id"]).fillna(
        p["interception_thrown_player_id"]).fillna(p["sack_taken_player_id"]).where(passf == 1)
    out["passer_player_name"] = p["completion_player"].fillna(p["incompletion_player"]).fillna(
        p["interception_thrown_player"]).fillna(p["sack_taken_player"]).where(passf == 1)
    out["rusher_player_id"] = p["rush_player_id"].where(rushf == 1)
    out["rusher_player_name"] = p["rush_player"].where(rushf == 1)
    squad = _squad(p)
    # plays the feed credits to nobody: match "#N Name rush" (or "pass") to that team's other plays
    for who, rx, flag in (("rusher", RUN_RE, rushf), ("passer", PASS_RE, passf)):
        pid, nm = f"{who}_player_id", f"{who}_player_name"
        name = p["play_text"].fillna("").str.extract(rx)[0]
        known = out[pid].notna() & name.notna()
        lut = pd.DataFrame({"t": p["pos_team"], "tok": name, "id": out[pid], "nm": out[nm]})[known]
        lut = lut.groupby(["t", "tok"]).agg(id=("id", lambda s: s.mode().iloc[0]), nm=("nm", "first"))
        need = out[pid].isna() & name.notna() & (flag == 1)
        key = pd.MultiIndex.from_arrays([p.loc[need, "pos_team"], name[need]])
        out.loc[need, pid] = lut["id"].reindex(key).to_numpy()
        out.loc[need, nm] = lut["nm"].reindex(key).to_numpy()
        need = out[pid].isna() & name.notna() & (flag == 1)  # never credited: the team's one player of that name
        out.loc[need, pid], out.loc[need, nm] = _named(squad, p.loc[need, "pos_team"], name[need].str.split(" ", n=1).str[1])
    # interceptions run back for a touchdown often name only the returner: credit
    # the passer when the team's passes before and after it have the same one
    lost = out["passer_player_id"].isna() & (intc == 1) & (passf == 1)
    team_game = [p["game_id"], p["pos_team"]]
    for c in ("passer_player_id", "passer_player_name"):
        g = out[c].groupby(team_game)
        before, after = g.ffill(), g.bfill()
        out[c] = out[c].mask(lost, before.where((before == after) | after.isna(), after.where(before.isna())))
    out["passer_id"] = out["passer_player_id"]
    out["rusher_id"] = out["rusher_player_id"]
    out["td_player_id"] = p["touchdown_player_id"]
    # (a catch overturned on replay has its receiver only in the text, matched below)
    rec_id = p["reception_player_id"].fillna(p["target_player_id"])
    rec_nm = p["reception_player"].fillna(p["target_player"])
    # incompletions: match "to #N Name" to that team's catches
    tok = txt.str.extract(TGT_RE)[0]
    caught = p["reception_player_id"].notna() & tok.notna()
    lut = pd.DataFrame({"t": p["pos_team"], "tok": tok, "id": p["reception_player_id"], "nm": p["reception_player"]})[caught]
    lut = lut.groupby(["t", "tok"]).agg(id=("id", lambda s: s.mode().iloc[0]), nm=("nm", "first"))
    need = rec_id.isna() & tok.notna() & (passf == 1) & (sack == 0)
    key = pd.MultiIndex.from_arrays([p.loc[need, "pos_team"], tok[need]])
    rec_id[need] = lut["id"].reindex(key).to_numpy()
    rec_nm[need] = lut["nm"].reindex(key).to_numpy()
    catch = txt.str.extract(CATCH_RE)[0].str.split(" ", n=1).str[1]
    # (older plain text: "pass complete to Full Name for ...")
    catch = catch.fillna(txt.str.extract(OLD_TGT_RE)[0].str.strip())
    need = rec_id.isna() & catch.notna() & (passf == 1) & (sack == 0)
    rec_id[need], rec_nm[need] = _named(squad, p.loc[need, "pos_team"], catch[need])
    out["receiver_player_id"] = rec_id.where((passf == 1) & (sack == 0))
    out["receiver_player_name"] = rec_nm.where((passf == 1) & (sack == 0))
    comp = out["complete_pass"] == 1
    # The feed often credits a passing touchdown to the passer, or to nobody:
    # it belongs to the receiver (and a rushing one to the runner).
    out["td_player_id"] = out["td_player_id"].mask(out["pass_touchdown"] == 1, out["receiver_player_id"]).mask(
        (out["rush_touchdown"] == 1) & (out["fumble"] == 0), out["rusher_player_id"])
    out["passing_yards"] = np.where(comp, gained, 0)
    out["receiving_yards"] = np.where(comp, gained, np.nan)
    out["rushing_yards"] = np.where(rushf == 1, gained, np.nan)

    # air yards from the text spot
    att = (passf == 1) & (sack == 0)
    sp = txt.where(att).str.extract(AIR_RE)
    sp.columns = ["tok", "n"]
    sp["n"] = pd.to_numeric(sp["n"], errors="coerce")
    ytg = np.array([_spot_ytg(g, t if isinstance(t, str) else "", n, o, d, tokmap) if a else np.nan
                    for g, t, n, o, d, a in zip(p["game_id"], sp["tok"], sp["n"], p["pos_team"], p["def_pos_team"], att)])
    air = p["yards_to_goal"].to_numpy(dtype=float) - ytg
    air = np.where((air >= -15) & (air <= 75) & rich.to_numpy(), air, np.nan)
    out["air_yards"] = air
    out["yards_after_catch"] = np.where(comp & ~np.isnan(air), gained - air, np.nan)
    d = txt.where(att).str.extract(DIR_RE)
    out["pass_length"] = d[0]
    out["pass_location"] = d[1]
    out["shotgun"] = txt.str.contains("Shotgun", case=False).astype(int)
    out["rich"] = rich.astype(int)

    # penalties
    pen = p["penalty_flag"].fillna(False).astype(bool)
    out["penalty"] = 0
    out["penalty_team"] = None
    out["penalty_yards"] = 0.0
    schools = {}
    for i in p.index[pen]:
        if "PENALTY" not in txt[i]:  # plain text: "<School> Penalty, <foul> (...)"
            for team_, desc, extra in OLD_PEN_RE.findall(txt[i]):
                d_ = (desc + " " + (extra or "")).lower()
                if "declined" in d_ or "offsetting" in d_ or "declined" in txt[i][txt[i].find(team_ + " Penalty"):][:120].lower():
                    continue
                team_ = team_.strip()
                team = next((s_ for s_ in (p.at[i, "pos_team"], p.at[i, "def_pos_team"]) if team_.endswith(str(s_))), None)
                if team is None:
                    continue
                out.at[i, "penalty"] = 1
                out.at[i, "penalty_team"] = code(team)
                out.at[i, "penalty_yards"] = abs(float(p.at[i, "yds_penalty"])) if pd.notna(p.at[i, "yds_penalty"]) else 0.0
                break
            continue
        for tok_, desc, yds in PEN_RE.findall(txt[i]):
            if "declined" in desc.lower() or "offsetting" in desc.lower():
                continue
            team = tokmap.get((p.at[i, "game_id"], tok_))
            if team is None:
                team = next((s for s in (p.at[i, "pos_team"], p.at[i, "def_pos_team"])
                             if code(s) == code_of(tok_) or code_of(s) == code_of(tok_) or str(s).upper().startswith(tok_.upper())), None)
            if team is None:
                continue
            out.at[i, "penalty"] = 1
            out.at[i, "penalty_team"] = code(team)
            out.at[i, "penalty_yards"] = float(yds)
            break

    # drives and series
    out["fixed_drive"] = p["drive_number"]
    out["drive_first_downs"] = out.groupby(["game_id", "fixed_drive"])["first_down"].transform("sum")
    dpts = (out["posteam_score_post"] - out["posteam_score"]).clip(lower=0)
    off_pts = dpts.where(out["play_type"] != "kickoff", 0).groupby([out["game_id"], out["fixed_drive"]]).transform("sum")
    has_punt = (out["play_type"] == "punt").groupby([out["game_id"], out["fixed_drive"]]).transform("max")
    out["fixed_drive_result"] = np.select([off_pts >= 6, off_pts >= 3, has_punt.astype(bool)], ["Touchdown", "Field goal", "Punt"],
                                          default=p["drive_result"].fillna("").str.title())
    sc = out[scrim & out["down"].notna()]
    new = (sc["down"] == 1) | (sc["posteam"] != sc.groupby("game_id")["posteam"].shift(1)) | \
          (sc["fixed_drive"] != sc.groupby("game_id")["fixed_drive"].shift(1))
    ser = new.astype(int).groupby(sc["game_id"]).cumsum()
    out["series"] = ser.reindex(out.index)
    ok = (sc["first_down"] == 1).groupby([sc["game_id"], ser]).transform("max")
    out["series_success"] = ok.reindex(out.index)
    out["series_result"] = None

    # yard line text and dates
    yl = p["yards_to_goal"]
    out["yrdln"] = np.where(yl > 50, out["posteam"] + " " + (100 - yl).fillna(0).astype(int).astype(str),
                            np.where(yl < 50, out["defteam"] + " " + yl.fillna(0).astype(int).astype(str), "50"))
    start = pd.to_datetime(p["start_date"], utc=True, errors="coerce").dt.tz_convert("America/New_York")
    out["game_date"] = start.dt.strftime("%Y-%m-%d")

    # not in college data (models in sports.cfb fill cpoe, xyac and xpass)
    out["cpoe"] = np.nan
    out["xyac_mean_yardage"] = np.nan
    out["xpass"] = np.nan
    out["score_diff"] = out["posteam_score"] - np.where(ph, prev_a, prev_h)
    for c in ["passer_player_id", "rusher_player_id", "receiver_player_id", "passer_id", "rusher_id", "td_player_id",
              "fumbled_1_player_id", "pass_defense_1_player_id"]:
        out[c] = out[c].map(_pid)
    return out.reset_index(drop=True)


def _pid(v):
    """ESPN ids arrive as floats or strings; keep them as plain digit strings."""
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return None
    try:
        return str(int(float(v)))
    except (TypeError, ValueError):
        return str(v)
