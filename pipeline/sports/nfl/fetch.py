"""Download nflverse data (play-by-play and schedule) with a local cache."""
import os
import time
import urllib.request

import pandas as pd

PBP_URL = "https://github.com/nflverse/nflverse-data/releases/download/pbp/play_by_play_{season}.parquet"
SCHEDULE_URL = "https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv"


def _download(url, path, refresh, max_age_hours=None):
    fresh = os.path.exists(path) and not refresh
    if fresh and max_age_hours is not None:
        fresh = (time.time() - os.path.getmtime(path)) < max_age_hours * 3600
    if fresh:
        return path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    print("downloading", url)
    tmp = path + ".part"
    urllib.request.urlretrieve(url, tmp)
    os.replace(tmp, path)
    return path


def pbp(season, cache_dir, refresh=False):
    path = os.path.join(cache_dir, "nfl", f"pbp_{season}.parquet")
    try:
        _download(PBP_URL.format(season=season), path, refresh)
    except Exception as e:  # season not started yet
        print("no play-by-play for", season, "-", e)
        return None
    return pd.read_parquet(path)


def schedule(cache_dir, refresh=False):
    path = os.path.join(cache_dir, "nfl", "games.csv")
    _download(SCHEDULE_URL, path, refresh, max_age_hours=1)
    return pd.read_csv(path)


PART_URL = "https://github.com/nflverse/nflverse-data/releases/download/pbp_participation/pbp_participation_{season}.parquet"
PLAYERS_URL = "https://github.com/nflverse/nflverse-data/releases/download/players/players.csv"


def participation(season, cache_dir, refresh=False):
    """Pressure and time to throw per play. nflverse posts a season's file
    after it ends, so this is often missing for the current season."""
    path = os.path.join(cache_dir, "nfl", f"participation_{season}.parquet")
    try:
        _download(PART_URL.format(season=season), path, refresh, max_age_hours=None if not refresh else 0)
        df = pd.read_parquet(path, columns=["nflverse_game_id", "play_id", "time_to_throw", "was_pressure"])
    except Exception as e:
        print("no participation data for", season, "-", e)
        return None
    return df.rename(columns={"nflverse_game_id": "game_id"})


def participation_scheme(season, cache_dir, refresh=False):
    """Personnel and coverage per play, from the same after-the-season file."""
    path = os.path.join(cache_dir, "nfl", f"participation_{season}.parquet")
    try:
        _download(PART_URL.format(season=season), path, refresh)
        df = pd.read_parquet(path, columns=["nflverse_game_id", "play_id", "offense_personnel", "defense_man_zone_type", "defense_coverage_type"])
    except Exception as e:
        print("no personnel or coverage data for", season, "-", e)
        return None
    return df.rename(columns={"nflverse_game_id": "game_id"})


FTN_URL = "https://github.com/nflverse/nflverse-data/releases/download/ftn_charting/ftn_charting_{season}.parquet"


def ftn(season, cache_dir, refresh=False):
    """FTN's hand charting per play: formation, motion, play action, box, blitz."""
    path = os.path.join(cache_dir, "nfl", f"ftn_{season}.parquet")
    try:
        _download(FTN_URL.format(season=season), path, refresh, max_age_hours=12)
        df = pd.read_parquet(path)
    except Exception as e:
        print("no FTN charting for", season, "-", e)
        return None
    df = df.drop(columns=["ftn_game_id", "season", "week", "ftn_play_id", "date_pulled"])
    return df.rename(columns={"nflverse_game_id": "game_id", "nflverse_play_id": "play_id"}).drop_duplicates(["game_id", "play_id"])


def players(cache_dir, refresh=False):
    path = os.path.join(cache_dir, "nfl", "players.csv")
    _download(PLAYERS_URL, path, refresh, max_age_hours=24 * 7)
    p = pd.read_csv(path, usecols=["gsis_id", "display_name", "position"], low_memory=False)
    return p.dropna(subset=["gsis_id"]).drop_duplicates("gsis_id").set_index("gsis_id")


INJ_URL = "https://github.com/nflverse/nflverse-data/releases/download/injuries/injuries_{season}.parquet"


def injuries(season, cache_dir, refresh=False):
    """Weekly official injury reports (game status Out / Doubtful / Questionable)."""
    path = os.path.join(cache_dir, "nfl", f"injuries_{season}.parquet")
    try:
        _download(INJ_URL.format(season=season), path, refresh, max_age_hours=6)
        return pd.read_parquet(path)
    except Exception as e:
        print("no injury reports for", season, "-", e)
        return None


SNAP_URL = "https://github.com/nflverse/nflverse-data/releases/download/snap_counts/snap_counts_{season}.parquet"


def snaps(season, cache_dir, refresh=False):
    """Offensive and defensive snap share per player and game."""
    path = os.path.join(cache_dir, "nfl", f"snap_counts_{season}.parquet")
    try:
        _download(SNAP_URL.format(season=season), path, refresh, max_age_hours=12)
        return pd.read_parquet(path)
    except Exception as e:
        print("no snap counts for", season, "-", e)
        return None
