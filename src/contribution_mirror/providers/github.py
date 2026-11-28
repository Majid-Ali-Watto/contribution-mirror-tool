"""GitHub (github.com and GitHub Enterprise Server). PRs opened and every review submitted."""
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import math

from ..logsetup import warn
from ..settings import API_WORKERS, SEARCH_CAP
from .base import Provider, Token, listed_owners, owned_by, run_cli


def search_items(api, base_q, field, a, b):
    """All PRs matching `base_q` with `field` (created/updated) in the inclusive date range [a, b].
    GitHub search stops at 1000 results, so a range that would overflow is split in two (nothing is dropped)."""
    q = f"{base_q} {field}:{a.isoformat()}..{b.isoformat()}"
    first = api.get("/search/issues", q=q, per_page=100, page=1)
    total = first["total_count"]
    if total > SEARCH_CAP and a < b:
        mid = a + (b - a) // 2
        return search_items(api, base_q, field, a, mid) + search_items(api, base_q, field, mid + timedelta(days=1), b)
    if total > SEARCH_CAP:
        warn(f"more than {SEARCH_CAP} results on {a}: some may be missing")
    items = first["items"]
    for page in range(2, math.ceil(min(total, SEARCH_CAP) / 100) + 1):
        items += api.get("/search/issues", q=q, per_page=100, page=page)["items"]
    return items


def repo_of(item):
    """'owner/repo' of a search result (from its repository_url), or '' if the host did not say."""
    url = item.get("repository_url") or ""
    return url.split("/repos/", 1)[-1] if url else ""


def pr_reviews(api, repo, number, login, since):
    """Submission times of `login`'s reviews on one PR (all pages)."""
    out, page = [], 1
    while True:
        batch = api.get(f"/repos/{repo}/pulls/{number}/reviews", per_page=100, page=page)
        out += [r["submitted_at"] for r in batch
                if (r.get("user") or {}).get("login") == login and r.get("submitted_at")
                and r["submitted_at"][:10] >= since.isoformat()]
        if len(batch) < 100:
            return out
        page += 1


GRAPHQL_BATCH = 50          # pull requests per GraphQL query (each brings up to 100 of your reviews)
REVIEWS_QUERY = """query($ids: [ID!]!, $login: String!) {
  nodes(ids: $ids) { ... on PullRequest { id reviews(first: 100, author: $login) {
    nodes { submittedAt } pageInfo { hasNextPage } } } }
}"""


def graphql_api(api):
    """The GraphQL endpoint next to a REST API: api.github.com -> /graphql, an Enterprise server's /api/v3 ->
    /api/graphql (WORK_GITHUB_API_URL may name either form)."""
    prefix = api.prefix
    return api.at(prefix[:-len("/v3")] + "/graphql" if prefix.endswith("/api/v3") else prefix + "/graphql")


def graphql_reviews(api, prs, login, since):
    """Submission times of `login`'s reviews on `prs` ([(repo, number, node id)]), GRAPHQL_BATCH pull requests per
    request instead of one request each. Returns (times, the pull requests it could not answer completely): those are
    asked one by one (pr_reviews), as is everything if the server has no GraphQL (an old Enterprise server)."""
    gql, times, left = graphql_api(api), [], []
    with_id = [p for p in prs if p[2]]
    left += [p for p in prs if not p[2]]
    for i in range(0, len(with_id), GRAPHQL_BATCH):
        batch = with_id[i:i + GRAPHQL_BATCH]
        try:
            data = gql.post("", {"query": REVIEWS_QUERY, "variables": {"ids": [p[2] for p in batch], "login": login}})
            nodes = (data or {}).get("data", {}).get("nodes")
        except Exception:  # noqa: BLE001 - no GraphQL here: the REST calls still work
            left += with_id[i:]                            # and the next batches would fail the same way
            break
        if not isinstance(nodes, list) or len(nodes) != len(batch):
            left += batch
            continue
        for pr, node in zip(batch, nodes):
            reviews = (node or {}).get("reviews")
            if not reviews or (reviews.get("pageInfo") or {}).get("hasNextPage"):
                left.append(pr)                            # not visible this way, or more than 100 reviews by you
                continue
            times += [r["submittedAt"] for r in reviews.get("nodes") or []
                      if r.get("submittedAt") and r["submittedAt"][:10] >= since.isoformat()]
    return times, left


class GitHub(Provider):
    name = "github"
    label = "GitHub"
    has_activity = True
    reviews = True
    issues = True
    work_envs = ("WORK_GITHUB_TOKEN",)
    env_vars = ("GH_TOKEN", "GITHUB_TOKEN")
    enterprise_env_vars = ("GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN")
    api_url_env = "WORK_GITHUB_API_URL"
    git_user = "x-access-token"

    def api_base(self, scope):
        return "https://api.github.com" if scope == "github.com" else f"https://{scope}/api/v3"

    def headers(self, tok):
        return {"Authorization": f"Bearer {tok.secret}", "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28"}

    def env_token_vars(self, scope):
        """GH_TOKEN / GITHUB_TOKEN are github.com tokens (as for the gh CLI); a GitHub Enterprise server has its own."""
        return self.env_vars if scope == "github.com" else self.enterprise_env_vars

    def cli_tokens(self, scope, only_user=None):
        """Every account logged in to the gh CLI for this host (or just `only_user`)."""
        status = run_cli(["gh", "auth", "status", "--hostname", scope], any_status=True)
        if status is None:
            return                                  # gh is not installed
        found = list(dict.fromkeys(re.findall(r"Logged in to \S+ (?:account|as) (\S+)", status)))
        for acc in ([only_user] if only_user else found or [None]):
            out = run_cli(["gh", "auth", "token", "--hostname", scope] + (["--user", acc] if acc else []))
            if out:
                yield Token(f"gh:{acc}" if acc else "gh", out, explicit=bool(only_user))

    def whoami(self, api):
        return api.get("/user")["login"]

    def score(self, api, login, repo):
        try:
            commits = api.get(f"/repos/{repo}/commits", author=login, per_page=1)
        except Exception:
            return (0, 0)                          # this account cannot see that repo
        return (1 if commits else 0, 1)

    def fetch(self, api, login, repos, since, paused=frozenset()):
        end = datetime.now(timezone.utc).date() + timedelta(days=1)   # +1: tolerate clock/timezone skew
        with ThreadPoolExecutor(2) as ex:
            f_prs = ex.submit(search_items, api, f"author:{login} type:pr", "created", since, end)
            f_rev = ex.submit(search_items, api, f"reviewed-by:{login} type:pr -author:{login}", "updated", since, end)
            prs, reviewed = f_prs.result(), f_rev.result()
        owners = listed_owners(repos)
        pr_times = [i["created_at"] for i in prs if owned_by(repo_of(i), owners, paused)]
        jobs = [(repo_of(i), i["number"], i.get("node_id")) for i in reviewed if owned_by(repo_of(i), owners, paused)]
        del prs, reviewed
        review_times, left = graphql_reviews(api, jobs, login, since)
        with ThreadPoolExecutor(API_WORKERS) as ex:
            review_times += [t for ts in ex.map(lambda j: pr_reviews(api, j[0], j[1], login, since), left) for t in ts]
        return pr_times, review_times

    def fetch_issues(self, api, login, repos, since, paused=frozenset()):
        end = datetime.now(timezone.utc).date() + timedelta(days=1)
        found = search_items(api, f"author:{login} type:issue", "created", since, end)
        owners = listed_owners(repos)
        return [i["created_at"] for i in found if owned_by(repo_of(i), owners, paused)]
