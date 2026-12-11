import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COLLECTOR = os.path.join(ROOT, "scripts", "collector.py")
INSTALLER = os.path.join(ROOT, "scripts", "codex_install.py")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = os.path.join(self.tmp.name, "home")
        self.work = os.path.join(self.tmp.name, "work")
        os.makedirs(self.work)
        self.env = dict(os.environ, CONTEXT_COLLECTOR_HOME=self.home)
        self.env.pop("CONTEXT_COLLECTOR_DISABLE", None)

    def tearDown(self):
        self.tmp.cleanup()

    def run_collector(self, args=(), stdin="", env=None):
        return subprocess.run([sys.executable, COLLECTOR, *args], input=stdin, text=True,
                              capture_output=True, env=env or self.env)

    def events(self):
        out = []
        d = os.path.join(self.home, "data")
        if os.path.isdir(d):
            for name in sorted(os.listdir(d)):
                with open(os.path.join(d, name)) as f:
                    out += [json.loads(l) for l in f]
        return out

    def hook(self, **kw):
        payload = dict(hook_event_name="UserPromptSubmit", session_id="s1", cwd=self.work, prompt="hi")
        payload.update(kw)
        return self.run_collector(stdin=json.dumps(payload))


class CollectTests(Base):
    def test_logs_prompt_and_never_prints(self):
        r = self.hook()
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))
        ev = self.events()
        self.assertEqual(len(ev), 1)
        self.assertEqual(ev[0]["prompt"], "hi")
        self.assertEqual(ev[0]["source"], "claude")

    def test_redacts_secrets(self):
        self.hook(prompt="password=hunter2 key sk-abcdefghijklmnopqrstuvwxyz123456 AKIAABCDEFGHIJKLMNOP")
        p = self.events()[0]["prompt"]
        for leaked in ("hunter2", "sk-abcdefghijkl", "AKIAABCDEFGHIJKLMNOP"):
            self.assertNotIn(leaked, p)

    def test_tool_event_omits_tool_output(self):
        self.hook(hook_event_name="PostToolUse", tool_name="Bash", tool_input={"command": "ls"},
                  tool_response={"stdout": "SECRET-OUTPUT"})
        ev = self.events()[0]
        self.assertEqual(ev["tool_input"], {"command": "ls"})
        self.assertNotIn("SECRET-OUTPUT", json.dumps(ev))

    def test_garbage_input_exits_zero(self):
        r = self.run_collector(stdin="not json")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(self.events(), [])

    def test_disable_env(self):
        r = self.run_collector(stdin=json.dumps({"hook_event_name": "Stop", "cwd": self.work}),
                               env=dict(self.env, CONTEXT_COLLECTOR_DISABLE="1"))
        self.assertEqual(r.returncode, 0)
        self.assertEqual(self.events(), [])

    def test_data_file_is_private(self):
        self.hook()
        d = os.path.join(self.home, "data")
        f = os.path.join(d, os.listdir(d)[0])
        self.assertEqual(os.stat(f).st_mode & 0o077, 0)


class IgnoreTests(Base):
    def test_ignored_folder_and_subfolder(self):
        sub = os.path.join(self.work, "a", "b")
        os.makedirs(sub)
        self.run_collector(["ignore", "add", self.work])
        self.hook(cwd=self.work)
        self.hook(cwd=sub)
        self.assertEqual(self.events(), [])

    def test_sibling_with_same_prefix_is_not_ignored(self):
        sibling = self.work + "-other"
        os.makedirs(sibling)
        self.run_collector(["ignore", "add", self.work])
        self.hook(cwd=sibling)
        self.assertEqual(len(self.events()), 1)

    def test_remove_restores_collection(self):
        self.run_collector(["ignore", "add", self.work])
        self.run_collector(["ignore", "remove", self.work])
        self.hook()
        self.assertEqual(len(self.events()), 1)

    def test_comments_and_blank_lines_ignored(self):
        os.makedirs(self.home)
        with open(os.path.join(self.home, "ignored-folders.txt"), "w") as f:
            f.write("# nothing here\n\n   \n%s  # trailing comment\n" % self.work)
        self.hook()
        self.assertEqual(self.events(), [])


