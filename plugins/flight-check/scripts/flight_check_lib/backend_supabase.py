"""Supabase provider for the backend check: what the deployed project's database and auth settings really are,
compared with what the repository's migrations and config say.

The plan is one read-only SELECT over Postgres catalogs (never the project's own tables, so no row data can come back),
run with `supabase db query --remote --read-only`, plus `supabase config diff`, which is read-only and never compares
secret values. Both write their answers into the check directory; analysis is offline.
"""

import json
import os
import re
import shlex

from . import textsafety

NAME = "Supabase"
# Schemas Supabase manages itself; their tables are not the app's tables.
SYSTEM_SCHEMAS = ("pg_catalog", "information_schema", "pg_toast", "auth", "storage", "realtime", "_realtime",
                  "supabase_functions", "supabase_migrations", "extensions", "graphql", "graphql_public", "net",
                  "pgsodium", "pgsodium_masks", "vault", "cron", "pgbouncer", "_analytics", "pgmq", "topology")
OPEN_ROLES = ("anon", "public")

QUERY = """select json_build_object(
  'tables', (select coalesce(json_agg(json_build_object(
                'schema', n.nspname, 'table', c.relname, 'rls', c.relrowsecurity, 'force_rls', c.relforcerowsecurity)
              order by n.nspname, c.relname), '[]'::json)
             from pg_catalog.pg_class c join pg_catalog.pg_namespace n on n.oid = c.relnamespace
             where c.relkind in ('r', 'p') and n.nspname not in (%(system)s) and n.nspname not like 'pg_temp%%'),
  'policies', (select coalesce(json_agg(json_build_object(
                'schema', p.schemaname, 'table', p.tablename, 'name', p.policyname, 'permissive', p.permissive,
                'roles', p.roles, 'cmd', p.cmd, 'using', p.qual, 'check', p.with_check)
              order by p.schemaname, p.tablename, p.policyname), '[]'::json)
             from pg_catalog.pg_policies p
             where p.schemaname not in (%(system)s) or (p.schemaname = 'storage' and p.tablename = 'objects')),
  'buckets', (select coalesce(json_agg(json_build_object('id', b.id, 'public', b.public) order by b.id), '[]'::json)
              from storage.buckets b),
  'exposed_schemas', current_setting('pgrst.db_schemas', true)
) as flight_check
""" % {"system": ", ".join("'%s'" % s for s in SYSTEM_SCHEMAS)}



def detect(root):
    """The Supabase project folder in the repository, or None."""
    folder = os.path.join(root, "supabase")
    if os.path.isdir(folder) and any(os.path.exists(os.path.join(folder, n))
                                     for n in ("config.toml", "config.json", "config.jsonc", "migrations")):
        return folder
    return None


def plan_files():
    return {"query.sql": QUERY}


def command(root, check_dir):
    q = shlex.quote
    return ("supabase --workdir %s --agent no db query --remote --read-only --output json --file %s > %s; "
            "supabase --workdir %s --agent no config diff --output-format json > %s" % (
                q(root), q(os.path.join(check_dir, "query.sql")), q(os.path.join(check_dir, "db.json")),
                q(root), q(os.path.join(check_dir, "config-diff.json"))))


def reads():
    return [{"id": "database", "what": "Tables and whether row-level security is on, the access policies on them and "
                                        "on storage, and which storage buckets are public. Postgres catalog only; "
                                        "never the rows in your tables.", "how": "supabase db query --remote --read-only"},
            {"id": "config", "what": "Hosted project settings that differ from your config file, such as auth "
                                     "settings. Secret values are never compared.", "how": "supabase config diff"}]


# --- repository side ---------------------------------------------------------------------------------------------

