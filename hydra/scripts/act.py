#!/usr/bin/env python3
"""The main app's own actions, run through Home's server as a page's are, each with its Undo:

- setup's self-test: setup writes a throwaway question in `<root>/hydra/selftest/`, answers it through Home's server
  as a page would, takes it back with Undo, and removes the folder, so nothing is left behind;
- "Not useful" on one of Claude's suggestions, on Today on Home or on a page's own: the suggestion's own words are kept
  in `<root>/hydra/think/not-useful.json` (hydralib/not_useful.py), so the morning review suggests something else and
  every page leaves it out; its Undo, `useful`, takes it back out;
- "I did it" on Today's suggestion: its words are kept in `<root>/hydra/think/did-it.json` (hydralib/did_it.py), so the
  morning review builds on what they did; its Undo, `not-done`, takes it back out;
- Dreams' page (hydralib/dreams.py): `tell`, something Claude should keep in mind, a line of theirs in
  `<root>/hydra/dreams/memory.json`, its Undo `untell` by the line's id, which the save's answer names; and `forget`
  ("Not right?"), a line to Dreams' archive, its Undo `bring-back`, the line back in its old place;
- the Journal (hydralib/journal.py): `note`, a note of theirs in `<root>/hydra/journal/notes.json`, in one of the
  areas `areas` lists, its Undo `unnote` by the note's id, which the save's answer names, as a note taken out of the
  list is; and `forget-read` ("Not right?") on Claude's read of an area in `reads.json`, its Undo `bring-back-read`.

    python3 scripts/act.py questions --record <root>/hydra
    python3 scripts/act.py picks --record <root>/hydra --question=<id>
    python3 scripts/act.py answer|unanswer --record <root>/hydra --question=<id> [--pick=<id>] ... [--yes]
    python3 scripts/act.py apps --record <root>/hydra
    python3 scripts/act.py suggestions|takeback --record <root>/hydra --app=<page id>
    python3 scripts/act.py not-useful|useful|did-it|not-done --record <root>/hydra --app=<page id> --id=<its id> [--yes]
    python3 scripts/act.py rows|told --record <root>/hydra
    python3 scripts/act.py tell --record <root>/hydra --words='<their words>' [--yes]
    python3 scripts/act.py untell|forget|bring-back --record <root>/hydra --row=<a line's id> [--yes]
    python3 scripts/act.py notes|reads|areas --record <root>/hydra
    python3 scripts/act.py note --record <root>/hydra --words='<their words>' --area=<area> --from=today|chat [--yes]
    python3 scripts/act.py unnote|forget-read|bring-back-read --record <root>/hydra --row=<its id> [--yes]

`apps` lists the installed pages with a say.json; `suggestions` a page's suggestions in it, and `takeback` what an Undo
may name: those and its marks of either kind, one not marked being back already, with nothing to write. `rows` lists
Dreams' lines forget and bring-back may name, those in its memory and its archive, and `told` the lines they told,
which untell may name. `notes` lists the notes unnote may name, and `reads` Claude's reads, which forget-read and
bring-back-read may name. Each save takes the fields its column.json declares, each once. Its last line on stdout is
one JSON object, ok and said, exit 0 or 2 (column.md). It writes only selftest/answers.jsonl, think/not-useful.json,
think/did-it.json, Dreams' memory.json, archive/lines.jsonl and answers.jsonl, and the journal's notes.json and
reads.json, as its column.json's `writes` say. Python 3.9 standard library only."""
import datetime
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from hydralib import did_it, dreams, files, journal, not_useful, registry  # noqa: E402

QUESTION = "q-setup"
PICKS = ["ok"]
MARKED = "Got it. Claude will suggest something else."
DONE = "Marked done."
BACK = "It's back."
FIELDS = {"answer": {"question", "pick", "on", "words"}, "unanswer": {"question", "pick"},  # as column.json declares
          "not-useful": {"app", "id"}, "useful": {"app", "id"}, "did-it": {"app", "id"}, "not-done": {"app", "id"},
          "tell": {"words"}, "untell": {"row"}, "forget": {"row"}, "bring-back": {"row"},
          "note": {"words", "area", "from"}, "unnote": {"row"}, "forget-read": {"row"}, "bring-back-read": {"row"}}
