"""Readiness summary: a one-page view of the records for people who are not developers (a manager, client, or investor).

It shows the latest ship decision in plain words, open issues by area, what was fixed, and what is still waiting. It only
reads Flight Check's records; it adds no judgement of its own and is not a certification or legal advice.
"""

import datetime

from . import catalog, constants, launch, legal, live, plain
from .render_md import md

MAX_TOP = 5
MAX_FIXED = 5
_SEV = {s: i for i, s in enumerate(constants.SEVERITIES)}
_COUNTED = ("CRITICAL", "HIGH", "MEDIUM", "LOW")
SCOPE = ("This summary is built from Flight Check's records of automated checks. It is not a security certification, "
         "a compliance assessment, or legal advice, and it does not replace review by qualified people.")


def build(st, readiness, applicable):
    """readiness: the status view's readiness block; applicable: domain ids that apply to the project."""
    entries = sorted((st.ledger or {}).get("entries", {}).values(), key=lambda e: e["id"])
    open_f = [e for e in entries if e["status"] in constants.OPEN_STATUSES]
    areas = []
    for dom in sorted(set(applicable) | {e["domain"] for e in open_f}):
        mine = [e for e in open_f if e["domain"] == dom]
        counts = {s: sum(1 for e in mine if e["severity"] == s) for s in _COUNTED}
        areas.append({"domain": dom, "area": catalog.domain_title(dom), "open": len(mine), "by_severity": counts})
    areas.sort(key=lambda a: (-a["by_severity"]["CRITICAL"], -a["by_severity"]["HIGH"], -a["open"], a["area"]))
    top = sorted((e for e in open_f if e["severity"] in ("CRITICAL", "HIGH")), key=lambda e: (_SEV[e["severity"]], e["id"]))
    fixed = [e for e in entries if e["status"] in constants.RESOLVED_STATUSES]
    fixed.sort(key=lambda e: (e.get("history") or [{}])[-1].get("at", ""), reverse=True)
    regs = st.registers or {}
    latest = readiness["latest"]
    return {
        "decision": {"name": latest["decision"] if latest else None,
                     "plain": plain.decision(latest["decision"]) if latest else "Not checked yet.",
                     "at": latest["at"] if latest else None, "run_id": latest["run_id"] if latest else None,
                     "current": bool(latest) and not readiness["historical"], "note": readiness["note"]},
        "areas": areas,
        "open_total": len(open_f),
        "top": [{"id": e["id"], "severity": e["severity"], "level": plain.SEVERITY.get(e["severity"], e["severity"]),
                 "area": catalog.domain_title(e["domain"]), "title": e["title"]} for e in top[:MAX_TOP]],
        "fixed_total": len(fixed),
        "fixed_recent": [{"id": e["id"], "area": catalog.domain_title(e["domain"]), "title": e["title"]}
                         for e in fixed[:MAX_FIXED]],
        "accepted_risks": sum(1 for e in entries if e["status"] == "ACCEPTED_RISK"),
        "legal_questions": len(legal.open_items(regs)) if regs else 0,
        "launch": _launch_counts(st),
        "live": live.latest(st.state_dir),
        "store_notes": [_store_note(s) for s in catalog.store_rules_status(datetime.date.today())
                        if s["domain"] in applicable],
        "scope": SCOPE,
    }


def _launch_counts(st):
    try:
        d = launch.build(st.state_dir)
    except launch.LaunchError:
        return None
    if not any(d["counts"][s] for s in launch.STATUSES):
        return None  # never answered: not worth a line
    return {"ready": d["counts"]["done"] + d["counts"]["not_needed"], "total": d["total"], "todo": d["counts"]["todo"]}


def _launch_line(d):
    lc = d.get("launch")
    return ("Launch checklist: %d of %d items done or not needed" % (lc["ready"], lc["total"])) if lc else None


def _store_note(s):
    return ("%s checks use the store's rules as Flight Check last compared them on %s%s. They are things to check before "
            "submitting, not a prediction of the store's review." % (
                s["name"], s["reviewed_on"], " (possibly out of date: check the store's current rules)" if s["stale"] else ""))


