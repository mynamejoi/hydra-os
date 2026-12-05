"""Goals' page, drawn by the main plugin's kit, with no model call and no request:

    python3 scripts/page.py [--record DIR] [--now ISO] [--run ISO|by-hand]

It writes page/index.html, page/summary.json and page/data/<name>.json in Goals' record, each whole or not at all,
and prints one line with a path and counts. Home's server runs it before serving the page, whenever a goal or any
app's progress is newer than the page; a save and the run call build() themselves.

- **What it shows,** top to bottom: "Home / Goals" with its one line, "Each goal, from start to finish."; the goals,
  a stack of cards in the file's order, one of them open; and the kit's footer, with Help and Privacy.
- **The open goal** is the one that needs the person first (its date passed, then behind, then one not counted that
  waits on them, then one that can't be told), else the first; `?g=<id>` opens another, as Home's band links it.
- **Inside each goal:** where it stands in one line, its number first and then the plain pace ("5 of 12 books · on
  track for Nov 20"); "You said", their newest check-in answer from the last 28 days with its day, else their own
  words for why it matters; and who keeps it: "You update this", or "Tracked by" the page that counts it, or the page
  that can once it's added from the Shop, from where, in that page's own words (its `fits.what`).
- **Every goal is read the one way,** by the kit's kit.read_goals, as Home's band reads them, so the two can't disagree.
  Everything on it is the kit's: its goals block is the kit's stack (kit.goals_stack).
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys

import checkin
import common
import goalsfile
import pages
import reading

LINE = "Each goal, from start to finish."  # the header's one line, whatever the goals: it never names one
NEEDS = ("missed", "behind", "new", "unknown")  # the order a goal that needs the person opens in
FROM = re.compile(r"(?:^|,?\s)from\s+(.+)$")  # "swims and runs from your iPhone's Health data": the words after "from"


class NoKit(Exception):
    """The main plugin's kit isn't in reach, so there's nothing to draw the page with."""


def needs_of(root, r: dict) -> str:
    """What a goal that isn't counted yet needs from the person: "" when it needs nothing of them, as when its app has
    its source and counts it at its next run."""
    if r["app"] in (None, common.ID):  # no page counts it: the day's check-in asks about it, so nothing is owed
        return ""
    if not r["installed"]:  # it names a page that isn't here, which only they can choose to add
        return f"add {r.get('app_title') or 'its page'} from the Shop"
    if not (r["target"] is not None and r["by"] and r["start"]):
        return "tell Claude its target and date"
    info = reading.apps_of(root).get(r["app"]) or {}
    if info.get("source"):
        return ""
    reg = common.load_json(pathlib.Path(root) / "hydra" / "registry.json", None)
    entry = next((a for a in (reg or {}).get("apps") or [] if isinstance(a, dict) and a.get("id") == r["app"]), {})
    home = entry.get("home") if isinstance(entry.get("home"), dict) else {}
    return " ".join(str(home.get("needs") or "").split())


def opens_on(root, readings: list):
    """The id of the goal the page opens on: the first in hand that needs the person, its date passed, then behind,
    then not counted yet and waiting on them, then can't be told, each in the file's order; else None, for the first."""
    hand = [r for r in readings if r["in_hand"]]
    for state in NEEDS:
        for r in hand:
            if r["state"] == state and (state != "new" or needs_of(root, r)):
                return r["id"]
    return None


def source_words(what: str) -> str:
    """Where a page counts goals from, in its own `fits.what`: "your iPhone's Health data" from "swims, runs, rides,
    walks, workouts and nights of sleep from your iPhone's Health data"; "" when it doesn't say."""
    got = FROM.search(" ".join(str(what or "").split()))
    return got.group(1).rstrip(".") if got else ""


