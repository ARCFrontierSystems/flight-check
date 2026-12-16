#!/usr/bin/env python3
"""Watch the app store rule pages that Flight Check's store checks rest on (development only; never shipped).

Run weekly by .github/workflows/store-watch.yml. It fetches each page, extracts a small signal (Apple's "Last Updated"
date, Google's current target API sentence, or a hash of a Google policy article's text), and compares it with
tools/store-watch-state.json. When a signal changed, it prints a Markdown report and exits 1 so the workflow opens an
issue; a maintainer then reviews the change, updates plugins/flight-check/references/store-guidelines.json (including
reviewed_on), and runs this tool with --update.

    python3 tools/store_watch.py            # check; exit 0 = no change, 1 = changed, 2 = fetch or parse problem
    python3 tools/store_watch.py --update   # record the current signals as reviewed
"""

import argparse
import hashlib
import json
import os
import re
import sys
import urllib.request

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
STATE = os.path.join(REPO, "tools", "store-watch-state.json")
MONTH_DATE = r"[A-Z][a-z]+ \d{1,2},? \d{4}"

PAGES = [
    {"id": "apple-review-guidelines", "url": "https://developer.apple.com/app-store/review/guidelines/", "kind": "apple-date"},
    {"id": "play-target-api", "url": "https://developer.android.com/google/play/requirements/target-sdk", "kind": "play-target"},
    {"id": "play-account-deletion", "url": "https://support.google.com/googleplay/android-developer/answer/13327111?hl=en", "kind": "article"},
    {"id": "play-user-data", "url": "https://support.google.com/googleplay/android-developer/answer/10144311?hl=en", "kind": "article"},
    {"id": "play-payments", "url": "https://support.google.com/googleplay/android-developer/answer/9858738?hl=en", "kind": "article"},
    {"id": "play-ugc", "url": "https://support.google.com/googleplay/android-developer/answer/9876937?hl=en", "kind": "article"},
    {"id": "chrome-web-store-policies", "url": "https://developer.chrome.com/docs/webstore/program-policies/policies", "kind": "cws-date"},
    {"id": "microsoft-store-policies", "url": "https://learn.microsoft.com/en-us/windows/apps/publish/store-policies", "kind": "mss-version"},
    {"id": "steam-ai-content", "url": "https://partner.steamgames.com/doc/gettingstarted/contentsurvey", "kind": "section",
     "marker": "Pre-Generated:"},
    {"id": "steam-microtransactions", "url": "https://partner.steamgames.com/doc/features/microtransactions", "kind": "section",
     "marker": "In-Game Purchase Requirements"},
]


def text_of(html):
    html = re.sub(r"<(script|style)\b.*?</\1>", " ", html, flags=re.S | re.I)
    return " ".join(re.sub(r"<[^>]+>", " ", html).split())


def signal(kind, html, marker=None):
    """The value to compare for one page, or None when the page no longer has the expected shape."""
    if kind == "apple-date":
        m = re.search(r"Last Updated:\s*(%s)" % MONTH_DATE, text_of(html))
        return m.group(1) if m else None
    if kind == "play-target":
        m = re.search(r"Starting (%s): New apps and app updates must target Android \d+ \(API level (\d+)\)" % MONTH_DATE,
                      text_of(html))
        return "%s: API level %s" % (m.group(1), m.group(2)) if m else None
    if kind == "cws-date":
        m = re.search(r"Last updated (\d{4}-\d{2}-\d{2}) UTC", text_of(html))
        return m.group(1) if m else None
    if kind == "mss-version":
        m = re.search(r"Document version:\s*([\d.]+)", text_of(html))
        return "version " + m.group(1) if m else None
    if kind == "section":
        text = text_of(html)
        i = text.find(marker or "\0")
        return ("sha256:" + hashlib.sha256(text[i:i + 1500].encode("utf-8")).hexdigest()) if i >= 0 else None
    if kind == "article":
        m = re.search(r'<div class="cc"[^>]*>(.*?)</article>', html, re.S)
        return ("sha256:" + hashlib.sha256(text_of(m.group(1)).encode("utf-8")).hexdigest()) if m else None
    raise ValueError(kind)


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "flight-check-store-watch", "Accept-Language": "en"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read().decode("utf-8", "replace")


def load_state():
    if not os.path.exists(STATE):
        return {"signals": {}}
    with open(STATE, encoding="utf-8") as fh:
        return json.load(fh)


def compare(state, current):
    """Return (changed, problems): lists of (page, old, new) and (page, reason)."""
    changed, problems = [], []
    for page in PAGES:
        new = current.get(page["id"])
        if isinstance(new, Exception) or new is None:
            problems.append((page, "could not fetch the page" if isinstance(new, Exception)
                             else "the page no longer has the expected shape; check it by hand and update the watcher"))
            continue
        old = state["signals"].get(page["id"])
        if old != new:
            changed.append((page, old, new))
    return changed, problems


def report(changed, problems):
    out = ["Flight Check's store rules may need review. Compare the pages below with "
           "`plugins/flight-check/references/store-guidelines.json` and the store controls in "
           "`plugins/flight-check/references/required-controls.json`; update them and `reviewed_on`, then run "
           "`python3 tools/store_watch.py --update` and commit the new state.", ""]
    for page, old, new in changed:
        out.append("- **Changed:** [%s](%s): `%s` → `%s`" % (page["id"], page["url"], old or "(none)", new))
    for page, reason in problems:
        out.append("- **Check by hand:** [%s](%s): %s" % (page["id"], page["url"], reason))
    return "\n".join(out) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--update", action="store_true", help="record the current signals as reviewed")
    args = ap.parse_args(argv)
    current = {}
    for page in PAGES:
        try:
            current[page["id"]] = signal(page["kind"], fetch(page["url"]), page.get("marker"))
        except Exception as exc:  # report every page, not only the first failure
            current[page["id"]] = exc
    state = load_state()
    changed, problems = compare(state, current)
    if args.update:
        if problems:
            sys.stdout.write(report([], problems))
            return 2
        with open(STATE, "w", encoding="utf-8") as fh:
            json.dump({"signals": {p["id"]: current[p["id"]] for p in PAGES}}, fh, indent=2, sort_keys=True)
            fh.write("\n")
        print("recorded %d signals" % len(PAGES))
        return 0
    if not changed and not problems:
        print("no change")
        return 0
    sys.stdout.write(report(changed, problems))
    return 1 if changed else 2


if __name__ == "__main__":
    sys.exit(main())
