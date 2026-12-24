"""Fast tests for the parts that never talk to Herdr."""

from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import delegate
import host
import links
import reach
import status
import terminal

NOW = datetime(2026, 1, 10, 12, 0, tzinfo=timezone.utc)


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
    def items(self, tokens, statuses, waits=()):
        agents = [
            {"pane_id": f"p{n}", "workspace_id": "w1", "agent_status": state, "terminal_title_stripped": f"job {n}"}
            for n, state in enumerate(statuses, 1)
        ]
        panes = [{"pane_id": f"p{n}", "tokens": {"homerow": token} if token else {}} for n, token in enumerate(tokens, 1)]
        snapshot = {"agents": agents, "panes": panes, "workspaces": [{"workspace_id": "w1", "label": "api"}]}
        details = [status.describe({"reply": (NOW, f"doing {n}")}) for n in range(1, len(agents) + 1)]
        for position, hours in dict(waits).items():
            details[position - 1].update(question="Ship it?", since=NOW - timedelta(hours=hours))
        return reach.agent_items(snapshot, details, NOW)

    def test_homerow_keys_are_reused(self):
        items = self.items(["[1]", "[a]", None], ["idle", "working", "idle"])
        self.assertEqual([item["key"] for item in items], ["1", "a", "2"])
        self.assertEqual(items[1]["label"], "api · job 2")
        self.assertEqual(items[1]["detail"][0], "doing 2")

    def test_those_who_wait_for_you_come_first_and_the_longest_wait_on_top(self):
        items = self.items([None] * 6, ["idle", "working", "idle", "idle", "blocked", "idle"], waits={4: 1, 6: 50})
        self.assertEqual([item["pane"] for item in items], ["p5", "p6", "p4", "p1", "p2", "p3"])
        self.assertEqual([item["note"] for item in items], ["waiting", "waiting 2d", "waiting 1h", "idle", "working", "idle"])
        self.assertEqual([item["blocked"] for item in items], [True] + [False] * 5)

    def test_titles_that_say_nothing_are_left_out(self):
        for title, expected in (("yes (Branch)", ""), ("agy --conversation 1", ""), ("", "agy"), ("Fix login", "Fix login")):
            self.assertEqual(reach.title_of({"agent": "agy", "terminal_title_stripped": title}), expected)

    def test_more_about_the_selected_agent(self):
        entries = {"request": (NOW - timedelta(hours=1), "Fix\nit"), "recap": (NOW, "Fixing the login."), "reply": (NOW, "Done.")}
        self.assertEqual(reach.more(status.describe(entries)), ["Asked:  Fix it", "Recap:  Fixing the login."])
        self.assertEqual(reach.more(status.describe(entries, working=True))[2], "Latest: Done.")
        self.assertEqual(reach.more(status.describe({})), [])

    def test_agents_never_get_the_keys_that_move_the_selection(self):
        items = self.items(["[1]", "[j]", "[k]", "[a]"], ["idle"] * 4)
        self.assertEqual([item["key"] for item in items], ["1", "2", "3", "a"])
        self.assertFalse(set("jk") & set(reach.AGENT_KEYS + reach.LINK_KEYS + delegate.KEYS))

    def test_your_own_session_goes_above_the_list(self):
        mine = self.items([None], ["idle"])[0]
        self.assertEqual([text for text, _ in reach.own_lines(mine)], ["This session · api · job 1 · idle", "Latest: doing 1"])
        mine = self.items([None], ["idle"], waits={1: 2})[0]
        self.assertEqual([text for text, _ in reach.own_lines(mine)][:2], ["This session · api · job 1 · waiting 2h", "Ship it?"])


