"""Fast tests for the parts that never talk to Herdr."""

import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import links
import reach
import terminal


class LinkTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(os.path.realpath(directory.name))
        for name in ("src/app/[id]/page.tsx", "README.md", "docs/設計.md", "docs/a.txt", "src/a_very_long_name.py"):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()

    def find(self, text, columns=200):
        found = links.find(text, str(self.root), columns)
        return [t if kind == "url" else os.path.relpath(t, self.root) for kind, t, _ in found]

    def test_urls_without_the_punctuation_around_them(self):
        for text, expected in (
            ("See https://a.dev/x.", "https://a.dev/x"),
            ("(https://a.dev/x)", "https://a.dev/x"),
            ("[docs](https://a.dev/x_(y)), ok", "https://a.dev/x_(y)"),
            ("詳細はhttps://a.dev/x?b=1&c=2#dを参照", "https://a.dev/x?b=1&c=2#d"),
            ('"https://a.dev/x"', "https://a.dev/x"),
            ("**https://a.dev/x**", "https://a.dev/x"),
        ):
            with self.subTest(text):
                self.assertEqual(self.find(text), [expected])

    def test_files_that_exist_in_the_ways_programs_print_them(self):
        for text, expected in (
            ("Read(README.md)", "README.md"),
            ("src/app/[id]/page.tsx:12:5: error", "src/app/[id]/page.tsx"),
            ("--- a/docs/a.txt", "docs/a.txt"),
            ("`docs/設計.md`を更新", "docs/設計.md"),
            ("README.mdを開く", "README.md"),
            ("Edited ./docs/a.txt.", "docs/a.txt"),
            (f"{self.root}/README.md", "README.md"),
            ("docs/", "docs"),
        ):
            with self.subTest(text):
                self.assertEqual(self.find(text), [expected])

    def test_words_and_missing_files_are_not_offered(self):
        self.assertEqual(self.find("the docs and src folders, v1.2, and/or missing.md ... / ~ . .. ./"), [])

    def test_newest_first_and_only_once(self):
        text = "https://a.dev/1\nREADME.md\nhttps://a.dev/2 https://a.dev/3\nhttps://a.dev/1"
        self.assertEqual(self.find(text), ["https://a.dev/1", "https://a.dev/2", "https://a.dev/3", "README.md"])

    def test_wrapped_links_are_joined(self):
        text = "  https://a.dev/aaaa\n  bbbbbbbbbbbbbbbbbb\n  cc done"
        self.assertEqual(self.find(text, 20)[:2], ["https://a.dev/aaaabbbbbbbbbbbbbbbbbbcc", "https://a.dev/aaaa"])
        self.assertEqual(links.find("https://a.dev/a\n$", "/", 16), [("url", "https://a.dev/a$", True), ("url", "https://a.dev/a", False)])
        self.assertEqual(self.find("https://a.dev/aaaa\nnext line", 80), ["https://a.dev/aaaa"])
        self.assertEqual(self.find("see src/a_very_l\n  ong_name.py", 17), ["src/a_very_long_name.py"])


class OpenerTest(unittest.TestCase):
    def test_your_rules_come_first(self):
        rules = {"url": ["firefox"], "file": ["code"], ".md": ["glow", "-p"]}
        self.assertEqual(reach.opener("url", "https://a.dev", rules), ["firefox", "https://a.dev"])
        self.assertEqual(reach.opener("file", "/x/a.md", rules), ["glow", "-p", "/x/a.md"])
        self.assertEqual(reach.opener("file", "/x/a.py", rules), ["code", "/x/a.py"])
        self.assertEqual(reach.opener("file", "/x/a.py", {}), [reach.OPENER, "/x/a.py"])

    def test_programs_are_shown_instead_of_run(self):
        with tempfile.TemporaryDirectory() as directory:
            program = Path(directory, "tool")
            program.touch(mode=0o755)
            for path in (str(program), directory + "/evil.command", directory + "/Evil.app"):
                for system, expected in (("open", ["open", "-R", path]), ("xdg-open", ["xdg-open", directory])):
                    with self.subTest(path), mock.patch.object(reach, "OPENER", system):
                        self.assertEqual(reach.opener("file", path, {"file": ["code"]}), expected)


