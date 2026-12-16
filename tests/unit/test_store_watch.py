"""The development-only store rules watcher: signal extraction and change detection, offline."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "tools"))
import store_watch  # noqa: E402


class StoreWatchTests(unittest.TestCase):
    def test_signals(self):
        apple = "<main><p>Last Updated: <b>October 16, 2026</b></p></main>"
        self.assertEqual(store_watch.signal("apple-date", apple), "October 16, 2026")
        play = ("<h2>Target API level requirements</h2><p>Starting August 31 2026: New apps and app updates must "
                "target Android 16 (API level 36) or higher</p>")
        self.assertEqual(store_watch.signal("play-target", play), "August 31 2026: API level 36")
        art = '<div class="cc"><h1>Title</h1><script>x=1</script><p>Body  text</p></article>'
        same = '<div class="cc">\n<h1>Title</h1>\n<p>Body text</p></article>'
        self.assertTrue(store_watch.signal("article", art).startswith("sha256:"))
        self.assertEqual(store_watch.signal("article", art), store_watch.signal("article", same))
        self.assertIsNone(store_watch.signal("apple-date", "<p>no date</p>"))
        self.assertEqual(store_watch.signal("cws-date", "<p>Last updated 2025-05-22 UTC.</p>"), "2025-05-22")
        self.assertEqual(store_watch.signal("mss-version", "<p>Document version: 7.20 Publish date</p>"), "version 7.20")
        sec = store_watch.signal("section", "<p>Intro</p><p>Pre-Generated: rules</p>", "Pre-Generated:")
        self.assertTrue(sec.startswith("sha256:"))
        self.assertIsNone(store_watch.signal("section", "<p>nothing</p>", "Pre-Generated:"))

    def test_compare_and_report(self):
        pages = store_watch.PAGES
        state = {"signals": {p["id"]: "v1" for p in pages}}
        current = {p["id"]: "v1" for p in pages}
        self.assertEqual(store_watch.compare(state, current), ([], []))
        current[pages[0]["id"]] = "v2"
        current[pages[1]["id"]] = None
        current[pages[2]["id"]] = OSError("offline")
        changed, problems = store_watch.compare(state, current)
        self.assertEqual([(p["id"], o, n) for p, o, n in changed], [(pages[0]["id"], "v1", "v2")])
        self.assertEqual(len(problems), 2)
        text = store_watch.report(changed, problems)
        self.assertIn("store-guidelines.json", text)
        self.assertIn("--update", text)

    def test_recorded_state_covers_every_page(self):
        state = store_watch.load_state()
        self.assertEqual(set(state["signals"]), {p["id"] for p in store_watch.PAGES})


if __name__ == "__main__":
    unittest.main()
