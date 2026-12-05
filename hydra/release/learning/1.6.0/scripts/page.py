"""Research's page: one page, a list of blocks, drawn by Hydra-OS's own kit. This script works
Research's datasets out in code and hands them to the kit, which draws the page from layout.json and say.json and
writes page/data/, page/index.html and page/summary.json. It makes no model call and no request.

    python3 scripts/page.py [--record DIR] [--now ISO] [--run ISO|by-hand]

The page is one list, Looking into: a row for each general topic Research looks into, with its newest find and when it
looks again, one field to add a topic, and Stop looking or Start again on each row (looking.py works the rows out).
Under it, Where this comes from: Claude's own web search in general words, and the notes the person drops, kept on this
Mac. The header says what Research does, in one fixed line.

The larger views aren't drawn: this week's finds with their moves, the goals and projects by the questions asked for
them, how the project closest to selling could sell, what changed in Claude's tools, and the notes. Their datasets are
still written to page/data/, so Claude can say them whenever the person asks. A project's name and a note's title are
the person's own words: they're in those datasets, from Research's store, and never in say.json or home.json.

Standard library only, Python 3.9 or newer.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import os
import sys

import common
import looking
import plan as planner
import say as say_file
import search
import store

SELL = (("who", "Who buys"), ("pay", "What they pay"), ("where", "Where they are"), ("else", "Who else sells it"),
        ("proof", "Proof"))
KEY = [{"state": "no", "label": "Not answered yet"}, {"state": "one", "label": "One source"},
       {"state": "two", "label": "Two or more"}]
# Empty states, plain, one idea a line: what shows here, then when it fills or what to do. The first block's is the
# next step.
WEEK_EMPTY = "Each week's finds show here, with one move for each project."
GOALS_NOTE = "Your goals are scouted too, each by its general topic. Don't scout takes one off."
GOAL_LIST_NOTE = "Research looks into each goal each Monday, by its general topic. Don't scout takes one off."
# A page where only goals exist says it in everyday words (a page with a project keeps its own): no "scout", no file
# endings, and no release notes, which are Claude's developer news
EVERYDAY = {"stop": "Stop looking",
            "note": "Research looks into each goal each Monday, by its general topic. Stop looking takes one off.",
            "notes": "Notes you drop here help Research with your goals.", "drop": "Drop a note here: a text file."}
ROWS = 8
PROJECT_ROWS = 20   # the kit's most for a table
# The page's own words: the header's fixed line, Looking into's field and its empty line, and the example search
FIXED = "Searches the web each Monday about your goals, without your name or details."
ENTRY = {"label": "Add a topic", "placeholder": "Like 'Running shoes'", "aside": "or tell Claude in the chat"}  # its label shown over it, an example inside
EMPTY = "Each topic Research looks into gets a row here."  # the field over it and its aside already say how one gets here
EXAMPLE = "beginner running plan"


class NoKit(Exception):
    pass


def load_kit(root):
    """Hydra-OS's kit, by its path: $HYDRA_KIT, else $HYDRA_PLUGINS/hydra/kit, else the main app's own folder."""
    folder = os.environ.get("HYDRA_KIT")
    if not folder and os.environ.get("HYDRA_PLUGINS"):
        folder = os.path.join(os.environ["HYDRA_PLUGINS"], "hydra", "kit")
    if not folder:
        scripts = common.main_scripts(root)
        folder = str(scripts.parent / "kit") if scripts else ""
    path = os.path.join(folder, "kit.py") if folder else ""
    if not path or not os.path.isfile(path):
        raise NoKit("Hydra-OS's kit wasn't found")
    spec = importlib.util.spec_from_file_location("hydra_kit", path)
    kit = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(kit)
    return kit


def site_of(url: str) -> str:
    host = url.split("/")[2] if url.count("/") >= 2 else url
    return host[4:] if host.startswith("www.") else host


def state_of(n: int) -> str:
    return "no" if n == 0 else "one" if n == 1 else "two"


def found_words(f: dict) -> str:
    """The day Research found a find, as it's said beside the find's source: "found Nov 30". A bare day there reads
    as the source page's own date, and a search often brings back an older page."""
    day = looking.found_on(f)
    return f"found {common.day_words(day)}" if day else ""


