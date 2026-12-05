#!/usr/bin/env python3
"""Hydra-OS's own files, moved from one version to the next. hydra update backs everything up first, then runs the new
core's copy of this, and puts
everything back when it exits 2.

    python3 scripts/migrate.py --root DIR [--check]

- Each file below carries its contract and version (FILES). An older one is moved one version at a time, by the step
  for its contract and version (STEPS), and each file moved is written whole: a temporary file, then a rename.
- A file from a newer version is kept as it is, never read or reset, and said; so is one whose contract isn't its own.
- --check moves nothing and says what would move.

1.0.0 is every file's first version, so there are no steps yet. It prints one line, counts only, and exits 0, or 2
with why.

Then, run by an update with no free-pages step of its own (not --check, and no HYDRA_FREE_PAGES=update, which an
update that brings them itself sets), the free pages of the release beside it, this core's release/
(hydralib/freepages.py): each one the home lacks added, each one it has at an older version brought up to it, a page
bought from the Shop left as it is and nothing removed, best effort, so a home on an older core, whose update has no
such step, gets them too. Python 3.9 standard library only."""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hydralib import files  # noqa: E402

FILES = {  # each file, relative to <root>: its contract's name and the version this core writes
    os.path.join("hydra", "config.json"): ("install", 1),
    os.path.join("yours", "settings.json"): ("settings", 1),
    os.path.join("yours", "sources.json"): ("sources", 1),
    os.path.join("yours", "layouts", "home.json"): ("yours", 1),
    os.path.join("hydra", "shop", "bought.json"): ("bought", 1),
}
TWIN_WAIT = 280  # seconds from the start for the twin step, inside an older update's 300 for migrate
FREE_WAIT = 180  # seconds from the start for the free pages: an older update gives its migrate 300
STEPS = {}  # {(contract name, from version): a function from that version's document to the next one's}; none at 1.0.0


class Stopped(Exception):
    """A step that failed: nothing after it moves, and the update puts everything back."""


def plan(root, files_=None, steps=None):
    """[(path, name, from, to)] for each file this core moves, and [path] for each from a newer version."""
    files_, steps = FILES if files_ is None else files_, STEPS if steps is None else steps
    moves, newer = [], []
    for rel, (name, version) in sorted(files_.items()):
        doc = files.read_json(os.path.join(root, rel), None)
        have = files.contract_of(doc.get("contract")) if isinstance(doc, dict) else None
        if not have or have[0] != name:
            continue  # missing, or not one this core keeps in that file: left as it is
        if have[1] > version:
            newer.append(rel)
        elif have[1] < version:
            moves.append((rel, name, have[1], version))
    return moves, newer


def run(root, check=False, files_=None, steps=None):
    """Each move made, one version at a time, whole file by whole file; Stopped at the first that can't be."""
    steps = STEPS if steps is None else steps
    moves, newer = plan(root, files_, steps)
    if check:
        return moves, newer
    for rel, name, start, end in moves:
        path = os.path.join(root, rel)
        doc = files.read_json(path, None)
        for v in range(start, end):
            step = steps.get((name, v))
            if step is None:
                raise Stopped("Hydra-OS has no step from %s/v%d." % (name, v))
            try:
                doc = step(doc)
            except Exception:
                raise Stopped("%s couldn't be moved to its next version." % rel)
            if not isinstance(doc, dict) or files.contract_of(doc.get("contract")) != (name, v + 1):
                raise Stopped("%s's step didn't give its next version." % rel)
        files.write_json(path, doc)
    return moves, newer


def line(moves, newer, check=False):
    said = ("%d %s would move." if check else "%d %s moved.") % (len(moves), "file" if len(moves) == 1 else "files") \
        if moves else "Nothing to move."
    if newer:
        said += " %d %s from a newer Hydra-OS, kept as %s." % (len(newer), "file is" if len(newer) == 1 else "files are",
                                                                "it is" if len(newer) == 1 else "they are")
    return said


