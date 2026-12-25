"""A small JSON-over-HTTPS client shared by all providers: keep-alive per thread, retries on rate limits and 5xx."""
import http.client
import json
import threading
import time
from email.utils import parsedate_to_datetime
from urllib.parse import urlencode, urlsplit

from .logsetup import warn

LOOPBACK = ("localhost", "127.0.0.1", "::1")
MAX_RESPONSE = 32 * 1024 * 1024       # a list page is well under 1 MB: a bigger answer is refused, not held in memory
MAX_WAIT = 90                         # longest wait before one retry, whatever the server asks


class ApiError(RuntimeError):
    """The server answered, but not with success. `status` is the HTTP status."""
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def wait_seconds(status, headers, attempt, now=None):
    """Seconds to wait before retrying a 403/429/5xx answer, or None if it must not be retried (a 403/429 that is not
    a rate limit: no access). `headers` are lowercase. Retry-After may be seconds or an HTTP date; anything a server
    sends that is not readable falls back to the usual backoff instead of failing the request."""
    now = time.time() if now is None else now
    wait = None
    retry_after = (headers.get("retry-after") or "").strip()
    if retry_after:
        try:
            wait = float(retry_after)
        except ValueError:
            try:
                wait = parsedate_to_datetime(retry_after).timestamp() - now
            except (TypeError, ValueError, IndexError, OverflowError):
                wait = None
    if wait is None and headers.get("x-ratelimit-remaining") == "0" and headers.get("x-ratelimit-reset"):
        try:
            wait = float(headers["x-ratelimit-reset"]) - now + 1
        except ValueError:
            wait = None
    if wait is None and status in (403, 429) and not retry_after and headers.get("x-ratelimit-remaining") != "0":
        return None                                       # forbidden (e.g. no access), not a rate limit
    if wait is None:
        wait = 2 ** attempt
    return min(max(0.0, wait), MAX_WAIT)


class Api:
    """Client for one API base URL with fixed headers (the provider decides how a token is sent): GET, and POST of a
    JSON query (GitHub's GraphQL reads with POST; nothing is ever changed on a server).
    Tokens only ever travel over https; plain http is accepted for loopback addresses (tests, local mirrors)."""
    def __init__(self, base_url, headers=None):
        base = urlsplit(base_url)
        self.scheme = base.scheme or "https"
        self.host, self.prefix = base.netloc, base.path.rstrip("/")
        if self.scheme != "https" and not (self.scheme == "http" and (base.hostname or "") in LOOPBACK):
            raise ValueError(f"refusing to send credentials over {self.scheme}:// to {self.host}")
        self.headers = {"Accept": "application/json", "User-Agent": "git-contribution-mirror", **(headers or {})}
        self.local = threading.local()
        self.cache = {}                         # what a provider looked up through this client (one host, one run)

    def at(self, path):
        """The same server and headers at another base path (e.g. GitHub Enterprise's /api/graphql next to /api/v3)."""
        return Api(f"{self.scheme}://{self.host}{path}", self.headers)

    def _connect(self):
        cls = http.client.HTTPSConnection if self.scheme == "https" else http.client.HTTPConnection
        return cls(self.host, timeout=30)

    def _target(self, path, params):
        if path.startswith(("http://", "https://")):      # absolute link from a "next page" field
            u = urlsplit(path)
            if u.netloc != self.host:
                raise ValueError(f"refusing to follow a link to another host: {u.netloc}")
            return u.path + (f"?{u.query}" if u.query else "")
        return self.prefix + path + ("?" + urlencode(params, doseq=True) if params else "")

    def get(self, path, **params):
        """Decoded JSON of a successful GET. Raises ApiError for any other final status."""
        return self.get_with_headers(path, **params)[0]

    def get_with_headers(self, path, **params):
        """(decoded JSON, response headers as a lowercase dict)."""
        return self._request("GET", self._target(path, params))

    def post(self, path, payload):
        """Decoded JSON answer to a JSON body POSTed to `path` (a read-only query, such as GraphQL)."""
        return self._request("POST", self._target(path, None), json.dumps(payload).encode())[0]

    def _request(self, method, url, data=None):
        request_headers = self.headers if data is None else {**self.headers, "Content-Type": "application/json"}
        for attempt in range(6):
            try:
                if getattr(self.local, "conn", None) is None:
                    self.local.conn = self._connect()
                self.local.conn.request(method, url, body=data, headers=request_headers)
                r = self.local.conn.getresponse()
                body = r.read(MAX_RESPONSE + 1)
            except (OSError, http.client.HTTPException):
                if getattr(self.local, "conn", None) is not None:
                    self.local.conn.close()     # release the socket; reconnect on the next attempt
                self.local.conn = None
                time.sleep(min(2 ** attempt, 20))
                continue
            if len(body) > MAX_RESPONSE:
                self.local.conn.close()         # the rest of the answer is still unread: this connection is done
                self.local.conn = None
                raise ApiError(r.status, f"API answer for {url} is larger than {MAX_RESPONSE // 2**20} MB, refused")
            headers = {k.lower(): v for k, v in r.getheaders()}
            if r.status == 200:
                return (json.loads(body) if body else None), headers
            if r.status in (403, 429) or r.status >= 500:
                wait = wait_seconds(r.status, headers, attempt)
                if wait is None:
                    raise ApiError(r.status, f"API {r.status} for {url}: {body[:200]!r}")
                if wait >= 10:                  # a long silent pause looks like a hang
                    warn(f"{self.host} asks to wait (HTTP {r.status}): retrying in {wait:.0f}s")
                time.sleep(wait)
                continue
            raise ApiError(r.status, f"API {r.status} for {url}: {body[:200]!r}")
        raise ApiError(0, f"API: giving up on {url} after retries")

    def pages(self, path, page_param="page", size_param="per_page", size=100, key=None, max_pages=1000, **params):
        """Yield every item of a page-numbered list endpoint (`key` names the list inside an object response)."""
        for page in range(1, max_pages + 1):
            data = self.get(path, **{page_param: page, size_param: size}, **params)
            items = data.get(key, []) if key else data
            yield from items
            if len(items) < size:
                return
