"""テスト用の Herdr と架空の会話だけで README の操作を収録する。"""

import codecs
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))
from test_herdr import CONFIG, KEYS, Sandbox

STYLE = """
[theme]
name = "tokyo-night"
[ui.toast]
delivery = "off"
[ui.sidebar.agents]
rows = [["state_icon", "workspace", "agent"]]
[experimental]
switch_ascii_input_source_in_prefix = false
"""
AGENTS = (
    ("storefront", "Checkout", 36, "Check the release build.", "All 48 tests passed."),
    ("orders", "Retry logic", 82, "Check payment retries.", "Tests pass. Add a timeout test?"),
    ("catalog", "Search index", 66, "Index the catalog.", "Indexed 8,420 products."),
    ("docs", "Quick start", 42, "Refresh the examples.", "Verified the Linux guide."),
)
SCREEN = r"""stty -echo
printf '\033]2;{title}\007\033[H\033[2J\n  \033[1;36m{space}\033[0m  /  {title}\n\n  \033[32m✓\033[0m {reply}\n\n  Preview    https://example.org/checkout\n  Report     report.md\n\n  ❯ \n\n  ctx:{usage}%%\n'
exec python3 -c 'import os; os.execv("/bin/cat", ["claude"])' > received
"""
SETTINGS = """
[open]
file = ["sh", "-c", "echo $1 > opened", "demo"]
url = ["false"]
[[delegate.agents]]
name = "Claude Code"
command = "false"
[[delegate.agents]]
name = "Codex"
command = "false"
"""


def setup(host):
    host.start()
    host.run("plugin", "link", str(host.plugin))
    config = host.root / "herdr/plugins/config/sodeyama.reach/config.toml"
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text(SETTINGS)
    initial = host.call("workspace", "list")["workspaces"][0]["workspace_id"]
    for i, (space, title, usage, question, reply) in enumerate(AGENTS):
        pane = host.workspace(space)
        folder = host.root / space
        if i == 0:
            current = pane
            (folder / "report.md").write_text("48 tests passed.\n")
            subprocess.run(["git", "init", "-q", "-b", "main", str(folder)], env=host.env, check=True)
        session = f"demo-{space}"
        log = host.root / ".claude/projects" / space / f"{session}.jsonl"
        log.parent.mkdir(parents=True)
        stamp = (datetime.now(timezone.utc) - timedelta(minutes=4)).isoformat()
        log.write_text("".join(json.dumps(dict(type=role, timestamp=stamp, message=dict(content=text))) + "\n"
                               for role, text in [("user", question), ("assistant", reply)]))
        (folder / "demo.sh").write_text(SCREEN.format(space=space, title=title, usage=usage, reply=reply))
        host.shell(pane, "exec sh demo.sh")
        assert host.wait(lambda: f"ctx:{usage}%" in host.read(pane))
        host.run("pane", "report-agent", pane, "--source", "herdr:claude", "--agent", "claude",
                 "--state", "idle", "--agent-session-id", session)
    host.run("workspace", "focus", current.split(":")[0])
    host.run("workspace", "close", initial)
    # 模擬プロセスの状態がサイドバーに反映されるまで待つ。
    host.pump(6)
    return current


def record(host, current, name):
    intro = "Reply and open files" if name == "demo" else "Delegate and compact"
    frames = [[0, host.redraw(), ["", intro]]]
    decode = codecs.getincrementaldecoder("utf-8")("replace").decode
    clock = 0

    def capture(seconds):
        nonlocal clock
        begin = time.monotonic()
        while time.monotonic() - begin < seconds:
            chunk = host.pump(0.03)
            if chunk:
                frames.append([clock + time.monotonic() - begin, decode(chunk), None])
        clock += time.monotonic() - begin

    def step(keys, label, title, seconds=1.6):
        frames.append([clock, "", [label, title]])
        capture(0.2)
        os.write(host.terminal, keys.encode())
        capture(seconds - 0.2)

    capture(1.2)
    if name == "demo":
        step("\x02,", "ctrl+b ,", "Find the agent waiting for a reply", 2.6)
        step("j", "j", "Check the next agent")
        step("k", "k", "Return to the question")
        step("\t", "tab", "Reply without switching panes", 2)
        reply = "Yes, cover the timeout case."
        step(reply, "type", "Draft a reply to orders", 2)
        step("\r", "enter", "Send and stay in storefront", 1.8)
        assert reply in (host.root / "orders/received").read_text()
        step("\x02.", "ctrl+b .", "Find visible links and files", 2.3)
        step("j", "j", "Select the checkout URL")
        step("k", "k", "Select report.md")
        step("\r", "enter", "Pass the file to the configured opener")
        assert (host.root / "storefront/opened").read_text().strip().endswith("/report.md")
    else:
        step("\x020", "ctrl+b 0", "Choose an agent for storefront", 2.2)
        step("2", "2", "Choose Codex")
        step("Add checkout tests", "type", "Describe the task", 1.9)
        step("\r", "enter", "Review the proposed worktree branch", 2.5)
        step("\x1b", "esc", "Cancel before starting")
        step("\x02m", "ctrl+b m", "Review Claude Code context usage", 2.5)
        step("j", "j", "Select catalog")
        step(" ", "space", "Unmark catalog and keep orders", 2.2)
        step("\x1b", "esc", "Close without sending /compact")
    assert host.focused() == current
    # ウィンドウタイトル等に含まれるホスト名を中間データに残さない。
    for frame in frames:
        frame[1] = re.sub(r"\033\][^\007\033]*(?:\007|\033\\)", "", frame[1])
    Path(name + ".json").write_text(json.dumps(dict(rows=host.rows, frames=frames, length=clock)))
    print(name, round(clock, 2))


if __name__ == "__main__":
    binary = os.environ.get("HERDR_BIN") or shutil.which("herdr")
    for name in ("demo", "tasks"):
        host = Sandbox(binary, CONFIG + KEYS + STYLE, columns=95, rows=28)
        try:
            record(host, setup(host), name)
        finally:
            host.close()
