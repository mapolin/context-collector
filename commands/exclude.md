---
description: Stop logging the current session and remove what was already logged for it
allowed-tools: Bash(python3:*)
disable-model-invocation: true
---

Run exactly this command, then reply with only its one-line output.

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/collector.py" exclude "${CLAUDE_SESSION_ID}"
```
