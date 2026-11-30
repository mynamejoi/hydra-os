"""What Research concluded: <record>/say.json, say/v1, written whole, mode 0600. Home, the
summary, the larger views Claude reads when asked, and the morning review's next ask read this one file.

- **headline and insights:** this week's lead find, or the plain state when there's none: the first scout's day, nothing
  new, a scout that couldn't search, no project yet, no topic yet, or the morning review off. One insight a block,
  never a count of Research's work. Your projects' says plainly when Research has no searches for some of them yet.
- **suggestions:** a move a project, from this week's finds of what Research still looks into, at most three, each
  with its why. Never a button. The first is Home's suggestion from Research.
- **questions:** [], since Research asks nothing: its projects come from the person's goals and from what they tell
  Claude, and each project's topic from its own words or from Claude.
- **goals:** [], since Research counts no goal (fits null).

Typed words never go in this file: a find's words come here only when they hold no project's name, no word of one that
isn't a shipped word, and no note's title. Standard library only, Python 3.9 or newer.
"""
from __future__ import annotations

import datetime as dt

import common
import plan as planner
import search
import store

QN = {"learn": "Learn", "sell": "Sell", "new": "What's new", "opportunities": "Opportunities", "gaps": "Gaps",
      "skills": "Claude skills"}
STALE_HOURS = 26
# The plain states (plain, one idea a line, no exclamation marks, no "please", "just" or "simply"), and the line
# each shows under it on the page
# One truth on when Research works, said the same way wherever it says when; Home's tile takes one sentence of 60
WHEN = "Research looks into your goals once a week."
FIRST = WHEN   # any day: the first review after a project has a topic
TILE_NO_GOAL = "Looks things up for your goals. Tell Claude a goal to start."   # Home's tile, before any goal
FIRST_DONE = "First look done. Next one Monday."   # Home's tile, after the first look until the next
TILE_NO_TOPIC = "No general searches fit yet. You don't need to do anything."   # Home's tile, with no searches yet
NAME_ONE = "No projects yet."
OFF = "Research fills in once the morning review is back on. Help turns it on."
# Home's tile, each one line of 60 at most: with the review off, and between a goal landing and its first look
OFF_TILE = "Looks once the morning review is on. Help turns it on."
FIRST_PRACTICE = "First look comes with today's practice review."
FIRST_NEXT = "First look comes with your next morning review."
NOTHING = "Nothing new for your projects this week."
COULDNT = "This week's scout couldn't search."
NO_TOPIC = "Research has no searches for your goals or projects yet."
NEXT = {FIRST: "One move for each project lands here.",
        NAME_ONE: "Your goals and the projects you tell Claude about show here.",
        NOTHING: "Research looks into your goals once a week.", COULDNT: "It tries again tomorrow morning.",
        NO_TOPIC: "Finds show here once a project has a general topic."}
# The same lines said of goals, on a page where only goals exist: someone with only personal goals never reads
# "projects"
GOALS_WORDS = {NOTHING: "Nothing new for your goals this week.",
               NO_TOPIC: "Research has no searches for your goals yet.",
               COULDNT: "This week's searches couldn't run.",
               NEXT[FIRST]: "One move for each goal lands here.",
               NEXT[NO_TOPIC]: "Finds show here once a goal has general searches. You don't need to do anything.",
               "A quiet week for your projects.": "A quiet week for your goals.",
               "Each week's finds show here, with one move for each project.":
                   "Each week's finds show here, with one move for each goal."}


def asks_six(p: dict, kinds=None) -> bool:
    """Whether Research asks the six questions for it, what to learn, how it could sell, what's new and the rest: a
    project named on the page or in the chat before 1.4.0, and a goal or an added topic about selling or building
    something whose topic is one of the closed list. Every other goal or topic gets only learn and gaps (plan.py): its
    everyday kind's phrases, or a closed topic's learn and gaps phrases, or nothing yet."""
    if p.get("by") != "goal" and p.get("kind") != store.TOPIC:
        return True
    kinds = search.everyday(search.load()) if kinds is None else kinds
    t = next(iter(p.get("topics") or []), None)
    return bool(t) and t not in kinds and not p.get("personal")


def sells(p: dict, kinds=None) -> bool:
    """Whether how it could sell is one of its questions: a project or goal asked the six, on a topic of the closed
    list, since an everyday kind's phrases are learn and gaps alone."""
    kinds = search.everyday(search.load()) if kinds is None else kinds
    t = next(iter(p.get("topics") or []), None)
    return asks_six(p, kinds) and bool(t) and t not in kinds


def only_goals(ps: list) -> bool:
    """Whether everything Research scouts is a goal it asks only learn and gaps for, so the page shows each as a goal
    and its words say goals, not projects."""
    kinds = search.everyday(search.load())
    return bool(ps) and not any(asks_six(p, kinds) for p in ps)


def said(line: str, ps: list) -> str:
    """A line as the page says it: of goals where only goals exist, else as it is."""
    return GOALS_WORDS.get(line, line) if only_goals(ps) else line


def next_scout(now) -> dt.date:
    today = now.astimezone().date()
    return planner.week_of(today) + dt.timedelta(days=7)


def guard(rec, root) -> list:
    """Everything whose words a find may never hold: what Research looks into, and what it stopped looking into."""
    return store.all_projects(rec, root, stopped_too=True)


def looked_into(rec, root, finds: list) -> list:
    """The finds of what Research still looks into: a topic the person stopped keeps its finds out of say.json, Home
    and the shared file."""
    ids = {p["id"] for p in store.all_projects(rec, root)}
    return [f for f in finds if f.get("project") in ids]


