"""End-to-end tests against a real Herdr. Set HERDR_BIN to test a specific binary."""

import json
import os
import shutil
import unittest

from sandbox import CONFIG, Sandbox

BINARY = os.environ.get("HERDR_BIN") or shutil.which("herdr")
KEYS = """
[[keys.command]]
key = "prefix+,"
type = "plugin_action"
command = "sodeyama.reach.say"
[[keys.command]]
key = "prefix+."
type = "plugin_action"
command = "sodeyama.reach.open"
"""
# Herdr only types into a process that looks like the agent, so this is cat under another name.
AGENT = """exec python3 -c 'import os; os.execv("/bin/cat", ["claude"])' > received"""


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
        self.type("2")
        self.shows("To [2] web")
        self.type("テストを直して")
        self.type("\x1b[200~\nthen push\x1b[201~")
        self.assertFalse(web.read_text())
        self.type("\r")
        self.arrives(web, "テストを直して\nthen push")
        self.assertEqual(self.herdr.focused(), self.pane)
        self.assertFalse((self.herdr.root / "api/received").read_text())

        self.popup(",", "waiting for you")  # the last agent is selected again
        self.type("\r")
        self.shows("To [2] web")
        self.type("again\r")
        self.arrives(web, "again")

    def test_full_rows_keep_their_last_character(self):
        self.agent("api")
        self.popup(",", "waiting for you")
        self.type("1" + "語" * 100)
        for _ in range(3):  # every redraw changes the width, so rows end in full and in half cells
            self.herdr.redraw()
            self.assertEqual(self.herdr.screen(taller=True).count("語"), 100)

    def test_escape_sends_nothing(self):
        api = self.agent("api")
        self.popup(",", "waiting for you")
        self.type("1never")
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
        self.type("\r")  # the one who waits is on top
        self.shows("To [2] web")
        self.shows("The tests pass.")
        self.type("yes\r")
        self.arrives(web, "yes")
        self.assertEqual(self.herdr.focused(), self.pane)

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
