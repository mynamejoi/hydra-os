"""Research's saves, each with its Undo: a topic added on the page or in the chat, a topic Research stops or starts
looking into again, a general topic set in the chat, and a goal Research stops scouting. The page reaches this script
through Hydra-OS's own server, and Claude through `hydra act learning ...`; both run it the same way, with an argument
list and never a shell.

    python3 scripts/act.py add-project --words=<the topic, in their words> [--yes]
    python3 scripts/act.py unadd-project --project=<id> [--yes]
    python3 scripts/act.py stop --row=<topic id> [--yes]
    python3 scripts/act.py start --row=<topic id> [--yes]
    python3 scripts/act.py set-topic --project=<id> --topic=<topic id> [--yes]
    python3 scripts/act.py unset-topic --project=<id> --topic=<the topic it had, or matched> [--yes]
    python3 scripts/act.py skip-goal --goal=<goal id> [--yes]
    python3 scripts/act.py unskip-goal --goal=<goal id> [--yes]
    python3 scripts/act.py projects | scouted | topics | was | goals | skipped | looking | stopped   # a field's ids, as JSON

Every command takes --record DIR (else Research's own folder under HYDRA_ROOT) and, for tests, --now ISO.

Without --yes it's the check: it writes nothing and says what it would save. With --yes it's the save: it checks every
field again itself, writes store/projects.json or store/goals.json whole or not at all (0600), then draws say.json,
home.json, the angles offer and the page again, in code. Its last line on stdout is one JSON object, {"ok", "said"},
with "undo" when the save gives its Undo fields of its own. A refusal is {"ok": false, "said": <why>}, exit 2.

- **A topic added** is matched to Research's general topics (search.added_topics), and kept as a project of kind
  "topic". The page's field refuses words no general topic is near, a topic Research already looks into and one
  it was told to stop; in the chat, words nothing is near are kept, for Claude to set the nearest topic.
- **Stop and start** take a row of the page's list, a general topic: stop puts it in goals.json's "stopped", start
  takes it out, and each is the other's Undo, byte for byte. On the page each answers in two words ("Stopped
  looking.", "Started again."), beside the row that names the topic; in the chat, with the topic and its day.
- A project's name stays in store/projects.json, never in say.json, home.json, a query or shared/. What's said back
  names its general topic, never its name.
- A topic's Undo puts back the topic the project had just before, or `matched`, the ones its own words match; a
  goal's, that it's scouted again.
- `none` is a topic id too: Claude sets it when nothing in Research's list is near a goal, and Research then says
  plainly it has no general searches for it, and no longer asks Claude for one.
- `by` is who saved a project, `page` or `chat`, from HYDRA_BY.

Standard library only, Python 3.9 or newer.
"""
from __future__ import annotations

import json
import os
import re
import sys

import common
import draw
import looking
import plan as planner
import say as say_file
import search
import store

SAID_MOST = 200
LINK = re.compile(r"[a-z][a-z0-9+.-]*://|www\.|\b[\w-]+(\.[\w-]+)*\.[a-z]{2,}\b", re.I)
KEY = re.compile(r"[A-Za-z0-9_\-]{24,}")
FOLDER = re.compile(r"(^|\s)(~|/Users/|/home/)")
EMAIL = re.compile(r"\S+@\S+\.\S+")
PHONE = re.compile(r"\+?\(?\d[\d ().-]{6,}\d")
CONTROL = re.compile(r"[\x00-\x1f\x7f]")
FIELDS = {"add-project": ("words",), "unadd-project": ("project",), "stop": ("row",), "start": ("row",),
          "set-topic": ("project", "topic"), "unset-topic": ("project", "topic"), "skip-goal": ("goal",),
          "unskip-goal": ("goal",)}
LISTS = ("projects", "scouted", "topics", "was", "goals", "skipped", "looking", "stopped")
MATCHED = "matched"   # a topic's Undo to the ones the project's own words match
NOTHING_NEAR = "nothing near it"   # search.NONE's words
SAVES = tuple(FIELDS)


class Refused(Exception):
    """Why a save can't go ahead, in a person's words."""


