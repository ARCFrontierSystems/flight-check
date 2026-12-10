"""The Gemini CLI extension built by tools/build_gemini.py (development tool; the build is attached to releases)."""

import json
import os
import shutil
import sys
import tarfile
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import helpers  # noqa: E402
from flight_check_lib import VERSION  # noqa: E402

sys.path.insert(0, os.path.join(helpers.REPO, "tools"))
import build_gemini  # noqa: E402


class GeminiBuildTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="flight-check-gemini-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.out = os.path.join(self.tmp, "flight-check")
        self.tar = os.path.join(self.tmp, "flight-check.tar.gz")
        self.assertEqual(build_gemini.main(["--out", self.out, "--archive", self.tar]), 0)

    def test_manifest_and_layout(self):
        with open(os.path.join(self.out, "gemini-extension.json")) as fh:
            manifest = json.load(fh)
        self.assertEqual((manifest["name"], manifest["version"]), ("flight-check", VERSION))
        for gone in (".claude-plugin", "plugin.json", os.path.join("skills", "audit", "agents")):
            self.assertFalse(os.path.exists(os.path.join(self.out, gone)), gone)
        self.assertTrue(os.path.isfile(os.path.join(self.out, "scripts", "flight_check.py")))
        self.assertTrue(os.path.isfile(os.path.join(self.out, "skills", "audit", "SKILL.md")))
        with tarfile.open(self.tar) as tar:
            self.assertIn("gemini-extension.json", tar.getnames())

    def test_agents_are_read_only_gemini_subagents(self):
        agents = os.path.join(self.out, "agents")
        names = sorted(os.listdir(agents))
        self.assertEqual(len(names), len(os.listdir(os.path.join(helpers.REPO, "plugins", "flight-check", "agents"))))
        for name in names:
            self.assertTrue(name.startswith("flight-check-"), name)
            with open(os.path.join(agents, name)) as fh:
                text = fh.read()
            head = text.split("\n---\n", 1)[0]
            self.assertIn("name: %s\n" % name[:-3], head)
            self.assertIn('description: "', head)
            tools = [line[4:] for line in head.splitlines() if line.startswith("  - ")]
            self.assertEqual(tools, build_gemini.READ_ONLY_TOOLS)
            self.assertNotIn("model:", head)

    def test_hooks_use_gemini_events(self):
        with open(os.path.join(self.out, "hooks", "hooks.json")) as fh:
            doc = json.load(fh)
        self.assertEqual(sorted(doc["hooks"]), ["AfterAgent", "AfterTool", "SessionStart"])
        self.assertEqual(doc["hooks"]["AfterTool"][0]["matcher"], "write_file|replace")
        text = json.dumps(doc)
        self.assertNotIn("CLAUDE_PLUGIN_ROOT", text)
        for groups in doc["hooks"].values():
            for h in groups[0]["hooks"]:
                self.assertTrue(h["command"].startswith('python3 "${extensionPath}/scripts/flight_check.py" hook '))
                self.assertGreaterEqual(h["timeout"], 1000)

    def test_refuses_a_non_empty_directory(self):
        with self.assertRaises(SystemExit):
            build_gemini.build(self.out)


if __name__ == "__main__":
    unittest.main()