def you_said(doc: dict, record, today) -> dict:
    """{goal id: {"words", "on"}}: each goal's newest words from the last 28 days, with their day: its check-in's
    answer, or the step they told Claude, whichever is newer by its day, the step on a day they share; else, for a
    goal with none, their own words for why it matters, {"words"}."""
    said = checkin.said(doc, record, today)
    for g in doc["goals"]:  # a step they told Claude, when it's newer than the check-in's answer
        step = g.get("step") if isinstance(g.get("step"), dict) else None
        d = common.day(step.get("on") or "") if step else None
        if (d is not None and g.get("status") == "active" and 0 <= (today - d).days < checkin.SHOWN_DAYS
                and step["on"] >= (said.get(g["id"]) or {}).get("on", "")):
            said[g["id"]] = {"words": step["words"], "on": step["on"]}
    for g in doc["goals"]:
        why = " ".join(str(g.get("why") or "").split())
        if g["id"] not in said and why:
            said[g["id"]] = {"words": why}
    return said


def datasets(root, now=None) -> dict:
    """What the kit's two blocks need beyond the goals themselves: the header's one line; and for the stack, `from`,
    each page installed or on sale that counts goals and where it counts from, and, once there's a moment to read the
    goals at, `selected`, the goal it opens on."""
    goals, sources = {}, {}
    for page_ in pages.installed(root) + pages.on_sale(root):  # each page's own words for where it counts from
        words = source_words(page_["fits"]["what"])
        if words and page_["id"] not in sources:
            sources[page_["id"]] = words
    if sources:
        goals["from"] = sources
    if now is not None:
        import build  # the run's own reading of every goal, through the kit's kit.read_goals
        try:
            got = build.readings(root, now)["goals"]
        except goalsfile.Broken:
            got = None
        open_on = opens_on(root, got) if got is not None else None
        if open_on:
            goals["selected"] = open_on
    return {"header": {"line": LINE}, **({"goals": goals} if goals else {})}


def build(root, record, now, run: str = "by-hand") -> dict:
    """Builds the page into the record, through the kit's own build: {"path", "blocks", "bytes"}, a path and counts,
    never a goal's words."""
    kit = common.load_kit(root)
    if kit is None:
        raise NoKit("Hydra-OS's own files aren't where Goals can find them, so its page can't be drawn.")
    data = datasets(root, now)
    try:
        doc, _ = goalsfile.load(root)
    except goalsfile.Broken:
        doc = None
    if doc is not None and now is not None:  # each goal's "You said" in its card
        said = you_said(doc, record, now.date())
        if said:
            data.setdefault("goals", {})["said"] = said
    return kit.build(str(common.PLUGIN), str(record), root=str(root), now=now, run=run, data=with_examples(data))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build Goals' page from the goals and each page's progress.")
    ap.add_argument("--record")
    ap.add_argument("--now")
    ap.add_argument("--run", default="by-hand")
    a = ap.parse_args(argv)
    try:
        root = common.root_of(a.record)
        now = common.now(a.now)
    except (common.NotSetUp, ValueError) as e:
        print(f"page: not written: {e}", file=sys.stderr)
        return 1
    record = common.record_of(root, a.record)
    if not record.is_dir():
        print("page: not written: Goals has no folder of its own yet", file=sys.stderr)
        return 1
    run = a.run if a.run == "by-hand" or common.parse_time(a.run) else "by-hand"
    try:
        got = build(root, record, now, run)
    except NoKit as e:
        print(f"page: not written: {e}", file=sys.stderr)
        return 1
    except Exception as e:  # noqa: BLE001  (its words might hold a goal's, so only its kind)
        print(f"page: not written: {type(e).__name__}", file=sys.stderr)
        return 1
    home = str(pathlib.Path.home())
    path = got["path"]
    path = "~" + path[len(home):] if path.startswith(home + "/") else path
    print(f"page: wrote {path} ({got['blocks']} blocks)")
    return 0



# The page's one sample dataset (onboarding/sample.json), the same made-up record its Shop picture and its film scene are
# drawn from: each block's example, which the kit draws only while that block has nothing of the person's, tagged
# "Example", inert, and counted nowhere.
SAMPLE = pathlib.Path(__file__).resolve().parent.parent / "onboarding" / "sample.json"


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
