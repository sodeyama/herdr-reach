"""End-to-end tests against a real Herdr. Set HERDR_BIN to test a specific binary."""

import json
import os
import shutil
import subprocess
import unittest

from sandbox import CONFIG, Sandbox

BINARY = os.environ.get("HERDR_BIN") or shutil.which("herdr")
KEYS = """
[[keys.command]]
key = "prefix+,"
type = "plugin_action"
command = "sodeyama.reach.say"
[[keys.command]]
key = "prefix+0"
type = "plugin_action"
command = "sodeyama.reach.delegate"
[[keys.command]]
key = "prefix+."
type = "plugin_action"
command = "sodeyama.reach.open"
[[keys.command]]
key = "prefix+m"
type = "plugin_action"
command = "sodeyama.reach.compact"
"""
# Herdr only types into a process that looks like the agent, so this is cat under another name.
AGENT = """exec python3 -c 'import os; os.execv("/bin/cat", ["claude"])' > received"""

# One with an input field and a status line, like Claude Code. $1 is how full it is, $2 a draft.
FIELD = """#!/bin/sh
stty -echo
draw() { printf '\\033[2J\\033[H> old: ctx:99%%\\n❯ %s\\n\\n  ~/x ctx:%s%%' "$2" "$1"; }
draw "$@"
while IFS= read -r line; do printf '%s\\n' "$line" >> received; draw "$@"; done
"""