class StatusTest(unittest.TestCase):
    def test_the_question_a_reply_ends_with(self):
        for text, expected in (
            ("Done.\n\nShall I push it?", "Shall I push it?"),
            ("直しました。\n\n版を替えて**よいですか？**変えるのは変数だけです。", "版を替えてよいですか？"),
            ("進めてよろしいでしょうか？（あとで見直す形でもできます。）", "進めてよろしいでしょうか？"),
            ("Which one (a or b)?", "Which one (a or b)?"),
            ("Why did it fail? The key had expired.\n\nI renewed it.", ""),
            ("See https://a.dev/?q=1 for more.", ""),
            ("Run this:\n\n```sh\nls ?\n```", ""),
            ("", ""),
        ):
            with self.subTest(text):
                self.assertEqual(status.question_in(text), expected)

    def about(self, working=False, **entries):
        """Entries are (minutes ago, text)."""
        newest = {kind: (NOW - timedelta(minutes=ago), text) for kind, (ago, text) in entries.items()}
        return status.describe(newest, working)

    def test_a_question_waits_until_you_answer_or_it_works_again(self):
        self.assertEqual(self.about(request=(9, "go"), reply=(5, "Ship it?"))["since"], NOW - timedelta(minutes=5))
        self.assertEqual(self.about(request=(1, "yes"), reply=(5, "Ship it?"))["question"], "")
        self.assertEqual(self.about(working=True, reply=(5, "Ship it?"))["question"], "")

    def test_a_recap_is_used_while_it_is_current(self):
        entries = {"request": (9, "go"), "reply": (5, "## Tests pass\nAll of them."), "recap": (2, "Fixing the login.")}
        self.assertEqual(self.about(**entries)["summary"], "Fixing the login.")
        self.assertEqual(self.about(working=True, **entries)["summary"], "Tests pass")
        self.assertEqual(self.about(**{**entries, "recap": (20, "Old.")})["summary"], "Tests pass")
        self.assertEqual(self.about()["summary"], "")

    def test_logs(self):
        def claude(kind, text, minute, **more):
            message = {"content": [{"type": "text", "text": text}]}
            return {"type": kind, "message": message, "timestamp": f"2026-01-10T10:{minute:02}:00.000Z", **more}

        def codex(role, text, minute):
            kind = "output_text" if role == "assistant" else "input_text"
            message = {"type": "message", "role": role, "content": [{"type": kind, "text": text}]}
            return {"type": "response_item", "payload": message, "timestamp": f"2026-01-10T10:{minute:02}:00Z"}

        logs = {
            "claude": [
                claude("user", "Fix it", 1), claude("assistant", "Which one?", 2),
                claude("assistant", "from a subagent", 3, isSidechain=True), claude("user", "<task-notification>", 4),
                {"type": "system", "subtype": "away_summary", "content": "Fixing.", "timestamp": "2026-01-10T10:05:00Z"},
            ],
            "codex": [codex("user", "Fix it", 1), codex("assistant", "Which one?", 2), codex("user", "<environment>", 3)],
        }  # fmt: skip
        session = "019ba7a0-0000-7000-8000-000000000000"
        started = datetime.fromtimestamp(0x019BA7A00000 / 1000)
        places = {
            "claude": f".claude-2/projects/p/{session}.jsonl",
            "codex": f".codex/sessions/{started:%Y/%m/%d}/rollout-x-{session}.jsonl",
        }
        for agent, entries in logs.items():
            with self.subTest(agent), tempfile.TemporaryDirectory() as home:
                path = Path(home, places[agent])
                path.parent.mkdir(parents=True)
                lines = [json.dumps(entry) for entry in entries]
                path.write_text("\n".join([lines[0][20:], "null", *lines, '{"type": "assist']))
                with mock.patch.object(Path, "home", lambda: Path(home)):
                    newest = status.read_log(agent, session)
                    self.assertEqual(status.read_log(agent, "../" + session), {})
                self.assertEqual((newest["request"][1], newest["reply"][1]), ("Fix it", "Which one?"))
                self.assertEqual("recap" in newest, agent == "claude")
        self.assertEqual(status.read_log("other", session), {})

    def test_age(self):
        for ago, expected in ((timedelta(seconds=20), "0m"), (timedelta(hours=47), "47h"), (timedelta(days=3), "3d")):
            self.assertEqual(status.age(NOW - ago, NOW), expected)


