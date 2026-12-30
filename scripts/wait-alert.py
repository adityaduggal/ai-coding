#!/usr/bin/env python3
"""Hook: tell the owner on Telegram that work is done, and remind while a session waits.

Runs on PermissionRequest (a permission, a question or a plan), on Stop (the end of an
answer) and on UserPromptSubmit (the owner answered). Design: docs/specs/telegram-messages.md.

The hook saves the wait and returns at once. One watcher process for all sessions sends
"work done" at once, with the times, the agents and the use of the Claude limits
(scripts/lib/runstats.py). A session that waits also gets a reminder after 2 minutes and every
10 minutes for 1 hour. Finished work (a result: line and no question) gets none. No reminder
from 22:00 to 08:00. No message has a question, answer, code or command:
Telegram is another company. Without ~/.config/aic-loop/telegram.env it does nothing.

The watcher starts a new one when this script or lib/ changes. A stop also records which
session worked on the branch, for the "Merged" message.

A stop that sends nothing writes why in ~/.local/state/aic-loop/wait.log.

Usage:
    wait-alert.py              hook, JSON on stdin
    wait-alert.py --watch      the watcher
    wait-alert.py --limits ID  save the Claude limits at the start of session ID
    wait-alert.py --samples    send one sample of each kind of message to the owner

It never blocks a session: every error ends with exit 0. Python 3.8.
"""

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import notify  # noqa: E402
import runstats  # noqa: E402

# Minutes after the start of the wait (rules of #224). At most 7 reminders.
SLOTS = (2, 12, 22, 32, 42, 52, 62)
TICK = 30
MAX_TRIES = 5  # for "work done" when Telegram does not take it
NIGHT = (22, 8)  # local hours
ENDED = "your next message"
PERMISSION = "a permission"
KINDS = {"AskUserQuestion": "a question", "ExitPlanMode": "a plan to approve"}
# The last lines of an answer of a background session (the harness asks for them).
DONE = re.compile(r"^result:", re.MULTILINE)
NEEDS = re.compile(r"^(needs input|failed):", re.MULTILINE)
NOT_THE_OWNER = ("<task-notification>", "[SYSTEM NOTIFICATION")
BRANCH = re.compile(r"[a-z]+/(\d+)-[\w.-]+$")
TRANSCRIPT_TAIL = 2000000  # bytes. The last branch is near the end
TITLE_LIMIT = 200
LOG_LINES = 500  # rules/logs.md
STATE_KEPT = 7 * 86400  # seconds, for the files of limits/ and workers/
FAILED = ("FAILURE", "ERROR", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED", "STARTUP_FAILURE")


def main(argv):
    try:
        if argv[:1] == ["--limits"]:
            save_start_limits(argv[1])
        elif argv == ["--watch"]:
            watch()
        elif argv == ["--samples"]:
            return 0 if all([notify.send(sample) for sample in samples()]) else 2
        elif notify.credentials():
            hook(json.load(sys.stdin))
    except Exception as error:  # an alert must never disturb the session
        log("error: %s" % type(error).__name__)
    return 0


def hook(data):
    path = wait_file(data["session_id"])
    event = data["hook_event_name"]
    if event == "UserPromptSubmit":
        if not (data.get("prompt") or "").lstrip().startswith(NOT_THE_OWNER):
            path.unlink(missing_ok=True)
            if not limits_file(data["session_id"]).exists():  # the first message of the session
                start(["--limits", data["session_id"]])
        return
    if event == "Stop":
        remember_worker(data)
    old = read_wait(path) or {}
    wait = {
        "session": data["session_id"],
        "kind": KINDS.get(data.get("tool_name"), PERMISSION),
        "since": time.time(),
        "cwd": data.get("cwd") or ".",
        "transcript": data.get("transcript_path") or "",
        "job": job_id(),
        "sent": 0,
        "shift": 0,
        "done": False,
        "final": False,  # finished, and nothing to answer: no reminder
        "told": False,
    }
    if event == "Stop":
        answer = data.get("last_assistant_message") or ""
        wait["kind"] = ENDED
        wait["done"] = bool(DONE.search(answer))
        wait["final"] = wait["done"] and not NEEDS.search(answer)
        running = len(data.get("background_tasks") or []) + len(data.get("session_crons") or [])
        if running and not (wait["done"] or NEEDS.search(answer)):
            log("no message: %d background tasks run and the answer has no result line" % running)
            # A permission of a background agent stays. An old end of work does not.
            if old.get("kind") == ENDED:
                path.unlink(missing_ok=True)
            return
        if old.get("kind") == ENDED:  # no message of the owner in between: the same wait
            if not old.get("final"):  # a question after finished work has its own times
                wait.update({key: old[key] for key in ("since", "sent", "shift")})
            wait["told"] = old["told"]
            wait["done"] = wait["done"] or old["done"]
    drop_old(path.parent)  # a finished wait stays, so that "work done" is sent once
    save(path, wait)
    start_watcher()


def state_dir():
    return Path.home() / ".local" / "state" / "aic-loop"


def wait_file(session):
    name = re.sub(r"[^\w-]", "", session)
    return state_dir() / "waits" / (name + ".json")


def save(path, wait):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(wait))
    temporary.replace(path)


