"""Where each upcoming game is played (outdoors, dome, retractable roof) and
the kickoff forecast.

Wind, rain, snow and near-term temperature come from the National Weather
Service's National Blend of Models, whose text bulletins NOAA publishes for
every airport: "nbs" every 3 hours out to 3 days, "nbe" every 12 hours out to
8. ESPN's scoreboard adds the sky in words, and the temperature for games too
far out for the 3-hourly bulletin. A game with neither gets just its roof."""
import json
import urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

NBM = "https://noaa-nbm-grib2-pds.s3.amazonaws.com/blend.{day:%Y%m%d}/{day:%H}/text/blend_{kind}tx.t{day:%H}z"
ESPN = "https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard?seasontype={type}&week={week}"
ESPN_TEAMS = {"LAR": "LA", "WSH": "WAS"}
PLAYOFFS = {19: 1, 20: 2, 21: 3, 22: 5}  # nflverse week -> ESPN's playoff week

# nflverse stadium id -> the nearest airport with a bulletin
AIRPORT = {"ATL97": "KFTY", "BAL00": "KBWI", "BOS00": "KOWD", "BUF00": "KBUF", "CAR00": "KCLT", "CHI98": "KMDW", "CIN00": "KLUK", "CLE00": "KBKL",
           "DAL00": "KGKY", "DEN00": "KBJC", "DET00": "KDET", "GNB00": "KGRB", "HOU00": "KHOU", "IND00": "KIND", "JAX00": "KJAX", "KAN00": "KMKC",
           "LAX01": "KHHR", "MIA00": "KOPF", "MIN01": "KMSP", "NAS00": "KBNA", "NOR00": "KMSY", "NYC01": "KTEB", "PHI00": "KPHL", "PHO00": "KGEU",
           "PIT00": "KPIT", "SEA00": "KBFI", "SFO01": "KSJC", "TAM00": "KTPA", "VEG00": "KLAS", "WAS00": "KDCA"}
RETRACTABLE = {"ATL97", "DAL00", "HOU00", "IND00", "PHO00"}
CANOPY = {"LAX01"}  # fixed roof, open sides
KNOT = 1.15078  # mph
WET = ("PRA", "PSN", "PZR", "PPL")  # chance that what falls is rain, snow, freezing rain, sleet


def _open(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "box-score-lab"}), timeout=60)


def roof(g, played):
    """{"kind": outdoors | dome | retractable | canopy, "closed": [n, of]}"""
    sid = g["stadium_id"]
    if sid in RETRACTABLE:
        here = played[(played["stadium_id"] == sid) & played["roof"].isin(["open", "closed"])]
        return {"kind": "retractable", "closed": [int((here["roof"] == "closed").sum()), len(here)]}
    if sid in CANOPY:
        return {"kind": "canopy"}
    r = g["roof"]
    return {"kind": "dome" if r in ("dome", "closed") else "outdoors"} if isinstance(r, str) else None


def _kickoff(g):
    if not isinstance(g["gametime"], str):
        return None
    return datetime.fromisoformat(f"{g['gameday']}T{g['gametime']}").replace(tzinfo=ZoneInfo("America/New_York")).astimezone(timezone.utc)


# --- NOAA bulletins ---------------------------------------------------------------
def parse(lines, start):
    """One airport's bulletin -> [{"t": time, "TMP": .., "WSP": ..}, ...]. Columns
    are fixed width and can touch ("-88-88"), so they are cut where the
    forecast-hour row puts them."""
    lines = [x.replace("|", " ") for x in lines]
    fhr = next(x for x in lines if x.startswith(" FHR"))
    ends, i = [], 4
    while i < len(fhr):
        if fhr[i].isdigit() and (i + 1 == len(fhr) or not fhr[i + 1].isdigit()):
            ends.append(i + 1)
        i += 1
    out = [{"t": start + timedelta(hours=int(fhr[e - 3:e]))} for e in ends]
    for x in lines:
        key = x[1:4]
        if key in ("TMP", "WSP", "GST", "SKY", "P06", "P12") + WET:
            for row, e in zip(out, ends):
                try:
                    row[key] = int(x[e - 3:e])
                except ValueError:
                    pass
    return out


def _bulletins(kind, airports, now):
    """{airport: rows} from the newest run that is out."""
    run = now.replace(minute=0, second=0, microsecond=0)
    run -= timedelta(hours=run.hour % 6)
    for _ in range(5):
        try:
            with _open(NBM.format(day=run, kind=kind)) as r:
                out, cur = {}, None
                for raw in r:
                    x = raw.decode("ascii", "replace").rstrip()
                    if "GUIDANCE" in x:
                        name = x.split()[0]
                        cur = out.setdefault(name, []) if name in airports else None
                    elif cur is not None and x:
                        cur.append(x)
            return {k: parse(v, run) for k, v in out.items()}
        except Exception as e:
            print(f"no {kind} bulletin for {run:%Y-%m-%d %HZ} -", e)
            run -= timedelta(hours=6)
    return {}


