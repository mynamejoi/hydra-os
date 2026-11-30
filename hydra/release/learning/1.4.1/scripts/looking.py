"""Research's one list, "Looking into": a row for each general topic it looks into, worked out once here for the page
(page.py) and for Home's strip (home.py), so the two always say the same thing.

- **A row is a general topic** from Research's own list (search.json), never a goal's words: the topic of each goal
  Research looks into, and of each topic the person added on the page or in the chat, whose own words title its row
  on the page alone, never in say.json, Home's strip or the page's summary, which take its general name. Two that
  share a topic share its row, as they share its searches (plan.py), and so do a closed topic and an everyday kind
  with the same words (search.twins). The row goes by its everyday kind's id where it has one (search.row_id).
- **Each row:** what Research looks into for it, named from its searches ("Beginner running plans"), or the person's
  own words when only their additions brought it ("Stretching after runs", with "You added this Jan 16" under it); its
  newest find in one sentence, with its source and day, else a quiet line ("First look Monday.", "Nothing found
  yet."); the day it's next looked into, worked out as the plan will pick it (plan.next_looks); and one action,
  Stop looking.
- **Stopped topics** fold at the end, each with Start again, while a goal or an addition still has that topic.
- **The order:** the newest find first, then the rest by when they're next looked into.
- **What has no general searches yet** gets no row. The list says so once, in one quiet line.

Standard library only, Python 3.9 or newer.
"""
from __future__ import annotations

import datetime as dt

import common
import plan as planner
import say as say_file
import search
import store

ROWS = 20   # the kit's most for a list


def title_of(words: str) -> str:
    """A topic's words as a row's title: "Running", "Handmade ceramics"."""
    return words[:1].upper() + words[1:]


def day_name(d: dt.date, today: dt.date) -> str:
    """A day as a quiet line says it: "today", a weekday in the week ahead ("Monday"), else "Mon Jan 25"."""
    n = (d - today).days
    if n == 0:
        return "today"
    if 0 < n < 7:
        return f"{d:%A}"
    return common.day_words(d)


def short_date(d: dt.date) -> str:
    """"Jan 16", as the line under an added topic says when."""
    return f"{d:%b} {d.day}"


def source_of(f: dict) -> dict:
    return next((s for s in f.get("sources") or [] if isinstance(s, dict) and str(s.get("url", "")).startswith("https://")), {})


def site_of(url: str) -> str:
    host = url.split("/")[2] if url.count("/") >= 2 else url
    return host[4:] if host.startswith("www.") else host


def found_on(f: dict) -> dt.date | None:
    t = common.parse_time(f.get("kept_at"))
    if t:
        return t.astimezone().date()
    try:
        return dt.date.fromisoformat(str(f.get("week")))
    except ValueError:
        return None