def strict_ok(text: str, rec, root, ps: list) -> bool:
    """Whether a find's words may go into say.json, home.json or the shared file: no word of the person's name or city,
    no project's name, no word of a project's name that isn't a shipped word, and no note's title. ps is guard()'s."""
    doc = search.load()
    allowed = search.shipped(doc)
    ws = search.words_of(text)
    strong, _ = search.own_words(root, rec)
    if any(w in strong for w in ws):
        return False
    joined = " " + " ".join(ws) + " "
    for p in ps:
        name = search.words_of(p.get("name", ""))
        if name and f" {' '.join(name)} " in joined:
            return False
        if any(len(w) >= 4 and w not in allowed and w in ws for w in name):
            return False
    for n in store.notes(rec):
        t = " ".join(search.words_of(n.get("title", "")))
        if t and f" {t} " in joined:
            return False
    return True


def week_finds(rec, now) -> tuple:
    """(the finds of the newest scout, this week's or else last week's, and its week), the best sourced first."""
    fs = store.finds(rec)
    for week in (planner.week_of(now.astimezone().date()), planner.week_of(now.astimezone().date()) - dt.timedelta(days=7)):
        got = [f for f in fs if f.get("week") == week.isoformat()]
        if got:
            got.sort(key=lambda f: (-len(f.get("sources") or []), f.get("kept_at", "")))
            return got, week
    return [], None


def practice_due(root) -> bool:
    """Whether day one's practice review is about to run, as the first run's shared stage record has it: a first goal
    recorded, and neither the practice review nor the day's close yet."""
    doc = common.load_json(root / "hydra" / "panel" / "stages.json", {}) or {}
    if not isinstance(doc, dict) or doc.get("contract") != "stages/v1":
        return False
    return isinstance(doc.get("first_goal"), dict) and "practice_review" not in doc and "set_up" not in doc


def first_done(p) -> bool:
    """Whether this week's scout has searched, so a first scout is no longer to come."""
    return bool(p and p.get("done") and p.get("searched"))


def state_line(rec, root, now, ps: list, finds: list) -> str:
    if common.review_off(root):
        return OFF
    if not ps:
        return NAME_ONE
    if not any(p.get("topics") for p in ps):
        return NO_TOPIC
    p = planner.this_week(rec, now)
    if p and p.get("done") and p.get("searches") and not p.get("searched"):
        return COULDNT
    if not store.finds(rec) and not first_done(p):
        return FIRST
    return NOTHING if not finds else ""


def untopiced(rows: list, ps: list = None) -> str:
    """A block's line when Research has no searches for some of its rows yet, said plainly, asking nothing, else "".
    rows are the block's, ps everything Research scouts: with none of them topical, the header says it."""
    ps = rows if ps is None else ps
    n = sum(1 for p in rows if not p.get("topics"))
    if not n or not any(p.get("topics") for p in ps):
        return ""
    if n == len(rows):
        return "Research has no general searches for these yet." if n > 1 else "Research has no general searches for it yet."
    return ("Research has no general searches for one of these yet." if n == 1
            else f"Research has no general searches for {n} of these yet.")


def goals_and_projects(ps: list) -> tuple:
    """(the goals the page shows as goals, by learn and gaps alone, the only questions asked for them; every one else,
    shown as a project by the six questions)."""
    kinds = search.everyday(search.load())
    goals = [p for p in ps if not asks_six(p, kinds)]
    return goals, [p for p in ps if p not in goals]


def compose(rec, root, now) -> dict:
    """say.json from the store."""
    ps = store.all_projects(rec, root)
    finds, week = week_finds(rec, now)
    finds = looked_into(rec, root, finds)
    state = state_line(rec, root, now, ps, finds)
    words = guard(rec, root)
    ok = [f for f in finds if strict_ok(" ".join([f["line"], f["move"], f["why"]]), rec, root, words)]
    lead = ok[0] if ok else None
    headline = (lead["move"] if lead else said(state or "A quiet week for your projects.", ps))[:90]
    # the page's conclusion is its header's (every page leads in one place), so This
    # week shows its rows alone: the lead's line and move are already its first row
    insights = [{"id": "i-week", "block": "header", "text": (lead["line"] if lead else said(state or NOTHING, ps))[:120]}]
    goals, projects = goals_and_projects(ps)
    for bid, rows in (("goal-list", goals), ("projects", projects)):
        if untopiced(rows, ps):
            insights.append({"id": f"i-{bid}", "block": bid, "text": untopiced(rows, ps)})
    nxt = next_scout(now)
    suggestions = []
    seen = set()
    for f in ok:
        if f["project"] in seen or len(suggestions) >= 3:
            continue
        seen.add(f["project"])
        suggestions.append({"id": f"s-{f['id'][2:]}", "text": f["move"][:120], "why": f["why"][:140], "answers": "i-week",
                            "kind": "model"})
    return {"contract": "say/v1", "as_of": common.iso(now),
            "stale_after": common.iso(now + dt.timedelta(hours=STALE_HOURS)), "headline": headline,
            "measure": {"label": "Research looks into your goals", "value": f"{nxt:%a %b} {nxt.day}", "note": "each week"},
            "insights": insights, "suggestions": [] if common.review_off(root) else suggestions,
            "questions": [], "goals": []}


def write(rec, doc: dict) -> None:
    common.write_json(rec / "say.json", doc)


def load(rec):
    doc = common.load_json(rec / "say.json", None)
    return doc if isinstance(doc, dict) and doc.get("contract") == "say/v1" else None
