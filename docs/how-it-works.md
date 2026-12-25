# How it works

## What it reads and writes

- **Reads** (from work repos): the author email and author date of each commit, plus its hash, which is kept only in memory during the run so that a commit found in two listed repos (a fork, or the same project cloned twice) counts once. For commits whose message contains one of your work emails, the message is read too, in memory, only to find a `Co-authored-by:` line naming you. No paths are read, and by default no hash or message is stored or written.
- **Reads** (from your work host's REST API, using a login found automatically): only the timestamp of each pull / merge request you opened, each review you made and each issue you opened in the last 365 days, in the repos of the owners (organisations, users, workspaces) of the projects you listed (on GitLab: the listed projects), as far as each host provides them: see [hosts](hosts.md). Nothing else is stored (no titles, repos, PR numbers).
- **Never copies** into the mirror: code, file names, paths or pull request titles. Commit messages, hashes and project names are copied only if you [turn that on](configuration.md#copying-more-than-the-date) (`MIRROR_COPY`).
- **Writes**: empty commits with the message `mirror` (or the details you chose), your personal name and email, and the original date, into the mirror repo only. The mirror folder must be one this tool made or marked as its own ([configuration](configuration.md#the-mirror-folder)).
- **Never modifies** your work: before scanning it runs `git fetch` in the work clones, which only updates remote-tracking refs (no branches, working tree, uncommitted changes or `--prune`). Repos that are not cloned locally are cloned as a bare, tree-less clone (commit metadata only: a few hundred KB for a small project, tens of MB for a long history, and everything if the host does not support tree-less clones) and **kept between runs** in `~/contribution-mirror-clones` (private to you), so each later run only fetches new commits. The clone of a project you remove from the list is deleted by the next run. With `MIRROR_CLONE_CACHE=off` they go into a temporary folder inside your log folder instead (`tmp/`, private to you, not the system temp folder) and are **deleted right after** the scan ([configuration](configuration.md)).
- A run that is stopped still cleans up. On Linux and macOS, SIGTERM (the page's **Stop**, or a scheduler stopping the job) ends the run through its cleanup, and the page's Stop also ends git and every other program the run started. On Windows the process tree is ended, so the cleanup may not run: the next run empties `tmp/` before it starts (under the run lock), so nothing is left behind for long.
- A host that ignores the tree-less filter (`--filter=tree:0`) sends the full file contents into the clone. That is why the clones are kept in owner-only folders, never in a shared temp folder.
- Repo folder names appear **only** in the local log, never in the mirror repo (unless `MIRROR_COPY` includes `repo`).

## The steps of a run

`mirror.py sync` loads your settings (`config.py`), runs the core (`cli.py`, below), then pushes (`push.py`). The core runs
these in order; each step lives in its own module:

Before the core, `sync` fetches your personal repo and builds on what is already there (`mirror_repo.py`), so running it on a second computer, or with a new mirror folder, never adds a date twice. Only one run at a time is allowed (`runlock.py`).

1. **Choose projects** (`repos.py`): the entries of your project list (`repos.json`), paths and URLs of any host.
2. **Find a login** (`credentials.py`, `providers/`): lazily, once per host, only when needed.
3. **Read commit dates** (`scan.py`, `gitutil.py`): fetch each local clone, or clone (or update the kept clone of) each URL, in parallel; stream `git log` line by line.
4. **Read the mirror** (`mirror_repo.py`): which timestamps are already in it.
5. **PRs, reviews and issues** (`activity.py`, `providers/`, `httpapi.py`, `state.py`): ask each host in its own API, only for the window that is not already covered.
6. **Compare** (`report.py`): what is new, and which source it came from.
7. **Write** (`mirror_repo.py`): one `git fast-import` creates all the new commits. Then the push (`push.py`).

## What gets counted

**PRs and reviews** (on whenever a login that can see your projects is found; `--no-api` turns it off): the pull / merge requests you opened and the reviews you made, last 365 days, for the hosts that expose them ([hosts](hosts.md)). On GitHub that is PRs opened (search, by creation time) and every review submitted on other people's PRs; GitHub hides private-org items from the contributions GraphQL API, so search finds the pull requests; your reviews on them are then read with GraphQL, 50 pull requests per request (REST, one request per pull request, for any GraphQL cannot answer). Each becomes one empty commit, deduplicated by timestamp on re-runs. Mirrored items older than 365 days are never removed, so the mirror keeps them.

**Issues you opened** (same switch and window as PRs and reviews): GitHub counts them on your graph, so they are mirrored from GitHub (search, by creation time), GitLab (your issue events in the listed projects) and Gitea / Forgejo (issue search by creator). Bitbucket and Azure DevOps have no such list.

**Date limits:** with `MIRROR_SINCE` / `MIRROR_UNTIL` (or `--since` / `--until`), every date outside the range is left out, commits and API items alike; the run prints how many. Dates already in the mirror stay. By default the range starts at [the last successful sync](configuration.md#from-the-last-successful-sync).

**Commits:** `git log --branches --tags --remotes` is used (merge commits included, because GitHub counts merges you author on the default branch). Not `--all`: that would also count your latest stash (as 2-3 commits) and backup refs. So these are included:

- Local branches, tags, and remote-tracking branches. The work repos are fetched at the start of every run, so stale clones are not a problem. If a fetch fails (offline, no access), a warning is logged and the local data is used.
- Unmerged feature-branch commits, which GitHub itself would not count in the work repo.
- Merge commits (git lists each commit once, so none is counted twice).
- Commits by someone else that name you in a `Co-authored-by: Name <your work email>` line (pair programming, a squash merge someone else made): GitHub counts those for every co-author. A commit is counted once even if it is yours and also names you.
- A commit that is in several listed repos (a fork and its parent, the same project cloned twice) is counted once.
- Rebased or cherry-picked commits have different hashes, so they can count twice.
- The mirror only grows. Deleting or rewriting a branch later does not remove commits already mirrored.

## Caveats

- Commits count on GitHub only if the author email is verified on your account, they are on the repo's default branch, and the repo is not a fork.
- The graph can take a few minutes to refresh.
- Check your employer's policy before using this. Commit timestamps are still information about work done for them.
- Push with your **personal** credentials only, not a work-managed account.
