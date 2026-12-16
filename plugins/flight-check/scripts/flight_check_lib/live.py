"""Live check of a deployed site: a fixed, small set of read-only requests, analyzed offline.

Flight Check's scripts never touch the network. `plan` writes the exact requests (one curl command) for Claude to run
with the user's approval; `analyze` reads only the saved responses. Every request is a GET to the one origin the user
named, sends no cookies or credentials, and is listed in advance. Responses to probes for sensitive files are deleted
after analysis, so a leaked secret is never kept on disk by Flight Check.
"""

import datetime
import json
import os
import re
import shlex

from .jsonio import InputError, dump_json, load_json, write_text

USER_AGENT = "flight-check-live-check"
MAX_BODY = 1000000
TIMEOUT = 15
SCOPE = ("A live check looks only at what these few read-only requests returned at the time they ran. It is not a "
         "penetration test, a full scan, a certification, or legal advice; a passed item means only that this "
         "response looked right.")

# (id, path, purpose). The homepage and the plain-HTTP request are added from the user's URL.
PROBES = [
    ("not-found", "/flight-check-missing-page-7f3a", "error page"),
    ("env-file", "/.env", "sensitive file"),
    ("git-head", "/.git/HEAD", "sensitive file"),
    ("phpinfo", "/phpinfo.php", "debug page"),
    ("server-status", "/server-status", "debug page"),
    ("actuator-env", "/actuator/env", "debug page"),
    ("debug", "/debug", "debug page"),
    ("admin", "/admin", "admin page"),
    ("privacy", "/privacy", "policy page"),
    ("privacy-policy", "/privacy-policy", "policy page"),
    ("terms", "/terms", "policy page"),
    ("terms-of-service", "/terms-of-service", "policy page"),
]
SENSITIVE = ("env-file", "git-head", "phpinfo", "server-status", "actuator-env", "debug")


class LiveError(Exception):
    pass


_URL = re.compile(r"^(https?)://([^/?#]*)([^?#]*)(?:[?#].*)?$", re.I)
_HOST = re.compile(r"[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?")


def check_url(url):
    """The origin and homepage URL to check, or LiveError. Parsed here because the scripts never import network modules."""
    m = _URL.match((url or "").strip())
    if not m or not m.group(2):
        raise LiveError("give the full address of the deployed site, starting with https:// (for example "
                        "https://example.com)")
    authority, path = m.group(2), m.group(3) or "/"
    if "@" in authority:
        raise LiveError("the address must not contain a username or password")
    host, _, port = authority.partition(":")
    if not _HOST.fullmatch(host) or (port and not (port.isdigit() and 0 < int(port) < 65536)):
        raise LiveError("the host name or port has characters Flight Check does not accept")
    if re.search(r"[^A-Za-z0-9._~/%-]", path):
        raise LiveError("the address path has characters Flight Check does not accept; give the site's home address")
    netloc = host.lower() + (":" + port if port else "")
    return {"host": host.lower(), "origin": "https://" + netloc, "plain": "http://" + netloc + "/",
            "home": "https://" + netloc + path}


def requests_for(url):
    u = check_url(url)
    reqs = [{"id": "home", "url": u["home"], "purpose": "homepage over HTTPS"},
            {"id": "plain-http", "url": u["plain"], "purpose": "does plain HTTP redirect to HTTPS?"}]
    reqs += [{"id": pid, "url": u["origin"] + path, "purpose": purpose} for pid, path, purpose in PROBES]
    return u, reqs


