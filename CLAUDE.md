# context-collector

A Claude Code plugin (and optional Codex notifier) that keeps a **local, redacted log** of
the user's prompts, replies and tool calls, honoring a per-folder ignore list. Nothing
leaves the machine. Public repository: https://github.com/mapolin/context-collector

## Layout

- `scripts/collector.py` - hook entry point and management CLI (`ignore`, `status`, `prune`, `clear`, `exclude`, `view`)
- `scripts/view.py` - builds the self-contained HTML viewer
- `scripts/codex_install.py` - installs/uninstalls the Codex `notify` chain
- `commands/` - slash commands (`view`, `clear`, `exclude`), namespaced `/context-collector:<name>`.
  They are only a fallback: the `--intercept` hook in `collector.py` runs them with no model turn
- `hooks/hooks.json` - registers the collector for SessionStart, UserPromptSubmit, PostToolUse, Stop, SessionEnd
- `.claude-plugin/` - `plugin.json` and `marketplace.json` (one repo is both plugin and marketplace)
- `tests/test_collector.py` - the whole test suite

## Commands

```bash
python3 -m unittest discover -s tests -v     # run tests (must stay green)
python3 -W error -m unittest discover -s tests   # also catches unclosed files
claude --plugin-dir "$PWD"                   # try the plugin from this folder
```

After editing, run `/reload-plugins` in a session. Bump `version` in `plugin.json` when
releasing. Hooks are read at session start, so start a new session to test hook changes.

## Goals

Private by default, **no token cost**, invisible to the session, zero dependencies.

## Token cost (a core requirement)

The plugin must not make Claude spend tokens. Concretely:

- Event hooks never print to stdout/stderr into the conversation and never call a model.
- Management commands run through the `--intercept` hook (prompt is blocked, output shown to
  the user), so they cost no model turn. The `commands/*.md` files exist only as a fallback.
- Always-on cost (command descriptions listed in every session) must stay small: keep the
  descriptions to one short sentence and add no new commands, skills, agents or MCP servers
  without a reason. Current budget: about 70 tokens; do not let it exceed ~100.
- Check it after any change that touches `commands/`, `hooks/` or `plugin.json`:
  `claude plugin details context-collector@context-collector-marketplace` and report the
  "Always-on" figure in the pull request.

## Rules that must not be broken

- **Standard library only, Python 3.8+.** No third-party dependencies. **Cross-platform** (macOS,
  Linux, Windows): open text files with explicit UTF-8 (`uopen`), read hook JSON via `read_stdin()`,
  use `os.sep`/`normcase` for paths, no `fcntl`/POSIX-only calls, and start hooks through
  `scripts/run.sh` (not a bare `python3`). Keep `*.sh` on LF line endings (`.gitattributes`).
- **Hook mode never prints to stdout and always exits 0.** The one exception is `--intercept`,
  which prints a block decision only for `/context-collector:*` prompts and nothing otherwise.
  Event hooks: A collector bug must not block or
  alter a user's session. Management commands may print and may exit non-zero on bad usage.
- **Redact before writing.** Everything stored goes through `clean()`/`redact()`. Tool
  *output* is never stored. Redaction is best-effort; do not claim it is a guarantee.
- **Privacy defaults:** data dir mode `700`, files mode `600` (log files, state, `view.html`,
  `excluded-sessions.txt`). The viewer HTML must stay network-free (CSP `default-src 'none'`)
  and must insert logged text with `textContent`, never `innerHTML`.
- **The only file outside our folder we edit** is Claude's `settings.json`, and only to remove
  hook entries running the legacy `context-collector.py` (`remove_legacy_hooks`, on SessionStart and
  `migrate`). Keep a backup, preserve the file mode, touch nothing else, and never fail the session.
- **Ignore list and excluded sessions win.** Never log, stash state for, or display events
  from ignored folders or excluded sessions.
- **Destructive commands default to a dry run.** `clear` deletes only with `--yes`/`--force`.
- Empty sessions (start/end only) are not logged; `SessionStart` is held in `state/` until
  the session has content.

## Security and publishing

This repo is public. Never commit tokens, keys, passwords, env files, real log data, or
personal/work details. The `data/`, `events-*.jsonl` patterns are in `.gitignore`. Test
fixtures must use obviously fake secrets. Commits are authored as `mapolin` with the
GitHub noreply address (set repo-locally). Check `git diff --cached` before every commit.

The GitHub CLI token currently lacks the `workflow` scope, so `.github/workflows/test.yml`
is intentionally untracked; do not try to push it until the scope is added.

## Style

Keep the code small and plain. Add a test with each behavior change. Update `README.md`
when a command, flag or stored field changes. Contribution rules for humans live in
`CONTRIBUTING.md`; keep it consistent with this file.