@unittest.skipUnless(BINARY, "herdr is not installed")
class HerdrTest(unittest.TestCase):
    def setUp(self):
        self.herdr = Sandbox(BINARY, CONFIG + KEYS)
        self.addCleanup(self.herdr.close)
        self.herdr.start()
        self.herdr.run("plugin", "link", str(self.herdr.plugin))
        self.pane = self.herdr.workspace("here")
        self.herdr.run("pane", "focus", "--pane", self.pane, check=False)
        self.herdr.run("workspace", "focus", self.pane.split(":")[0])

    def agent(self, name, state="idle"):
        pane = self.herdr.workspace(name)
        self.herdr.shell(pane, AGENT)
        self.herdr.pump(0.5)
        self.herdr.agent(pane, state)
        return self.herdr.root / name / "received"

    def session(self, name, full, draft="", state="idle"):
        pane = self.herdr.workspace(name)
        script = self.herdr.root / "field"
        script.write_text(FIELD)
        launch = f"""import os; os.execv("/bin/sh", ["claude", "{script}", "{full}", "{draft}"])"""
        self.herdr.shell(pane, f"exec python3 -c '{launch}'")
        self.assertTrue(self.herdr.wait(lambda: f"ctx:{full}%" in self.herdr.read(pane)), self.herdr.read(pane))
        self.herdr.agent(pane, state)
        self.herdr.pump(0.5)
        return self.herdr.root / name / "received"

    def popup(self, key, heading):
        self.herdr.press(key)
        self.shows(heading)

    def shows(self, text):
        self.assertTrue(self.herdr.wait(lambda: text in self.herdr.screen(), 12), f"{text!r} is not on screen")

    def type(self, text):
        os.write(self.herdr.terminal, text.encode())
        self.herdr.pump(0.4)

    def arrives(self, path, text):
        def content():
            return path.read_text() if path.exists() else ""

        self.assertTrue(self.herdr.wait(lambda: text in content()), f"got {content()!r}")

    def opens_with(self, *names):
        folder = self.herdr.root / "herdr/plugins/config/sodeyama.reach"
        folder.mkdir(parents=True, exist_ok=True)
        log = self.herdr.root / "opened"
        rule = f"""["sh", "-c", "printf %s \\"$1\\" > '{log}'", "sh"]"""
        (folder / "config.toml").write_text("[open]\n" + "".join(f'"{name}" = {rule}\n' for name in names))
        return log

    def test_a_message_reaches_the_agent_and_you_stay_where_you_are(self):
        self.agent("api")
        web = self.agent("web")
        self.popup(",", "waiting for you")
        self.type("j\t")
        self.shows("To [2] web")
        self.type("テストを直して")
        self.type("\x1b[200~\nthen push\x1b[201~")
        self.assertFalse(web.read_text())
        self.type("\r")
        self.arrives(web, "テストを直して\nthen push")
        self.assertEqual(self.herdr.focused(), self.pane)
        self.assertFalse((self.herdr.root / "api/received").read_text())

    def test_picking_an_agent_takes_you_there(self):
        self.agent("api")
        self.agent("web")
        panes = [agent["pane_id"] for agent in self.herdr.call("agent", "list")["agents"]]
        for keys, pane in (("2", panes[1]), ("\r", panes[0])):  # by its key, then the selected one
            self.popup(",", "waiting for you")
            self.type(keys)
            self.assertTrue(self.herdr.wait(lambda: self.herdr.focused() == pane), f"{keys!r} did not go to {pane}")

    def test_full_rows_keep_their_last_character(self):
        self.agent("api")
        self.popup(",", "waiting for you")
        self.type("\t" + "語" * 100)
        for _ in range(3):  # every redraw changes the width, so rows end in full and in half cells
            self.herdr.redraw()
            self.assertEqual(self.herdr.screen(taller=True).count("語"), 100)

    def test_escape_sends_nothing(self):
        api = self.agent("api")
        self.popup(",", "waiting for you")
        self.type("\t")
        self.shows("To [1] api")
        self.type("never")
        self.shows("To [1] api")
        self.type("\x1b")
        self.assertTrue(self.herdr.wait(lambda: "To [1] api" not in self.herdr.screen()), "the popup is still open")
        self.type("echo back in the $((40 + 2)) shell\r")
        self.shows("back in the 42 shell")
        self.assertEqual(api.read_text(), "")

    def test_an_open_question_takes_you_there(self):
        self.agent("api", "blocked")
        self.popup(",", "Has an open question")
        self.shows("1 waiting for you")
        self.type("1")
        self.assertTrue(self.herdr.wait(lambda: self.herdr.focused() != self.pane), "still in the same pane")

    def test_a_question_at_the_end_of_a_turn_is_listed_and_answered(self):
        self.agent("api")
        web = self.agent("web")
        session = "0f0f0f0f-1111-2222-3333-444444444444"
        log = self.herdr.root / f".claude/projects/web/{session}.jsonl"
        log.parent.mkdir(parents=True)
        text = "The tests pass.\n\nMay I merge it?"
        reply = {"type": "assistant", "timestamp": "2026-01-01T00:00:00Z", "message": {"content": [{"type": "text", "text": text}]}}
        log.write_text(json.dumps(reply) + "\n")
        pane = next(a["pane_id"] for a in self.herdr.call("agent", "list")["agents"] if a["cwd"].endswith("/web"))
        self.herdr.run(
            "pane", "report-agent", pane, "--source", "herdr:claude", "--agent", "claude", "--state", "idle",
            "--agent-session-id", session,
        )  # fmt: skip
        self.popup(",", "1 waiting for you")
        self.shows("May I merge it?")
        self.type("\t")  # the one who waits is on top
        self.shows("To [2] web")
        self.shows("The tests pass.")
        self.type("yes\r")
        self.arrives(web, "yes")
        self.assertEqual(self.herdr.focused(), self.pane)

    def repository(self):
        """Turn the folder of the current pane into a repository, and set up an agent for it."""
        folder = self.herdr.root / "here"
        identity = ("-c", "user.name=t", "-c", "user.email=t@example.com")
        for command in (("init", "-q", "-b", "main"), (*identity, "commit", "-q", "--allow-empty", "-m", "x")):
            subprocess.run(["git", "-C", str(folder), *command], check=True, env=self.herdr.env)
        fake = self.herdr.root / "fake-agent"
        fake.write_text("""#!/bin/sh
printf '%s' "$1" > request
exec python3 -c 'import os; os.execv("/bin/cat", ["claude"])'
""")
        fake.chmod(0o755)
        config = self.herdr.root / "herdr/plugins/config/sodeyama.reach/config.toml"
        config.parent.mkdir(parents=True, exist_ok=True)
        config.write_text(f"""[delegate]
path = "{self.herdr.root}/{{repo}}-{{branch}}"
[[delegate.agents]]
name = "first"
command = "false"
[[delegate.agents]]
name = "second"
command = "{fake}"
""")
        self.herdr.pump(1)

    def test_a_request_goes_to_a_new_agent_in_its_own_worktree(self):
        self.repository()
        self.popup("0", "New agent for here")
        self.type("2")
        self.shows("What should second do in here?")
        request = "Fix issue 12\n\tit's \"broken\" $(touch oops) `x` !!"
        self.type(f"\x1b[200~{request}\x1b[201~\r")
        self.shows("Name of the new branch")
        self.shows("fix-issue-12")
        self.type("\r")
        checkout = self.herdr.root / "here-fix-issue-12"
        self.arrives(checkout / "request", request)
        self.assertFalse((checkout / "oops").exists())
        self.assertEqual(self.herdr.focused(), self.pane)
        self.assertTrue(
            self.herdr.wait(lambda: any(a["cwd"] == str(checkout) for a in self.herdr.call("agent", "list")["agents"]))
        )

    def test_a_request_can_go_to_the_folder_itself(self):
        self.repository()
        self.popup("0", "New agent for here")
        self.type("2")
        self.shows("What should second do")
        self.type("調べて\r")
        self.shows("Name of the new branch")
        self.type("\x15\r")
        self.arrives(self.herdr.root / "here/request", "調べて")

    def test_your_own_session_is_shown_even_without_others(self):
        self.herdr.agent(self.pane, "working")
        self.herdr.pump(1)
        self.popup(",", "This session · here")
        self.shows("nobody waiting for you")
        self.type("\x1b")

    def test_full_sessions_are_compacted_together_and_the_others_left_alone(self):
        config = self.herdr.root / "herdr/plugins/config/sodeyama.reach/config.toml"
        config.parent.mkdir(parents=True, exist_ok=True)
        config.write_text('[compact]\nbefore = "/notes"\n')
        full, busy = self.session("full", 91), self.session("busy", 70, state="working")
        left = [self.session("draft", 88, draft="wait"), self.session("asks", 80, state="blocked"), self.session("small", 59)]
        self.popup("m", "2 marked")
        self.shows("unsent text · 88%")
        self.shows("open question · 80%")
        self.type("\r")
        for received in (full, busy):
            self.arrives(received, "/notes\n/compact\n")
        self.herdr.pump(1)
        self.assertEqual([path.exists() for path in left], [False] * 3)
        self.assertEqual(self.herdr.focused(), self.pane)

    def test_marks_can_be_changed_and_escape_compacts_nothing(self):
        full, small = self.session("full", 91), self.session("small", 20)
        self.popup("m", "1 marked")
        self.type("1")
        self.shows("none marked")
        self.type("\x1b")
        self.assertTrue(self.herdr.wait(lambda: "none marked" not in self.herdr.screen()), "the popup is still open")
        self.popup("m", "1 marked")
        self.type("12\r")
        self.arrives(small, "/compact\n")
        self.herdr.pump(1)
        self.assertFalse(full.exists())

    def test_ctrl_j_starts_a_new_line(self):
        api = self.agent("api")
        for new_line in ("\n", "\x1b[106;5u"):  # the second is what newer terminals send
            self.popup(",", "waiting for you")
            self.type("\t")
            self.shows("To [1] api")
            self.type(f"one{new_line}two\r")
            self.arrives(api, "one\ntwo")
            api.write_text("")

    def test_links_and_files_on_screen_open(self):
        log = self.opens_with("url", ".md")
        (self.herdr.root / "here/notes.md").touch()
        long = "https://example.com/" + "x" * 150
        self.herdr.shell(self.pane, f"clear; echo notes.md; echo {long}")
        self.herdr.pump(0.5)
        self.popup(".", "[a]")
        self.type("a")
        self.arrives(log, long)
        log.unlink()
        self.herdr.wait(lambda: "[a]" not in self.herdr.screen())
        self.popup(".", "notes.md")
        self.type("k\r")  # up from the first entry wraps around to the last
        self.arrives(log, str(self.herdr.root / "here/notes.md"))


if __name__ == "__main__":
    unittest.main()