class DelegateTest(unittest.TestCase):
    def test_branch_names(self):
        now = time.struct_time((2026, 1, 9, 8, 5, 0, 0, 9, 0))
        for text, taken, expected in (
            ("Fix the login page, please, right now", (), "fix-the-login-page-please"),
            ("Issue #4975 を直して\nあとで push", (), "issue-4975"),
            ("https://a.dev/x を見て直して", (), "task-0109-0805"),
            ("テストを直して", ("task-0109-0805",), "task-0109-0805-2"),
        ):
            with self.subTest(text):
                self.assertEqual(delegate.suggest_branch(text, lambda name: name in taken, now), expected)

    def test_where_the_worktree_goes(self):
        self.assertIsNone(delegate.checkout_path(None, "/src/api", "fix/x"))
        self.assertEqual(delegate.checkout_path("/w/{repo}-{branch}", "/src/api", "fix/x"), "/w/api-fix-x")
        with self.assertRaises(host.ReachError):
            delegate.checkout_path("/w/{name}", "/src/api", "x")

    def test_agents_come_from_your_config_or_from_what_is_installed(self):
        own = [{"name": "work", "command": "claude --model opus"}]
        self.assertEqual(delegate.read_agents({"agents": own}), own)
        with mock.patch.object(delegate.shutil, "which", lambda name: name == "codex"):
            self.assertEqual(delegate.read_agents({}), [{"name": "codex", "command": "codex"}])
        with self.assertRaises(host.ReachError):
            delegate.read_agents({"agents": [{"name": "work"}]})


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
    def choose(self, typed, count=3, **options):
        screen = mock.Mock()
        screen.key.side_effect = [(k, "") if len(k) > 1 else ("text", k) for k in typed]
        return terminal.choose(screen, "", [{"key": str(n), "label": "", "note": ""} for n in range(count)], **options)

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

    def test_the_list_never_outgrows_the_screen(self):
        items = [{"key": "", "label": f"{n}", "note": "", "detail": ("", "2"), "more": ["x" * 90]} for n in range(9)]
        for height in range(1, 30):
            screen = mock.Mock()
            screen.key.side_effect = [("down", "")] * 8 + [("cancel", "")]
            with mock.patch.object(terminal.shutil, "get_terminal_size", lambda: (20, height)):
                terminal.choose(screen, "", items, above=[("y" * 90, "0")] * (height % 2 * 9))
            for call in screen.draw.call_args_list:
                self.assertLessEqual(len(call.args[0]), max(4, height))

    def test_an_empty_list_can_only_be_closed(self):
        self.assertIsNone(self.choose(["j", "enter", "tab", "cancel"], count=0, tab=True))

    def test_tab_is_a_second_way_to_pick(self):
        self.assertEqual(self.choose(["j", "tab"], tab=True), {"key": "1", "label": "", "note": "", "tab": True})
        self.assertNotIn("tab", self.choose(["j", "enter"], tab=True))
        self.assertIsNone(self.choose(["tab", "cancel"]))

    def test_lines_above_the_field_leave_room_for_it(self):
        screen = mock.Mock()
        screen.key.side_effect = [("text", "a"), ("enter", "")]
        with mock.patch.object(terminal.shutil, "get_terminal_size", lambda: (20, 12)):
            self.assertEqual(terminal.edit(screen, "To", above=[f"line {n}" for n in range(30)]), "a")
        shown, cursor = screen.draw.call_args.args
        self.assertLessEqual(len(shown), 12)
        self.assertIn("line 29", [text for text, _ in shown])
        self.assertEqual(shown[cursor[0]][0], "a")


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