def answer_line(ok: bool, said: str, **extra) -> int:
    print(json.dumps({"ok": ok, "said": " ".join(str(said).split())[:SAID_MOST], **extra}, ensure_ascii=False))
    return 0 if ok else 2


def parse(argv: list) -> tuple:
    """(verb, record, fields, yes, now): the verb, then --record, each of its fields at most once as --<field>=<value>,
    and --yes for the save. --now is for tests; the server never sends it."""
    if not argv or argv[0] not in SAVES + LISTS:
        raise Refused(f"{common.TITLE} has no such save.")
    verb, rest = argv[0], list(argv[1:])
    record, now, yes, fields = None, None, False, {}
    while rest:
        a = rest.pop(0)
        if a == "--yes":
            yes = True
        elif a in ("--record", "--now"):
            if not rest:
                raise Refused("That save is missing a value.")
            if a == "--record":
                record = rest.pop(0)
            else:
                now = rest.pop(0)
        elif a.startswith("--record="):
            record = a.split("=", 1)[1]
        elif a.startswith("--now="):
            now = a.split("=", 1)[1]
        elif a.startswith("--") and "=" in a:
            name, value = a[2:].split("=", 1)
            if name not in FIELDS.get(verb, ()) or name in fields:
                raise Refused("That isn't one of this save's fields, each once.")
            fields[name] = value
        else:
            raise Refused("That isn't one of this save's fields, each once.")
    if any(k not in fields for k in FIELDS.get(verb, ())):
        raise Refused("This save is missing one of its fields.")
    return verb, record, fields, yes, now


def typed(text, most: int) -> str:
    """The person's own line, as it's kept: one line of 1 to `most` characters, with no link, address, key, folder,
    phone number or control character."""
    if not isinstance(text, str) or CONTROL.search(text):
        raise Refused("That needs to be one line of plain text.")
    line = " ".join(text.split())
    if not 1 <= len(line) <= most:
        raise Refused(f"That needs to be 1 to {most} characters.")
    if LINK.search(line) or EMAIL.search(line):
        raise Refused("That can't hold a link or an address.")
    if KEY.search(line):
        raise Refused("That can't hold a key or a code.")
    if FOLDER.search(line):
        raise Refused("That can't hold a folder's path.")
    if any(sum(c.isdigit() for c in m.group()) >= 10 for m in PHONE.finditer(line)):
        raise Refused("That can't hold a phone number.")
    return line


def by() -> str:
    return "chat" if os.environ.get("HYDRA_BY") == "chat" else "page"


# What Stop looking and Start again say on the page: the kit puts it in the button's place, a narrow column at the
# row's end, beside the row that already names the topic. Two words say what the press did on one line there, with
# their Undo under them, at every width. In the chat the answer names the topic and when Research looks again.
ROW_SAID = {"stop": "Stopped looking.", "start": "Started again."}


def topic_words(tid: str) -> str:
    return NOTHING_NEAR if tid == search.NONE else search.topics(search.load()).get(tid, "")


def redraw(rec, root, now) -> None:
    draw.everything(rec, root, now)


def scouted(rec, root) -> dict:
    return {p["id"]: p for p in store.all_projects(rec, root)}


def goal_ids(root, rec, scouting: bool) -> list:
    skip = store.skipped(rec)
    return [g["id"] for g in store.active_goals(root) if (g["id"] not in skip) == scouting]


def looking_ids(rec, root) -> list:
    """The rows of the page's list: each general topic Research looks into, by its row's id (search.row_id)."""
    return sorted(r["topic"] for r in looking.rows(rec, root, common.now(None))["rows"])


def stopped_ids(rec, root) -> list:
    """The page's Stopped rows: each topic the person stopped that a goal or an addition of theirs still has."""
    return sorted(r["topic"] for r in looking.rows(rec, root, common.now(None))["stopped"])


def same(tid, ids) -> bool:
    """Whether a topic is one of these rows, or a twin of one (search.twins)."""
    return bool(set(search.twins(tid, search.load())) & set(ids))


