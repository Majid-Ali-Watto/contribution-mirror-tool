"""Command line: parse arguments and run the steps in order (scan -> PRs/reviews -> compare -> write)."""
import argparse
import json
import os
import signal
import sys
import threading
from collections import Counter

from . import __version__, providers, remotes as remote_urls
from .activity import fetch_activity
from .config import check_profile_name, repos_path
from .credentials import Creds, explicit_choice
from .details import PARTS, Details, parse_copy
from .gitutil import STOP
from .logsetup import close_log, log, redact, say, setup_log, warned
from .mirror_repo import ensure_repo, existing_dates, write_commits
from .report import RunResult, attribute, print_totals, summary
from .repos import ReposFileError, group_by_scope, origin_urls, paused_by_scope, select_sources
from .runlock import RunLocked, run_lock
from .scan import clear_tmp, prune_cache, scan_all
from .settings import FROZEN, LOG_DIR, REPOS_FILE, command_name
from .state import known_hosts, load_state, preferred_accounts, save_state
from .timeutil import in_range, parse_day


def _day(text):
    try:
        return parse_day(text).isoformat()
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e)) from None


def _copy(text):
    try:
        return parse_copy(text)
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e)) from None


def build_parser():
    p = argparse.ArgumentParser(prog=command_name(),
                                description="Mirror contribution timestamps into an empty-commit repo. "
                                            f"Version {__version__}; `{command_name()} --version` prints it.")
    p.add_argument("--src", nargs="+",
                   help="repo(s) or folders containing repos (searched recursively). "
                        "Default: the exact projects listed in --repos-file")
    p.add_argument("--repos-file", default=None,
                   help="JSON file {\"repos\": [paths or URLs]} of projects to scan, without searching deeper "
                        f"(default: {REPOS_FILE})")
    p.add_argument("--work-email", nargs="+", required=True, help="your author email(s) in work repos")
    p.add_argument("--mirror", required=True, help="path of the personal mirror repo (created if missing)")
    p.add_argument("--name", required=True, help="author name for mirror commits")
    p.add_argument("--email", required=True, help="VERIFIED email on your personal GitHub account")
    p.add_argument("--gh-user", help="optional override: use this account of the gh CLI as your WORK account. "
                   "Normally not needed: the account that has your commits in the listed projects is found "
                   "automatically (WORK_GITHUB_TOKEN, GH_TOKEN, gh CLI, or your git credential helper)")
    p.add_argument("--no-api", action="store_true", help="do not mirror PRs and reviews (commits only)")
    p.add_argument("--full-api", action="store_true",
                   help="re-scan the whole 365-day window for PRs/reviews instead of only the recent days")
    p.add_argument("--no-fetch", action="store_true",
                   help="do not `git fetch` the work repos and do not scan URL entries (offline / fastest)")
    p.add_argument("--apply", action="store_true", help="actually create commits (default is a dry run)")
    p.add_argument("--since", type=_day, default=None,
                   help="only mirror dates on or after this day (YYYY-MM-DD), e.g. when you joined")
    p.add_argument("--until", type=_day, default=None,
                   help="only mirror dates on or before this day (YYYY-MM-DD), e.g. when you left")
    p.add_argument("--copy", type=_copy, default=(), metavar="PARTS",
                   help="also copy this from each new commit into the mirror: subject (first line of the message) or "
                        "message, hash, repo (the project's name); comma-separated. Default: nothing but the date")
    p.add_argument("--dates-out", default="",
                   help="also write the dates per day (already mirrored, and new) to this JSON file, for a calendar view")
    p.add_argument("--clone-cache", default="",
                   help="keep the clones of URL entries in this folder and only fetch new commits on later runs; "
                        "clones of projects no longer listed are deleted (default here: temporary clones, deleted "
                        "after each run; `sync` passes MIRROR_CLONE_CACHE, by default ~/contribution-mirror-clones)")
    p.add_argument("--log-dir", default=LOG_DIR,
                   help="folder for mirror.log (rotates at 5 MB, keeps 10 old files), api-state.json and the "
                        f"temporary clones (default: {LOG_DIR})")
    return p


def run(argv=None):
    """The core run: scan, compare, and (with --apply) write. Returns a RunResult."""
    a = build_parser().parse_args(argv)
    with run_lock(a.log_dir):
        setup_log(a.log_dir)
        try:
            return _run(a)
        finally:
            close_log()                  # Windows cannot delete a log file that is still open


