"""Research's facts for Home: <record>/home.json, home/v3, and its one offer,
shared/angles.json, angles/v1, which Content reads.

Home draws Research as one quiet strip from `looking`: the general topic of the first row on Research's page, the day
it's next looked into, and whether it's been looked into before, which Home words against its own today ("Looking into
running. Looks again Monday."). With nothing being looked into, `looking` is null and Home says `line`. A Home from
before the strip draws Research's tile from the rest: a word, one line, the 14 days as each day's finds, with no
picture until the first (release notes stay on Research's own page), and Research's first move as its suggestion. Its
words say a look is done only when this week's plan really searched, never because a file is there. Its suggestion
carries its say.json id, which Today's "Not useful" sends back, and the finding its reason comes from as its
`source`, which Home shows as "Source: <site>"; it links to Looking into, and it's left out past
stale_after, with the review off, or with the person's suggestions off. Research asks nothing, so it gives no questions
and no move. A topic the person stopped keeps its finds out of all of it.

Written from say.json at the end of each run, after each save and after the morning review, whole or not at all, 0600.
Never a typed word, a key or a token: a project's name stays on Research's page, and every find's words here passed
say.strict_ok first.

Standard library only, Python 3.9 or newer.
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys

import common
import looking
import plan as planner
import say as say_file
import search
import store

LINE = 60
TOPIC = 40   # the strip's topic, at most
ANGLES_WEEKS = 4
ANGLES_MOST = 8
ANGLE_KINDS = ("new", "learn", "opportunities")


def state(rec, doc, now) -> str:
    if doc is None:
        return "new"
    runs = [r for r in common.read_jsonl(rec / "runs.jsonl") if r.get("started_at")]
    if runs and runs[-1].get("ok") is False and runs[-1].get("state") == "failed":
        return "failed"
    stale = common.parse_time(doc.get("stale_after"))
    return "stale" if stale and now > stale else "ok"


def days(rec, now) -> dict:
    today = now.astimezone().date()
    first = today - dt.timedelta(days=13)
    finds = [0] * 14   # the finds alone: release notes stay on Research's own page, so no picture until a find
    for f in store.finds(rec):
        t = common.parse_time(f.get("kept_at"))
        if t and first <= t.astimezone().date() <= today:
            finds[(t.astimezone().date() - first).days] += 1
    values = finds
    lit = [i for i in range(14) if finds[i]]
    return {"to": today.isoformat(), "values": [v if v else None for v in values], "lit": lit, "ref": None,
            "label": f"The last 14 days, {first:%b} {first.day} to today, as each day's finds for your goals.",
            "caption": ""}


def word_and_line(rec, root, now, doc) -> tuple:
    ps = store.all_projects(rec, root)
    finds, _ = say_file.week_finds(rec, now)
    words = say_file.guard(rec, root)
    ok = [f for f in say_file.looked_into(rec, root, finds)
          if say_file.strict_ok(" ".join([f["line"], f["move"], f["why"]]), rec, root, words)]
    if common.review_off(root):
        return "Review off", say_file.OFF_TILE
    if not ps:
        return "No goals yet", say_file.TILE_NO_GOAL
    if not any(p.get("topics") for p in ps):
        return "No searches yet", say_file.TILE_NO_TOPIC
    p = planner.this_week(rec, now)
    if p.get("first") and say_file.first_done(p):   # a look that really searched, never a file that's there
        return (f"{len({f['project'] for f in ok})} to read" if ok else "Nothing new"), say_file.FIRST_DONE
    if ok:
        n = len({f["project"] for f in ok})
        line = ok[0]["line"] if len(ok[0]["line"]) <= LINE else "This week's finds are on the page."
        return f"{n} to read", line
    if not store.finds(rec) and not say_file.first_done(p):
        return "Starting soon", say_file.FIRST_PRACTICE if say_file.practice_due(root) else say_file.FIRST_NEXT
    return "Quiet week", say_file.said(say_file.NOTHING, ps)


def compose(rec, root, now, doc) -> dict:
    st = state(rec, doc, now)
    word, line = word_and_line(rec, root, now, doc)
    sug = None
    first = next((x for x in (doc or {}).get("suggestions") or [] if isinstance(x, dict)), None)
    settings = common.load_json(root / "yours" / "settings.json", {}) or {}
    quiet = isinstance(settings, dict) and settings.get("suggestions") is False   # the person turned suggestions off
    if first and st != "stale" and not common.review_off(root) and not quiet and isinstance(first.get("id"), str) \
            and isinstance(first.get("text"), str) and isinstance(first.get("why"), str):
        sug = {"id": first["id"], "text": first["text"], "why": first["why"], "link": f"{common.ID}#looking"}
        src = source(rec, first["id"])
        if src:   # its reason is that finding's: Home says "Source: <site>", opening it in the person's browser
            sug["source"] = src
    finds, _ = say_file.week_finds(rec, now)
    n = len(say_file.looked_into(rec, root, finds))
    ps = store.all_projects(rec, root)
    dates = []
    if not common.review_off(root) and any(p.get("topics") for p in ps):   # Coming up: when Research next looks
        first = not store.finds(rec) and not say_file.first_done(planner.this_week(rec, now))
        nxt = now.astimezone().date() + dt.timedelta(days=1) if first else say_file.next_scout(now)
        dates = [{"day": nxt.isoformat(), "label": "Research looks into your goals", "kind": "read"}]
    return {"contract": "home/v3", "id": common.ID, "state": st,
            "as_of": (doc or {}).get("as_of") or common.iso(now), "word": word, "line": line, "days": days(rec, now),
            "suggest": sug, "questions": [], "move": None,
            "dates": dates,
            "week": {"word": "quiet" if n == 0 else "steady" if n <= 3 else "busy"},
            "looking": strip(rec, root, now),
            "updated_at": common.iso(now)}


def source(rec, sid: str):
    """The finding a suggestion's reason comes from, as the kit's out-link, {"href", "text"}: its first https source,
    to a named host, and the site's words, 80 at most. say.json's suggestion s-<x> is the move of find f-<x>."""
    fid = "f-" + sid[2:] if isinstance(sid, str) and sid.startswith("s-") else ""
    f = next((f for f in store.finds(rec) if f.get("id") == fid), None)
    url = str(looking.source_of(f).get("url", "")) if f else ""
    host = url.split("/")[2] if url.startswith("https://") and url.count("/") >= 2 else ""
    if not host or any(c in url for c in " <>\"\\") or "@" in host or ":" in host:
        return None
    text = str(looking.source_of(f).get("site") or looking.site_of(url))[:80]
    return {"href": url, "text": text} if text else None


def strip(rec, root, now):
    """Home's strip: {"topic", "day", "again"} for the first row on Research's page, its topic what
    Research looks into in its own general words, never anything typed, 40 characters at most: a name longer than that
    gives its topic's own shorter words ("handmade marketplace selling"). None when nothing is being looked into."""
    first = next(iter(looking.rows(rec, root, now)["rows"]), None)
    if first is None or first["next"] is None:
        return None
    words = first["words"] if len(first["words"]) <= TOPIC else search.topics(search.load()).get(first["topic"], "")
    if not 1 <= len(words) <= TOPIC:
        return None
    return {"topic": words, "day": first["next"].isoformat(), "again": first["again"]}


