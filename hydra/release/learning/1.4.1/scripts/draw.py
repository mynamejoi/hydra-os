"""Everything Research draws from what its folder holds, in one place, so a run, a save and the morning review all
write the same files the same way: say.json, home.json with the angles offer, and the page.

    python3 scripts/draw.py [--record DIR] [--now ISO]

Run alone, it draws them again now, as when the person's goals change, so Home's tile and the page follow at once. It
starts no model, makes no request and writes no run line. It prints one line, and exits 1 when the page couldn't be
drawn.

- **The line for Claude:** when a goal Research scouts has no general topic yet, and Claude hasn't said none is near,
  that line is one JSON object, {"claude", "action": "set-topic", "fields": {"project"}, "choose": "topic"}. After a
  goals save in the chat, and only then, Hydra-OS hands it to Claude with the ids `act.py topics` lists, and Claude
  sets the nearest one, or none, in that turn, without asking the person. The sentence quotes the goal's own words, at
  most 60 characters, since it only ever reaches their own chat; nothing writes it anywhere. Any other time the line
  is plain words, which Hydra-OS ignores.

Standard library only, Python 3.9 or newer.
"""
from __future__ import annotations

import argparse
import json
import re
import sys

import common
import home
import page
import say as say_file
import store

# For Claude, not words it says: which goal, and that Research wants the nearest id from its own list, or none
CLAUDE = ('Research has no general searches for "{goal}" yet. It wants the nearest id from its list as this goal\'s '
          'topic, or none when nothing is near.')
UNSAFE = re.compile(r"[\x00-\x1f\x7f<>/@\\]|://|www\.|\d{7,}")


def everything(rec, root, now, run: str = "") -> bool:
    """Write say.json, home.json and shared/angles.json, then the page. False when the page couldn't be drawn."""
    doc = say_file.compose(rec, root, now)
    say_file.write(rec, doc)
    home.build(rec, root, now, doc)
    try:
        page.build(rec, root, now, run or page.last_run(rec))   # its header leads with the week's first move
        return True
    except Exception:  # noqa: BLE001  (the kit's own KitError included: the run's line says the page wasn't drawn)
        return False


def for_claude(rec, root) -> str:
    """The line for Claude: the newest goal Research scouts with no general topic yet and no none from Claude, as one
    JSON object, or "" when every goal has its topic or none."""
    waiting = [p for p in store.all_projects(rec, root)
               if p.get("from_goal") and not p.get("topics") and not p.get("none")]
    if not waiting:
        return ""
    p = waiting[-1]
    words = store.clean(p.get("name", ""), store.NAME).replace('"', "'")
    goal = words if words and not UNSAFE.search(words) else "the goal just saved"
    return json.dumps({"claude": CLAUDE.format(goal=goal), "action": "set-topic", "fields": {"project": p["id"]},
                       "choose": "topic"}, ensure_ascii=False)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=f"Draw {common.TITLE}'s facts for Home and its page again, from its folder.")
    ap.add_argument("--record")
    ap.add_argument("--now")
    a = ap.parse_args(argv)
    rec = common.record_dir(a.record)
    if not rec.is_dir():
        print(f"draw: {common.TITLE}'s folder isn't there yet.", file=sys.stderr)
        return 1
    root = common.root_of(rec)
    ok = everything(rec, root, common.now(a.now))
    print(for_claude(rec, root) or ("draw: say.json, home.json and the page drawn" if ok
                                    else "draw: say.json and home.json drawn, the page not"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