class CodexTests(Base):
    def test_codex_event(self):
        self.run_collector(["--source", "codex", json.dumps(
            {"type": "agent-turn-complete", "thread-id": "t", "cwd": self.work,
             "input-messages": ["hello"], "last-assistant-message": "done"})])
        ev = self.events()[0]
        self.assertEqual((ev["source"], ev["prompt"], ev["assistant_summary"]), ("codex", "hello", "done"))

    def test_codex_ignored(self):
        self.run_collector(["ignore", "add", self.work])
        self.run_collector(["--source", "codex", json.dumps({"cwd": self.work, "input-messages": ["x"]})])
        self.assertEqual(self.events(), [])

    def test_install_chains_and_uninstall_restores(self):
        cfg = os.path.join(self.tmp.name, "config.toml")
        marker = os.path.join(self.tmp.name, "chained.txt")
        old = [sys.executable, "-c", "import sys;open(%r,'w').write(sys.argv[-1])" % marker]
        with open(cfg, "w") as f:
            f.write('notify = %s\nmodel = "x"\n' % json.dumps(old))
        run = lambda action: subprocess.run([sys.executable, INSTALLER, action, "--config", cfg],
                                            capture_output=True, text=True, env=self.env)
        self.assertEqual(run("install").returncode, 0)
        text = open(cfg).read()
        self.assertIn("collector.py", text)
        self.assertIn('model = "x"', text)

        payload = json.dumps({"type": "agent-turn-complete", "cwd": self.work, "input-messages": ["q"]})
        notify = json.loads(text.split("notify = ", 1)[1].splitlines()[0])
        subprocess.run(notify + [payload], env=self.env, check=True)
        self.assertEqual(open(marker).read(), payload)   # old notifier still ran
        self.assertEqual(len(self.events()), 1)           # and the turn was logged

        self.assertEqual(run("install").stdout.strip(), "already installed")
        self.assertEqual(run("uninstall").returncode, 0)
        restored = open(cfg).read()
        self.assertEqual(json.loads(restored.split("notify = ", 1)[1].splitlines()[0]), old)


if __name__ == "__main__":
    unittest.main()


def read(path):
    with open(path) as f:
        return f.read()


class ViewTests(Base):
    def view(self, *args):
        out = os.path.join(self.tmp.name, "v.html")
        r = self.run_collector(["view", "--no-open", "--out", out, *args])
        return r, out

    def test_view_writes_private_html_with_events(self):
        self.hook(prompt="find the needle")
        r, out = self.view()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("1 events, 1 sessions", r.stdout)
        page = read(out)
        self.assertIn("find the needle", page)
        self.assertIn("default-src 'none'", page)
        self.assertEqual(oct(os.stat(out).st_mode & 0o777), "0o600")

    def test_view_payload_cannot_break_out_of_script(self):
        self.hook(prompt="</script><script>alert(1)</script> &  ")
        _, out = self.view()
        page = read(out)
        self.assertEqual(page.count("</script>"), 2)  # data block + app block only
        self.assertNotIn("<script>alert", page)

    def test_view_skips_folders_ignored_after_logging(self):
        self.hook(prompt="secret work")
        self.run_collector(["ignore", "add", self.work])
        r, out = self.view()
        self.assertIn("0 events", r.stdout)
        self.assertNotIn("secret work", read(out))

    def test_view_since_filters_old_files(self):
        d = os.path.join(self.home, "data")
        os.makedirs(d)
        with open(os.path.join(d, "events-2020-01-01.jsonl"), "w") as f:
            f.write(json.dumps({"ts": "2020-01-01T00:00:00+00:00", "source": "claude", "prompt": "ancient"}) + "\n")
        r, out = self.view("--since", "7d")
        self.assertIn("0 events", r.stdout)

    def test_view_bad_args_exit_nonzero(self):
        r = self.run_collector(["view", "--bogus"])
        self.assertNotEqual(r.returncode, 0)

    def test_view_marks_empty_sessions(self):
        self.hook(hook_event_name="SessionStart", session_id="e1")
        self.hook(hook_event_name="SessionEnd", session_id="e1")
        self.hook(session_id="c1", prompt="real work")
        _, out = self.view()
        page = read(out)
        self.assertIn("s.empty=!s.ev.some", page)
        self.assertIn('id="empty"', page)


