"""Live check: the plan sends nothing; the analysis reads saved responses only and never keeps leaked secrets."""

import datetime
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import helpers  # noqa: E402,F401
from flight_check_lib import live  # noqa: E402
from test_state import run_cli  # noqa: E402

NOW = datetime.datetime(2026, 12, 16, 12, 0, 0, tzinfo=datetime.timezone.utc)
SECRET_LINE = "API_" + "KEY=" + "x" * 12  # built at runtime: never a credential-like literal


class LiveTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="flight-check-live-")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.sd = os.path.join(self.root, ".flight-check")

    def save(self, d, rid, status, headers=(), body=""):
        with open(os.path.join(d, rid + ".head"), "w") as fh:
            fh.write("HTTP/2 %d\r\n%s\r\n\r\n" % (status, "".join("%s: %s\r\n" % h for h in headers)))
        with open(os.path.join(d, rid + ".body"), "w") as fh:
            fh.write(body)

    def test_url_rules(self):
        self.assertEqual(live.check_url("https://Shop.Example.com:8443/app")["home"], "https://shop.example.com:8443/app")
        self.assertEqual(live.check_url("http://example.com")["origin"], "https://example.com")
        for bad in ("example.com", "ftp://example.com", "https://user:pw@example.com", "https://exa mple.com",
                    "https://example.com/a;rm", "https://example.com:99999"):
            with self.assertRaises(live.LiveError, msg=bad):
                live.check_url(bad)

    def test_plan_is_one_get_only_command_to_one_origin(self):
        doc = live.plan(self.sd, "https://example.com", NOW)
        cmd = doc["command"]
        self.assertTrue(cmd.startswith("curl "))
        self.assertEqual(cmd.count("--next"), len(doc["requests"]) - 1)
        for bad in ("-X", "--request", "--data", "-d ", "--cookie", "-b ", "--header", "-H ", "--user ", "-u ", "|", ";", "&"):
            self.assertNotIn(bad, cmd)
        self.assertTrue(all(r["url"].split("/")[2] == "example.com" for r in doc["requests"]))
        self.assertTrue(os.path.isfile(os.path.join(self.sd, "evidence", "live", ".gitignore")))

    def test_analysis_of_a_careless_site(self):
        d = live.plan(self.sd, "https://example.com", NOW)["dir"]
        self.save(d, "home", 200, [("Server", "nginx/1.18.0"), ("Set-Cookie", "session=abc; Path=/")],
                  '<html><head></head><body><img src="a.png"><a href="/legal/privacy">Privacy</a></body></html>')
        self.save(d, "plain-http", 200)
        self.save(d, "not-found", 500, body="Traceback (most recent call last):\n  File app.py")
        self.save(d, "env-file", 200, body=SECRET_LINE + "\nDB_HOST=db\n")
        self.save(d, "git-head", 200, body="ref: refs/heads/main\n")
        self.save(d, "phpinfo", 404)
        self.save(d, "admin", 200, body="<h1>Users</h1>")
        doc = live.analyze(d)
        st = {i["id"]: i["state"] for i in doc["items"]}
        for cid in ("LIVE-HTTPS-REDIRECT", "LIVE-HSTS", "LIVE-CSP", "LIVE-VERSION-DISCLOSURE", "LIVE-COOKIES",
                    "LIVE-ERROR-DISCLOSURE", "LIVE-ENV-FILE", "LIVE-GIT-EXPOSED", "LIVE-ADMIN", "LIVE-TERMS-PAGE",
                    "LIVE-A11Y-BASICS"):
            self.assertEqual(st[cid], "FAILED", cid)
        self.assertEqual(st["LIVE-PRIVACY-PAGE"], "PASSED")  # linked from the homepage
        self.assertFalse(os.path.exists(os.path.join(d, "env-file.body")))  # the leaked file is not kept
        text = ""
        for name in ("live-check.json", "live-check.md"):
            with open(os.path.join(d, name)) as fh:
                text += fh.read()
        self.assertNotIn("x" * 12, text)
        self.assertIn("not a penetration test", text)

    def test_analysis_of_a_careful_site_through_the_cli(self):
        out = run_cli("live", "plan", "--root", self.root, "--url", "https://example.com", "--now", "2026-12-16T12:00:00Z")[1]
        d = out["dir"]
        csp = "default-src 'self'; frame-ancestors 'none'"
        self.save(d, "home", 200, [("Strict-Transport-Security", "max-age=31536000"), ("Content-Security-Policy", csp),
                                   ("X-Content-Type-Options", "nosniff"),
                                   ("Set-Cookie", "sid=1; Secure; HttpOnly; SameSite=Lax")],
                  '<html lang="en"><head><title>Shop</title><meta name="viewport" content="width=device-width">'
                  '</head><body><img src="a.png" alt="Logo"></body></html>')
        self.save(d, "plain-http", 301, [("Location", "https://example.com/")])
        for rid in ("not-found", "env-file", "git-head", "phpinfo", "server-status", "actuator-env", "debug"):
            self.save(d, rid, 404)
        self.save(d, "admin", 302, [("Location", "/login")])
        self.save(d, "privacy", 200, body="Privacy")
        self.save(d, "terms", 200, body="Terms")
        code, res = run_cli("live", "analyze", "--root", self.root, "--dir", d)
        self.assertEqual(code, 0, res)
        self.assertEqual(res["needs_attention"], [])
        self.assertEqual(res["counts"]["FAILED"], 0)
        code, res = run_cli("live", "analyze", "--root", self.root, "--dir", self.root)
        self.assertNotEqual(code, 0)

    def test_no_response_checks_nothing(self):
        d = live.plan(self.sd, "https://example.com", NOW)["dir"]
        doc = live.analyze(d)
        self.assertEqual([i["state"] for i in doc["items"]], ["NOT_CHECKED"])
        with open(os.path.join(d, "live-check.json")) as fh:
            self.assertEqual(json.load(fh)["counts"]["NOT_CHECKED"], 1)


if __name__ == "__main__":
    unittest.main()
