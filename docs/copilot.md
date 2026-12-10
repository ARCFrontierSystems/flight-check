# Flight Check in GitHub Copilot CLI

Flight Check also installs as a GitHub Copilot CLI plugin. Copilot CLI support is **new and has not been run yet**: Flight Check uses the portable Agent Plugins format that Copilot CLI reads, but nobody has tried it there. Its accuracy and usage in Copilot CLI are not measured; the figures elsewhere in these docs were measured in Claude Code, which remains the primary host. If you try it, please report what happens.

Copilot CLI needs Python 3.9 or newer available as `python3`, as Claude Code does.

## Install

```bash
copilot plugin marketplace add ARCFrontierSystems/flight-check
copilot plugin install flight-check@arc-frontier-systems
```

Start a new Copilot CLI session, then check that the skills loaded with `/skills list`.

## Use

Ask for a skill by name, for example "use the Flight Check audit skill" or "use the Flight Check status skill: is my project ready to release?". The skills are the same as in Claude Code: `audit`, `status`, `fix`, `remediate`, `track`, `legal-packet`, `start`, and `watch`.

## Run audits with nothing approved automatically

Copilot CLI cannot lock Flight Check's checking agents to read-only. For audits:
- do not use `--allow-all`, `--yolo`, or `/yolo`, and do not save approvals for file edits;
- approve only commands that run Flight Check's bundled `flight_check.py`, and saves inside `.flight-check/`.

If edits are approved automatically when an audit starts its checking agents, Flight Check says so once.

## How Copilot CLI differs from Claude Code

| | Claude Code | Copilot CLI |
| --- | --- | --- |
| Checking agents | Read-only by their own settings (Read, Grep, Glob) | Instructed not to change files, but they run with your session's permissions. Keep approvals manual. |
| Pre-approved commands | Each skill pre-approves only the script commands it needs | Copilot CLI ignores skill tool lists and may ask you to approve each command |
| Watch mode | Warns after edits through hooks | Not available: the plugin's hooks are not loaded in Copilot CLI |
| Usage and accuracy | Measured | Not yet run or measured |

Flight Check never asks you to work around an approval, and it makes no network connections in any host.

Flight Check reports findings for you to review. It does not certify security or legal compliance and is not legal advice.