def _run(a):
    mirror = os.path.abspath(a.mirror)
    warnings_before = len(warned)
    emails = {e.lower() for e in a.work_email}
    providers.reset()                 # every run starts from the saved state, never from an earlier run in this process
    remote_urls.reset()

    # 1. what to scan, and who we are on GitHub
    st = load_state(a.log_dir)
    providers.remember(known_hosts(st))
    repos, remotes, paused = select_sources(a.src, a.repos_file or repos_path(), mirror)
    origins = origin_urls(repos + paused[0])
    repos_by_scope = group_by_scope(repos, remotes, origins)
    # the account chosen last time is reused if it still works, unless a full re-scan was asked for
    creds = Creds(repos_by_scope, a.gh_user, None if a.full_api else preferred_accounts(st))
    if a.no_fetch:
        remotes = []
    n_sources = len(repos) + len(remotes)

    # 2. commit dates from the work repos, the mirror's current content, then PRs and reviews
    tmp_root = os.path.join(a.log_dir, "tmp")
    clear_tmp(tmp_root)               # removes what a killed run left behind (safe: we hold the run lock)
    existing = existing_dates(mirror)
    details = Details(a.copy, existing) if a.copy else None
    if details:
        say(f"copied besides dates : {', '.join(PARTS[p] for p in a.copy)} (new commits only)")
    # PRs and reviews are asked for while the repos are fetched and read: both mostly wait on the network
    api = None if a.no_api else _background(
        fetch_activity, creds, repos_by_scope, st, bool(existing), a.full_api, explicit_choice(a.gh_user),
        paused_by_scope(paused, repos_by_scope, origins))
    per_repo = scan_all(repos, remotes, emails, creds, a.no_fetch, a.clone_cache or None, tmp_root, details)
    if a.clone_cache and not a.src and not a.no_fetch:          # the whole list was read: forget removed projects
        gone = prune_cache(a.clone_cache, remotes + paused[1])
        if gone:
            say(f"clone cache          : deleted {gone} clone(s) of projects no longer listed")
    done, started = {}, None
    if api:
        items, done, started = api()
        per_repo += items

    # 3. what is new (only dates within the chosen range)
    left_out = 0
    if a.since or a.until:
        per_repo, outside = limit_dates(per_repo, a.since, a.until)
        say(f"date range           : {a.since or 'any'} to {a.until or 'any'} ({sum(outside.values())} outside)")
        left_out = sum(n for d, n in (outside - existing).items() if a.since and not in_range(d, a.since))
        if left_out:                  # e.g. committed before that day, but only pushed or fetched after it
            line = f"left out             : {left_out} date(s) before {a.since} that are not in your mirror"
            say(line)
            log.info(line)
    complete = len(warned) == warnings_before
    wanted = Counter()
    for _, c in per_repo:
        wanted.update(c)
    todo = wanted - existing
    by_repo = attribute(per_repo, existing)
    print_totals(n_sources, wanted, existing, todo)
    if a.dates_out:
        write_days(a.dates_out, existing, todo)

    if not a.apply:
        summary(False, n_sources, wanted, existing, todo, by_repo, "would_create")
        say("dry run - nothing written (use --apply)")
        return RunResult(sum(todo.values()), by_repo, dry_run=True, left_out=left_out, complete=complete)

    # 4. write
    ensure_repo(mirror)
    if todo:
        write_commits(mirror, list(todo.elements()), a.name, a.email, details and details.messages(todo))
    if done or providers.probed():  # only after the commits are safely written
        save_state(a.log_dir, done, started, providers.probed())
    say(f"created {sum(todo.values())} commits in {mirror}")
    summary(True, n_sources, wanted, existing, todo, by_repo, "created")
    return RunResult(sum(todo.values()), by_repo, dry_run=False, left_out=left_out, complete=complete)


def _background(func, *args):
    """Start func(*args) in a thread; returns a function that waits for it and returns its result (or raises its
    error). A daemon thread: a cancelled run (SIGTERM, Ctrl+C) ends without waiting for a slow server."""
    box = {}

    def work():
        try:
            box["result"] = func(*args)
        except BaseException as e:  # noqa: BLE001 - handed to the caller
            box["error"] = e
    t = threading.Thread(target=work, name="pr-review-scan", daemon=True)
    t.start()

    def wait():
        t.join()
        if "error" in box:
            raise box["error"]
        return box["result"]
    return wait


