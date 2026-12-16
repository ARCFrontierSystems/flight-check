"""Release notes and the pull request comment, built only from Flight Check's records.

release-notes: what changed in Flight Check's records since the last release (the last READY decision before the
latest one, or a date the user gives): fixed issues, new open issues, risks accepted, owner confirmations, and the
current decision. pr-comment: one short comment for a pull request: the decision and the issues first seen in the
latest audit.
"""

from . import catalog, constants, live, plain
from .render_md import md

_READY = (constants.GATE_READY, constants.GATE_READY_ACCEPTED)
SCOPE = "Built from Flight Check's records; not a certification or legal advice."


def _entries(st):
    return sorted(((st.ledger or {}).get("entries") or {}).values(), key=lambda e: e["id"])


def _since(stamps, since):
    """(since_iso or None, label)."""
    if since:
        return since if "T" in since else since + "T00:00:00Z", "since %s" % since[:10]
    for s in reversed(stamps[:-1]):
        if s["decision"] in _READY:
            return s["at"], "since the last ready decision (%s, run %s)" % (s["at"][:10], s["run_id"])
    return None, "since Flight Check's first audit"


def _first(entry, statuses):
    return min((ev["at"] for ev in entry.get("history") or [] if ev.get("status") in statuses and ev.get("at")), default=None)


def _last(entry, statuses):
    return max((ev["at"] for ev in entry.get("history") or [] if ev.get("status") in statuses and ev.get("at")), default=None)


def _row(e):
    return {"id": e["id"], "title": e["title"], "severity": e["severity"],
            "level": plain.SEVERITY.get(e["severity"], e["severity"]), "area": catalog.domain_title(e["domain"])}


def build(st, since=None):
    stamps = st.project.get("readiness") or []
    since_iso, label = _since(stamps, since)
    after = (lambda at: bool(at) and at > since_iso) if since_iso else (lambda at: bool(at))
    entries = _entries(st)
    fixed = [_row(e) for e in entries if e["status"] in constants.RESOLVED_STATUSES
             and after(_last(e, constants.RESOLVED_STATUSES))]
    new_open = [_row(e) for e in entries if e["status"] in constants.OPEN_STATUSES
                and after(min((ev["at"] for ev in e.get("history") or [] if ev.get("at")), default=None))]
    accepted = [_row(e) for e in entries if e["status"] == "ACCEPTED_RISK" and after(_last(e, ("ACCEPTED_RISK",)))]
    confirmed = [{"control": cid, "by": c.get("by"), "date": c.get("date")}
                 for cid, c in sorted(((st.ledger or {}).get("control_confirmations") or {}).items())
                 if after(c.get("recorded_at"))]
    latest = stamps[-1] if stamps else None
    return {"since": label, "since_at": since_iso,
            "decision": {"name": latest["decision"] if latest else None,
                         "plain": plain.decision(latest["decision"]) if latest else "Not checked yet.",
                         "at": latest["at"] if latest else None, "run_id": latest["run_id"] if latest else None},
            "fixed": fixed, "new_open": new_open, "accepted": accepted, "owner_confirmed": confirmed,
            "still_open": sum(1 for e in entries if e["status"] in constants.OPEN_STATUSES), "scope": SCOPE}


def render_release_notes(doc):
    d = doc["data"]
    out = ["# Flight Check release notes: %s" % md(doc["project"]["name"]), "",
           "_Changes in Flight Check's records %s._" % md(d["since"]), "",
           "**Release decision:** %s%s" % (md(d["decision"]["plain"]),
                                           " (%s, %s)" % (d["decision"]["name"], d["decision"]["at"][:10]) if d["decision"]["at"] else ""),
           ""]
    def section(title, rows, fmt, empty):
        out.extend(["## %s" % title, ""] + ([fmt(r) for r in rows] or [empty]) + [""])
    section("Fixed and confirmed (%d)" % len(d["fixed"]), d["fixed"],
            lambda r: "- %s (%s, %s)" % (md(r["title"]), r["area"], r["id"]), "- None.")
    section("New issues still open (%d)" % len(d["new_open"]), d["new_open"],
            lambda r: "- %s (%s, %s, %s)" % (md(r["title"]), r["level"], r["area"], r["id"]), "- None.")
    section("Risks accepted (%d)" % len(d["accepted"]), d["accepted"],
            lambda r: "- %s (%s, %s)" % (md(r["title"]), r["area"], r["id"]), "- None.")
    if d["owner_confirmed"]:
        section("Confirmed by the project owner (%d)" % len(d["owner_confirmed"]), d["owner_confirmed"],
                lambda r: "- %s, by %s on %s" % (r["control"], md(r["by"] or "the owner"), r["date"]), "")
    out += ["Open issues in total: %d." % d["still_open"], "", "_%s_" % d["scope"], ""]
    return "\n".join(out)


def build_pr_comment(st):
    stamps = st.project.get("readiness") or []
    latest = stamps[-1] if stamps else None
    entries = _entries(st)
    run = latest["run_id"] if latest else None
    new = [_row(e) for e in entries if run and e.get("first_seen_run") == run and e["status"] in constants.OPEN_STATUSES]
    sev = {s: i for i, s in enumerate(constants.SEVERITIES)}
    new.sort(key=lambda r: (sev.get(r["severity"], 9), r["id"]))
    open_f = [e for e in entries if e["status"] in constants.OPEN_STATUSES]
    return {"decision": {"name": latest["decision"] if latest else None,
                         "plain": plain.decision(latest["decision"]) if latest else "Not checked yet.",
                         "run_id": run},
            "new_in_this_check": new[:10], "new_total": len(new),
            "open_by_severity": {s: sum(1 for e in open_f if e["severity"] == s) for s in constants.SEVERITIES},
            "live": live.latest(st.state_dir), "scope": SCOPE}


MARKER = "<!-- flight-check-pr-comment -->"


def render_pr_comment(doc):
    d = doc["data"]
    counts = ", ".join("%d %s" % (n, plain.SEVERITY.get(s, s).lower()) for s, n in d["open_by_severity"].items() if n)
    out = [MARKER, "### Flight Check", "",
           "**%s**%s" % (md(d["decision"]["plain"]), " (%s)" % d["decision"]["name"] if d["decision"]["name"] else ""), ""]
    if d["new_total"]:
        out.append("New in this check (%d):" % d["new_total"])
        out += ["- %s (%s, %s, %s)" % (md(r["title"]), r["level"], r["area"], r["id"]) for r in d["new_in_this_check"]]
        if d["new_total"] > len(d["new_in_this_check"]):
            out.append("- and %d more" % (d["new_total"] - len(d["new_in_this_check"])))
    else:
        out.append("No new issues in this check.")
    out += ["", "Open in total: %s." % (counts or "none")]
    if live.summary_line(d.get("live")):
        out.append("%s." % md(live.summary_line(d["live"])))
    out += ["", "_%s_" % d["scope"], ""]
    return "\n".join(out)
