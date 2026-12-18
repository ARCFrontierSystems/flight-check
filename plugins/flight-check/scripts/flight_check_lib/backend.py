"""Backend check: compare the deployed backend's real settings with what the repository says.

Like the live check, Flight Check's scripts never connect to anything. `plan` writes the read-only query files and the
one command that runs them (through the provider's own CLI, which holds the user's login); Claude runs it only after
the user confirms the project is theirs and approves it at the prompt. `analyze` reads the saved answers offline and
keeps settings and metadata only: never keys, connection strings, or row data.

Providers are modules with: NAME, detect(root), plan_files(), command(root, check_dir), reads(), and
analyze(root, check_dir, item). Supabase is the first; AWS (S3 public access and bucket policies) can be added as another.
"""

import datetime
import os
import re

from . import backend_supabase
from .jsonio import InputError, dump_json, load_json, write_text
from .render_md import md

PROVIDERS = {"supabase": backend_supabase}
STATES = ("FAILED", "REVIEW", "PASSED", "NOT_CHECKED")
SCOPE = ("A backend check compares a few read-only answers from your hosted backend with your repository at the time "
         "it ran. It is not a full security review or a certification; a passed item means only that this answer "
         "matched.")
# Statements a plan may contain: reads only. The provider's CLI enforces read-only mode as well.
_READ = re.compile(r"^\s*(select|with)\b", re.I)
_WRITE = re.compile(r"\b(insert|update|delete|merge|truncate|drop|alter|create|grant|revoke|copy|call|do|set|reset|"
                    r"lock|vacuum|comment|refresh|execute|pg_terminate_backend|pg_cancel_backend|dblink\w*|"
                    r"lo_import|lo_export|pg_read_file|pg_write_file|nextval|setval)\b\s*[(\s]", re.I)


class BackendError(Exception):
    pass


def check_read_only(sql):
    """Raise BackendError unless sql is a single SELECT/WITH statement with no writing words outside string literals."""
    body = re.sub(r"'(?:[^']|'')*'", "''", sql)
    statements = [s for s in body.split(";") if s.strip()]
    if len(statements) != 1 or not _READ.match(statements[0]):
        raise BackendError("a backend plan must be one SELECT statement")
    hit = _WRITE.search(re.sub(r"\bjson_build_object\b|\bjson_agg\b|\bcurrent_setting\b|\bcoalesce\b", "", body))
    if hit:
        raise BackendError("a backend plan must only read; found %r" % hit.group(1))


def plan(root, state_dir, provider, now):
    mod = PROVIDERS.get(provider)
    if mod is None:
        raise BackendError("unknown provider %r; supported: %s" % (provider, ", ".join(sorted(PROVIDERS))))
    if not mod.detect(root):
        raise BackendError("no %s project found in this repository (for Supabase, a supabase/ folder with a config "
                           "file or migrations)" % mod.NAME)
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    base = os.path.join(state_dir, "evidence", "backend")
    out = os.path.join(base, stamp)
    if os.path.exists(out):
        raise BackendError("a backend check directory for this second already exists: %s" % out)
    os.makedirs(out)
    marker = os.path.join(base, ".gitignore")
    if not os.path.exists(marker):
        write_text(marker, "# Backend check answers describe your hosted project; do not commit them.\n*\n")
    for name, text in mod.plan_files().items():
        if name.endswith(".sql"):
            check_read_only(text)
        write_text(os.path.join(out, name), text)
    doc = {"schema_version": "1.0", "provider": provider, "planned_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
           "reads": mod.reads(), "command": mod.command(root, out)}
    dump_json(os.path.join(out, "plan.json"), doc)
    return dict(doc, dir=out)


def analyze(root, check_dir):
    try:
        p = load_json(os.path.join(check_dir, "plan.json"))
    except InputError as exc:
        raise BackendError("not a backend check directory: %s" % exc)
    mod = PROVIDERS.get(p.get("provider"))
    if mod is None:
        raise BackendError("unknown provider in plan.json")
    items = []

    def item(cid, domain, state, title, detail, repo, live, control=None):
        assert state in STATES
        items.append({"id": cid, "domain": domain, "state": state, "title": title, "detail": detail,
                      "repo_evidence": [r for r in repo if r], **({"live_evidence": live} if live else {}),
                      **({"control": control} if control else {})})

    info = mod.analyze(root, check_dir, item)
    counts = {s: sum(1 for i in items if i["state"] == s) for s in STATES}
    doc = {"schema_version": "1.0", "kind": "flight-check-backend-check", "provider": p["provider"],
           "checked_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "repo": info, "items": items, "counts": counts, "scope": SCOPE}
    dump_json(os.path.join(check_dir, "backend-check.json"), doc)
    write_text(os.path.join(check_dir, "backend-check.md"), render_markdown(doc, mod.NAME))
    return doc


def render_markdown(doc, name):
    mark = {"FAILED": "Needs attention", "REVIEW": "Worth a look", "PASSED": "Matches", "NOT_CHECKED": "Not checked"}
    out = ["# Flight Check backend check: %s" % name, "",
           "_Checked %s; compared with the repository's migrations and config._" % doc["checked_at"][:16].replace("T", " "),
           "", "| Result | Check | Details | Repo |", "|---|---|---|---|"]
    order = {s: i for i, s in enumerate(STATES)}
    for i in sorted(doc["items"], key=lambda i: order[i["state"]]):
        where = ", ".join("%s:%s" % (r["path"], r["line"]) for r in i["repo_evidence"]) or "-"
        out.append("| %s | %s | %s | %s |" % (mark[i["state"]], md(i["title"]), md(i["detail"]), md(where)))
    out += ["", "_%s_" % doc["scope"], ""]
    return "\n".join(out)