def row_words(rec, root, now, tid: str, which: str = "rows") -> str:
    """What a row of the page's list looks into, in its general words, as the row's own label has it."""
    want = set(search.twins(tid, search.load()))
    r = next((r for r in looking.rows(rec, root, now)[which] if r["topic"] in want), None)
    return r["words"] if r else search.name_of(tid, search.load())


def first_look(rec, root, now, tid: str) -> str:
    """When a topic is looked into next, as a save says it: "Monday", "today", "Mon Jan 25", or "" with the review off."""
    day = planner.next_looks(rec, root, now, today_review=say_file.practice_due(root)).get(tid)
    return looking.day_name(day, now.astimezone().date()) if day else ""


def do_add_project(rec, root, f: dict, yes: bool, now) -> int:
    name = typed(f["words"], store.NAME)
    if any(p["name"].lower() == name.lower() for p in store.all_projects(rec, root, stopped_too=True)):
        raise Refused("That's already on your list.")
    if len(store.projects(rec)) >= store.MOST_PROJECTS:
        raise Refused(f"{common.TITLE} looks into {store.MOST_PROJECTS} things you added at most. Take one off first.")
    doc = search.load()
    tid = next(iter(search.added_topics(name, doc)), None)
    if tid is None and by() == "page":
        raise Refused("Research has no general searches near that yet. Try other words, or tell Claude in the chat.")
    if tid and same(tid, store.stopped(rec)):
        raise Refused(f"You stopped looking into {row_words(rec, root, now, tid, 'stopped')}. Start it again under Stopped.")
    if tid and same(tid, looking_ids(rec, root)):
        raise Refused(f"Research already looks into {row_words(rec, root, now, tid)}.")
    if not yes:
        return answer_line(True, f"Look into {search.name_of(tid, doc, maker=search.maker(name))}." if tid
                           else "Add it, for Claude to set what it's looked into as.")
    try:
        p = store.add_project(rec, name, now, by(), kind=store.TOPIC)
    except ValueError as e:
        raise Refused(str(e)) from None
    redraw(rec, root, now)
    when = first_look(rec, root, now, tid) if tid else ""
    what = row_words(rec, root, now, tid) if tid else ""
    said = (f"Research looks into {what} from {when}." if when else
            f"Research looks into {what} once the morning review is on." if tid else
            "Added. Research has no general searches for it yet.")
    return answer_line(True, said, undo={"project": p["id"]})


def do_stop(rec, root, f: dict, yes: bool, now) -> int:
    tid = f["row"]
    if tid not in looking_ids(rec, root):
        raise Refused("That isn't one of the topics Research looks into.")
    what = row_words(rec, root, now, tid)
    if not yes:
        return answer_line(True, f"Stop looking into {what}.")
    store.stop_topic(rec, tid)
    redraw(rec, root, now)
    return answer_line(True, ROW_SAID["stop"] if by() == "page" else f"Research stopped looking into {what}.")


def do_start(rec, root, f: dict, yes: bool, now) -> int:
    tid = f["row"]
    if tid not in stopped_ids(rec, root):
        raise Refused("That isn't a topic Research stopped looking into.")
    what = row_words(rec, root, now, tid, "stopped")
    if not yes:
        return answer_line(True, f"Look into {what} again.")
    store.start_topic(rec, tid)
    redraw(rec, root, now)
    if by() == "page":
        return answer_line(True, ROW_SAID["start"])
    when = first_look(rec, root, now, tid)
    return answer_line(True, f"Research looks into {what} again from {when}." if when
                       else f"Research looks into {what} again once the morning review is on.")


def do_unadd_project(rec, root, f: dict, yes: bool, now) -> int:
    if not store.ID.fullmatch(f["project"]) or store.project(rec, f["project"]) is None:
        raise Refused("That isn't one of the things you added.")
    if not yes:
        return answer_line(True, "Take it off what Research looks into.")
    store.remove_project(rec, f["project"])   # projects.json is there only while it holds a project
    redraw(rec, root, now)
    return answer_line(True, "Taken off what Research looks into.")


