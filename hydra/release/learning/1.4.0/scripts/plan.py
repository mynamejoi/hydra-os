"""The week's scout, planned in code: which projects, which of the six questions, and
the exact queries, at most 6, each written by search.py from Research's shipped words and checked before it's listed.

- **When:** once a week, at the first morning review of the week (Monday's, or the next one when Monday's didn't run).
  A scout that couldn't search gets one catch-up the next morning, with only its missing searches.
- **Which projects:** three a week, two searches each, from those with a general topic: the topics searched longest
  ago first, so each gets its turn however many there are. Projects that share a general topic share its searches, so
  a topic is searched for one of them a week (the page shows one row a topic). The first look ever, on day one, is
  three searches at most, one round each across the topics: one goal's best three, or one each for three. A project
  whose searches would all be held gives its place to the next. A project with no topic yet is never searched for.
- **When each topic is looked into next** (next_looks): the weeks ahead planned as make() would plan them, nothing
  saved, so the page and Home's strip say the day the plan itself will pick.
- **Which searches:** an everyday goal's own general phrases, turned by the week; for any other personal goal, its
  closed topic's learn and gaps phrases, turned by the week, never selling or news; else, for a project or a goal
  about selling or building something, what's new every week, and one more that comes round in turn (learn, sell,
  opportunities, gaps, Claude skills), so each is asked about every five weeks.
- **Kept** in <record>/think/plan.json, out of what Claude sees: which project, topic and question each search serves,
  and the week each project was last searched for, which the next week's plan reads.

Standard library only, Python 3.9 or newer.
"""
from __future__ import annotations

import datetime as dt
import pathlib

import common
import search
import store

THINK = "think"
PLAN = "plan.json"
MOST = 6
A_WEEK = 3   # projects scouted a week, two searches each
FIRST_LOOK = 3   # searches in the first look ever, on day one
TURN = ("learn", "sell", "opportunities", "gaps", "skills")
PERSONAL = ("learn", "gaps")   # a personal goal's questions on a closed topic: how to do it well, and what's missed


def week_of(day: dt.date) -> dt.date:
    """The Monday a day's week starts on."""
    return day - dt.timedelta(days=day.weekday())


def load(rec: pathlib.Path) -> dict:
    doc = common.load_json(rec / THINK / PLAN, {}) or {}
    if not isinstance(doc, dict) or doc.get("contract") != "research-plan/v1":
        return {}
    doc["searches"] = [s for s in doc.get("searches") or [] if isinstance(s, dict) and isinstance(s.get("id"), str)]
    return doc


def save(rec: pathlib.Path, doc: dict) -> None:
    common.folder(rec / THINK)
    common.write_json(rec / THINK / PLAN, doc)


def last_scouted(rec: pathlib.Path, old: dict) -> dict:
    """{project id: the newest week it was searched for}: what the plan before this one carried, then that plan's own
    searches that ran, then the weeks finds were kept for, which a record from before plans carried it holds."""
    out = {k: v for k, v in (old.get("last") or {}).items() if isinstance(k, str) and isinstance(v, str)} \
        if isinstance(old.get("last"), dict) else {}
    ran, week = set(old.get("searched") or []), str(old.get("week") or "")
    for s in old.get("searches") or []:
        if s.get("id") in ran and isinstance(s.get("project"), str) and week > out.get(s["project"], ""):
            out[s["project"]] = week
    for f in store.finds(rec):
        p, w = f.get("project"), str(f.get("week") or "")
        if isinstance(p, str) and w > out.get(p, ""):
            out[p] = w
    return out


def make(rec: pathlib.Path, root: pathlib.Path, now) -> dict:
    """This week's plan, written whole: {"contract", "week", "made_at", "searches": [...], "held": n, "done": False,
    "caught_up", "first", "last"}."""
    plan = compose(rec, root, now, load(rec))   # load: an earlier week's, since make runs when this week has none
    save(rec, plan)
    return plan


