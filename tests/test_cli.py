"""End to end, fully offline: real git repos, the real CLI, no network, no gh, no GitHub login."""
import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest
from unittest import mock

import _path
from contribution_mirror import cli, scan


class EndToEnd(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        t = self.tmp.name
        self.repo_a = _path.make_repo(os.path.join(t, "a"), [("me@work.com", "2026-01-01T10:00:00+05:00"),
                                                              ("me@work.com", "2026-01-02T10:00:00+00:00"),
                                                              ("other@work.com", "2026-01-03T10:00:00+00:00")])
        self.repo_b = _path.make_repo(os.path.join(t, "b"), [("me@work.com", "2026-02-01T10:00:00+00:00")],
                                      merge=("me@work.com", "2026-03-01T10:00:00+00:00"))
        self.repos_file = os.path.join(t, "repos.json")
        with open(self.repos_file, "w") as f:
            json.dump({"repos": [self.repo_a, self.repo_b]}, f)
        self.mirror = os.path.join(t, "mirror")
        self.argv = ["--work-email", "me@work.com", "--mirror", self.mirror, "--name", "Me", "--email", "me@personal.com",
                     "--repos-file", self.repos_file, "--log-dir", os.path.join(t, "logs"), "--no-api", "--no-fetch"]
        env = mock.patch.dict(os.environ, _path.GIT_ENV)
        env.start()
        self.addCleanup(env.stop)

    def run_cli(self, *extra):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli.main(self.argv + list(extra))
        return out.getvalue()

    def count(self):
        r = subprocess.run(["git", "-C", self.mirror, "rev-list", "--count", "HEAD"], capture_output=True, text=True)
        return int(r.stdout) if r.returncode == 0 else 0

    def test_the_log_file_is_released_when_a_run_ends(self):
        # Windows cannot delete a file that is still open, so a leftover handler breaks cleanup there
        from contribution_mirror import logsetup
        self.run_cli()
        self.assertEqual(logsetup.log.handlers, [])
        self.run_cli("--apply")
        self.assertEqual(logsetup.log.handlers, [])

    def test_a_date_range_leaves_out_what_is_outside_it(self):
        out = self.run_cli("--since", "2026-01-02", "--until", "2026-02-28", "--apply")
        self.assertIn("2026-01-02 to 2026-02-28 (2 outside, not mirrored)", out)
        self.assertEqual(self.count(), 2)                         # 2026-01-02 and 2026-02-01
        self.assertIn("created=0", self.run_cli("--since", "2026-01-02", "--until", "2026-02-28", "--apply"))
        with contextlib.redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit):
            self.run_cli("--since", "01/02/2026")
        self.assertIn("use YYYY-MM-DD", err.getvalue())

    def test_version(self):
        from contribution_mirror import __version__
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["--version"]), 0)
        self.assertEqual(out.getvalue().strip(), f"contribution-mirror {__version__}")
        self.assertRegex(__version__, r"^\d+\.\d+\.\d+$")
        with open(os.path.join(_path.ROOT, "CHANGELOG.md"), encoding="utf-8") as f:
            self.assertIn(f"## {__version__} ", f.read())              # every version is in the changelog

    def test_the_desktop_build_opens_the_page_when_started_without_arguments(self):
        from contribution_mirror import ui
        with mock.patch.object(ui, "main", return_value=0) as page:
            with mock.patch.object(cli, "FROZEN", True):
                self.assertEqual(cli.main([]), 0)
            page.assert_called_once_with([])
            with mock.patch.object(cli, "FROZEN", True):
                cli.main(["ui", "--no-browser"])                     # arguments are kept as they are
            page.assert_called_with(["--no-browser"])

    def test_a_program_without_a_console_writes_its_output_nowhere(self):
        import sys
        with mock.patch.object(sys, "stdout", None), mock.patch.object(sys, "stderr", None):
            cli._console_safe()
            try:
                print("lost", flush=True)
                print("lost", file=sys.stderr, flush=True)
            finally:
                sys.stdout.close()
                sys.stderr.close()

    def test_dry_run_writes_nothing(self):
        out = self.run_cli()
        self.assertIn("to create            : 4", out)        # 2 + (1 + merge) from b
        self.assertIn("would_create=4", out)
        self.assertFalse(os.path.exists(self.mirror))

    def test_apply_creates_exactly_my_commits_and_a_rerun_creates_none(self):
        self.assertIn("created=4", self.run_cli("--apply"))
        self.assertEqual(self.count(), 4)
        again = self.run_cli("--apply")
        self.assertIn("to create            : 0", again)
        self.assertEqual(self.count(), 4)

    def test_new_commit_later_is_picked_up_alone(self):
        self.run_cli("--apply")
        env = {**_path.GIT_ENV, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "me@work.com", "GIT_AUTHOR_DATE": "2026-04-01T10:00:00+00:00",
               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "me@work.com", "GIT_COMMITTER_DATE": "2026-04-01T10:00:00+00:00"}
        subprocess.run(["git", "-C", self.repo_a, "-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty", "-m", "n"],
                       check=True, env=env)
        self.assertIn("created=1", self.run_cli("--apply"))
        self.assertEqual(self.count(), 5)

    def test_scan_failure_of_one_repo_does_not_stop_the_others(self):
        calls = []
        real = scan.source_commits
        def flaky(repo, emails, env=None):
            calls.append(repo)
            if repo == self.repo_a:
                raise RuntimeError("git log failed: boom")
            return real(repo, emails, env)
        err = io.StringIO()
        with mock.patch.object(scan, "source_commits", flaky), contextlib.redirect_stderr(err):
            out = self.run_cli()
        self.assertIn("could not read commits", err.getvalue())
        self.assertIn("to create            : 2", out)        # only repo b's 2 commits


class ClearErrors(EndToEnd):
    def test_a_broken_repos_file_is_a_message_not_a_traceback(self):
        with open(self.repos_file, "w") as f:
            f.write("{oops")
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(self.argv), 1)
        self.assertIn("not valid JSON", err.getvalue())

    def test_warnings_in_the_log_never_contain_a_token(self):
        from contribution_mirror import logsetup
        logs = os.path.join(self.tmp.name, "logs")
        logsetup.setup_log(logs)
        try:
            with contextlib.redirect_stderr(io.StringIO()) as err:
                logsetup.warn("clone of https://x-access-token:ghp_SECRET@github.com/o/r.git failed")
        finally:
            logsetup.close_log()
        with open(os.path.join(logs, "mirror.log"), encoding="utf-8") as f:
            text = f.read() + err.getvalue()
        self.assertNotIn("ghp_SECRET", text)
        self.assertIn("https://***@github.com/o/r.git", text)



class Background(unittest.TestCase):
    def test_result_and_error_come_back_to_the_caller(self):
        self.assertEqual(cli._background(lambda x, y: x + y, 2, 3)(), 5)
        def boom():
            raise RuntimeError("api down")
        with self.assertRaisesRegex(RuntimeError, "api down"):
            cli._background(boom)()


if __name__ == "__main__":
    unittest.main()
