# context-collector

A Claude Code plugin (and optional Codex notifier) that keeps a **local, redacted log** of
the user's prompts, replies and tool calls, honoring a per-folder ignore list. Nothing
leaves the machine. Public repository: https://github.com/mapolin/context-collector

## Layout

- `scripts/collector.py` - hook entry point and management CLI (`ignore`, `status`, `prune`, `clear`, `exclude`, `view`)
- `scripts/view.py` - builds the self-contained HTML viewer
- `scripts/codex_install.py` - installs/uninstalls the Codex `notify` chain
- `commands/` - slash commands (`view`, `clear`, `exclude`), namespaced `/context-collector:<name>`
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

## Rules that must not be broken

- **Standard library only, Python 3.8+.** No third-party dependencies.
- **Hook mode never prints to stdout and always exits 0.** A collector bug must not block or
  alter a user's session. Management commands may print and may exit non-zero on bad usage.
- **Redact before writing.** Everything stored goes through `clean()`/`redact()`. Tool
  *output* is never stored. Redaction is best-effort; do not claim it is a guarantee.
- **Privacy defaults:** data dir mode `700`, files mode `600` (log files, state, `view.html`,
  `excluded-sessions.txt`). The viewer HTML must stay network-free (CSP `default-src 'none'`)
  and must insert logged text with `textContent`, never `innerHTML`.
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
