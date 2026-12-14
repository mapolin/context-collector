#!/usr/bin/env python3
"""Install or remove the Codex side of claude-context-collector.

Codex has a single `notify = [...]` setting in ~/.codex/config.toml. This
installer points it at the collector and remembers whatever notifier was set
before, so the collector logs the turn and then runs the old notifier with the
same payload. `uninstall` restores the original setting.

  python3 codex_install.py install   [--config PATH]
  python3 codex_install.py uninstall [--config PATH]

The collector is copied to <home>/bin/collector.py so the setting keeps
working after the plugin is updated or moved. Standard library only.
"""
import argparse
import json
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser(os.environ.get("CONTEXT_COLLECTOR_HOME") or "~/.claude/context-collector")
NOTIFY_RE = re.compile(r"^notify\s*=\s*(\[.*?\])\s*$", re.S | re.M)


def parse_array(text):
    # TOML basic-string arrays are valid JSON for the common case.
    try:
        return json.loads(text)
    except ValueError:
        return json.loads(text.replace("'", '"'))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["install", "uninstall"])
    ap.add_argument("--config", default=os.path.expanduser("~/.codex/config.toml"))
    args = ap.parse_args()

    if not os.path.exists(args.config):
        sys.exit("Codex config not found: %s" % args.config)
    with open(args.config, encoding="utf-8") as f:
        text = f.read()
    m = NOTIFY_RE.search(text)
    current = parse_array(m.group(1)) if m else None

    bin_dir = os.path.join(HOME, "bin")
    installed = os.path.join(bin_dir, "collector.py")
    ours = [sys.executable or "python3", installed, "--source", "codex"]
    chain_path = os.path.join(HOME, "codex-chain.json")

    if args.action == "install":
        if current == ours:
            print("already installed")
            return
        os.makedirs(bin_dir, mode=0o700, exist_ok=True)
        shutil.copy2(os.path.join(HERE, "collector.py"), installed)
        backup = args.config + ".bak-context-collector"
        if not os.path.exists(backup):
            shutil.copy2(args.config, backup)
        with open(chain_path, "w", encoding="utf-8") as f:
            json.dump(current or [], f)
        line = "notify = " + json.dumps(ours)
        text = NOTIFY_RE.sub(lambda _: line, text, count=1) if m else line + "\n" + text
        with open(args.config, "w", encoding="utf-8") as f:
            f.write(text)
        print("installed. previous notifier %s" % ("kept and chained" if current else "was none"))
        print("backup: " + backup)
    else:
        if current != ours:
            print("collector is not the active notifier; nothing to do")
            return
        previous = []
        try:
            with open(chain_path, encoding="utf-8") as f:
                previous = json.load(f)
        except OSError:
            pass
        if previous:
            text = NOTIFY_RE.sub(lambda _: "notify = " + json.dumps(previous), text, count=1)
        else:
            text = NOTIFY_RE.sub("", text, count=1).lstrip("\n")
        with open(args.config, "w", encoding="utf-8") as f:
            f.write(text)
        print("uninstalled; previous notifier restored" if previous else "uninstalled")


if __name__ == "__main__":
    main()
