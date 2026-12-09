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