PRESSES = {"not-useful": (not_useful, "Mark that suggestion not useful.", MARKED),  # a press: its kind, check, said
           "did-it": (did_it, "Mark that suggestion done.", DONE)}
UNDOS = {"useful": not_useful, "not-done": did_it}  # each press's Undo, and the kind it takes a mark out of
DREAMS = {"untell": ("Take that back.", "Taken back.", dreams.untell),  # Dreams' changes by a line: check, said, run
          "forget": ("Have Claude forget that line.", "Claude will forget that.", dreams.forget),
          "bring-back": ("Bring that line back.", BACK, dreams.bring_back)}


def say(ok, said, **more):
    print(json.dumps(dict({"ok": ok, "said": said}, **more)))
    return 0 if ok else 2


def dream(verb, root, opts, yes):
    """Dreams' changes of theirs: tell, with its Undo untell, and forget ("Not right?"), with its Undo bring-back. The
    check says what the save would do. An Undo of a line already back, or a forget of one already forgotten, answers as
    done, with nothing to write."""
    if verb == "tell":
        try:
            line = dreams.said_line(opts.get("words", ""))
        except dreams.Refused as e:
            return say(False, str(e))
        if not yes:
            return say(True, "Tell Claude to keep that in mind.")
        said, mid = dreams.tell(root, line)
        return say(True, said, undo={"row": mid})  # its Undo takes the new line's id, not their words
    row = opts.get("row", "")
    at = dreams.where(root, row)
    if at is None:
        return say(False, "That isn't one of the lines Claude noticed.")
    if verb == "untell" and at == "learned":
        return say(False, "That line came from your pages, not from you.")
    check, done, run = DREAMS[verb]
    if not yes:
        return say(True, check)
    run(root, row)
    return say(True, done)


JOURNAL = {"unnote": ("Take that note out of your journal.", journal.TAKEN, journal.unnote, journal.note_rows),
           "forget-read": ("Stop showing Claude's read.", journal.SET_ASIDE, journal.forget_read, journal.read_rows),
           "bring-back-read": ("Show Claude's read again.", journal.BACK, journal.bring_back_read, journal.read_rows)}


def jot(verb, root, opts, yes):
    """The Journal's changes of theirs: note, with its Undo unnote, and forget-read ("Not right?" on Claude's read),
    with its Undo bring-back-read. The check says what the save would do. A mark already made or taken off answers
    as done, with nothing to write."""
    if verb == "note":
        try:
            journal.check_note(root, opts.get("words", ""), opts.get("area", ""), opts.get("from", ""))
            if not yes:
                return say(True, "Save that to your journal.")
            nid = journal.note(root, opts["words"], opts["area"], opts["from"])
        except journal.Refused as e:
            return say(False, str(e))
        return say(True, journal.SAVED, undo={"row": nid})  # its Undo takes the note's id, not their words
    check, done, run, listed = JOURNAL[verb]
    if opts.get("row", "") not in listed(root):
        return say(False, "That isn't in your journal.")
    if not yes:
        return say(True, check)
    run(root, opts["row"])
    return say(True, done)


def pages(root):
    """{page id: its record} for each installed page whose record holds a say.json: the registry's record, or
    `<root>/<id>` for an entry that names none, as Goals reads them."""
    out = {}
    for a in registry.read(root).get("apps", []):
        if not isinstance(a, dict) or a.get("kind") == "main" or not isinstance(a.get("id"), str) \
                or not not_useful.APP.fullmatch(a["id"]):
            continue
        rec = a.get("record") if isinstance(a.get("record"), str) and a["record"] else os.path.join(root, a["id"])
        if os.path.isfile(os.path.join(rec, "say.json")):
            out[a["id"]] = rec
    return out


def suggestions(root, app):
    """{id: suggestion} for a page's suggestions in its say.json; {} for a page with none."""
    rec = pages(root).get(app)
    doc = files.read_json(os.path.join(rec, "say.json"), {}) if rec else {}
    got = doc.get("suggestions") if isinstance(doc, dict) else None
    return {s["id"]: s for s in got if isinstance(s, dict) and isinstance(s.get("id"), str)} \
        if isinstance(got, list) else {}


