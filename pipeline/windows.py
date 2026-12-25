"""Last 5 / 10 / 15 game versions of the team pages.

recent.json holds, per window, each team's stat cells, fingerprint and record
of who played, packed as plain lists: `rows` describes the sections once and
every team's list of [value, rank] follows that order. players_recent.json
holds the same windows for the players listed on each team page."""
import os

from common import write_json

WINDOWS = (5, 10, 15)
LEADERS_N = 100   # rows per leader list


def pack_layout(sections):
    return [{"title": s["title"], "rows": [{k: r[k] for k in ("key", "label", "indent", "fmt")} for r in s["rows"]]} for s in sections]


def pack_cells(sections):
    out = []
    for s in sections:
        for r in s["rows"]:
            c = r["cell"]
            out.append([c.get("v"), c["rank"]] if c.get("rank") else [c.get("v")])
    return out


def pack_fp(fp):
    return {"o": fp["offense"]["values"][0], "d": fp["defense"]["values"][0], "proe": fp["proe"][0]}


def active(games_per_team):
    """Windows that differ from the full season for at least one team."""
    most = max(games_per_team) if len(games_per_team) else 0
    return [n for n in WINDOWS if most > n]


def write(base, layout, teams, players):
    """teams: {n: {team: {variant: cells, "fp": {variant: fp}}}}; players: {n: {team: {pid: {key: values}}}}"""
    write_json(os.path.join(base, "recent.json"), {"rows": layout, "w": {str(n): t for n, t in teams.items()}})
    write_json(os.path.join(base, "players_recent.json"), {"w": {str(n): t for n, t in players.items()}})


def leader_rows(pool, key, low=False, below=None, n=LEADERS_N):
    """Up to n rows: the qualified pool in order, then (when it runs short)
    players under the minimum, flagged so the page can set them apart."""
    pick = lambda d, k: d.nsmallest(k, key) if low else d.nlargest(k, key)
    top = pick(pool.dropna(subset=[key]), n)
    rows = [(i, r, False) for i, r in top.iterrows()]
    if below is not None and len(rows) < n:
        rest = below[~below.index.isin(pool.index)].dropna(subset=[key])
        rows += [(i, r, True) for i, r in pick(rest, n - len(rows)).iterrows()]
    return rows

