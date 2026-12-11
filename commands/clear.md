---
description: Delete collected context data (all of it, or only empty sessions)
argument-hint: "[--empty-only|--session ID] [--force]"
allowed-tools: Bash(python3:*)
disable-model-invocation: true
---

Fallback only: the plugin's UserPromptSubmit hook normally runs this command itself, without a model turn.

Deleting is irreversible.

If the arguments below contain `--force`, the user has already confirmed: run the command once as written, with no dry run and no question, and report its one-line output.

Otherwise do it in two steps:

1. Run this dry run and show the user its one-line output:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/collector.py" clear $ARGUMENTS
```

2. Ask the user to confirm. Only if they clearly say yes, run the same command again with `--yes` appended and report its output. If they decline or do not answer, stop and delete nothing.

Arguments: $ARGUMENTS
