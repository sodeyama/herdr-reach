"""Hand a request to a new agent, in a Git worktree of its own, and stay where you are."""

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import time

from host import ReachError, config_path, folder_of, get_snapshot, here, notify, read_config, request, state_path
from terminal import choose, clean, edit, fit

KNOWN = ("claude", "codex", "gemini", "opencode")  # offered when the config names no agents
KEYS = "123456789asdfghlqwertyuiopzxcvbnm"  # without j and k, which move the selection
ELSEWHERE = {"key": "0", "label": "Another repository…", "note": ""}
KEEP_REQUESTS = 7 * 24 * 3600  # seconds


def git(folder, *arguments, timeout=10):
    environment = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    try:
        result = subprocess.run(
            ["git", "-C", str(folder), *arguments],
            env=environment, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout,
        )  # fmt: skip
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def repository(folder):
    """The main checkout of the repository a folder belongs to, or None."""
    listed = git(folder, "worktree", "list", "--porcelain")
    return listed.split("\n")[0][len("worktree ") :] if listed else None


def read_agents(settings):
    agents = settings.get("agents") or [{"name": name, "command": name} for name in KNOWN if shutil.which(name)]
    if not agents:
        raise ReachError(f"no agent found; add [[delegate.agents]] to {config_path()}")
    for agent in agents:
        if not (isinstance(agent, dict) and all(isinstance(agent.get(k), str) and agent[k] for k in ("name", "command"))):
            raise ReachError("config.toml: each [[delegate.agents]] needs a name and a command")
    return agents


def suggest_branch(text, exists, now=None):
    """A branch name from the Latin words of the request, or else from the time."""
    words = re.findall(r"[a-z0-9]+", re.sub(r"https?://\S+", "", text.split("\n")[0].lower()))
    name = "-".join(words[:5])[:40].strip("-")
    if not re.search(r"[a-z]{3}", name):
        name = time.strftime("task-%m%d-%H%M", now or time.localtime())
    candidates = [name, *(f"{name}-{number}" for number in range(2, 100))]
    return next(candidate for candidate in candidates if not exists(candidate))


def checkout_path(template, root, branch):
    """Where the worktree goes. Without a template Herdr decides."""
    if not template:
        return None
    try:
        path = template.format(repo=Path(root).name, branch=branch.replace("/", "-"))
    except (KeyError, IndexError, ValueError):
        raise ReachError('config.toml: path may contain {repo} and {branch} only') from None
    return str(Path(path).expanduser())


def choose_repository(terminal, snapshot):
    folders = sorted({folder_of(pane) for pane in snapshot["panes"]})
    with ThreadPoolExecutor(8) as pool:
        roots = sorted({root for root in pool.map(repository, folders) if root}, key=lambda root: Path(root).name)
    if not roots:
        raise ReachError("no open pane is in a Git repository")
    items = [
        {"key": KEYS[index] if index < len(KEYS) else "", "label": clean(Path(root).name), "note": "", "root": root}
        for index, root in enumerate(roots)
    ]
    item = choose(terminal, "In which repository?", items)
    return item and item["root"]


def delegate(terminal):
    settings = read_config().get("delegate", {})
    agents, snapshot = read_agents(settings), get_snapshot()
    pane = next((pane for pane in snapshot["panes"] if pane["pane_id"] == here()), {})
    folder = folder_of(pane)
    root = repository(folder)
    items = [
        {"key": KEYS[index] if index < len(KEYS) else "", "label": clean(agent["name"]), "note": "", "agent": agent}
        for index, agent in enumerate(agents)
    ]
    while True:
        place = clean(Path(root or folder).name)
        item = choose(terminal, f"New agent for {place}: which one?", [*items, ELSEWHERE])
        if item is not ELSEWHERE:
            break
        root = choose_repository(terminal, snapshot) or root
    if not item:
        return None
    name = clean(item["agent"]["name"])
    text = edit(terminal, f"What should {name} do in {place}?", action="next" if root else "start")
    if text is None:
        return None
    branch = ask_branch(terminal, root, text) if root else ""
    if branch is None:
        return None
    job = {
        "name": name, "command": item["agent"]["command"], "folder": root or folder, "branch": branch,
        "path": checkout_path(settings.get("path"), root, branch) if branch else None,
    }  # fmt: skip
    return launch(job, text)


def ask_branch(terminal, root, text):
    def exists(name):
        return git(root, "show-ref", "--verify", f"refs/heads/{name}") is not None

    branch, problem = suggest_branch(text, exists), ""
    while True:
        hint = "enter start · clear the name to work without a worktree · esc cancel"
        branch = edit(terminal, "Name of the new branch", branch, problem, hint=hint, optional=True)
        if branch is None:
            return None
        branch = branch.strip()
        if not branch or git(root, "check-ref-format", "--branch", branch) is not None:
            return branch
        problem = "Git does not accept this name"


def launch(job, text):
    """Creating a worktree can take a while, so a process of its own does it after the popup closed."""
    folder = state_path("requests")
    folder.mkdir(parents=True, exist_ok=True)
    folder.chmod(0o700)
    for old in folder.iterdir():
        if time.time() - old.stat().st_mtime > KEEP_REQUESTS:
            old.unlink()
    saved = folder / f"{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}.txt"
    # A leading dash would make the request look like an option of the agent.
    saved.write_text("\n" + text if text.startswith("-") else text, encoding="utf-8")
    subprocess.Popen(
        [sys.executable, str(Path(__file__).with_name("reach.py")), "start", json.dumps({**job, "request": str(saved)})],
        start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )  # fmt: skip


def base_of(root):
    """The newest state of the default branch, as a commit: a branch name would become the upstream."""
    git(root, "fetch", "--quiet", "origin", timeout=60)
    for name in (git(root, "symbolic-ref", "--quiet", "refs/remotes/origin/HEAD"), "origin/main", "origin/master"):
        commit = name and git(root, "rev-parse", "--verify", "--quiet", f"{name}^{{commit}}")
        if commit:
            return commit
    return None  # Herdr then starts from the current commit


def wait_for(condition, seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.2)
    return False


def start(job):
    try:
        if job["branch"]:
            created = request(
                "worktree.create", cwd=job["folder"], branch=job["branch"], base=base_of(job["folder"]),
                path=job["path"], label=None, focus=False,
            )  # fmt: skip
        else:
            created = request("workspace.create", cwd=job["folder"], focus=False)
        pane = created["root_pane"]["pane_id"]

        def screen():
            shown = request("pane.read", pane_id=pane, source="visible")
            return shown.get("read", shown)["text"].strip()

        wait_for(screen, 10)  # until the shell shows its prompt
        line = f'{job["command"]} "$(cat {shlex.quote(job["request"])})"'
        request("pane.send_input", pane_id=pane, text=line, keys=["enter"])

        def state():
            return next((a["agent_status"] for a in get_snapshot()["agents"] if a["pane_id"] == pane), None)

        wait_for(lambda: state() in ("working", "blocked", "done"), 45)
        now = state()
    except (ReachError, OSError, KeyError) as error:
        return notify(f"{job['name']} was not started", f"{clean(str(error))} · Your request: {job['request']}")
    where = job["branch"] or Path(job["folder"]).name
    if now == "blocked":  # whether to trust the folder, for example: that is for the user to decide
        return notify(f"{job['name']} asks you something before it starts", fit(where, 60))
    if not now:
        return notify(f"{job['name']} did not come up", f"Look at {where} · Your request: {job['request']}")
    return notify(f"{job['name']} is on it", fit(where, 60))
