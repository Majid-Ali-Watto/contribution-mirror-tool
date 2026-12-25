# The setup and sync page (GUI)

New to the tool? The [getting started](getting-started.md) guide walks through a first setup with this page.

A small page in your browser for setting the tool up and running it, instead of editing files and typing commands:
**Setup**, **Sync** (with a calendar preview), **Accounts**, **Schedule** and **Logs**.
It is part of the tool (standard library only, nothing to install) and runs only on your own computer.

| Linux / macOS | Windows |
| --- | --- |
| `python3 -I src/mirror.py ui` (or `make ui`) | `py -3 -I src\mirror.py ui` |

With the [desktop app](desktop-app.md), open **Git Contribution Mirror** from your app menu instead.

The page opens in a window of its own (an app window of Chrome, Edge, Brave or Chromium when one is installed, else a tab of your default browser). The terminal shows the link too; it is the key to the page, so do not share it.
**Quit** at the top of the page (or **Ctrl+C** in the terminal) stops it. Options: `--port N` (default: any free port), `--no-browser` (only print the link).

The **System / Light / Dark** switch at the top chooses the colours. System (the default) follows your operating
system; a choice is remembered by this browser only.

Not sure what a button or field does? Point at it, move to it with the keyboard (Tab), or on a touch screen hold it for half
a second: every tab, button, field and option shows a short explanation, which screen readers read too.

The **Profile** menu at the top chooses which setup the tabs show, e.g. one per employer; **New profile…** adds one
([profiles](configuration.md#profiles-several-setups)). The version is shown under the title.

## Setup

1. **You.** Your work email(s), your name and personal email for the mirror commits, and the URL of your mirror repo.
   **Check** asks the repo (with your normal git setup) whether it can be reached. **More options:** the mirror folder,
   [what to copy](configuration.md#copying-more-than-the-date) from each commit besides its date, pull requests, reviews and issues on or off, the clone cache, and **only dates from / until** (e.g. when you joined
   or left). "From" is filled in with the day of the [last successful sync](configuration.md#from-the-last-successful-sync)
   until you untick that. **Save** writes your settings file (`.env`, [where it is](configuration.md#where-the-files-are)):
   - on the first save it starts from the template (`templates/env.example`), so the explanations stay in the file;
   - after that only those settings' lines are changed: tokens, comments and advanced options are kept as they are;
   - the file is readable only by you (mode 600 on Linux and macOS).

   Token values are never shown on the page, only which `WORK_*TOKEN` variables are set. A setting also set in your
   shell is flagged, because the shell wins over the file.
2. **Projects.** Your work repos, as local clone paths or git URLs of any host, the same list as your project list (`repos.json`)
   ([configuration](configuration.md#the-project-list-reposjson)). Each entry shows whether it is usable. **Find repos in a folder**
   lists the git repos under a folder so you can add them in one go. **Pause** keeps a project on the list but stops
   reading it (its dates already in the mirror stay); **Resume** reads it again, including what happened while it
   was paused ([pausing](configuration.md#the-project-list-reposjson)). **Remove** takes it off the list. **Save
   projects** writes the project list; a file in the older format (`remote_repos`) is converted to the single list, and
   one that cannot be read is kept next to it as `repos.json.broken-<time>`.
3. **Check.** **Check my setup** runs `mirror.py doctor` and lists every check as OK, Warning, Problem or Not checked,
   each problem with how to fix it ([what is checked](getting-started.md#checking-the-setup)). It only reads: nothing
   is changed or pushed.

## Sync

- **Preview** shows what a sync would add (found, already mirrored, new, per source) and changes nothing.
- **Sync now** asks for confirmation, then writes the new dates to your mirror and pushes them, exactly like
  `scripts/sync.sh`.
- The output of the run streams live; **Warnings and errors only** filters it. **Stop** ends a run.
- If a sync fails, the reason is shown under the buttons. Dates that were written but could not be pushed are pushed by
  the next sync.

Each run is a separate `mirror.py sync` process. It reads the saved settings fresh, it cannot take the page down if
something goes wrong, and it shares the run lock with the scheduled runs: if one is already going, the page says so.

## Accounts

**Check logins** shows, for each host of your projects, which login pull requests and reviews would use (the account
name and where the login came from, e.g. `gh:alice` or `git-credential`), hosts that only get commits (no API), and
local projects without a remote. It uses the same choice as a real run, including the account remembered from the last
run; **Compare all logins again** ignores that and checks every login found. Token values are never shown. The same
list on the command line: `mirror.py accounts`.

## Calendar (in Sync)

After a preview or a sync, a contribution-style calendar of the last 12 months shows your mirror: darker means more
dates that day, and a ring marks the days a preview would add to (or a sync just added to). Point at a day, or
move with the arrow keys, to see its numbers. Days are the dates written in the timestamps themselves (each in its own time zone); GitHub may place a
date near midnight on the neighbouring day.

## Schedule

Turn the run **at login** and the run **every day at** a time on or off, and change the time (on Linux also the time
zone). Each automatic run syncs every profile. **Apply** changes the system scheduler at once; **Turn all off** removes every automatic run. What the tab shows
is read from the scheduler itself, so it is also right after `mirror.py schedule ...` or `make schedule...` on the
command line. Scheduled runs read the settings and projects saved on the Setup tab each time they start. More in
[scheduling](scheduling.md).

## Logs

A bar per sync (new commits created; a striped bar is far taller than the others and cut to fit) from your `mirror.log`, and the log itself, newest first, with a filter for
warnings and errors. Tokens inside URLs are shown as `***`. See [logs](logs.md).

## Security

The page can change your settings and push to your mirror, so it is locked down:

- The server listens on `127.0.0.1` only: other computers cannot reach it.
- Every request must carry a random session key, created when the page starts. The key is in the link's `#` part, which
  the browser never sends to any server or in a referrer; the page removes it from the address bar.
- The browser is not opened with that key. A program's arguments can be read by other users of the computer, so the browser
  gets a one-time launch code (`#c=`) instead. The page trades that code for the session key once. The link printed in the
  terminal carries the session key (`#t=`) and works as before.
- If the launch code is used a second time, someone else has it too: the page stops and a warning is printed. Start the
  page again with `mirror.py ui`.
- A request must name this server (`127.0.0.1:<port>` or `localhost:<port>`) as its host, so another website cannot
  reach it through a DNS trick. Changes must come from the page itself, as JSON, so another site cannot submit a form
  to it.
- The page loads nothing from the internet (no fonts, scripts or images from elsewhere), and a content security policy
  forbids it. It cannot be shown inside another site's frame.
- Token values are never sent to the page, and any token inside a URL is shown as `***` in the output.
- A malformed request (a bad `Content-Length`, a value that should be a number but is not) gets a `400` answer.