def _strip_sql_comments(text):
    """Blank out comments, keeping newlines so line numbers stay right."""
    text = re.sub(r"/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m.group(0)), text, flags=re.S)
    return re.sub(r"--[^\n]*", lambda m: " " * len(m.group(0)), text)


_IDENT = r'(?:"[^"]+"|[A-Za-z_][\w$]*)'
_QNAME = r"(%s(?:\s*\.\s*%s)?)" % (_IDENT, _IDENT)


def _name(q):
    parts = [p.strip().strip('"') for p in re.split(r"\s*\.\s*", q.strip())]
    return (parts[0], parts[1]) if len(parts) == 2 else ("public", parts[0])


def _sql_files(folder):
    out = []
    for sub in ("migrations", "schemas"):
        d = os.path.join(folder, sub)
        if os.path.isdir(d):
            out += sorted(os.path.join(d, n) for n in os.listdir(d) if n.endswith(".sql"))
    return out


def _ref(root, path, offset, text):
    line = text.count("\n", 0, offset) + 1
    raw = text.splitlines()[line - 1] if line - 1 < len(text.splitlines()) else ""
    return {"path": os.path.relpath(path, root).replace(os.sep, "/"), "line": line, "quote": raw.strip()[:300]}


def parse_migrations(root, folder):
    """Tables, RLS state, policies, and buckets that the migrations (in order) leave behind, with where each was set."""
    tables, rls, policies, buckets = {}, {}, {}, {}
    for path in _sql_files(folder):
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                original = fh.read(5000000)
        except OSError:
            continue
        text = _strip_sql_comments(original)
        events = []
        for m in re.finditer(r"\bcreate\s+table\s+(?:if\s+not\s+exists\s+)?" + _QNAME, text, re.I):
            events.append((m.start(), "table", _name(m.group(1)), None))
        for m in re.finditer(r"\balter\s+table\s+(?:only\s+)?(?:if\s+exists\s+)?" + _QNAME +
                             r"\s+(enable|disable)\s+row\s+level\s+security", text, re.I):
            events.append((m.start(), "rls", _name(m.group(1)), m.group(2).lower() == "enable"))
        for m in re.finditer(r"\bcreate\s+policy\s+(%s)\s+on\s+%s([^;]*)" % (_IDENT, _QNAME), text, re.I):
            events.append((m.start(), "policy", _name(m.group(2)), (m.group(1).strip('"'), m.group(3))))
        for m in re.finditer(r"\bdrop\s+policy\s+(?:if\s+exists\s+)?(%s)\s+on\s+%s" % (_IDENT, _QNAME), text, re.I):
            events.append((m.start(), "drop", _name(m.group(2)), m.group(1).strip('"')))
        for m in re.finditer(r"\balter\s+policy\s+(%s)\s+on\s+%s\s+rename\s+to\s+(%s)" % (_IDENT, _QNAME, _IDENT), text, re.I):
            events.append((m.start(), "rename", _name(m.group(2)), (m.group(1).strip('"'), m.group(3).strip('"'))))
        for m in re.finditer(r"\binsert\s+into\s+storage\s*\.\s*buckets\s*\(([^)]*)\)\s*values\s*(.*?);", text, re.I | re.S):
            cols = [c.strip().strip('"').lower() for c in m.group(1).split(",")]
            for row in re.findall(r"\(([^()]*)\)", m.group(2)):
                vals = [v.strip().strip("'") for v in row.split(",")]
                if len(vals) == len(cols) and "id" in cols:
                    rec = dict(zip(cols, vals))
                    events.append((m.start(), "bucket", rec["id"], rec.get("public", "false").lower() == "true"))
        for offset, kind, key, val in sorted(events, key=lambda e: e[0]):
            ref = _ref(root, path, offset, original)
            if kind == "table":
                tables.setdefault(key, ref)
            elif kind == "rls":
                rls[key] = (val, ref)
            elif kind == "policy":
                name, rest = val
                roles = re.search(r"\bto\s+([\w\s,\"]+?)(?:\busing\b|\bwith\b|$)", rest, re.I)
                using = re.search(r"\busing\s*\((.*)\)", rest, re.I | re.S)
                policies[(key[0], key[1], name)] = {"ref": ref,
                                                    "roles": [r.strip().strip('"').lower() for r in roles.group(1).split(",")] if roles else ["public"],
                                                    "using": using.group(1).strip() if using else ""}
            elif kind == "drop":
                policies.pop((key[0], key[1], val), None)
            elif kind == "rename":
                old = policies.pop((key[0], key[1], val[0]), None)
                if old:
                    policies[(key[0], key[1], val[1])] = old
            elif kind == "bucket":
                buckets[key] = (val, ref)
    return {"tables": tables, "rls": rls, "policies": policies, "buckets": buckets}


def _toml(text):
    """Enough TOML for supabase/config.toml: [section] headers and key = scalar or one-line array. {path: (value, line)}."""
    out, section = {}, ""
    for i, line in enumerate(text.splitlines(), 1):
        s = line.split("#", 1)[0].strip() if not re.search(r"""["'][^"']*#""", line) else line.strip()
        if not s:
            continue
        m = re.match(r"^\[\s*([^\]]+?)\s*\]$", s)
        if m:
            section = m.group(1).replace('"', "")
            continue
        m = re.match(r'^("?[\w.-]+"?)\s*=\s*(.+)$', s)
        if not m:
            continue
        key, raw = m.group(1).strip('"'), m.group(2).strip()
        if raw in ("true", "false"):
            val = raw == "true"
        elif raw.startswith(("'", '"')):
            val = raw[1:].split(raw[0], 1)[0]
        elif raw.startswith("["):
            val = [v.strip().strip("'\"") for v in raw.strip("[]").split(",") if v.strip()]
        else:
            val = raw
        out[(section + "." + key) if section else key] = (val, i)
    return out


def _flatten(obj, prefix=""):
    out = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.update(_flatten(v, prefix + "." + k if prefix else k))
    else:
        out[prefix] = (obj, None)
    return out


def parse_config(root, folder):
    """({dotted key: (value, line)}, relative path) from config.toml or config.json(c), or ({}, None)."""
    for name in ("config.toml", "config.jsonc", "config.json"):
        path = os.path.join(folder, name)
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8", errors="replace") as fh:
            text = fh.read(1000000)
        rel = os.path.relpath(path, root).replace(os.sep, "/")
        if name.endswith(".toml"):
            return _toml(text), rel, text
        try:
            data = json.loads(re.sub(r"(?m)^\s*//[^\n]*$|/\*.*?\*/", "", text, flags=re.S))
        except ValueError:
            return {}, rel, text
        flat = _flatten(data)
        for key in list(flat):
            last = key.rsplit(".", 1)[-1]
            m = re.search(r'"%s"\s*:' % re.escape(last), text)
            flat[key] = (flat[key][0], text.count("\n", 0, m.start()) + 1 if m else None)
        return flat, rel, text
    return {}, None, ""


# --- live side ---------------------------------------------------------------------------------------------------

def _find(obj, key, depth=0):
    if depth > 8:
        return None
    if isinstance(obj, dict):
        if key in obj:
            return obj[key]
        for v in obj.values():
            hit = _find(v, key, depth + 1)
            if hit is not None:
                return hit
    elif isinstance(obj, list):
        for v in obj:
            hit = _find(v, key, depth + 1)
            if hit is not None:
                return hit
    return None


def load_live(check_dir):
    """The catalog answer, keeping only known fields; None when it is missing or not the expected shape."""
    try:
        with open(os.path.join(check_dir, "db.json"), encoding="utf-8") as fh:
            raw = json.load(fh)
    except (OSError, ValueError):
        return None
    data = _find(raw, "flight_check")
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except ValueError:
            return None
    if not isinstance(data, dict) or not isinstance(data.get("tables"), list):
        return None

    def s(v, n=200):
        return str(v)[:n] if v is not None else None

    def expr(v):
        return textsafety.redact(str(v))[0][:500] if v is not None else None

    return {
        "tables": [{"schema": s(t.get("schema")), "table": s(t.get("table")), "rls": t.get("rls") is True}
                   for t in data["tables"] if isinstance(t, dict)],
        "policies": [{"schema": s(p.get("schema")), "table": s(p.get("table")), "name": s(p.get("name")),
                      "roles": [s(r).lower() for r in (p.get("roles") or []) if r] if isinstance(p.get("roles"), list)
                      else [r.strip().lower() for r in re.split(r"[{},]", str(p.get("roles") or "")) if r.strip()],
                      "cmd": s(p.get("cmd"), 20), "using": expr(p.get("using")), "check": expr(p.get("check"))}
                     for p in data.get("policies") or [] if isinstance(p, dict)],
        "buckets": [{"id": s(b.get("id")), "public": b.get("public") is True} for b in data.get("buckets") or []
                    if isinstance(b, dict)],
        "exposed_schemas": s(data.get("exposed_schemas"), 500),
    }


def load_config_diff(check_dir):
    """Auth changes from `config diff`, keeping only path, kind, and the two values; None when unreadable."""
    try:
        with open(os.path.join(check_dir, "config-diff.json"), encoding="utf-8") as fh:
            text = fh.read()
    except OSError:
        return None
    try:
        raw = json.loads(text)
    except ValueError:
        lines = [ln for ln in text.splitlines() if ln.strip().startswith("{")]
        try:
            raw = json.loads(lines[-1]) if lines else None
        except ValueError:
            return None
    changes = raw.get("changes") if isinstance(raw, dict) else None
    if not isinstance(changes, list):
        return None
    out = []
    for c in changes:
        if not isinstance(c, dict):
            continue
        path = c.get("path")
        path = ".".join(str(p) for p in path) if isinstance(path, list) else str(path or "")
        if path.split(".", 1)[0] != "auth":
            continue
        out.append({"path": path[:200], "kind": str(c.get("kind") or c.get("type") or "")[:30],
                    "local": textsafety.redact(json.dumps(c.get("local")))[0][:200],
                    "remote": textsafety.redact(json.dumps(c.get("remote")))[0][:200]})
    return out


# --- comparison --------------------------------------------------------------------------------------------------

def _open_expr(e):
    return (e or "").strip().strip("()").strip().lower() in ("true", "1 = 1", "1=1")


def analyze(root, check_dir, item):
    """Append backend check items with the given `item(...)` function. Never passes a check it could not read."""
    folder = detect(root)
    repo = parse_migrations(root, folder) if folder else {"tables": {}, "rls": {}, "policies": {}, "buckets": {}}
    config, config_path, config_text = parse_config(root, folder) if folder else ({}, None, "")
    config_lines = config_text.splitlines()

    def cfg_ref(line):
        return {"path": config_path, "line": line, "quote": config_lines[line - 1].strip()[:300]} \
            if line and line - 1 < len(config_lines) else None
    live = load_live(check_dir)
    exposed = {"public"} | {s for s in (config.get("api.schemas", ([], None))[0] or []) if isinstance(s, str)}
    if live and live["exposed_schemas"]:
        exposed |= {x.strip() for x in live["exposed_schemas"].split(",") if x.strip()}
    live_ref = lambda key, value: {"file": "db.json", "key": key, "value": value}  # noqa: E731

    def repo_for(schema, table):
        refs = []
        if (schema, table) in repo["tables"]:
            refs.append(repo["tables"][(schema, table)])
        if (schema, table) in repo["rls"]:
            refs.append(repo["rls"][(schema, table)][1])
        return refs

    if live is None:
        for cid, title, domain in (("BACKEND-RLS-OFF", "Every table the API exposes has row-level security on", "data-protection"),
                                   ("BACKEND-RLS-NO-POLICY", "Tables with row-level security have policies", "data-protection"),
                                   ("BACKEND-POLICY-OPEN", "No policy lets anyone read or change data", "authorization"),
                                   ("BACKEND-POLICY-DRIFT", "Live policies match the migrations", "authorization"),
                                   ("BACKEND-BUCKET-PUBLIC", "Storage buckets are public only where the repo says so", "data-protection")):
            item(cid, domain, "NOT_CHECKED", title, "The database answer was not saved or could not be read, so this "
                 "was not checked. It stays unverified.", [], None)
    else:
        policies_by_table = {}
        for p in live["policies"]:
            policies_by_table.setdefault((p["schema"], p["table"]), []).append(p)
        app_tables = [t for t in live["tables"] if t["schema"] in exposed]
        off = [t for t in app_tables if not t["rls"]]
        for t in off[:50]:
            key = (t["schema"], t["table"])
            repo_on = repo["rls"].get(key, (None,))[0]
            item("BACKEND-RLS-OFF", "data-protection", "FAILED",
                 "Row-level security is off on %s.%s" % key,
                 "Anyone with the project's public key can read and change every row of %s.%s through the API.%s"
                 % (key[0], key[1], " The migrations turn it on, so it was turned off by hand." if repo_on else ""),
                 repo_for(*key), live_ref("tables[%s.%s].rls" % key, False), control="DATA-STORE-ACCESS")
        if not off:
            item("BACKEND-RLS-OFF", "data-protection", "PASSED", "Every table the API exposes has row-level security on",
                 "%d table(s) in %s checked." % (len(app_tables), ", ".join(sorted(exposed))), [],
                 live_ref("tables", "all rls=true"), control="DATA-STORE-ACCESS")
        nopol = [t for t in app_tables if t["rls"] and not policies_by_table.get((t["schema"], t["table"]))]
        for t in nopol[:50]:
            key = (t["schema"], t["table"])
            item("BACKEND-RLS-NO-POLICY", "data-protection", "REVIEW", "%s.%s has row-level security but no policies" % key,
                 "No one can read or change it through the API. That is fine if only the server uses it; otherwise the "
                 "app cannot reach this data.", repo_for(*key), live_ref("policies[%s.%s]" % key, []),
                 control="DATA-STORE-ACCESS")
        opened = [p for p in live["policies"] if set(p["roles"]) & set(OPEN_ROLES)
                  and (_open_expr(p["using"]) or (p["using"] is None and _open_expr(p["check"])))]
        for p in opened[:50]:
            rp = repo["policies"].get((p["schema"], p["table"], p["name"]))
            item("BACKEND-POLICY-OPEN", "authorization", "FAILED",
                 "Policy \"%s\" on %s.%s lets anyone %s" % (p["name"], p["schema"], p["table"],
                                                           {"SELECT": "read every row", "INSERT": "add rows",
                                                            "UPDATE": "change every row", "DELETE": "delete every row"}
                                                           .get(p["cmd"], "read and change every row")),
                 "It applies to %s with the condition true. Confirm this table is meant to be fully public." % ", ".join(p["roles"]),
                 [rp["ref"]] if rp else [], live_ref("policies[%s.%s.%s]" % (p["schema"], p["table"], p["name"]),
                                                     {"roles": p["roles"], "cmd": p["cmd"], "using": p["using"]}),
                 control="AUTHZ-OBJECT-LEVEL")
        if not opened:
            item("BACKEND-POLICY-OPEN", "authorization", "PASSED", "No policy lets anyone read or change data",
                 "%d policies checked." % len(live["policies"]), [], live_ref("policies", "none open"),
                 control="AUTHZ-OBJECT-LEVEL")
        live_keys = {(p["schema"], p["table"], p["name"]) for p in live["policies"]}
        live_tables = {(t["schema"], t["table"]) for t in live["tables"]} | {("storage", "objects")}
        repo_keys = {k for k in repo["policies"] if (k[0], k[1]) in live_tables}
        extra, missing = sorted(live_keys - set(repo["policies"])), sorted(repo_keys - live_keys)
        for k in extra[:50]:
            item("BACKEND-POLICY-DRIFT", "authorization", "FAILED", "Policy \"%s\" on %s.%s exists live but in no migration" % (k[2], k[0], k[1]),
                 "It was added by hand (for example in the dashboard), so the repository no longer describes who can "
                 "reach this data, and a fresh setup would not have it.", [],
                 live_ref("policies[%s.%s.%s]" % k, "present"), control="AUTHZ-OBJECT-LEVEL")
        for k in missing[:50]:
            item("BACKEND-POLICY-DRIFT", "authorization", "FAILED", "Policy \"%s\" on %s.%s is in the migrations but not live" % (k[2], k[0], k[1]),
                 "It was removed or never applied, so the live database may allow or block more than the code expects.",
                 [repo["policies"][k]["ref"]], live_ref("policies[%s.%s.%s]" % k, "absent"), control="AUTHZ-OBJECT-LEVEL")
        if not extra and not missing:
            item("BACKEND-POLICY-DRIFT", "authorization", "PASSED" if repo["policies"] or live_keys else "NOT_CHECKED",
                 "Live policies match the migrations",
                 "%d policies on both sides." % len(live_keys) if repo["policies"] or live_keys else
                 "Neither side has policies to compare.", [], live_ref("policies", "matches"), control="AUTHZ-OBJECT-LEVEL")
        cfg_buckets = {k.split(".")[2]: (v[0] is True, v[1]) for k, v in config.items()
                       if k.startswith("storage.buckets.") and k.endswith(".public") and k.count(".") == 3}
        public = [b for b in live["buckets"] if b["public"]]
        for b in public[:50]:
            in_repo = repo["buckets"].get(b["id"])
            in_cfg = cfg_buckets.get(b["id"])
            refs = ([in_repo[1]] if in_repo else []) + \
                ([cfg_ref(in_cfg[1])] if in_cfg and cfg_ref(in_cfg[1]) else [])
            repo_public = (in_repo and in_repo[0]) or (in_cfg and in_cfg[0])
            if repo_public:
                item("BACKEND-BUCKET-PUBLIC", "data-protection", "REVIEW", "Bucket \"%s\" is public, as the repo intends" % b["id"],
                     "Anyone with a file's link can download it. Fine for things like avatars; not for private files.",
                     refs, live_ref("buckets[%s].public" % b["id"], True), control="DATA-STORE-ACCESS")
            else:
                item("BACKEND-BUCKET-PUBLIC", "data-protection", "FAILED",
                     "Bucket \"%s\" is public live but %s in the repo" % (b["id"], "private" if (in_repo or in_cfg) else "not defined"),
                     "Anyone with a file's link can download its files, and the repository does not say it should be public.",
                     refs, live_ref("buckets[%s].public" % b["id"], True), control="DATA-STORE-ACCESS")
        if not public:
            item("BACKEND-BUCKET-PUBLIC", "data-protection", "PASSED", "No storage bucket is public",
                 "%d bucket(s) checked." % len(live["buckets"]), [], live_ref("buckets", "none public"),
                 control="DATA-STORE-ACCESS")

    diff = load_config_diff(check_dir)
    if diff is None:
        item("BACKEND-AUTH-DRIFT", "authentication", "NOT_CHECKED", "Auth settings match the config file",
             "The settings comparison was not saved or could not be read (it needs the Supabase CLI logged in and the "
             "project linked). It stays unverified.", [], None)
    elif not config_path:
        item("BACKEND-AUTH-DRIFT", "authentication", "NOT_CHECKED", "Auth settings match the config file",
             "The repository has no supabase config file to compare with.", [], None)
    else:
        for c in diff[:50]:
            key = c["path"]
            line = config.get(key, (None, None))[1]
            refs = [cfg_ref(line)] if cfg_ref(line) else []
            item("BACKEND-AUTH-DRIFT", "authentication", "FAILED", "Auth setting %s differs from the config file" % key,
                 "Live: %s. Repo: %s. A setting changed in the dashboard is not what the repository says; check which one "
                 "is intended (for example, turning off email confirmation lets anyone sign up with an address they do "
                 "not own)." % (c["remote"], c["local"]), refs,
                 {"file": "config-diff.json", "key": key, "value": c["remote"]}, control="AUTHN-CREDENTIALS")
        if not diff:
            item("BACKEND-AUTH-DRIFT", "authentication", "PASSED", "Auth settings match the config file",
                 "No auth setting differs.", [], {"file": "config-diff.json", "key": "auth", "value": "no differences"})
    return {"repo_folder": os.path.relpath(folder, root) if folder else None, "config": config_path,
            "migrations_policies": len(repo["policies"])}
