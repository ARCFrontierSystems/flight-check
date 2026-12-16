"""Dependency license inventory, read offline from lockfiles and installed package metadata.

It lists each dependency's declared license and groups licenses that usually need a closer look before shipping
(copyleft, network copyleft, source-available or non-commercial, unknown). It states what packages declare; it does
not decide whether a license fits the project. That is a question for the owner or counsel.
"""

import glob
import json
import os
import re

from .jsonio import dump_json, write_text
from .render_md import md

CATEGORIES = ("permissive", "weak-copyleft", "strong-copyleft", "network-copyleft", "restricted", "unknown")
REVIEW = ("strong-copyleft", "network-copyleft", "restricted", "unknown")
LABEL = {"permissive": "Permissive", "weak-copyleft": "Weak copyleft (file or library level)",
         "strong-copyleft": "Strong copyleft", "network-copyleft": "Network copyleft (applies to services too)",
         "restricted": "Source-available or non-commercial", "unknown": "Unknown or not declared"}
WHY = {"strong-copyleft": "If you distribute software that includes it, its terms may require releasing your source "
                          "under the same license.",
       "network-copyleft": "Its terms can apply even when users only use your software over a network, such as a "
                           "website or API.",
       "restricted": "Its terms may limit commercial use or offering it as a service.",
       "unknown": "No license is declared in the package metadata, so its terms are unknown."}
SCOPE = ("Lists the licenses packages declare in their metadata. It is not legal advice and does not decide whether a "
         "license fits your project; counsel should determine that for anything listed for review.")
MAX_PACKAGES = 5000
_RANK = {c: i for i, c in enumerate(CATEGORIES)}


def classify_one(lic):
    s = (lic or "").strip().upper()
    if not s or s in ("UNLICENSED", "UNKNOWN", "NONE", "PROPRIETARY") or s.startswith("SEE LICENSE"):
        return "unknown"
    if re.search(r"AGPL|AFFERO", s):
        return "network-copyleft"
    if re.search(r"SSPL|BUSL|BUSINESS SOURCE|ELASTIC|COMMONS CLAUSE|POLYFORM|CC-BY-NC|NON-?COMMERCIAL", s):
        return "restricted"
    if re.search(r"LGPL|LESSER GENERAL|\bMPL|MOZILLA|\bEPL|ECLIPSE|CDDL|EUPL|\bOSL", s):
        return "weak-copyleft"
    if re.search(r"\bGPL|GENERAL PUBLIC", s):
        return "strong-copyleft"
    if re.search(r"MIT|BSD|APACHE|ISC|UNLICENSE|ZLIB|CC0|PSF|PYTHON|0BSD|BLUEOAK|WTFPL|ARTISTIC|BOOST|BSL-1|X11|"
                 r"PUBLIC DOMAIN|CC-BY-[0-9]|HPND|UPL|NCSA|POSTGRESQL", s):
        return "permissive"
    return "unknown"


def classify(expr):
    """An SPDX-style expression: for OR the package may be used under the most permissive choice, for AND all apply."""
    s = (expr or "").strip().strip("()")
    if re.search(r"\s+OR\s+", s, re.I):
        return min((classify(p) for p in re.split(r"\s+OR\s+", s, flags=re.I)), key=_RANK.get)
    if re.search(r"\s+AND\s+", s, re.I):
        return max((classify(p) for p in re.split(r"\s+AND\s+", s, flags=re.I)), key=_RANK.get)
    return classify_one(s)


def _json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _license_field(v):
    if isinstance(v, dict):
        return v.get("type") or ""
    if isinstance(v, list):
        return " OR ".join(_license_field(x) for x in v)
    return v if isinstance(v, str) else ""


