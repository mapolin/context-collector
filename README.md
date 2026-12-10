<p align="center"><img src="assets/icon.svg" width="96" alt="context-collector icon"></p>

# context-collector

A Claude Code plugin that quietly keeps a **local, redacted log** of what you do in
Claude Code (CLI and desktop app) and, optionally, Codex — and stays out of the
folders you tell it to ignore.

Everything stays on your machine. Nothing is sent anywhere.

## Install

```text
/plugin marketplace add mapolin/context-collector
/plugin install context-collector@context-collector-marketplace
```

Start a new session afterwards; hooks are read at session start.

### Codex (optional)

Codex has no plugin hooks, only a single `notify` command, so it is wired up by a
small installer that chains to whatever notifier you already had:

```bash
python3 scripts/codex_install.py install     # backs up ~/.codex/config.toml first
python3 scripts/codex_install.py uninstall   # restores your previous notifier
```

If you installed through the marketplace, the script is in
`~/.claude/plugins/marketplaces/context-collector-marketplace/scripts/`.

## What is recorded

One JSON line per event in `~/.claude/context-collector/data/events-YYYY-MM-DD.jsonl`
(directory mode 700, files mode 600):

| Field | Notes |
|---|---|
| `ts`, `source`, `event`, `session_id` | `source` is `claude` or `codex` |
| `cwd`, `git_root`, `git_branch` | where the work happened |
| `prompt` | your prompt, up to 4000 characters |
| `assistant_summary` | final reply of a turn, up to 4000 characters |
| `tool`, `tool_input` | tool name plus file path / command / pattern / URL (500 chars each). **Tool output is never stored.** |

Claude events: `SessionStart`, `UserPromptSubmit`, `PostToolUse`, `Stop`, `SessionEnd`.
Codex events: one per finished turn (no per-tool detail).

### Redaction

Before anything is written, these are replaced with `[REDACTED…]`: private keys, AWS
keys, `sk-…` API keys, GitHub and Slack tokens, bearer tokens, JWTs, and values after
`password=`, `token=`, `secret=`, `api_key=`, `authorization:` and similar.

This is best-effort pattern matching, **not a guarantee**. Prompts can contain anything;
use the ignore list for folders that should never be logged.

## Ignoring folders

A folder on the list, and everything below it, is never logged.

```bash
C=~/.claude/plugins/marketplaces/context-collector-marketplace/scripts/collector.py
python3 "$C" ignore add ~/work/secret-project
python3 "$C" ignore add            # no path = the current directory
python3 "$C" ignore remove ~/work/secret-project
python3 "$C" ignore list
python3 "$C" status
```

Or edit `~/.claude/context-collector/ignored-folders.txt` directly (one path per line,
`#` comments, `~` and `$VARS` expanded, symlinks resolved). The file is re-read on every
event, so changes apply immediately — even in running sessions.

## Settings

| Variable | Effect |
|---|---|
| `CONTEXT_COLLECTOR_HOME` | Where config and data live (default `~/.claude/context-collector`) |
| `CONTEXT_COLLECTOR_DISABLE=1` | Collect nothing in this process tree |
| `CONTEXT_COLLECTOR_RETENTION_DAYS=N` | Delete daily files older than N days at each session start |

Delete old data any time with `python3 "$C" prune 30` or by removing the `data/` folder.

## Design notes

- Hooks are registered `async`, so they never slow a prompt or a tool call.
- The collector never writes to stdout and always exits 0; a bug in it cannot block or
  alter a session.
- Standard library only, Python 3.8+.

## Uninstall

```text
/plugin uninstall context-collector@context-collector-marketplace
```

```bash
python3 scripts/codex_install.py uninstall     # if you installed the Codex part
rm -rf ~/.claude/context-collector             # to delete the collected data
```

## Development

```bash
python3 -m unittest discover -s tests -v
```

## Privacy and responsibility

This tool records your own prompts and replies. If you use it on a work machine, check
your employer's policy first, and never share or commit the data directory — it is
yours, and it can contain business-sensitive text even after redaction.

## License

MIT