def limit_dates(per_repo, since, until):
    """(per_repo with only the dates in [since, until], Counter of the others). Days are compared in each
    timestamp's own time zone, like the graph."""
    out, outside = [], Counter()
    for label, c in per_repo:
        kept = Counter({d: n for d, n in c.items() if in_range(d, since, until)})
        outside.update(Counter(c) - kept)
        out.append((label, kept))
    return out, outside


def write_days(path, existing, todo):
    """{"existing": {day: n}, "new": {day: n}}: the mirror's dates and the ones a run adds, per calendar day (the day
    in each timestamp's own time zone). Dates only, the same information the mirror itself holds."""
    def per_day(counter):
        days = Counter()
        for iso, n in counter.items():
            days[iso[:10]] += n
        return dict(sorted(days.items()))
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"existing": per_day(existing), "new": per_day(todo)}, f)


def _console_safe():
    """A Windows console may not be UTF-8: never crash on a character, replace it instead. The desktop build's
    windowless program (Windows) has no console at all: its output goes nowhere instead of failing."""
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")


def _no_programs_from_current_folder(environ=None, platform=None):
    """Windows looks for a program named without a path (git, ssh, gh...) in the current folder before PATH, so a
    git.exe in whatever folder this runs from would run instead of git. This variable turns that off, for this process
    (subprocess, shutil.which) and for every program it starts (they inherit it). Other systems never do this."""
    environ = os.environ if environ is None else environ
    if (platform or sys.platform) in ("win32", "cygwin"):
        environ["NoDefaultCurrentDirectoryInExePath"] = "1"


def _exit_on_sigterm():
    """SIGTERM (the page's Cancel, a scheduler stopping the job) ends the process like Ctrl+C would: through every
    `finally`, so temporary clones are deleted and the log is closed. Python's default would just stop."""
    def stop(signum, _frame):
        STOP.set()
        sys.exit(128 + signum)
    if threading.current_thread() is threading.main_thread():
        signal.signal(signal.SIGTERM, stop)


def main(argv=None):
    """Run a command (see _main). A run told to stop has cleaned up by the time it gets here: it ends at once, since
    Python would otherwise first wait for every request to a host that is still queued."""
    try:
        return _main(argv)
    except SystemExit as e:
        if STOP.is_set():
            for stream in (sys.stdout, sys.stderr):
                try:
                    stream.flush()
                except (OSError, ValueError):
                    pass
            os._exit(e.code if isinstance(e.code, int) else 1)
        raise


def _main(argv):
    """Dispatch: `sync`, `scheduled`, `schedule`, `accounts`, `doctor`, `setup`, `ui`, or (no command) the core run."""
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv and FROZEN:
        argv = ["ui"]            # the desktop build, opened from the app menu or by a double-click: open the page
    _console_safe()
    _no_programs_from_current_folder()
    _exit_on_sigterm()
    if argv[:1] == ["--version"]:
        print(f"git-contribution-mirror {__version__}")
        return 0
    if argv[:1] == ["--profile"] or (argv and argv[0].startswith("--profile=")):
        name = argv[0].split("=", 1)[1] if "=" in argv[0] else (argv[1] if len(argv) > 1 else "")
        argv = argv[1:] if "=" in argv[0] else argv[2:]
        try:
            os.environ["MIRROR_PROFILE"] = check_profile_name(name) or ""
        except ValueError as e:
            print(e, file=sys.stderr)
            return 2
    command, rest = (argv[0], argv[1:]) if argv else (None, [])
    if command == "sync":
        from . import sync
        return sync.main(rest)
    if command == "scheduled":
        from . import scheduled
        return scheduled.main(rest)
    if command == "schedule":
        from . import schedule
        return schedule.main(rest)
    if command == "accounts":
        from . import accounts
        return accounts.main(rest)
    if command == "doctor":
        from . import doctor
        return doctor.main(rest)
    if command == "setup":
        from .config import setup_main
        return setup_main(rest)
    if command == "ui":
        from . import ui
        return ui.main(rest)
    try:
        result = run(argv)
    except (ReposFileError, RunLocked, RuntimeError) as e:
        print(redact(e), file=sys.stderr)
        return 1
    if not result.dry_run:
        print(f"Review with `git log`, then push it yourself (or use `{command_name()} sync`, which also pushes).")
    return 0
