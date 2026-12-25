# Configuration

Both files can also be edited on the setup page: `python3 -I src/mirror.py ui` ([GUI](gui.md)). `python3 -I src/mirror.py setup`
(or `make setup`) creates them from the templates if they are missing, and prints where they are. The templates' example
values (`you@company.com`, `your-user/work-contributions`, the example repos) count as not filled in: a run stops and says
which ones to replace, and example entries in the project list are never cloned.

Your private values are kept in two files that are not part of the code, so the repo is safe to publish and every user has
their own:

| File | Holds | Template |
| --- | --- | --- |
| your settings file, `.env` | Emails, name, mirror folder and remote, optional overrides | `src/contribution_mirror/templates/env.example` |
| your project list, `repos.json` | Your projects: local clone paths and/or git URLs | `src/contribution_mirror/templates/repos.example.json` |

## Where the files are

The files go in the per-user folders of your operating system, so updating, cleaning (`git clean -fdx`) or installing the
tool never touches them:

| System | Settings file and project list | Logs: `mirror.log`, `api-state.json`, `mirror.lock`, the temporary clones in `tmp/` |
| --- | --- | --- |
| Linux | `~/.config/contribution-mirror` (`$XDG_CONFIG_HOME` is respected) | `~/.local/state/contribution-mirror` (`$XDG_STATE_HOME` is respected) |
| macOS | `~/Library/Application Support/contribution-mirror` | `~/Library/Logs/contribution-mirror` |
| Windows | `%APPDATA%\contribution-mirror` | `%LOCALAPPDATA%\contribution-mirror\logs` |

Two rules keep existing setups where they are:

- A checkout that already has `config/.env` or `config/repos.json` keeps using `config/` in the project folder, and one
  that already has `logs/` keeps using `logs/`.
- `MIRROR_ENV_FILE`, `MIRROR_REPOS_FILE` and `MIRROR_LOG_DIR` (set in your shell, not in the file) override each file or
  folder.

`mirror.py setup` prints the paths in use. On Linux and macOS the two files, `mirror.log` (with its rotated copies) and `api-state.json` are owner-only
(mode 600), and the folders the tool creates are owner-only too (mode 700).

## The settings file (`.env`)

Plain `KEY=VALUE` lines, one per line. Comments go on their own line (no inline comments). The file is parsed, never executed as shell.

**Required**