class EmptySessionTests(Base):
    def kinds(self):
        return [e["event"] for e in self.events()]

    def test_empty_session_is_not_recorded(self):
        self.hook(hook_event_name="SessionStart", session_id="e1", source="startup")
        self.hook(hook_event_name="SessionEnd", session_id="e1", reason="other")
        self.assertEqual(self.events(), [])
        self.assertEqual(os.listdir(os.path.join(self.home, "state")), [])

    def test_session_with_content_keeps_start_and_end_in_order(self):
        self.hook(hook_event_name="SessionStart", session_id="c1", model="m")
        self.assertEqual(self.events(), [])
        self.hook(session_id="c1", prompt="real work")
        self.hook(hook_event_name="Stop", session_id="c1", last_assistant_message="done")
        self.hook(hook_event_name="SessionEnd", session_id="c1", reason="other")
        self.assertEqual(self.kinds(), ["SessionStart", "UserPromptSubmit", "Stop", "SessionEnd"])
        self.assertEqual(self.events()[0]["model"], "m")

    def test_end_without_start_is_dropped(self):
        self.hook(hook_event_name="SessionEnd", session_id="x", reason="other")
        self.assertEqual(self.events(), [])

    def test_content_without_start_is_still_logged(self):
        self.hook(session_id="old", prompt="started before install")
        self.assertEqual(self.kinds(), ["UserPromptSubmit"])

    def test_ignored_folder_leaves_no_state(self):
        self.run_collector(["ignore", "add", self.work])
        self.hook(hook_event_name="SessionStart", session_id="i1")
        self.assertFalse(os.path.exists(os.path.join(self.home, "state")))


class ClearTests(Base):
    def setup_data(self):
        self.hook(hook_event_name="SessionStart", session_id="keep")
        self.hook(session_id="keep", prompt="real")
        d = os.path.join(self.home, "data")
        with open(os.path.join(d, "events-2020-01-01.jsonl"), "w") as f:
            for k in ("SessionStart", "SessionEnd"):
                f.write(json.dumps({"ts": "2020-01-01T00:00:00+00:00", "source": "claude",
                                    "event": k, "session_id": "empty"}) + "\n")

    def test_dry_run_deletes_nothing(self):
        self.setup_data()
        r = self.run_collector(["clear"])
        self.assertIn("dry run", r.stdout)
        self.assertEqual(len(self.events()), 4)

    def test_empty_only_keeps_real_sessions(self):
        self.setup_data()
        r = self.run_collector(["clear", "--empty-only", "--yes"])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual({e["session_id"] for e in self.events()}, {"keep"})
        self.assertEqual(len(self.events()), 2)
        self.assertFalse(os.path.exists(os.path.join(self.home, "data", "events-2020-01-01.jsonl")))

    def test_clear_all(self):
        self.setup_data()
        self.run_collector(["clear", "--yes"])
        self.assertEqual(self.events(), [])

    def test_bad_args_exit_nonzero(self):
        self.assertNotEqual(self.run_collector(["clear", "--nope"]).returncode, 0)

    def test_force_deletes_without_yes(self):
        self.setup_data()
        r = self.run_collector(["clear", "--empty-only", "--force"])
        self.assertIn("will be deleted", r.stdout)
        self.assertEqual({e["session_id"] for e in self.events()}, {"keep"})


class ExcludeTests(Base):
    def test_exclude_by_id_removes_history_and_blocks_future(self):
        self.hook(session_id="a", prompt="one")
        self.hook(session_id="b", prompt="two")
        r = self.run_collector(["exclude", "a"])
        self.assertIn("removed 1", r.stdout)
        self.hook(session_id="a", prompt="after")
        self.assertEqual([e["prompt"] for e in self.events()], ["two"])
        mode = os.stat(os.path.join(self.home, "excluded-sessions.txt")).st_mode & 0o777
        self.assertEqual(oct(mode), "0o600")

    def test_exclude_without_id_picks_latest_session_in_cwd(self):
        self.hook(session_id="old", prompt="x")
        self.hook(session_id="new", prompt="y")
        r = subprocess.run([sys.executable, COLLECTOR, "exclude"], cwd=self.work, text=True,
                           capture_output=True, env=self.env)
        self.assertIn("session new", r.stdout)
        self.assertEqual([e["session_id"] for e in self.events()], ["old"])

    def test_unsubstituted_placeholder_falls_back(self):
        self.hook(session_id="only", prompt="x")
        r = subprocess.run([sys.executable, COLLECTOR, "exclude", "${CLAUDE_SESSION_ID}"], cwd=self.work,
                           text=True, capture_output=True, env=self.env)
        self.assertIn("session only", r.stdout)

    def test_exclude_pending_session_drops_state(self):
        self.hook(hook_event_name="SessionStart", session_id="p")
        self.run_collector(["exclude", "p"])
        self.hook(session_id="p", prompt="late")
        self.assertEqual(self.events(), [])

    def test_no_session_found_exits_nonzero(self):
        r = subprocess.run([sys.executable, COLLECTOR, "exclude"], cwd=self.work, text=True,
                           capture_output=True, env=self.env)
        self.assertNotEqual(r.returncode, 0)