def _at(rows, key, t):
    """A value at time t, read between the two nearest columns."""
    have = [(r["t"], r[key]) for r in rows if key in r and r[key] > -88]
    before, after = [x for x in have if x[0] <= t], [x for x in have if x[0] >= t]
    if not after:
        return None
    if not before:
        return after[0][1] if after[0][0] - t <= timedelta(hours=6) else None
    (t0, a), (t1, b) = before[-1], after[0]
    return a if t1 == t0 else a + (b - a) * ((t - t0) / (t1 - t0))


def forecast(rows, ko, near):
    """Conditions at kickoff, and the chance of rain or snow during the game."""
    wind = _at(rows, "WSP", ko)
    if wind is None:
        return None
    key, hours = ("P06", 6) if near else ("P12", 12)
    end = ko + timedelta(hours=3.5)
    wet = [r for r in rows if key in r and r["t"] > ko and r["t"] - timedelta(hours=hours) < end]
    out = {"wind": round(wind * KNOT), "gust": round((_at(rows, "GST", ko) or wind) * KNOT), "cloud": _at(rows, "SKY", ko)}
    if near:
        out["temp"] = round(_at(rows, "TMP", ko))
    if wet:
        out["precip"] = max(r[key] for r in wet)
        kinds = {k: max(r.get(k, 0) for r in wet) for k in WET}
        top = max(kinds, key=kinds.get)
        out["type"] = {"PRA": "rain", "PSN": "snow", "PZR": "freezing rain", "PPL": "sleet"}[top] if kinds[top] else "rain or snow"
    return out


def _chill(temp, wind):
    """The Weather Service's wind chill, which applies at 50 degrees or below."""
    if temp is None or wind is None or temp > 50 or wind < 3:
        return None
    return round(35.74 + 0.6215 * temp - 35.75 * wind ** 0.16 + 0.4275 * temp * wind ** 0.16)


def _espn(up):
    out = {}
    for w in sorted(int(x) for x in up["week"].unique()):
        with _open(ESPN.format(type=3 if w in PLAYOFFS else 2, week=PLAYOFFS.get(w, w))) as r:
            d = json.load(r)
        for e in d.get("events", []):
            wx = e.get("weather") or {}
            tm = {c["homeAway"]: ESPN_TEAMS.get(c["team"]["abbreviation"], c["team"]["abbreviation"]) for c in e["competitions"][0]["competitors"]}
            hit = up[(up["week"] == w) & (up["home_team"] == tm.get("home")) & (up["away_team"] == tm.get("away"))]
            sky = str(wx.get("displayValue") or "")
            for gid in hit["game_id"]:
                if wx.get("temperature") is not None:
                    out[gid] = {"temp": wx["temperature"], "sky": sky if sky and not sky.isdigit() else None}
    return out


def _sky(cloud):
    return None if cloud is None else "Clear" if cloud < 15 else "Mostly clear" if cloud < 40 else "Partly cloudy" if cloud < 65 else "Mostly cloudy" if cloud < 88 else "Cloudy"


def build(sched, now=None):
    """{game_id: {"roof", "wx", "at"}} for every game not yet played."""
    now = now or datetime.now(timezone.utc)
    played, up = sched[sched["home_score"].notna()], sched[sched["home_score"].isna()]
    out, soon = {}, {}
    for _, g in up.iterrows():
        out[g["game_id"]] = {"roof": roof(g, played)}
        ko = _kickoff(g)
        # past kickoffs whose result isn't in yet are left without a forecast
        if ko and g["stadium_id"] in AIRPORT and timedelta(hours=-6) < ko - now < timedelta(days=11):
            soon[g["game_id"]] = (AIRPORT[g["stadium_id"]], ko)
    if not soon:
        return out
    airports = {a for a, _ in soon.values()}
    near, far = _bulletins("nbs", airports, now), _bulletins("nbe", airports, now)
    try:
        espn = _espn(up[up["game_id"].isin(list(soon))])
    except Exception as e:
        print("no ESPN forecast -", e)
        espn = {}
    stamp = now.strftime("%Y-%m-%dT%H:%MZ")
    for gid, (a, ko) in soon.items():
        x = (forecast(near[a], ko, True) if a in near else None) or (forecast(far[a], ko, False) if a in far else None) or {}
        e = espn.get(gid, {})
        x.setdefault("temp", e.get("temp"))
        x["sky"] = e.get("sky") or _sky(x.pop("cloud", None))
        x.pop("cloud", None)
        feels = _chill(x["temp"], x.get("wind"))
        if feels is not None:
            x["feels"] = feels
        if x["temp"] is not None or "wind" in x:
            out[gid].update(wx=x, at=stamp)
    return out
