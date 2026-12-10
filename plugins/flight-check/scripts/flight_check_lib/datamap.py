"""Data map: what personal data the project handles, where it is kept, and who receives it, from the latest audit.

The rows come from the data protection and privacy agent, and each one stands on evidence that finalize matched against
the files. It is a factual inventory to help write or check a privacy notice or brief counsel; it draws no legal
conclusion and is not legal advice.
"""

import os
import re

from .jsonio import InputError, load_json
from .render_md import md

_RUN = re.compile(r"[0-9]{8}T[0-9]{6}Z(-[a-z0-9]{1,12})?")
CATEGORY = {
    "identifiers": "Identifiers", "contact": "Contact details", "location": "Location", "device-network": "Device and network",
    "user-content": "Content users create", "payment": "Payment", "health-biometric": "Health or biometric",
    "children-age": "Children or age", "authentication": "Login and credentials", "usage-analytics": "Usage and analytics",
    "other": "Other",
}
SCOPE = ("Built from what Flight Check's automated checks found in the code, with evidence for every row. It may be "
         "incomplete: data handled outside the code (by vendors, staff, or manual processes) is not shown. It is a "
         "factual inventory, not legal advice or a statement that any law is met.")


def latest(state_dir):
    """(run_id, finalized_at, rows) from the newest finalized, non-quick run that recorded a data map, else (None, None, [])."""
    base = os.path.join(state_dir, "runs")
    names = sorted((n for n in os.listdir(base) if _RUN.fullmatch(n) and not n.endswith("-quick")), reverse=True) \
        if os.path.isdir(base) else []
    for name in names:
        path = os.path.join(base, name, "audit.final.json")
        if not os.path.isfile(path):
            continue
        try:
            final = load_json(path)
        except InputError:
            continue
        rows = final.get("data_map") if isinstance(final, dict) else None
        if rows:
            return name, final.get("finalized_at"), rows
    return None, None, []


def build(state_dir, changed_files):
    run_id, at, rows = latest(state_dir)
    order = list(CATEGORY)
    out = []
    for r in sorted(rows, key=lambda r: (order.index(r["category"]) if r["category"] in order else 99, r["data"].lower())):
        out.append({"category": r["category"], "category_label": CATEGORY.get(r["category"], r["category"]),
                    "data": r["data"], "purpose": r.get("purpose"), "stored_in": r.get("stored_in") or [],
                    "shared_with": r.get("shared_with") or [],
                    "evidence": ["%s:%s" % (e["path"], e.get("start_line", "")) if e.get("start_line") else e["path"]
                                 for e in r.get("evidence") or [] if e.get("path")]})
    if not run_id:
        note = "No audit has recorded a data map yet. Run /flight-check:audit; the data protection and privacy check builds it."
    elif changed_files:
        note = "From audit run %s. %d file(s) changed since the last audit, so it may be out of date." % (run_id, changed_files)
    else:
        note = "From audit run %s." % run_id
    return {"run_id": run_id, "recorded_at": at, "rows": out,
            "recipients": sorted({s for r in out for s in r["shared_with"]}, key=str.lower), "note": note, "scope": SCOPE}


def _cell(items):
    return ", ".join(items) if items else "none found"


def render_markdown(doc):
    d = doc["data"]
    out = ["# Flight Check data map: %s" % md(doc["project"]["name"]), "",
           "_Generated %s. %s_" % (doc["generated_at"][:10], md(d["note"])), ""]
    if d["rows"]:
        out += ["| Kind | Data | Purpose | Stored in | Shared with | Evidence |", "|---|---|---|---|---|---|"]
        out += ["| %s |" % " | ".join(md(x) for x in (r["category_label"], r["data"], r["purpose"] or "not evident in the code",
                                                       _cell(r["stored_in"]), _cell(r["shared_with"]), ", ".join(r["evidence"][:3])))
                for r in d["rows"]]
        out += ["", "**Outside services that receive personal data:** %s" % (md(", ".join(d["recipients"])) or "none found")]
    else:
        out.append("No personal data recorded.")
    out += ["", "_%s_" % md(d["scope"]), ""]
    return "\n".join(out)


def render_pdf(doc, page_size="letter"):
    import datetime
    from . import pdf
    d, proj = doc["data"], doc["project"]
    created = datetime.datetime.strptime(doc["generated_at"][:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=datetime.timezone.utc)
    p = pdf.Document("Data map", page_size=page_size, header="Flight Check — Data map — %s" % proj["name"],
                     footer="Factual inventory from automated checks. Not legal advice.", creation=created)
    p.heading("Data map", level=0)
    p.key_values([("Project", proj["name"]), ("Generated", doc["generated_at"][:10]), ("Source", d["note"])])
    if d["rows"]:
        p.table(["Kind", "Data", "Purpose", "Stored in", "Shared with"],
                [[r["category_label"], r["data"], r["purpose"] or "not evident in the code", _cell(r["stored_in"]),
                  _cell(r["shared_with"])] for r in d["rows"]], [0.14, 0.22, 0.22, 0.21, 0.21])
        p.paragraph("Outside services that receive personal data: %s" % (", ".join(d["recipients"]) or "none found"))
        p.heading("Evidence", level=2)
        p.bullets(["%s: %s" % (r["data"], ", ".join(r["evidence"][:3])) for r in d["rows"]], size=8.5)
    else:
        p.paragraph("No personal data recorded.")
    p.paragraph(d["scope"], size=8.5, gray=0.35)
    return p.to_bytes()
