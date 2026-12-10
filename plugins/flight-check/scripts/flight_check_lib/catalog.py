"""Loads Flight Check's bundled catalogs and schema relative to the plugin directory."""

import os

from .jsonio import load_json

PLUGIN_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def _path(*parts):
    return os.path.join(PLUGIN_ROOT, *parts)


_cache = {}


def _load(key, *parts):
    if key not in _cache:
        _cache[key] = load_json(_path(*parts))
    return _cache[key]


def schema():
    return _load("schema", "schemas", "flight-check.schema.json")


def domains():
    return _load("domains", "references", "domains.json")["domains"]


def domain_ids():
    return [d["id"] for d in domains()]


def domain_title(domain_id):
    for d in domains():
        if d["id"] == domain_id:
            return d["title"]
    return domain_id


def controls():
    return _load("controls", "references", "required-controls.json")["controls"]


def control_by_id():
    return {c["id"]: c for c in controls()}


def impact_rules():
    return _load("impact_rules", "references", "impact-rules.json")


def profile_aspects():
    return _load("profile_aspects", "references", "profile-aspects.json")["aspects"]


def store_guidelines():
    return _load("store_guidelines", "references", "store-guidelines.json")


def platform_domains():
    """Store-readiness domains, which apply only when the project builds an app for that store."""
    return [s["domain"] for s in store_guidelines()["stores"]]


def store_rules_status(today):
    """One entry per store: name, domain, reviewed_on, source_updated, age_days, stale. `today` is a date."""
    import datetime
    data = store_guidelines()
    out = []
    for s in data["stores"]:
        age = (today - datetime.date.fromisoformat(s["reviewed_on"])).days
        out.append({"domain": s["domain"], "name": s["name"], "reviewed_on": s["reviewed_on"],
                    "source_updated": s["source_updated"], "age_days": age,
                    "stale": age > data["stale_after_days"],
                    "sources": [x["url"] for x in s["sources"]]})
    return out