def do_set_topic(rec, root, f: dict, yes: bool, now) -> int:
    p = scouted(rec, root).get(f["project"]) if store.ID.fullmatch(f["project"]) else None
    if p is None:
        raise Refused("That isn't one of the projects Research looks into.")
    words = topic_words(f["topic"])
    if not words:
        raise Refused("That isn't one of Research's general topics.")
    none = f["topic"] == search.NONE
    if not yes:
        return answer_line(True, "Say Research has no general searches for it." if none
                           else f"Look into it as {words} from now on.")
    old = put_topic(rec, p, [f["topic"]])
    redraw(rec, root, now)
    return answer_line(True, "Research has no general searches for it." if none
                       else f"Research looks into it as {words} from now on.",
                       undo={"project": p["id"], "topic": old[0] if old else MATCHED})


def put_topic(rec, p: dict, topic_ids: list) -> list:
    """A scouted project's topic set, in projects.json for a named one and goals.json for a goal; the ones it had."""
    if p.get("from_goal") and store.project(rec, p["id"]) is None:
        return store.set_goal_topics(rec, p["from_goal"], topic_ids)
    return store.set_topics(rec, p["id"], topic_ids)


def do_unset_topic(rec, root, f: dict, yes: bool, now) -> int:
    p = scouted(rec, root).get(f["project"]) if store.ID.fullmatch(f["project"]) else None
    if p is None:
        raise Refused("That isn't one of the projects Research looks into.")
    if f["topic"] != MATCHED and not topic_words(f["topic"]):
        raise Refused("That isn't one of Research's general topics.")
    if not yes:
        return answer_line(True, "Put its topic back as it was.")
    put_topic(rec, p, [] if f["topic"] == MATCHED else [f["topic"]])
    redraw(rec, root, now)
    return answer_line(True, "Its topic is back as it was.")


def do_skip_goal(rec, root, f: dict, yes: bool, now) -> int:
    if f["goal"] not in goal_ids(root, rec, scouting=True):
        raise Refused("That isn't one of the goals Research looks into.")
    if not yes:
        return answer_line(True, "Stop looking into this goal.")
    store.skip_goal(rec, f["goal"])
    redraw(rec, root, now)
    return answer_line(True, "Research won't look into this goal.", undo={"goal": f["goal"]})


def do_unskip_goal(rec, root, f: dict, yes: bool, now) -> int:
    if f["goal"] not in goal_ids(root, rec, scouting=False):
        raise Refused("That isn't a goal Research stopped looking into.")
    if not yes:
        return answer_line(True, "Look into this goal again.")
    store.unskip_goal(rec, f["goal"])
    redraw(rec, root, now)
    return answer_line(True, "Research looks into this goal again.")


def lists(rec, root, verb: str) -> int:
    if verb == "projects":
        out = [p["id"] for p in store.projects(rec)]
    elif verb == "scouted":
        out = list(scouted(rec, root))
    elif verb in ("topics", "was"):
        out = list(search.topics(search.load())) + [search.NONE] + ([MATCHED] if verb == "was" else [])
    elif verb == "looking":
        out = looking_ids(rec, root)
    elif verb == "stopped":
        out = stopped_ids(rec, root)
    else:
        out = goal_ids(root, rec, scouting=verb == "goals")
    print(json.dumps(out))
    return 0


def main(argv=None) -> int:
    try:
        verb, record, f, yes, at = parse(sys.argv[1:] if argv is None else argv)
    except Refused as e:
        return answer_line(False, str(e))
    rec = common.record_dir(record)
    if not rec.is_dir():
        return answer_line(False, f"{common.TITLE} isn't set up on this Mac yet.")
    root = common.root_of(rec)
    if verb in LISTS:
        return lists(rec, root, verb)
    try:
        return {"add-project": do_add_project, "unadd-project": do_unadd_project, "stop": do_stop, "start": do_start,
                "set-topic": do_set_topic, "unset-topic": do_unset_topic, "skip-goal": do_skip_goal,
                "unskip-goal": do_unskip_goal}[verb](rec, root, f, yes, common.now(at))
    except Refused as e:
        return answer_line(False, str(e))
    except OSError:
        return answer_line(False, "Nothing was saved: Research couldn't write its folder.")


if __name__ == "__main__":
    sys.exit(main())
