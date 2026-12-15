"""Export the demo as plain files for GitHub Pages (or any static host).

Every number comes from seed 42, so each API answer is the same on every run. This script asks the
FastAPI app for each one and saves it as JSON next to a copy of web/. The page then reads those
files instead of talking to a server.

    python scripts/build_static.py            # writes dist/
    python scripts/build_static.py out/site   # or any other folder
"""
import json
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

import api  # noqa: E402

WINDOWS = (30, 90, 180)   # the top bar's time ranges


def data_path(route):
    """/api/outcomes?window=30 -> api/outcomes.30.json. Must match dataUrl() in web/app.js."""
    path, _, query = route.lstrip("/").partition("?window=")
    return f"{path}{'.' + query if query else ''}.json"


def build(out):
    out = Path(out)
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(ROOT / "web", out, ignore=shutil.ignore_patterns(".gitkeep", ".DS_Store"))
    (out / ".nojekyll").touch()   # serve files as they are, no Jekyll processing

    api.boot(reset=True)   # start from the seeded world, whatever ran before in this process
    with TestClient(api.app) as client:
        def save(route, method="get"):
            r = getattr(client, method)(route)
            r.raise_for_status()
            dest = out / data_path(route)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(json.dumps(r.json(), separators=(",", ":")))

        w = api.S["w"]
        for route in ("summary", "meta", "floor", "trust", "memory", "incidents", "policy"):
            save(f"/api/{route}")
        for n in WINDOWS:
            save(f"/api/outcomes?window={n}")
            save(f"/api/calibration?window={n}")
        for cid in w.by_id:
            save(f"/api/changes/{cid}")
        for i in w.incidents:
            save(f"/api/incidents/{i.id}")

        # "Generate regression eval": record the answer for each incident that has no eval yet,
        # each on a fresh world so the counts match what a first click would show.
        for iid in [i.id for i in w.incidents if not any(r.incident == i.id for r in w.regs)]:
            api.boot(reset=True)
            save(f"/api/incidents/{iid}/generate-eval", method="post")
        api.boot(reset=True)

    return sum(1 for _ in out.rglob("*.json"))


if __name__ == "__main__":
    t0 = time.time()
    target = sys.argv[1] if len(sys.argv) > 1 else ROOT / "dist"
    n = build(target)
    print(f"Wrote {n} data files to {target} in {time.time() - t0:.1f}s")
