"""Sport registry. Each sport module exposes `build(season, out_dir, cache_dir)`
and `SPORT = {"id", "name", "default_season"}`. Add a new sport by creating a
package under pipeline/sports/<id>/ and registering it here."""
from importlib import import_module

SPORTS = {
    "nfl": "sports.nfl",
    "nba": "sports.nba",
    "cfb": "sports.cfb",
    "nhl": "sports.nhl",
    # "mlb": "sports.mlb",   # future
}


def get(sport_id):
    if sport_id not in SPORTS:
        raise SystemExit(f"Unknown sport '{sport_id}'. Known: {', '.join(SPORTS)}")
    return import_module(SPORTS[sport_id])
