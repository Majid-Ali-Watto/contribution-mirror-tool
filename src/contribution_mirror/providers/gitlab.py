"""GitLab (gitlab.com and self-managed). Merge requests you opened and merge requests you approved."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from urllib.parse import quote

from ..logsetup import warn
from ..settings import API_WORKERS
from .base import Provider, Token, run_cli


class GitLab(Provider):
    name = "gitlab"
    label = "GitLab"
    has_activity = True
    reviews = True                  # approvals: GitLab has no "submitted review" like GitHub
    issues = True
    work_envs = ("WORK_GITLAB_TOKEN",)
    env_vars = ("GITLAB_TOKEN", "GITLAB_ACCESS_TOKEN")
    api_url_env = "WORK_GITLAB_API_URL"
    git_user = "oauth2"

    def api_base(self, scope):
        return f"https://{scope}/api/v4"

    def headers(self, tok):
        return {"Authorization": f"Bearer {tok.secret}"}

    def cli_tokens(self, scope, only_user=None):
        out = run_cli(["glab", "config", "get", "token", "--host", scope])
        if out:
            yield Token("glab", out)

    def whoami(self, api):
        return api.get("/user")["username"]

    def score(self, api, login, repo):
        try:
            api.get(f"/projects/{quote(repo, safe='')}")
        except Exception:
            return (0, 0)
        return (0, 1)                                # GitLab cannot filter commits by account name: access only

    def project_ids(self, api, repos):
        """Ids of the listed projects, or None if any of them cannot be looked up (then nothing is filtered: an event
        is never dropped because of a lookup that failed)."""
        try:
            with ThreadPoolExecutor(API_WORKERS) as ex:
                return set(ex.map(lambda repo: api.get(f"/projects/{quote(repo, safe='')}")["id"], repos))
        except Exception:  # noqa: BLE001 - see docstring
            warn("GitLab: could not look up a listed project, so merge requests are not limited to the listed "
                 "projects this run")
            return None

    def _events(self, api, repos, since, wanted):
        """{(action, target type): [timestamps]} of your events since a date, in the listed projects."""
        if "me" not in api.cache:                               # asked once: fetch and fetch_issues both need it
            # GitLab events name the project, not its group
            api.cache["me"] = api.get("/user")["id"], self.project_ids(api, repos) if repos else None
        uid, ids = api.cache["me"]
        after = (since - timedelta(days=1)).isoformat()     # the events API's `after` is exclusive
        return {(action, target): [e["created_at"] for e in api.pages(f"/users/{uid}/events", action=action,
                                                                      target_type=target, after=after)
                                   if ids is None or e.get("project_id") in ids]
                for action, target in wanted}

    def fetch(self, api, login, repos, since, paused=frozenset()):   # filtered by listed project ids
        ev = self._events(api, repos, since, [("created", "merge_request"), ("approved", "merge_request")])
        return ev[("created", "merge_request")], ev[("approved", "merge_request")]

    def fetch_issues(self, api, login, repos, since, paused=frozenset()):
        return self._events(api, repos, since, [("created", "issue")])[("created", "issue")]
