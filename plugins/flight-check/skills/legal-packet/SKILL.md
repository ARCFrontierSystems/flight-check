---
name: legal-packet
description: Legal Review Assistant. Helps the user sort Flight Check's legal and business questions (ask a lawyer, their own decision, not relevant, or later) and builds one Attorney Review Packet for a lawyer. Use when the user agrees to prepare questions for a lawyer or asks to sort the legal questions. Not legal advice.
argument-hint: "[FC-0001,FC-0002 | all] [--run RUN_DIR] [--project NAME] [--for NAME] [--a4] [--out DIR]"
allowed-tools: Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/flight_check.py runs *), Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/flight_check.py findings *), Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/flight_check.py packet *), Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/flight_check.py legal list *), Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/flight_check.py later *)
disallowed-tools: WebFetch, WebSearch, Edit, NotebookEdit, Skill
---

# Flight Check Legal Review Assistant

This helps the user prepare for a conversation with qualified legal counsel. It does not replace that conversation and never answers the legal questions itself.

## Non-negotiable rules

1. **No legal advice and no legal conclusions.** Never state or imply that anything is compliant, legal, lawful, enforceable, adequate, or protected from liability. Never cite statutes, regulations, or cases. If jurisdiction-specific research would be needed, say it is UNVERIFIED.
2. **Separate evidence from questions.** Technical evidence comes from the finalized audit, and the packet copies it verbatim. You write only the summaries and optional per-finding context.
3. **Never invent counsel's conclusions or decisions.** Decisions are recorded only from what the user reports, through `/flight-check:track`.
4. **Do not modify the project.** Write only inside the Flight Check run directory.

Run Flight Check's script only as a single plain command that starts exactly with `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/flight_check.py`, as in the examples below. Never use shell variables, `cd`, `&&`, pipes, or redirection around it; only that exact form is pre-approved. Run no other shell commands. Recording what the user decides (`legal update`) is never pre-approved: the user confirms each one.

Speak plain English: say what each question is about in everyday words, with IDs in parentheses. Make clear that a legal question does not block a release by itself; only a lawyer's answer, or the user's own decision, that something must change does.

## 0. Sort the open questions

Run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/flight_check.py legal list --root <root>`, where `<root>` is the current directory. For each open item still `NEEDS_REVIEW`, ask the user how to handle it, in plain English, with these four choices (AskUserQuestion takes up to four questions at a time):
- **Ask a lawyer:** it goes into this packet. After the packet is built, record it: `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/flight_check.py legal update --root <root> --id <LR-ID> --status AWAITING_COUNSEL --note "User chose to ask counsel; included in the packet of <date>"`.
- **My own decision:** ask what they decided, in their own words. Record `--status RESOLVED --note "User's business decision: <their words>"`, or `--status ACTION_REQUIRED` when their decision means something must change; then offer once to make the technical changes (`/flight-check:fix`). Never suggest what the decision should be.
- **Not relevant to us:** ask why, in a line. Record `--status NOT_APPLICABLE --note "User reports: <their words>"`.
- **Later:** `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/flight_check.py later --root <root> --id <LR-ID> --note "legal question to sort"`.

Skip this step when the user named the findings to include, or when no item is `NEEDS_REVIEW`. If nothing is left for a lawyer (no item chosen for a lawyer, and none already `AWAITING_COUNSEL` without an answer), say what was recorded and stop: no packet is needed.

## Steps

1. **Find the audit run.**
   - If `--run` was given, use it.
   - Otherwise run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/flight_check.py runs --base <root>/.flight-check/runs`, where `<root>` is the current directory, and use `latest_finalized`.
   - For untrusted-tier audits, the user must give `--out DIR`; use `<DIR>/runs`.
   - If there is no finalized run, tell the user to run `/flight-check:audit` first, and stop.

   The ledger is `<root>/.flight-check/ledger.json`, or `<DIR>/ledger.json` for the untrusted tier.