def _area_status(a):
    if not a["open"]:
        return "No open issues"
    parts = ["%d %s" % (a["by_severity"][s], plain.SEVERITY[s]) for s in _COUNTED if a["by_severity"][s]]
    return ", ".join(parts)


def _when(d):
    return ("%s, run %s" % (d["at"][:10], d["run_id"])) if d["at"] else "no audit recorded"


def render_markdown(doc):
    d, proj = doc["data"], doc["project"]
    dec = d["decision"]
    out = ["# Flight Check release readiness summary: %s" % md(proj["name"]), "",
           "_Generated %s from Flight Check's records._" % doc["generated_at"][:10], "",
           "## Decision", "", "**%s**" % md(dec["plain"]), "",
           "Last checked: %s. %s" % (_when(dec), md(dec["note"])), "",
           "## Open issues by area", "",
           "| Area | Status |", "|---|---|"]
    out += ["| %s | %s |" % (md(a["area"]), _area_status(a)) for a in d["areas"]] or ["| (no areas recorded) | |"]
    out += ["", "## Most important open issues", ""]
    out += ["- %s (%s, %s)" % (md(t["title"]), t["level"], md(t["area"])) for t in d["top"]] or ["- None serious or important."]
    out += ["", "## Progress", "",
            "- Issues fixed and confirmed: %d" % d["fixed_total"]]
    out += ["  - %s (%s)" % (md(f["title"]), md(f["area"])) for f in d["fixed_recent"]]
    out += ["- Risks the team chose to accept: %d" % d["accepted_risks"],
            "- Questions waiting for legal or business review: %d" % d["legal_questions"]]
    if _launch_line(d):
        out.append("- " + _launch_line(d))
    if live.summary_line(d.get("live")):
        out.append("- " + md(live.summary_line(d["live"])))
    out.append("")
    out += ["_%s_" % md(n) for n in d.get("store_notes") or []]
    out += ["", "_%s_" % d["scope"], ""] if d.get("store_notes") else ["_%s_" % d["scope"], ""]
    return "\n".join(out)


def render_pdf(doc, page_size="letter"):
    from . import pdf
    d, proj = doc["data"], doc["project"]
    dec = d["decision"]
    created = datetime.datetime.strptime(doc["generated_at"][:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=datetime.timezone.utc)
    p = pdf.Document("Release readiness summary", page_size=page_size,
                     header="Flight Check — Release readiness summary — %s" % proj["name"],
                     footer="Built from automated checks. Not a certification or legal advice.", creation=created)
    p.heading("Release readiness summary", level=0)
    p.key_values([("Project", proj["name"]), ("Generated", doc["generated_at"][:10]), ("Last checked", _when(dec))])
    p.boxed(dec["plain"] + " " + dec["note"], title="Decision")
    p.heading("Open issues by area", level=2)
    p.table(["Area", "Status"], [[a["area"], _area_status(a)] for a in d["areas"]] or [["(no areas recorded)", ""]], [0.5, 0.5])
    p.heading("Most important open issues", level=2)
    p.bullets(["%s (%s, %s)" % (t["title"], t["level"], t["area"]) for t in d["top"]] or ["None serious or important."])
    p.heading("Progress", level=2)
    p.bullets(["Issues fixed and confirmed: %d" % d["fixed_total"]]
              + ["Fixed: %s (%s)" % (f["title"], f["area"]) for f in d["fixed_recent"]]
              + ["Risks the team chose to accept: %d" % d["accepted_risks"],
                 "Questions waiting for legal or business review: %d" % d["legal_questions"]]
              + ([_launch_line(d)] if _launch_line(d) else [])
              + ([live.summary_line(d["live"])] if live.summary_line(d.get("live")) else []))
    for n in d.get("store_notes") or []:
        p.paragraph(n, size=8.5, gray=0.35)
    p.paragraph(d["scope"], size=8.5, gray=0.35)
    return p.to_bytes()
