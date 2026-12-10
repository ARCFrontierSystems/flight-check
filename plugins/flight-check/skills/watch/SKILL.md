---
name: watch
description: Turn Flight Check's watch mode on or off for this project. When it is on, Flight Check checks each file Claude edits for common mistakes (free), suggests a quick check of your changes with its cost when they pile up, and reminds you of open items when you come back.
argument-hint: "[on | off | status]"
disable-model-invocation: true
allowed-tools: Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/flight_check.py watch *)
disallowed-tools: WebFetch, WebSearch, Edit, Write, NotebookEdit, Skill, Agent
---

# Flight Check watch mode

Request: `$ARGUMENTS`

Run Flight Check's script only as a single plain command that starts exactly with `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/flight_check.py`. Never use shell variables, `cd`, `&&`, pipes, or redirection around it. Run no other commands.

1. Take the action from the request: `on`, `off`, or `status` (no argument means `status`). Run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/flight_check.py watch <action> --root <root>`, where `<root>` is the current directory.
2. Tell the user, in plain English, what the output says, and explain what watch mode does:
   - **After each file Claude edits,** free instant checks of that file: a password or API key written into the code, HTTPS certificate checks turned off, debug mode left on, and a `.env` file that git does not ignore. If one turns up, Claude tells you right away and offers to fix it, asking once first.
   - **When changes pile up in sensitive code** (logins, permissions, payments, personal data), it suggests a quick check of just those changes and says what it would cost. It never starts a paid check by itself: you type `/flight-check:audit --changed` when you are ready.
   - **When you start a session,** it reminds you of open items and of anything you asked to be reminded about.
   - It reads only files on this machine and sends nothing anywhere. Its settings and reminders stay in `.flight-check/` and are not committed.
3. When turning it on for a project that Flight Check has not checked yet, suggest `/flight-check:audit` as a starting point.

Watch mode's free checks catch a few common mistakes as they happen. They are not an audit; only `/flight-check:audit` gives a release decision.

<!-- BEGIN GENERATED: codex-host -->
## In OpenAI Codex

Flight Check also runs in Codex. In Claude Code, ignore this section. In Codex, read the rest of this skill with these substitutions:
- **Plugin folder.** `${CLAUDE_PLUGIN_ROOT}` is the Flight Check plugin folder: the folder two levels above this SKILL.md, which contains `scripts/flight_check.py`. Write its full path in place of `${CLAUDE_PLUGIN_ROOT}` in every command. Run Flight Check's script only in the forms this skill gives.
- **Arguments.** `$ARGUMENTS` is what the user wrote after this skill's name, or nothing.
- **Tools.** Read, Grep, and Glob mean reading and searching files without changing anything. Edit and Write mean `apply_patch`. Bash means a shell command. Where this skill says AskUserQuestion, ask in chat and wait for the answer.
- **Permissions.** Codex does not apply this skill's allowed-tools list, so it may ask the user to approve each Flight Check command. That is expected; never work around an approval.
- **Agents.** "Launch the `flight-check:<name>` agent" means: spawn one subagent whose instructions are the full text of `agents/<name>.md` in the plugin folder, without its frontmatter, followed by the prompt this skill gives. Tell it that it must not create, change, or delete any file, and may only read and search files. Launch together the agents this skill launches in one message, then wait for all of them. Codex subagents use the session's model, so ignore the `model` parameter and the `models` tiers. Save each agent's reply as this skill describes; there is no output file to copy from, so write the reply exactly as received.
- **Read-only audits.** Codex cannot lock the checking agents to read-only. Flight Check recommends read-only mode for audits and re-checks (in the Codex app, read-only chat permissions; on the command line, `codex --sandbox read-only`), so nothing changes without the user's approval; the user then approves Flight Check's own saves in `.flight-check/`. If your sandbox is not read-only when this skill launches agents, say that once, in plain words, before launching them.
- **Usage estimates.** Flight Check's estimates and accuracy figures were measured in Claude Code. When you give an estimate in Codex, say that Codex usage has not been measured yet.
<!-- END GENERATED: codex-host -->
