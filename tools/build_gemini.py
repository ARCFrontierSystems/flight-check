#!/usr/bin/env python3
"""Build the Gemini CLI extension from plugins/flight-check (development tool; the output is not committed).

Gemini CLI needs gemini-extension.json at the root of the extension, its own subagent and hook formats, and installs
from a GitHub release archive. This copies the plugin, writes the manifest, rewrites each agent as a read-only Gemini
subagent, and maps the watch-mode hooks onto Gemini's events. The release workflow attaches the result to each release.

    python3 tools/build_gemini.py --out DIR [--archive FILE.tar.gz]
"""

import argparse
import json
import os
import shutil
import sys
import tarfile

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PLUGIN = os.path.join(REPO, "plugins", "flight-check")
NAME = "flight-check"
# Gemini's built-in read-only tools; a subagent gets only the tools listed.
READ_ONLY_TOOLS = ["read_file", "grep_search", "glob", "list_directory"]
# Claude Code event -> (Gemini event, Gemini matcher); Gemini's file-writing tools are write_file and replace.
HOOK_EVENTS = {"SessionStart": ("SessionStart", None), "PostToolUse": ("AfterTool", "write_file|replace"),
               "Stop": ("AfterAgent", None)}
# Claude Code- and Codex-only files that would confuse Gemini.
SKIP = {".claude-plugin", "plugin.json", "__pycache__", "openai.yaml"}


def agent_name(name):
    return "%s-%s" % (NAME, name)


def convert_agent(text):
    """A Claude Code agent file as a Gemini subagent: same instructions, read-only tools, the session's model."""
    if not text.startswith("---\n"):
        raise ValueError("agent file has no frontmatter")
    head, body = text[4:].split("\n---\n", 1)
    fields = dict(line.split(":", 1) for line in head.splitlines() if ":" in line)
    name, desc = fields["name"].strip(), fields["description"].strip()
    tools = "".join("  - %s\n" % t for t in READ_ONLY_TOOLS)
    return "---\nname: %s\ndescription: %s\nkind: local\ntools:\n%s---\n%s" % (agent_name(name), json.dumps(desc), tools, body)


def convert_hooks(doc):
    out = {}
    for event, groups in doc["hooks"].items():
        target, matcher = HOOK_EVENTS[event]
        for group in groups:
            hooks = []
            for h in group["hooks"]:
                hooks.append({"type": "command", "name": "flight-check-watch",
                              "command": h["command"].replace("${CLAUDE_PLUGIN_ROOT}", "${extensionPath}"),
                              "timeout": int(h.get("timeout", 10)) * 1000})
            entry = {"hooks": hooks}
            if matcher:
                entry["matcher"] = matcher
            out.setdefault(target, []).append(entry)
    return {"description": doc.get("description", ""), "hooks": out}


def build(out):
    if os.path.exists(out):
        if os.listdir(out):
            raise SystemExit("refusing: %s is not empty" % out)
    with open(os.path.join(PLUGIN, ".claude-plugin", "plugin.json")) as fh:
        claude = json.load(fh)
    shutil.copytree(PLUGIN, out, ignore=lambda d, names: [n for n in names if n in SKIP], dirs_exist_ok=True)
    for name in os.listdir(os.path.join(out, "skills")):
        extra = os.path.join(out, "skills", name, "agents")
        if os.path.isdir(extra) and not os.listdir(extra):
            os.rmdir(extra)
    agents = os.path.join(out, "agents")
    for name in sorted(os.listdir(agents)):
        path = os.path.join(agents, name)
        with open(path) as fh:
            text = convert_agent(fh.read())
        os.remove(path)
        with open(os.path.join(agents, agent_name(name[:-3]) + ".md"), "w") as fh:
            fh.write(text)
    hooks = os.path.join(out, "hooks", "hooks.json")
    with open(hooks) as fh:
        doc = convert_hooks(json.load(fh))
    with open(hooks, "w") as fh:
        json.dump(doc, fh, indent=2)
        fh.write("\n")
    manifest = {"name": NAME, "version": claude["version"], "description": claude["description"]}
    with open(os.path.join(out, "gemini-extension.json"), "w") as fh:
        json.dump(manifest, fh, indent=2)
        fh.write("\n")
    return manifest


def archive(src, dest):
    with tarfile.open(dest, "w:gz") as tar:
        for name in sorted(os.listdir(src)):
            tar.add(os.path.join(src, name), arcname=name)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--out", required=True, help="directory to build the extension in (new or empty)")
    p.add_argument("--archive", help="also write a .tar.gz of the extension, for a GitHub release")
    args = p.parse_args(argv)
    manifest = build(os.path.abspath(args.out))
    if args.archive:
        archive(os.path.abspath(args.out), os.path.abspath(args.archive))
    print(json.dumps({"ok": True, "out": os.path.abspath(args.out), "version": manifest["version"],
                      "archive": os.path.abspath(args.archive) if args.archive else None}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