def compose(rec: pathlib.Path, root: pathlib.Path, now, old: dict, finds=None) -> dict:
    """A week's plan, worked out from the plan before it and saved by nobody: make() saves this week's, and
    next_looks() plans the weeks ahead with it. finds: whether any find is kept, when the caller knows."""
    today = now.astimezone().date()
    week = week_of(today)
    doc = search.load()
    phrases = doc["phrases"]
    names = search.topics(doc)
    own = search.own_words(root, rec)
    turn = TURN[(week.toordinal() // 7) % len(TURN)]
    every = store.all_projects(rec, root)
    kept = bool(store.finds(rec)) if finds is None else finds
    first = not old and not kept   # the first look ever, on day one: three searches at most
    last = last_scouted(rec, old)
    ps = [p for p in every if p.get("topics")]
    def key(p):   # a topic by its words, so its twins on the list are one topic
        return names.get(store.first_topic(p, names))
    topic_last = {}   # a topic is as recent as its most recently searched project
    for p in ps:
        topic_last[key(p)] = max(topic_last.get(key(p), ""), last.get(p["id"], ""))
    ps.sort(key=lambda p: (topic_last.get(key(p), ""), last.get(p["id"], ""), p.get("added", ""), p["id"]))
    kinds = search.everyday(doc)
    held = 0
    taken = set()   # the topics already picked this week: projects that share a topic share its searches

    def candidates(p, most):
        """A project's searches in order, each (question, topic id, query), the held ones counted and left out: an
        everyday kind's own phrases, turned by the week; else what's new, the week's question and one more."""
        nonlocal held
        tid = next((t for t in p["topics"] if t in names), None)
        if tid is None:
            return []
        if tid in kinds:
            some = kinds[tid].get("searches") or []
            turn_at = 0 if first or not some else (week.toordinal() // 7) % len(some)   # the first look: best first
            wanted = [(s["question"], tid, s["phrase"]) for s in some[turn_at:] + some[:turn_at]]
        elif p.get("personal"):   # a personal goal on a closed topic: about doing it, never selling it or its news
            some = [(q, ph) for q in PERSONAL for ph in phrases.get(q) or []]
            turn_at = 0 if first or not some else (week.toordinal() // 7) % len(some)
            wanted = [(q, tid, ph) for q, ph in some[turn_at:] + some[:turn_at]]
        else:
            second = p["topics"][1] if len(p["topics"]) > 1 and p["topics"][1] in names else tid   # a second topic
            third = "learn" if turn != "learn" else "gaps"                                        # takes the turn's
            wanted = []
            for q, t_ in (("new", tid), (turn, second), (third, tid)):
                options = phrases.get(q) or []
                if options:
                    wanted.append((q, t_, options[(week.toordinal() // 7) % len(options)]))
        out = []
        for q, t_, phrase in wanted[:most]:
            text = search.query(phrase, names[t_] if t_ not in kinds else "", today)
            if search.problem(text, doc, own, today.year):
                held += 1
            else:
                out.append((q, t_, text))
        return out

    picked = []
    if first:   # one round each, across the topics, until three: one goal's best three, or one for each of three
        lists = []
        for p in ps:
            if len(lists) >= FIRST_LOOK:   # one round each takes three topics at most
                break
            if key(p) in taken:
                continue
            got = candidates(p, FIRST_LOOK)
            if got:
                lists.append((p, got))
                taken.add(key(p))
        for r in range(FIRST_LOOK):
            for p, got in lists:
                if r < len(got) and len(picked) < FIRST_LOOK:
                    picked.append((p, got[r]))
    else:
        chosen = 0
        for p in ps:
            if chosen >= A_WEEK or len(picked) >= MOST:
                break
            if key(p) in taken:
                continue
            got = candidates(p, 2)
            if got:
                chosen += 1
                taken.add(key(p))
                picked += [(p, g) for g in got[:MOST - len(picked)]]
    searches = [{"id": f"s{n:02d}", "query": text, "project": p["id"], "topic": tid, "question": q}
                for n, (p, (q, tid, text)) in enumerate(picked, 1)]
    ids = {p["id"] for p in every}
    return {"contract": "research-plan/v1", "week": week.isoformat(), "made_at": common.iso(now), "searches": searches,
            "held": held, "done": False, "caught_up": "", "first": first,
            "last": {k: v for k, v in sorted(last.items()) if k in ids}}


def this_week(rec: pathlib.Path, now) -> dict:
    """This week's plan, or {} when none was made this week."""
    p = load(rec)
    return p if p.get("week") == week_of(now.astimezone().date()).isoformat() else {}


def looked(rec: pathlib.Path) -> set:
    """The projects searched for at least once: what the plans carried, then the weeks finds were kept for."""
    return set(last_scouted(rec, load(rec)))


def next_looks(rec: pathlib.Path, root: pathlib.Path, now, today_review: bool = False, weeks: int = 12) -> dict:
    """{general topic id: the day it's next looked into} for each topic Research looks into, by working out the coming
    weeks as make() plans them, nothing saved. A search this week's plan still owes runs at the next morning review: a
    catch-up the next morning, or the rest of a review that didn't finish. With no plan this week, the next morning
    review makes one: today, a Monday's or with today_review (day one's practice review), else tomorrow. A topic left
    out isn't looked into within `weeks`: the review is off, or its searches would all be held."""
    if common.review_off(root):
        return {}
    today = now.astimezone().date()
    names = search.topics(search.load())
    topic_of = {p["id"]: store.first_topic(p, names) for p in store.all_projects(rec, root)}
    want = {t for t in topic_of.values() if t}
    out = {}
    cur = this_week(rec, now)
    if cur:
        have = set(cur.get("searched") or [])
        owed = [s for s in cur.get("searches") or [] if s.get("id") not in have]
        if owed and (not cur.get("done") or not cur.get("caught_up")):   # they run at the next morning review
            for s in owed:
                if topic_of.get(s.get("project")):
                    out.setdefault(topic_of[s["project"]], today + dt.timedelta(days=1))
            have |= {s["id"] for s in owed}
        day, before = week_of(today) + dt.timedelta(days=7), dict(cur, searched=sorted(have))
    else:
        day = today if today.weekday() == 0 or today_review else today + dt.timedelta(days=1)
        before = load(rec)
    kept = bool(store.finds(rec))
    for _ in range(weeks):
        if want <= set(out):
            break
        at = dt.datetime.combine(day, dt.time(12, 0), tzinfo=now.tzinfo)
        plan = compose(rec, root, at, before, finds=kept)
        for s in plan["searches"]:
            if topic_of.get(s["project"]):
                out.setdefault(topic_of[s["project"]], day)
        before = dict(plan, searched=[s["id"] for s in plan["searches"]], done=True)
        kept = kept or bool(plan["searches"])   # a week that searched counts as a look, so the next isn't a first
        day = week_of(day) + dt.timedelta(days=7)
    return {t: d for t, d in out.items() if t in want}
