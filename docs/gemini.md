# Flight Check in Gemini CLI

Flight Check also installs as a Gemini CLI extension. Gemini CLI support is **new and has not been run yet**: its accuracy and usage in Gemini CLI are not measured. The figures elsewhere in these docs were measured in Claude Code, which remains the primary host. If you try it, please report what happens.

Gemini CLI needs Python 3.9 or newer available as `python3`, as Claude Code does.

## Install

```bash
gemini extensions install https://github.com/ARCFrontierSystems/flight-check
```

Gemini CLI installs the extension archive attached to the latest Flight Check release (releases from 1.2.0 on carry it). Restart Gemini CLI afterwards. Update with `gemini extensions update flight-check`.

To try a version that is not released yet, build the extension from a clone and install that folder:

```bash
git clone https://github.com/ARCFrontierSystems/flight-check
python3 flight-check/tools/build_gemini.py --out ~/flight-check-gemini
gemini extensions install ~/flight-check-gemini
```

## Use

Ask for a skill by name, for example "use the Flight Check audit skill" or "use the Flight Check status skill: is my project ready to release?". The skills are the same as in Claude Code: `audit`, `status`, `fix`, `remediate`, `track`, `legal-packet`, `start`, and `watch`.

Keep Gemini CLI's default approval mode for audits (not yolo or auto-edit), and approve only commands that run Flight Check's bundled `flight_check.py` and saves inside `.flight-check/`.

## How Gemini CLI differs from Claude Code

| | Claude Code | Gemini CLI |
| --- | --- | --- |
| Checking agents | Read-only (Read, Grep, Glob) | Read-only Gemini subagents (`read_file`, `grep_search`, `glob`, `list_directory`), named `flight-check-<name>`; they use your session's model |
| Pre-approved commands | Each skill pre-approves only the script commands it needs | Gemini CLI ignores skill tool lists and may ask you to approve each command |
| Watch mode | Runs after Edit or Write | Runs after `write_file` or `replace`; Gemini CLI asks for your consent to the extension's hooks when you install or update it |
| Usage and accuracy | Measured | Not yet run or measured |

Flight Check never asks you to work around an approval, and it makes no network connections in any host.

Flight Check reports findings for you to review. It does not certify security or legal compliance and is not legal advice.
