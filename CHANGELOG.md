# Changelog

What changed in each version. `mirror.py --version` (`git-contribution-mirror --version` when installed) prints the
version you have; the setup page shows it under its title. To update a checkout: `git pull`. An installed copy:
`pipx install --force <wheel URL>` with the wheel of the newest release, or `pipx install --force .` from a checkout.

## 1.4.0 (unreleased)

### Changed
- **The tool is now called Git Contribution Mirror**, and an installed copy's command is `git-contribution-mirror`
  (before: `contribution-mirror`). Your settings, logs, kept clones and mirror repo stay where they are and keep working.
  - Installed with pipx: `pipx uninstall contribution-mirror`, install again, then `git-contribution-mirror schedule
    install` if you use automatic runs.
  - Installed from a `.deb`: the new package replaces the old one, which turns automatic runs off. Turn them on again
    on the **Schedule** tab.
  - From a checkout nothing is needed. Automatic runs set up under the old name keep running, and get the new name the
    next time you change the schedule.
- **"Only dates from" fills itself in with the day of the last successful sync**, and an empty `MIRROR_SINCE` now means
  that instead of "no limit". A sync says how many older dates that are not in your mirror it left out (e.g. commits
  pushed late). `MIRROR_SINCE=off`, or unticking it on the page, reads everything as before. See
  [from the last successful sync](docs/configuration.md#from-the-last-successful-sync).

### Added
- **Desktop app**: installers for Windows (setup `.exe`), macOS (`.dmg`, Apple silicon and Intel) and Linux (`.deb`)
  that need no Python. Open **Git Contribution Mirror** from the app menu and the page opens in your browser; every command
  works on the command line too. See [the desktop app](docs/desktop-app.md).
- **The page opens in a window of its own** (an app window of Chrome, Edge, Brave or Chromium) instead of a browser
  tab; without one of them it still opens in your default browser.
- **Quit** at the top of the page stops it (Ctrl+C in the terminal still works).
- **Copy more than the date, if you want to**: `MIRROR_COPY` (`--copy`; **More options** on the page) adds the commit
  message or its first line, the hash and the project's name to new mirror commits. Off by default. References, `@names`
  and co-author lines in a copied message are made harmless. See
  [copying more than the date](docs/configuration.md#copying-more-than-the-date).
- The calendar shows months and weekdays, and its days can be reached with the arrow keys.

### Fixed
- **A retried request keeps its login.** After a rate limit or a server error the retry was sent without it, so pull
  requests and reviews could be missed. If a run was affected, `--full-api` reads the whole year again.
- **Stop** ends a run at once, also with many projects, and the page says "Stopped" instead of "Failed (exit 143)".
- A sync whose push failed is shown as failed, with the reason, and gets an `ERROR` line in the log. Git's error now
  names the cause (e.g. "Connection refused") instead of its last line of advice.
- Saving the project list over a `repos.json` that cannot be read keeps the old file as `repos.json.broken-<time>`.
- A bad line in the settings file is reported by its number only: the text could be a token.
- The page shows the real error when a settings file cannot be read or written, instead of "lost its connection".
- Switching profiles clears the other profile's results; old error messages go away; leaving with unsaved changes asks
  first; example projects are named as the reason a run is not possible; a name with `<` or `>` is refused.
- The run's output can be scrolled while it runs. Messages are announced by screen readers, the keyboard place is kept
  after **Remove**, pale text has enough contrast, all tabs fit on a phone, and one huge sync no longer flattens the chart.
- A project entry that starts with `-` is never read by git as an option.

### Faster
- The two passes over a repo's history run at the same time, **Check** reads the local clones in parallel, GitLab
  projects are looked up in parallel and once per run, and the Logs tab opens faster with large logs.

## 1.3.0 (2026-11-28)

### Changed
- **Projects listed by URL are cloned once and kept**, in `~/contribution-mirror-clones` (owner-only), so each run only
  fetches their new commits instead of cloning the whole history again. The clone of a project you remove from the list
  is deleted by the next run. `MIRROR_CLONE_CACHE` chooses another folder (keep it out of a cloud-synced one: the clones
  hold your work repos' commit history); `MIRROR_CLONE_CACHE=off` brings back temporary clones, deleted after each run.

### Faster
- Commits and pull requests / reviews are read at the same time, and several hosts are asked at the same time; looking
  up the login for one host no longer waits for another.
- GitHub reviews are read with GraphQL, 50 pull requests per request, instead of one request per pull request (REST is
  still used for anything GraphQL cannot answer, and on a server without GraphQL).
- Kept clones have a commit-graph, updated by every fetch, so reading their history is faster.
- A wait for a host's rate limit of 10 s or more is printed, instead of a silent pause.

### Security
- Windows: a desktop notification whose text held a typographic quote (a folder named `Alex’s work`) could end the
  PowerShell string and run the rest as a command. The text now reaches PowerShell through environment variables, never
  inside the script. On Linux, a notification text starting with `-` is no longer read as an option.
- `git credential fill` (finding a login) and the page's **Check** of the mirror repo no longer read the git config of
  the folder the tool was started in, which could name a program to run.
- Windows: `git`, `ssh` and the other programs the tool starts are never taken from the current folder.
- The push safety check compares the host too, not only `owner/repo`: the same repo name on another host is refused.
- `schedule install --timezone` accepts only a time-zone name (as the page did), so it cannot add lines to the systemd timer.
- API answers over 32 MB are refused, and a `Retry-After` given as a date (or any unreadable rate-limit header) is
  handled instead of failing that host's scan.
- CI: actions pinned to commits, read-only workflow token, no token left in the checkout, a fixed uv version, and
  Dependabot updates for the actions. The build backend (`setuptools`) is bounded to versions known to work.

## 1.2.0 (2026-11-21)

### New
- **Pause and resume a project.** A paused project stays on the list but is not read: no commits, pull requests,
  reviews or issues from it, until it is resumed. **Pause** / **Resume** on the page, or `"paused"` in `repos.json`.
  Resuming brings back everything, including what happened while it was paused. `doctor` counts paused projects.

### Fixed
- Adding a project (or resuming one) now gets its older pull requests, reviews and issues too: a host whose project
  list changed is scanned in full once, instead of only since the last run. The first run after updating is a full
  scan for that reason.

## 1.1.2 (2026-11-21)

### Fixed
- A settings file or project list created by `setup` but not filled in is no longer run. The templates' example values
  (`you@company.com`, `Your Name`, `you@example.com`, `git@github.com:your-user/work-contributions.git`) count as not
  set: `sync`, scheduled runs and `accounts` stop with a message naming them, `doctor` reports it, and the page refuses
  to save them and shows Setup as not ready. Example entries in the project list are never cloned or scanned. Before,
  a sync right after `setup` tried to clone the example repos and push to the example mirror.

## 1.1.1 (2026-11-21)

### Fixed
- An installed copy (`pipx install`) now names its own command in every message, help text and on the page:
  `contribution-mirror setup`, `contribution-mirror ui`, ... instead of `mirror.py ...`, which only exists in a checkout.
  The settings template says how to run a command either way.

## 1.1.0 (2026-11-21)

### New
- **More of your work counts.** Commits that name you in a `Co-authored-by:` line (pair programming, a squash merge
  someone else made), and **issues you opened** on GitHub, GitLab and Gitea / Forgejo, as GitHub's own graph counts them.
- **Date limits:** `MIRROR_SINCE` / `MIRROR_UNTIL` (or `--since` / `--until`, or the page's "Only dates from / until")
  leave out activity before you joined or after you left.
- **Profiles:** several setups side by side, e.g. one per employer, each with its own settings and project list.
  `mirror.py --profile NAME ...`, a Profile menu on the page, and automatic runs that sync every profile.
- **`mirror.py doctor`** and the page's **Check my setup**: every check a sync depends on (settings, projects, your
  commits found, the mirror repo and folder, personal email verified on GitHub, default branch, logins, automatic runs,
  file permissions), each problem with how to fix it. Reads only.
- **`mirror.py setup`**: creates the settings file and project list from templates and shows where everything is.
- **Install as a command:** `pipx install .` gives `contribution-mirror`; `python -m contribution_mirror` works too.
- **Version:** `mirror.py --version`, this changelog, and the version on the page.
- **Tooltips** on every control of the page, shown on hover, keyboard focus and a long press on touch screens.

### Changed
- New setups keep their settings and logs in the per-user folders of the operating system; a checkout that already
  has `config/` or `logs/` keeps using them.
- Without a project list (and without `--src`) a run stops with an error instead of scanning every neighbouring folder.
- The PR / review sources are labelled `api:pull-requests`, `api:reviews` (and the new `api:issues`) for every host.

### Security and safety
- The browser is opened with a one-time code instead of the page's key, so other users of the computer cannot reuse
  the link from a command line.
- Stopping a run (the page's Stop, a scheduler) deletes its temporary clones; the next run removes any left by a crash.
- Logs, `api-state.json`, the settings and the project list are readable only by you.
- The mirror folder is marked as yours; a folder holding other work is never written to.
- The https push fallback only uses a token it can match to the mirror's owner.
- More credentials are hidden in messages (passwords in any URL, `Authorization` headers).

## 1.0.0 (2026-11-17)

The first release: commits from local clones and git URLs on any host, pull requests and reviews from GitHub, GitLab,
Bitbucket, Azure DevOps and Gitea, one `git fast-import` into the mirror, safe push, the setup and sync page, automatic
runs with systemd, launchd or Task Scheduler, and desktop notifications.