def rows(rec, root, now) -> dict:
    """{"rows": [row], "stopped": [row], "untopiced": {"goals": n, "added": n}}, each row
    {"topic", "title", "words", "label", "added", "find", "state", "next", "again"}:
    - topic: its id on Research's list; words, what Research looks into for it, mid-sentence, for Home's strip and the
      summary; label, the same as a title; title, the row's title: the label, or the person's own words for what only
      they added;
    - added: the day the person added it, when only their additions brought it, else None;
    - find: its newest find, else None, when state is "first" (never looked into yet) or "nothing" (looked, nothing
      kept);
    - next: the day it's next looked into, or None; again: whether it's been looked into before.
    A stopped row has topic, title, words and label alone."""
    doc = search.load()
    names = search.topics(doc)
    today = now.astimezone().date()
    ps = store.all_projects(rec, root)
    groups, ids_of, untopiced = {}, {}, {"goals": 0, "added": 0}
    for p in ps:   # by the topic's words: a closed topic and an everyday kind that say the same thing are one row
        t = store.first_topic(p, names)
        if t:
            groups.setdefault(names[t], []).append(p)
            ids_of.setdefault(names[t], set()).add(t)
        else:
            untopiced["goals" if p.get("by") == "goal" else "added"] += 1
    looks = planner.next_looks(rec, root, now, today_review=say_file.practice_due(root))
    seen = planner.looked(rec)
    finds = store.finds(rec)
    out = []
    for words, members in groups.items():
        t, nexts = search.row_id(ids_of[words], doc), [looks[x] for x in ids_of[words] if looks.get(x)]
        name, title = named(t, members, doc)
        ids = {p["id"] for p in members}
        mine = [f for f in finds if f.get("project") in ids and f.get("line")]
        newest = max(mine, key=lambda f: (str(f.get("kept_at", "")), str(f.get("week", ""))), default=None)
        again = bool(mine) or bool(ids & seen)
        added = None
        if all(p.get("by") != "goal" for p in members):
            on = [common.parse_time(p.get("added")) for p in members]
            on = [d.astimezone().date() for d in on if d]
            added = min(on) if on else None
        state = "found" if newest else "nothing" if again else "first"
        out.append({"topic": t, "title": title, "words": name, "label": title_of(name), "added": added, "find": newest,
                    "state": state, "next": min(nexts) if nexts else None, "again": again})
    found = sorted((r for r in out if r["find"]), key=lambda r: r["title"])
    found.sort(key=lambda r: str(r["find"].get("kept_at", "")), reverse=True)   # the newest find first
    far = today + dt.timedelta(days=3650)
    out = found + sorted((r for r in out if not r["find"]), key=lambda r: (r["next"] or far, r["title"]))
    held = {}   # the stopped projects, by their topic's words
    for p in store.all_projects(rec, root, stopped_too=True):
        t = store.first_topic(p, names)
        if p.get("stopped") and t:
            held.setdefault(names[t], []).append(p)
    stopped = {}
    for t in store.stopped(rec):
        if t in names and names[t] in held:
            stopped.setdefault(names[t], set()).add(t)
    rows_off = []
    for words, ids in stopped.items():
        t = search.row_id(ids, doc)
        name, title = named(t, held[words], doc)
        rows_off.append({"topic": t, "title": title, "words": name, "label": title_of(name)})
    stopped = sorted(rows_off, key=lambda r: r["title"])
    return {"rows": out, "stopped": stopped, "untopiced": untopiced}


def named(t: str, members: list, doc: dict) -> tuple:
    """(what Research looks into for a row, in its own general words; the row's title). The title is that, unless only
    the person's own additions brought the row: then it's their own words, as they typed it, which the page alone
    shows."""
    name = search.name_of(t, doc, maker=any(say_file.asks_six(p) for p in members))
    added = sorted((p for p in members if p.get("by") != "goal"), key=lambda p: (str(p.get("added", "")), p["id"]))
    if added and len(added) == len(members) and store.clean(added[0].get("name", ""), store.NAME):
        return name, store.clean(added[0]["name"], store.NAME)
    return name, title_of(name)


def find_line(r: dict) -> str:
    """A row's newest find in one sentence, as kept: at most 80 characters, checked when the review saved it."""
    return str((r.get("find") or {}).get("line") or "")


def quiet_line(r: dict, today: dt.date, practice: bool) -> str:
    """A row's line when it has no find: that nothing was found yet, or its first look. With the review off there's no
    day to say, and the header says why, once."""
    if r["state"] == "nothing":
        return "Nothing found yet."
    if r["next"] is None:
        return "Not looked into yet."
    if practice and r["next"] == today:
        return "First look comes with today's practice review."
    return f"First look {day_name(r['next'], today)}."


def when_line(r: dict) -> str:
    """The right-hand caption: "Looks again Mon Jan 18", or "Looks Mon Jan 18" before its first look."""
    if r.get("next") is None:
        return ""
    return f"{'Looks again' if r['again'] else 'Looks'} {common.day_words(r['next'])}"


def untopiced_line(n: dict) -> str:
    """One quiet line for what has no general searches yet, or "". A goal's topic is Claude's to set, so the person
    has nothing to do; a topic they added in the chat, Claude sets as they tell it."""
    if n["goals"] == 1:
        return "One of your goals has no general searches yet. You don't need to do anything."
    if n["goals"] > 1:
        return "Some of your goals have no general searches yet. You don't need to do anything."
    if n["added"]:
        return "Research has no general searches for something you added yet. Tell Claude in the chat what it's about."
    return ""
