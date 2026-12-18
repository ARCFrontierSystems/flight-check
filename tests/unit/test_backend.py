"""Backend check (Supabase): read-only plan, offline comparison of saved answers with the repo, fail-safe states."""

import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import helpers  # noqa: E402,F401
from flight_check_lib import backend, backend_supabase  # noqa: E402
from test_state import run_cli  # noqa: E402

MIGRATION = """-- initial schema
create table public.profiles (id uuid primary key, name text);
alter table public.profiles enable row level security;
create policy "Own profile" on public.profiles for select to authenticated using (auth.uid() = id);
create table public.notes (id bigint primary key, body text);
alter table public.notes enable row level security;
create policy "Old policy" on public.notes for select to authenticated using (true);
drop policy "Old policy" on public.notes;
create policy "Read own notes" on public.notes for select to authenticated using (auth.uid() is not null);
insert into storage.buckets (id, name, public) values ('avatars', 'avatars', true), ('invoices', 'invoices', false);
"""
CONFIG = """[api]
schemas = ["public", "api"]

[auth]
enable_signup = true

[auth.email]
enable_confirmations = true

[storage.buckets.exports]
public = false
"""
CONN = "postgresql://postgres:" + "hunter2" * 2 + "@db.example.supabase.co:5432/postgres"  # built at runtime


def live_answer(**over):
    data = {"tables": [{"schema": "public", "table": "profiles", "rls": False, "force_rls": False},
                       {"schema": "public", "table": "notes", "rls": True, "force_rls": False},
                       {"schema": "public", "table": "audit", "rls": True, "force_rls": False},
                       {"schema": "auth", "table": "users", "rls": True, "force_rls": False}],
            "policies": [{"schema": "public", "table": "profiles", "name": "Own profile", "permissive": "PERMISSIVE",
                          "roles": ["authenticated"], "cmd": "SELECT", "using": "(auth.uid() = id)", "check": None},
                         {"schema": "public", "table": "notes", "name": "Anyone can read", "permissive": "PERMISSIVE",
                          "roles": ["anon"], "cmd": "SELECT", "using": "true", "check": None}],
            "buckets": [{"id": "avatars", "public": True}, {"id": "invoices", "public": True},
                        {"id": "exports", "public": False}],
            "exposed_schemas": "public, api"}
    data.update(over)
    return [{"flight_check": data, "note": CONN}]  # a stray value must never reach the evidence


class BackendTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="flight-check-backend-")
        self.addCleanup(shutil.rmtree, self.root, True)
        os.makedirs(os.path.join(self.root, "supabase", "migrations"))
        with open(os.path.join(self.root, "supabase", "migrations", "20260101000000_init.sql"), "w") as fh:
            fh.write(MIGRATION)
        with open(os.path.join(self.root, "supabase", "config.toml"), "w") as fh:
            fh.write(CONFIG)

    def plan(self):
        code, out = run_cli("backend", "plan", "--root", self.root, "--now", "2026-12-18T12:00:00Z")
        self.assertEqual(code, 0, out)
        return out

    def save(self, d, db=None, diff=None):
        if db is not None:
            with open(os.path.join(d, "db.json"), "w") as fh:
                json.dump(db, fh)
        if diff is not None:
            with open(os.path.join(d, "config-diff.json"), "w") as fh:
                json.dump(diff, fh)

    def analyze(self, d):
        code, out = run_cli("backend", "analyze", "--root", self.root, "--dir", d)
        self.assertEqual(code, 0, out)
        with open(out["evidence"]) as fh:
            return out, json.load(fh)

    def test_plan_is_read_only_and_sends_nothing(self):
        out = self.plan()
        backend.check_read_only(backend_supabase.QUERY)
        with open(os.path.join(out["dir"], "query.sql")) as fh:
            sql = fh.read()
        self.assertNotIn("public.profiles", sql)  # catalogs only, never the app's own tables
        cmd = out["command"]
        self.assertEqual(cmd.count("--read-only"), 1)
        self.assertIn("config diff", cmd)
        for bad in ("--yes", "push", "reset", "pull", "db dump", "password", "--db-url"):
            self.assertNotIn(bad, cmd)
        for bad in ("delete from x", "select 1; update t set a = 1", "select pg_terminate_backend(1)"):
            with self.assertRaises(backend.BackendError):
                backend.check_read_only(bad)
        code, out = run_cli("backend", "plan", "--root", self.root, "--provider", "aws")
        self.assertNotEqual(code, 0)

    def test_drift_and_open_access_are_found_with_both_sides(self):
        d = self.plan()["dir"]
        diff = {"schema_version": 1, "changes": [
            {"path": ["auth", "email", "enable_confirmations"], "kind": "update", "local": True, "remote": False},
            {"path": ["api", "max_rows"], "kind": "update", "local": 1000, "remote": 500}]}
        self.save(d, live_answer(), diff)
        out, doc = self.analyze(d)
        by = {}
        for i in doc["items"]:
            by.setdefault(i["id"], []).append(i)
        off = by["BACKEND-RLS-OFF"][0]
        self.assertEqual(off["state"], "FAILED")
        self.assertIn("turned off by hand", off["detail"])
        self.assertEqual([(r["path"], r["line"]) for r in off["repo_evidence"]],
                         [("supabase/migrations/20260101000000_init.sql", 2), ("supabase/migrations/20260101000000_init.sql", 3)])
        self.assertEqual(off["repo_evidence"][1]["quote"], "alter table public.profiles enable row level security;")
        self.assertEqual(off["live_evidence"], {"file": "db.json", "key": "tables[public.profiles].rls", "value": False})
        self.assertEqual(by["BACKEND-RLS-NO-POLICY"][0]["state"], "REVIEW")  # public.audit
        self.assertEqual(by["BACKEND-POLICY-OPEN"][0]["state"], "FAILED")
        drift = {i["title"] for i in by["BACKEND-POLICY-DRIFT"]}
        self.assertIn('Policy "Anyone can read" on public.notes exists live but in no migration', drift)
        self.assertIn('Policy "Read own notes" on public.notes is in the migrations but not live', drift)
        self.assertFalse(any("Old policy" in t for t in drift))  # dropped in the migrations
        buckets = {i["title"]: i["state"] for i in by["BACKEND-BUCKET-PUBLIC"]}
        self.assertEqual(buckets['Bucket "avatars" is public, as the repo intends'], "REVIEW")
        self.assertEqual(buckets['Bucket "invoices" is public live but private in the repo'], "FAILED")
        auth = by["BACKEND-AUTH-DRIFT"]
        self.assertEqual(len(auth), 1)  # only auth settings
        self.assertEqual(auth[0]["repo_evidence"][0], {"path": "supabase/config.toml", "line": 8,
                                                       "quote": "enable_confirmations = true"})
        self.assertNotIn("auth.users", json.dumps(doc))  # Supabase's own tables are not the app's
        for name in ("backend-check.json", "backend-check.md"):
            with open(os.path.join(d, name)) as fh:
                self.assertNotIn("hunter2", fh.read())
        self.assertGreater(out["counts"]["FAILED"], 0)

    def test_fails_safe_when_nothing_could_be_read(self):
        d = self.plan()["dir"]
        with open(os.path.join(d, "db.json"), "w") as fh:
            fh.write("Error: not logged in")
        out, doc = self.analyze(d)
        self.assertEqual({i["state"] for i in doc["items"]}, {"NOT_CHECKED"})
        self.assertEqual(out["counts"]["PASSED"], 0)

    def test_clean_project_passes(self):
        d = self.plan()["dir"]
        self.save(d, live_answer(
            tables=[{"schema": "public", "table": "profiles", "rls": True}, {"schema": "public", "table": "notes", "rls": True}],
            policies=[{"schema": "public", "table": "profiles", "name": "Own profile", "roles": ["authenticated"],
                       "cmd": "SELECT", "using": "(auth.uid() = id)"},
                      {"schema": "public", "table": "notes", "name": "Read own notes", "roles": ["authenticated"],
                       "cmd": "SELECT", "using": "(auth.uid() IS NOT NULL)"}],
            buckets=[{"id": "invoices", "public": False}]), {"changes": []})
        _, doc = self.analyze(d)
        self.assertEqual({i["state"] for i in doc["items"]}, {"PASSED"})

    def test_analyze_stays_inside_the_backend_folder(self):
        code, out = run_cli("backend", "analyze", "--root", self.root, "--dir", self.root)
        self.assertNotEqual(code, 0)

    def test_config_jsonc(self):
        os.remove(os.path.join(self.root, "supabase", "config.toml"))
        with open(os.path.join(self.root, "supabase", "config.jsonc"), "w") as fh:
            fh.write('{\n  // comment\n  "auth": {\n    "email": {\n      "enable_confirmations": true\n    }\n  }\n}\n')
        flat, rel, _ = backend_supabase.parse_config(self.root, os.path.join(self.root, "supabase"))
        self.assertEqual((rel, flat["auth.email.enable_confirmations"]), ("supabase/config.jsonc", (True, 5)))


if __name__ == "__main__":
    unittest.main()