def press(verb, root, opts, yes):
    """A mark on a suggestion, not-useful or did-it, and each one's Undo, useful or not-done: the check says what it
    would do, and the save does it."""
    app, sid = opts.get("app", ""), opts.get("id", "")
    if verb in PRESSES:
        kind, check, marked = PRESSES[verb]
        said = suggestions(root, app).get(sid)
        if said is None:
            return say(False, "That suggestion isn't on that page now.")
        if not yes:
            return say(True, check)
        return say(True, marked) if kind.mark(root, app, sid, said) else \
            say(False, "That suggestion has no words to keep.")
    if sid not in takeback(root, app):
        return say(False, "That suggestion isn't on that page.")
    if not yes:
        return say(True, "Put that suggestion back.")
    UNDOS[verb].unmark(root, app, sid)  # one that isn't marked is back already: nothing to write
    return say(True, BACK)


def takeback(root, app):
    """The ids an Undo may name for a page: its marks of either kind, and its suggestions in say.json, which a mark
    may not hold yet."""
    marked = {m["id"] for kind in UNDOS.values() for m in kind.read(root) if m["app"] == app}
    return marked | set(suggestions(root, app))


def main(argv):
    if not argv:
        return say(False, "Say what to do.")
    verb, opts, yes, record, twice = argv[0], {}, False, None, False
    i = 1
    while i < len(argv):
        a = argv[i]
        if a == "--record" and i + 1 < len(argv):
            record = argv[i + 1]
            i += 1
        elif a == "--yes":
            yes = True
        elif a.startswith("--") and "=" in a:
            k, v = a[2:].split("=", 1)
            twice = twice or k in opts
            opts[k] = v
        i += 1
    if not record or not os.path.isdir(record):
        return say(False, "Hydra-OS's own folder isn't there.")
    if verb in FIELDS and (twice or set(opts) - FIELDS[verb]):  # a save takes each field it declares, once
        return say(False, "That isn't something this takes.")
    root = os.path.dirname(os.path.abspath(record))  # the main app's record is <root>/hydra
    if verb == "apps":
        print(json.dumps(sorted(pages(root))))
        return 0
    if verb == "suggestions":
        print(json.dumps(sorted(suggestions(root, opts.get("app", "")))))
        return 0
    if verb == "takeback":
        print(json.dumps(sorted(takeback(root, opts.get("app", "")))))
        return 0
    if verb in PRESSES or verb in UNDOS:
        return press(verb, root, opts, yes)
    if verb == "rows":
        print(json.dumps(dreams.rows(root)))
        return 0
    if verb == "told":
        print(json.dumps(dreams.told(root)))
        return 0
    if verb == "tell" or verb in DREAMS:
        return dream(verb, root, opts, yes)
    if verb == "notes":
        print(json.dumps(journal.note_rows(root)))
        return 0
    if verb == "reads":
        print(json.dumps(journal.read_rows(root)))
        return 0
    if verb == "areas":  # note's area: the ones the person has, so the route takes only those, as the script does
        print(json.dumps(journal.areas(root)))
        return 0
    if verb == "note" or verb in JOURNAL:
        return jot(verb, root, opts, yes)
    selftest = os.path.join(record, "selftest")
    asked = os.path.isfile(os.path.join(selftest, "question.json"))
    if verb == "questions":
        print(json.dumps([QUESTION] if asked else []))
        return 0
    if verb == "picks":
        print(json.dumps(PICKS if asked and opts.get("question") == QUESTION else []))
        return 0
    if verb not in ("answer", "unanswer"):
        return say(False, "That isn't something this takes.")
    if not asked or opts.get("question") != QUESTION or opts.get("pick") not in PICKS:
        return say(False, "That isn't the setup check's question.")
    if "words" in opts or "on" in opts:  # its one question takes its one pick, never words or a yes or no
        return say(False, "The setup check takes its one pick.")
    if not yes:
        return say(True, "Answer the setup check." if verb == "answer" else "Take the setup check's answer back.")
    line = {"at": datetime.datetime.now().astimezone().replace(microsecond=0).isoformat(), "question": QUESTION,
            "pick": opts["pick"], "by": os.environ.get("HYDRA_BY", "page")}
    if verb == "unanswer":
        line["undone"] = True
    fd = os.open(os.path.join(selftest, "answers.jsonl"), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as f:
        f.write(json.dumps(line) + "\n")
    return say(True, "Saved." if verb == "answer" else "Taken back.")


if __name__ == "__main__":
    os.umask(0o077)  # what this process and its children make is this user's alone, whatever umask started it
    sys.exit(main(sys.argv[1:]))
