"""Dependency license inventory: offline, from lockfiles and installed metadata; states licenses, never conclusions."""

import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import helpers  # noqa: E402,F401
from flight_check_lib import licenses  # noqa: E402
from test_state import run_cli  # noqa: E402


class LicenseTests(unittest.TestCase):
    def test_classify(self):
        cases = {"MIT": "permissive", "Apache-2.0": "permissive", "BSD-3-Clause": "permissive",
                 "LGPL-2.1-only": "weak-copyleft", "MPL-2.0": "weak-copyleft", "GPL-3.0-or-later": "strong-copyleft",
                 "AGPL-3.0": "network-copyleft", "SSPL-1.0": "restricted", "BUSL-1.1": "restricted",
                 "CC-BY-NC-4.0": "restricted", "": "unknown", "UNLICENSED": "unknown", "SEE LICENSE IN LICENSE": "unknown",
                 "MIT OR GPL-3.0": "permissive", "MIT AND GPL-3.0": "strong-copyleft", "(MIT OR Apache-2.0)": "permissive",
                 "GNU General Public License v2 (GPLv2)": "strong-copyleft"}
        for lic, cat in cases.items():
            self.assertEqual(licenses.classify(lic), cat, lic)

    def test_scan_through_the_cli(self):
        root = tempfile.mkdtemp(prefix="flight-check-lic-")
        self.addCleanup(shutil.rmtree, root, True)
        lock = {"lockfileVersion": 3, "packages": {
            "": {"name": "app"},
            "node_modules/left-pad": {"version": "1.3.0", "license": "WTFPL"},
            "node_modules/gpl-thing": {"version": "2.0.0", "license": "GPL-3.0"},
            "node_modules/agpl-db": {"version": "1.0.0", "license": "AGPL-3.0-only"},
            "node_modules/mystery": {"version": "0.1.0"},
            "node_modules/jest": {"version": "29.0.0", "license": "GPL-2.0", "dev": True}}}
        with open(os.path.join(root, "package-lock.json"), "w") as fh:
            json.dump(lock, fh)
        site = os.path.join(root, ".venv", "lib", "python3.12", "site-packages", "requests-2.0.dist-info")
        os.makedirs(site)
        with open(os.path.join(site, "METADATA"), "w") as fh:
            fh.write("Metadata-Version: 2.1\nName: requests\nVersion: 2.0\nClassifier: License :: OSI Approved :: Apache Software License\n\nBody\n")
        open(os.path.join(root, "go.mod"), "w").close()
        code, out = run_cli("licenses", "--root", root)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["sources"], ["package-lock.json", ".venv"])
        self.assertEqual(out["counts"]["permissive"], 2)
        self.assertEqual(out["dev_only"], 1)
        self.assertEqual(sorted(r["name"] for r in out["review"]), ["agpl-db", "gpl-thing", "mystery"])
        self.assertEqual(out["not_covered"], ["go.mod"])
        with open(out["report"]) as fh:
            text = fh.read()
        self.assertIn("not legal advice", text)
        for word in ("violat", "illegal", "you must", "not allowed"):
            self.assertNotIn(word, text.lower())


if __name__ == "__main__":
    unittest.main()