| Key | Meaning |
| --- | --- |
| `WORK_EMAIL` | Your author email in the work repos. Several: separate with spaces. |
| `PERSONAL_NAME` | Author name of the mirror commits. |
| `PERSONAL_EMAIL` | Author email of the mirror commits. Must be **verified** on your personal GitHub account, otherwise they will not show on your graph. |
| `EXPECTED_REMOTE` | Remote of the mirror repo. `sync` refuses to push to any other repo. Any URL form works (ssh or https): only `owner/repo` is compared. The mirror can be on any host, but GitHub is the one verified to show history on your graph: see [hosts](hosts.md#source-host-and-mirror-host). |

**Optional** (normally not needed)

| Key | Meaning |
| --- | --- |
| `MIRROR_DIR` | Local folder of the mirror repo. Default `~/work-contributions`. Created if missing. See [the mirror folder](#the-mirror-folder). |
| `WORK_TOKEN` | Force one login by token for every host whose kind is known: the public hosts, and servers named in `GIT_HOST_PROVIDERS` or given a `WORK_<HOST>_API_URL`. A server recognised only by probing it never receives it. |
| `WORK_GITHUB_TOKEN`, `WORK_GITLAB_TOKEN`, `WORK_BITBUCKET_TOKEN`, `WORK_AZURE_DEVOPS_TOKEN`, `WORK_GITEA_TOKEN` | Force one login for that host by token (read access to pull requests and repository metadata; authorize it for SSO if your organisation uses it). See [hosts](hosts.md). |
| `WORK_GH_USER` | Force one `gh` account as your GitHub work account. |
| `WORK_<HOST>_API_URL` | Self-hosted servers whose API is not at the usual place, e.g. `WORK_GITHUB_API_URL=https://github.example.com/api/v3`. Hosts: `GITHUB`, `GITLAB`, `BITBUCKET`, `AZURE_DEVOPS`, `GITEA`. |
| `GIT_HOST_PROVIDERS` | Tell the tool what a self-hosted server is, e.g. `git.corp.com=gitlab,code.corp.com=gitea`. |
| `MIRROR_PR_REVIEWS` | `off` mirrors commits only (no pull requests, reviews or issues). |
| `MIRROR_SINCE`, `MIRROR_UNTIL` | Only mirror dates on or after / on or before a day, `YYYY-MM-DD` (e.g. when you joined or left). Each date is compared by its calendar day in its own time zone, as the graph shows it. Dates already in the mirror are never removed. `MIRROR_UNTIL` empty: no limit. `MIRROR_SINCE` empty: [from the last successful sync](#from-the-last-successful-sync); `off`: no limit. |
| `MIRROR_COPY` | What else to copy from each new commit besides its date: `subject` or `message`, `hash`, `repo`. Empty: nothing. See [copying more than the date](#copying-more-than-the-date). |
| `PERSONAL_SSH_KEY` | SSH key used **only** for pushing to the mirror (handy for unattended runs without an agent). Any path works, spaces included. |
| `MIRROR_LOG_DIR` | Where `mirror.log`, `api-state.json`, `mirror.lock` and the temporary clones (`tmp/`) go. Default: your log folder (see [where the files are](#where-the-files-are)). |
| `MIRROR_CLONE_CACHE` | The folder in which the clones of URL entries are kept between runs, so later runs only fetch new commits (faster for long histories). Default: empty = `~/contribution-mirror-clones`, created owner-only. `off`: temporary clones, deleted after each run. The kept clones hold the commit metadata of those repos (authors, dates, messages; no file contents unless the host ignores tree-less clones), so keep the folder private and out of a cloud-synced folder (Documents is often synced to iCloud or OneDrive). The clone of a project you remove from the list is deleted by the next run; nothing else in the folder is touched. |
| `MIRROR_ENV_FILE` | (Set in your shell, not in the file) path of a different settings file. |
| `MIRROR_REPOS_FILE` | (Set in your shell, not in the file) path of a different project list for `sync`. |

A variable already set in your shell overrides the file. Keep the file private: `mirror.py setup` creates it with mode 600, and
the page keeps it that way. This matters most if it holds a token: on Linux and macOS each run warns if other users can read it.

## From the last successful sync

While `MIRROR_SINCE` is empty, a sync reads dates from the day of the last successful sync, and moves that day forward
when it is done (`last-sync.json` in your log folder). There is no limit, so everything is read:

- on the first sync, and when the mirror has no commits;
- after the setup changed: a project added, removed, paused or resumed, another email, mirror, `MIRROR_UNTIL` or GitHub user;
- when only some folders are synced (`sync <folder>`).

The day moves only when everything could be read and pushed. A sync with any warning (e.g. a project that could not be
fetched) keeps the older day, so nothing from that project is skipped.

**Dates that turn up late are left out**: commits made before that day but pushed or fetched after it. The run says how
many (`left out: ...`), and so do the page, the log and the notification of an automatic run. To add them, set
`MIRROR_SINCE=off` (on the page: untick **From the last successful sync** and empty the day) and sync. If you often push
work days later, keep it `off`: a sync never adds a date twice either way.

## Copying more than the date

By default a mirror commit has only the original date and the message `mirror`. `MIRROR_COPY` (on the page: **More options >
Copy from each commit**) adds more, comma-separated, e.g. `MIRROR_COPY=subject,hash`:

| Value | What the mirror commit gets |
| --- | --- |
| `subject` | the first line of the original message |
| `message` | the whole message |
| `hash` | a line `Source-commit: <hash>` |
| `repo` | a line `Source-repo: <name>` (the folder's or repo's name) |

- **This is information about your work.** It is pushed to your mirror repo: check your employer's policy and keep the repo
  private. `mirror.py doctor` warns if it is public.
- Only commits added from then on get the details. Commits already in the mirror are not rewritten, and turning it off
  later does not remove what was pushed.
- Pull requests, reviews and issues are always dates only. Code, file names and paths are never copied.
- A copied message cannot act on your git host: references (`#12`, `acme/app#12`), `@names` and links are broken with an
  invisible character, so nothing is closed, linked or notified. Lines that credit a person (`Co-authored-by:`,
  `Signed-off-by:`) are left out, and credentials in URLs become `***`. Other text is copied as it is, so a secret written
  in a message would be copied too.

## The project list (`repos.json`)

List your projects. **Each entry is either a local clone path or a git URL, in any mix:**

```json
{
  "repos": [
    "/path/to/a-repo-you-have-cloned",
    "git@github.com:YourOrg/a-repo-over-ssh.git",
    "https://github.com/YourOrg/a-repo-over-https.git"
  ]
}
```

- **Local path:** must be a git repo (contain `.git`); read directly, nothing is searched inside it. `~` is expanded. It is `git fetch`ed first so a stale clone does not hide commits. Listing a folder means trusting it as you would when running `git` in it: git applies that repo's own `.git/config`, which can name programs to run (`core.sshCommand`, a credential helper). A clone you made is safe (a clone never copies the remote's config); be careful with a repo folder unpacked from an archive someone sent you.
- **URL** (ssh, https, or an ssh host alias from your `~/.ssh/config`; any host, see [hosts](hosts.md)): for repos you have not cloned. The first run makes a bare, tree-less clone (commit metadata only) in `~/contribution-mirror-clones` (`MIRROR_CLONE_CACHE`, private to you) and reads only the commit timestamps; later runs fetch the new commits into it. With `MIRROR_CLONE_CACHE=off`, each run clones into a temporary folder inside your log folder (`tmp/`) and deletes it afterwards.
- Duplicates are ignored, and a URL that is the same `owner/repo` as the `origin` of a listed local repo is skipped (whatever the spelling). A commit that is in two listed repos anyway (a fork, a second clone) is counted once.
- **Older format:** files written before paths and URLs were merged into one list have the URLs under a separate `"remote_repos"` key. That still works (each run prints a short note); to update, move those URLs into `"repos"` and delete the key.
- A path that is missing or not a git repo is skipped with a warning (on stderr); the rest still run. A file that is not valid JSON, or not `{"repos": [...]}`, stops the run with a message saying so. The file is read as UTF-8 (a BOM from a Windows editor is fine).
- The owners of the listed repos also decide which pull requests and reviews count: activity in other organisations or in your own side projects is left out (on GitLab: activity outside the listed projects).
- To add a project, add a line. No code change and no other setup needed: see [authentication](authentication.md).
- **Pausing a project** keeps it on the list without reading it: name it again under `"paused"` (or use **Pause** on
  the [page](gui.md#setup)). Runs skip its commits and its pull requests, reviews and issues, and print how many
  projects are paused. Dates already in your mirror stay. **Resuming** (taking it off `"paused"`) brings everything
  back at the next run, including what happened while it was paused: the commits are in git, and the next pull request
  scan of that host is a full one because its project list changed.

  ```json
  {
    "repos": ["/path/to/clone", "git@github.com:YourOrg/old-project.git"],
    "paused": ["git@github.com:YourOrg/old-project.git"]
  }
  ```
- Precedence: `--src`, or folder names passed to `sync`, replace the list. Without a project list and without `--src`, a run stops with an error that says to run `mirror.py setup` or pass `--src`. It never scans other folders by itself.
- A different file can be used with `--repos-file <path>`.

## Profiles (several setups)

A profile is a separate setup with its own settings file and project list, for example one per employer, or a current
and a former job. Each profile can push to the same mirror repo or to another one.

- The usual files are the **default** profile. Profile `NAME` keeps its files in `profiles/NAME/` next to them
  (`profiles/NAME/.env` and `profiles/NAME/repos.json`). A name is up to 40 letters, digits, `-` and `_`.
- Choose one for a command with `--profile NAME` before the command: `mirror.py --profile acme setup` creates its files,
  `mirror.py --profile acme sync` syncs it. `MIRROR_PROFILE=acme` in your shell does the same.
- On the page, the **Profile** menu at the top switches every tab to that profile; **New profile…** adds one (its files are
  created when you first save).
- **Automatic runs sync every profile** that has a settings file, one after the other.
- All profiles share the log folder (one log, one run lock); each keeps its own `api-state-NAME.json`, so their logins
  do not mix.

## The mirror folder

The mirror is a local git repo, at `MIRROR_DIR`, that the tool writes the empty commits into and pushes to `EXPECTED_REMOTE`.
A folder that happens to be a git repo may hold real work, so the tool only writes to a repo it can recognise as the mirror:

- A repo the tool creates is marked with the git setting `contribution-mirror.mirror=true`.
- An existing folder without that mark is used only if every commit in it is a mirror commit (an empty tree, message
  `mirror`), and is then marked. Otherwise the run stops with a message and writes nothing.

If your personal repo started with a README, its first commit is not a mirror commit, so a clone of it on a second computer
is refused. Mark that clone yourself, once:

```bash
git -C ~/work-contributions config contribution-mirror.mirror true
```
