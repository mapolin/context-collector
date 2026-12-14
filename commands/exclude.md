---
description: Stop logging the current session and remove what was already logged for it
allowed-tools: Bash(sh:*)
disable-model-invocation: true
---

Fallback only: the plugin's UserPromptSubmit hook normally runs this command itself, without a model turn.

Run exactly this command, then reply with only its one-line output.

```bash
sh "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" exclude "${CLAUDE_SESSION_ID}"
```
