# Contributing to context-collector

Thanks for helping out. This plugin records people's prompts and replies, so the bar for
privacy and safety is higher than for a typical small tool. Please read the rules below.

## Getting started

```bash
git clone https://github.com/mapolin/context-collector.git
cd context-collector
python3 -m unittest discover -s tests -v     # all tests must pass
claude --plugin-dir "$PWD"                   # try the plugin from your checkout
```

Python 3.8 or newer. There are no dependencies to install, and none may be added: the
collector uses the standard library only.

After editing, run `/reload-plugins` in a session. Hooks are read at session start, so
start a new session to test hook changes. Use a throwaway data folder when experimenting so
you don't mix test events into your real log:

```bash
export CONTEXT_COLLECTOR_HOME="$(mktemp -d)"
```

## Making a change

1. Open an issue first for anything larger than a small fix, so we can agree on the approach.
2. Fork the repo and create a branch from `main`.
3. Keep the change focused: one behavior change per pull request.
4. **Add or update tests** in `tests/test_collector.py`. Bug fixes need a test that fails
   without the fix.
5. Update `README.md` if a command, flag, setting or stored field changes.
6. Run the tests, also with `python3 -W error -m unittest discover -s tests` to catch
   unclosed files, then open a pull request describing what changed and why.

## Rules that must not be broken

- **Standard library only, Python 3.8+, and it must work on macOS, Linux and Windows** (explicit UTF-8,
  `os.sep` for paths, hooks start via `scripts/run.sh`).
- **Hook mode never prints to stdout and always exits 0** (the `--intercept` mode prints a
  block decision only for our own `/context-collector:*` commands). A collector bug must never block
  or alter someone's Claude Code session.
- **Redact before writing.** Everything stored goes through `clean()` / `redact()`. Tool
  output is never stored. New secret patterns are welcome; add a test for each.
- **Keep data private.** Data directory mode `700`, files mode `600`. The HTML viewer must
  make no network requests and must insert logged text with `textContent`, never `innerHTML`.
- **The ignore list and excluded sessions always win.**
- **Destructive commands default to a dry run.**
- **Nothing leaves the machine.** No telemetry, uploads or network calls.
- **No token cost.** The plugin must never make the model do work. Don't print from event
  hooks, don't add commands, skills, agents or MCP servers casually (their descriptions are
  loaded into every session), and keep descriptions to one short sentence. Run
  `claude plugin details context-collector@context-collector-marketplace` and state the
  "Always-on" figure in your pull request; it is currently about 70 tokens and should stay
  under ~100.

## Never commit

Tokens, API keys, passwords, `.env` files, real log data (`events-*.jsonl`, `data/`,
`view.html`), or personal or employer details. Test fixtures must use obviously fake
secrets. Check `git diff --cached` before every commit.

## Commit and PR style

- Short imperative subject line ("Add --force to clear"), details in the body if needed.
- Explain the reason for the change, not only the mechanics.
- Keep unrelated formatting or refactoring out of the diff.

## Reporting problems

Open an issue with your OS, Python version, Claude Code version and the steps to
reproduce. **Do not paste log contents or anything from your data folder** - it can hold
sensitive text even after redaction. For a security problem, don't post details in a public
issue: open an issue asking for a private way to report it, and the maintainer will follow up.

## License

By contributing you agree that your work is released under the project's [MIT license](LICENSE).
