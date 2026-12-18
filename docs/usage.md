# Usage

All Flight Check commands are run explicitly. Claude starts an audit only when you type the command, or when you said yes to a re-check at a stated cost in the "fix it" flow; content inside a project can never trigger one.

## `/flight-check:audit`

```
/flight-check:audit [path] [--quick | --full] [--live URL] [--backend] [--context FILE] [--evidence FILE ...] [--domains a,b] [--passes 2] [--recheck ID,...] [--models TIER] [--untrusted --out DIR]
```

- `path`: the project to audit. Defaults to the current directory.
- `--backend`: also compare the hosted Supabase project's settings with the repository, read-only, after you confirm the project is yours. See [backend-check.md](backend-check.md).
- `--live URL`: also check the deployed site at this address with a few read-only requests, after you confirm you run it or may test it. Its results become evidence for this audit. See [live-check.md](live-check.md).
- `--context FILE`: project context the code cannot reveal. Without it, those questions are reported as unknown or as questions for review, never assumed. Example:

  ```markdown
  # Flight Check context
  - Product: subscription web app for small businesses
  - Markets: United States and the European Union
  - Users: adults only; no children's accounts
  - Data: contact details, billing handled by a payment provider, no health data
  - Deployment: managed container platform, managed Postgres with daily backups
  ```