def week_block(rec, root, now, ps: list) -> dict:
    finds, week = say_file.week_finds(rec, now)
    names = {p["id"]: p["name"] for p in ps}
    rows, seen = [], set()
    for f in finds:
        if f["project"] in seen or f["project"] not in names or len(rows) >= ROWS:
            continue
        seen.add(f["project"])
        src = next((s for s in f.get("sources") or [] if isinstance(s, dict)), {})
        row = {"id": f["id"], "title": names[f["project"]], "tag": say_file.QN[f["question"]], "line": f["line"],
               "move": {"text": f["move"], "why": f["why"]}, "when": found_words(f)}
        if str(src.get("url", "")).startswith("https://"):
            row["link"] = {"href": src["url"], "text": f"Source: {src.get('site') or site_of(src['url'])}"}
        rows.append(row)
    state = say_file.state_line(rec, root, now, ps, finds)
    off = common.review_off(root)   # then the header says it fills in once the review is back on, so this block doesn't
    line = WEEK_EMPTY if off else state or say_file.NOTHING
    words = lambda x: say_file.said(x, ps)   # noqa: E731  (of goals, where only goals exist)
    empty = {"icon": "scope", "line": words(line), "via": "" if off else words(say_file.NEXT.get(line, ""))}
    caption = f"{words(state)} {words(say_file.NEXT.get(state, ''))}".strip() if rows and state and not off else ""
    return {"rows": rows, "caption": caption, "empty": empty}


def cells_for(rec, p: dict) -> dict:
    """{question: how many sites the last twelve weeks' finds rest on} for one project."""
    out = {}
    for f in store.finds(rec):
        if f.get("project") == p["id"]:
            sites = out.setdefault(f.get("question"), set())
            sites.update(s.get("site") for s in f.get("sources") or [] if isinstance(s, dict))
    return {q: len(v) for q, v in out.items()}


def topic_label(p: dict, names: dict) -> str:
    """A project's row: its name, then its first general topic, or that it has none yet."""
    t = next((t for t in p.get("topics") or [] if t in names), None)
    words = names[t] if t else "no searches yet"
    return f"{p['name']} · {words[:1].upper() + words[1:] if t else words}"


def goals_block(rec, goals: list, everyday: bool = False) -> dict:
    """Your goals: each goal Research asks only learn and gaps for, with only what applies to it: its words, its general
    topic, how many finds rest on it, and the button that stops it. No question columns and no selling."""
    names = search.topics(search.load())
    finds = store.finds(rec)
    rows = []
    for p in goals[:PROJECT_ROWS]:
        t = next((t for t in p.get("topics") or [] if t in names), None)
        mine = [f for f in finds if f.get("project") == p["id"]]
        newest = max((f.get("week", "") for f in mine), default="")
        if not t:
            line = say_file.TILE_NO_TOPIC
        elif mine:
            line = f"{len(mine)} find{'' if len(mine) == 1 else 's'} so far."
        else:
            line = "No finds yet."
        row = {"id": p["id"], "title": p["name"], "tag": names[t][:1].upper() + names[t][1:] if t else "No searches yet",
               "line": line, "label": topic_label(p, names)}
        if p.get("from_goal"):   # a topic the person added stops by its row on Looking into
            row["acts"] = [{"action": "skip-goal", "words": EVERYDAY["stop"] if everyday else "Don't scout",
                            "fields": {"goal": p["from_goal"]}}]
        if newest:
            row["when"] = common.day_words(dt.date.fromisoformat(newest))
        rows.append(row)
    more = len(goals) - len(rows)
    caption = " ".join(x for x in (EVERYDAY["note"] if everyday else GOAL_LIST_NOTE,
                                   f"{more} more {'isn' if more == 1 else 'aren'}'t shown." if more > 0 else "") if x)
    return {"rows": rows, "caption": caption,
            "empty": {"icon": "scope", "line": "Your goals get a row here.", "via": "Research looks into each one each Monday."}}


