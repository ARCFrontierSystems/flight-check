"""Pre-launch checklist: things outside the code that a launch usually needs, answered only by the owner.

Items never change the ship decision; they are a list the owner works through. Answers are kept in
.flight-check/launch.json so the team shares them.
"""

import os

from . import catalog
from .jsonio import InputError, dump_json, load_json
from .render_md import md

STATUSES = ("done", "not_needed", "todo")
LABEL = {"done": "Done", "not_needed": "Not needed", "todo": "To do", None: "Not answered"}
SCOPE = ("The launch checklist records your own answers about things outside the code. Flight Check does not verify "
         "them, and they do not change the release decision.")


class LaunchError(Exception):
    pass


def items():
    return catalog._load("launch_checklist", "references", "launch-checklist.json")["items"]


def _path(state_dir):
    return os.path.join(state_dir, "launch.json")


def load(state_dir):
    path = _path(state_dir)
    if not os.path.exists(path):
        return {}
    try:
        doc = load_json(path)
    except InputError as exc:
        raise LaunchError("cannot read %s: %s" % (path, exc))
    answers = doc.get("answers") if isinstance(doc, dict) else None
    if not isinstance(answers, dict):
        raise LaunchError("%s is not a launch checklist file" % path)
    known = {i["id"] for i in items()}
    return {k: v for k, v in answers.items() if k in known and isinstance(v, dict) and v.get("status") in STATUSES}


def answer(state_dir, item_id, status, note, by, now_iso):
    if item_id not in {i["id"] for i in items()}:
        raise LaunchError("unknown checklist item %r; the items are %s" % (item_id, ", ".join(i["id"] for i in items())))
    if status not in STATUSES:
        raise LaunchError("status must be one of %s" % ", ".join(STATUSES))
    if not os.path.isdir(state_dir):
        raise LaunchError("no Flight Check records here (%s); run an audit first" % state_dir)
    answers = load(state_dir)
    answers[item_id] = {"status": status, "note": (note or "").strip()[:1000], "by": (by or "").strip()[:200],
                        "at": now_iso, "source": "user"}
    dump_json(_path(state_dir), {"schema_version": "1.0", "answers": answers})
    return answers[item_id]


def build(state_dir):
    answers = load(state_dir)
    rows = []
    for i in items():
        a = answers.get(i["id"]) or {}
        rows.append(dict(i, status=a.get("status"), status_label=LABEL[a.get("status")], note=a.get("note", ""),
                         by=a.get("by", ""), at=a.get("at")))
    counts = {s: sum(1 for r in rows if r["status"] == s) for s in STATUSES}
    counts["unanswered"] = sum(1 for r in rows if r["status"] is None)
    return {"items": rows, "counts": counts, "total": len(rows), "scope": SCOPE}


def render_markdown(doc):
    d = doc["data"]
    c = d["counts"]
    out = ["# Flight Check launch checklist: %s" % md(doc["project"]["name"]), "",
           "_%d of %d done or not needed; %d to do; %d not answered._" % (c["done"] + c["not_needed"], d["total"],
                                                                         c["todo"], c["unanswered"]), "",
           "| Item | Status | Note |", "|---|---|---|"]
    for r in d["items"]:
        out.append("| %s | %s | %s |" % (md(r["title"]), r["status_label"], md(r["note"]) or (md(r["question"]) if r["status"] is None else "")))
    out += ["", "_%s_" % d["scope"], ""]
    return "\n".join(out)
