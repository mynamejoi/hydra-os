#!/usr/bin/env python3
"""The Journal in Hydra-OS, grown from Dreams' page (its code name stays dreams): how things are going, in the
person's own words and Claude's read of each area; their recent notes; and what Claude noticed, Dreams' lines. Drawn
from the journal's record (<root>/hydra/journal/notes.json and reads.json, the core's) and Dreams' (<root>/hydra/dreams/
memory.json, state.json), with the kit's rows block:

  How things are going   one row for each area the person has, Goals and Thoughts always, Health, Projects and Money
                         once their pages are added: the newest note's words and day, then Claude's one-sentence read
                         once it has one (after about five notes), marked as Claude's and ending in its move, with a
                         quiet "Not right?". While there are no notes, a dashed place pointing to the chat.
  Your notes             the newest first, each its day with its area under it, and its words; the five newest in view,
                         the rest of the newest twenty under "Older notes".
  What Claude noticed    each learned line with what it's based on and a quiet "Not right?", what's still being
                         watched, and one field to add something Claude should know, on night glass.

Its saves are the main app's (note's Undo, forget-read, tell, forget and theirs), so its presses post as hydra.

  build(root, now=None)  draw it into <root>/hydra/dreams/page/, whole or not at all; returns its built_at
  inputs(root)           every file it's drawn from
  fresh(root)            build when any of them changed, or the day did; never raises

    python3 page.py --root <Hydra-OS folder> [--now <ISO 8601>]

Python 3.9 standard library only.
"""
import argparse
import datetime
import hashlib
import importlib.util
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def _kit():
    folder = os.environ.get("HYDRA_KIT") or os.path.join(os.path.dirname(HERE), "kit")
    spec = importlib.util.spec_from_file_location("hydra_kit_for_dreams_page", os.path.join(folder, "kit.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


kit = _kit()

LAYOUT = os.path.join(HERE, "layout.json")
COLUMN = {"id": "dreams", "title": kit.OWN_PAGES["dreams"]["title"], "accent": kit.OWN_PAGES["dreams"]["accent"], "acts_app": "hydra",
          "tips": [], "actions": [
    {"name": "tell", "fields": {"words": {"kind": "words", "max": 120}}, "confirm": "undo", "undo": "untell"},
    {"name": "untell", "fields": {"row": {"kind": "id"}}, "confirm": "once"},
    {"name": "forget", "fields": {"row": {"kind": "id"}}, "confirm": "undo", "undo": "bring-back"},
    {"name": "bring-back", "fields": {"row": {"kind": "id"}}, "confirm": "once"},
    {"name": "note", "fields": {"words": {"kind": "words", "max": 500}, "area": {"kind": "id"}, "from": {"kind": "id"}}, "confirm": "undo", "undo": "unnote"},
    {"name": "unnote", "fields": {"row": {"kind": "id"}}, "confirm": "once"},
    {"name": "forget-read", "fields": {"row": {"kind": "id"}}, "confirm": "undo", "undo": "bring-back-read"},
    {"name": "bring-back-read", "fields": {"row": {"kind": "id"}}, "confirm": "once"}]}  # as the main app's column.json declares them
LEARNED = ("pattern", "preference")  # what Claude has learned; a question is still being watched
STAYS = "How things are going, in your own words, and what Claude noticed."  # the privacy sentence is Home's and Help's
FROM = "Your pages and your answers, read with no internet during your morning review."
NOTES_FROM = "Your notes, from Home's Today and the chat."
# The journal's areas, in order: Goals and Thoughts always, the others once one of their pages is added, as the core's
# journal names them (hydralib/journal.py's AREA_APP): Projects with Building or Content.
AREAS = (("goals", "Goals", ()), ("thoughts", "Thoughts", ()), ("health", "Health", ("health",)),
         ("projects", "Projects", ("building", "content")), ("money", "Money", ("finance",)))
GOING, NOTES, NOTICED = "How things are going", "Your notes", "What Claude noticed"
NOTHING_YET = "Nothing yet."
NOTES_NONE = "Each note you write shows here, newest first."
EMPTY = ("Your journal starts with a few words.", "Answer Today's question on Home, or tell Claude how things are going, in the chat.")
WORDS_MOST, READ_MOST, MOVE_MOST = 500, 200, 120  # characters at most, as the core keeps them: a note, a read, its move
OVERVIEW_MOST = 160  # the overview's newest words, at most, cut at a word with an ellipsis; Your notes have them whole
MORE_NOTES = "The newest %d of %d."
NOTES_SHOWN, OLDER_NOTES = 5, "Older notes"  # the newest in view; the rest under a fold
NOTE_ID, READ_ID = re.compile(r"j-[0-9a-f]{6}"), re.compile(r"r-[0-9a-f]{6}")
ENTRY = "Add something Claude should know"
ENTRY_LIKE = "Like 'No calls on Fridays'"  # inside the field, an example: its label is shown over it
NOT_RIGHT = "Not right?"
WATCHING = "Still watching"
WATCHING_NONE = "Nothing yet."
CLASH = "Your pages say otherwise."  # a line they said that a record now contradicts: their words stand, and it says so
LEARNED_NONE = "What Claude learns about you shows here, after its first mornings."
ID = re.compile(r"[A-Za-z0-9._:][A-Za-z0-9._:-]{0,63}")
MOST = 160  # a line's characters at most, as Dreams' record keeps them


def record(root):
    """Dreams' record folder: <root>/hydra/dreams, as the main app's own page, unless a registry entry of its own says
    otherwise."""
    apps = kit.registry_apps(root)
    return kit.record_of(root, "dreams", apps) if "dreams" in apps else os.path.join(root, "hydra", "dreams")


def page_dir(root):
    return os.path.join(record(root), "page")


def clean(text):
    """A line as the page may show it: one plain line, at most 160 characters, with no long dash and no emoji; else ""."""
    text = kit.plain(text)
    if not text or len(text) > MOST or any(c in text for c in "–—") or re.search("[\U0001F000-\U0001FAFF☀-➿]", text):
        return ""
    return text


def lines(rec):
    """The memory's lines in force, each {"id", "kind", "line", "ev", "based_on", "added", "conflict"}, as Dreams' run
    writes memory.json (dreams-memory/v1). A line out of shape is left out."""
    doc = kit.read_json(os.path.join(rec, "memory.json"), {})
    out = []
    if not isinstance(doc, dict) or doc.get("contract") != "dreams-memory/v1":
        return out
    for x in doc.get("lines") or []:
        if not isinstance(x, dict) or not isinstance(x.get("id"), str) or not ID.fullmatch(x["id"]) or x.get("kind") not in LEARNED + ("question",):
            continue
        line = clean(x.get("line"))
        if line:
            out.append(dict(x, line=line, based_on=clean(x.get("based_on")), conflict=clean(x.get("conflict"))))
    return out


def journal(root):
    """The journal's folder, the core's: <root>/hydra/journal."""
    return os.path.join(root, "hydra", "journal")


def areas(root):
    """The areas the person has, [(id, name)]: Goals and Thoughts always, Health, Projects and Money once one of
    their pages is in the registry (health; building or content; finance)."""
    apps = kit.registry_apps(root) if root else {}
    return [(a, name) for a, name, need in AREAS if not need or any(app in apps for app in need)]


def notes(root):
    """The journal's notes, oldest first, each {"id", "at", "words", "area", "from"}, as the core keeps them
    (journal-notes/v1). A note out of shape is left out."""
    doc = kit.read_json(os.path.join(journal(root), "notes.json"), {})
    out = []
    if not isinstance(doc, dict) or doc.get("contract") != "journal-notes/v1":
        return out
    known = {a for a, _, _ in AREAS}
    for n in doc.get("notes") or []:
        if not isinstance(n, dict) or not isinstance(n.get("id"), str) or not NOTE_ID.fullmatch(n["id"]):
            continue
        words, at = kit.plain(n.get("words")), kit.moment(n.get("at"))
        if words and len(words) <= WORDS_MOST and at and n.get("area") in known:
            out.append({"id": n["id"], "at": at, "words": words, "area": n["area"], "from": n.get("from")})
    return out


def reads(root):
    """Claude's reads, one an area at most, {area: {"id", "read", "move"}}, as the nightly review writes them
    (journal-reads/v1). One marked not right, or out of shape, is left out."""
    doc = kit.read_json(os.path.join(journal(root), "reads.json"), {})
    out = {}
    if not isinstance(doc, dict) or doc.get("contract") != "journal-reads/v1":
        return out
    for r in doc.get("reads") or []:
        if not isinstance(r, dict) or r.get("not_right") is True or not isinstance(r.get("id"), str) or not READ_ID.fullmatch(r["id"]):
            continue
        read, move = kit.plain(r.get("read")), kit.plain(r.get("move"))
        if read and len(read) <= READ_MOST and plain_words(read) and r.get("area") not in out:
            out[r["area"]] = {"id": r["id"], "read": read, "move": move if len(move) <= MOVE_MOST and plain_words(move) else ""}
    return out


def plain_words(text):
    """Words the page may show of Claude's: no long dash and no emoji."""
    return not any(c in text for c in "\u2013\u2014") and not re.search("[\U0001F000-\U0001FAFF\u2600-\u27BF]", text)


def said_on(at, today):
    """A note's day as the page says it: Today, Yesterday, else its date."""
    d = at.date()
    return "Today" if d == today else "Yesterday" if (today - d).days == 1 else kit.day_words(d, today)


def cut(words, most=OVERVIEW_MOST):
    """The newest words as the overview shows them: whole, or cut at a word with an ellipsis."""
    if len(words) <= most:
        return words
    return words[:most].rsplit(" ", 1)[0].rstrip(",;:") + "\u2026"


def ran(rec):
    """Whether Dreams has run at all: its state.json says so, or its memory holds a line."""
    state = kit.read_json(os.path.join(rec, "state.json"), {})
    return bool(isinstance(state, dict) and (state.get("last") or state.get("nights")))


def data(rec, root=None, today=None):
    """The page's datasets: its one line; how things are going, an area a row; the person's notes; what Claude noticed
    (learned, newest first, then still watching); and where it comes from."""
    got = lines(rec)
    learned = sorted([x for x in got if x["kind"] in LEARNED], key=lambda x: str(x.get("added") or ""), reverse=True)
    rows = [{"id": x["id"], "title": x["line"], "quiet": True,
             "line": " ".join(t for t in (x["based_on"], CLASH if x.get("ev") == "said" and x["conflict"] else "") if t),
             "acts": [{"action": "forget", "words": NOT_RIGHT, "fields": {"row": x["id"]}}]} for x in learned][:kit.ROWS_MOST]
    watching = [{"id": x["id"], "title": x["line"], "line": x["based_on"] or WATCHING_NONE, "quiet": True}
                for x in got if x["kind"] == "question"][:kit.ROWS_MOST]
    written = notes(root) if root else []
    read = reads(root) if root else {}
    today = today or datetime.date.today()
    going = []
    for area, name in (areas(root) if root else [(a, n) for a, n, _ in AREAS[:2]]):
        mine = [n for n in written if n["area"] == area]
        row = {"id": area, "title": name, "line": "\u201c%s\u201d" % cut(mine[-1]["words"]) if mine else NOTHING_YET, "quiet": not mine,
               "when": said_on(mine[-1]["at"], today) if mine else ""}
        if area in read:  # Claude's read, marked as Claude's, ending in its move
            r = read[area]
            row.update(aside={"text": " ".join(t for t in (r["read"], r["move"]) if t)}, label=name,
                       acts=[{"action": "forget-read", "words": NOT_RIGHT, "fields": {"row": r["id"]}}])
        going.append(row)
    out = {"header": {"line": STAYS},
           "going": {"rows": going, "says": "How things are going, by area."} if written or read else
                    {"rows": [], "slot": {"title": EMPTY[0], "line": EMPTY[1]}, "says": EMPTY[0]},
           "list": {"night": True, "entry": {"label": ENTRY, "placeholder": ENTRY_LIKE}, "rows": rows,
                    "watching": {"title": WATCHING, "rows": watching}, "empty": {"line": LEARNED_NONE},
                    "says": "What Claude noticed about you."},
           "connections": {"rows": [{"line": NOTES_FROM, "icon": "notes"}, {"line": FROM, "icon": "moon"}]}}
    if not written:  # its empty state, quiet: the first block's says how a first note comes
        out["notes"] = {"rows": [], "empty": {"line": NOTES_NONE}, "says": NOTES_NONE}
    if written:  # the person's notes, newest first
        newest = list(reversed(written))[:kit.ROWS_MOST]
        names = dict((a, n) for a, n, _ in AREAS)
        # each note's day with its area under it, its words beside them (J6); the five newest in view and the rest of
        # the newest twenty under a fold, so the page keeps its length (J3)
        rows = [{"id": n["id"], "title": said_on(n["at"], today), "under": names[n["area"]], "line": n["words"], "label": names[n["area"]]}
                for n in newest]
        out["notes"] = {"rows": rows[:NOTES_SHOWN], "says": "Your notes, newest first.",
                        "caption": MORE_NOTES % (len(newest), len(written)) if len(written) > len(newest) else ""}
        if rows[NOTES_SHOWN:]:
            out["notes"]["fold"] = {"title": OLDER_NOTES, "rows": rows[NOTES_SHOWN:], "preview": ""}  # its count says enough
    return out


def page(root, now):
    """(the page's HTML, its summary)."""
    with open(LAYOUT, encoding="utf-8") as f:
        layout = json.load(f)
    got = data(record(root), root, now.date())
    rows = lambda k, *more: ((got.get(k) or {}) if not more else ((got.get(k) or {}).get(more[0]) or {})).get("rows") or []  # noqa: E731
    # nothing of the person's yet (no note, nothing Claude noticed, no area said): drawn as a page before its first run,
    # so each block shows its example; once there's anything, the page has run and shows only theirs
    fresh = not rows("notes") and not rows("list") and not rows("list", "watching") and all(r.get("quiet") for r in rows("going"))
    p = kit.Page(COLUMN, layout, say=None if fresh else {"contract": "say/v1", "as_of": now.isoformat(timespec="seconds")},
                 data=with_examples(got), root=root, now=now, run=now.isoformat(timespec="seconds"))
    return p.html(), p.summary()


def inputs(root):
    """Every file the Journal is drawn from: Dreams' record and the journal's, the registry (for the rail and the
    areas) and settings for the look, and the code that draws it."""
    rec = record(root)
    paths = [os.path.join(rec, n) for n in ("memory.json", "state.json")] + [os.path.join(journal(root), n) for n in ("notes.json", "reads.json")]
    paths += [os.path.join(root, "hydra", "registry.json"), os.path.join(root, "yours", "settings.json")]
    paths += [os.path.join(root, "hydra", "shop", n) for n in ("catalog.json", "bought.json")] + [kit.CATALOG]
    paths += [os.path.join(HERE, n) for n in ("page.py", "layout.json")] + [os.path.join(kit.KIT, n) for n in ("kit.py", "icons.json")]
    return paths


def stamp(root, today):
    """One line that changes when anything the page reads does, or the day does."""
    h = hashlib.sha256(today.isoformat().encode("utf-8"))
    for path in inputs(root):
        try:
            st = os.stat(path)
            h.update(("%s\0%d\0%d\n" % (path, st.st_mtime_ns, st.st_size)).encode("utf-8"))
        except OSError:
            h.update(("%s\0none\n" % path).encode("utf-8"))
    return h.hexdigest()


def clock():
    return datetime.datetime.now().astimezone().replace(microsecond=0)


def build(root, now=None):
    """Draw the Journal into <record>/page/, whole or not at all. Returns its built_at."""
    now = (now or clock()).replace(microsecond=0)
    mark = stamp(root, now.date())  # taken before the read, so a record changed mid-build builds again next time
    text, summary = page(root, now)
    folder = page_dir(root)
    os.makedirs(folder, mode=0o700, exist_ok=True)
    os.chmod(folder, 0o700)
    kit.write_whole(os.path.join(folder, "index.html"), text)
    kit.write_whole(os.path.join(folder, "summary.json"), json.dumps(summary, ensure_ascii=False, indent=1) + "\n")
    kit.write_whole(os.path.join(folder, "stamp"), mark + "\n")
    return now.isoformat(timespec="seconds")


def built_at(root):
    got = kit.read_json(os.path.join(page_dir(root), "summary.json"), {})
    return got.get("built_at") if isinstance(got, dict) else None


def fresh(root):
    """Make sure the Journal is as new as what it's drawn from, and say when it was built. It never raises: a failure
    leaves the last page standing."""
    try:
        root = os.path.abspath(os.path.expanduser(root))
        if not os.path.isdir(os.path.join(root, "hydra")):
            return None
        now = clock()
        try:
            with open(os.path.join(page_dir(root), "stamp"), encoding="utf-8") as f:
                last = f.read().strip()
        except OSError:
            last = ""
        if last and last == stamp(root, now.date()) and os.path.isfile(os.path.join(page_dir(root), "index.html")):
            return built_at(root)
        before = kit.moment(built_at(root))
        if before and now <= before:  # an open page reloads only for a newer build
            now = before + datetime.timedelta(seconds=1)
        return build(root, now)
    except Exception:
        try:
            return built_at(root)
        except Exception:
            return None


def main(argv=None):
    ap = argparse.ArgumentParser(description="Draw the Journal into <root>/hydra/dreams/page/")
    ap.add_argument("--root", default=os.environ.get("HYDRA_ROOT"))
    ap.add_argument("--now", help="the build's moment, ISO 8601 with its offset (default: the clock)")
    args = ap.parse_args(argv)
    if not args.root:
        ap.error("--root, or HYDRA_ROOT")
    now = datetime.datetime.fromisoformat(args.now) if args.now else None
    print(build(os.path.abspath(args.root), now))
    return 0



# The page's one sample dataset (onboarding/sample.json), the same made-up record its Shop picture and its film scene are
# drawn from: each block's example, which the kit draws only while that block has nothing of the person's, tagged
# "Example", inert, and counted nowhere.
SAMPLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "onboarding", "sample.json")


def with_examples(data):
    """The page's data with each block's example from its sample dataset; as it was when there's none to read. A block
    whose empty state is the way in (its steps, its drop place, its one action, or how it fills in) keeps it, with no
    example over it; a block with no dataset yet gets one that's only its example."""
    import json as _json
    try:
        with open(SAMPLE, encoding="utf-8") as f:
            blocks = _json.load(f).get("blocks") or {}
    except (OSError, ValueError, AttributeError):
        return data
    if not isinstance(blocks, dict):
        return data

    def way_in(v):
        empty = v.get("empty")
        return isinstance(empty, dict) and any(empty.get(k) for k in ("steps", "drop", "action", "via"))

    out = {k: dict(v, example=blocks[k]) if isinstance(v, dict) and isinstance(blocks.get(k), dict) and not way_in(v) else v
           for k, v in (data or {}).items()}
    for k, ex in blocks.items():  # a block that waits for data: its example, which the kit draws only before the first run
        if k not in out and isinstance(ex, dict):
            out[k] = {"example": ex}
    return out


def journal_tips():
    """The Journal's tips, as its onboarding.json declares them (the main app's column.json keeps the same, so a tip
    shown is kept as seen under the app its presses post as); none when there are none to read."""
    import json as _json
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "onboarding.json"), encoding="utf-8") as f:
            got = _json.load(f).get("tips")
    except (OSError, ValueError, AttributeError):
        return []
    return [t for t in got if isinstance(t, dict)] if isinstance(got, list) else []


COLUMN["tips"] = journal_tips()


if __name__ == "__main__":
    sys.exit(main())
