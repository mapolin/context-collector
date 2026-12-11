---
description: Open an interactive, searchable view of your collected context log in the browser
argument-hint: "[--since 7d|YYYY-MM-DD]"
allowed-tools: Bash(python3:*)
disable-model-invocation: true
---

Fallback only: the plugin's UserPromptSubmit hook normally runs this command itself, without a model turn.

Run exactly this command, then reply with only its one-line output (file path, event and session counts) and a note that the page opened in the default browser. Do not read or summarize the file's contents.

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/collector.py" view $ARGUMENTS
```
