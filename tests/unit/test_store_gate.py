"""App store readiness: store checks run only for the stores a project builds an app for."""

import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import helpers  # noqa: E402
from flight_check_lib import assemble, catalog, profile, summary  # noqa: E402

APPLE, PLAY = "app-store-apple", "google-play"


def inventory(apple, play):
    inv = helpers.base_inventory()
    for a in inv["applicability"]:
        if a["domain"] in (APPLE, PLAY):
            a["applicable"] = apple if a["domain"] == APPLE else play
            a["evidence"] = [{"kind": "absence", "searched": "Glob for Xcode, Gradle, and Expo files"}] \
                if a["applicable"] == "no" else []
    return inv


def stores_part():
    """A stores agent that (wrongly) reported on both stores."""
    def f(lid, domain, cid):
        return helpers.sql_finding(local_id=lid, domain=domain, rule=domain + ".account-deletion", control_ids=[cid],
                                   severity="MEDIUM", release_blocking=False, standards=[],
                                   title="Check account deletion before submitting to %s" % domain)
    return {
        "agent": "stores",
        "coverage": [{"domain": d, "status": "ASSESSED", "rationale": "Checked the app.", "searches": ["Glob **/*"]}
                     for d in (APPLE, PLAY)],
        "controls": [{"id": "APPLE-ACCOUNT-DELETION", "state": "NOT_MET", "related_findings": ["S1"]},
                     {"id": "PLAY-ACCOUNT-DELETION", "state": "NOT_MET", "related_findings": ["S2"]}],
        "findings": [f("S1", APPLE, "APPLE-ACCOUNT-DELETION"), f("S2", PLAY, "PLAY-ACCOUNT-DELETION")],
        "positive_controls": [], "unverified_areas": [],
    }


class StoreGateTests(unittest.TestCase):
    def run_audit(self, inv, overrides=None):
        run_dir = helpers.write_run(parts=[helpers.base_part(), stores_part()], inventory=inv)
        audit, _ = assemble.assemble(run_dir, overrides=overrides)
        cov = {c["domain"]: c["status"] for c in audit["coverage"]}
        ctl = {c["id"]: c["state"] for c in audit["controls"]}
        kept = {f["domain"] for f in audit["findings"]}
        rejected = {f["domain"]: f["verification"]["notes"] for f in audit["rejected_findings"]}
        return cov, ctl, kept, rejected

    def test_ios_only_app_gets_no_google_play_checks(self):
        cov, ctl, kept, rejected = self.run_audit(inventory("yes", "no"))
        self.assertEqual((cov[APPLE], cov[PLAY]), ("ASSESSED", "NOT_APPLICABLE"))
        self.assertIn(APPLE, kept)
        self.assertNotIn(PLAY, kept)
        self.assertIn("Platform not targeted", rejected[PLAY])
        self.assertEqual(ctl["APPLE-ACCOUNT-DELETION"], "NOT_MET")
        self.assertTrue(all(s == "NOT_APPLICABLE" for c, s in ctl.items() if c.startswith("PLAY-")))

    def test_android_only_app_gets_no_apple_checks(self):
        cov, _, kept, _ = self.run_audit(inventory("no", "yes"))
        self.assertEqual((cov[APPLE], cov[PLAY]), ("NOT_APPLICABLE", "ASSESSED"))
        self.assertEqual(kept & {APPLE, PLAY}, {PLAY})

    def test_website_or_uncertain_project_gets_no_store_checks(self):
        for apple, play in (("no", "no"), ("unknown", "unknown")):
            cov, ctl, kept, _ = self.run_audit(inventory(apple, play))
            self.assertEqual((cov[APPLE], cov[PLAY]), ("NOT_APPLICABLE", "NOT_APPLICABLE"))
            self.assertFalse(kept & {APPLE, PLAY})
            self.assertTrue(all(s == "NOT_APPLICABLE" for c, s in ctl.items() if c.startswith(("APPLE-", "PLAY-"))))

    def test_chrome_extension_gets_only_chrome_web_store_checks(self):
        inv = inventory("no", "no")
        for a in inv["applicability"]:
            if a["domain"] == "chrome-web-store":
                a.update(applicable="yes", evidence=[])
        part = stores_part()
        part["coverage"].append({"domain": "chrome-web-store", "status": "ASSESSED", "rationale": "Read manifest.json.",
                                 "searches": ["Read manifest.json"]})
        run_dir = helpers.write_run(parts=[helpers.base_part(), part], inventory=inv)
        audit, _ = assemble.assemble(run_dir)
        cov = {c["domain"]: c["status"] for c in audit["coverage"]}
        self.assertEqual(cov["chrome-web-store"], "ASSESSED")
        for d in (APPLE, PLAY, "microsoft-store", "steam"):
            self.assertEqual(cov[d], "NOT_APPLICABLE", d)

    def test_owner_can_declare_a_store_applicable(self):
        over = {PLAY: {"classification": "applicable", "at": helpers.NOW, "reason": "Android build lives elsewhere"}}
        cov, _, kept, _ = self.run_audit(inventory("yes", "unknown"), overrides=over)
        self.assertEqual(cov[PLAY], "ASSESSED")
        self.assertIn(PLAY, kept)

    def test_profile_records_uncertain_store_as_not_applicable(self):
        project = {"applicability": []}
        inv = inventory("yes", "unknown")
        profile._merge_applicability(project, inv, helpers.FIXTURE_ROOT, helpers.NOW, "r1", None, {})
        cls = {a["domain"]: a["classification"] for a in project["applicability"]}
        self.assertEqual((cls[APPLE], cls[PLAY]), ("applicable", "not_applicable"))

    def test_store_rules_staleness(self):
        rules = catalog.store_guidelines()
        reviewed = datetime.date.fromisoformat(rules["stores"][0]["reviewed_on"])
        fresh = catalog.store_rules_status(reviewed + datetime.timedelta(days=rules["stale_after_days"]))
        old = catalog.store_rules_status(reviewed + datetime.timedelta(days=rules["stale_after_days"] + 1))
        self.assertFalse(fresh[0]["stale"])
        self.assertTrue(old[0]["stale"])
        self.assertEqual({s["domain"] for s in old},
                         {APPLE, PLAY, "chrome-web-store", "microsoft-store", "steam"})
        self.assertIn("not a prediction", summary._store_note(old[0]))
        self.assertIn("out of date", summary._store_note(old[0]))

    def test_store_controls_never_block_release_and_never_promise_approval(self):
        for c in catalog.controls():
            if c["domain"] in (APPLE, PLAY):
                self.assertFalse(c["release_critical"], c["id"])
                text = " ".join(c[k] for k in ("title", "applies_when", "verified_when", "static_limits")).lower()
                for phrase in ("will pass", "will be approved", "guaranteed", "compliant"):
                    self.assertNotIn(phrase, text, c["id"])


if __name__ == "__main__":
    unittest.main()