- `--evidence FILE ...`: evidence Flight Check cannot produce itself. Place the files under `.flight-check/evidence/` in your project. Flight Check cites them as user-provided. Examples:
  - Dependency scanner output for the audited revision (for example from your ecosystem's audit tool or an OSV-based scanner). This can verify `SUPPLY-KNOWN-VULNS`.
  - CI test results for the audited revision. These can verify `TEST-EXECUTION`.
  - A record of a successful backup restore test. This can verify `REL-BACKUP-RESTORE`.
  - Accessibility test reports, and penetration test summaries.
- `--domains a,b`: limit the audit to some domains. The others are reported as not assessed, so the ship decision fails safe.
- `--passes 2` (or 3): run each domain agent two or three times independently and combine the results. Language-model audits vary from run to run; combining passes finds more issues and gives a steadier ship decision. A control counts as verified when any pass verified it with evidence, a gap reported by any pass stands, and the verifier merges repeated findings. Domain-audit usage grows about in proportion. Recommended before a release decision.
- **Only what changed, by default.** After the first audit, `/flight-check:audit` reassesses only the areas changes can affect and carries the rest forward (see "Audits of changes only" below). It also reuses the last inventory when no file was added or deleted and no dependency, build, or deployment file changed. `--changed` is accepted and means the same.
- `--full`: check everything, even what did not change.
- `--quick`: a quick check of the security-critical areas (those changed since the last audit, or the core ones for a project never audited): one pass, a reading budget per agent, the verifier, and the evidence check. It records nothing and gives no release decision. Use it often while developing; use a full audit for release decisions.
- `--models economy|balanced|thorough`: the model tier for this run. `balanced` (the default) is what Flight Check's accuracy was measured with. `economy` runs the checking agents on a smaller model and costs less, but how much it misses has not been measured yet. `thorough` uses the most capable model, at several times the usage.
- `--recheck ID,...`: re-examine specific controls, typically the release-critical ones the last decision could not verify, together with `--evidence` or `--context` that shows where each is met. It works like `--changed` and also reassesses the domains those controls belong to, so it costs a fraction of a full audit. Example: `/flight-check:audit --recheck SUPPLY-KNOWN-VULNS --evidence .flight-check/evidence/npm-audit.json`.
- `--untrusted --out DIR`: for code you do not own or trust. See [hardened-mode.md](hardened-mode.md).

Some release-critical controls, such as dependency vulnerability status and tested restores, cannot be established from source code alone. Flight Check handles them in three ways so a ready project can reach READY:
- **The vulnerability scan runs during the audit.** With your OK, the audit runs your project's own scanner (for example `npm audit` or `pip-audit`, which ask the package registry about known vulnerabilities) and reads its output. It is free and changes no files.
- **Questions only you can answer are asked, not blocked on.** For backups and restores, production settings, storage settings in your provider's console, a scan you ran yourself, and claims about hosting, the audit asks you directly. A "yes" with a sentence of detail is recorded as your confirmation (`ledger confirm`), labeled "confirmed by the project owner" in every report, and asked again after six months. Checks the code must show cannot be confirmed this way.
- **Getting to ready is one pass.** When the decision is not READY, the audit walks you through what is left: your answers, what Claude can fix, and risks you choose to accept (`/flight-check:track`). Then `redecide` updates the decision from your records, with no agent and no cost, when no file changed.

`/flight-check:status` (or `report --view unblock`) lists anything still between the project and READY, each with its next step.

The verifier also settles what would hold up a decision: a serious finding that is only possible or unverified is traced further and confirmed or ruled out, and a MEDIUM or LOW finding blocks release only when the verifier agrees it should.

Before any agent starts, the audit tells you a rough usage estimate, scaled by project size, the number of domain agents it will run, `--passes`, the model tier, and whether it is a quick check. It is calibrated on Flight Check's measured audits, so treat it as a range, not a quote.

**Spending limit.** By default, Flight Check asks before starting an audit estimated to cost more than $5, and offers cheaper options: one pass instead of several, the `economy` models, or a quick check. Change the limit or the default model tier by asking Claude ("ask me before audits over $3", "use cheaper models") or with `settings --root . --max-audit-usd 3 --models economy`; `--max-audit-usd 0` never asks. Settings stay on your machine.

## `/flight-check:legal-packet`

```
/flight-check:legal-packet [FC-0003,FC-0007 | all] [--project NAME] [--for NAME] [--a4]
```

Builds **FLIGHT CHECK — ATTORNEY REVIEW PACKET** (PDF, plus a Markdown copy) from the latest audit's findings that warrant legal or business review. Several findings are combined into one packet. Each finding section includes the evidence, why review is recommended, specific questions for counsel, relevant decisions, and space for counsel's notes and decisions. The packet carries a disclaimer and is not legal advice.

**When it comes up.** After an audit, and in `/flight-check:status`, Flight Check says in plain English how many questions are worth asking a lawyer about, with an example, and offers once to prepare the packet; when there are none, it says nothing about lawyers. Legal questions do not block a release by themselves; only a lawyer's answer, or your own decision, that something must change does.

**Sorting the questions first.** Before building the packet, Flight Check asks how to handle each new question: ask a lawyer (it goes into the packet), your own business decision (you say what you decided), not relevant to you (you say why), or later (a reminder). Each answer is recorded only with your confirmation.

**One packet per release.** The packet holds every question you chose to ask a lawyer about, plus earlier ones still waiting for an answer, so a lawyer reviews them together rather than in several billed sessions.

**After you send it.** With watch mode on, Flight Check reminds you at the start of each session that questions are with your lawyer. When the answers arrive, tell Claude and record them with `/flight-check:track <ID> lawyer said: ...`. If something must change, Claude offers to make the technical changes, and the next audit checks them.

## `/flight-check:track`

```
/flight-check:track status
/flight-check:track FC-0003 legal review requested
/flight-check:track FC-0003 decision received: counsel advised ...
/flight-check:track accept FC-0004
/flight-check:track close FC-0001
```

Records decisions only you can make.
- **Accepting a risk** needs the risk, the reason, the owner, the date, the scope, compensating controls, and optionally a review date. Flight Check asks for anything missing and never fills it in.
- **Counsel decisions** are recorded as your report of what counsel said. Flight Check never writes its own legal conclusions.
- **Closing** is possible only for findings that a re-audit verified as fixed, or that were not reproduced.

## `/flight-check:remediate`

```
/flight-check:remediate FC-0001,FC-0002
```

For your own projects only. Flight Check:
1. Proposes a fix and a regression test for each finding.
2. Waits for your approval.
3. Implements the fixes.
4. Runs your tests, if you agree.
5. Records the remediation.
6. Re-audits the affected domains.

A fix counts as verified only when the re-audit confirms it. Run a full `/flight-check:audit` before making a release decision.

## `/flight-check:start`

Explains in plain English what Flight Check does, what it costs, where this project stands, and the first steps. Claude also uses it on its own when you ask "how do I use Flight Check?". It changes nothing and never starts an audit.

## `/flight-check:fix`

```
/flight-check:fix [all | FC-0003 | SUPPLY-KNOWN-VULNS ...]    (or just say "fix it" or "get me to ready")
```

Takes the project from "not ready" to ready in one go. It lists, in plain English, everything it will do: what it will fix, the free checks it will run (such as the vulnerability scanner), the few questions only you can answer (such as whether a backup restore was tested), and a re-check of just what changed, with its cost. It asks you once (do all of it, pick, or not now) and does only what you agreed to. It then fixes, runs the free checks, records your answers (you approve each at the prompt), and re-checks what changed by itself, within the cost you agreed to and your spending limit; when no file changed, it updates the decision for free instead. If the re-check finds something new it can fix, it does another round, up to three. It ends with either "ready to release" or a short list of what only you can do. It never changes a live database or hosting setting without asking separately, never accepts a risk for you, and never spends past what you agreed to.

For each fix it adds or updates a test where the project has tests, offers to run them, and records the fix. Then it breaks the fix on purpose, one part at a time, to check that a test fails each time. A break that survives with every test green means the tests miss the real path, for example by calling a function directly but never the line that wires it in. In that case it adds a test that covers it. The re-check confirms it. For dependency checks it runs a vulnerability scanner (asking before installing one) and includes the results in the re-check. Things only you can do, such as replacing a leaked key at its provider or accepting a risk, it explains step by step. Claude also offers this on its own after an audit or a status answer: say "fix it".

## `/flight-check:watch`

```
/flight-check:watch [on | off | status]
```

Watch mode keeps Flight Check alongside you while you work on a project. It is off until you turn it on, per project.

- **After each file Claude edits,** free instant checks of that file catch a password or API key written into the code, HTTPS certificate checks turned off, debug mode left on, and a `.env` file that git does not ignore. Claude tells you right away and offers to fix it, asking once.
- **When changes pile up in sensitive code** (logins, permissions, payments, personal data), it suggests a quick check of just those changes, with its estimated cost, at most every 20 minutes (every 2 hours for the same files). It never starts a paid check itself.
- **When you start a session,** it reminds you of open items and of anything you asked to come back to.

**Coming back later.** Whenever Flight Check reports something you do not want to handle now, say "remind me later" (or "remind me next Monday"). The reminder (`later --id <ID> [--on YYYY-MM-DD]`) is kept on your machine, and watch mode and `/flight-check:status` bring it up again. Putting something off does not hide it: it still counts against a release until it is fixed, accepted, or marked as not a real problem.

The free checks catch a few common mistakes as they happen; they are not an audit. Only `/flight-check:audit` gives a release decision.

## Project state

Flight Check keeps project state next to the ledger in `.flight-check/`: `project.json` (identity, profile, and applicability), `registers.json` (requirements, decisions, risks, and legal review items), and `history.jsonl`, an append-only log of every change. The design is in [design/project-state.md](design/project-state.md). The state is created by `state init`, or automatically by the next finalized audit or `ledger` command; an existing 1.0 ledger is kept unchanged and backed up first.

Commands (`python3 <plugin>/scripts/flight_check.py state <command> --root <project>`):

| Command | What it does |
|---|---|
| `show` | Summarize the state |
| `check` | Verify the files, the history log's hash chain, revisions, and the project's location; exits 1 on any problem |
| `recover` | Finish or roll back a command that was interrupted |
| `backup --reason TEXT`, `backups` | Make or list backups in `.flight-check/backups/` |
| `restore --from DIR` | Restore from a backup (the current state is backed up first; the history log is kept) |
| `export --out FILE`, `import --from FILE` | Move the state as one JSON bundle; importing a bundle from another project needs `--adopt` |
| `adopt --reason TEXT` | Confirm that the state belongs to the project at its current place in the repository, for example after moving an application inside a monorepo |

### Profile and applicability

Each finalized audit turns the inventory into **profile facts** (what the project uses, with the files that show it, labelled observed, inferred, or unknown) and an **applicability** entry per audit domain (applicable, not applicable, or uncertain). A domain counts as not applicable only with evidence of what was searched; otherwise it is uncertain and still assessed.

| Command | What it does |
|---|---|
| `profile show [--all]` | Current facts (`--all` adds superseded and historical ones) |
| `profile correct --id PF-0004 --assertion not_used\|excluded\|replace\|scope --reason TEXT [--value V] [--by NAME]` | Correct an observation. The observation and its evidence stay; if later evidence contradicts your correction, the fact is flagged |
| `profile correct --id PF-0004 --withdraw --reason TEXT` | Withdraw your corrections of a fact |
| `profile declare --aspect deployment.model --value "offline desktop app" --reason TEXT` | State a fact yourself; it is shown as declared, beside any observations |
| `applicability show` | Each domain's classification from evidence, your override, and the effective result |
| `applicability override --domain ai-llm --classification not_applicable --reason TEXT` (or `--clear`) | Declare a domain applicable or not applicable |

An override decides only what evidence leaves open. Declaring an uncertain domain not applicable lets the audit record it as not applicable ("declared by the project owner") when no agent assessed it. Declaring a domain not applicable when the evidence shows it applies is recorded as a contradiction, and the domain is still assessed. Declaring a domain applicable always keeps it in scope.

### Requirements, decisions, and risks

Three registers in `registers.json`. Records you add start as accepted (requirements, decisions) or open (risks); suggestions that Flight Check adds start as proposed and say so. Only you accept, decide, accept a risk, or close a record.

| Command | What it does |
|---|---|
| `req add --title T --description D --category C --criticality release-critical\|high\|normal [--link control:PRIV-DELETION] [--link FC-0003]` | Record a requirement |
| `req update --id REQ-0001 --status ...`, `req list`, `req show --id` | Change or inspect requirements |
| `decision add --title T --context C --decision D [--rationale R] [--assertion "statement the code should satisfy"]` | Record a decision |
| `decision update --id DEC-0001 --status SUPERSEDED --superseded-by DEC-0002`, `decision list`, `decision assertions` | Change decisions; list the assertions of accepted decisions |
| `risk add --title T --description D --domain payments --severity HIGH` or `risk add --from-finding FC-0007` | Record a risk |
| `ledger confirm --ledger L --ref REL-BACKUP-RESTORE --by WHO --answer TEXT [--review-date YYYY-MM-DD]`, `ledger unconfirm --ledger L --ref ID --note TEXT` | Record or withdraw your answer to a check only you can confirm |
| `estimate --root <project> --ids FC-0003,PROD-CONFIG` | What re-checking the areas of these findings or controls would cost; starts nothing |
| `redecide --root <project>` | Update the ship decision from your records when no file changed; launches no agent and costs nothing |
| `report --view launch --root <project>`, `launch set --root <project> --id ITEM --status done\|not_needed\|todo [--note TEXT] [--by WHO]` | Pre-launch checklist of things outside the code (support contact, email deliverability, error monitoring, uptime, rollback, on-call, renewals, live payments, analytics consent, store listing); your answers never change the release decision |
| `report --view release-notes --root <project> [--since YYYY-MM-DD]` | What changed in Flight Check's records since the last ready decision (or the date): fixed issues, new open issues, accepted risks, owner confirmations, and the current decision |
| `report --view pr-comment --root <project>` | A short pull request comment: the decision and the issues first seen in the latest check (used by the pull request workflow) |
| `licenses --root <project>` | Dependency license inventory from `package-lock.json`, `node_modules`, `composer.lock`, a project virtual environment, Swift packages downloaded in `.build/checkouts`, and Dart packages in the local pub cache, read offline (Rust, Go, Ruby, and Java are listed as not covered); writes `.flight-check/evidence/licenses.json` and `.md`. Lists copyleft, network copyleft, source-available, and unknown licenses as questions for review, never as conclusions |
| `backend plan --root <project> [--provider supabase]`, `backend analyze --root <project> --dir DIR` | Backend check: write the read-only query and the one command that runs it (sends nothing), then compare the saved answers with the migrations and config offline. See [backend-check.md](backend-check.md) |
| `live plan --root <project> --url URL`, `live analyze --root <project> --dir DIR` | Live check of the deployed site: list the read-only requests (sends nothing), then analyze the saved responses offline. See [live-check.md](live-check.md) |
| `risk accept --id RISK-0001 --reason R --owner O --date YYYY-MM-DD --scope S --compensating-controls C` | Accept a risk; severity does not change |
| `risk update --id RISK-0001 --status MITIGATION_PLANNED`, `risk list`, `risk show --id` | Change or inspect risks |

Links (`--link`) must point at records that exist: `FC-`, `REQ-`, `DEC-`, `RISK-`, `LR-`, `PF-` IDs, or `control:<control id>`.

What only evidence can do:
- A requirement becomes **VERIFIED** only when a finalized audit verifies all of its linked controls with checked evidence and none of its linked findings is still open. "Implemented" never means verified. If a later audit can no longer verify it, it goes back to IMPLEMENTED.
- A risk becomes **MITIGATED** automatically when all of its linked findings are verified fixed or closed, and **REOPENED** when one of them regresses. You can also mark a risk mitigated or resolved yourself, with a note on what changed.

### Legal review queue

Every legal or business question is a legal review item (`LR-0001`) in `registers.json`. A finding with a legal or business classification (other than INFORMATIONAL) gets one automatically, with the audit's questions and evidence references; you can add questions that no finding raised. Statuses: `NEEDS_REVIEW` → `AWAITING_COUNSEL` (or `AWAITING_BUSINESS_DECISION`) → `REVIEWED` → `ACTION_REQUIRED` → `RESOLVED`, or `NOT_APPLICABLE`. Flight Check never marks a question reviewed, resolved, or not applicable; you do, with a note on what you were told or decided. If a finding comes back after its item was closed, the item is reopened for review.

| Command | What it does |
|---|---|
| `legal list [--status S]`, `legal show --id LR-0001` | The queue; when nothing is open it says "Based on the project evidence currently available, no specific legal-review issue has been identified." |
| `legal add --title T --category C --description D --trigger WHAT_RAISED_IT [--question Q] [--jurisdiction J]` | Add a question no finding raised; the jurisdiction is recorded as unknown unless you give one |
| `legal update --id FC-0003 or LR-0001 --status AWAITING_COUNSEL --note "..."` | Record progress |

`/flight-check:legal-packet` builds a packet from findings and, on request, from open items without a finding (`item_ids` in the packet request). It refuses to build an empty packet. The 1.0 command `ledger legal` still works with the old status names and records the matching new status.

### What changed, and what is still current

Each finalized audit records the hashes of the files every conclusion cites, and keeps a list of the project's file hashes on this machine (`.flight-check/manifest.json`, not committed).

`changes --root <project>` compares the files now with the last finalized audit and reports:
- the changed files (only content changes count; timestamps never do);
- the findings, controls, positive controls, profile facts, legal items, and requirements those files support, and which of them now rest on **stale** (changed) or **missing** evidence;
- accepted decisions whose review triggers match the changes;
- the domains to reassess and the domains whose results can be carried forward. A changed file that no rule or stored conclusion explains, an incomplete file list, or a missing manifest (for example in a fresh clone) widens reassessment to every applicable domain;
- whether the latest readiness decision is now historical.

### Status and reports

`/flight-check:status [question]` answers questions such as "what does my project still need?", "what changed since the last audit?", "which requirements are not verified?", "are there legal issues I should review?", or "show me the history of FC-0003" from Flight Check's records. You can also just ask Claude, for example "is my project ready to release?", and it uses this command on its own. It only reads: for an audit, a fix, a packet, or a decision, it tells you which command to run.

The commands behind it, which you can also run directly:

| Command | Shows |
|---|---|
| `status --root <project>` | Readiness (and whether it is historical), what the project is and what is unknown, what changed, the most important open issues, requirements not verified, decisions needing attention, legal questions, and next steps |
| `report --view unblock --root <project>` | Everything between the latest decision and READY, most serious first, with the next step for each |
| `report --view profile\|requirements\|decisions\|risks\|legal\|findings\|evidence\|changes\|readiness --root <project> [--id ID]` | One register or view; `--id` shows one record with its history |
| `report --view summary --root <project> [--format pdf --out NAME.pdf]` | A one-page readiness summary for people who are not developers (see below) |
| `report --view data-map --root <project> [--format pdf --out NAME.pdf]` | The personal data the latest audit found, where it is kept, and who receives it (see below) |

**Data map.** `report --view data-map --root <project>` lists the personal data the latest audit found in the code: what kind of data, what it is used for where the code shows it, where it is stored, and which outside services receive it, with the file and line for each row. The data protection and privacy check builds it during each audit, and Flight Check keeps only rows whose quoted evidence matches the files. `--out NAME.md`, or `--format pdf --out NAME.pdf`, writes a copy to share. You can also ask Claude "what personal data do we collect?". It helps you write or check a privacy notice, or brief a lawyer, but it is a factual inventory that may be incomplete (data handled outside the code is not shown) and is not legal advice.

**Readiness summary to share.** `report --view summary --root <project>` is a one-page summary for people who are not developers, such as a manager, client, or investor: the ship decision in plain words, open issues by area, the most important ones, what was fixed, accepted risks, and questions waiting for legal or business review. `--format pdf --out NAME.pdf` writes it as a one-page PDF (US Letter, or A4 with `--a4`). You can also just ask Claude for "a readiness summary for my manager". It is built from Flight Check's records and is not a certification or legal advice.

Both print Markdown by default; add `--format json` for the documented JSON (see [output-format.md](output-format.md)). `--out NAME.md` (or `NAME.json`) writes the view to `.flight-check/reports/`, which stays on your machine.

### Recorded decisions and the code

When you record a decision with assertions (`decision add ... --assertion "statement the code should satisfy"`), each audit asks the domain agents to check the assertions against the code. A contradiction backed by evidence becomes a finding that names the decision, and the decision is marked `NEEDS_REVIEW` for you to look at. Flight Check never changes or reverses a decision.

Owner applicability overrides (`applicability override`) also steer which agents an audit launches.

### Audits of changes only

`/flight-check:audit --changed` runs `changes` first, then launches only the domain agents for the domains a change can affect; each agent it launches reassesses all of its domains. A change to source code always reassesses application security, authentication, authorization, data protection, and privacy. The inventory always runs again. Every other applicable domain is **carried forward**:
- its coverage is reported as `CARRIED_FORWARD`, labelled "carried forward, not reassessed", with the run that last assessed it;
- its controls keep their last recorded state only while the files they cited are unchanged; a control whose cited file changed or disappeared becomes UNVERIFIED, so a release-critical one blocks as insufficient evidence;
- its open, accepted, or dismissed findings from that assessment still count in the ship decision exactly as before, listed as carried forward;
- a carried-forward control never verifies a requirement for the first time; an earlier verification stands only while its evidence is unchanged.

A domain is carried forward only when the run that wrote the last file list assessed it (or carried it forward itself). A domain that run skipped, for example with `--domains`, is reassessed. If files change while the audit runs, finalize re-checks and stops carrying forward the affected domains; they then count as not assessed. The file list recorded for the next comparison is the one taken when the run started, so such changes are reported again next time. When nothing changed and every applicable domain was assessed, no run is started.

Your triage of a finding: `ledger mark --id FC-0003 --status UNDER_REVIEW|REMEDIATION_PLANNED|FALSE_POSITIVE|SUPERSEDED|OPEN --reason TEXT [--superseded-by FC-0007]`. A finding you mark false positive or superseded that the next audit still reports is shown as such, and the ship decision is at best READY WITH ACCEPTED RISKS; a CRITICAL one still blocks.

A finding that was verified fixed or closed and comes back is a **regression** when it matches by fingerprint, by rule and file, or by the same quoted line; when only the file and the wording match, it is a **possible regression**.

The ship decision also counts the project's records: a release-critical requirement that is not verified by evidence makes the evidence insufficient, a legal item you marked ACTION_REQUIRED blocks release, and an open CRITICAL or HIGH risk in the register (one not represented by findings) blocks it; an accepted CRITICAL risk still blocks.

Commit `project.json`, `registers.json`, `history.jsonl`, and `ledger.json` if your team shares the history. Flight Check writes `.flight-check/.gitignore` so run output, backups, and lock files stay local.

## Continuous integration

The audit itself needs Claude. Teams typically run it before a release and commit the ledger. To gate a pipeline on a finished audit:

```bash
python3 path/to/plugins/flight-check/scripts/flight_check.py gate .flight-check/runs/<run>/audit.final.json --exit-code
```

Exit codes:

| Code | Decision |
|---|---|
| 0 | READY FOR RELEASE |
| 2 | READY WITH ACCEPTED RISKS (use `--allow-accepted-risks` to return 0) |
| 3 | NOT READY — REMEDIATION REQUIRED |
| 4 | BLOCKED — INSUFFICIENT EVIDENCE |
| 5 | BLOCKED — CRITICAL RISK |

### Release check

`release-check` lets a release or deploy workflow depend on Flight Check's decision. It reads only the records committed in `.flight-check/` and the checked-out files, so it needs no Claude and costs nothing to run. It passes only when all of these hold:

- the latest recorded ship decision is READY FOR RELEASE, or READY WITH ACCEPTED RISKS with `--allow-accepted-risks`;
- no record changed after that decision (for example a revoked acceptance or a new risk), and no acceptance it relied on has expired;
- every file git tracks, outside `.flight-check/`, is the same as when that audit started: none added, changed, or deleted;
- the records pass their integrity check (`state check`).

To release with it:

1. Commit, or at least `git add`, every file you will release. Files git does not track are not compared, so a file added before the audit but tracked only afterwards counts as added.
2. Run `/flight-check:audit` (or `--changed`) until the decision is ready.
3. Commit the `.flight-check/` files the audit changed, including `audited-files.json`, and nothing else.
4. Tag the release. A workflow like this one runs the check:

```yaml
# .github/workflows/flight-check-release.yml
name: Flight Check release check
on:
  push:
    tags: ["v*"]
  workflow_dispatch:
permissions:
  contents: read
jobs:
  flight-check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          repository: ARCFrontierSystems/flight-check
          ref: v1.5.0 # the Flight Check release you audit with
          path: .flight-check-tool
          persist-credentials: false
      - run: python3 .flight-check-tool/plugins/flight-check/scripts/flight_check.py release-check --root . --mode require
```

- **Modes.** `--mode require` (the default) exits 1 when the check fails. `--mode warn` reports the same result and exits 0, so you can see it on every release before you let it block. In GitHub Actions, failures also appear as annotations.
- **What it blocks.** A failing check blocks only the jobs that depend on it. Put your publish or deploy job in the same workflow with `needs: flight-check`. A failing check on a tag does not delete the tag or unpublish a release. To see the result on pull requests too, add a `pull_request` trigger with `--mode warn`.
- **Limits.** Line-ending conversion does not count as a change, files over 50 MB are compared by size, and symbolic links and submodules are not compared. The check is a process control, not a security barrier: anyone who can commit can also edit the records. The hash-chained history makes such an edit visible afterwards, but cannot prevent it.

### Findings in GitHub code scanning (SARIF)

`sarif --root .` turns the findings that count against release into SARIF 2.1.0, the format GitHub code scanning reads, so they appear in the repository's Security tab and on pull requests that touch the affected lines. Like the release check, it reads only the committed records, so it needs no Claude. Findings you accepted or dismissed, and findings no longer observed, are left out; a finding that does not point at a file in the checkout is counted in the output but not exported. With `--out flight-check.sarif` it writes the file to `.flight-check/reports/`.

```yaml
# .github/workflows/flight-check-sarif.yml
name: Flight Check findings
on:
  push:
    branches: [main]
permissions:
  contents: read
jobs:
  sarif:
    runs-on: ubuntu-latest
    permissions:
      contents: read
      security-events: write
      pull-requests: write
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          repository: ARCFrontierSystems/flight-check
          ref: v1.5.0 # the Flight Check release you audit with
          path: .flight-check-tool
          persist-credentials: false
      - run: python3 .flight-check-tool/plugins/flight-check/scripts/flight_check.py sarif --root . --out flight-check.sarif
      - uses: github/codeql-action/upload-sarif@<full commit SHA of the current release>
        with:
          sarif_file: .flight-check/reports/flight-check.sarif
          category: flight-check
```

Replace the placeholder with the full commit SHA of the latest `github/codeql-action` release, found on its releases page; if your Actions settings require pinned actions, a version tag such as `@v4` is refused. Code scanning is free for public repositories; private repositories need GitHub Advanced Security. Line numbers come from the audit that last observed each finding, so they can drift as the code changes until the next audit.

### Pull request checks

A workflow can audit what a pull request changes and show the result on the pull request: a summary on the workflow run, findings on the changed lines (through code scanning), and an optional merge block. Unlike the release check and SARIF export, this runs an audit, so it **needs Claude and costs API usage on every run**.

What to know first:
- **Only what changed is checked.** Commit Flight Check's records (`.flight-check/project.json`, `registers.json`, `history.jsonl`, `ledger.json`, `audited-files.json`) after a full audit on your main branch. Each pull request run then reassesses only the areas its changes can affect. Without committed records, every run is a full audit, which costs much more.
- **Cost control.** The workflow below runs only when the pull request has the `flight-check` label, and `--max-budget-usd` caps each run. Remove the label condition only if you want an audit on every push.
- **Secrets and untrusted code.** It needs an Anthropic API key as the repository secret `ANTHROPIC_API_KEY`. It runs only for pull requests from branches in the same repository, never forks, and never uses `pull_request_target`, so code from outside the repository never runs next to the key. The settings file passed with `--settings` turns off the project's own hooks and instruction files and allows only the script commands an audit needs (see [hardened-mode.md](hardened-mode.md) for what each setting does). Anyone who can push a branch can still change the code being audited, so treat the result as a review aid, not a security boundary.
- **Not yet run in GitHub Actions by Flight Check's maintainers.** It uses the same headless settings as Flight Check's own blind evaluations. Try it with the default `--mode warn` before letting it block merges.

```yaml
# .github/workflows/flight-check-pr.yml
name: Flight Check pull request check
on:
  pull_request:
    types: [opened, synchronize, reopened, labeled]
permissions:
  contents: read
jobs:
  flight-check:
    if: github.event.pull_request.head.repo.full_name == github.repository && contains(github.event.pull_request.labels.*.name, 'flight-check')
    runs-on: ubuntu-latest
    timeout-minutes: 60
    permissions:
      contents: read
      security-events: write
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          repository: ARCFrontierSystems/flight-check
          ref: v1.5.0 # the Flight Check release you audit with
          path: .flight-check-tool
          persist-credentials: false
      - name: Move Flight Check out of the audited files
        run: mv .flight-check-tool "$RUNNER_TEMP/flight-check-tool"
      - name: Install Claude Code
        run: npm install -g @anthropic-ai/claude-code@2.1.289
      - name: Audit what changed
        env:
          ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
        run: |
          PLUGIN="$RUNNER_TEMP/flight-check-tool/plugins/flight-check"
          python3 "$PLUGIN/scripts/flight_check.py" settings --root . --max-audit-usd 0
          python3 - "$PLUGIN" "$PWD" "$RUNNER_TEMP/flight-check-settings.json" <<'PY'
          import json, sys
          plugin, root, out = sys.argv[1:]
          script = plugin + "/scripts/flight_check.py"
          json.dump({
              "permissions": {
                  "allow": ["Bash(python3 %s %s *)" % (script, s) for s in ("init-run", "validate", "save-reply", "finalize", "render", "report")]
                           + ["Edit(/%s/.flight-check/runs/**)" % root],
                  "deny": ["WebFetch", "WebSearch", "Edit(/%s/.flight-check/ledger.json)" % root, "Bash(python3 %s ledger *)" % script],
              },
              "claudeMdExcludes": [root + "/**/CLAUDE.md", root + "/**/CLAUDE.local.md", root + "/**/AGENTS.md"],
              "disableSkillShellExecution": True,
              "disableAllHooks": True,
              "autoMemoryEnabled": False,
          }, open(out, "w"))
          PY
          claude -p "/flight-check:audit" --plugin-dir "$PLUGIN" \
            --settings "$RUNNER_TEMP/flight-check-settings.json" \
            --permission-mode dontAsk --tools "Read,Write,Agent,Bash,Glob,Grep" \
            --strict-mcp-config --no-session-persistence --max-budget-usd 15
      - name: Summary on the workflow run
        if: always()
        run: python3 "$RUNNER_TEMP/flight-check-tool/plugins/flight-check/scripts/flight_check.py" report --view summary --root . >> "$GITHUB_STEP_SUMMARY"
      - name: Comment on the pull request
        if: always()
        env:
          GH_TOKEN: ${{ github.token }}
          PR: ${{ github.event.pull_request.number }}
        run: |
          python3 "$RUNNER_TEMP/flight-check-tool/plugins/flight-check/scripts/flight_check.py" report --view pr-comment --root . > "$RUNNER_TEMP/flight-check-comment.md" || exit 0
          id=$(gh api "repos/$GITHUB_REPOSITORY/issues/$PR/comments?per_page=100" --jq '[.[] | select(.body | startswith("<!-- flight-check-pr-comment -->"))][0].id // empty')
          if [ -n "$id" ]; then
            gh api -X PATCH "repos/$GITHUB_REPOSITORY/issues/comments/$id" -F body=@"$RUNNER_TEMP/flight-check-comment.md"
          else
            gh api "repos/$GITHUB_REPOSITORY/issues/$PR/comments" -F body=@"$RUNNER_TEMP/flight-check-comment.md"
          fi
      - name: Findings for code scanning
        if: always()
        run: python3 "$RUNNER_TEMP/flight-check-tool/plugins/flight-check/scripts/flight_check.py" sarif --root . --out flight-check.sarif
      - uses: github/codeql-action/upload-sarif@<full commit SHA of the current release>
        if: always()
        with:
          sarif_file: .flight-check/reports/flight-check.sarif
          category: flight-check-pr
      - name: Ship decision
        run: python3 "$RUNNER_TEMP/flight-check-tool/plugins/flight-check/scripts/flight_check.py" release-check --root . --mode warn
```

- **The pull request comment.** One comment with the release decision and the issues first seen in this check, updated on each push instead of adding a new one. Remove that step and `pull-requests: write` if you do not want it.
- **Blocking merges.** Change the last step to `--mode require` and make the `flight-check` job a required status check in your branch protection rules. A blocked pull request shows why in the workflow summary.
- **Keeping the result.** The audit's records change only on the runner. To keep them, commit the updated `.flight-check/` files from a local audit before merging, as described under [Release check](#release-check).
- Replace the `upload-sarif` placeholder as described under [Findings in GitHub code scanning](#findings-in-github-code-scanning-sarif); remove those two steps if you do not use code scanning.


To run an audit headlessly, use `claude -p "/flight-check:audit"` with `--plugin-dir`, `--permission-mode dontAsk`, and a settings file that allows Flight Check's script and writes to `.flight-check/`. See [hardened-mode.md](hardened-mode.md) for a complete example.