def plan(state_dir, url, now):
    """Create the check directory and return the requests and the single curl command that makes them."""
    u, reqs = requests_for(url)
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    out = os.path.join(state_dir, "evidence", "live", stamp)
    if os.path.exists(out):
        raise LiveError("a live check directory for this second already exists: %s" % out)
    os.makedirs(out)
    marker = os.path.join(state_dir, "evidence", "live", ".gitignore")
    if not os.path.exists(marker):
        write_text(marker, "# Live check responses can quote the deployed site; do not commit them.\n*\n")
    parts = ["curl", "--silent", "--show-error"]
    for i, r in enumerate(reqs):
        if i:
            parts.append("--next")
        parts += ["--max-time", str(TIMEOUT), "--max-filesize", str(MAX_BODY), "--user-agent", USER_AGENT,
                  "--proto", "=http,https", "--dump-header", os.path.join(out, r["id"] + ".head"),
                  "--output", os.path.join(out, r["id"] + ".body"), r["url"]]
    command = " ".join(shlex.quote(p) for p in parts)
    doc = {"schema_version": "1.0", "url": url, "host": u["host"], "planned_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
           "requests": reqs, "command": command}
    dump_json(os.path.join(out, "plan.json"), doc)
    return dict(doc, dir=out)


def _read(path, limit=MAX_BODY):
    try:
        with open(path, "rb") as fh:
            return fh.read(limit).decode("utf-8", "replace")
    except OSError:
        return None


