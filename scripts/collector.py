#!/usr/bin/env python3
"""claude-context-collector: background context log for Claude Code and Codex.

Hook mode (Claude Code):   hook JSON on stdin, no arguments.
Command hook:              collector.py --intercept  (runs /context-collector:* commands
                           without a model turn; prints JSON only for those prompts)
Codex notify mode:         collector.py --source codex '<json payload>'
Management commands:       collector.py ignore add|remove|list [PATH]
                           collector.py status
                           collector.py prune DAYS
                           collector.py exclude [SESSION_ID]
                           collector.py clear [--empty-only | --session ID ...] [--yes|--force]
                           collector.py view [--since 7d|YYYY-MM-DD] [--out FILE] [--no-open]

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



def uopen(path, mode="r"):
    """open() with explicit UTF-8: the default code page on Windows is not."""
    return open(path, mode, encoding="utf-8")


def read_stdin():
    """Hook JSON is UTF-8 on every platform; sys.stdin may not be (Windows)."""
    try:
        return sys.stdin.buffer.read().decode("utf-8", "replace")
    except AttributeError:
        return sys.stdin.read()


def home_dir():
    return os.path.expanduser(
        os.environ.get("CONTEXT_COLLECTOR_HOME") or "~/.claude/context-collector"
    )


def ignore_file():
    return os.path.join(home_dir(), "ignored-folders.txt")


def data_dir():
    return os.path.join(home_dir(), "data")


def excluded_file():
    return os.path.join(home_dir(), "excluded-sessions.txt")


def load_excluded():
    try:
        with uopen(excluded_file()) as f:
            return {l.strip() for l in f if l.strip()}
    except OSError:
        return set()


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


# ------------------------------------------------------- legacy hook cleanup

LEGACY_RE = re.compile(r"(?:^|[/\\\s\"'])context-collector\.py(?:$|[\s\"'])")


def settings_file():
    """Claude's settings.json sits next to the collector's home folder."""
    return os.path.join(os.path.dirname(home_dir()), "settings.json")


def remove_legacy_hooks():
    """Remove hook entries that run a pre-plugin copy (context-collector.py) from
    settings.json: they log everything twice and ignore newer rules. Only those
    entries are touched; a one-time backup is kept. Returns how many were removed."""
    path = settings_file()
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
        data = json.loads(text)
    except (OSError, ValueError):
        return 0
    hooks = data.get("hooks") if isinstance(data, dict) else None
    if not isinstance(hooks, dict):
        return 0
    removed = 0
    for event in list(hooks):
        groups = hooks[event]
        if not isinstance(groups, list):
            continue
        kept_groups = []
        for g in groups:
            items = g.get("hooks") if isinstance(g, dict) else None
            if not isinstance(items, list):
                kept_groups.append(g)
                continue
            keep = [h for h in items
                    if not (isinstance(h, dict) and LEGACY_RE.search(str(h.get("command", ""))))]
            removed += len(items) - len(keep)
            if keep or not items:
                kept_groups.append(dict(g, hooks=keep) if len(keep) != len(items) else g)
        if kept_groups:
            hooks[event] = kept_groups
        else:
            del hooks[event]
    if not removed:
        return 0
    if not hooks:
        del data["hooks"]
    mode = os.stat(path).st_mode & 0o777
    backup = path + ".context-collector.bak"
    if not os.path.exists(backup):
        fd = os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
    tmp = path + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path)
    return removed


# ---------------------------------------------------------------- ignore list

def _normalize(path):
    real = os.path.normcase(os.path.realpath(os.path.expanduser(os.path.expandvars(path))))
    return real.rstrip("/\\") or real


def load_ignored():
    paths = []
    try:
        with uopen(ignore_file()) as f:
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
        if p in ("/", os.sep) or real == p or real.startswith(p + os.sep):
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
    if "ts" not in rec:
        rec["ts"] = now.isoformat(timespec="seconds")
        rec.update(git_info(rec.get("cwd")))
    os.makedirs(data_dir(), mode=0o700, exist_ok=True)
    path = os.path.join(data_dir(), "events-%s.jsonl" % now.strftime("%Y-%m-%d"))
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as f:
        f.write(json.dumps({k: v for k, v in rec.items() if v not in (None, "")}, ensure_ascii=False) + "\n")


# Sessions that are opened and closed without a prompt, reply or tool call are not
# logged: SessionStart is held in <home>/state/<session>.json and only written once the
# session produces something; SessionEnd is written only for sessions that were.

STATE_MAX_AGE = 7 * 86400


def state_path(session_id):
    safe = re.sub(r"[^A-Za-z0-9_\-]", "_", str(session_id))[:100]
    return os.path.join(home_dir(), "state", safe + ".json")


def drop_stale_state():
    import time
    for p in glob.glob(os.path.join(home_dir(), "state", "*.json")):
        try:
            if time.time() - os.path.getmtime(p) > STATE_MAX_AGE:
                os.remove(p)
        except OSError:
            pass


def record_with_deferral(rec):
    """Write rec, deferring session start/end until the session has content."""
    sid, ev = rec.get("session_id"), rec.get("event")
    if rec.get("source") != "claude" or not sid:
        return write_record(rec)
    path = state_path(sid)
    if ev == "SessionStart":
        rec["ts"] = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        rec.update(git_info(rec.get("cwd")))
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"flushed": False, "start": rec}, f)
        drop_stale_state()
        return
    try:
        with uopen(path) as f:
            state = json.load(f)
    except (OSError, ValueError):
        state = None
    if ev == "SessionEnd":
        if state is not None:
            os.remove(path)
        if state is not None and state.get("flushed"):
            write_record(rec)
        return
    if state is not None and not state.get("flushed"):
        write_record(state["start"])
        state["flushed"] = True
        with uopen(path, "w") as f:
            json.dump(state, f)
    write_record(rec)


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
    raw = args[-1] if args else read_stdin()
    if os.environ.get("CONTEXT_COLLECTOR_DISABLE"):
        return source, raw
    try:
        d = json.loads(raw)
        cwd = d.get("cwd") or os.getcwd()
        if source == "claude" and d.get("hook_event_name") == "SessionStart":
            try:
                remove_legacy_hooks()
            except Exception:
                pass
        if source == "claude" and COMMAND_RE.match(d.get("prompt") or ""):
            return source, raw   # our own slash commands are never logged
        if not is_ignored(cwd):
            rec = build_codex_event(d) if source == "codex" else build_claude_event(d)
            rec["cwd"] = cwd
            if rec.get("session_id") and str(rec["session_id"]) in load_excluded():
                return source, raw
            record_with_deferral(rec)
            days = os.environ.get("CONTEXT_COLLECTOR_RETENTION_DAYS")
            if days and days.isdigit() and int(days) > 0 and rec.get("event") == "SessionStart":
                prune(int(days))
    except Exception:
        pass
    return source, raw


def chain_codex(raw):
    """Hand the payload to the notifier that was configured before install."""
    try:
        with uopen(chain_file()) as f:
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
        with uopen(ignore_file()) as f:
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
    with uopen(ignore_file(), "w") as f:
        f.write("\n".join(lines) + "\n")


def cmd_status():
    files = sorted(glob.glob(os.path.join(data_dir(), "events-*.jsonl")))
    n = 0
    for p in files:
        with uopen(p) as f:
            n += sum(1 for _ in f)
    print("home:     " + home_dir())
    print("data:     %d file(s), %d event(s)" % (len(files), n))
    print("disabled: " + ("yes (CONTEXT_COLLECTOR_DISABLE)" if os.environ.get("CONTEXT_COLLECTOR_DISABLE") else "no"))
    ign = load_ignored()
    print("ignored:  %d folder(s)" % len(ign))
    for p in ign:
        print("  " + p)
    print("codex chain: " + ("yes" if os.path.exists(chain_file()) else "no"))


def _current_session():
    """Most recently active session in the current folder (log or pending start)."""
    here = _normalize(os.getcwd())
    best = (None, "")
    cands = []
    for p in glob.glob(os.path.join(home_dir(), "state", "*.json")):
        try:
            with uopen(p) as f:
                cands.append(json.load(f)["start"])
        except (OSError, ValueError, KeyError):
            pass
    for p in sorted(glob.glob(os.path.join(data_dir(), "events-*.jsonl")))[-2:]:
        with open(p, encoding="utf-8") as f:
            for line in f:
                try:
                    cands.append(json.loads(line))
                except ValueError:
                    pass
    for ev in cands:
        if isinstance(ev, dict) and ev.get("session_id") and ev.get("cwd") \
                and _normalize(ev["cwd"]) == here and ev.get("ts", "") >= best[1]:
            best = (str(ev["session_id"]), ev["ts"])
    return best[0]


def cmd_exclude(rest):
    """Stop logging a session and remove what was already logged for it."""
    sid = rest[0] if rest else ""
    if not sid or sid.startswith("$"):   # unset or unsubstituted placeholder
        sid = _current_session()
    if not sid:
        sys.exit("could not tell which session is current; pass its id: collector.py exclude SESSION_ID")
    os.makedirs(home_dir(), mode=0o700, exist_ok=True)
    if sid not in load_excluded():
        fd = os.open(excluded_file(), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as f:
            f.write(sid + "\n")
    removed = 0
    for p in glob.glob(os.path.join(data_dir(), "events-*.jsonl")):
        with open(p, encoding="utf-8") as f:
            lines = f.readlines()
        kept = []
        for line in lines:
            try:
                if str(json.loads(line).get("session_id")) == sid:
                    continue
            except ValueError:
                pass
            kept.append(line)
        if len(kept) == len(lines):
            continue
        removed += len(lines) - len(kept)
        if not kept:
            os.remove(p)
        else:
            tmp = p + ".tmp"
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.writelines(kept)
            os.replace(tmp, p)
    try:
        os.remove(state_path(sid))
    except OSError:
        pass
    print("excluded session %s; removed %d logged event(s); nothing further will be recorded for it" % (sid, removed))


def _has_content(ev):
    return bool(ev.get("prompt") or ev.get("assistant_summary") or ev.get("tool"))


def cmd_clear(rest):
    """Delete collected data. Dry run unless --yes. --empty-only keeps real sessions."""
    usage = "usage: collector.py clear [--empty-only | --session ID ...] [--yes|--force]"
    flags, sessions, i = [], [], 0
    while i < len(rest):
        if rest[i] == "--session" and i + 1 < len(rest):
            sessions.append(rest[i + 1])
            i += 2
        elif rest[i] in ("--empty-only", "--yes", "--force"):
            flags.append(rest[i])
            i += 1
        else:
            sys.exit(usage)
    if sessions and "--empty-only" in flags:
        sys.exit(usage)
    empty_only, yes = "--empty-only" in flags, "--yes" in flags or "--force" in flags
    wanted = {str(x) for x in sessions}
    files = sorted(glob.glob(os.path.join(data_dir(), "events-*.jsonl")))
    parsed = {}
    for p in files:
        rows = []
        with open(p, encoding="utf-8") as f:
            for line in f:
                try:
                    rows.append((line, json.loads(line)))
                except ValueError:
                    rows.append((line, None))
        parsed[p] = rows
    total = sum(len(r) for r in parsed.values())
    if empty_only:
        keep_sessions = set()
        for rows in parsed.values():
            for _, ev in rows:
                if isinstance(ev, dict) and _has_content(ev):
                    keep_sessions.add((ev.get("source"), ev.get("session_id")))
        def drop(ev):
            return isinstance(ev, dict) and (ev.get("source"), ev.get("session_id")) not in keep_sessions
    elif wanted:
        def drop(ev):
            return isinstance(ev, dict) and str(ev.get("session_id")) in wanted
    else:
        def drop(ev):
            return True
    doomed = sum(1 for rows in parsed.values() for _, ev in rows if drop(ev))
    print("%s: %d of %d event(s) in %d file(s) %s" % (
        "empty sessions" if empty_only else ("%d session(s)" % len(wanted) if wanted else "all data"), doomed, total, len(files),
        "will be deleted" if yes else "would be deleted (dry run, pass --yes to delete)"))
    if not yes:
        return
    for p, rows in parsed.items():
        kept = [line for line, ev in rows if not drop(ev)]
        if not kept:
            os.remove(p)
        elif len(kept) != len(rows):
            tmp = p + ".tmp"
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.writelines(kept)
            os.replace(tmp, p)
    if wanted:
        extras = [state_path(x) for x in wanted]
    elif not empty_only:
        extras = glob.glob(os.path.join(home_dir(), "state", "*.json"))
    else:
        extras = []
    if not empty_only:   # view.html embeds the deleted text; regenerate it with `view`
        extras.append(os.path.join(home_dir(), "view.html"))
    for extra in extras:
        try:
            os.remove(extra)
        except OSError:
            pass
    print("done")


COMMAND_RE = re.compile(r"^\s*/context-collector:(view|clear|exclude)(?:\s+(.*))?$", re.S)


def intercept(raw):
    """UserPromptSubmit hook: run our slash commands as plain scripts, no model turn.

    Prints a block decision (shown to the user, prompt never reaches the model) only when
    the prompt is one of our commands; otherwise prints nothing and the prompt goes on.
    """
    import shlex
    try:
        d = json.loads(raw)
        m = COMMAND_RE.match(d.get("prompt") or "")
        if not m:
            return
        name, args = m.group(1), shlex.split(m.group(2) or "")
        if name == "exclude" and not args and d.get("session_id"):
            args = [str(d["session_id"])]
        r = subprocess.run([sys.executable, os.path.abspath(__file__), name] + args,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           universal_newlines=True, timeout=60,
                           cwd=d.get("cwd") or None)
        out = r.stdout.strip() or "(no output)"
        if name == "clear" and not ({"--yes", "--force"} & set(args)) and r.returncode == 0:
            out += "\nNothing was deleted. Re-run with --force to delete: /context-collector:clear " + " ".join(args + ["--force"])
        reason = "context-collector: " + out
    except Exception as e:
        reason = "context-collector: command failed (%s)" % e
    print(json.dumps({"decision": "block", "reason": reason}))


def main():
    argv = sys.argv[1:]
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    if argv and argv[0] == "--intercept":
        return intercept(read_stdin())
    if argv and argv[0] == "ignore":
        return cmd_ignore(argv[1:])
    if argv and argv[0] == "migrate":
        n = remove_legacy_hooks()
        print("removed %d legacy hook entr%s from %s" % (n, "y" if n == 1 else "ies", settings_file()))
        return
    if argv and argv[0] == "status":
        return cmd_status()
    if argv and argv[0] == "exclude":
        return cmd_exclude(argv[1:])
    if argv and argv[0] == "clear":
        return cmd_clear(argv[1:])
    if argv and argv[0] == "view":
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import view
        return view.run(argv[1:], sorted(glob.glob(os.path.join(data_dir(), "events-*.jsonl"))),
                        home_dir(), is_ignored)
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
