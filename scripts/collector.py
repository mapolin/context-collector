#!/usr/bin/env python3
"""claude-context-collector: background context log for Claude Code and Codex.

Hook mode (Claude Code):   hook JSON on stdin, no arguments.
Codex notify mode:         collector.py --source codex '<json payload>'
Management commands:       collector.py ignore add|remove|list [PATH]
                           collector.py status
                           collector.py prune DAYS

Appends one redacted JSON line per event to <home>/data/events-YYYY-MM-DD.jsonl
and does nothing when the working directory is inside an ignored folder
(<home>/ignored-folders.txt). Event handling never prints to stdout and never
fails the caller: every error exits 0.

<home> is $CONTEXT_COLLECTOR_HOME or ~/.claude/context-collector.
Set CONTEXT_COLLECTOR_DISABLE=1 to switch collection off for a process tree.
Python 3.8+, standard library only.
"""
import datetime
import glob
import json
import os
import re
import subprocess
import sys

PROMPT_MAX = 4000
FIELD_MAX = 500


def home_dir():
    return os.path.expanduser(
        os.environ.get("CONTEXT_COLLECTOR_HOME") or "~/.claude/context-collector"
    )


def ignore_file():
    return os.path.join(home_dir(), "ignored-folders.txt")


def data_dir():
    return os.path.join(home_dir(), "data")


def chain_file():
    return os.path.join(home_dir(), "codex-chain.json")


SECRET_PATTERNS = [
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S), "[REDACTED_PRIVATE_KEY]"),
    (re.compile(r"\b(AKIA|ASIA)[0-9A-Z]{16}\b"), "[REDACTED_AWS_KEY]"),
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b"), "[REDACTED_GH_TOKEN]"),
    (re.compile(r"\bxox[abprs]-[A-Za-z0-9\-]{10,}\b"), "[REDACTED_SLACK_TOKEN]"),
    (re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._\-]{16,}"), "Bearer [REDACTED]"),
    (re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\b"), "[REDACTED_JWT]"),
    (re.compile(r"(?i)\b(password|passwd|secret|token|api[_-]?key|authorization)\b(\s*[:=]\s*)(\S+)"), r"\1\2[REDACTED]"),
]


def redact(text):
    if not isinstance(text, str):
        return text
    for pat, repl in SECRET_PATTERNS:
        text = pat.sub(repl, text)
    return text


def clip(text, n):
    if not isinstance(text, str):
        return text
    return text if len(text) <= n else text[:n] + "...[+%d chars]" % (len(text) - n)


def clean(text, n=FIELD_MAX):
    return clip(redact(text), n)


# ---------------------------------------------------------------- ignore list

def _normalize(path):
    return os.path.realpath(os.path.expanduser(os.path.expandvars(path))).rstrip("/") or "/"


def load_ignored():
    paths = []
    try:
        with open(ignore_file()) as f:
            for line in f:
                line = line.split("#", 1)[0].strip()
                if line:
                    paths.append(_normalize(line))
    except OSError:
        pass
    return paths


def is_ignored(cwd):
    if not cwd:
        return False
    real = _normalize(cwd)
    for p in load_ignored():
        if p == "/" or real == p or real.startswith(p + "/"):
            return True
    return False


# ------------------------------------------------------------------- building

