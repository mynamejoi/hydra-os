"""Reading a goal: the one way a goal in yours/goals.json and its progress in
the measuring app's say.json become what a page shows. The state, with its word and caption; the share and the plan
of its small plot; who measures a goal that isn't measured yet; the tally; and the order.

The main plugin's kit carries this same reading for every page, as kit.read_goals, and the two read every goal the
same. Goals' run and its save path read through this copy.

    read_goal(goal, entry, app, today, stale=False)   one goal and its say.json entry in, one reading out (pure)
    read_goals(root, now=None, app=None)              {"goals": [...], "tally": "2 of 4 on pace, 2 new"}

Nothing here writes. Standard library only.
"""
from __future__ import annotations

import datetime as dt
import re
import pathlib

import common
import goalsfile
import pages

WORDS = {"aside": "Set aside", "done": "Done", "new": "", "missed": "Missed", "unknown": "Can't tell yet",
         "started": "Just started", "behind": "Behind", "on": "On pace", "ahead": "Ahead"}
COUNTED = ("behind", "on", "ahead", "unknown", "missed")  # the states the tally counts
NEW = ("new", "started")  # the states the tally's ", 2 new" counts
DONE_DAYS = 7  # a done goal stays in hand this long, then joins Goals' quiet list
WEEK = 7  # the first window of a goal that isn't said as a rate
RATE_WEEKS, RATE_MONTHS = 4, 3  # a goal said as a rate is read by its last four whole weeks, or three whole months
OFF_COUNT = {1: "one week", 2: "two weeks", 3: "three weeks", 4: "four weeks"}
ISO_DAY = re.compile(r"\d{4}-\d\d-\d\d")


def weeks_off(goal: dict) -> dict:
    """A goal's weeks off, {its Monday: their reason}: weeks they told Claude they missed for a reason (sick, travel,
    rest), each left out of what a goal said as a rate a week or a day did and needed. The kit's weeks_off reads
    the same."""
    out, off = {}, goal.get("off")
    for w in off if isinstance(off, list) else []:
        week = w.get("week") if isinstance(w, dict) else None  # a day as YYYY-MM-DD, its Monday, and nothing else
        d = common.day(week) if isinstance(week, str) and ISO_DAY.fullmatch(week) else None
        why = " ".join(str(w.get("why") or "").split()) if isinstance(w, dict) else ""
        if d is not None and d.weekday() == 0 and why:
            out[d] = why
    return out


def clamp(x: float) -> float:
    return 0.0 if x < 0 else 1.0 if x > 1 else x


def share_of(goal: dict, value) -> float:
    """How far from its start to its target a value is, held from 0 to 1."""
    start, target = goal["start"]["value"], goal["target"]
    return clamp((value - start) / (target - start))


def plan_of(goal: dict, today: dt.date) -> float:
    """Where a straight path from its start to its target has it today, held from 0 to 1."""
    on, by = common.day(goal["start"]["on"]), common.day(goal["by"])
    return clamp((today - on).days / (by - on).days)


def window_days(goal: dict) -> float:
    """How long a goal's first window is, in days: one of its rate's day, week or calendar month, else a week, and
    never more than half the days from its start to its date."""
    on, by = common.day(goal["start"]["on"]), common.day(goal["by"])
    per = (goal.get("rate") or {}).get("per")
    days = 1 if per == "day" else (common.next_month(on) - on).days if per == "month" else WEEK
    return min(days, (by - on).days / 2)


def in_first_window(goal: dict, today: dt.date) -> bool:
    """A goal too young for its pace to mean anything yet, or one that starts after today."""
    return (today - common.day(goal["start"]["on"])).days < window_days(goal)


def counted_to(entry, today: dt.date) -> dt.date:
    """The last day a goal's app read, its entry's `to`, never after today; else today. An export is a snapshot, so a
    goal's first window and plan mark run to it."""
    to = common.day(entry.get("to")) if isinstance(entry, dict) else None
    return min(to, today) if to is not None else today


def month_end(i: int) -> dt.date:
    """The last day of month number i, counted as year * 12 + month - 1."""
    y, m = divmod(i, 12)
    return common.next_month(dt.date(y, m + 1, 1)) - dt.timedelta(days=1)