def main(argv=None):
    started = time.monotonic()
    ap = argparse.ArgumentParser(description="Move Hydra-OS's own files to this version")
    ap.add_argument("--root", required=True)
    ap.add_argument("--check", action="store_true", help="move nothing, and say what would move")
    args = ap.parse_args(argv)
    try:
        moves, newer = run(os.path.abspath(args.root), check=args.check)
    except Stopped as e:
        print(str(e))
        return 2
    except OSError:
        print("Hydra-OS's files couldn't be moved.")
        return 2
    print(line(moves, newer, args.check))
    if not args.check:
        first_run_kept(os.path.abspath(args.root))
    if not args.check and os.environ.get("HYDRA_FREE_PAGES") != "update":  # an update with no free-pages step of its own
        free_pages(os.path.abspath(args.root), started + FREE_WAIT)
    if not args.check:  # every update, whichever core runs it: its own update.py has no such step
        twin_step(os.path.abspath(args.root), started + TWIN_WAIT)
    if not args.check:  # every update: a home set up with an address that has since changed moves to this core's
        served_step(os.path.abspath(args.root))
    return 0


def first_run_kept(root):
    """A home from before the first run's stage record, whose first session was done the old way (a goal kept or
    skipped and the morning review answered, or the step it last gave was done), records it as set up, so the new
    first run never starts in it. A home with the record, as setup now makes it, is left as it is."""
    from hydralib import settings, stages, you
    try:
        if os.path.exists(stages.path(root)):
            return
        goals = files.read_json(os.path.join(root, "yours", "goals.json"), {})
        kept = isinstance(goals, dict) and any(isinstance(g, dict) for g in goals.get("goals") or [])
        if you.first_at(root) == "done" or ((kept or "goal" in you.skipped(root)) and "review" in settings.read(root)):
            stages.mark(root, "set_up", "done")
        else:
            stages.start(root)
    except (OSError, ValueError):
        pass


def free_pages(root, deadline):
    """The release beside this core's scripts/, best effort and inside the deadline: whatever happens, the update
    goes on."""
    release = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "release")
    if not os.path.isfile(os.path.join(release, ".claude-plugin", "marketplace.json")):
        return
    try:
        from hydralib import applog, claude as cl, config as cfg, freepages
        applog.use(root)  # what it does in the core's own log, as the update's other steps are
        config = cfg.load(root)
        done = freepages.bring(config, release, cl.step_claude(config), deadline=deadline)
    except Exception as e:  # noqa: BLE001 (a free page never stops an update)
        print("Free pages: %s." % type(e).__name__)
        return
    if done:
        print("Free pages: %s." % ", ".join("%s %s" % (name, how) for name, how, _v in done))


def twin_step(root, deadline=None):
    """An add-on of theirs from another marketplace that shares a page's name, turned off inside Hydra-OS only, so
    a home set up before setup did it gets it too (hydralib/twins.py). Best effort: whatever happens, the update goes
    on."""
    try:
        from hydralib import claude as cl, config as cfg, registry, twins
        config = cfg.load(root)
        titles = {a["id"]: a.get("title") or a["id"] for a in registry.read(root).get("apps", [])
                  if isinstance(a, dict) and isinstance(a.get("id"), str) and a.get("kind") != "main"}
        lines = twins.turn_off(cl.step_claude(config), root, titles, config.get("claude_config", ""),
                               deadline=deadline)
        twins.keep(root, lines)  # the next Hydra-OS chat says it once: an older core keeps these lines in its log alone
    except Exception:  # noqa: BLE001 (a twin never stops an update)
        print("Other add-ons weren't checked this time.")
        return
    for line in lines:
        print(line)


def served_step(root, env=None, plugin=None):
    """config.json's shop addresses moved to this core's, as its build wrote them in its served.json, when the home
    names another https address and this core's is a real one (hydralib/served.py), so a home keeps its Shop and
    updates after the address it was set up with changes. Never under a test switch. Best effort: whatever happens,
    the update goes on. plugin: the core whose served.json counts, this one's by default."""
    env = os.environ if env is None else env
    if any(k.startswith("HYDRA_TEST_") for k in env):
        return False
    try:
        from hydralib import served
        path = os.path.join(root, "hydra", "config.json")
        doc = files.read_json(path, None)
        moving = served.moved(doc.get("shop"), plugin or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))) \
            if isinstance(doc, dict) else None
        if not moving:
            return False
        files.write_json(path, dict(doc, shop=moving))
    except Exception:  # noqa: BLE001 (an address never stops an update)
        return False
    print("The Shop reads Hydra-OS's catalog from its new address.")
    return True


if __name__ == "__main__":
    os.umask(0o077)  # what this process and its children make is this user's alone, whatever umask started it
    sys.exit(main())