def git_info(cwd):
    info = {}
    if not cwd or not os.path.isdir(cwd):
        return info
    try:
        out = subprocess.run(
            ["git", "-C", cwd, "rev-parse", "--show-toplevel", "--abbrev-ref", "HEAD"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            universal_newlines=True, timeout=2,
        )
        if out.returncode == 0:
            lines = out.stdout.split("\n")
            info["git_root"] = lines[0]
            if len(lines) > 1:
                info["git_branch"] = lines[1]
    except Exception:
        pass
    return info


def summarize_tool_input(ti):
    if not isinstance(ti, dict):
        return None
    keep = {}
    for key in ("file_path", "path", "pattern", "command", "url", "description", "query", "notebook_path"):
        if key in ti:
            keep[key] = clean(str(ti[key]))
    return keep or None


def build_claude_event(d):
    ev = d.get("hook_event_name") or "unknown"
    rec = {"source": "claude", "event": ev, "session_id": d.get("session_id"), "cwd": d.get("cwd")}
    if ev == "UserPromptSubmit":
        rec["prompt"] = clean(d.get("prompt", ""), PROMPT_MAX)
    elif ev in ("PostToolUse", "PostToolUseFailure"):
        rec["tool"] = d.get("tool_name")
        rec["tool_input"] = summarize_tool_input(d.get("tool_input"))
        if ev == "PostToolUseFailure":
            rec["error"] = clean(str(d.get("error", "")))
    elif ev == "Stop":
        msg = d.get("last_assistant_message")
        if msg:
            rec["assistant_summary"] = clean(msg, PROMPT_MAX)
    elif ev == "SessionStart":
        rec["start_source"] = d.get("source")
        rec["model"] = d.get("model")
    elif ev == "SessionEnd":
        rec["reason"] = d.get("reason")
    return rec


def build_codex_event(d):
    msgs = d.get("input-messages") or d.get("input_messages") or []
    last = d.get("last-assistant-message") or d.get("last_assistant_message") or ""
    return {
        "source": "codex",
        "event": d.get("type") or "agent-turn-complete",
        "session_id": d.get("thread-id") or d.get("thread_id"),
        "turn_id": d.get("turn-id") or d.get("turn_id"),
        "cwd": d.get("cwd"),
        "prompt": clean("\n".join(str(m) for m in msgs), PROMPT_MAX) if msgs else None,
        "assistant_summary": clean(last, PROMPT_MAX) or None,
    }


def write_record(rec):
    now = datetime.datetime.now().astimezone()
    rec["ts"] = now.isoformat(timespec="seconds")
    rec.update(git_info(rec.get("cwd")))
    os.makedirs(data_dir(), mode=0o700, exist_ok=True)
    path = os.path.join(data_dir(), "events-%s.jsonl" % now.strftime("%Y-%m-%d"))
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    with os.fdopen(fd, "a") as f:
        f.write(json.dumps({k: v for k, v in rec.items() if v not in (None, "")}, ensure_ascii=False) + "\n")


def prune(days):
    cutoff = datetime.date.today() - datetime.timedelta(days=days)
    removed = 0
    for p in glob.glob(os.path.join(data_dir(), "events-*.jsonl")):
        m = re.search(r"events-(\d{4}-\d{2}-\d{2})\.jsonl$", p)
        if m and datetime.date.fromisoformat(m.group(1)) < cutoff:
            os.remove(p)
            removed += 1
    return removed


# --------------------------------------------------------------------- events

def collect(args):
    """Handle one event. Returns the raw Codex payload when in codex mode."""
    source = "claude"
    if "--source" in args:
        i = args.index("--source")
        source = args[i + 1]
        del args[i:i + 2]
    raw = args[-1] if args else sys.stdin.read()
    if os.environ.get("CONTEXT_COLLECTOR_DISABLE"):
        return source, raw
    try:
        d = json.loads(raw)
        cwd = d.get("cwd") or os.getcwd()
        if not is_ignored(cwd):
            rec = build_codex_event(d) if source == "codex" else build_claude_event(d)
            rec["cwd"] = cwd
            write_record(rec)
            days = os.environ.get("CONTEXT_COLLECTOR_RETENTION_DAYS")
            if days and days.isdigit() and int(days) > 0 and rec.get("event") == "SessionStart":
                prune(int(days))
    except Exception:
        pass
    return source, raw


def chain_codex(raw):
    """Hand the payload to the notifier that was configured before install."""
    try:
        with open(chain_file()) as f:
            argv = json.load(f)
        if argv:
            os.execvp(argv[0], argv + [raw])
    except Exception:
        pass


# ----------------------------------------------------------------- management

def cmd_ignore(rest):
    action = rest[0] if rest else "list"
    os.makedirs(home_dir(), mode=0o700, exist_ok=True)
    lines = []
    try:
        with open(ignore_file()) as f:
            lines = f.read().splitlines()
    except OSError:
        pass
    if action == "list":
        for p in load_ignored():
            print(p)
        return
    target = rest[1] if len(rest) > 1 else os.getcwd()
    norm = _normalize(target)
    if action == "add":
        if norm not in load_ignored():
            lines.append(norm)
        print("ignoring " + norm)
    elif action == "remove":
        lines = [l for l in lines if l.split("#", 1)[0].strip() == "" or _normalize(l.split("#", 1)[0].strip()) != norm]
        print("no longer ignoring " + norm)
    else:
        sys.exit("usage: collector.py ignore add|remove|list [PATH]")
    with open(ignore_file(), "w") as f:
        f.write("\n".join(lines) + "\n")


def cmd_status():
    files = sorted(glob.glob(os.path.join(data_dir(), "events-*.jsonl")))
    n = 0
    for p in files:
        with open(p) as f:
            n += sum(1 for _ in f)
    print("home:     " + home_dir())
    print("data:     %d file(s), %d event(s)" % (len(files), n))
    print("disabled: " + ("yes (CONTEXT_COLLECTOR_DISABLE)" if os.environ.get("CONTEXT_COLLECTOR_DISABLE") else "no"))
    ign = load_ignored()
    print("ignored:  %d folder(s)" % len(ign))
    for p in ign:
        print("  " + p)
    print("codex chain: " + ("yes" if os.path.exists(chain_file()) else "no"))


def main():
    argv = sys.argv[1:]
    if argv and argv[0] == "ignore":
        return cmd_ignore(argv[1:])
    if argv and argv[0] == "status":
        return cmd_status()
    if argv and argv[0] == "prune":
        print("removed %d file(s)" % prune(int(argv[1])))
        return
    source, raw = collect(argv)
    if source == "codex":
        chain_codex(raw)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        pass
    sys.exit(0)