def angles(rec, root, now) -> dict:
    """angles/1: the kept finds of the last four weeks on what's new, learn or opportunities, at most eight,
    newest first, each its general topic and never its project, its checked line and its https source."""
    ps = say_file.guard(rec, root)
    names = search.topics(search.load())
    first = (planner.week_of(now.astimezone().date()) - dt.timedelta(weeks=ANGLES_WEEKS - 1)).isoformat()
    out = []
    for f in sorted(say_file.looked_into(rec, root, store.finds(rec)), key=lambda f: f.get("kept_at", ""), reverse=True):
        if f.get("question") not in ANGLE_KINDS or str(f.get("week", "")) < first or f.get("topic") not in names:
            continue
        src = next((s for s in f.get("sources") or [] if isinstance(s, dict) and str(s.get("url", "")).startswith("https://")), None)
        if src is None or not say_file.strict_ok(f["line"], rec, root, ps):
            continue
        out.append({"id": f["id"], "topic": names[f["topic"]], "kind": f["question"], "line": f["line"],
                    "source": {"url": src["url"], "site": src.get("site", "")}})
        if len(out) >= ANGLES_MOST:
            break
    return {"contract": "angles/v1", "as_of": common.iso(now), "stale_after": common.iso(now + dt.timedelta(days=14)),
            "angles": out}


def build(rec, root, now, doc) -> dict:
    h = compose(rec, root, now, doc)
    common.write_json(rec / "home.json", h)
    common.folder(rec / "shared")
    common.write_json(rec / "shared" / "angles.json", angles(rec, root, now))
    return h


def main(argv=None) -> int:
    """home.json and the angles offer again, from say.json as it is now."""
    ap = argparse.ArgumentParser(description=f"Write {common.TITLE}'s facts for Home from its say.json.")
    ap.add_argument("--record")
    ap.add_argument("--now")
    a = ap.parse_args(argv)
    rec = common.record_dir(a.record)
    if not rec.is_dir():
        print(f"home: {common.TITLE}'s folder isn't there yet.", file=sys.stderr)
        return 1
    h = build(rec, common.root_of(rec), common.now(a.now), say_file.load(rec))
    print(f"home: wrote home.json ({h['state']}) and the angles offer ({len(common.load_json(rec / 'shared' / 'angles.json', {}).get('angles') or [])} angles)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