def projects_block(rec, ps: list) -> dict:
    names = search.topics(search.load())
    rows = []
    for p in ps[:PROJECT_ROWS]:
        n = cells_for(rec, p)
        row = {"id": p["id"], "label": topic_label(p, names),
               "cells": [{"state": state_of(n.get(q, 0))} for q in search.QUESTIONS]}
        if p.get("by") == "goal":   # a goal is scouted by default, so its row says how to stop
            row["acts"] = [{"action": "skip-goal", "words": "Don't scout", "fields": {"goal": p["from_goal"]}}]
        rows.append(row)
    known = sum(1 for r in rows for c in r["cells"] if c["state"] != "no")
    more = len(ps) - len(rows)
    caption = " ".join(x for x in (GOALS_NOTE if any(p.get("by") == "goal" for p in ps) else "",
                                   f"{more} more {'isn' if more == 1 else 'aren'}'t shown." if more > 0 else "") if x)
    return {"columns": [{"id": q, "label": say_file.QN[q]} for q in search.QUESTIONS], "rows": rows, "key": KEY,
            "label": (f"Your {len(ps)} project{'' if len(ps) == 1 else 's'} by the six questions: {known} of "
                      f"{6 * len(rows)} answered so far.") if rows else "No project yet.",
            "caption": caption,
            "entry": {"label": "Add a project", "placeholder": "Type a name, then press Return", "fixed": {}},
            "empty": {"icon": "scope", "line": "Your goals and each project you name get a row here.",
                      "via": "Its cells fill in as the scout finds answers."}}


def sell_block(rec, ps: list) -> dict:
    """The project closest to selling: the one whose sell finds fill the most of the five cells."""
    best, best_n, cells = None, -1, {}
    for p in ps:
        got = {}
        for f in sorted(store.finds(rec), key=lambda f: f.get("kept_at", "")):
            if f.get("project") == p["id"] and f.get("question") == "sell" and f.get("field") in ("who", "pay", "where", "else"):
                c = got.setdefault(f["field"], {"sites": set(), "text": ""})
                c["sites"].update(s.get("site") for s in f.get("sources") or [] if isinstance(s, dict))
                c["text"] = f.get("short", "")
        proof = [n for n in store.notes(rec) if set(n.get("topics") or []) & set(p.get("topics") or [])]
        if proof:
            got["proof"] = {"sites": {"note"}, "text": "From your own notes"}
        if len(got) > best_n:
            best, best_n, cells = p, len(got), got
    rows = []
    if best is not None:
        rows.append({"id": best["id"], "label": best["name"],
                     "cells": [dict({"state": state_of(len(cells[k]["sites"]))}, **({"text": cells[k]["text"]} if cells.get(k, {}).get("text") else {}))
                               if k in cells else {"state": "no"} for k, _ in SELL]})
    return {"columns": [{"id": k, "label": n} for k, n in SELL], "rows": rows, "key": KEY,
            "label": "How the project closest to selling could sell, in five parts." if rows else "No project yet.",
            "empty": {"icon": "store", "line": "How your closest project could sell, in five parts.",
                      "via": "It fills in as Research looks into your goals each Monday."}}


def releases_block(rec, now) -> dict:
    kept = store.releases(rec)
    rows = []
    for sid, s in kept.items():
        for line in [x for x in s.get("lines") or [] if isinstance(x, dict)]:
            fp = hashlib.sha256(f"{sid}|{line.get('text', '')}".encode("utf-8")).hexdigest()[:8]
            rows.append({"id": f"r-{fp}", "title": s.get("name", ""), "line": line.get("text", ""),
                         "when": f"seen {common.day_words(dt.date.fromisoformat(line['seen']))}" if line.get("seen") else "",
                         "link": {"href": s.get("link", ""), "text": f"Source: {site_of(s.get('link', ''))}"},
                         "_seen": line.get("seen", "")})
    rows.sort(key=lambda r: r["_seen"], reverse=True)
    rows = [{k: v for k, v in r.items() if k != "_seen"} for r in rows[:ROWS]]
    today = now.astimezone().date().isoformat()
    failed = [s for s in kept.values() if str(s.get("checked_at", ""))[:10] == today and not s.get("ok")]
    caption = ""
    if failed:
        last = max((str(s.get("read_at", ""))[:10] for s in kept.values() if s.get("read_at")), default="")
        caption = ("Couldn't reach the release notes this morning. These are from "
                   f"{common.day_words(dt.date.fromisoformat(last))}.") if last else "Couldn't reach the release notes this morning."
    return {"rows": rows, "caption": caption,
            "empty": {"icon": "notes", "line": "What changed in Claude's tools shows here.",
                      "via": "It's read each morning from the public release notes."}}


