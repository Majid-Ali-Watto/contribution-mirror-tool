"""The day of the last successful sync, from which `sync` reads dates while MIRROR_SINCE is empty.

last-sync.json (last-sync-NAME.json for a profile) in the log folder holds that day and a fingerprint of the setup it
covered. With another setup (a project added or resumed, another email or mirror) the day says nothing, so the next
sync has no limit. It holds no name, address or repo."""
import hashlib
import json
import os
from datetime import timezone

from .config import mirror_dir
from .fsutil import write_private
from .mirror_repo import has_commits
from .repos import ReposFileError, read_entries

AUTO = "auto"       # Config.since when MIRROR_SINCE is empty


def _path(log_dir, profile):
    return os.path.join(log_dir, f"last-sync-{profile}.json" if profile else "last-sync.json")


def setup_key(get, repos_file):
    """Fingerprint of what a sync covers; `get(name)` returns a setting. None if the project list cannot be read."""
    try:
        entries, paused, _ = read_entries(repos_file)
    except (OSError, ReposFileError):
        return None
    parts = [sorted((get("WORK_EMAIL") or "").lower().split()), sorted(entries), sorted(paused), mirror_dir(get),
             *((get(k) or "").strip() for k in ("EXPECTED_REMOTE", "MIRROR_PR_REVIEWS", "WORK_GH_USER", "MIRROR_UNTIL"))]
    return hashlib.sha256(json.dumps(parts).encode()).hexdigest()[:16]


def since(get, repos_file, log_dir, profile=""):
    """'YYYY-MM-DD' of the last successful sync of this very setup, or '' (no limit)."""
    try:
        with open(_path(log_dir, profile), encoding="utf-8") as f:
            saved = json.load(f)
        day, key = saved["day"], saved["setup"]
    except (OSError, ValueError, KeyError, TypeError):
        return ""
    until = (get("MIRROR_UNTIL") or "").strip()
    if key != setup_key(get, repos_file) or (until and day > until) or not has_commits(mirror_dir(get)):
        return ""
    return day


def save(log_dir, profile, key, started):
    """`started` (aware) = when the sync began. The earlier of its local and UTC day: hosts report dates in UTC, and a
    pull request opened just after midnight here can still carry yesterday's."""
    day = min(started.astimezone().date(), started.astimezone(timezone.utc).date())
    write_private(_path(log_dir, profile), json.dumps({"day": day.isoformat(), "setup": key}))
