#!/usr/bin/env python3
"""List the files under web/ that differ from what the artifact already has.

    python3 tools/changed.py            # prints upload batches as JSON
    python3 tools/changed.py --mark     # after a successful upload: record
                                        # the current files as uploaded

tools/uploaded.json holds the sha256 of every file in the artifact, as of
the last upload. Batches respect the upload limits (256 files, ~58 MB).
"""
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web")
DB = os.path.join(ROOT, "tools", "uploaded.json")
MAX_FILES, MAX_BYTES = 250, 58_000_000


def local():
    out = {}
    for root, _, files in os.walk(WEB):
        for f in files:
            p = os.path.join(root, f)
            rel = os.path.relpath(p, WEB).replace(os.sep, "/")
            if rel.endswith((".part", ".tmp")) or "/." in "/" + rel:
                continue
            with open(p, "rb") as fh:
                out[rel] = hashlib.sha256(fh.read()).hexdigest()
    return out


def main():
    with open(DB) as fh:
        up = json.load(fh)
    cur = local()
    changed = sorted(p for p, h in cur.items() if up.get(p) != h)
    if "--mark" in sys.argv:
        up.update({p: cur[p] for p in changed})
        with open(DB, "w") as fh:
            json.dump(dict(sorted(up.items())), fh, indent=0)
        print(f"marked {len(changed)} files as uploaded")
        return
    batches, b, size = [], [], 0
    for p in changed:
        s = os.path.getsize(os.path.join(WEB, p))
        if b and (len(b) >= MAX_FILES or size + s > MAX_BYTES):
            batches.append(b); b, size = [], 0
        b.append({"as": p, "path": os.path.join(WEB, p)})
        size += s
    if b:
        batches.append(b)
    print(json.dumps({"changed": len(changed), "batches": batches}, indent=1))


if __name__ == "__main__":
    main()
