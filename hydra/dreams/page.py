#!/usr/bin/env python3
"""Dreams' page in Hydra-OS: what Claude has learned about the person, drawn from Dreams' record, which the morning
review's last step writes under <root>/hydra/dreams/ (memory.json, state.json). One list on night glass, the kit's rows
block: each learned line with what it's based on and a quiet "Not right?", what's still being watched, one field to add
something Claude should know, where this stays, and where it comes from. Its saves are the main app's (tell, untell,
forget and bring-back), so its presses post as hydra.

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
COLUMN = {"id": "dreams", "title": kit.OWN_PAGES["dreams"]["title"], "accent": kit.OWN_PAGES["dreams"]["accent"], "acts_app": "hydra", "actions": [
    {"name": "tell", "fields": {"words": {"kind": "words", "max": 120}}, "confirm": "undo", "undo": "untell"},
    {"name": "untell", "fields": {"row": {"kind": "id"}}, "confirm": "once"},
    {"name": "forget", "fields": {"row": {"kind": "id"}}, "confirm": "undo", "undo": "bring-back"},
    {"name": "bring-back", "fields": {"row": {"kind": "id"}}, "confirm": "once"}]}  # as the main app's column.json declares them
LEARNED = ("pattern", "preference")  # what Claude has learned; a question is still being watched
STAYS = "What Claude has learned about you. It stays on this Mac."
FROM = "Your pages and your answers, read with no internet during your morning review."
ENTRY = "Add something Claude should know"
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


def ran(rec):
    """Whether Dreams has run at all: its state.json says so, or its memory holds a line."""
    state = kit.read_json(os.path.join(rec, "state.json"), {})
    return bool(isinstance(state, dict) and (state.get("last") or state.get("nights")))


def data(rec):
    """The page's datasets: its one line, the list (learned, newest first, then still watching), and where it comes from."""
    got = lines(rec)
    learned = sorted([x for x in got if x["kind"] in LEARNED], key=lambda x: str(x.get("added") or ""), reverse=True)
    rows = [{"id": x["id"], "title": x["line"], "quiet": True,
             "line": " ".join(t for t in (x["based_on"], CLASH if x.get("ev") == "said" and x["conflict"] else "") if t),
             "acts": [{"action": "forget", "words": NOT_RIGHT, "fields": {"row": x["id"]}}]} for x in learned][:kit.ROWS_MOST]
    watching = [{"id": x["id"], "title": x["line"], "line": x["based_on"] or WATCHING_NONE, "quiet": True}
                for x in got if x["kind"] == "question"][:kit.ROWS_MOST]
    return {"header": {"line": STAYS},
            "list": {"night": True, "entry": {"label": ENTRY, "placeholder": ENTRY}, "rows": rows,
                     "watching": {"title": WATCHING, "rows": watching}, "empty": {"line": LEARNED_NONE},
                     "says": "What Claude has learned about you."},
            "connections": {"rows": [{"line": FROM, "icon": "moon"}]}}


def page(root, now):
    """(the page's HTML, its summary)."""
    with open(LAYOUT, encoding="utf-8") as f:
        layout = json.load(f)
    p = kit.Page(COLUMN, layout, say={"contract": "say/v1", "as_of": now.isoformat(timespec="seconds")}, data=data(record(root)),
                 root=root, now=now, run=now.isoformat(timespec="seconds"))
    return p.html(), p.summary()


def inputs(root):
    """Every file Dreams' page is drawn from: its record, the registry and settings for the rail and the look, and the
    code that draws it."""
    rec = record(root)
    paths = [os.path.join(rec, n) for n in ("memory.json", "state.json")]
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
    """Draw Dreams' page into <record>/page/, whole or not at all. Returns its built_at."""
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
    """Make sure Dreams' page is as new as what it's drawn from, and say when it was built. It never raises: a failure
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
    ap = argparse.ArgumentParser(description="Draw Dreams' page into <root>/hydra/dreams/page/")
    ap.add_argument("--root", default=os.environ.get("HYDRA_ROOT"))
    ap.add_argument("--now", help="the build's moment, ISO 8601 with its offset (default: the clock)")
    args = ap.parse_args(argv)
    if not args.root:
        ap.error("--root, or HYDRA_ROOT")
    now = datetime.datetime.fromisoformat(args.now) if args.now else None
    print(build(os.path.abspath(args.root), now))
    return 0


if __name__ == "__main__":
    sys.exit(main())