class AgentTest(unittest.TestCase):
    def items(self, tokens, statuses, current="p1"):
        agents = [
            {"pane_id": f"p{n}", "workspace_id": "w1", "agent_status": status, "terminal_title_stripped": f"job {n}"}
            for n, status in enumerate(statuses, 1)
        ]
        panes = [{"pane_id": f"p{n}", "tokens": {"homerow": token} if token else {}} for n, token in enumerate(tokens, 1)]
        snapshot = {"agents": agents, "panes": panes, "workspaces": [{"workspace_id": "w1", "label": "api"}]}
        return reach.agent_items(snapshot, current)

    def test_homerow_keys_are_reused_and_your_own_pane_is_left_out(self):
        items = self.items(["[1]", "[a]", None], ["idle", "working", "blocked"])
        self.assertEqual([item["key"] for item in items], ["a", "2"])
        self.assertEqual(items[0]["label"], "api · job 2")
        self.assertEqual([item["disabled"] for item in items], [False, True])

    def test_agents_never_get_the_keys_that_move_the_selection(self):
        items = self.items(["[1]", "[j]", "[k]", "[a]"], ["idle"] * 4)
        self.assertEqual([item["key"] for item in items], ["2", "3", "a"])
        self.assertFalse(set("jk") & set(reach.AGENT_KEYS + reach.LINK_KEYS))

    def test_keys_without_homerow_do_not_depend_on_where_you_are(self):
        self.assertEqual([item["key"] for item in self.items([None] * 3, ["idle"] * 3, "p2")], ["1", "3"])


class TextTest(unittest.TestCase):
    def test_wrap_places_the_cursor(self):
        self.assertEqual(terminal.wrap("abcd", 4, 4), (["abcd", ""], (1, 0)))
        self.assertEqual(terminal.wrap("日本語", 2, 5), (["日本", "語"], (1, 0)))
        self.assertEqual(terminal.wrap("ab\ncd", 3, 9), (["ab", "cd"], (1, 0)))
        self.assertEqual(terminal.wrap("", 0, 9), ([""], (0, 0)))

    def test_fit(self):
        self.assertEqual(terminal.fit("abcdefgh", 5), "abcd…")
        self.assertEqual(terminal.fit("abcdefgh", 5, middle=True), "ab…gh")
        self.assertEqual(terminal.width(terminal.fit("日本語日本語", 6, middle=True)), 5)

    def test_screen_text_cannot_drive_the_terminal(self):
        self.assertEqual(terminal.clean("a\x1b[2J\x07\n b"), "a[2J b")


class ChooseTest(unittest.TestCase):
    def choose(self, typed, count=3):
        screen = mock.Mock()
        screen.key.side_effect = [(k, "") if len(k) > 1 else ("text", k) for k in typed]
        return terminal.choose(screen, "", [{"key": str(n), "label": "", "note": ""} for n in range(count)])

    def test_j_and_k_move_like_the_arrows(self):
        for typed, expected in (
            (["j", "enter"], "1"),
            (["j", "j", "k", "enter"], "1"),
            (["k", "enter"], "2"),
            (["ｊ", "enter"], "1"),
            (["down", "up", "enter"], "0"),
            (["j", "0"], "0"),
        ):
            with self.subTest(typed):
                self.assertEqual(self.choose(typed)["key"], expected)
        self.assertIsNone(self.choose(["j", "cancel"]))


class KeyTest(unittest.TestCase):
    def keys(self, *chunks):
        """Feed the terminal chunk by chunk, the way they may arrive."""
        reader, writer = os.pipe()
        self.addCleanup(os.close, reader)
        screen = terminal.Terminal()
        screen.buffer, screen.resized = "", os.pipe()[0]
        screen.decoder = terminal.codecs.getincrementaldecoder("utf-8")("replace")
        pending = list(chunks)

        def read(_, size):
            return pending.pop(0) if pending else b""

        def ready(sources, *_):
            return ([0] if pending else []), [], []

        found = []
        with mock.patch.object(terminal.os, "read", read), mock.patch.object(terminal.select, "select", ready):
            while pending or screen.buffer:
                found.append(screen.key())
        os.close(writer)
        return found

    def test_keys(self):
        self.assertEqual(self.keys(b"a\r"), [("text", "a"), ("enter", "")])
        self.assertEqual(self.keys("あ".encode()[:1], "あ".encode()[1:]), [("text", "あ")])
        self.assertEqual(self.keys(b"\x1b"), [("cancel", "")])
        self.assertEqual(self.keys(b"\x1b", b"[A", b"\x1b[", b"B"), [("up", ""), ("down", "")])
        self.assertEqual(self.keys(b"\x1b\r"), [("newline", "")])
        self.assertEqual(self.keys(b"\x1b[15~"), [("", "")])

    def test_a_paste_is_one_piece_and_never_presses_enter(self):
        self.assertEqual(self.keys(b"\x1b[200~one\rtw", b"o\x1b[201~\r"), [("text", "one\ntwo"), ("enter", "")])


if __name__ == "__main__":
    unittest.main()
