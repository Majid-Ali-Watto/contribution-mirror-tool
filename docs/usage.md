# Usage

Prefer a page in your browser? `python3 -I src/mirror.py ui` opens the setup and sync page: see [GUI](gui.md).
On Linux and macOS, `make help` lists short forms of every common command (`make ui`, `make preview`, `make sync`,
`make schedule TIME=14:00`, `make test`, ...).

## Installing (optional)

Running from the checkout needs nothing: `python3 -I src/mirror.py <command>` works as it is, and is what the rest of this
page shows. To get a `git-contribution-mirror` command instead, install the checkout (the tool has no dependencies):

```bash
pipx install .                        # from the project folder; then: git-contribution-mirror sync
pipx install --force .                # after a git pull, to install the new code
```

An installed copy reads the same settings file and project list, and its scheduled runs start that copy. Without
Python, install the [desktop app](desktop-app.md) instead: its command takes the same commands. An installed
copy can also be run as `python3 -I -m contribution_mirror <command>`.

## `sync`: the command you run

```bash
scripts/sync.sh                       # Linux / macOS: mirror new activity and push
scripts\sync.cmd                      # Windows
python3 -I src/mirror.py sync         # the same thing, without a wrapper (Windows: py -3 -I src\mirror.py sync)

scripts/sync.sh --dry-run             # preview only: no commits, no push
scripts/sync.sh my-repo other-folder  # only these folders (names of sibling folders, or paths)
scripts/sync.sh --dry-run my-repo     # preview for one folder
```

- All of them run the same Python code; the wrappers only find your Python. Set `PYTHON=/path/to/python` to choose one.
- It reads your settings file (`.env`) and your project list (`repos.json`); `mirror.py setup` shows where they are ([configuration](configuration.md)).
- Folder names are resolved as siblings of the checkout first (only when run from a checkout), then as paths, and are searched recursively. With no names, the projects in your project list are scanned. Without a project list the run stops with an error: it never scans other folders by itself.
- Running it again is safe: only timestamps not already in the mirror are added.
- `sync` runs the core with `--apply` and then pushes. The push is skipped (`nothing to push`) when nothing changed, and it refuses to push to any repo other than `EXPECTED_REMOTE`. On the first run it connects the mirror to `EXPECTED_REMOTE` itself.

## Before any command

| Option | What it does |
| --- | --- |
| `--version` | Print the version, e.g. `git-contribution-mirror 1.1.0`. What changed in each version: [CHANGELOG](../CHANGELOG.md). |
| `--profile NAME` | Work on profile NAME for this command, e.g. `mirror.py --profile acme sync` ([profiles](configuration.md#profiles-several-setups)). |

## Other commands

| Command | Purpose |
| --- | --- |
| `mirror.py setup` | create your settings file and project list from the templates (never overwrites), owner-only, and show where they and the logs are ([configuration](configuration.md)) |
| `mirror.py sync [--dry-run] [folder ...]` | mirror and push (above) |
| `mirror.py scheduled [--startup-delay SECONDS]` | what an OS scheduler runs: wait for the network, sync, notify ([scheduling](scheduling.md)) |
| `mirror.py schedule install\|uninstall\|status [--time HH:MM] [--no-login] [--no-daily] [--dry-run]` | set up, change or stop automatic runs for this OS ([scheduling](scheduling.md)) |
| `mirror.py doctor [--json]` | check the whole setup and say how to fix what is wrong; reads only, changes nothing (exit code 1 if a check failed). See [getting started](getting-started.md#checking-the-setup) |
| `mirror.py accounts [--recheck] [--json]` | which login each host would use for pull requests and reviews ([authentication](authentication.md)) |
| `mirror.py ui [--port N] [--no-browser]` | the setup and sync page in your browser ([GUI](gui.md)) |
| `mirror.py <options>` | the core, below (no command word) |

## The core: `src/mirror.py <options>`

Dry run by default; `--apply` creates commits. It never pushes.

```bash
python3 -I src/mirror.py \
  [--src ../some-repo ../some-folder] \
  --work-email you@company.com \
  --mirror ~/work-contributions \
  --name "Your Name" --email your-verified-personal@email.com \
  [--apply]
```

| Option | Meaning |
| --- | --- |
| `--src` | Optional. Repo(s), or folders containing repos (searched recursively, skipping `node_modules`). **Default: the projects in your project list** (`repos.json`). With neither a project list nor `--src` the run stops with an error, and no other folder is scanned. The mirror repo itself is never scanned. |
| `--repos-file` | Optional. JSON file `{"repos": [paths or URLs]}` to use instead of your project list. |
| `--work-email` | Your author email(s) in the work repos. Several allowed. |
| `--mirror` | Path of the mirror repo. Created if missing, and marked as yours. Must not be inside a source repo. A folder with other commits is refused ([configuration](configuration.md#the-mirror-folder)). |
| `--name`, `--email` | Author identity for mirror commits. The email must be **verified** on your personal GitHub account. |
| `--apply` | Actually create commits. Without it, nothing is written. |
| `--gh-user` | Optional override: use this `gh` account as your work account. Normally not needed, the account is chosen automatically ([authentication](authentication.md)). |
| `--no-api` | Optional. Commits only: do not mirror PRs and reviews. |
| `--full-api` | Optional. Re-scan the whole 365-day PR/review window instead of only the recent days ([performance](performance.md)). |
| `--no-fetch` | Optional. Skip `git fetch` of the work repos and the clones of URL entries (offline / fastest). |
| `--log-dir` | Optional. Folder for `mirror.log`, `api-state.json`, `mirror.lock` and the temporary clones in `tmp/` (default: your log folder, see [configuration](configuration.md#where-the-files-are)). |
| `--dates-out` | Optional. Also write the dates per day (already mirrored, and new) to this JSON file; the setup page uses it for its calendar. `sync` takes it too. |
| `--since`, `--until` | Optional. Only mirror dates on or after / on or before this day (`YYYY-MM-DD`). `MIRROR_SINCE` / `MIRROR_UNTIL` for `sync`, which by default starts at [the last successful sync](configuration.md#from-the-last-successful-sync). |
| `--copy` | Optional. Also copy this from each new commit: `subject` or `message`, `hash`, `repo`, comma-separated ([details](configuration.md#copying-more-than-the-date)). `MIRROR_COPY` for `sync`. |
| `--clone-cache` | Optional. Keep the clones of URL entries in this folder and only fetch new commits on later runs; clones of projects no longer listed are deleted. Without it the core run uses temporary clones; `sync` passes `MIRROR_CLONE_CACHE` (default `~/contribution-mirror-clones`, `off` for temporary clones). |

`-I` (Python's isolated mode) is used so a stray file in the current directory can never shadow the code; `src/mirror.py` adds only its own folder to the import path.

## How `--src` / folder names are scanned

A folder that is itself a git repo is scanned as one repo. A folder that is not a repo is searched recursively and every repo inside it is scanned. E.g. a folder `projects` that is not a repo but contains `app-fe` and `app-api` has both of them scanned. The search does not descend into a repo or into `node_modules`.

## Tests

```bash
tests/run.sh
```
