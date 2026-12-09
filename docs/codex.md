# Flight Check in OpenAI Codex

Flight Check also installs as an OpenAI Codex plugin. Codex support is **new and not yet measured**: the accuracy and usage figures elsewhere in these docs were measured in Claude Code only. Claude Code remains the primary, tested host.

## Install

```bash
codex plugin marketplace add ARCFrontierSystems/flight-check
```

Then open `/plugins` in the Codex CLI and install **Flight Check**. Codex needs Python 3.9 or newer available as `python3`, as Claude Code does.

## Use

Codex lists Flight Check's skills under `/skills`; you can also mention one with `$`, for example `$audit` or `$status`. Like in Claude Code, `start`, `status`, `fix`, and `legal-packet` may start when you ask in plain words ("is my project ready to release?"); `audit`, `remediate`, `track`, and `watch` start only when you name them.

## Recommended: run audits read-only

Start Codex with a read-only sandbox for audits:

```bash
codex --sandbox read-only
```

Flight Check still needs to save its own records under `.flight-check/`. In a read-only sandbox Codex asks you before each of those saves; approve them only when the command runs Flight Check's bundled `flight_check.py`. If you run an audit without a read-only sandbox, Flight Check says so once before it starts its checking agents.

## How Codex differs from Claude Code

| | Claude Code | Codex |
| --- | --- | --- |
| Checking agents | Read-only by their own settings (Read, Grep, Glob) | Instructed not to change files, but Codex runs them with your session's sandbox and approvals. Use a read-only sandbox to enforce it. |
| Pre-approved commands | Each skill pre-approves only the script commands it needs | Codex ignores skill tool lists; it may ask you to approve each command, depending on your approval settings |
| Watch mode hooks | Run after Edit or Write | Run after `apply_patch`; Codex asks you to trust the plugin's hooks first (`/hooks`) |
| Usage and accuracy | Measured | Not yet measured |

Flight Check never asks you to work around a Codex approval or sandbox, and it makes no network connections in either host.

Flight Check reports findings for you to review. It does not certify security or legal compliance and is not legal advice.
