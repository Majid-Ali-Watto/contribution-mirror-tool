import unittest
from unittest import mock

import _path  # noqa: F401
from _server import FakeHost
from contribution_mirror import httpapi
from contribution_mirror.httpapi import Api, ApiError


class Client(unittest.TestCase):
    def test_get_sends_headers_and_decodes_json(self):
        with FakeHost() as host:
            host.routes["/x"] = (200, {"ok": 1})
            self.assertEqual(Api(host.url, {"Authorization": "Bearer t"}).get("/x", a="1"), {"ok": 1})
            self.assertEqual((host.requests[0]["auth"], host.requests[0]["query"]), ("Bearer t", {"a": "1"}))

    def test_list_parameters_are_repeated(self):
        with FakeHost() as host:
            host.routes["/x"] = (200, [])
            Api(host.url).get("/x", state=["OPEN", "MERGED"])
            self.assertEqual(host.requests[0]["query"]["state"], ["OPEN", "MERGED"])

    def test_pages_walk_until_a_short_page(self):
        with FakeHost() as host:
            host.routes["/items"] = lambda q: (200, list(range(100)) if q["page"] == "1" else [100, 101])
            self.assertEqual(len(list(Api(host.url).pages("/items"))), 102)
            self.assertEqual([r["query"]["page"] for r in host.requests], ["1", "2"])

    def test_forbidden_is_an_error_not_a_retry_loop(self):
        with FakeHost() as host, mock.patch.object(httpapi.time, "sleep") as sleep:
            host.routes["/x"] = (403, {"message": "no"})
            with self.assertRaises(ApiError) as cm:
                Api(host.url).get("/x")
            self.assertEqual(cm.exception.status, 403)
            sleep.assert_not_called()
            self.assertEqual(len(host.requests), 1)

    def test_server_errors_are_retried_then_succeed(self):
        with FakeHost() as host, mock.patch.object(httpapi.time, "sleep"):
            answers = iter([(500, {}), (502, {}), (200, {"ok": True})])
            host.routes["/x"] = lambda q: next(answers)
            self.assertEqual(Api(host.url).get("/x"), {"ok": True})

    def test_an_oversized_answer_is_refused(self):
        with FakeHost() as host, mock.patch.object(httpapi, "MAX_RESPONSE", 50):
            host.routes["/x"] = (200, {"data": "y" * 100})
            with self.assertRaisesRegex(ApiError, "larger than"):
                Api(host.url).get("/x")

    def test_a_link_to_another_host_is_never_followed(self):
        with FakeHost() as host:
            with self.assertRaisesRegex(ValueError, "another host"):
                Api(host.url, {"Authorization": "Bearer secret"}).get("https://evil.example.com/steal")

    def test_absolute_next_link_on_the_same_host_works(self):
        with FakeHost() as host:
            host.routes["/page2"] = (200, {"values": [2]})
            self.assertEqual(Api(host.url).get(f"{host.url}/page2?x=1"), {"values": [2]})
            self.assertEqual(host.requests[0]["query"], {"x": "1"})


class TokensStayOnHttps(unittest.TestCase):
    def test_plain_http_to_a_real_host_is_refused(self):
        with self.assertRaisesRegex(ValueError, "refusing to send credentials"):
            Api("http://git.example.com/api", {"Authorization": "Bearer t"})

    def test_https_and_loopback_http_are_fine(self):
        Api("https://api.github.com")
        Api("http://127.0.0.1:1234")
        Api("http://localhost:1234")



class WaitBeforeRetry(unittest.TestCase):
    NOW = 1_800_000_000.0

    def wait(self, status, headers, attempt=0):
        return httpapi.wait_seconds(status, headers, attempt, now=self.NOW)

    def test_retry_after_in_seconds_or_as_a_date(self):
        self.assertEqual(self.wait(429, {"retry-after": "7"}), 7)
        self.assertEqual(self.wait(503, {"retry-after": "Thu, 01 Jan 1970 00:00:00 GMT"}), 0)   # a date in the past
        from email.utils import formatdate
        self.assertAlmostEqual(self.wait(429, {"retry-after": formatdate(self.NOW + 30, usegmt=True)}), 30, delta=1)

    def test_rate_limit_reset(self):
        self.assertEqual(self.wait(403, {"x-ratelimit-remaining": "0", "x-ratelimit-reset": str(int(self.NOW) + 20)}), 21)
        self.assertEqual(self.wait(403, {"x-ratelimit-remaining": "0", "x-ratelimit-reset": str(int(self.NOW) - 99)}), 0)

    def test_unreadable_headers_fall_back_to_backoff_instead_of_failing(self):
        self.assertEqual(self.wait(429, {"retry-after": "soon"}, attempt=2), 4)
        self.assertEqual(self.wait(403, {"x-ratelimit-remaining": "0", "x-ratelimit-reset": "tomorrow"}, attempt=1), 2)

    def test_forbidden_without_a_rate_limit_is_not_retried(self):
        self.assertIsNone(self.wait(403, {}))
        self.assertIsNone(self.wait(429, {"x-ratelimit-remaining": "12"}))

    def test_server_errors_back_off_and_every_wait_is_capped(self):
        self.assertEqual(self.wait(500, {}, attempt=3), 8)
        self.assertEqual(self.wait(429, {"retry-after": "3600"}), httpapi.MAX_WAIT)

    def test_a_retry_sends_the_same_headers(self):
        """Without the login GitHub answers a search with public results only, which looks like success."""
        with FakeHost() as host, mock.patch.object(httpapi.time, "sleep"):
            answers = iter([(503, {}), (429, {}), (200, {"ok": True})])
            host.routes["/x"] = lambda q: next(answers)
            with mock.patch.object(httpapi, "wait_seconds", lambda *a: 0):
                Api(host.url, {"Authorization": "Bearer t"}).post("/x", {"q": 1})
        self.assertEqual([(r["auth"], r["query"]) for r in host.requests], [("Bearer t", {"q": 1})] * 3)

    def test_a_long_wait_is_announced(self):
        with FakeHost() as host, mock.patch.object(httpapi.time, "sleep"), \
                mock.patch.object(httpapi, "warn") as warn, \
                mock.patch.object(httpapi, "wait_seconds", lambda *a: 30):
            answers = iter([(503, {}), (200, {"ok": True})])
            host.routes["/x"] = lambda q: next(answers)
            Api(host.url).get("/x")
        self.assertIn("retrying in 30s", warn.call_args[0][0])


if __name__ == "__main__":
    unittest.main()