def notes_block(rec, ps: list, everyday: bool = False) -> dict:
    scouted = {t for p in ps for t in p.get("topics") or []}
    rows = [{"id": n["id"], "title": n["title"], "tag": "Used" if set(n.get("topics") or []) & scouted else "Not used yet",
             "when": common.day_words(common.parse_time(n["added"]).date()) if common.parse_time(n.get("added")) else ""}
            for n in sorted(store.notes(rec), key=lambda n: n.get("added", ""), reverse=True)[:ROWS]]
    return {"rows": rows,
            "empty": {"icon": "file", "line": EVERYDAY["notes"] if everyday else "Your notes back what the scout finds.",
                      "action": "drop",
                      "drop": EVERYDAY["drop"] if everyday else "Drop a note here: a .md or .txt file.",
                      "via": "Each note stays on this Mac."}}   # under the drop place, not as a hint, which the kit would show as one more tip


def connections(rec, root, now, got: dict) -> dict:
    """Where this comes from: Claude's own web search, with one of the person's own general searches as its example,
    and their notes, kept on this Mac. The notes line is the page's one drop place: its Add your notes opens the Mac's
    file panel, and a note dropped on it comes in."""
    return {"title": "Where this comes from",
            "rows": [{"line": f"Claude's own web search, in general words like \u201c{example(got)}\u201d.", "icon": "world"},
                     {"line": "Your notes, kept on this Mac.", "icon": "file", "tint": True,  # its button in the page's colour, as every drop row's
                      "do": {"words": "Add your notes", "link": f"{common.ID}#drop"}}]}


def example(got: dict) -> str:
    """One general search Research makes for the first row, without its month and year: an everyday kind's own first
    phrase, else a topic's first "for beginners" one; else the one shipped example. Shipped words alone."""
    doc = search.load()
    first = next(iter(got["rows"]), None)
    if first:
        kind = search.everyday(doc).get(first["topic"])
        if kind and kind.get("searches"):
            return kind["searches"][0]["phrase"]
        learn = (doc.get("phrases") or {}).get("learn") or []
        words = search.closed(doc).get(first["topic"])
        if learn and words:
            return learn[0].replace("{topic}", words)
    return EXAMPLE


def says(got: dict) -> str:
    """What the page's summary says of Looking into: the topics in general words, five at most."""
    words = [r["words"] for r in got["rows"]]
    if not words:
        return EMPTY
    shown = words[:5] + ([f"{len(words) - 5} more"] if len(words) > 5 else [])
    return f"Looking into {shown[0] if len(shown) == 1 else ', '.join(shown[:-1]) + ' and ' + shown[-1]}."


def private(r: dict) -> dict:
    """A row titled in the person's own words gives the kit its general name as its label, which the summary and a
    tap's focus take, so their words stay on the page alone."""
    return {"label": r["label"]} if r["title"] != r["label"] else {}


def looking_block(rec, root, now, got: dict) -> dict:
    """Looking into: the kit's rows block, the person's field first, then a row for each topic, the
    stopped ones folded at the end."""
    today = now.astimezone().date()
    practice = say_file.practice_due(root)
    rows = []
    for r in got["rows"][:looking.ROWS]:
        row = dict({"id": r["topic"], "title": r["title"]}, **private(r))
        if r["added"]:
            row["under"] = "You added this"  # who it's from; its day would be one more date beside the find's
        if r["find"]:
            row["line"] = looking.find_line(r)
            src = looking.source_of(r["find"])
            if src:
                row["link"] = {"href": src["url"], "text": src.get("site") or looking.site_of(src["url"])}
            when = found_words(r["find"])
            if when:
                row["when"] = when
        else:
            row["line"], row["quiet"] = looking.quiet_line(r, today, practice), True
        right = looking.when_line(r)
        if right:
            row["right"] = right
        row["acts"] = [{"action": "stop", "words": "Stop looking", "fields": {"row": r["topic"]}}]
        rows.append(row)
    out = {"entry": dict(ENTRY), "rows": rows, "empty": {"line": EMPTY}, "says": says(got)}
    if got["stopped"]:
        out["fold"] = {"title": "Stopped", "rows": [
            dict({"id": r["topic"], "title": r["title"]}, **private(r),
                 acts=[{"action": "start", "words": "Start again", "fields": {"row": r["topic"]}}])
            for r in got["stopped"][:looking.ROWS]]}
    more = len(got["rows"]) - len(rows)
    caption = " ".join(x for x in (looking.untopiced_line(got["untopiced"]),
                                   f"{more} more {'isn' if more == 1 else 'aren'}'t shown." if more > 0 else "") if x)
    if caption:
        out["caption"] = caption
    return out