def _npm(root, out, sources):
    lock = _json(os.path.join(root, "package-lock.json"))
    if isinstance(lock, dict) and isinstance(lock.get("packages"), dict):
        sources.append("package-lock.json")
        for key, p in lock["packages"].items():
            if not key or not isinstance(p, dict) or "node_modules/" not in key:
                continue
            name = key.rsplit("node_modules/", 1)[1]
            lic = _license_field(p.get("license"))
            if not lic:
                meta = _json(os.path.join(root, key, "package.json"))
                lic = _license_field((meta or {}).get("license") or (meta or {}).get("licenses"))
            out.append({"ecosystem": "npm", "name": name, "version": p.get("version", ""), "license": lic,
                        "dev": bool(p.get("dev")), "source": "package-lock.json"})
        return
    nm = os.path.join(root, "node_modules")
    if os.path.isdir(nm):
        sources.append("node_modules")
        for pj in sorted(glob.glob(os.path.join(nm, "*", "package.json")) + glob.glob(os.path.join(nm, "@*", "*", "package.json"))):
            meta = _json(pj) or {}
            out.append({"ecosystem": "npm", "name": meta.get("name") or os.path.basename(os.path.dirname(pj)),
                        "version": meta.get("version", ""), "license": _license_field(meta.get("license") or meta.get("licenses")),
                        "dev": False, "source": os.path.relpath(pj, root)})


def _composer(root, out, sources):
    lock = _json(os.path.join(root, "composer.lock"))
    if not isinstance(lock, dict):
        return
    sources.append("composer.lock")
    for key, dev in (("packages", False), ("packages-dev", True)):
        for p in lock.get(key) or []:
            if isinstance(p, dict):
                out.append({"ecosystem": "composer", "name": p.get("name", ""), "version": p.get("version", ""),
                            "license": _license_field(p.get("license")), "dev": dev, "source": "composer.lock"})


def _python(root, out, sources):
    for venv in (".venv", "venv", "env"):
        found = glob.glob(os.path.join(root, venv, "lib", "python*", "site-packages", "*.dist-info", "METADATA")) + \
            glob.glob(os.path.join(root, venv, "Lib", "site-packages", "*.dist-info", "METADATA"))
        if not found:
            continue
        sources.append(venv)
        for path in sorted(found):
            try:
                with open(path, encoding="utf-8", errors="replace") as fh:
                    head = fh.read(20000).split("\n\n", 1)[0]
            except OSError:
                continue
            fields = {}
            classifiers = []
            for line in head.splitlines():
                k, _, v = line.partition(": ")
                if k == "Classifier" and v.startswith("License ::"):
                    classifiers.append(v.split("::")[-1].strip())
                elif k in ("Name", "Version", "License-Expression", "License") and k not in fields:
                    fields[k] = v.strip()
            lic = fields.get("License-Expression") or (" OR ".join(classifiers) if classifiers else "") or \
                (fields.get("License", "") if len(fields.get("License", "")) < 80 else "")
            out.append({"ecosystem": "python", "name": fields.get("Name", ""), "version": fields.get("Version", ""),
                        "license": lic, "dev": False, "source": os.path.relpath(path, root)})
        return


def detect_text(text):
    """A license name from the text of a LICENSE file, or "" when it is not one Flight Check recognizes."""
    t = " ".join((text or "")[:6000].split())
    if "GNU AFFERO GENERAL PUBLIC LICENSE" in t.upper():
        return "AGPL"
    if "GNU LESSER GENERAL PUBLIC LICENSE" in t.upper():
        return "LGPL"
    if "GNU GENERAL PUBLIC LICENSE" in t.upper():
        return "GPL"
    if "Mozilla Public License" in t:
        return "MPL-2.0"
    if "Apache License" in t:
        return "Apache-2.0"
    if "Permission is hereby granted, free of charge" in t:
        return "MIT"
    if "Redistribution and use in source and binary forms" in t:
        return "BSD"
    if "Permission to use, copy, modify, and/or distribute this software for any purpose" in t:
        return "ISC"
    if "This is free and unencumbered software released into the public domain" in t:
        return "Unlicense"
    return ""


def _license_file(folder):
    for pattern in ("LICENSE*", "LICENCE*", "COPYING*", "license*"):
        for path in sorted(glob.glob(os.path.join(folder, pattern))):
            if os.path.isfile(path):
                try:
                    with open(path, encoding="utf-8", errors="replace") as fh:
                        return detect_text(fh.read(6000))
                except OSError:
                    return ""
    return ""


