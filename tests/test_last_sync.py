"""An empty MIRROR_SINCE: `sync` reads from the day of the last successful sync, and says what that leaves out."""
import json
import os
import subprocess
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import _path
from contribution_mirror import last_sync, sync
from contribution_mirror.config import clean_since
from contribution_mirror.report import parse_result
from test_push_sync import SyncSetup as _SyncSetup

NOW = datetime(2026, 3, 10, 12, 0, tzinfo=timezone.utc)


class FromTheLastSync(_SyncSetup):
    def setUp(self):
        super().setUp()
        self.repos = os.path.join(self.tmp.name, "repos.json")
        self.list(self.work)
        env = mock.patch.dict(os.environ, {"MIRROR_REPOS_FILE": self.repos})
        env.start()
        self.addCleanup(env.stop)
        for k in ("MIRROR_SINCE", "MIRROR_UNTIL", "MIRROR_PROFILE"):
            os.environ.pop(k, None)
        self.saved = os.path.join(self.tmp.name, "logs", "last-sync.json")

    def list(self, *entries):
        with open(self.repos, "w") as f:
            json.dump({"repos": list(entries)}, f)

    def commit(self, date, repo=None):
        env = {**_path.GIT_ENV, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "me@work.com", "GIT_AUTHOR_DATE": date,
               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "me@work.com", "GIT_COMMITTER_DATE": date}
        subprocess.run(["git", "-C", repo or self.work, "-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty",
                        "-m", "x"], check=True, env=env)

    def sync(self, *args, now=NOW):
        with mock.patch.object(sync, "datetime", mock.Mock(now=lambda tz: now)):
            code, out, err = self.run_sync(*args)
        self.assertEqual(code, 0, err)
        return parse_result(out.splitlines())

    def test_the_first_sync_reads_everything_and_the_next_starts_at_its_day(self):
        r = self.sync()
        self.assertEqual((r["since"], r["summary"]["new"]), (None, 2))
        day = last_sync.since(os.environ.get, self.repos, os.path.dirname(self.saved))
        self.assertEqual(day, "2026-03-10")
        self.commit("2026-03-10T00:10:00+00:00")                       # that very day still counts
        r = self.sync(now=NOW + timedelta(days=2))
        self.assertEqual((r["since"], r["summary"]["new"], r["left_out"]), (day, 1, 0))
        self.assertEqual(self.sync("--dry-run")["since"], "2026-03-12")

    def test_older_dates_that_turn_up_late_are_reported_not_silently_lost(self):
        self.sync()
        self.commit("2026-03-01T10:00:00+00:00")
        r = self.sync()
        self.assertEqual((r["summary"]["new"], r["left_out"], r["since"]), (0, 1, "2026-03-10"))
        with open(os.path.join(self.tmp.name, "logs", "mirror.log")) as f:
            self.assertIn("left out             : 1 date(s) before 2026-03-10", f.read())
        os.environ["MIRROR_SINCE"] = "off"                             # no limit: they are added
        r = self.sync()
        self.assertEqual((r["summary"]["new"], r["since"]), (1, None))

    def test_a_changed_setup_is_read_in_full(self):
        self.sync()
        other = _path.make_repo(os.path.join(self.tmp.name, "other"), [("me@work.com", "2025-12-01T10:00:00+00:00")])
        self.list(self.work, other)
        r = self.sync()
        self.assertEqual((r["since"], r["summary"]["new"]), (None, 1))
        self.assertEqual(self.sync()["since"], "2026-03-10")

    def test_only_a_successful_complete_sync_moves_the_day(self):
        self.sync("--dry-run")
        self.sync(self.work)                                            # chosen folders: not the whole list
        self.assertFalse(os.path.exists(self.saved))
        subprocess.run(["git", "-C", self.work, "remote", "add", "origin", "/nonexistent/x.git"], check=True)
        self.sync()                                                     # its fetch fails: commits may be missing
        self.assertFalse(os.path.exists(self.saved))
        subprocess.run(["git", "-C", self.work, "remote", "remove", "origin"], check=True)
        with mock.patch.object(sync, "push_mirror", side_effect=sync.PushError("no")):
            self.assertEqual(self.run_sync()[0], 1)
        self.assertFalse(os.path.exists(self.saved))

    def test_a_chosen_day_wins(self):
        self.sync()
        os.environ["MIRROR_SINCE"] = "2026-01-02"
        self.assertEqual(self.sync()["since"], "2026-01-02")


class Values(unittest.TestCase):
    def test_setting(self):
        self.assertEqual([clean_since(v) for v in ("", " OFF ", "2026-01-02")], ["", "off", "2026-01-02"])
        with self.assertRaises(ValueError):
            clean_since("yesterday")

    def test_the_earlier_of_the_local_and_the_utc_day(self):
        for hours, expected in ((5, "2026-03-09"), (-5, "2026-03-10")):
            with self.subTest(hours=hours), mock.patch.object(last_sync, "write_private") as w:
                started = mock.Mock()
                local = datetime(2026, 3, 10, 2, 0, tzinfo=timezone(timedelta(hours=hours)))
                started.astimezone = lambda tz=None: local if tz is None else local.astimezone(tz)
                last_sync.save("/logs", "acme", "k", started)
                path, text = w.call_args[0]
                self.assertEqual((os.path.basename(path), json.loads(text)["day"]), ("last-sync-acme.json", expected))


if __name__ == "__main__":
    unittest.main()
