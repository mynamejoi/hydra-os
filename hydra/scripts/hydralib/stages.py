"""The first run's stages, one record that Home's page and Claude both read and write, so neither ever asks the person
to do what they've already done:

  <root>/hydra/panel/stages.json   {"contract": "stages/v1", "<stage>": {"at": "<ISO>", "how": "<how>"}, ...}

  welcome          Home's page: "done" when they press Show me around, "skipped" for Skip for now
  tour             Home's page: "done" at its last step, "skipped" when they skip it
  handoff          Home's page: "done" when the hand-off card first shows
  first_goal       Hydra-OS: "done" once their goals hold one
  practice_review  Hydra-OS: "done" when the practice review runs on day one, "off" when they turn the morning review
                   off before it
  set_up           Hydra-OS: "done" once Claude has said the first day's close

A stage is missing until it's reached, and each is recorded once: the first write stands, so replaying the welcome or
the tour never undoes it. Home's page writes only its own three, through POST /api/stage. Writes that arrive together,
from a threading server's posts or from the hook and hydra at once, each keep their stage: every read-modify-write
holds a thread lock and flock on <root>/hydra/panel/stages.lock, and the file is replaced whole (files.write_json).
Python 3.9 standard library only."""
import contextlib
import datetime
import fcntl
import os
import threading

from . import files

CONTRACT = "stages/v1"
_THREADS = threading.Lock()  # this process's threads, before the file lock every process takes
PAGE = {"welcome": ("done", "skipped"), "tour": ("done", "skipped"), "handoff": ("done",)}
OWN = {"first_goal": ("done",), "practice_review": ("done", "off"), "set_up": ("done",)}
STAGES = dict(PAGE, **OWN)


def path(root):
    return os.path.join(root, "hydra", "panel", "stages.json")


@contextlib.contextmanager
def _locked(root):
    """One writer at a time, across threads and processes: a thread lock, then flock on stages.lock beside the record.
    The lock file is empty and only ever made, never written."""
    with _THREADS:
        lock = os.path.join(root, "hydra", "panel", "stages.lock")
        files.folder(os.path.dirname(lock))
        fd = os.open(lock, os.O_RDONLY | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            os.close(fd)  # closing it lets the flock go


def _when(value):
    try:
        t = datetime.datetime.fromisoformat(str(value))
    except ValueError:
        return None
    return t if t.tzinfo else None


def _clean(doc):
    """The stages a record holds that are one of STAGES with one of its own hows and a time."""
    out = {}
    for name, hows in STAGES.items():
        entry = doc.get(name) if isinstance(doc, dict) else None
        if isinstance(entry, dict) and entry.get("how") in hows and _when(entry.get("at")):
            out[name] = {"at": entry["at"], "how": entry["how"]}
    return out


def _goal_kept(root):
    doc = files.read_json(os.path.join(root, "yours", "goals.json"), {})
    goals = doc.get("goals") if isinstance(doc, dict) else None
    return any(isinstance(g, dict) and isinstance(g.get("text"), str) for g in goals or [])


def read(root, now=None):
    """Every stage reached, {stage: {"at", "how"}}. A goal their goals hold records first_goal here, the first time
    it's seen, so the page reading the file finds it too."""
    have = _clean(files.read_json(path(root), {}))
    if "first_goal" not in have and _goal_kept(root):
        mark(root, "first_goal", "done", now)
        have = _clean(files.read_json(path(root), {}))
    return have


def done(root, name):
    """Whether a stage is reached, however it went."""
    return name in _clean(files.read_json(path(root), {}))


def start(root):
    """The record a new home starts with, none reached: setup makes it, so an update can tell a home that has the
    first run's stages from one from before them."""
    with _locked(root):
        if not os.path.exists(path(root)):
            files.write_json(path(root), {"contract": CONTRACT})


def mark(root, name, how, now=None):
    """Record a stage once. True when it's new; False when it was already recorded, which changes nothing. A name or
    how that isn't one of STAGES' is a ValueError."""
    if how not in STAGES.get(name, ()):
        raise ValueError("not a stage")
    when = (now or datetime.datetime.now().astimezone()).replace(microsecond=0).isoformat()
    with _locked(root):  # read, add and write as one, so a stage written at the same moment is never lost
        have = _clean(files.read_json(path(root), {}))
        if name in have:
            return False
        have[name] = {"at": when, "how": how}
        files.write_json(path(root), dict({"contract": CONTRACT}, **have))
    return True


ORDER = ("welcome", "tour", "handoff", "first_goal", "practice_review", "set_up")
SAID = {"welcome": "welcome", "tour": "tour", "handoff": "hand-off", "first_goal": "first goal",
        "practice_review": "practice review", "set_up": "set up"}


def _after(start, at):
    """Minutes from start to at, said short: "+0 min", "+12 min", "+2 h 5 min", "+3 days"."""
    m = max(0, int((at - start).total_seconds() // 60))
    if m >= 24 * 60:
        return "+%d day%s" % (m // (24 * 60), "" if m // (24 * 60) == 1 else "s")
    return "+%d h %d min" % (m // 60, m % 60) if m >= 60 else "+%d min" % m


def report_lines(root):
    """Copy a report's lines on how the first days went, as times only, never a record: the first day's stages, each
    from the first one reached, and each page's setup, from when it was added (its setup request) to when its setup was
    done. [] while there's none of either."""
    have = _clean(files.read_json(path(root), {}))
    reached = sorted((_when(have[n]["at"]), n) for n in ORDER if n in have)
    out = []
    if reached:
        start = reached[0][0]
        out.append("First day: %s." % "; ".join("%s %s%s" % (SAID[n], _after(start, at), " (%s)" % have[n]["how"] if have[n]["how"] != "done" else "")
                                                   for at, n in reached))
    asked, finished = {}, {}
    for line in files.read_lines(os.path.join(root, "hydra", "panel", "requests.jsonl")):
        at = _when(line.get("at"))
        if not at or not isinstance(line.get("id"), str):
            continue
        if line.get("kind") == "setup" and isinstance(line.get("app"), str) and line["app"]:
            first = asked.get(line["app"])
            if not first or at < first[0]:
                asked[line["app"]] = (at, line["id"])
        elif line.get("done") is True:
            finished.setdefault(line["id"], at)
    for app in sorted(asked):
        at, rid = asked[app]
        out.append("%s: added %s, %s." % (app, at.strftime("%b %-d %H:%M"),
                                          "set up %s" % _after(at, finished[rid]) if rid in finished else "not set up yet"))
    return out