def parse_head(text):
    """(status, headers) of the last response block in a curl --dump-header file; headers map lowercase names to lists."""
    if not text:
        return None, {}
    blocks = [b for b in re.split(r"\r?\n\r?\n", text) if b.strip().startswith("HTTP/")]
    if not blocks:
        return None, {}
    lines = blocks[-1].splitlines()
    m = re.match(r"HTTP/[\d.]+\s+(\d{3})", lines[0].strip())
    headers = {}
    for line in lines[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            headers.setdefault(k.strip().lower(), []).append(v.strip())
    return (int(m.group(1)) if m else None), headers


def _h(headers, name):
    return (headers.get(name) or [""])[-1]


def _item(items, cid, domain, state, title, detail, request=None):
    items.append({"id": cid, "domain": domain, "state": state, "title": title, "detail": detail,
                  **({"request": request} if request else {})})


_TRACE = re.compile(r"Traceback \(most recent call last\)|at [\w.$]+\([\w]+\.java:\d+\)|Exception in thread|"
                    r"You're seeing this error because you have <code>DEBUG = True|Werkzeug Debugger|"
                    r"Whoops! There was an error|stack trace:|\bat Object\.<anonymous> \(|"
                    r"Microsoft \.NET Framework Version|Server Error in '/' Application", re.I)
_SESSIONISH = re.compile(r"sess|sid|auth|token|jwt|login|remember", re.I)


def analyze(check_dir):
    """Read the saved responses, write live-check.json and live-check.md, and delete sensitive probe bodies."""
    try:
        p = load_json(os.path.join(check_dir, "plan.json"))
    except InputError as exc:
        raise LiveError("not a live check directory: %s" % exc)
    resp = {}
    for r in p["requests"]:
        status, headers = parse_head(_read(os.path.join(check_dir, r["id"] + ".head")))
        resp[r["id"]] = {"url": r["url"], "status": status, "headers": headers,
                         "body": _read(os.path.join(check_dir, r["id"] + ".body")) or ""}
    items = []

    def req(rid):
        x = resp[rid]
        return "GET %s -> %s" % (x["url"], x["status"] if x["status"] is not None else "no response")

    home = resp["home"]
    if home["status"] is None:
        _item(items, "LIVE-REACHABLE", "production-readiness", "NOT_CHECKED", "The site answered over HTTPS",
              "No HTTPS response was saved for the homepage, so nothing else could be checked. Check the address and "
              "that the commands ran.", req("home"))
        return _finish(check_dir, p, items, resp)
    _item(items, "LIVE-REACHABLE", "production-readiness", "PASSED" if home["status"] < 400 else "FAILED",
          "The site answered over HTTPS", "The homepage returned HTTP %s." % home["status"], req("home"))
    plain = resp["plain-http"]
    loc = _h(plain["headers"], "location")
    if plain["status"] in (301, 302, 303, 307, 308) and loc.lower().startswith("https://"):
        _item(items, "LIVE-HTTPS-REDIRECT", "production-readiness", "PASSED", "Plain HTTP redirects to HTTPS",
              "Redirects to %s." % loc[:200], req("plain-http"))
    elif plain["status"] is None:
        _item(items, "LIVE-HTTPS-REDIRECT", "production-readiness", "NOT_CHECKED", "Plain HTTP redirects to HTTPS",
              "No response on plain HTTP (it may be closed, which is fine).", req("plain-http"))
    else:
        _item(items, "LIVE-HTTPS-REDIRECT", "production-readiness", "FAILED", "Plain HTTP redirects to HTTPS",
              "Plain HTTP returned %s without redirecting to HTTPS, so visitors can use the site unencrypted."
              % plain["status"], req("plain-http"))

    hh = home["headers"]
    hsts = _h(hh, "strict-transport-security")
    m = re.search(r"max-age=(\d+)", hsts)
    _item(items, "LIVE-HSTS", "production-readiness", "PASSED" if m and int(m.group(1)) >= 15552000 else "FAILED",
          "Browsers are told to always use HTTPS (HSTS)",
          ("Strict-Transport-Security: %s" % hsts[:200]) if hsts else "No Strict-Transport-Security header.", req("home"))
    csp = _h(hh, "content-security-policy")
    _item(items, "LIVE-CSP", "application-security", "PASSED" if csp else "FAILED",
          "A Content-Security-Policy limits what scripts can run",
          "Present." if csp else "No Content-Security-Policy header; it helps contain cross-site scripting.", req("home"))
    _item(items, "LIVE-NOSNIFF", "application-security",
          "PASSED" if _h(hh, "x-content-type-options").lower() == "nosniff" else "FAILED",
          "Browsers are told not to guess file types (X-Content-Type-Options)",
          "X-Content-Type-Options: %s" % (_h(hh, "x-content-type-options") or "(missing)"), req("home"))
    framed = _h(hh, "x-frame-options") or ("frame-ancestors" in csp.lower() and "frame-ancestors")
    _item(items, "LIVE-FRAMING", "application-security", "PASSED" if framed else "FAILED",
          "Other sites cannot embed the page to trick clicks (clickjacking protection)",
          "Present." if framed else "Neither X-Frame-Options nor a CSP frame-ancestors rule.", req("home"))
    leaks = ["%s: %s" % (n, _h(hh, n)[:80]) for n in ("server", "x-powered-by", "x-aspnet-version")
             if re.search(r"\d", _h(hh, n))]
    _item(items, "LIVE-VERSION-DISCLOSURE", "production-readiness", "FAILED" if leaks else "PASSED",
          "Server software versions are not advertised",
          ("Headers name versions: %s." % "; ".join(leaks)) if leaks else "No version numbers in server headers.",
          req("home"))

    cookies = hh.get("set-cookie") or []
    weak = []
    for c in cookies:
        name = c.split("=", 1)[0].strip()
        low = c.lower()
        missing = [f for f, ok in (("Secure", "; secure" in low or low.endswith("secure")),
                                   ("HttpOnly", "httponly" in low), ("SameSite", "samesite=" in low)) if not ok]
        if missing and _SESSIONISH.search(name):
            weak.append("%s (missing %s)" % (name[:60], ", ".join(missing)))
    if cookies:
        _item(items, "LIVE-COOKIES", "authentication", "FAILED" if weak else "PASSED",
              "Sign-in cookies set by the homepage are protected (Secure, HttpOnly, SameSite)",
              ("Weak: %s." % "; ".join(weak)) if weak else "%d cookie(s) checked." % len(cookies), req("home"))
    else:
        _item(items, "LIVE-COOKIES", "authentication", "NOT_CHECKED",
              "Sign-in cookies are protected (Secure, HttpOnly, SameSite)",
              "The homepage set no cookies; sign-in cookies appear only after signing in, which a live check does not do.",
              req("home"))

    nf = resp["not-found"]
    leaked = _TRACE.search(nf["body"]) or _TRACE.search(home["body"])
    _item(items, "LIVE-ERROR-DISCLOSURE", "application-security",
          "FAILED" if leaked or nf["status"] == 500 else ("PASSED" if nf["status"] else "NOT_CHECKED"),
          "Error pages do not show stack traces or debug details",
          ("An error page shows debug or stack trace details (matched \"%s\")." % leaked.group(0)[:60]) if leaked else
          ("A missing page caused a server error (500) instead of a not-found page." if nf["status"] == 500 else
           "A missing page returned %s without debug details." % nf["status"]), req("not-found"))

    env = resp["env-file"]
    env_keys = len(re.findall(r"(?m)^[A-Z][A-Z0-9_]{2,}\s*=", env["body"])) if env["status"] == 200 else 0
    _item(items, "LIVE-ENV-FILE", "application-security", "FAILED" if env_keys else "PASSED",
          "The environment file (.env) is not downloadable",
          ("/.env is publicly downloadable and holds %d setting line(s); treat every secret in it as leaked and replace "
           "it. Flight Check deleted its copy without reading the values." % env_keys) if env_keys else
          "/.env returned %s with no settings in it." % env["status"], req("env-file"))
    git = resp["git-head"]
    git_open = git["status"] == 200 and git["body"].lstrip().startswith("ref:")
    _item(items, "LIVE-GIT-EXPOSED", "application-security", "FAILED" if git_open else "PASSED",
          "The source code history (.git) is not downloadable",
          "/.git/HEAD is publicly readable, so the full source and history can likely be downloaded." if git_open else
          "/.git/HEAD returned %s." % git["status"], req("git-head"))
    sig = {"phpinfo": r"PHP Version|phpinfo\(\)", "server-status": r"Apache Server Status|Server uptime",
           "actuator-env": r"propertySources|activeProfiles", "debug": r"debug toolbar|DEBUG|Debugger|Traceback"}
    exposed = [resp[k]["url"] for k, rx in sig.items() if resp[k]["status"] == 200 and re.search(rx, resp[k]["body"])]
    _item(items, "LIVE-DEBUG-PAGES", "production-readiness", "FAILED" if exposed else "PASSED",
          "Debug and diagnostics pages are not public",
          ("Publicly reachable: %s." % ", ".join(exposed)) if exposed else "None of the usual debug pages answered.",
          "; ".join(req(k) for k in sig))
    adm = resp["admin"]
    if adm["status"] == 200 and not re.search(r"type=[\"']?password|sign.?in|log.?in", adm["body"], re.I):
        _item(items, "LIVE-ADMIN", "authorization", "FAILED", "The admin area asks for sign-in",
              "/admin returned 200 and the page shows no sign-in form; confirm it is not open to everyone.", req("admin"))
    else:
        _item(items, "LIVE-ADMIN", "authorization", "PASSED" if adm["status"] else "NOT_CHECKED",
              "The admin area asks for sign-in",
              "/admin returned %s%s." % (adm["status"], " with a sign-in form" if adm["status"] == 200 else ""), req("admin"))

    links = re.findall(r"<a\b[^>]*href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", home["body"], re.I | re.S)
    for kind, ids, word in (("privacy", ("privacy", "privacy-policy"), r"privacy"),
                            ("terms", ("terms", "terms-of-service"), r"terms|conditions")):
        ok = [resp[i]["url"] for i in ids if resp[i]["status"] == 200]
        linked = [h for h, t in links if re.search(word, h + " " + re.sub(r"<[^>]+>", "", t), re.I)]
        state = "PASSED" if ok or linked else "FAILED"
        detail = ("Loads at %s." % ok[0]) if ok else (("The homepage links to %s (not fetched)." % linked[0][:200])
                                                     if linked else "Not found at the usual addresses or linked from the homepage.")
        _item(items, "LIVE-%s-PAGE" % kind.upper(), "privacy" if kind == "privacy" else "legal-business", state,
              "A %s page is published" % ("privacy policy" if kind == "privacy" else "terms of service"), detail,
              "; ".join(req(i) for i in ids))

    body = home["body"]
    html = re.search(r"<html\b[^>]*>", body, re.I)
    if html:
        lang = re.search(r"\blang=[\"']?[A-Za-z]", html.group(0), re.I)
        title = re.search(r"<title[^>]*>\s*\S", body, re.I)
        viewport = re.search(r"<meta[^>]+name=[\"']?viewport", body, re.I)
        imgs = re.findall(r"<img\b[^>]*>", body, re.I)
        no_alt = [i for i in imgs if not re.search(r"\balt=", i, re.I)]
        gaps = [g for g, ok in (("no page language (html lang)", lang), ("no page title", title),
                                ("no mobile viewport", viewport)) if not ok]
        if no_alt:
            gaps.append("%d of %d image(s) without alt text" % (len(no_alt), len(imgs)))
        _item(items, "LIVE-A11Y-BASICS", "accessibility", "FAILED" if gaps else "PASSED",
              "The homepage has the accessibility basics (language, title, image text)",
              ("Missing: %s. This checks only the first page as served, not keyboard use or screen readers."
               % "; ".join(gaps)) if gaps else "Language, title, viewport, and image text present on the homepage.",
              req("home"))
    else:
        _item(items, "LIVE-A11Y-BASICS", "accessibility", "NOT_CHECKED",
              "The homepage has the accessibility basics", "The homepage is not an HTML page (it may be an API).",
              req("home"))
    return _finish(check_dir, p, items, resp)


def _finish(check_dir, p, items, resp):
    for rid in SENSITIVE:
        path = os.path.join(check_dir, rid + ".body")
        if os.path.exists(path):
            os.remove(path)  # a leaked secret is reported, never kept
    counts = {s: sum(1 for i in items if i["state"] == s) for s in ("FAILED", "PASSED", "NOT_CHECKED")}
    doc = {"schema_version": "1.0", "kind": "flight-check-live-check", "url": p["url"], "host": p["host"],
           "checked_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "requests": [{"id": k, "url": v["url"], "status": v["status"]} for k, v in resp.items()],
           "items": items, "counts": counts, "scope": SCOPE}
    dump_json(os.path.join(check_dir, "live-check.json"), doc)
    write_text(os.path.join(check_dir, "live-check.md"), render_markdown(doc))
    return doc


def latest(state_dir):
    """{"host", "checked_at", "failed", "items_failed"} of the most recent analyzed live check, or None."""
    base = os.path.join(state_dir, "evidence", "live")
    try:
        names = sorted((n for n in os.listdir(base) if os.path.isfile(os.path.join(base, n, "live-check.json"))), reverse=True)
    except OSError:
        return None
    for n in names:
        try:
            doc = load_json(os.path.join(base, n, "live-check.json"))
            return {"host": doc["host"], "checked_at": doc["checked_at"], "failed": doc["counts"]["FAILED"],
                    "items_failed": [i["title"] for i in doc["items"] if i["state"] == "FAILED"][:5]}
        except (InputError, KeyError, TypeError):
            continue
    return None


def summary_line(info):
    if not info:
        return None
    return "Live site %s checked %s: %s" % (info["host"], info["checked_at"][:10],
                                          ("%d thing(s) need attention" % info["failed"]) if info["failed"] else "nothing needed attention")


def render_markdown(doc):
    mark = {"FAILED": "Needs attention", "PASSED": "Looks right", "NOT_CHECKED": "Not checked"}
    out = ["# Flight Check live check: %s" % doc["host"], "",
           "_Checked %s with %d read-only requests._" % (doc["checked_at"][:16].replace("T", " "), len(doc["requests"])),
           "", "| Result | Check | Details |", "|---|---|---|"]
    order = {"FAILED": 0, "NOT_CHECKED": 1, "PASSED": 2}
    for i in sorted(doc["items"], key=lambda i: order[i["state"]]):
        out.append("| %s | %s | %s |" % (mark[i["state"]], i["title"], i["detail"].replace("|", "\\|")))
    out += ["", "_%s_" % doc["scope"], ""]
    return "\n".join(out)
