"""Fetch every Workday board and save its jobs for the hourly run to use.

Workday rate-limits most GitHub-hosted runners, so this runs on a machine whose address Workday accepts
(scripts/workday-mac.sh, every hour on a Mac) and commits state/workday_cache.json. The hourly run uses a
board's cached jobs while they are fresh and only tries Workday itself when they are not.
"""
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import yaml

from job_watch.watch import _fetch_one, resolve_boards

CACHE = "state/workday_cache.json"


def _unresolved(company):
    raise ValueError("not resolved yet; the hourly run resolves it first")


def write_cache(path, fetched_at, boards):
    """One job per line, boards sorted, so an hourly commit only shows what changed."""
    parts = [f'{json.dumps(k)}: {{"at": {json.dumps(v["at"])}, "jobs": [\n'
             + ",\n".join(json.dumps(j, ensure_ascii=False, sort_keys=True) for j in v["jobs"]) + "\n]}"
             for k, v in sorted(boards.items())]
    path.write_text('{"fetched_at": %s, "boards": {\n%s\n}}\n' % (json.dumps(fetched_at), ",\n".join(parts)))


def build(root, fetcher=_fetch_one, pause=1.0, rate_limit_pause=30.0):
    """Fetch the Workday boards one at a time. A board that fails keeps its last good jobs and their time."""
    root = Path(root)
    entries = yaml.safe_load((root / "companies.yaml").read_text())["companies"]
    resolved_path = root / "state/resolved.json"
    resolved = json.loads(resolved_path.read_text()) if resolved_path.exists() else {}
    boards, _, _ = resolve_boards(entries, resolved, _unresolved)
    path = root / CACHE
    old = json.loads(path.read_text())["boards"] if path.exists() else {}
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    out, failed = {}, {}
    for c in [b for b in boards if b["ats"] == "workday"]:
        key = f"workday:{c['token']}"
        jobs, err = fetcher(c)
        if jobs is not None:
            out[key] = {"at": now, "jobs": jobs}
        else:
            failed[key] = err
            if key in old:
                out[key] = old[key]
        time.sleep(rate_limit_pause if err and "429" in err else pause)
    path.parent.mkdir(exist_ok=True)
    write_cache(path, now, out)
    return len(out) - len([k for k in failed if k in out]), failed


def main():
    ok, failed = build(sys.argv[1] if len(sys.argv) > 1 else ".")
    print(f"workday boards fetched {ok}, failed {len(failed)}")
    for k, err in failed.items():
        print(f"failed {k}: {err}")


if __name__ == "__main__":
    main()