def datasets(rec, root, now) -> dict:
    """Each block's data: the header's one fixed line, Looking into and Where this comes from. Then the larger views,
    which the page doesn't draw and Claude reads when asked: This week, Your goals (only for goals Research asks only
    learn and gaps for), Your projects and What changed in Claude's tools (not where only such goals exist), How to sell
    it (only for what's asked how it could sell) and Your notes."""
    ps = store.all_projects(rec, root)
    header = {"line": say_file.OFF if common.review_off(root) else FIXED}
    got = looking.rows(rec, root, now)
    goals, projects = say_file.goals_and_projects(ps)
    kinds = search.everyday(search.load())
    everyday = say_file.only_goals(ps)
    out = {"header": header, "looking": looking_block(rec, root, now, got), "connections": connections(rec, root, now, got),
           "week": week_block(rec, root, now, ps), "notes": notes_block(rec, ps, everyday)}
    if not everyday:   # Claude's developer news: never where only goals exist
        out["releases"] = releases_block(rec, now)
    if goals:
        out["goal-list"] = goals_block(rec, goals, everyday)
    if projects or not goals:
        out["projects"] = projects_block(rec, projects)
    sellers = [p for p in projects if say_file.sells(p, kinds)]
    if sellers:   # How to sell it only for what's asked how it could sell, never an empty block
        out["sell"] = sell_block(rec, sellers)
    return out


LEFT_OUT = ("goal-list", "projects", "sell", "releases", "questions")   # the data a page may leave out


def build(rec, root, now, run: str = "by-hand") -> dict:
    """The page, by the kit. A dataset left out this time goes from page/data/ too, so no file there still lists a goal
    or project the page no longer shows. The sample's examples are for the drawing alone: the kit writes each dataset
    it's handed, so each one an example went into is written again as the person's own, and one that was only an
    example goes, so nothing made up stays in the record for Claude to read as theirs."""
    kit = load_kit(root)
    data = datasets(rec, root, now)
    shown = with_examples(data)
    try:
        got = kit.build(str(common.ROOT), str(rec), root=str(root), now=now, run=run, data=shown)
    finally:  # even when the kit stops after writing one: only a file that holds an example is touched
        for name, value in shown.items():
            if value is data.get(name):
                continue  # no example went into it
            path = rec / "page" / "data" / f"{name}.json"
            try:
                kept = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(kept, dict) and "example" in kept:
                if name in data:
                    common.write_json(path, data[name])
                else:
                    path.unlink(missing_ok=True)
    for name in LEFT_OUT:
        if name not in data:
            (rec / "page" / "data" / f"{name}.json").unlink(missing_ok=True)
    return got


def last_run(rec) -> str:
    runs = [r for r in common.read_jsonl(rec / "runs.jsonl") if r.get("started_at")]
    return str(runs[-1]["started_at"]) if runs else "by-hand"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=f"Build {common.TITLE}'s page from what its folder holds. No model, no request.")
    ap.add_argument("--record")
    ap.add_argument("--now")
    ap.add_argument("--run")
    a = ap.parse_args(argv)
    rec = common.record_dir(a.record)
    if not rec.is_dir():
        print(f"page: {common.TITLE}'s folder isn't there yet.", file=sys.stderr)
        return 1
    root = common.root_of(rec)
    now, run = common.now(a.now), a.run or last_run(rec)
    try:
        try:
            got = build(rec, root, now, run)
        except Exception as e:  # noqa: BLE001
            if type(e).__name__ != "KitError":
                raise
            heal(rec, root, now)   # a say.json the kit won't draw is written again from the store, then drawn once more
            got = build(rec, root, now, run)
    except NoKit as e:
        print(f"page: not drawn: {e}", file=sys.stderr)
        return 1
    except Exception as e:  # noqa: BLE001
        if type(e).__name__ != "KitError":
            raise
        print(f"page: not drawn: the kit refused it: {e}", file=sys.stderr)
        return 1
    print(f"page: {common.tilde(got['path'])}: {got['blocks']} blocks")
    return 0


def heal(rec, root, now) -> None:
    """say.json, and home.json from it, written again from the store."""
    import home as home_file   # not at the top: home.py's own imports stay clear of the page
    doc = say_file.compose(rec, root, now)
    say_file.write(rec, doc)
    home_file.build(rec, root, now, doc)



# The page's one sample dataset (onboarding/sample.json), the same made-up record its Shop picture and its film scene are
# drawn from: each block's example, which the kit draws only while that block has nothing of the person's, tagged
# "Example", inert, and counted nowhere.
SAMPLE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "onboarding", "sample.json")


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


if __name__ == "__main__":
    sys.exit(main())
