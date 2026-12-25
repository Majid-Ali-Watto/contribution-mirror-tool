"""MIRROR_COPY: nothing but dates unless chosen, and copied text that cannot act on the mirror's host."""
import os
import subprocess
import unittest
from unittest import mock

import _path
from contribution_mirror import details, mirror_repo, sync
from contribution_mirror.details import harmless, parse_copy
from test_push_sync import SyncSetup as _SyncSetup, git

MESSAGE = ("Fix login (#12)\n\nCloses acme/app#7, thanks @bob\nhttps://x:TOKEN@h/acme/app/issues/9\n\n"
           "Co-authored-by: Bob <bob@work.com>\nSigned-off-by: Me <me@work.com>")


class Parsing(unittest.TestCase):
    def test_parts(self):
        self.assertEqual(parse_copy(""), ())
        self.assertEqual(parse_copy("Repo, hash;subject timestamp"), ("subject", "hash", "repo"))
        self.assertEqual(parse_copy("subject,message"), ("message",))
        with self.assertRaisesRegex(ValueError, "cannot copy 'code'"):
            parse_copy("hash,code")


class Harmless(unittest.TestCase):
    def test_references_people_and_credentials(self):
        text = harmless(MESSAGE)
        for active in ("#12", "#7", "@bob", "://", "Co-authored-by", "Signed-off-by", "TOKEN", "bob@work.com"):
            self.assertNotIn(active, text)
        self.assertEqual(text.replace("\u200b", "").splitlines()[0], "Fix login (#12)")       # reads the same
        self.assertEqual(harmless("C# and 3 @ 4!\x1b\x1e"), "C# and 3 @ 4!")


class EndToEnd(_SyncSetup):
    def setUp(self):
        super().setUp()
        os.environ.pop("MIRROR_COPY", None)
        self.commit(MESSAGE, "2026-03-01T10:00:00+00:00")

    def commit(self, message, date):
        env = {**_path.GIT_ENV, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "me@work.com", "GIT_AUTHOR_DATE": date,
               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "me@work.com", "GIT_COMMITTER_DATE": date}
        subprocess.run(["git", "-C", self.work, "-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty", "-m",
                        message], check=True, env=env)

    def copy(self, value):
        os.environ["MIRROR_COPY"] = value

    def bodies(self, repo=None):
        return [b.strip() for b in git("log", "--reverse", "--format=%B%x00", "main", cwd=repo or self.remote).split("\0")][:-1]

    def test_by_default_only_dates_are_copied(self):
        self.assertEqual(self.run_sync(self.work)[0], 0)
        self.assertEqual(self.bodies(), ["mirror"] * 3)

    def test_message_hash_and_project(self):
        self.copy("message,hash,repo")
        code, out, err = self.run_sync(self.work)
        self.assertEqual(code, 0, err)
        self.assertIn("copied besides dates : whole message, hash, project name", out)
        body = self.bodies()[-1]
        self.assertTrue(body.startswith("Fix login"), body)
        sha = git("rev-parse", "HEAD", cwd=self.work)
        self.assertTrue(body.endswith(f"\n\nMirrored-by: git-contribution-mirror\nSource-commit: {sha}\nSource-repo: work"), body)
        self.assertNotIn("bob@work.com", body)
        self.assertNotIn("Fix login", out)                                    # the message is not printed or logged

    def test_turning_it_on_or_off_never_repeats_a_commit(self):
        self.run_sync(self.work)
        self.copy("subject")
        self.commit("Second\n\nbody", "2026-03-02T10:00:00+00:00")
        self.assertIn("created=1", self.run_sync(self.work)[1])
        self.assertEqual(self.bodies(), ["mirror"] * 3 + ["Second\n\nMirrored-by: git-contribution-mirror"])
        self.copy("")
        self.assertIn("created=0", self.run_sync(self.work)[1])

    def test_a_mirror_with_details_is_recognised(self):
        self.copy("subject,hash")
        self.run_sync(self.work)
        git("config", "--unset", mirror_repo.MARKER, cwd=self.mirror)
        self.assertTrue(mirror_repo.only_mirror_commits(self.mirror))
        git("-c", "user.name=t", "-c", "user.email=x@y.z", "-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty",
            "-m", "real work", cwd=self.mirror)
        self.assertFalse(mirror_repo.only_mirror_commits(self.mirror))

    def test_messages_survive_when_both_computers_have_new_commits(self):
        self.run_sync(self.work)
        self.copy("subject")
        self.commit("Only here", "2026-03-02T10:00:00+00:00")
        with mock.patch.object(sync, "push_mirror", side_effect=sync.PushError("offline")):
            self.run_sync(self.work)                                          # written, not pushed
        other = os.path.join(self.tmp.name, "other")
        git("clone", "-q", self.remote, other)
        mirror_repo.write_commits(other, ["2026-04-01T10:00:00Z"], "Me", "me@personal.com")
        git("push", "-q", "origin", "main", cwd=other)
        code, out, err = self.run_sync(self.work)
        self.assertEqual(code, 0, err)
        self.assertIn("rebuilt on the remote, 1 kept", out)
        self.assertEqual(self.bodies()[-2:], ["mirror", "Only here\n\nMirrored-by: git-contribution-mirror"])

    def test_pull_requests_get_no_message(self):
        d = details.Details(("hash",), {})
        d.add("/w/app", "a" * 40, "D1")
        self.assertEqual({k: len(v) for k, v in d.messages({"D1": 2, "D2": 1}).items()}, {"D1": 1})


del _SyncSetup                     # only a base class here: its own tests run in test_push_sync


if __name__ == "__main__":
    unittest.main()