2. **Select findings.** Run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/flight_check.py findings <run_dir> --legal --detail`.
   - With explicit IDs, use those. Each must carry a legal or business classification; if one does not, explain that the packet is only for findings that warrant legal or business review.
   - Otherwise (or with `all`), use every finding whose classification is not `INFORMATIONAL`.
   - Legal questions the user recorded without a finding are legal review items. If the user asked for unresolved legal items, or for everything, run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/flight_check.py legal list --root <root>` and include each open item that has no finding (its `trigger` does not start with `finding`) in `item_ids`.
   - If nothing qualifies, tell the user: "Based on the project evidence currently available, no specific legal-review issue has been identified." Add that this is not a guarantee that no legal issues exist, and stop. Never build an empty packet.
   - When several findings qualify, combine them into one packet.
   - **One packet per release.** Include everything the user chose to ask a lawyer about in step 0 and every item already `AWAITING_COUNSEL` that has no answer yet, and leave out items the user sorted otherwise. Lawyers bill by time, so one combined packet costs the user less than several.

3. **Write `<run_dir>/packet-request.json`:**

```json
{
  "project_identifier": "<--project value, else the audited project's directory name>",
  "prepared_for": "<--for value; omit if not given>",
  "language": "<BCP 47 tag of the summaries' language, for example de; omit for English>",
  "executive_summary": "...",
  "overall_summary": "...",
  "finding_ids": ["<ID>", "<ID>"],
  "item_ids": ["<LR-ID, only for legal review items without a finding; omit otherwise>"],
  "per_finding": {
    "<ID>": {
      "technical_context": "<optional: how the affected feature works, from the finding's explanation>",
      "relevant_decisions": ["<optional: decisions already made or pending, only as stated in the findings or by the user>"],
      "follow_up": ["<optional: concrete follow-up items>"],
      "questions": "<optional: numbers of the audit questions to keep, in order, only when some repeat others>"
    }
  }
}
```

   - **executive_summary** (at most ~200 words): what the packet covers, how many findings, their classifications and severities, and what the user hopes to learn from counsel. Factual and neutral.
   - **overall_summary** (at most ~250 words): the legal and business themes across the findings (for example deletion commitments, liability terms, subscription terms). State the open questions without answering them.
   - **No conclusions.** Neither summary may contain legal conclusions. When you refer to wording from the project's own documents, put it in double quotes.
   - **questions** (optional, per finding): a finding reported by several agents can carry questions that repeat each other in different words. Read each finding's `legal.questions` from the `findings` output. Where some repeat others, list the numbers of the ones to keep as an array of integers (counting from 1, in the order shown), in the order counsel should hear them, for example `[2, 1, 4]`. Use it only to leave out repeats and to order the questions. Never leave out a question that asks something different, and never write new questions; the packet copies the audit's wording and says how many were left out. Omit `questions` when there are no repeats.

4. **Build the packet.** Run:
   `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/flight_check.py packet <run_dir> --request <run_dir>/packet-request.json --out <run_dir>/attorney-review-packet.pdf --ledger <ledger>`
   - Add `--page-size a4` if the user asked for A4.
   - If `--out DIR` was given for the packet, write the PDF there instead.
   - If the command rejects the request (for example a prohibited conclusion or an unknown finding), correct the request and run it again.

5. **Tell the user,** in plain English first (what the packet is for and what to do with it), with paths and IDs after:
   - **Paths:** the PDF path, and the Markdown copy next to it (`.md`, which keeps any characters the PDF fonts cannot show).
   - **Contents:** the number of pages and the findings included.
   - **The disclaimer:** this is a document to organize questions for qualified counsel; it is not legal advice and establishes nothing about compliance.
   - **Next steps,** in plain English:
     - Send the packet to the lawyer. The questions in it are already marked as waiting for the lawyer (step 0); with watch mode on, Flight Check reminds the user at the start of each session until their answers are recorded.
     - When the lawyer answers, the user tells Claude what they said and records it: `/flight-check:track <ID> lawyer said: <what counsel said>`. If the answer means something must change, Claude offers to make the technical changes (`/flight-check:fix`), and the next audit checks them.
     - Show the packet's actual IDs in these commands, never example IDs.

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
