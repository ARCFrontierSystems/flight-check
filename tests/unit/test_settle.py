"""The verifier settles what would otherwise hold up a release decision."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import helpers  # noqa: E402
from flight_check_lib import assemble  # noqa: E402


def run(finding, verdict):
    part = helpers.base_part(findings=[finding])
    part["controls"] = [c for c in part["controls"] if c["id"] == "APPSEC-SECRETS"]
    ver = {"verdicts": [dict(verdict, local_id="appsec.F1", notes="Traced the input to the query by hand.")]} if verdict else None
    audit, _ = assemble.assemble(helpers.write_run(parts=[part], verification=ver))
    return (audit["findings"] or audit["rejected_findings"])[0]


class SettleTests(unittest.TestCase):
    def minor(self):
        return helpers.sql_finding(severity="MEDIUM", release_blocking=True, release_blocking_rationale="Agent thinks so.")

    def test_minor_finding_blocks_only_when_verifier_confirms_blocking(self):
        self.assertTrue(run(self.minor(), {"verdict": "CONFIRMED"})["release_blocking"])
        for verdict in ({"verdict": "CONFIRMED", "release_blocking": False}, {"verdict": "NEEDS_HUMAN"},
                        {"verdict": "DOWNGRADED", "adjusted_confidence": "LIKELY"}, None):
            f = run(self.minor(), verdict)
            self.assertFalse(f["release_blocking"], verdict)
            self.assertIn("did not confirm", f["verification"]["release_blocking_dropped"])

    def test_high_finding_downgraded_to_medium_no_longer_blocks(self):
        f = run(helpers.sql_finding(), {"verdict": "DOWNGRADED", "adjusted_severity": "MEDIUM"})
        self.assertFalse(f["release_blocking"])

    def test_verifier_may_raise_confidence_only_for_uncertain_serious_findings(self):
        f = run(helpers.sql_finding(confidence="UNVERIFIED"), {"verdict": "CONFIRMED", "adjusted_confidence": "LIKELY"})
        self.assertEqual((f["confidence"], f["verification"]["original"]["confidence"]), ("LIKELY", "UNVERIFIED"))
        f = run(helpers.sql_finding(severity="CRITICAL", confidence="POTENTIAL"),
                {"verdict": "CONFIRMED", "adjusted_confidence": "CONFIRMED"})
        self.assertEqual(f["confidence"], "CONFIRMED")
        # An ordinary finding keeps its confidence: the verifier cannot inflate it.
        f = run(helpers.sql_finding(confidence="POTENTIAL"), {"verdict": "CONFIRMED", "adjusted_confidence": "CONFIRMED"})
        self.assertEqual(f["confidence"], "POTENTIAL")


if __name__ == "__main__":
    unittest.main()