def read_wait(path):
    try:
        wait = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    return wait if "sent" in wait else None  # not one of the old format


def read_waits():
    found = [(path, read_wait(path)) for path in sorted((state_dir() / "waits").glob("*.json"))]
    # Finished work that was told needs nothing more from the watcher.
    return [(path, wait) for path, wait in found if wait and not (wait.get("final") and wait["told"])]


def log(line):
    try:
        path = state_dir() / "wait.log"
        path.parent.mkdir(parents=True, exist_ok=True)
        lines = path.read_text().splitlines() if path.exists() else []
        lines.append("%s %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), line))
        path.write_text("\n".join(lines[-LOG_LINES:]) + "\n")
    except OSError:
        pass


def worker_file(slug, branch):
    return state_dir() / "workers" / (re.sub(r"[^\w-]", "-", slug + "/" + branch) + ".json")


def remember_worker(data):
    """Save which session works on the branch. "Merged" may come from another session."""
    cwd = data.get("cwd") or "."
    branch = work_branch({"cwd": cwd, "transcript": data.get("transcript_path") or ""})[0]
    slug = repo_slug(cwd) if branch else ""
    if not slug:
        return
    path = worker_file(slug, branch)
    drop_old(path.parent)
    save(path, {"session": data["session_id"], "job": job_id()})


def job_id():
    return Path(os.environ.get("CLAUDE_JOB_DIR") or "").name


def session_line(who):
    """who has "session" and "job". An empty text when both are empty."""
    name = name_of(who, sessions() or [])
    return "💬 Session: %s" % name if name else ""


def worker_line(slug, branch):
    """The session line of the session that worked on the branch, or an empty text."""
    try:
        who = json.loads(worker_file(slug, branch).read_text())
    except (OSError, ValueError):
        return ""
    return session_line(who)


def own_line():
    """The session line of the session that runs this process, or an empty text."""
    return session_line({"session": os.environ.get("CLAUDE_CODE_SESSION_ID") or "", "job": job_id()})


def drop_old(folder):
    for old in folder.glob("*.json"):
        if time.time() - old.stat().st_mtime > STATE_KEPT:
            old.unlink()


def limits_file(session):
    return state_dir() / "limits" / wait_file(session).name


def save_start_limits(session):
    path = limits_file(session)
    drop_old(path.parent)
    found = runstats.read_limits()
    if found:
        save(path, found)


def start_watcher():
    start(["--watch"])


def start(arguments):
    """A process of this script that goes on after the hook returned."""
    subprocess.Popen(
        [sys.executable, str(Path(__file__).resolve())] + arguments,
        cwd=str(Path.home()),  # the worktree may be removed in the meantime
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def watch():
    """Serve all waits until none is left. Only one watcher runs."""
    loaded = code_stamp()
    while read_waits():
        lock = take_lock()
        if lock is None:
            return
        with lock:
            while read_waits() and code_stamp() == loaded:
                tick()
                time.sleep(TICK)
        if code_stamp() != loaded:  # Python keeps the old code: a new process takes over
            start(["--watch"])  # the lock is free now
            return
        # The loop looks again: a hook may have saved a wait while this one still held the lock.


def code_stamp():
    """The times of the files of this code. A pull changes them."""
    script = Path(__file__).resolve()
    files = [script] + sorted((script.parent / "lib").glob("*.py"))
    return [path.stat().st_mtime_ns for path in files]


def take_lock():
    """The open lock file, or None when another watcher holds it."""
    path = state_dir() / "watch.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    lock = open(str(path), "w")
    try:
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        lock.close()
        return None
    return lock


def tick():
    now = time.time()
    waits = read_waits()
    for path, wait in waits:
        if wait["done"] and not wait["told"]:  # at once, day and night
            wait["tries"] = wait.get("tries", 0) + 1
            sent = send(message("done", [wait], extra=summary(wait)))
            wait["told"] = sent or wait["tries"] >= MAX_TRIES
            update(path, wait)
    open_waits = [(path, wait) for path, wait in waits if not wait.get("final")]
    if any(due_at(wait) <= now for _, wait in open_waits):
        remind(now, open_waits)


def summary(wait):
    try:
        start_limits = json.loads(limits_file(wait["session"]).read_text())
    except (OSError, ValueError):
        start_limits = None
    return runstats.facts(wait["transcript"], start_limits, runstats.read_limits())


def due_at(wait):
    return wait["since"] + 60 * SLOTS[wait["sent"]] + wait["shift"]


def remind(now, waits):
    """One message that lists all sessions that wait. Only the due ones use up a reminder."""
    old_enough = [(path, wait) for path, wait in waits if now - wait["since"] >= 60 * SLOTS[0]]
    rows = sessions()
    if rows is None:
        log("no reminder: claude agents did not answer")
        for path, wait in old_enough:
            if due_at(wait) <= now:
                advance(path, wait)
        return
    alive, due = [], []
    for path, wait in old_enough:
        if still_waits(wait, rows):
            alive.append(wait)
            if due_at(wait) <= now:
                due.append((path, wait))
        elif due_at(wait) <= now:
            log("no reminder: session %s no longer waits" % name_of(wait))
            if same(read_wait(path), wait):
                path.unlink(missing_ok=True)
    if not due:
        return
    hour = time.localtime(now).tm_hour
    if hour >= NIGHT[0] or hour < NIGHT[1]:
        log("no reminder: night")
    else:
        lead = max((wait for _, wait in due), key=lambda wait: wait["sent"])
        kind = "permission" if lead["kind"] == PERMISSION and lead["sent"] == 0 else "input"
        send(message(kind, alive, lead["sent"]))
    for path, wait in due:
        if wait["sent"] == 0:
            align(wait, [other for other in alive if 0 < other["sent"] < len(SLOTS)])
        advance(path, wait)


def align(wait, older):
    """Move the later reminders of a new wait to the times of an older one: one message for both."""
    if older:
        next_one = dict(wait, sent=1, shift=0)
        wait["shift"] = (due_at(older[0]) - due_at(next_one)) % (60 * (SLOTS[2] - SLOTS[1]))


def advance(path, wait):
    wait["sent"] += 1
    if wait["sent"] < len(SLOTS):
        update(path, wait)
    elif same(read_wait(path), wait):
        path.unlink(missing_ok=True)


def same(found, wait):
    return bool(found) and (found["since"], found["kind"]) == (wait["since"], wait["kind"])


def update(path, wait):
    """Save, unless the owner answered or the hook saved a newer wait."""
    if same(read_wait(path), wait):
        save(path, wait)


def send(text):
    if notify.send(text):
        return True
    log("no message: Telegram did not take it")
    return False


def sessions():
    """The sessions that Claude Code knows, or None when it does not answer."""
    try:
        return json.loads(run(["claude", "agents", "--json", "--all"]))
    except ValueError:
        return None


def still_waits(wait, rows):
    """True when Claude Code shows that the session waits. A closed session is not in the list."""
    ended = wait["kind"] == ENDED  # an idle session has no open dialog: the owner answered it
    for row in rows:
        background = wait["job"] and row.get("id") == wait["job"]
        if row.get("status"):  # its process runs. After /clear the row has a new session id
            if row.get("sessionId") == wait["session"]:
                # A background shell keeps a session busy that is "done" or "blocked".
                states = ("waiting", "idle") if ended else ("waiting",)
                return row["status"] in states or (ended and row.get("state") in ("done", "blocked"))
        elif background:  # a background session at rest
            return row.get("state") in (("done", "blocked") if ended else ("blocked",))
    return False


def name_of(wait, rows=()):
    """The name of the session, read now so that a rename shows. Without one, the short id.

    The job comes first: after /clear a background session has a new session id."""
    for key, value in (("id", wait["job"]), ("sessionId", wait["session"])):
        for row in rows:
            if value and row.get(key) == value and row.get("name"):
                return row["name"]
    return wait["job"] or wait["session"][:8]


def message(kind, waits, number=0, extra=()):
    """number is the slot: 0 the first reminder, len(SLOTS) - 1 the last one."""
    facts = []
    rows = sessions() or []
    for wait in waits:
        facts += work(wait, rows)
    headline = None
    if kind == "input" and number == len(SLOTS) - 1:
        headline = "Last reminder. No more messages for this wait"
    elif kind == "input" and number:
        headline = "Still waiting, reminder %d" % number
    if len(waits) > 1:
        headline = "%s: %d sessions wait" % (headline or "Waiting for your input", len(waits))
    return notify.compose(kind, facts + list(extra), headline)


def work(wait, rows):
    """What a session works on, one fact on each line."""
    branch, issue = work_branch(wait)
    slug = repo_slug(wait["cwd"])
    first = ["📦 " + (slug.split("/")[-1] or Path(wait["cwd"]).name)]
    facts = []
    if issue:
        number = notify.number_link(slug, "issues", int(issue)) if slug else "#" + issue
        first += [" · ", number]
        facts = pull_request(wait["cwd"], branch, slug)
    if wait["kind"] != ENDED:
        facts.append("❓ Waits for: %s" % wait["kind"])
    facts.append("💬 Session: %s, since %s" % (name_of(wait, rows), notify.clock(wait["since"])))
    return [notify.joined(*first)] + facts


def work_branch(wait):
    """The branch <type>/<issue>-<slug> and its issue. After ExitWorktree only the transcript has it."""
    names = [run(["git", "branch", "--show-current"], wait["cwd"])]
    names += reversed(re.findall(r'"gitBranch":"([^"]+)"', tail(wait["transcript"])))
    for name in names:
        match = BRANCH.match(name)
        if match:
            return name, match.group(1)
    return "", ""


def tail(path):
    try:
        with open(path, "rb") as file:
            file.seek(max(0, os.path.getsize(path) - TRANSCRIPT_TAIL))
            return file.read().decode(errors="replace")
    except OSError:
        return ""


def repo_slug(cwd):
    """owner/repo of a GitHub remote, or an empty text."""
    remote = run(["git", "remote"], cwd).split("\n")[0]
    url = run(["git", "remote", "get-url", remote], cwd) if remote else ""
    found = re.search(r"github\.com[:/]([\w.-]+/[\w.-]+?)(\.git)?/?$", url)
    return found.group(1) if found else ""


def pull_request(cwd, branch, slug):
    fields = "number,title,state,isDraft,statusCheckRollup"
    found = run(
        ["gh", "pr", "list", "--head", branch, "--state", "all", "--limit", "1", "--json", fields], cwd
    )
    prs = json.loads(found or "null")
    if prs is None:
        return []  # GitHub did not answer
    if not prs:
        return ["🏁 No pull request yet"]
    number = prs[0]["number"]
    ref = notify.number_link(slug, "pull", number) if slug else "#%d" % number
    return [
        notify.joined("🔀 PR ", ref, ": ", prs[0]["title"][:TITLE_LIMIT]),
        "🏁 %s" % result(prs[0]),
    ]


def result(pr):
    if pr["state"] == "MERGED":
        return "Merged"
    if pr["state"] == "CLOSED":
        return "Closed without a merge"
    return "%s, %s" % ("Draft" if pr["isDraft"] else "Ready", checks(pr["statusCheckRollup"]))


def checks(rollup):
    states = [check.get("conclusion") or check.get("state") or "" for check in rollup]
    if any(state in FAILED for state in states):
        return "checks failed"
    if not states or any(state in ("", "PENDING", "EXPECTED") for state in states):
        return "checks not finished"
    return "checks passed"


def samples():
    """One message of each kind, with made-up work."""
    facts = [
        notify.joined("📦 ai-coding · ", notify.number_link("adityaduggal/ai-coding", "issues", 224)),
        "🧪 This is a sample",
    ]
    return [notify.compose(kind, facts, None) for kind in notify.KINDS]


def run(command, cwd=None):
    """The output, or an empty text when the command fails."""
    try:
        done = subprocess.run(
            command, cwd=cwd, capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout.strip() if done.returncode == 0 else ""


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
