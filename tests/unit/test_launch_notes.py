"""Launch checklist, release notes, and the pull request comment, through the command line."""

import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import helpers  # noqa: E402
from test_state import run_cli  # noqa: E402
from test_status import run_text  # noqa: E402

T0, T1 = "2026-12-01T10:00:00Z", "2026-12-02T10:00:00Z"


class LaunchAndNotesTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.mkdtemp(prefix="flight-check-notes-")
        self.addCleanup(shutil.rmtree, tmp, True)
        self.root = os.path.join(tmp, "project")
        shutil.copytree(helpers.FIXTURE_ROOT, self.root)
        base = os.path.join(self.root, ".flight-check", "runs")
        code, start = run_cli("init-run", "--base", base, "--root", self.root, "--now", T0)
        helpers.write_run(parts=[helpers.base_part()], base=base,
                          run=dict(helpers.base_run(), run_id=start["run_id"], started_at=T0))
        code, res = run_cli("finalize", start["run_dir"], "--root", self.root, "--now", T0)
        self.assertIn(code, (0, 2, 3, 4, 5), res)

    def ok(self, *argv):
        code, out = run_cli(*argv)
        self.assertEqual(code, 0, (argv, out))
        return out

    def test_launch_checklist(self):
        d = self.ok("report", "--view", "launch", "--root", self.root, "--format", "json")["data"]
        self.assertEqual(d["counts"]["unanswered"], d["total"])
        self.ok("launch", "set", "--root", self.root, "--id", "rollback", "--status", "done",
                "--note", "Tried on staging", "--by", "Owner", "--now", T1)
        self.ok("launch", "set", "--root", self.root, "--id", "payments-live", "--status", "not_needed", "--now", T1)
        code, out = run_cli("launch", "set", "--root", self.root, "--id", "nope", "--status", "done")
        self.assertNotEqual(code, 0)
        d = self.ok("report", "--view", "launch", "--root", self.root, "--format", "json")["data"]
        self.assertEqual((d["counts"]["done"], d["counts"]["not_needed"]), (1, 1))
        code, text = run_text("report", "--view", "launch", "--root", self.root)
        self.assertIn("| You can undo a bad release | Done | Tried on staging |", text)
        code, text = run_text("report", "--view", "summary", "--root", self.root)
        self.assertIn("Launch checklist: 2 of", text)
        code, text = run_text("status", "--root", self.root)
        self.assertIn("**Launch checklist:** 2 of 10 done or not needed", text)

    def test_estimate_and_agreed_cost(self):
        out = self.ok("estimate", "--root", self.root, "--ids", "PRIV-DELETION,APPSEC-INJECTION")
        self.assertEqual(out["domains"], ["application-security", "privacy"])
        self.assertEqual(out["agents"], ["appsec", "data"])
        self.assertGreater(out["estimate"]["usd_high"], 0)
        self.assertIn("Nothing was started", out["note"])
        code, bad = run_cli("estimate", "--root", self.root, "--ids", "NOPE-1")
        self.assertNotEqual(code, 0)
        base = os.path.join(self.root, ".flight-check", "runs")
        start = self.ok("init-run", "--base", base, "--root", self.root, "--agreed-usd", "0.01",
                        "--now", "2026-12-03T10:00:00Z")
        self.assertEqual((start["over_agreed"], start["agreed_usd"]), (True, 0.01))
        start = self.ok("init-run", "--base", base, "--root", self.root, "--agreed-usd", "1000",
                        "--now", "2026-12-03T11:00:00Z")
        self.assertFalse(start["over_agreed"])

    def test_release_notes_and_pr_comment(self):
        d = self.ok("report", "--view", "release-notes", "--root", self.root, "--format", "json")["data"]
        self.assertEqual(d["since"], "since Flight Check's first audit")
        self.assertEqual(len(d["new_open"]), 2)
        d = self.ok("report", "--view", "release-notes", "--root", self.root, "--since", "2026-12-05",
                    "--format", "json")["data"]
        self.assertEqual(d["new_open"], [])
        code, text = run_text("report", "--view", "release-notes", "--root", self.root)
        self.assertIn("## New issues still open (2)", text)
        code, text = run_text("report", "--view", "pr-comment", "--root", self.root)
        self.assertTrue(text.startswith("<!-- flight-check-pr-comment -->"))
        self.assertIn("New in this check (2):", text)
        self.assertNotIn("Live site", text)
        # After a live check, the comment and the summary mention it.
        d = self.ok("live", "plan", "--root", self.root, "--url", "https://example.com", "--now", T1)["dir"]
        with open(os.path.join(d, "home.head"), "w") as fh:
            fh.write("HTTP/2 200\r\n\r\n")
        self.ok("live", "analyze", "--root", self.root, "--dir", d)
        for view in ("pr-comment", "summary"):
            code, text = run_text("report", "--view", view, "--root", self.root)
            self.assertIn("Live site example.com checked", text, view)


if __name__ == "__main__":
    unittest.main()
