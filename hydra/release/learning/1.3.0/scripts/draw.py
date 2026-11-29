"""Everything Research draws from what its folder holds, in one place, so a run, a save and the morning review all
write the same files the same way: say.json, home.json with the angles offer, and the page.

    python3 scripts/draw.py [--record DIR] [--now ISO]

Run alone, it draws them again now, as when the person's goals change, so Home's tile and the page follow at once. It
starts no model, makes no request and writes no run line. It prints one line, and exits 1 when the page couldn't be
drawn. Standard library only, Python 3.9 or newer.
"""
from __future__ import annotations

import argparse
import sys

import common
import home
import page
import say as say_file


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


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=f"Draw {common.TITLE}'s facts for Home and its page again, from its folder.")
    ap.add_argument("--record")
    ap.add_argument("--now")
    a = ap.parse_args(argv)
    rec = common.record_dir(a.record)
    if not rec.is_dir():
        print(f"draw: {common.TITLE}'s folder isn't there yet.", file=sys.stderr)
        return 1
    ok = everything(rec, common.root_of(rec), common.now(a.now))
    print("draw: say.json, home.json and the page drawn" if ok else "draw: say.json and home.json drawn, the page not")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