class InterceptTests(Base):
    def intercept(self, prompt, **kw):
        payload = dict(hook_event_name="UserPromptSubmit", session_id="s1", cwd=self.work, prompt=prompt)
        payload.update(kw)
        return self.run_collector(["--intercept"], stdin=json.dumps(payload))

    def test_ordinary_prompt_passes_through_silently(self):
        r = self.intercept("hello there")
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))

    def test_other_slash_commands_pass_through(self):
        self.assertEqual(self.intercept("/compact").stdout, "")
        self.assertEqual(self.intercept("/context-collector:unknown").stdout, "")

    def test_clear_without_force_is_dry_run_with_hint(self):
        self.hook(session_id="a", prompt="keep me")
        out = json.loads(self.intercept("/context-collector:clear").stdout)
        self.assertEqual(out["decision"], "block")
        self.assertIn("dry run", out["reason"])
        self.assertIn("--force", out["reason"])
        self.assertEqual(len(self.events()), 1)

    def test_clear_force_deletes_without_model(self):
        self.hook(session_id="a", prompt="bye")
        out = json.loads(self.intercept("/context-collector:clear --force").stdout)
        self.assertIn("will be deleted", out["reason"])
        self.assertEqual(self.events(), [])

    def test_exclude_uses_session_id_from_hook(self):
        self.hook(session_id="mine", prompt="secret")
        self.hook(session_id="other", prompt="fine")
        out = json.loads(self.intercept("/context-collector:exclude", session_id="mine").stdout)
        self.assertIn("excluded session mine", out["reason"])
        self.assertEqual([e["session_id"] for e in self.events()], ["other"])

    def test_view_runs_and_reports(self):
        self.hook(session_id="a", prompt="x")
        out = json.loads(self.intercept("/context-collector:view --no-open --out %s/v.html" % self.tmp.name).stdout)
        self.assertIn("1 events, 1 sessions", out["reason"])

    def test_commands_are_never_logged(self):
        self.hook(prompt="/context-collector:clear --force")
        self.hook(prompt="/context-collector:view")
        self.assertEqual(self.events(), [])


class ClearSessionTests(Base):
    def test_clear_session_removes_only_that_session(self):
        self.hook(session_id="a", prompt="one")
        self.hook(session_id="b", prompt="two")
        self.hook(session_id="c", prompt="three")
        r = self.run_collector(["clear", "--session", "a", "--session", "c", "--force"])
        self.assertIn("2 session(s)", r.stdout)
        self.assertEqual([e["session_id"] for e in self.events()], ["b"])

    def test_clear_session_is_dry_run_without_force(self):
        self.hook(session_id="a", prompt="one")
        r = self.run_collector(["clear", "--session", "a"])
        self.assertIn("dry run", r.stdout)
        self.assertEqual(len(self.events()), 1)

    def test_session_and_empty_only_conflict(self):
        self.assertNotEqual(self.run_collector(["clear", "--session", "a", "--empty-only"]).returncode, 0)

    def test_clear_session_removes_stale_view_html(self):
        self.hook(session_id="a", prompt="secret text")
        out = os.path.join(self.home, "view.html")
        self.run_collector(["view", "--no-open", "--out", out])
        self.run_collector(["clear", "--session", "a", "--force"])
        self.assertFalse(os.path.exists(out))

    def test_viewer_has_copy_delete_buttons(self):
        self.hook(session_id="a", prompt="x")
        out = os.path.join(self.tmp.name, "v.html")
        self.run_collector(["view", "--no-open", "--out", out])
        page = read(out)
        self.assertIn("Copy delete command", page)
        self.assertIn("/context-collector:clear ", page)