def _swift(root, out, sources):
    resolved = _json(os.path.join(root, "Package.resolved"))
    if not isinstance(resolved, dict):
        return
    pins = resolved.get("pins") or (resolved.get("object") or {}).get("pins") or []
    sources.append("Package.resolved")
    for p in pins:
        if not isinstance(p, dict):
            continue
        name = p.get("identity") or p.get("package") or ""
        folder = os.path.join(root, ".build", "checkouts", name)
        if not os.path.isdir(folder):
            loc = p.get("location") or p.get("repositoryURL") or ""
            folder = os.path.join(root, ".build", "checkouts", loc.rstrip("/").rsplit("/", 1)[-1].replace(".git", ""))
        out.append({"ecosystem": "swift", "name": name, "version": (p.get("state") or {}).get("version") or "",
                    "license": _license_file(folder) if os.path.isdir(folder) else "", "dev": False,
                    "source": "Package.resolved" + ("" if os.path.isdir(folder) else " (package not downloaded in .build)")})


def _dart(root, out, sources):
    try:
        with open(os.path.join(root, "pubspec.lock"), encoding="utf-8") as fh:
            text = fh.read(2000000)
    except OSError:
        return
    sources.append("pubspec.lock")
    cache = os.environ.get("PUB_CACHE") or os.path.join(os.path.expanduser("~"), ".pub-cache")
    for m in re.finditer(r"(?m)^  ([A-Za-z0-9_]+):\n((?:    .*\n?)+)", text.split("\nsdks:", 1)[0]):
        name, body = m.group(1), m.group(2)
        version = (re.search(r'version: "?([^"\n]+)"?', body) or [None, ""])[1]
        hosted = re.search(r"source: hosted", body)
        folder = ""
        for host in ("pub.dev", "pub.dartlang.org"):
            cand = os.path.join(cache, "hosted", host, "%s-%s" % (name, version))
            if hosted and os.path.isdir(cand):
                folder = cand
                break
        out.append({"ecosystem": "dart", "name": name, "version": version,
                    "license": _license_file(folder) if folder else "", "dev": "direct dev" in body,
                    "source": "pubspec.lock" + ("" if folder else " (package not in the local pub cache)")})


def scan(root):
    out, sources = [], []
    for fn in (_npm, _composer, _python, _swift, _dart):
        fn(root, out, sources)
    seen, packages = set(), []
    for p in out:
        key = (p["ecosystem"], p["name"], p["version"])
        if p["name"] and key not in seen:
            seen.add(key)
            packages.append(dict(p, category=classify(p["license"])))
    packages.sort(key=lambda p: (p["ecosystem"], p["name"].lower()))
    not_covered = [m for m, eco in (("Cargo.lock", "Rust"), ("go.mod", "Go"), ("Gemfile.lock", "Ruby"),
                                    ("pom.xml", "Java"))
                   if os.path.exists(os.path.join(root, m))]
    shipped = [p for p in packages if not p["dev"]]
    review = [p for p in shipped if p["category"] in REVIEW]
    return {"schema_version": "1.0", "kind": "flight-check-license-inventory", "sources": sources,
            "not_covered": not_covered,
            "counts": {c: sum(1 for p in shipped if p["category"] == c) for c in CATEGORIES},
            "dev_only": sum(1 for p in packages if p["dev"]),
            "review": review[:500], "packages": packages[:MAX_PACKAGES], "truncated": len(packages) > MAX_PACKAGES,
            "scope": SCOPE}


def write(state_dir, doc):
    folder = os.path.join(state_dir, "evidence")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "licenses.json")
    dump_json(path, doc)
    write_text(os.path.join(folder, "licenses.md"), render_markdown(doc))
    return path


def render_markdown(doc):
    c = doc["counts"]
    out = ["# Flight Check dependency licenses", "",
           "_Read from %s; %d shipped package(s), %d development-only package(s) not counted._" % (
               ", ".join(doc["sources"]) or "no supported lockfile or installed packages", sum(c.values()), doc["dev_only"]),
           "", "| Kind of license | Packages |", "|---|---|"]
    out += ["| %s | %d |" % (LABEL[k], c[k]) for k in CATEGORIES]
    out += ["", "## Worth a closer look (%d)" % len(doc["review"]), ""]
    out += ["- **%s** %s: %s. %s" % (md(p["name"]), md(p["version"]), md(p["license"] or "no license declared"),
                                     WHY[p["category"]]) for p in doc["review"]] or ["- None."]
    if doc["not_covered"]:
        out += ["", "Not covered (no license data in these files): %s." % ", ".join(doc["not_covered"])]
    out += ["", "_%s_" % doc["scope"], ""]
    return "\n".join(out)
