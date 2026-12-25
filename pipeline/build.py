#!/usr/bin/env python3
"""Build static JSON for the web app.

    python pipeline/build.py nfl --season 2026
    python pipeline/build.py nfl --season 2025 2026
"""
import argparse
import gzip
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.dirname(HERE)

from sports import SPORTS, get  # noqa: E402


def compress(folder):
    """Gzip every JSON file of a built season (the page unzips them as it loads
    them): it keeps the artifact well under its size limit. mtime=0 keeps the
    bytes, and so the upload hashes, the same when the content is."""
    for root, _, files in os.walk(folder):
        for f in files:
            if f.endswith(".json"):
                p = os.path.join(root, f)
                with open(p, "rb") as fh:
                    data = fh.read()
                with open(p + ".gz", "wb") as fh:
                    fh.write(gzip.compress(data, 9, mtime=0))
                os.remove(p)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sport", choices=list(SPORTS))
    ap.add_argument("--season", type=int, nargs="+", required=True)
    ap.add_argument("--out", default=os.path.join(ROOT, "web", "data"))
    ap.add_argument("--cache", default=os.path.join(ROOT, ".cache"))
    ap.add_argument("--refresh", action="store_true", help="re-download data for the seasons being built")
    args = ap.parse_args()

    mod = get(args.sport)
    for season in args.season:
        mod.build(season, args.out, args.cache, refresh=args.refresh)
        compress(os.path.join(args.out, args.sport, str(season)))

    # Manifest of every sport and season that has been built.
    manifest_path = os.path.join(args.out, "manifest.json")
    # merge with the existing manifest: a fresh checkout rebuilds only the
    # current seasons, and older ones stay listed (they are already online)
    old, old_gz = {}, {}
    if os.path.exists(manifest_path):
        with open(manifest_path) as f:
            sports = json.load(f).get("sports", [])
        old = {x["id"]: x["seasons"] for x in sports}
        old_gz = {x["id"]: x.get("gz", []) for x in sports}
    manifest = {"sports": []}
    for sid in SPORTS:
        sdir = os.path.join(args.out, sid)
        have = {int(s) for s in os.listdir(sdir) if s.isdigit()} if os.path.isdir(sdir) else set()
        seasons = sorted(have | set(old.get(sid, [])), reverse=True)
        if seasons:
            m = get(sid).SPORT
            # a season that isn't in this checkout is stored online the way it was before
            gz = [s for s in seasons if os.path.exists(os.path.join(sdir, str(s), "index.json.gz")) or (s not in have and s in old_gz.get(sid, []))]
            manifest["sports"].append({"id": sid, "name": m["name"], "seasons": seasons, "gz": gz})
    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=1)
    print("wrote", manifest_path)


if __name__ == "__main__":
    main()
