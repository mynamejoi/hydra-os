"""The first run's stages, one record that Home's page and Claude both read and write, so neither ever asks the person
to do what they've already done:

  <root>/hydra/panel/stages.json   {"contract": "stages/v1", "<stage>": {"at": "<ISO>", "how": "<how>"}, ...,
                                    "chat": {"at": "<ISO>"}}

  film             Home's page: "done" when the film ends, "skipped" for Skip
  tour             Home's page: "done" at its last step, "skipped" when it's closed early
  first_goal       Hydra-OS: "done" once their goals hold one
  first_step       Hydra-OS: "done" once a step is recorded against a goal
  review_set       Hydra-OS: "done" when the morning review's card is allowed, "declined" when it isn't
  practice_review  Hydra-OS: "done" when a practice review runs, now only when they ask for a preview, "off" when they
                   turn the morning review off before it
  set_up           Hydra-OS: "done" once Claude has said the first session's close

A stage is missing until it's reached, and each is recorded once: the first write stands, so replaying the film or
the tour never undoes it. Home's page writes only its own two, through POST /api/stage. A record from before these
stages keeps its place: its welcome reads as the film, as it was what came before the goal then, and a practice review
that ran or was turned off reads as the morning review's answer, so nobody sees the first run twice.

"chat" isn't a stage: it's when the person last sent a message while the first session was under way, written by the
message hook on each one (chat_now), so Home's page knows the chat has the next move and fades back until what it
waits for lands. Writes that arrive together,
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
PAGE = {"film": ("done", "skipped"), "tour": ("done", "skipped")}
OWN = {"first_goal": ("done",), "first_step": ("done",), "review_set": ("done", "declined"),
       "practice_review": ("done", "off"), "set_up": ("done",)}
STAGES = dict(PAGE, **OWN)
OLD = {"film": ("welcome", {"done": "done", "skipped": "skipped"}),  # a record from before, read in the new stages' terms
       "review_set": ("practice_review", {"done": "done", "off": "declined"})}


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
    """The stages a record holds that are one of STAGES with one of its own hows and a time, with an older record's
    read as OLD says where the new stage is missing."""
    out = {}
    doc = doc if isinstance(doc, dict) else {}
    for name, hows in STAGES.items():
        entry = doc.get(name)
        if isinstance(entry, dict) and entry.get("how") in hows and _when(entry.get("at")):
            out[name] = {"at": entry["at"], "how": entry["how"]}
    for name, (was, hows) in OLD.items():
        entry = doc.get(was)
        if name not in out and isinstance(entry, dict) and entry.get("how") in hows and _when(entry.get("at")):
            out[name] = {"at": entry["at"], "how": hows[entry["how"]]}
    return out


def _chat(doc):
    entry = doc.get("chat") if isinstance(doc, dict) else None
    return {"at": entry["at"]} if isinstance(entry, dict) and _when(entry.get("at")) else None


def _goal_kept(root):
    doc = files.read_json(os.path.join(root, "yours", "goals.json"), {})
    goals = doc.get("goals") if isinstance(doc, dict) else None
    return any(isinstance(g, dict) and isinstance(g.get("text"), str) for g in goals or [])


def read(root, now=None, chat=True):
    """Every stage reached, {stage: {"at", "how"}}, and "chat", {"at"}, once a first-session message has come, as
    Home's page reads them each second (GET /api/panel). A goal their goals hold records first_goal here, the first
    time it's seen, so the page reading the file finds it too."""
    doc = files.read_json(path(root), {})
    have = _clean(doc)
    if "first_goal" not in have and _goal_kept(root):
        mark(root, "first_goal", "done", now)
        doc = files.read_json(path(root), {})
        have = _clean(doc)
    if chat and _chat(doc):
        have["chat"] = _chat(doc)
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
        doc = files.read_json(path(root), {})
        have[name] = {"at": when, "how": how}
        files.write_json(path(root), dict({"contract": CONTRACT}, **have, **({"chat": _chat(doc)} if _chat(doc) else {}),
                                          **({"told": doc["told"]} if isinstance(doc.get("told"), list) else {})))
    return True


def told(root, what):
    """Whether a once-only line of the first session's has been said ("preview"): the record's "told"."""
    doc = files.read_json(path(root), {})
    return isinstance(doc, dict) and isinstance(doc.get("told"), list) and what in doc["told"]


def tell(root, what):
    """Keep a once-only line as said, in the record's "told", beside the stages it changes nothing of."""
    with _locked(root):
        doc = files.read_json(path(root), None)
        if not isinstance(doc, dict):
            return
        said = [w for w in doc.get("told") or [] if isinstance(w, str)]
        if what not in said:
            files.write_json(path(root), dict(doc, told=said + [what]))


def chat_now(root, now=None):
    """A first-session message has come: "chat" is now, so Home's page fades back until what the chat is doing lands.
    Written on each one until set_up, and never after; nothing is written for a home with no record yet."""
    when = (now or datetime.datetime.now().astimezone()).replace(microsecond=0).isoformat()
    with _locked(root):
        doc = files.read_json(path(root), None)
        if not isinstance(doc, dict) or "set_up" in _clean(doc):
            return False
        files.write_json(path(root), dict({"contract": CONTRACT}, **_clean(doc), chat={"at": when},
                                          **({"told": doc["told"]} if isinstance(doc.get("told"), list) else {})))
    return True


ORDER = ("film", "first_goal", "tour", "first_step", "review_set", "practice_review", "set_up")
SAID = {"film": "film", "tour": "tour", "first_goal": "first goal", "first_step": "first step",
        "review_set": "morning review", "practice_review": "practice review", "set_up": "set up"}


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

