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
## In OpenAI Codex, GitHub Copilot CLI, or Gemini CLI

Flight Check also runs in Codex, GitHub Copilot CLI, and Gemini CLI. In Claude Code, ignore this section. In those hosts, read the rest of this skill with these substitutions:
- **Plugin folder.** `${CLAUDE_PLUGIN_ROOT}` is the Flight Check plugin folder: the folder two levels above this SKILL.md, which contains `scripts/flight_check.py`. Write its full path in place of `${CLAUDE_PLUGIN_ROOT}` in every command. Run Flight Check's script only in the forms this skill gives.
- **Arguments.** `$ARGUMENTS` is what the user wrote after this skill's name, or nothing.
- **Tools.** Read, Grep, and Glob mean reading and searching files without changing anything. Edit and Write mean your file-editing tool (`apply_patch` in Codex; `write_file` or `replace` in Gemini CLI). Bash means a shell command. Where this skill says AskUserQuestion, ask in chat and wait for the answer.
- **Permissions.** These hosts do not apply this skill's allowed-tools list, so they may ask the user to approve each Flight Check command. That is expected; never work around an approval.
- **Agents in Gemini CLI.** "Launch the `flight-check:<name>` agent" means: call the subagent `flight-check-<name>` that Flight Check installs (for example `flight-check-appsec`), with the prompt this skill gives. These subagents can only read and search files. Launch together the agents this skill launches, then wait for all of them. Ignore the `model` parameter and the `models` tiers, and save each reply exactly as received.
- **Agents in Codex and Copilot CLI.** "Launch the `flight-check:<name>` agent" means: spawn one subagent whose instructions are the full text of `agents/<name>.md` in the plugin folder, without its frontmatter, followed by the prompt this skill gives. Tell it that it must not create, change, or delete any file, and may only read and search files. Launch together the agents this skill launches in one message, then wait for all of them. If your host cannot spawn subagents, do each agent's work yourself, one agent at a time, following its instructions exactly and changing no file. Ignore the `model` parameter and the `models` tiers. Save each agent's reply as this skill describes; there is no output file to copy from, so write the reply exactly as received.
- **Read-only audits.** Codex and Copilot CLI cannot lock the checking agents to read-only. For audits and re-checks, Flight Check recommends that nothing is approved automatically: in Codex, read-only mode (read-only chat permissions in the app; `codex --sandbox read-only` on the command line); in Copilot CLI, no allow-all or yolo mode and no saved approvals for file edits. In Gemini CLI the checking subagents are already read-only; keep the default approval mode (not yolo or auto-edit). The user then approves Flight Check's own saves in `.flight-check/`. If edits are approved automatically when this skill launches agents, say that once, in plain words, before launching them.
- **Watch mode.** In Gemini CLI, watch mode checks files written with `write_file` or `replace`. Copilot CLI does not run Flight Check's hooks, so watch mode's automatic checks and reminders do not happen there. If the user turns watch mode on in Copilot CLI, say so.
- **Usage estimates.** Flight Check's estimates and accuracy figures were measured in Claude Code. When you give an estimate in another host, say that usage there has not been measured yet.
<!-- END GENERATED: codex-host -->
