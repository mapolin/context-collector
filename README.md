<p align="center"><img src="assets/icon.svg" width="96" alt="EUnfold icon"><br><strong>EUnfold</strong></p>

# context-collector

A Claude Code plugin that quietly keeps a **local, redacted log** of what you do in
Claude Code (CLI and desktop app) and, optionally, Codex — and stays out of the
folders you tell it to ignore.

Everything stays on your machine. Nothing is sent anywhere.

## Goals

1. **Private by default** - local only, redacted before writing, owner-only file permissions,
   per-folder ignore list.
2. **No token cost** - collecting never involves the model. Hooks are plain scripts, they
   print nothing into the conversation, and the management commands run from a hook with
   no model turn. The only standing cost is the command descriptions, about 70 tokens per
   session (check with `claude plugin details context-collector@context-collector-marketplace`).
3. **Invisible** - async hooks, never blocks or alters a session, always exits 0.
4. **Zero dependencies** - Python 3.8+ standard library only.

## How it works

![Architecture](docs/architecture.svg)

## Screenshots

The viewer, opened with `/context-collector:view` (screenshots use made-up demo data):

![Session list and detail](docs/ui-overview.png)

Searching, with the tool calls of a session expanded:

![Search and tool calls](docs/ui-search.png)

On a phone (the saved page opens as a list, then a full-screen session with a Back button):

![Phone layout](docs/ui-mobile.png)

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

Sessions that are opened and closed without a prompt, reply or tool call are not logged:
`SessionStart` is held in `~/.claude/context-collector/state/` until the session produces
something, and `SessionEnd` is only written for sessions that were logged.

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

## Commands run without the model

`/context-collector:view`, `:clear` and `:exclude` are intercepted by a `UserPromptSubmit`
hook that runs the script directly and shows you the output, so **they use no tokens** and
never reach the model. Typing them also keeps them out of the log. If the hook ever does
not fire (for example the plugin was just installed and the session predates it), the
prompt falls back to a small command file that has Claude run the same script. `clear`
without `--force` is a dry run that tells you the exact command to delete.

## Viewing the log

```text
/context-collector:view                 # everything
/context-collector:view --since 7d      # last 7 days (or --since 2026-12-01)
```

Builds a single self-contained HTML page and opens it in your browser. The page makes no
network requests (its content policy blocks them), is written to
`~/.claude/context-collector/view.html` (mode 600) and contains your logged text, so don't
share it. Folders added to the ignore list after logging are left out. Without Claude Code:
`python3 scripts/collector.py view [--since 7d] [--out FILE] [--no-open]`.

- **Browse and search:** sessions grouped by folder and branch, free-text search, filters for
  source, folder, branch and dates, and empty sessions hidden by default.
- **Export:** **Copy Markdown** or **Download .md** for the selected session or everything shown.
- **Phones and small windows:** a single-column layout with a Back button, a **Filters** toggle,
  large touch targets and safe-area support, so the saved page is comfortable to read on a phone.
- **Deleting sessions:** **Copy delete command** puts a
  `/context-collector:clear --session ID … --force` command on your clipboard for you to run.
  In Chromium browsers (Chrome, Edge, Brave) the page can also delete directly, see below.

### Deleting from the page

Browsers can't let a page touch your files without your say-so, so this is opt-in:

1. Click **Enable delete…**. The page shows the data folder, `~/.claude/context-collector`,
   and copies its path (browsers can't open a hidden folder like `~/.claude` by default:
   on macOS press ⌘⇧G in the dialog and paste; on Windows paste into the address bar).
2. Pick the folder and allow edits when the browser asks.
3. Use **Delete session** or **Delete shown**. It asks for confirmation, rewrites the day
   files without those sessions and removes their state files and `view.html`.

The folder choice is remembered in the browser (IndexedDB). After a reload the first click or
keypress asks the browser to allow edits again (browsers never allow asking without a user
action), or click **Re-enable delete**. Firefox and Safari don't support this and keep the
copy buttons. Rewritten day files may lose their `600` mode (the folder stays `700`);
`clear` keeps it.

## Platforms

macOS, Linux and Windows. You need Python 3.8+ on your PATH as `python3`, `python` or `py`
(the hooks start through `scripts/run.sh`, which tries them in that order), and on Windows
Git for Windows, which Claude Code already requires. If no Python is found the hooks do
nothing and never break a session. Windows is untested by the author: please report problems
(without pasting log contents). In the viewer's folder dialog, on Windows paste the full path
into the address bar (the page copies it); on macOS press ⌘⇧G first.

## Upgrading from the standalone hook

If you used an earlier standalone `context-collector.py` registered in `~/.claude/settings.json`,
it would log every event twice and ignore newer rules (excluded sessions, our own commands).
On each Claude session start the plugin removes those entries (only hooks whose command is
`context-collector.py`; everything else is untouched) and keeps a one-time backup at
`settings.json.context-collector.bak`. To do it by hand: `python3 scripts/collector.py migrate`.
The old script file itself is left in place.

## Excluding a session and clearing data

```text
/context-collector:exclude              # stop logging the current session and remove what it already logged
/context-collector:clear                # delete ALL collected data (asks to confirm first)
/context-collector:clear --empty-only   # only strip start/end events of sessions with no content
/context-collector:clear --session ID   # delete one session (repeat --session for several)
```

`exclude` records the session id in `~/.claude/context-collector/excluded-sessions.txt`.
If the current session can't be identified it falls back to the most recently active
session in the current folder; you can also pass an id:
`python3 scripts/collector.py exclude SESSION_ID`.
`clear` is a dry run unless `--yes` is passed on the command line. `--force` (same as `--yes`) also makes the slash command skip its confirmation question: `/context-collector:clear --force` deletes immediately.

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