def value_on(points: list, d: dt.date, told: bool = False) -> float:
    """Where a count stood at the end of a day, from its points [(day, value)] in order: its last point on or before
    that day, as a page's points log each day it counted; for numbers told by hand, which come far apart, on a straight
    line between the two around that day. Level after the last."""
    got = points[0][1]
    for (d0, v0), (d1, v1) in zip(points, points[1:] + [(None, None)]):
        if d0 <= d:
            got = v0 if not told or d1 is None or d1 <= d else v0 + (v1 - v0) * (d - d0).days / (d1 - d0).days
    return got


def rate_reading(goal: dict, entry, last: dt.date, told: bool = False):
    """A goal said as a rate: where it stands, its state and its count from one
    window, the last four weeks its page has fully read, Monday to Sunday, against what they needed; for a rate a month,
    its last three whole months. `last` is the last whole day read. {"state", "caption"}: "behind" with fewer than
    needed and "on" with as many or more, "8 of 12, last 4 weeks" ("last week" with one); "started", before a whole
    week or month is read. A week off in the window counts in neither, and is said with its reason: "8 of 9, last 4
    weeks, one week off: sick"; with every week off, "last 2 weeks off: travel". Numbers told by hand, read on a
    straight line, keep what was told: only the need drops. None for a goal not said as a rate, or with no count. `told`: its numbers are told by hand, read on a straight line between them, as an entry with no
    points is. The kit's rate_reading says the same."""
    rate, start = goal.get("rate") or {}, goal.get("start") or {}
    n, per, on = rate.get("n"), rate.get("per"), common.day(start.get("on") or "")
    value = entry.get("value") if isinstance(entry, dict) else None
    if not (common.number(n) and per in ("day", "week", "month") and on and common.number(start.get("value"))
            and common.number(value)):
        return None
    if per == "month":
        last_i = last.year * 12 + last.month - 1 - (0 if last == month_end(last.year * 12 + last.month - 1) else 1)
        first_i = on.year * 12 + on.month - 1 + (0 if on.day == 1 else 1)
        k = min(RATE_MONTHS, max(0, last_i - first_i + 1))
        end, begin = month_end(last_i), month_end(last_i - k)
        span, needed, gone = "last month" if k == 1 else f"last {k} months", n * k, []
    else:
        end = last - dt.timedelta(days=(last.weekday() + 1) % 7)  # the last Sunday read to its end
        first = on + dt.timedelta(days=(7 - on.weekday()) % 7)  # the first Monday from its start
        k = min(RATE_WEEKS, max(0, ((end - first).days + 1) // WEEK))
        begin = end - dt.timedelta(days=WEEK * k)  # the Sunday before the span
        off = weeks_off(goal)
        gone = [m for m in (begin + dt.timedelta(days=1 + WEEK * i) for i in range(k)) if m in off]
        span = "last week" if k == 1 else f"last {k} weeks"
        needed = n * (k - len(gone)) * (WEEK if per == "day" else 1)
    if k < 1:
        return {"state": "started", "caption": ""}
    why = ", ".join(dict.fromkeys(off[m] for m in gone)) if gone else ""
    if gone and len(gone) == k:
        return {"state": "on", "caption": f"{span} off: {why}"}
    points = [(on, start["value"])] + sorted((common.day(p[0]), p[1]) for p in entry.get("points") or []
                                             if isinstance(p, (list, tuple)) and len(p) == 2 and isinstance(p[0], str)
                                             and common.day(p[0]) and common.day(p[0]) >= on and common.number(p[1]))
    told = told or len(points) == 1  # with no points, nothing says when its count came: a straight line from its start
    if points[-1][0] < last:  # its count as of the last day read, when its points stop short of it
        points.append((last, value))
    done = max(0, value_on(points, end, told) - value_on(points, begin, told)
               - (0 if told else sum(value_on(points, m + dt.timedelta(days=WEEK - 1)) - value_on(points, m - dt.timedelta(days=1))
                                     for m in gone)))  # a straight line between told numbers would spread them into it
    unit = goal.get("unit")
    done = (round(done) if common.is_sign(unit) or all(float(x).is_integer() for x in (n, start["value"], value))
            else round(done, 1))
    said = ((common.with_unit(done, unit), common.with_unit(needed, unit)) if common.is_sign(unit)
            else (common.figure(done), common.figure(needed)))
    rest = f", {OFF_COUNT[len(gone)]} off: {why}" if gone else ""
    return {"state": "behind" if done < needed else "on", "caption": f"{said[0]} of {said[1]}, {span}{rest}"}


def late_words(days):
    """How late a goal at its pace lands, in plain words: "a day late", "a few days late", "about a week late", "about 3
    weeks late", "about a month late", "about 2 months late"."""
    if days <= 1:
        return "a day late"
    if days <= 5:
        return "a few days late"
    if days <= 10:
        return "about a week late"
    if days <= 24:
        return "about %d weeks late" % round(days / 7)
    if days <= 45:
        return "about a month late"
    return "about %d months late" % round(days / 30.44)


def _lower(text):
    """A caption after the dot, in the line's own flow: its last full stop gone, and its first word small when it starts
    a phrase ("due Mar 31", "reached Mar 23", "as of Jun 13"), never a date's month ("Jan 4")."""
    text = (text or "").strip().rstrip(".")
    return text[:1].lower() + text[1:] if text.split(" ", 1)[0] in ("Due", "Reached", "As", "Its") else text


def goal_said(state, word, caption, figure, lands, reaches, by, unit, today, rated=False):
    """A goal's whole status line: the number first, then the plain pace, with no Behind, On pace or Ahead. "6.5 of 10 km ·
    about a month late", "$11,500 of $20,000 · on track for Jun 13", "10 of 12, last 4 weeks" for a goal said as a rate,
    "Just started · due Mar 31". A goal past its date, one that can't be told, done or set aside keeps its word."""
    if state == "new":
        return caption
    if state in ("behind", "on", "ahead"):
        if rated:
            return caption
        if lands and by:
            pace = late_words((lands - by).days) if lands > by else "on track for %s" % common.day_words(lands, today)
        elif common.number(reaches) and by:
            pace = "on track for %s by %s" % (common.with_unit(common.dollars(reaches), unit) if unit and not any(c.isalnum() for c in unit)
                                               else "%s %s" % (common.figure(reaches), unit) if unit else common.figure(reaches), common.day_words(by, today))
        else:
            return figure or word
        return "%s \u00b7 %s" % (figure, pace) if figure else pace[:1].upper() + pace[1:]
    if state == "missed" and figure:
        return "%s \u00b7 %s" % (figure, _lower(caption))
    return "%s \u00b7 %s" % (word, _lower(caption)) if caption else word


def who_measures(goal: dict, app) -> str:
    """Who counts a goal that isn't counted yet, in one line: the first row that holds. Every word a person reads about
    a goal says count, and Hydra-OS's pages are pages."""
    if app is None:
        return "No page counts this yet."
    name = app["title"]
    if not app.get("installed"):
        return f"Add {name} to count this."
    if not goalsfile.read(goal):
        return f"{name} counts it once it has {common.and_words(missing(goal))}."  # only what it still needs
    if not (app.get("source") or app.get("has_source")) and app.get("needs"):
        what = app["needs"]
        return (f"{name} counts it once {what} {'are' if what.endswith('s') else 'is'} "
                f"{'in' if app.get('uploads_only') else 'connected'}.")
    if app.get("ran") and not app.get("measures"):
        return f"{name} doesn't count goals yet."
    return f"{name} starts counting it tonight."


def how_read(goal: dict, today: dt.date) -> str:
    """How a goal that isn't counted yet is read: "Counted as 17 swims by Aug 1, at 2 a week", else "Not counted yet",
    which the row and the detail's lead say alike; the detail adds the one sentence of what it still needs."""
    line = goalsfile.target_line(goal, today)
    if line:
        return f"Counted as {line}"
    return "Not counted yet"


def missing(goal: dict) -> list:
    """What a goal still needs before it's read, in a page's words, so a page asks only for that: ["a target",
    "a date"], one of them, or []."""
    return [w for w, gone in (("a target", goal.get("target") is None or goal.get("start") is None),
                              ("a date", goal.get("by") is None)) if gone]


def checks_in(by, today: dt.date) -> str:
    """A goal no page counts, before it's counted, as every page says it: the person's own date, then that Claude
    checks in on it ("By June 30. Claude checks in on this with you."); "Its date has passed." once that date is
    behind it; the check-in line alone with no date."""
    if by is None:
        return common.CHECKS_IN
    return f"{common.PASSED if by < today else common.by_words(by, today) + '.'} {common.CHECKS_IN}"


def no_page(app) -> bool:
    """No page counts the goal: it's kept by hand, by Goals itself, or by none."""
    return app is None or app.get("id") == common.ID


def read_goal(goal: dict, entry, app, today: dt.date, stale: bool = False) -> dict:
    """One goal's reading. entry: its entry in the measuring app's say.json `goals`, or None. app: None when no
    app measures it, else {"id", "title", "installed", "needs", "source", "ran", "measures"}. stale: that say.json is
    past its stale_after."""
    is_read = goalsfile.read(goal)
    value = entry.get("value") if isinstance(entry, dict) else None
    has_value = is_read and common.number(value)
    upto = counted_to(entry, today)  # its first window and plan mark run to the last day its app read
    to = common.day(entry.get("to")) if isinstance(entry, dict) else None  # the last day the entry's app read
    # a goal said as a rate is read by its own weeks, to the last whole day read: its entry's `to`, else yesterday
    rated = rate_reading(goal, entry, upto if to is not None else today - dt.timedelta(days=1),
                         told=bool(app) and app.get("id") == common.ID) if is_read and entry else None
    step, do = "", None  # the state's own next step, said after its words, and its page action
    drop = {"words": "", "link": f"{app['id']}#drop"} if app and app.get("uploads_only") else None
    share = share_of(goal, value) if has_value else None
    plan = plan_of(goal, upto) if has_value else None
    by = common.day(goal.get("by")) if goal.get("by") else None
    lands = common.day(entry.get("lands")) if isinstance(entry, dict) else None
    reaches = entry.get("reaches") if isinstance(entry, dict) and common.number(entry.get("reaches")) else None
    as_of = common.parse_time(entry.get("as_of")) if isinstance(entry, dict) else None
    ended = common.day(goal.get("ended")) if goal.get("ended") else None
    pace = entry.get("pace") if isinstance(entry, dict) else None
    status = goal.get("status")

    done_on = None
    if status == "aside":
        state, caption = "aside", common.day_words(ended, today) if ended else ""
    elif status == "done" or share == 1:
        done_on = ended or lands
        state, caption = "done", f"Reached {common.day_words(done_on, today)}" if done_on else ""
        step = "Tell Claude what's next."
    elif not is_read or app is None or not app.get("installed") or entry is None:
        state, caption = "new", f"{how_read(goal, today)}. {who_measures(goal, app)}"
        needs = (app or {}).get("needs") or ""
        if no_page(app):  # no page counts it: the day's check-in asks about it, with the person's own date once set
            caption = checks_in(by, today)
            if by is not None and today <= by:  # nothing counted yet, its date ahead: it just started, due its own day
                state, caption = "started", f"Due {common.day_words(by, today)}"
        elif (is_read and app.get("installed") and drop and needs
              and not (app.get("source") or app.get("has_source"))):  # no data in yet
            caption, step = "Not counted yet.", f"{app['title']} needs {needs}."
            do = dict(drop, words=app.get("needs_line") or f"Add {needs}")
    elif by is not None and today > by:
        state, caption = "missed", "Its date has passed."  # its two buttons, Set a new date and Set aside, are on the goal
    elif stale or pace not in ("behind", "on", "ahead"):
        state = "unknown"
        caption = f"As of {common.day_words(as_of.date(), today)}" if as_of else ""
    elif (rated["state"] == "started") if rated else in_first_window(goal, upto):  # too soon for a pace: the app's lands or reaches is kept, and never shown
        state, caption = "started", f"Due {common.day_words(by, today)}" if by else ""  # the person's own date, not our cadence
    elif rated:  # its count against what was needed, and its state from the same weeks
        state, caption = rated["state"], rated["caption"]
    else:
        state = pace
        if lands is not None:
            caption = f"On track for {common.day_words(lands, today)}, due {common.day_words(by, today)}"
        elif reaches is not None:
            percent = round(share_of(goal, reaches) * 100)  # a half to the even whole, as the kit's reading has it
            caption = f"Reaches {percent}% by {common.day_words(by, today)}"
        else:
            caption = ""
    if to is not None and (today - to).days > 1 and state in ("behind", "on", "ahead", "unknown", "started"):
        do = dict(drop, words="Add a newer file") if drop else None  # an export that ends before yesterday: how fresh, the foot says
    shown = state not in ("aside", "done", "new")
    if not (shown or state == "done"):
        share = plan = None  # a goal set aside or not measured yet has no small plot
    word = WORDS[state]
    if state == "started" and common.day((goal.get("start") or {}).get("on") or "") and common.day(goal["start"]["on"]) > today:
        word = "Not started yet"

    figure = ""
    if has_value:
        unit = goal.get("unit")
        figure = (f"{common.with_unit(common.dollars(value), unit)} of {common.with_unit(common.dollars(goal['target']), unit)}"
                  if common.is_sign(unit)  # money to the dollar
                  else f"{common.figure(value)} of {common.with_unit(goal['target'], unit)}")
    in_hand = status == "active" and state != "done"
    if state == "done" and status != "aside":
        in_hand = done_on is None or 0 <= (today - done_on).days <= DONE_DAYS
    measured = isinstance(entry, dict)  # what its app wrote is passed on as given, whatever the goal's state
    said = goal_said(state, word, caption, figure, lands, reaches, by,
                     (goal.get("unit") or "").strip(), today, rated=bool(rated) and state in ("behind", "on"))
    return {
        "id": goal["id"], "text": goal["text"], "why": goal.get("why", ""),
        "app": app["id"] if app else None, "app_title": app["title"] if app else "",
        "accent": app.get("accent") if app else None, "installed": bool(app and app.get("installed")),
        "state": state, "word": word, "caption": caption, "said": said,
        "share": share, "plan": plan, "figure": figure,
        "measured": "" if state != "new" else how_read(goal, today) if is_read or not no_page(app) else
                    common.CHECKS_IN.rstrip("."),
        "who": "" if state != "new" else common.CHECKS_IN if no_page(app) else who_measures(goal, app),
        "in_hand": in_hand, "line": goalsfile.target_line(goal, today), "missing": missing(goal), "move": None,
        "step": step, "do": do, "counted_to": to.isoformat() if to else None,
        "unit": goal.get("unit", ""), "start": goal.get("start"), "target": goal.get("target"), "by": goal.get("by"),
        "rate": goal.get("rate"), "status": status,
        "value": value if common.number(value) else None,
        "lands": entry.get("lands") if measured else None, "reaches": reaches if measured else None,
        "points": list(entry.get("points") or []) if measured else [],
        "changes": list(entry.get("changes") or []) if measured else [],
        "counting": entry.get("counting", "") if measured else "",
        "why_pace": entry.get("why", "") if measured else "",
        "as_of": entry.get("as_of", "") if measured else "",
    }


def tally(readings: list) -> str:
    """"2 of 4 on pace, 2 new": the goals in hand that have a pace to tell, and of those the ones on it; then the
    ones not measured yet or just started. "" when there's none to count."""
    hand = [r for r in readings if r["in_hand"]]
    counted = [r for r in hand if r["state"] in COUNTED]
    if not counted:
        return ""
    on = sum(1 for r in counted if r["state"] in ("on", "ahead"))
    new = sum(1 for r in hand if r["state"] in NEW)
    return f"{on} of {len(counted)} on pace" + (f", {new} new" if new else "")


# ---- from the files -------------------------------------------------------------------------------------------

def apps_of(root) -> dict:
    """Each installed app the registry lists, by id: its title, its record, what it needs and whether a source is
    recorded for it. {} when there's no registry yet."""
    root = pathlib.Path(root)
    reg = common.load_json(root / "hydra" / "registry.json", None)
    sources = common.load_json(common.yours(root) / "sources.json", None)
    recorded = set()
    if isinstance(sources, dict):
        rows = sources.get("sources")
        if isinstance(rows, list):
            recorded = {r.get("app") for r in rows if isinstance(r, dict)}
        else:  # the connect kit's older shape, keyed by app
            recorded = {k for k, v in sources.items() if isinstance(v, list) and v}
    out = {}
    for a in (reg.get("apps") if isinstance(reg, dict) else None) or []:
        if not (isinstance(a, dict) and isinstance(a.get("id"), str)):
            continue
        home = a.get("home") if isinstance(a.get("home"), dict) else {}
        needs = home.get("needs")
        if isinstance(needs, str):
            needs = " ".join(needs.split()[1:])  # "your health export" from "Add your health export"
        else:
            needs = ""
        record = a.get("record")
        out[a["id"]] = {
            "id": a["id"], "title": a.get("title") if isinstance(a.get("title"), str) else a["id"].capitalize(),
            "installed": True, "needs": needs, "accent": a.get("accent"),
            "needs_line": " ".join(home["needs"].split()) if isinstance(home.get("needs"), str) else "",
            "source": bool(a.get("source")) or a["id"] in recorded, "uploads_only": uploads_only(a),
            "record": pathlib.Path(record) if isinstance(record, str) and record else root / a["id"],
        }
    return out


def uploads_only(entry: dict) -> bool:
    """Every source the app's column.json declares is an upload, as Wellbeing's Apple Health export is, so a
    goal it measures waits for a file to be in, not for something to be connected. The column.json is the one in the
    registry entry's root, and one that can't be read is another way in."""
    root = entry.get("root")
    column = common.load_json(pathlib.Path(root) / "column.json", None) if isinstance(root, str) and root else None
    sources = column.get("sources") if isinstance(column, dict) else None
    return isinstance(sources, list) and bool(sources) and all(
        isinstance(s, dict) and s.get("kind") == "upload" for s in sources)


def app_of(apps: dict, app_id: str, names=None) -> dict:
    """What a reading needs to know of an app, installed or not: one not installed is named by its catalog card or
    the kit's own names, else by its id, as the kit names it."""
    if app_id in apps:
        return dict(apps[app_id])
    title = (names or {}).get(app_id) or app_id[:1].upper() + app_id[1:]
    return {"id": app_id, "title": title, "installed": False,
            "needs": "", "source": False, "uploads_only": False, "record": None, "accent": None}


def read_goals(root, now=None, app=None) -> dict:
    """Every goal's reading, in the file's order, and the tally. app: only the goals that app measures, for the band
    on its own page. Raises goalsfile.Broken when the file isn't goals/v1."""
    now = now or common.now()
    today = now.date()
    doc, _ = goalsfile.load(root)
    apps = apps_of(root)
    settings = common.load_json(common.yours(root) / "settings.json", None)
    suggests = not (isinstance(settings, dict) and settings.get("suggestions") is False)
    said = {}  # each measuring app's say.json, read once

    def say_of(info):
        if info["id"] not in said:
            doc_ = common.load_json(info["record"] / "say.json", None) if info.get("record") else None
            said[info["id"]] = doc_ if isinstance(doc_, dict) else None
        return said[info["id"]]

    readings, names = [], None
    for goal in doc["goals"]:
        measured_by = goal.get("measured_by")
        if app is not None and (measured_by or {}).get("app") != app:
            continue
        info = entry = say = None
        stale = False
        if measured_by:
            if measured_by["app"] not in apps and names is None:
                names = pages.names(root)  # read once, and only for a page that isn't installed
            info = app_of(apps, measured_by["app"], names)
            say = say_of(info) if info["installed"] else None
            info["ran"] = say is not None
            info["measures"] = say is not None and isinstance(say.get("goals"), list)
            if info["measures"]:
                entry = next((e for e in say["goals"] if isinstance(e, dict) and e.get("id") == goal["id"]), None)
            after = common.parse_time(say.get("stale_after")) if say else None
            stale = after is not None and now > after
        r = read_goal(goal, entry, info, today, stale)
        if say and entry is not None and suggests and not stale and r["state"] not in ("aside", "done", "on", "ahead"):
            for s in say.get("suggestions") or []:
                if isinstance(s, dict) and s.get("goal") == goal["id"] and isinstance(s.get("text"), str):
                    r["move"] = {"text": s["text"], "why": s.get("why", "") if isinstance(s.get("why"), str) else ""}
                    break
        readings.append(r)
    return {"goals": readings, "tally": tally(readings)}
