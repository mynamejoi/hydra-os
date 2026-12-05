"""Hydra-OS's kit, the Python side: the one set of parts every page is drawn with.

An app's scripts/page.py works its own datasets out, then hands them here. The kit draws the page from the app's
stock layout, writes page/index.html and page/summary.json, and holds the one reading of a goal that Goals, Home
and every app's band share. Each part's docstring below says what its dataset looks like.

Python 3.9, standard library only. It makes no model call and no request, and reads only the files it's handed.
"""
import calendar as _calendar
import datetime as _dt
import html as _html
import json
import math
import os
import re
import tempfile

KIT = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(KIT, "icons.json"), encoding="utf-8") as _f:
    ICONS = json.load(_f)

# Each app's symbol, in the rail's order. Its colour is the stylesheet's own pair, by the app's id.
APPS = {"goals": "target", "health": "heart", "finance": "wallet", "network": "users", "inbox": "mail", "building": "hammer",
        "content": "video", "research": "scope", "learning": "scope", "dreams": "notes"}
# A page whose id isn't its colour pair's name wears that pair: Research keeps the id learning, in research's colours.
PAIR = {"learning": "research"}
PRIVACY = ("Your records stay as files on your Mac, and there's no server of ours. "
           "Claude reads what each page uses, under your own account.")
POLICY = ("default-src 'none'; style-src 'self' 'unsafe-inline'; script-src 'self'; img-src 'self'; media-src 'self'; "
          "font-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'")
TYPES = ("header", "goals", "today", "suggestions", "chart", "note", "list", "table", "questions", "connections", "breakdown", "rows",
         "long")
ROWS_MOST = 20  # a list or a table draws at most this many rows; its caption says how many more
WORDS_LONGEST = 500  # a words field's characters at most: its own declared max, up to this (a journal note's)
ID = re.compile(r"[A-Za-z0-9._:][A-Za-z0-9._:-]{0,63}")  # an action's id field
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
FIXED = ("header", "goals", "questions", "connections")  # never moved, hidden or retitled
NEEDED = ("header",)  # the one a page must have; the other fixed blocks are optional, one at most
PAGE_ONLY = ("breakdown", "rows", "long")  # a page's own focal card, list and long view: never one a person adds
WIDTHS = {"full": 1, "half": 2, "third": 3}
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
PACE_WORDS = {"behind": "Behind", "on": "On pace", "ahead": "Ahead"}
SUMMARY_MAX = 24 * 1024
# The first-goal examples: the same three wherever a new person is asked for a first goal, on a page or in the chat,
# each with one line on what Hydra-OS does with it, true with no page added and with the morning review on or not:
# Goals keeps it and shows how it's going as they tell Claude, and Research looks into it each Monday.
FIRST_GOALS = (
    ("Run a 10K by spring", "Tell Claude each run, and Goals plots how far you've come. Research looks into training plans."),
    ("Save $3,000 for a trip by August", "Tell Claude what you've put aside, and Goals shows whether you're on pace."),
    ("Post a video every week", "Tell Claude when each one's out, and Goals counts the weeks you kept to it."),
)
GOAL_EXAMPLES = tuple(t for t, _ in FIRST_GOALS)
# The chat, by one name everywhere a page sends the person to it: Home and every page sit beside it.
CHAT = "the chat beside this page"
EXAMPLE_TAG = "Example, made up"  # said so it can't be taken for theirs: a block drawn from its page's sample dataset before the person's own data is there
# The name of an app that isn't installed, as the Goals app's list has it: Wellbeing for health, and the id with a
# capital for the others.
LISTED = {"health": "Wellbeing"}
NO_PLOT = "A goal's plot draws once it has a target, a date and its first counted day."


class KitError(ValueError):
    """A layout or a dataset the kit can't draw. Its message says which block, in plain words."""


# ---------------------------------------------------------------------------------------------------------------
# Small things every part uses

def esc(text):
    """Text made safe to put in a page, in an element or in an attribute."""
    return _html.escape("" if text is None else str(text), quote=False).replace('"', "&quot;")


def icon(name, cls="ic"):
    """One Tabler outline symbol, drawn at the size of the text it sits with."""
    paths = ICONS.get(name) or ICONS["apps"]
    return '<svg%s viewBox="0 0 24 24" aria-hidden="true">%s</svg>' % (' class="%s"' % cls if cls else "", "".join('<path d="%s"/>' % p for p in paths))


def app_icon(app_id, registry_icon=None):
    """The symbol's name for an app: the kit's own (APPS), else the registry's when the kit has it."""
    return APPS.get(app_id) or (registry_icon if registry_icon in ICONS else "apps")


def tint(app_id, accent=None):
    """(class, style) that set --c to an app's colour: its approved pair, else its accent number as a hue."""
    if app_id in APPS:
        return "", "--c:var(--%s)" % PAIR.get(app_id, app_id)
    try:
        return "hx", "--hx:%d" % (int(accent) % 360)
    except (TypeError, ValueError):
        return "", "--c:var(--ink)"


def _attrs(cls="", style="", **more):
    out = ""
    if cls:
        out += ' class="%s"' % esc(cls)
    if style:
        out += ' style="%s"' % esc(style)
    for key, value in more.items():
        if value is None or value is False:
            continue
        name = key.rstrip("_").replace("_", "-")
        out += " %s" % name if value is True else ' %s="%s"' % (name, esc(value))
    return out


def day(text):
    """A YYYY-MM-DD day, or None when it isn't one."""
    try:
        return _dt.date.fromisoformat(str(text)[:10]) if text else None
    except ValueError:
        return None


def moment(text):
    """An ISO 8601 moment with its offset, or None."""
    try:
        got = _dt.datetime.fromisoformat(str(text)) if text else None
    except ValueError:
        return None
    return got if got is not None and got.tzinfo is not None else None


def short_day(d):
    """Jun 3"""
    return "%s %d" % (MONTHS[d.month - 1], d.day)


def a_year_from(d, today):
    """Whether d is a year or more from today, either way."""
    try:
        on, back = today.replace(year=today.year + 1), today.replace(year=today.year - 1)
    except ValueError:  # February 29
        on, back = today.replace(year=today.year + 1, day=28), today.replace(year=today.year - 1, day=28)
    return d >= on or d <= back


def day_words(d, today):
    """One date form on every page: "Mar 31", the day always kept, with its year only when it's a year or more from
    today: "Mar 31, 2028". A goal due in four months reads "due Mar 31" in December (Goals' common.day_words)."""
    return short_day(d) + (", %d" % d.year if a_year_from(d, today) else "")


def weekday_day(d):
    """Mon Sep 21"""
    return "%s %s" % (WEEKDAYS[d.weekday()], short_day(d))


FULL_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
               "November", "December")


def by_words(d, today):
    """A goal's own date, as a goal in its first window says it on every page: "By Mar 1", in the one date form. The
    person's date, not the day its first pace shows (Goals' common.by_words). The chat says it in full words."""
    return "By %s" % day_words(d, today)


PASSED = "Its date has passed."  # as a goal past its date says it everywhere


def and_words(words):
    """["a target", "a date"] as "a target and a date", three as "a, b and c", one as itself (Goals'
    common.and_words)."""
    words = list(words)
    if len(words) < 2:
        return "".join(words)
    return ", ".join(words[:-1]) + " and " + words[-1]


def missing(goal):
    """What a goal still needs before it's read, in a page's words, so a page asks only for that: ["a target",
    "a date"], one of them, or [] (Goals' reading.missing)."""
    return [w for w, gone in (("a target", goal.get("target") is None or goal.get("start") is None),
                              ("a date", goal.get("by") is None)) if gone]


def checks_in(by, today):
    """A goal no page counts, before it's counted: the person's own date, then that Claude checks in on it ("By
    June 30. Claude checks in on this with you."); "Its date has passed." once that date is behind it; the line
    alone with no date (Goals' reading.checks_in)."""
    if by is None:
        return CHECKS_IN
    return "%s %s" % (PASSED if by < today else by_words(by, today) + ".", CHECKS_IN)


def clock(t):
    """7:40 am"""
    return "%d:%02d %s" % (t.hour % 12 or 12, t.minute, "am" if t.hour < 12 else "pm")


def num(x):
    """A figure in words: thousands grouped, and a whole number with no decimals."""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return ""
    if float(x).is_integer():
        return "{:,}".format(int(x))
    return "{:,.2f}".format(x).rstrip("0").rstrip(".")


def singular(unit):
    """A unit's first word for exactly one: "swims" is "swim", "stories" "story",
    "classes" "class", "people" "person", and "km" stays "km"."""
    first, sep, rest = unit.partition(" ")
    low = first.lower()
    if low == "people":
        one = first[:2] + "rson"
    elif low in ("children", "men", "women"):
        one = {"children": "child", "men": "man", "women": "woman"}[low]
    elif low.endswith("ies") and len(low) > 3:
        one = first[:-3] + ("Y" if first[-3:].isupper() else "y")
    elif low.endswith(("sses", "shes", "ches", "xes")):
        one = first[:-2]
    elif low.endswith("s") and not low.endswith("ss") and len(low) > 1:
        one = first[:-1]
    else:
        one = first
    return one + sep + rest


def amount(x, unit):
    """A figure with its unit: a word after it ("17 swims", "1 swim"), or a sign before it ("$11,500")."""
    unit = (unit or "").strip()
    if not unit:
        return num(x)
    if any(ch.isalnum() for ch in unit):
        return "%s %s" % (num(x), singular(unit) if x == 1 else unit)
    return "%s%s%s" % ("-" if x < 0 else "", unit, num(abs(x)))


def dollars(x):
    """A sum of money as a goal's status says it: to the dollar, half up ("$11,971", never "$11,970.52"). A page keeps
    its cents; the reading rounds them."""
    return int(x + 0.5) if x >= 0 else -int(-x + 0.5)


def _clamp(x):
    return max(0.0, min(1.0, x))


def _pc(x):
    return int(round(x * 100))


def read_json(path, default=None):
    """A JSON file's value, or `default` when it's missing or can't be read. A missing file is never an error."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_whole(path, text, mode=0o600):
    """Write a file whole or not at all: a temporary file in the same folder, then a rename."""
    folder = os.path.dirname(path)
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".kit-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


# ---------------------------------------------------------------------------------------------------------------
# Reading a goal: the one way every page reads goals.json beside a measuring app's say.json

def _is_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and x == x and abs(x) != float("inf")


def _next_month(d):
    """The same day of the next month, or that month's last day when it's shorter."""
    y, m = (d.year + 1, 1) if d.month == 12 else (d.year, d.month + 1)
    return _dt.date(y, m, min(d.day, _calendar.monthrange(y, m)[1]))


def first_window(goal, on, by):
    """How long a pace needs before it means anything: one of the rate's day, week or month,
    else 7 days, and never more than half the days from its start to its due day."""
    rate = goal.get("rate") or {}
    per = rate.get("per") if _is_number(rate.get("n")) else None
    days = 1 if per == "day" else (_next_month(on) - on).days if per == "month" else 7
    return min(days, (by - on).days / 2)


RATE_WEEKS, RATE_MONTHS = 4, 3  # a goal said as a rate is read by its last four whole weeks, or three whole months
OFF_COUNT = {1: "one week", 2: "two weeks", 3: "three weeks", 4: "four weeks"}
_ISO_DAY = re.compile(r"\d{4}-\d\d-\d\d")


def weeks_off(goal):
    """A goal's weeks off, {its Monday: their reason}: weeks they told Claude they missed for a reason (sick, travel,
    rest), each left out of what a goal said as a rate a week or a day did and needed, as Goals' own
    weeks_off reads them."""
    out, off = {}, goal.get("off")
    for w in off if isinstance(off, list) else []:
        week = w.get("week") if isinstance(w, dict) else None  # a day as YYYY-MM-DD, its Monday, and nothing else
        d = day(week) if isinstance(week, str) and _ISO_DAY.fullmatch(week) else None
        why = " ".join(str(w.get("why") or "").split()) if isinstance(w, dict) else ""
        if d is not None and d.weekday() == 0 and why:
            out[d] = why
    return out


def _month_end(i):
    """The last day of month number i, counted as year * 12 + month - 1."""
    y, m = divmod(i, 12)
    return _dt.date(y, m + 1, _calendar.monthrange(y, m + 1)[1])


def _value_on(points, d, told=False):
    """Where a count stood at the end of a day, from its points [(day, value)] in order: its last point on or before
    that day, as a page's points log each day it counted; for numbers told by hand, which come far apart, on a straight
    line between the two around that day. Level after the last."""
    got = points[0][1]
    for (d0, v0), (d1, v1) in zip(points, points[1:] + [(None, None)]):
        if d0 <= d:
            got = v0 if not told or d1 is None or d1 <= d else v0 + (v1 - v0) * (d - d0).days / (d1 - d0).days
    return got


def rate_reading(goal, entry, last, told=False):
    """A goal said as a rate, as Goals reads it: where it stands, its state and its count from one window, the last four
    weeks its page has fully read, Monday to Sunday, against what they needed; for a rate a month, its last three whole
    months. `last` is the last whole day read. {"state", "caption"}: "behind" with fewer than needed and "on" with as
    many or more, "8 of 12, last 4 weeks" ("last week" with one); "started", with its date, before a whole week or
    month is read. A week off in the window counts in neither, and is said with its reason: "8 of 9, last 4 weeks, one
    week off: sick"; with every week off, "last 2 weeks off: travel". Numbers told by hand, read on a straight line,
    keep what was told: only the need drops. None for a goal not said as a rate, or with no count. `told`: its numbers are told by hand, read on a straight line between them, as an entry with no points is."""
    rate, start = goal.get("rate") or {}, goal.get("start") or {}
    n, per, on = rate.get("n"), rate.get("per"), day(start.get("on"))
    value = entry.get("value") if isinstance(entry, dict) else None
    if not (_is_number(n) and per in ("day", "week", "month") and on and _is_number(start.get("value")) and _is_number(value)):
        return None
    if per == "month":
        last_i = last.year * 12 + last.month - 1 - (0 if last == _month_end(last.year * 12 + last.month - 1) else 1)
        first_i = on.year * 12 + on.month - 1 + (0 if on.day == 1 else 1)
        k = min(RATE_MONTHS, max(0, last_i - first_i + 1))
        end, begin = _month_end(last_i), _month_end(last_i - k)
        span, needed, gone = "last month" if k == 1 else "last %d months" % k, n * k, []
    else:
        end = last - _dt.timedelta(days=(last.weekday() + 1) % 7)  # the last Sunday read to its end
        first = on + _dt.timedelta(days=(7 - on.weekday()) % 7)  # the first Monday from its start
        k = min(RATE_WEEKS, max(0, ((end - first).days + 1) // 7))
        begin = end - _dt.timedelta(days=7 * k)  # the Sunday before the span
        off = weeks_off(goal)
        gone = [m for m in (begin + _dt.timedelta(days=1 + 7 * i) for i in range(k)) if m in off]
        span = "last week" if k == 1 else "last %d weeks" % k
        needed = n * (k - len(gone)) * (7 if per == "day" else 1)
    if k < 1:
        return {"state": "started", "caption": ""}
    why = ", ".join(dict.fromkeys(off[m] for m in gone)) if gone else ""
    if gone and len(gone) == k:
        return {"state": "on", "caption": "%s off: %s" % (span, why)}
    points = [(on, start["value"])] + sorted((day(p[0]), p[1]) for p in entry.get("points") or []
                                             if isinstance(p, (list, tuple)) and len(p) == 2 and isinstance(p[0], str)
                                             and day(p[0]) and day(p[0]) >= on and _is_number(p[1]))
    told = told or len(points) == 1  # with no points, nothing says when its count came: a straight line from its start
    if points[-1][0] < last:  # its count as of the last day read, when its points stop short of it
        points.append((last, value))
    done = max(0, _value_on(points, end, told) - _value_on(points, begin, told)
               - (0 if told else sum(_value_on(points, m + _dt.timedelta(days=6)) - _value_on(points, m - _dt.timedelta(days=1))
                                     for m in gone)))  # a straight line between told numbers would spread them into it
    unit = (goal.get("unit") or "").strip()
    sign = bool(unit) and not any(ch.isalnum() for ch in unit)
    done = round(done) if sign or all(float(x).is_integer() for x in (n, start["value"], value)) else round(done, 1)
    said = (amount(done, unit), amount(needed, unit)) if sign else (num(done), num(needed))
    rest = ", %s off: %s" % (OFF_COUNT[len(gone)], why) if gone else ""
    return {"state": "behind" if done < needed else "on", "caption": "%s of %s, %s%s" % (said[0], said[1], span, rest),
            "window": _clamp(done / needed) if needed else None}  # how full its window is, as its words say it


def goal_line(goal, today):
    """The bare target line, "17 swims by Aug 1, at 2 a week", or "" for a goal that isn't read yet."""
    start, by = goal.get("start") or {}, day(goal.get("by"))
    if not (_is_number(goal.get("target")) and by and _is_number(start.get("value")) and day(start.get("on"))):
        return ""
    line = "%s by %s" % (amount(goal["target"], goal.get("unit")), day_words(by, today))
    rate = goal.get("rate") or {}
    if _is_number(rate.get("n")) and rate.get("per") in ("day", "week", "month"):
        line += ", at %s a %s" % (num(rate["n"]), rate["per"])
    return line


def _who(goal, read, app):
    """Who counts a goal that isn't counted yet, in one line: the first row that holds. Count, not measure, and a
    page, not an app, as Goals says them."""
    if not app:
        return "No page counts this yet."
    title = app["title"]
    if not app.get("installed"):
        return "Add %s to count this." % title
    if not read:  # only what it still needs
        return "%s counts it once it has %s." % (title, and_words(missing(goal)) or "a target and a date")
    needs = (app.get("needs") or "").strip()
    if needs and not app.get("has_source"):  # a file dropped on its page is "in"; anything else is "connected"
        thing = needs.split(" ", 1)[1] if " " in needs else needs
        return "%s counts it once %s %s %s." % (title, thing, "are" if thing.endswith("s") else "is", "in" if app.get("uploads_only") else "connected")
    if app.get("ran") and not app.get("measures"):
        return "%s doesn't count goals yet." % title
    return "%s starts counting it tonight." % title


def read_goal(goal, entry, app, today, stale=False, move=None, quiet=False):
    """One goal and its measuring app's say.json entry in, one reading out.

    goal   a goal from yours/goals.json.
    entry  that goal's entry in the measuring app's say.json `goals`, or None when there's none.
    app    None when no app measures it, else {"id", "title", "installed", "needs", "has_source", "ran", "measures",
           "accent", "uploads_only"}: `ran` says its say.json exists, `measures` that it holds a `goals` list, and
           `uploads_only` that every source its column.json declares is an upload, as Goals' reading has it.
    today  the day the page is built.
    stale  the app's say.json is past its stale_after.
    move   the app's first suggestion that names this goal, {"text", "why"}, or None.
    quiet  they said no to the morning review (review_off), so where a move would show and there's none, the reading's
           `review_off` says the line goes there.
    """
    start, target, by = goal.get("start") or {}, goal.get("target"), day(goal.get("by"))
    on = day(start.get("on"))
    read = bool(_is_number(target) and by and on and _is_number(start.get("value")) and target != start["value"] and by > on)
    line = goal_line(goal, today) if read else ""
    value = entry.get("value") if entry else None
    # The plan mark and the first window run to the day the measuring app's data runs to, its entry's `to`, never past
    # today, so a goal doesn't turn Behind on days no data has reached.
    upto = day(entry.get("to")) if entry else None
    at = upto if upto and upto < today else today
    share = plan = None
    if read and _is_number(value):
        share = _clamp((value - start["value"]) / (target - start["value"]))
        plan = _clamp((at - on).days / (by - on).days)
    # a goal said as a rate is read by its own weeks, to the last whole day read: its entry's `to`, else yesterday
    rated = rate_reading(goal, entry, min(upto, today) if upto else today - _dt.timedelta(days=1),
                         told=bool(app) and app.get("id") == "goals") if read and entry else None
    step, do = "", None  # the state's own next step, said after its words, and its page action
    drop = {"words": "", "link": "%s#drop" % app["id"]} if app and app.get("uploads_only") else None
    status, ended = goal.get("status"), day(goal.get("ended"))
    lands = day(entry.get("lands")) if entry else None
    reaches = entry.get("reaches") if entry else None
    pace = entry.get("pace") if entry else None
    measured = who = figure = ""
    if status == "aside":
        state, word, caption = "aside", "Set aside", day_words(ended, today) if ended else ""
    elif status == "done" or share == 1:
        at = ended or lands
        state, word, caption = "done", "Done", "Reached %s" % day_words(at, today) if at else ""
        step = "Tell Claude what's next."
    elif not read or not app or not app.get("installed") or entry is None:
        state, word = "new", ""
        if read:
            measured = "Counted as " + line
        else:  # its row says it, and its caption adds what it still needs
            measured = "Not counted yet"
        who = _who(goal, read, app)
        caption = "%s. %s" % (measured, who)
        needs = ((app or {}).get("needs") or "").strip()
        if not app or app.get("id") == "goals":  # no page counts it: the day's check-in asks about it
            caption, who = checks_in(by, today), CHECKS_IN  # with the person's own date once it's set
            if not read:
                measured = CHECKS_IN.rstrip(".")
            if by and today <= by:  # nothing counted yet, its date ahead: it just started, due its own day
                state, word = "started", "Not started yet" if on and on > today else "Just started"
                caption, measured, who = "Due %s" % day_words(by, today), "", ""
        elif read and app.get("installed") and drop and needs and not app.get("has_source"):  # no data in yet
            caption, step = "Not counted yet.", "%s needs %s." % (app["title"], needs.split(" ", 1)[1] if " " in needs else needs)
            do = dict(drop, words=needs)
    elif today > by:
        state, word, caption = "missed", "Missed", "Its date has passed."  # its two buttons, on the goal
    elif pace not in PACE_WORDS or stale:
        as_of = moment(entry.get("as_of"))
        state, word, caption = "unknown", "Can't tell yet", "As of " + short_day(as_of.date()) if as_of else ""
    elif (rated["state"] == "started") if rated else (at - on).days < first_window(goal, on, by):  # too soon for a pace
        state, word, caption = "started", "Not started yet" if on > today else "Just started", "Due %s" % day_words(by, today)  # their date
    elif rated:  # its count against what was needed, and its state from the same weeks
        state, word, caption = rated["state"], PACE_WORDS[rated["state"]], rated["caption"]
    else:
        state, word = pace, PACE_WORDS[pace]
        if lands:
            caption = "On track for %s, due %s" % (day_words(lands, today), day_words(by, today))
        elif _is_number(reaches):
            caption = "Reaches %d%% by %s" % (_pc(_clamp((reaches - start["value"]) / (target - start["value"]))), day_words(by, today))
        else:
            caption = ""
    # An export that ends before yesterday: its page action offers a newer file.
    if upto and (today - upto).days > 1 and state in ("behind", "on", "ahead", "unknown", "started"):
        do = dict(drop, words="Add a newer file") if drop else None  # how fresh it is, the foot says
    if read and _is_number(value):
        unit = (goal.get("unit") or "").strip()
        if unit and not any(ch.isalnum() for ch in unit):
            figure = "%s of %s" % (amount(dollars(value), unit), amount(dollars(target), unit))  # money to the dollar
        else:
            figure = ("%s of %s %s" % (num(value), num(target), singular(unit) if target == 1 else unit)).strip()
    said = goal_said(state, word, caption, figure, lands, reaches, by, (goal.get("unit") or "").strip(), today,
                     rated=bool(rated) and state in ("behind", "on"))
    shown = state not in ("aside", "done", "new")
    done_on = ended or lands
    in_hand = state not in ("aside", "done") or (state == "done" and (done_on is None or 0 <= (today - done_on).days <= 7))
    if status != "active" and state != "done":
        in_hand = False
    return {
        "id": goal.get("id", ""), "text": goal.get("text", ""), "why": goal.get("why", ""), "status": goal.get("status"),
        # one thing they did toward it, told Claude today, as the goal's step: Home shows it that day alone
        "did": plain(goal["step"].get("words")) if isinstance(goal.get("step"), dict) and goal["step"].get("on") == today.isoformat() else "",
        "app": app["id"] if app else None, "app_title": app["title"] if app else "", "accent": app.get("accent") if app else None,
        "installed": bool(app and app.get("installed")),
        "state": state, "word": word, "caption": caption, "said": said, "share": share if shown or state == "done" else None,
        "window": rated.get("window") if rated and rated.get("caption") and state not in ("started", "done") else None,  # a rate's own window
        "plan": plan if shown or state == "done" else None, "figure": figure, "line": line, "missing": missing(goal), "measured": measured, "who": who,
        "in_hand": in_hand, "move": move if shown and not stale and state not in ("on", "ahead") else None,
        "review_off": bool(quiet and not move and shown and not stale and state not in ("on", "ahead")),
        "step": step, "do": do, "counted_to": upto.isoformat() if upto else None,
        "start": {"value": start.get("value"), "on": start.get("on")} if read else None, "target": target if read else None,
        "by": goal.get("by") if read else None, "unit": goal.get("unit", ""),
        "value": value if _is_number(value) else None, "lands": entry.get("lands") if entry else None,
        "reaches": reaches if _is_number(reaches) else None,
        "points": (entry.get("points") or []) if entry else [], "changes": (entry.get("changes") or []) if entry else [],
        "counting": (entry.get("counting") or "") if entry else "", "why_pace": (entry.get("why") or "") if entry else "",
        "as_of": (entry.get("as_of") or "") if entry else "", "then": _then(entry, goal.get("id", "")),
    }


def _then(entry, gid):
    """One more move of Goals' own that the measuring page's entry offers for this goal, as "Count it in nights":
    {"words", "act", "fields"}, its fields naming this goal, or None."""
    t = entry.get("then") if isinstance(entry, dict) else None
    if not isinstance(t, dict):
        return None
    words, name, fields = t.get("words"), t.get("act"), t.get("fields")
    if (not isinstance(words, str) or not 0 < len(words.strip()) <= 40 or not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z-]{0,23}", name)
            or not isinstance(fields, dict) or fields.get("goal") != gid
            or not all(isinstance(k, str) and isinstance(v, (str, int, float)) and not isinstance(v, bool) for k, v in fields.items())):
        return None
    return {"words": words.strip(), "act": name, "fields": fields}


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
            pace = late_words((lands - by).days) if lands > by else "on track for %s" % day_words(lands, today)
        elif _is_number(reaches) and by:
            pace = "on track for %s by %s" % (amount(dollars(reaches), unit) if unit and not any(c.isalnum() for c in unit)
                                               else "%s %s" % (num(reaches), unit) if unit else num(reaches), day_words(by, today))
        else:
            return figure or word
        return "%s \u00b7 %s" % (figure, pace) if figure else capital(pace)
    if state == "missed" and figure:
        return "%s \u00b7 %s" % (figure, _lower(caption))
    return "%s \u00b7 %s" % (word, _lower(caption)) if caption else word


def tally(readings):
    """"2 of 4 on pace, 2 new", or "" when there's none to count."""
    hand = [r for r in readings if r["in_hand"]]
    counted = [r for r in hand if r["state"] in ("behind", "on", "ahead", "unknown", "missed")]
    if not counted:
        return ""
    new = sum(1 for r in hand if r["state"] in ("new", "started"))
    words = "%d of %d on pace" % (sum(1 for r in counted if r["state"] in ("on", "ahead")), len(counted))
    return words + (", %d new" % new if new else "")


# The main app's own pages beyond Home (Dreams): the main entry's `apps` names each, it has no registry entry of its
# own, and it keeps its record under <root>/hydra/<id>.
OWN_PAGES = {"dreams": {"title": "Journal", "accent": 235, "icon": "notes"}}  # the Journal, grown from Dreams: its code name stays


def registry_apps(root):
    """The installed apps, by id, from <root>/hydra/registry.json, with each of the main app's own pages its entry lists
    (OWN_PAGES) as an entry of its own, kind "own", its record <root>/hydra/<id>; a registry entry of the page's own
    wins. {} when there's no registry."""
    reg = read_json(os.path.join(root, "hydra", "registry.json"), {})
    apps = reg.get("apps") if isinstance(reg, dict) else None
    got = {a["id"]: a for a in apps or [] if isinstance(a, dict) and isinstance(a.get("id"), str)}
    for main in [a for a in got.values() if a.get("kind") == "main" and isinstance(a.get("apps"), list)]:
        for own in main["apps"]:
            if isinstance(own, str) and own in OWN_PAGES and own not in got:
                got[own] = dict(OWN_PAGES[own], id=own, kind="own", record="<root>/hydra/%s" % own)
    return got


def record_of(root, app_id, apps=None):
    """An app's record folder: the registry's, else <root>/<id>."""
    entry = (apps if apps is not None else registry_apps(root)).get(app_id) or {}
    rec = entry.get("record")
    if isinstance(rec, str) and rec:
        rec = rec.replace("<root>", root, 1)
        return os.path.expanduser(rec)
    return os.path.join(root, app_id)


def sources_of(root):
    """yours/sources.json's entries, each {"app", "id", "source", "via", "account", "reads", "since"}."""
    got = read_json(os.path.join(root, "yours", "sources.json"), {})
    if isinstance(got, dict) and isinstance(got.get("sources"), list):
        return [s for s in got["sources"] if isinstance(s, dict) and isinstance(s.get("app"), str)]
    if isinstance(got, dict) and "contract" not in got:  # the connect kit's first shape, keyed by app
        return [dict(s, app=app) for app, rows in got.items() if isinstance(rows, list) for s in rows if isinstance(s, dict)]
    return []


# Where a suggestion would show while they said no to the morning review: yours/settings.json's "review" is false.
# Missing (not asked yet) or true changes nothing.
REVIEW_OFF = "Suggestions start with the morning review. It uses a little of your Claude plan each morning."  # what, then the cost
PAGE_REMOVE_ASK = "Remove %s? Its records go to the Trash, so you can take them back."  # asked on the page, in Remove's place
REVIEW_ON = '<button type="button" class="alt" data-do="review" data-fields=\'{"on": true}\' data-then="hide">Turn on</button>'  # then how: on the page


def review_off(settings):
    """They said no to the morning review, and haven't turned suggestions off."""
    return settings.get("review") is False and settings.get("suggestions") is not False


def settings_of(root):
    """yours/settings.json, with its defaults for whatever is missing."""
    got = read_json(os.path.join(root, "yours", "settings.json"), {})
    got = got if isinstance(got, dict) else {}
    look = got.get("appearance")
    seen, tips = got.get("walkthroughs"), got.get("tips")
    return {"appearance": look if look in ("sun", "light", "dark", "system") else "sun", "walkthrough": got.get("walkthrough") == "seen",
            "phone": got.get("phone") is True, "suggestions": got.get("suggestions") is not False,
            "review": got.get("review") if isinstance(got.get("review"), bool) else None,
            # the morning review's time when they chose another, "HH:MM" as its task runs; None for hydra think's own
            "review_at": got["review_at"] if isinstance(got.get("review_at"), str) and re.fullmatch(r"([01][0-9]|2[0-3]):[0-5][0-9]", got["review_at"]) else None,
            "walkthroughs": [w for w in seen if isinstance(w, str)] if isinstance(seen, list) else [],
            "tips": {k: [i for i in v if isinstance(i, str)] for k, v in tips.items() if isinstance(k, str) and isinstance(v, list)} if isinstance(tips, dict) else {}}


def read_goals(root, today=None, app=None, now=None):
    """Every goal, read the one way, for a page built today.

    Returns {"goals": the goals in hand, in the file's order; "record": the rest, done and set aside, which only
    Goals' page shows; "tally": "2 of 4 on pace, 2 new" or ""}. `app` keeps only the goals that app measures, for the
    band on its page. `now` is the build's moment, for a say.json past its stale_after; `today` is its day.
    """
    now = now or _dt.datetime.now().astimezone()
    today = today or now.date()
    file = read_json(os.path.join(root, "yours", "goals.json"), {})
    goals = [g for g in (file.get("goals") if isinstance(file, dict) else None) or [] if isinstance(g, dict)]
    apps, sources, settings = registry_apps(root), sources_of(root), settings_of(root)
    says, columns, out = {}, {}, []
    for goal in goals:
        by = goal.get("measured_by")
        app_id = by.get("app") if isinstance(by, dict) else None
        if app is not None and app_id != app:
            continue
        info = entry = move = None
        stale = quiet = False
        if isinstance(app_id, str) and app_id:
            reg = apps.get(app_id)
            if app_id not in says:
                says[app_id] = read_json(os.path.join(record_of(root, app_id, apps), "say.json")) if reg else None
                columns[app_id] = read_json(os.path.join(reg["root"], "column.json"), {}) if reg and isinstance(reg.get("root"), str) else {}
            say = says[app_id] if isinstance(says[app_id], dict) else None
            home = (reg or {}).get("home") or {}
            info = {"id": app_id, "title": (reg or {}).get("title") or LISTED.get(app_id) or app_id[:1].upper() + app_id[1:], "installed": reg is not None,
                    "needs": home.get("needs", "") if isinstance(home, dict) else "", "accent": (reg or {}).get("accent"),
                    "has_source": any(s["app"] == app_id for s in sources), "ran": say is not None,
                    "measures": isinstance((say or {}).get("goals"), list), "uploads_only": file_only(columns[app_id])}
            if say:
                entry = next((e for e in say.get("goals") or [] if isinstance(e, dict) and e.get("id") == goal.get("id")), None)
                after = moment(say.get("stale_after"))
                stale = bool(after and now > after)
                quiet = review_off(settings) and not stale
                if settings["suggestions"] and not stale:
                    hit = next((s for s in say.get("suggestions") or [] if isinstance(s, dict) and s.get("goal") == goal.get("id")), None)
                    if hit and hit.get("text"):
                        move = {"text": hit["text"], "why": hit.get("why", "")}
        out.append(read_goal(goal, entry, info, today, stale=stale, move=move, quiet=quiet))
    hand = [r for r in out if r["in_hand"]]
    return {"goals": hand, "record": [r for r in out if not r["in_hand"]], "tally": tally(out)}


# ---------------------------------------------------------------------------------------------------------------
# The parts

def has_track(reading):
    """Whether a goal's track has something to show: its progress, or the plan's mark past its start. A goal kept by
    Claude's check-ins has no share, and one just started has nothing on it yet: on Home they draw no track at all."""
    share, plan = reading.get("share"), reading.get("plan")
    return share is not None and (share > 0 or (plan or 0) > 0)


def goal_bar(reading, tick=True):
    """A goal's small plot: a bar filled to its share, with a tick where they planned to be by today; Home's band draws
    no tick (`tick`). With no share, nothing: no track over nothing (its callers draw it only where has_track finds
    something on it)."""
    if reading["share"] is None:
        return ""
    if reading.get("window") is not None:  # a rate's window, full at "16 of 16", with no whole-goal tick
        return '<span class="gb" role="img" aria-label="%d%% of what the last weeks needed."><i></i></span>' % _pc(reading["window"])
    if not tick:
        return '<span class="gb" role="img" aria-label="%d%% of the way."><i></i></span>' % _pc(reading["share"])
    return '<span class="gb" role="img" aria-label="%d%% of the way. Where you planned to be: %d%% by today."><i></i><b></b></span>' % (
        _pc(reading["share"]), _pc(reading["plan"]))


def _goal_style(reading):
    cls, style = tint(reading["app"], reading["accent"]) if reading["app"] else ("", "--c:var(--goals)")
    if reading.get("window") is not None and reading["share"] is not None:  # a goal said as a rate: its bar is its window, as its words are
        style += ";--at:%s%%" % _trim(reading["window"] * 100)
    elif reading["share"] is not None:
        style += ";--at:%s%%;--due:%s%%" % (_trim(reading["share"] * 100), _trim(reading["plan"] * 100))
    return cls, style


def _trim(x):
    return ("%.2f" % x).rstrip("0").rstrip(".")


# A goal not read yet, with no target or date: Goals' list and every band say it alike, and its detail says why, once:
# one state, one phrase. The same words as a goal no page counts, period and all.
NOT_COUNTED = "Not counted yet."
CHECKS_IN = "Claude checks in on this with you."  # a goal no page counts: the day's check-in asks about it


def capital(text):
    """A line a person reads starts with a capital letter: its first letter upper
    case, unless its first word is written with a capital inside, as "iPhone" is."""
    if not isinstance(text, str) or not text[:1].islower():
        return text
    first = text.split(" ", 1)[0]
    return text if any(c.isupper() for c in first[1:]) else text[0].upper() + text[1:]


def goal_status(reading):
    """A goal's one status line, Goals' reading's `said`: the number first, in normal weight, then the plain pace, with
    no Behind, On pace or Ahead ("$11,500 of $20,000 · on track for Apr 2026", "10 of 12, last 4 weeks"). The pace is
    its own span, which a narrow band leaves out. A goal with no target or date yet says what Goals' list says for it,
    "Not counted yet"."""
    if reading["state"] == "new" and not reading["line"]:
        return '<span class="gs">%s</span>' % esc(reading["caption"] if reading.get("app") in (None, "goals") else NOT_COUNTED)
    said = " ".join(t for t in (reading.get("said") or reading["caption"], reading.get("step", "")) if t) or reading["word"]
    head, dot, pace = said.partition(" \u00b7 ")
    if dot:
        return '<span class="gs">%s<span class="dt"> \u00b7 %s</span></span>' % (esc(head), esc(pace))
    return '<span class="gs">%s</span>' % esc(said)


# Goals' one offer, when a page arrives: the question's id is o-, the goal's six characters,
# a dash and the page's id.
OFFER_ID = re.compile(r"o-[0-9a-f]{6}-([a-z][a-z0-9-]{0,31})")


def offer_app(q):
    """The page a question of Goals' offers a goal to, or None when it isn't one of Goals' offers."""
    m = OFFER_ID.fullmatch(str(q.get("id") or "")) if isinstance(q, dict) else None
    return m.group(1) if m and q.get("kind") == "one" and isinstance(q.get("goal"), str) else None


def goal_item(reading, home=False, under=""):
    """One goal in the band. On an app's page its name opens Goals at that goal; on Home it lights what feeds it.
    `under` is what goes under it: on Home, Goals' offer for it."""
    cls, style = _goal_style(reading)
    off = reading["state"] in ("behind", "missed")
    classes = " ".join(c for c in ("g", "off" if off else "", "new" if reading["state"] == "new" else "", cls) if c)
    if home:
        name = '<span class="gn">%s</span>' % esc(reading["text"])
        head = "<li%s>" % _attrs(classes, style, tabindex="0", data_g=reading["id"], data_item=reading["id"],
                                 data_by=reading["app"] or "", data_pace=reading["word"])
    else:
        name = '<a class="gn" href="/goals/?g=%s" target="_top">%s</a>' % (esc(reading["id"]), esc(reading["text"]))
        head = "<li%s>" % _attrs(classes, style, data_item=reading["id"])
    move = ""
    if reading["move"]:  # the measuring app's suggestion; none on pace or ahead
        move = '<span class="mv">Next: %s</span>' % esc(reading["move"]["text"])
    bar = goal_bar(reading) if has_track(reading) else ""  # no track over nothing, wherever a goal shows
    return head + name + bar + goal_status(reading) + move + under + "</li>"


def field(ident, label, placeholder, maxlength=120, hint="done", label_cls="", short="", aria="", button="Save", kind="text", low=""):
    """One line to type in, with its label. Return saves it, and Save shows once there's something to save.

    label_cls  a style for the label ("tag"). short  a shorter placeholder for a phone, which the kit's script swaps in.
    aria       the field's name when it has no visible label: label is then "".
    button     its button's word: "Send" for a box that hands its words to Claude; "" for none, where the page's own
               script sends it (the Shop's key, which a paste sends).
    kind       "date" for a date, from `low` on (a missed goal's new date).
    """
    head = ""
    if label:
        head = '<label%s for="%s">%s</label>' % (' class="%s"' % esc(label_cls) if label_cls else "", esc(ident), esc(label))
    if kind == "date":
        return ('%s<div class="fld"><input type="date" id="%s" required%s%s>%s</div>') % (  # required: empty, it reads as a hint (:invalid)
            head, esc(ident), ' min="%s"' % esc(low) if low else "", ' aria-label="%s"' % esc(aria) if aria and not label else "",
            '<button type="button" class="save">%s</button>' % esc(button) if button else "")
    return ('%s<div class="fld"><input type="text" id="%s" maxlength="%d" enterkeyhint="%s" autocomplete="off"%s%s%s>'
            '%s</div>') % (
        head, esc(ident), maxlength, hint, ' placeholder="%s"' % esc(placeholder) if placeholder else "",
        ' data-short="%s"' % esc(short) if short else "", ' aria-label="%s"' % esc(aria) if aria and not label else "",
        '<button type="button" class="save">%s</button>' % esc(button) if button else "")


def action_field(app, act, undo, takes, ident, label, placeholder, most, fixed=None, label_cls="", aria="", short=""):
    """One action's words field outside a page's blocks (Home's Today's journal line): typed words saved by `act`,
    with the fields in `fixed` sent beside them, then what the app said with Undo by `undo` for ten seconds; `takes`
    names what Undo sends. Its look is the entry field's."""
    return '<div class="ent"%s><div class="mf">%s</div>%s</div>' % (
        _attrs(id=ident, data_app=app, data_act=act, data_undo=undo or "", data_takes=takes or "",
               data_fixed=json.dumps(fixed or {}, separators=(",", ":"))),
        field(ident + "-i", label, placeholder, max(1, min(WORDS_LONGEST, int(most))), label_cls=label_cls, aria=aria, short=short),
        saved_line(ident + "-u"))


def saved_line(ident, undo=True):
    """Where an entry says what was saved, with Undo beside it for ten seconds; or, for a box that hands its words to
    Claude, what came back, with nothing to undo."""
    return ('<div class="got"><p class="svl"><span role="status"></span>%s</p></div>'
            % ('<button type="button" class="undo" id="%s" hidden>Undo</button>' % esc(ident) if undo else ""))


GOAL_LINE = "Tell Claude what you're working toward, in the chat beside this page."
GOAL_ZERO = "No goals yet. Your goals show here, with how each one is going."  # day zero, under the next step that asks for one
# Under goals already in hand, on Home's band and Goals' list.
SOMETHING_ELSE = "Working toward something else? Tell Claude, in the chat beside this page."
# Goals' day zero: its first line no longer says the first-visit
# tip's sentence, "Goals are set by telling Claude, in the chat.", so it isn't said twice.
DAY_ZERO = GOAL_LINE
DAY_ZERO_EXAMPLES = GOAL_EXAMPLES  # the same three as everywhere (FIRST_GOALS)
DAY_ZERO_ROWS = "Your goals show here, with how each one is going."  # day zero's last line: what shows here
PICK_ONE = "Help me pick one"  # day zero's one line to copy: no example goal, which wouldn't be theirs


def goal_field(page_app=None, first=True, examples=False, label=None, placeholder=None, ident="e-goal", quiet=False):
    """Where a new goal goes: one line pointing to Claude's conversation, in the chat,
    with no box. A goal needs Claude to shape it, find what measures it and save it, with the
    person's yes. With examples, a few goals in plain words, to show what one looks like. Under a next step (quiet),
    which already says the one thing to do, it says what shows here instead of asking again, as day zero does.

    page_app, first, label and placeholder stay for the callers that pass them: the line is the same everywhere.
    """
    zero = examples or quiet  # day zero, or under the page's next step
    out = '<p class="cl0" id="%s">%s<span>%s</span></p>' % (esc(ident), icon("target" if zero else "message"), esc(GOAL_ZERO if zero else GOAL_LINE))
    return out  # no example goals: one that isn't theirs isn't on their page, and Claude helps pick one


def goals_band(readings, tally_words="", page_app=None, new=False, block="goals", under=None, ask=True, quiet=False):
    """The goals band at the top of an app's page: the goals this app measures, in Home's band style.

    With no goal, or while the page is just installed, it carries the line that points a new goal to Claude, while
    `ask`: only when the person has no goal at all; `quiet` under the page's next step, which says it instead. `under`
    is what goes under a goal, by its id: Goals' offer to this page.
    """
    under = under or {}
    head = ('<div class="gt"><h2 class="h" id="h-%s"><a href="/goals/" target="_top">Goals</a></h2>%s</div>'
            % (esc(block), _tally(tally_words)))
    if readings and not new:
        body = '<ul class="gl2">%s</ul>' % "".join(goal_item(r, under=under.get(r["id"], "")) for r in readings)
    else:
        rows = "".join('<li%s><span class="gn">%s</span>%s%s%s</li>' % (_attrs(*_goal_style(r)), esc(r["text"]),
                                                                     goal_bar(r) if has_track(r) else "", goal_status(r),
                                                                     under.get(r["id"], "")) for r in readings)
        body = '<div class="g0"><ul class="g0l">%s</ul>%s</div>' % (rows, goal_field(
            page_app, label="Add a goal" if readings else "No goal yet", placeholder="Add a goal in a line", quiet=quiet) if ask else "")
    return '<section class="t gband" data-block="%s" aria-labelledby="h-%s">%s%s</section>' % (esc(block), esc(block), head, body)


def _tally(words):
    if not words:
        return ""
    count, _, rest = words.partition(" on pace")
    return '<p class="tally"><b>%s</b> on pace%s</p>' % (esc(count), esc(rest))


def chart_scale(days):
    """The value at the foot and at the top of the bars: the dataset's own, else zero to a little over the largest."""
    lo, hi = days.get("min"), days.get("max")
    seen = [v for v in days.get("values") or [] if _is_number(v)]
    ref = days.get("ref") or {}
    if _is_number(ref.get("value")):
        seen.append(ref["value"])
    if not _is_number(lo):
        lo = 0
    if not _is_number(hi) or hi <= lo:
        top = max(seen) if seen else 0
        hi = lo + (top - lo) * 1.28 if top > lo else lo + 1
    return lo, hi


def chart_parts(days, to=None, label_on_line=False):
    """A chart's two parts, (its fourteen bars with the reference line, its axis line), for chart() and the days grid.
    With `names`, one for each value, it's 2 to 14 bars of anything, Content's newest videos: the first and last names
    under them, in place of the days and Today."""
    values = list(days.get("values") or [])
    names = [plain(n) for n in days["names"]] if isinstance(days.get("names"), list) else None
    if names is not None:
        if not 2 <= len(values) <= 14 or len(names) != len(values) or not all(names) or any(len(n) > 24 for n in names):
            raise KitError("a chart with names has 2 to 14 values and a name of at most 24 characters for each")
    elif len(values) != 14:
        raise KitError("a chart needs 14 values, one a day, and this one has %d" % len(values))
    lo, hi = chart_scale(days)
    lit, planned = set(days.get("lit") or []), set(days.get("planned") or [])
    bars = ""
    for i, v in enumerate(values):
        if not _is_number(v):
            bars += "<span></span>"
            continue
        h = _clamp((v - lo) / (hi - lo))
        cls = " ".join(c for c in ("z" if h == 0 else "", "a" if i in lit else "", "pln" if i in planned else "") if c)
        bars += '<i%s style="--h:%.3f"></i>' % (' class="%s"' % cls if cls else "", h)
    ref, key = days.get("ref") or None, ""
    if ref and _is_number(ref.get("value")):
        y = _clamp((ref["value"] - lo) / (hi - lo))
        if label_on_line:  # named at whichever end of its line has no bar over it, else just over the lower end's bars
            hs = [_clamp((v - lo) / (hi - lo)) if _is_number(v) else 0.0 for v in values]
            right, left = max(hs[-2:]), max(hs[:2])  # the bars under where the name would sit, about two wide
            side, ly = ("", y) if right <= y else (" l", y) if left <= y else ("", right) if right <= left else (" l", left)
            bars += '<span class="rf%s" style="--y:%.3f%s"><em>%s</em></span>' % (side, y, ";--ly:%.3f" % ly if ly > y else "", esc(ref.get("label", "")))
        else:
            bars += '<span class="rf" style="--y:%.3f"></span>' % y
            key = "<span><i></i>%s</span>" % esc(ref.get("label", ""))
    if names is not None:  # its own first and last names, and no Today
        first, end = names[0], names[-1]
        return ('<div class="pl" aria-hidden="true" style="--bars:%d">%s</div>' % (len(values), bars),  # its own name: a row's --n never reaches it
                '<p class="ax lb" aria-hidden="true"><span>%s</span><span class="ky">%s</span><span>%s</span></p>' % (esc(first), key, esc(end)))
    last = day(days.get("to")) or to
    first = short_day(last - _dt.timedelta(days=13)) if last else ""
    # The axis ends on the data's own last day: "Today" only when that's the page's today.
    end = "Today" if not last or not to or last == to else short_day(last)  # both ends one form (K32)
    return ('<div class="pl" aria-hidden="true">%s</div>' % bars,
            '<p class="ax lb" aria-hidden="true"><span>%s</span><span class="ky">%s</span><span>%s</span></p>' % (esc(first), key, esc(end)))


def chart(days, to=None, label_on_line=False, group=False, block_label=None, says=None):
    """The one chart: the last 14 days ending today as fourteen bars, the first day and Today under them.

    days  {"values": 14 numbers, or None for a day with nothing, or with "names" 2 to 14 values, each named (chart_parts);
           "lit": the days, 0 to 13, that prove the finding;
           "ref": {"value", "label"} or None, one dashed reference line; "min" and "max": the values at the foot and
           the top of the bars (optional); "planned": days still to come, drawn as open slots; "to": the last day;
           "label": the picture in one sentence}.
    label_on_line  Home names the reference at the right end of its line; an app's page names it in the key.
    group          Home's charts take the pointer and the keyboard, so they're a group with a tab stop.
    says           Home's alone: what each of the 14 days was, in the app's own words, read out when a day is pointed at.
    """
    bars, axis = chart_parts(days, to, label_on_line)
    label = days.get("label") or block_label or "The last 14 days."
    at = ' data-tone="attention"' if days.get("tone") == "attention" else ""  # its lit days are a problem: the attention tone
    if group:
        words = [w if isinstance(w, str) else None for w in (says or [])][:14]
        said = ' data-says="%s"' % esc(json.dumps(words, ensure_ascii=False)) if any(words) else ""
        return ('<div class="ins" role="group" aria-roledescription="chart" tabindex="0" aria-label="%s"%s%s><span class="vl"></span>%s%s</div>'
                % (esc(label), said, at, bars, axis))
    return '<div class="ins" role="img" aria-label="%s"%s>%s%s</div>' % (esc(label), at, bars, axis)


MONTH_NAMES = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def months_chart(data):
    """A bar a month (People's Your rhythm). `series`: one or two {"id", "label",
    "values"}, each 2 to 12 months, oldest first, the first at the foot of each bar and the second above it. `to`: the
    last month, YYYY-MM, which names the months under the bars. `lit`: the months, from 0, that prove the finding, in
    the page's colour. `ref`: one dashed line, {"value", "label"}. `max`: the top, optional. `label`: the takeaway in
    words, which is what VoiceOver reads ("More people than usual this month: 14, against your usual 11.")."""
    series = [s for s in data.get("series") or [] if isinstance(s, dict) and plain(s.get("id")) and plain(s.get("label")) and isinstance(s.get("values"), list)]
    if not 1 <= len(series) <= 2:
        raise KitError("a months chart has one or two series, and this one has %d" % len(series))
    n = len(series[0]["values"])
    if not 2 <= n <= 12 or any(len(s["values"]) != n for s in series):
        raise KitError("a months chart's series each hold the same 2 to 12 months")
    when = re.fullmatch(r"(\d{4})-(\d{2})", str(data.get("to") or ""))
    if not when or not 1 <= int(when.group(2)) <= 12:
        raise KitError("a months chart's `to` is its last month, as YYYY-MM")
    last = int(when.group(2)) - 1
    totals = []
    for i in range(n):
        got = [s["values"][i] for s in series if _is_number(s["values"][i]) and s["values"][i] >= 0]
        totals.append(sum(got) if got else None)
    lo, hi = chart_scale({"values": totals, "ref": data.get("ref"), "min": 0, "max": data.get("max")})
    lit = set(i for i in data.get("lit") or [] if isinstance(i, int))
    bars = ""
    for i, total in enumerate(totals):
        if total is None:
            bars += "<span></span>"
            continue
        parts = "".join('<b class="m%d" style="--s:%.3f"></b>' % (k, s["values"][i] / total) for k, s in enumerate(series)
                        if total and _is_number(s["values"][i]) and s["values"][i] > 0)
        h = _clamp((total - lo) / (hi - lo))
        bars += '<i class="%s" style="--h:%.3f">%s</i>' % (" ".join(c for c in ("mb", "z" if h == 0 else "", "a" if i in lit else "") if c), h, parts)
    ref, key = data.get("ref") if isinstance(data.get("ref"), dict) else None, ""
    if ref and _is_number(ref.get("value")):
        bars += '<span class="rf" style="--y:%.3f"></span>' % _clamp((ref["value"] - lo) / (hi - lo))
        key = '<span><i class="rk"></i>%s</span>' % esc(plain(ref.get("label")))
    names = "".join("<span>%s</span>" % MONTH_NAMES[(last - (n - 1 - i)) % 12] for i in range(n))
    keys = "".join('<span><i class="m%d"></i>%s</span>' % (k, esc(plain(s["label"]))) for k, s in enumerate(series)) + key
    return ('<div class="ins mo" role="img" aria-label="%s" style="--n:%d"><div class="pl" aria-hidden="true">%s</div>'
            '<p class="mx lb" aria-hidden="true">%s</p><p class="mk lb" aria-hidden="true">%s</p></div>') % (
        esc(plain(data.get("label")) or "Month by month."), n, bars, names, keys)


def measures(items):
    """A list row's measures against its usual (Content's videos): up to four, each
    {"label", "value", "low", "mid", "high", "min", "max", "words"}, drawn as its label and its standing in words
    ("Clicked: above your usual"), then a hairline from its own `min` to `max`, the usual's middle half (`low` to `high`)
    as a band, a tick at its median (`mid`) and a dot at `value`. With no value there's no dot ("Not in this export"),
    and with no low and high the band is ghosted ("Shows once a few weeks of exports are in.")."""
    if not isinstance(items, list) or not 1 <= len(items) <= 4:
        raise KitError("a row holds one to four measures")
    out = ""
    for m in items:
        m = m if isinstance(m, dict) else {}
        label, words, lo, hi = plain(m.get("label")), plain(m.get("words")), m.get("min"), m.get("max")
        if not label or not words or not (_is_number(lo) and _is_number(hi) and hi > lo):
            raise KitError("a measure has its label, its words, and a min under its max")

        def at(v):
            return _clamp((v - lo) / (hi - lo))
        whole = _is_number(m.get("low")) and _is_number(m.get("high")) and m["high"] >= m["low"]
        band = '<span class="mband" style="--a:%.3f;--b:%.3f"></span>' % (at(m["low"]), at(m["high"])) if whole else '<span class="mband g"></span>'
        tick = '<span class="mtick" style="--x:%.3f"></span>' % at(m["mid"]) if whole and _is_number(m.get("mid")) else ""
        dot = '<span class="mdot" style="--x:%.3f"></span>' % at(m["value"]) if _is_number(m.get("value")) else ""
        out += '<li><span class="mlb"><b>%s:</b> %s</span><span class="mline" aria-hidden="true">%s%s%s</span></li>' % (esc(label), esc(words), band, tick, dot)
    return '<ul class="msr">%s</ul>' % out


def page_link(link, app_id=None):
    """A home.json or say.json `link`, "health#drop", as the address it opens: "/health/#drop", or "#drop" on that app's
    own page (app_id). None for anything else."""
    if not isinstance(link, str):
        return None
    app, _, part = link.partition("#")
    app = app.strip("/")
    if not re.fullmatch(r"[a-z][a-z0-9-]{0,39}", app) or (part and not re.fullmatch(r"[a-z0-9-]{1,40}", part)):
        return None
    if app_id and app == app_id:
        return "#%s" % part if part else "/%s/" % app
    return "/%s/%s" % (app, "#" + part if part else "")


# The button a move gets, by what its link opens: the drop place takes a newer file. On a page the move takes the
# page's own words for the same place, its foot row's button ("Update from your iPhone"), when it has one (_move_words).
MOVE_DO = {"drop": "Add a newer file"}


def connect(app_id, words="Connect", service=None, label=None, kind="connect"):
    """A calm tinted action that hands Claude a request. It names what's needed, never one service."""
    return '<button type="button"%s>%s</button>' % (_attrs("cta", data_connect=True, data_app=app_id, data_kind=kind if kind != "connect" else None,
                                                           data_service=service, aria_label=label), esc(words))


# The next step: one line at the top of a page that needs the person, in the one accent that only it, the tour and
# empty states wear.
NEXT_LABEL = "Your next step:"
NEXT_MOST = 140
NEXT_FINISH = "Finish setting up %s: say 'set up %s' in the chat beside this page."  # a page from the Shop not yet set up
SET_UP = "set up %s"  # its line to say, a chip that copies it


def next_step(step, app_id="", setup=False, here=None):
    """The next-step chip, from a page's {"text", "do"}: its icon, "Your next step:", the step in the page's own words
    (one plain line, at most 140 characters) and its one action. `do` is {"label", "link"}, a part of this page
    ("<app>#<block>") or another page, or {"label", "kind": "setup" or "connect"}, which hands Claude that request; with
    none, the step is in the chat, its words say so, and the chip wears the chat's icon. "" for no step. `setup` marks
    a page from the Shop that sets up first; `here` is the page it's drawn on, the action's app's own by default, so a
    link to a part of it stays on the page."""
    if not isinstance(step, dict):
        return ""
    text = plain(step.get("text"))
    if not text or len(text) > NEXT_MOST:
        return ""
    do = step.get("do") if isinstance(step.get("do"), dict) else {}
    label, act = plain(do.get("label")), ""
    if plain(step.get("copy")):  # a line to say in the chat: its chip copies it, and says so beside it
        act = '%s<span class="cpd" role="status" aria-live="polite" data-ok="%s" data-no="%s"></span>' % (
            copy_chip(plain(step["copy"])), esc(COPIED[0]), esc(COPIED[1]))
    elif label and do.get("kind") in ("setup", "connect") and app_id:
        act = connect(app_id, label, kind=do["kind"])
    elif label and page_link(do.get("link"), (here or app_id) or None):
        href = page_link(do["link"], (here or app_id) or None)
        act = '<a class="cta" href="%s"%s>%s</a>' % (esc(href), "" if href.startswith("#") else ' target="_top"', esc(label))
    return ('<p class="t nstep"%s><span class="nsi" aria-hidden="true">%s</span><span class="nst"><b>%s</b> %s</span>%s</p>'
            % (" data-setup" if setup else "", icon("to" if act and not plain(step.get("copy")) else "message"), esc(NEXT_LABEL), esc(text), act))


# Lines to say to Claude: each a chip that copies its words, to paste in the chat beside the page, since a page can't
# type in the chat itself. What pressing one did is said once, under them.
COPIED = ("Copied. Paste it in the chat beside this page.", "Select it and copy it, then paste it in the chat beside this page.")


def copy_chip(text):
    """One line to say to Claude, in quotes, as a chip that copies it."""
    return '<button type="button" class="eg cp" data-copy="%s" aria-label="Copy “%s”">“%s”</button>' % (esc(text), esc(text), esc(text))


def say_lines(items):
    """Lines to say to Claude, [(words, what happens)]: each a chip that copies its words, with its one line after it on
    what Hydra-OS does with it, and one quiet status under them all for what the press did."""
    rows = "".join('<li>%s%s</li>' % (copy_chip(t), '<span>%s</span>' % esc(w) if plain(w) else "") for t, w in items if plain(t))
    return ('<ul class="says">%s</ul><p class="said cpd" role="status" aria-live="polite" data-ok="%s" data-no="%s"></p>'
            % (rows, esc(COPIED[0]), esc(COPIED[1]))) if rows else ""


STEP_SAID = {"done": "Done", "now": "Now", "next": "Next", "skipped": "Skipped"}


def step_strip(steps, label):
    """A few steps in order, each with where it stands, done, now, next or skipped, as one short strip: so someone who
    left can see where they are and pick up. steps: [{"name", "state"}]. The one now is the current step."""
    items = ""
    for n, s in enumerate(steps, 1):
        state = s.get("state") if s.get("state") in STEP_SAID else "next"
        items += '<li class="%s"%s><span class="ssn" aria-hidden="true">%s</span><b>%s</b><span class="ssw">%s</span></li>' % (
            state, ' aria-current="step"' if state == "now" else "", icon("check") if state == "done" else n, esc(s.get("name", "")), STEP_SAID[state])
    return '<ol class="sst" aria-label="%s">%s</ol>' % (esc(label), items)  # its own name, the steps, under its box's


def day_step(text, steps, label, more="", lead=NEXT_LABEL, block="first"):
    """The one next step with the steps around it, in the next-step chip's lime: its lead ("Your next step:"), the step
    in plain words, what goes with it (`more`: lines to say, a why), then the strip of steps (step_strip). Home's first
    day wears it, and a page's setup."""
    return ('<section class="t nstep fday" data-block="%s" aria-label="%s"><div class="fdh"><span class="nsi" aria-hidden="true">%s</span>'
            '<p class="nst"><b>%s</b> %s</p></div>%s%s</section>') % (
        esc(block), esc(label), icon("check" if lead != NEXT_LABEL else "message"), esc(lead), esc(text), more, step_strip(steps, "Steps"))


def empty_state(symbol, line, action="", via="", steps=(), drop="", step=None, link=""):
    """An empty section: its symbol, one line on what will appear there, and the one thing it needs.

    steps  a few plain lines, in order, for what to do first; step  which of them they're on, from 1, marked as the
           current one: the first when it's missing, none when it's out of range.
    drop   a drop place (drop_place()), in place of an action. link  a link that leaves the page (out_link()), among
           the actions.
    """
    out = '<div class="es">%s<p>%s</p>' % (icon(symbol), esc(line))
    lines = [t for t in steps or () if isinstance(t, str) and t.strip()]
    on = (1 if step is None else step if isinstance(step, int) and not isinstance(step, bool) and 1 <= step <= len(lines)
          else 0)
    if lines:  # the steps in sight, each done, now or next, as Claude leads them in the chat beside the page
        out += '<ol class="steps">%s</ol>' % "".join(
            '<li class="%s"%s><span class="ssn" aria-hidden="true">%s</span><span class="stx">%s</span><span class="ssw">%s</span></li>' % (
                state, ' aria-current="step"' if state == "now" else "", icon("check") if state == "done" else i, esc(t), STEP_SAID[state])
            for i, t, state in ((i, t, "done" if on and i < on else "now" if i == on else "next") for i, t in enumerate(lines, 1)))
    if drop:  # the drop place waits behind its one button (T8), open once Claude is at the last step, the drop itself
        out += '<details class="m-how"%s><summary class="cta">Add the file yourself</summary>%s%s</details>' % (
            " open" if lines and on == len(lines) else "", drop, '<p class="acts">%s</p>' % link if link else "")
        link = ""
    if action or link:
        out += '<p class="acts">%s</p>' % (action + link)
    if via:
        out += '<p class="via">%s</p>' % esc(via)
    return out + "</div>"


def example_split(empty, drawn):
    """Where a block's example starts in its drawing: after the whole elements it shares with the block drawn empty (its
    section, its title, its entry), so those stay above the Example tag, live; else right inside the block's own tag."""
    n = 0
    while n < min(len(empty), len(drawn)) and empty[n] == drawn[n]:
        n += 1
    first = drawn.index(">") + 1
    k = drawn.rfind(">", 0, n) + 1
    if k <= first:
        return first
    depth = 0  # only at the block's own level: every element opened after its tag is closed again before k
    for m in re.finditer(r"<(/?)(section|article|header|footer|div|ul|ol|li|p|details|summary|form|label|span|b|i|em|strong|h[1-6]|a|button|"
                         r"table|thead|tbody|tr|th|td|select|figure|figcaption)\b[^>]*?(/?)>", drawn[first:k]):
        if m.group(3):
            continue
        depth += -1 if m.group(1) else 1
        if depth < 0:
            return first
    return k if depth == 0 else first


def element_end(markup, at):
    """The end of the one element that starts at `at` in markup (just past its closing tag), else None."""
    m = re.match(r"<([a-z][a-z0-9]*)\b[^>]*>", markup[at:])
    if not m:
        return None
    name, depth = m.group(1), 0
    for t in re.finditer(r"<(/?)%s\b[^>]*>" % name, markup[at:]):
        depth += -1 if t.group(1) else 1
        if depth == 0:
            return at + t.end()
    return None


def needs_setup(column):
    """Whether a page has something only the person can set up: its column.json's home line names the one thing it
    needs, a connector to connect or a file to give. A page that needs neither, as Research doesn't, says nothing
    there and starts by itself, so it has no Set up."""
    needs = column.get("home").get("needs") if isinstance(column, dict) and isinstance(column.get("home"), dict) else ""
    return isinstance(needs, str) and bool(needs.strip())


def file_only(column):
    """True when every way in a column.json declares is a file dropped on the app's own page (`kind` "upload"), as
    Health's export is: Claude has nothing to connect."""
    sources = column.get("sources") if isinstance(column, dict) else None
    return isinstance(sources, list) and bool(sources) and all(isinstance(s, dict) and s.get("kind") == "upload" for s in sources)


def upload_source(column):
    """The app's one upload source from its column.json (`kind` "upload"), or None."""
    return next((s for s in column.get("sources") or [] if isinstance(s, dict) and s.get("kind") == "upload"), None)


def first_visit(text, key, cls="hint"):
    """A one-line hint for the person's first visit: drawn hidden, and the
    kit's script shows it until they've left the page once, remembered in this browser under `key`. "" without words."""
    text = " ".join(text.split()) if isinstance(text, str) else ""
    return '<p class="%s" data-hint="%s" hidden>%s</p>' % (esc(cls), esc(key), esc(text)) if text else ""


def drop_place(app_id, accepts, line, title="", hint=None):
    """A file's drop place: the app's own line, one button that opens the Mac's own open panel,
    a hidden file field, and one line that says how it went. The kit's script sends the file from disk, one at a time.

    accepts  the upload source's extensions ("zip", "xml"). title  the app's name, for the line a wrong file gets.
    hint     a first-visit hint over it, from the empty state's "hint" (first_visit()).
    """
    kinds = [k.strip().lower().lstrip(".") for k in accepts or () if isinstance(k, str) and k.strip().lstrip(".").isalnum()]
    if not kinds:
        raise KitError("a drop place needs its upload source's accepts")
    return ('<div class="drop" data-drop="%s" data-accepts="%s" data-title="%s">%s<p class="dl">%s</p>'
            '<button type="button" class="cta" data-choose>Choose the file</button>'
            '<input type="file" class="vh" tabindex="-1" aria-hidden="true" accept="%s">'
            '<p class="dmsg" role="status" aria-live="polite"></p></div>') % (
        esc(app_id), esc(",".join(kinds)), esc(title), first_visit(hint, "%s-drop" % app_id), esc(line or "Drop your file here."),
        esc(",".join("." + k for k in kinds)))


def drop_row(app_id, accepts, line, words, title="", symbol="file", own_colour=False):
    """A line of "Where this comes from" that is its page's drop place: its symbol and its line, then its one small
    button, which opens the Mac's own file panel, a hidden file field, and one line that says how it went. A file
    dropped on the row comes in too. The kit's script sends it, as it does for drop_place()."""
    kinds = [k.strip().lower().lstrip(".") for k in accepts or () if isinstance(k, str) and k.strip().lstrip(".").isalnum()]
    if not kinds:
        raise KitError("a drop place needs its upload source's accepts")
    return ('<li class="cdrop" data-drop="%s" data-accepts="%s" data-title="%s"%s>%s<span>%s</span>'
            '<button type="button" class="cta" data-choose>%s</button>'
            '<input type="file" class="vh" tabindex="-1" aria-hidden="true" accept="%s">'
            '<p class="dmsg" role="status" aria-live="polite"></p></li>') % (
        esc(app_id), esc(",".join(kinds)), esc(title), ' style="--c:var(--app)"' if own_colour else "", icon(symbol), esc(line), esc(words),
        esc(",".join("." + k for k in kinds)))


# An app that keeps an answer straight away rather than for Claude's next morning, and what its answer shows: Goals, which
# saves a why as the goal's own.
ANSWER_KEPT = {"goals": "Saved with your goal", "learning": "Saved. Research uses it at its next scout."}  # Research reads answers on Mondays
SAYS_KEPT = ("goals",)  # whose answer says what it kept, in one line, shown beside Undo in place of its line above


def fill_goal(q, texts):
    """A question that names its goal as {goal}, with that goal's own words. Goals keeps a goal's typed words out of
    say.json and home.json, so the page fills them in from goals.json, by the question's "goal".
    None when that goal isn't there; a question without {goal} comes back as it is.

    texts  each goal's words by its id, as read_goals() reads them."""
    text = q.get("text")
    if not isinstance(text, str) or "{goal}" not in text:
        return q
    words = texts.get(q.get("goal"))
    return dict(q, text=text.replace("{goal}", words)) if isinstance(words, str) and words else None


def fill_names(q, names):
    """A question that names one of its app's own things as {project} (Research's, from its own store), as fill_goal
    fills {goal}: `names` is {"project": {"p-3fa9c1": "their words"}}, from the app's build, and the question's own
    "project" picks the words; a pick's {project} is filled by the pick's own "project". The words never sit in say.json.
    A question whose name isn't there is left out, and so is such a pick; a question left with
    fewer than two picks is left out too. None when it's left out; else the question, filled."""
    text = q.get("text")
    for key, words in (names or {}).items():
        if not isinstance(key, str) or not re.fullmatch(r"[a-z]{1,16}", key) or key == "goal" or not isinstance(words, dict):
            continue
        mark = "{%s}" % key
        if isinstance(text, str) and mark in text:
            got = words.get(q.get(key))
            if not isinstance(got, str) or not got.strip():
                return None
            text = text.replace(mark, " ".join(got.split()))
        picks = q.get("picks")
        if isinstance(picks, list) and any(isinstance(p, dict) and mark in str(p.get("label") or "") for p in picks):
            kept = []
            for p in picks:
                if isinstance(p, dict) and mark in str(p.get("label") or ""):
                    got = words.get(p.get(key))
                    if not isinstance(got, str) or not got.strip():
                        continue
                    p = dict(p, label=p["label"].replace(mark, " ".join(got.split())))
                kept.append(p)
            if len([p for p in kept if isinstance(p, dict) and p.get("id")]) < 2:
                return None
            q = dict(q, picks=kept)
    if re.search(r"\{[a-z]{1,16}\}", text or "") or any(isinstance(p, dict) and re.search(r"\{[a-z]{1,16}\}", str(p.get("label") or ""))
                                                          for p in q.get("picks") or []):
        return None  # a name left to fill, such as an app that passed none: never braces on the page
    return dict(q, text=text) if text != q.get("text") else q


def plain(value):
    """A dataset's words as one plain line, or "" for anything that isn't words."""
    return " ".join(value.split()) if isinstance(value, str) else ""


def out_link(link, cls=""):
    """A link that leaves the page, {"href", "text"} (a find's source, a release note, a thread in Gmail, an empty
    state's way in, drawn as a button with cls "cta"): https to a named host, with no user info, port, space or hidden
    character, in at most 1,000 characters, its words plain and at most 80, else nothing. The kit's script opens it
    through Home's server in the person's own browser, never inside the pane, where Claude can read what a page shows."""
    if not isinstance(link, dict):
        return ""
    href, text = link.get("href"), plain(link.get("text"))
    if (not isinstance(href, str) or len(href) > 1000 or not text or len(text) > 80
            or not re.fullmatch(r"https://[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+([/?#][^\s\"'<>\\`]*)?", href)):
        return ""
    return '<a%s href="%s" data-open rel="noopener noreferrer">%s</a>' % (' class="%s"' % esc(cls) if cls else "", esc(href), esc(text))


def question(q, app_id, tag="", accent=None, words=None, ident=None, tint_app=None, saved=None):
    """One of Claude's questions, open or answered. A typed answer saves on Return, and a pick on its tap.

    q         a question from say.json: {"id", "kind", "text", "picks", "only", "max", "unit", "answer"}. A words
              question's `unit` ("km") is its field's own words: "km, then Return".
    words     what was typed, when this is the app's own page and it has it. Home never has it.
    tint_app  the app whose colour it wears, when that isn't the app that asks: on Goals' page, its goal's app.
    saved     what an answer shows beside Undo, for an app that keeps it straight away: else "Saved. Claude reads it tomorrow morning."
    """
    kind = q.get("kind") or "words"
    if kind not in ("words", "one", "multi"):
        raise KitError("a question's kind is words, one or multi, and %r isn't" % kind)
    key = ident or "%s-%s" % (app_id, q.get("id", ""))
    answer = q.get("answer") if isinstance(q.get("answer"), dict) else None
    cls, style = tint(tint_app or app_id, accent)
    undo = '<button type="button" class="undo" id="u-%s">Undo</button>' % esc(key)
    saved = esc(saved or ANSWER_KEPT.get(app_id) or "Saved. Claude reads it tomorrow morning.") + " " + undo
    head = '<p class="tag">%s</p>' % esc(tag) if tag else ""
    if kind == "words":
        try:
            most = max(1, min(WORDS_LONGEST, int(q.get("max") or 120)))
        except (TypeError, ValueError):
            most = 120
        unit = plain(q.get("unit"))
        unit = unit if unit and len(unit) <= 16 else ""
        hint = unit or "Your answer"  # Return still saves, and Save shows
        body = ('<label class="q" id="q-%s" for="a-%s">%s</label><div class="fld"%s><input type="text"%s id="a-%s" maxlength="%d" '
                'enterkeyhint="send" autocomplete="off" placeholder="%s">'
                '<button type="button" class="save">Save</button></div>'
                '<div class="ans" aria-live="polite"%s><p class="said">%s</p><p class="sv">%s</p></div>') % (  # said when it shows
            esc(key), esc(key), esc(q.get("text", "")), " hidden" if answer else "", ' class="u"' if unit else "", esc(key), most, esc(hint),
            "" if answer else " hidden", esc(words or ""), saved)
    else:
        picks = [p for p in q.get("picks") or [] if isinstance(p, dict) and p.get("id")]
        if not 2 <= len(picks) <= 8:
            raise KitError("a pick question has 2 to 8 picks, and %s has %d" % (q.get("id"), len(picks)))
        only = q.get("only") if kind == "multi" else None
        if isinstance(only, dict):  # say/v1: {"id", "label"} beside the picks, drawn as the last
            if isinstance(only.get("id"), str) and only["id"] and not any(p["id"] == only["id"] for p in picks):
                picks = picks + [{"id": only["id"], "label": only.get("label") if isinstance(only.get("label"), str) and only["label"].strip() else only["id"]}]
            only = only.get("id") if isinstance(only.get("id"), str) and only["id"] else None
        elif not isinstance(only, str) or not only:
            only = None  # an older page's own: one of its picks, by id
        picks = [p for p in picks if p["id"] != only] + [p for p in picks if p["id"] == only]
        if kind == "one":
            chosen = {answer.get("pick")} if answer else set()
            role, each = "radiogroup", 'role="radio" aria-checked="%s"'
        else:
            chosen = set(answer.get("picks") or []) if answer else set()
            role, each = "group", 'aria-pressed="%s"'
        chips = "".join('<button type="button" class="pk" id="p-%s-%s" %s data-pick="%s">%s</button>' % (
            esc(key), esc(p["id"]), each % ("true" if p["id"] in chosen else "false"), esc(p["id"]), esc(p.get("label", p["id"]))) for p in picks)
        body = ('<p class="q" id="q-%s">%s</p><div class="picks" role="%s" aria-labelledby="q-%s">%s</div>'
                '<p class="sv"%s>%s</p>') % (esc(key), esc(q.get("text", "")), role, esc(key), chips, "" if chosen else " hidden", saved)
    return '<div%s>%s%s<p class="msg" role="status"></p></div>' % (_attrs(
        " ".join(c for c in ("ask", cls) if c), style, role="group", aria_labelledby="q-" + key, data_app=app_id,
        data_q=q.get("id", ""), data_kind=kind, data_only=only if kind == "multi" else None, data_kept=app_id in SAYS_KEPT and kind == "words"), head, body)


def asks(items, note="", block="questions", own=True, hint="", m=False):
    """Claude asks: the one place for questions, at the foot of the page.

    items  the questions as drawn, each from question(). With none there's no Claude asks at all: a page with no
           question of its own draws none.
    m      the page's foot, on every page but Home: each question on one line with its field, and no note.
    """
    if not items:
        return ""
    title = '<h2 class="h%s" id="h-%s">Claude asks</h2>' % (" hh" if own else "", esc(block))
    if m:
        return '<section class="t asks m-asks" data-block="%s" aria-labelledby="h-%s">%s<div class="qs">%s</div></section>' % (
            esc(block), esc(block), title, "".join(items))
    n = max(2, min(3, len(items)))
    return ('<section class="t asks" data-block="%s" aria-labelledby="h-%s">%s<p class="note">%s</p>'
            '<div class="qs" style="--n:%d">%s</div></section>') % (
        esc(block), esc(block), title, esc(note or "Written from your goals and your last two weeks. Your answers shape tomorrow's page."),
        n, "".join(items))


def footer(built_at=None, last="", data_to=None, stale=False, privacy=False, lines=()):
    """The foot of every page, the one place that says how fresh it is: "Updated today at 7:41 am, with your data to
    Feb 6." The day is the build's own; the kit's script says it as the reader's today, yesterday or the day itself, so a
    page that hasn't been rebuilt never claims today. `data_to` is the day the page's data runs to; `stale` adds that
    today's read hasn't come in. Then Help and Privacy, each opening in the same tab. Where the records stay, in full,
    only on Home and Help (`privacy`). `last` is its very last quiet line: a page's own Remove. `lines`: quiet lines
    first, each its own (Help's and Privacy's two about Claude), so a page's foot is one card, not three."""
    when = ""
    if built_at is not None:
        # the data's own day, unless it's the build's own: "Updated today, with your data to today" says one thing twice
        more = ", with your data to %s" % day_words(data_to, built_at.date()) if data_to and data_to != built_at.date() else ""
        when = '<span data-updated="%s">Updated today at %s%s.%s</span>' % (
            built_at.date().isoformat(), esc(clock(built_at)), esc(more), " Today's read hasn't come in." if stale else "")
    first = "".join('<p class="via">%s</p>' % esc(t) for t in lines)
    return '<footer class="t foot">%s%s%s<span class="fl"><a href="/help/" target="_top">Help</a><a href="/privacy/" target="_top">Privacy</a></span>%s</footer>' % (
        first, '<p class="via">%s</p>' % esc(PRIVACY) if privacy else "", when, last)  # each its own line, as on every page


def _in(x, unit):
    """A figure on the plot's side: its sign when it's money, else the bare number."""
    unit = (unit or "").strip()
    return amount(x, unit) if unit and not any(ch.isalnum() for ch in unit) else num(x)


# The caption's widths at 13px as the Mac sets them, in px: how much of a plot's axis a label takes
_GLYPHS = dict(zip("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789$,.%: ", (
    7.0, 7.8, 7.1, 7.8, 7.3, 4.5, 7.8, 7.5, 3.1, 3.1, 6.9, 3.1, 11.2, 7.4, 7.5, 7.8, 7.8, 4.9, 6.5, 4.6, 7.4, 6.9, 9.9, 6.7,
    6.9, 6.9, 8.6, 8.4, 9.2, 9.3, 7.6, 7.3, 9.6, 9.5, 3.3, 6.8, 8.4, 7.2, 11.2, 9.5, 9.9, 8.1, 9.9, 8.3, 8.1, 8.1, 9.4, 8.6,
    12.4, 8.7, 8.4, 8.4) + (8.0,) * 11 + (3.7, 3.7, 11.9, 3.7, 4.0)))
TODAY_PX = 38  # "Today" on an axis, in its weight 600
WIDEST_AXIS = 1200  # wider than any plot drawn


def _axis_px(text):
    """About how wide an axis label is, in px, never under and at most 2.5 over: "Nov 2026" 60, "10 km by Mar 31" 104.
    A character not in the table counts as a wide capital."""
    return sum(_GLYPHS.get(c, 9.9) for c in text)


def _end_room(first, last, due=None, ends=False):
    """The narrowest axis, in px, on which a goal plot's end words `last` clear its start's day `first` by 6px on one
    row: at the right edge, or at the due day's line `due` (0 to 1), ending 8px short of it when `ends`, else centred
    on it. A phone's axis drops them to a row of their own only below that (G7)."""
    a, b = _axis_px(first) + 6, _axis_px(last)
    if due is None:
        return math.ceil(a + b)
    if ends:
        return math.ceil((a + b + 8) / max(due, 0.01))
    return math.ceil(max((a + b / 2) / max(due, 0.01), (b / 2) / max(1 - due, 0.01)))


def _today_room(t, first, last, due=None, ends=False, at_end=False):
    """The narrowest axis, in px, on which "Today" at t (0 to 1 across the plot), centred on its line or, `at_end`,
    ending there as a session picture's does, clears the start's day `first` at the left edge and the end's words
    `last` by 6px: at the right edge, or, for a goal that lands after its due day, at that day's line `due`, ending
    there when `ends`, else centred on it. None where no axis drawn gives it room: its line marks it alone."""
    gap = 6
    left, right = (TODAY_PX + 6, 0) if at_end else (TODAY_PX / 2, TODAY_PX / 2)  # how far Today reaches each side of its line
    rooms = [(_axis_px(first) + gap + left, t)]
    if due is None:
        rooms.append((_axis_px(last) + gap + right, 1 - t))
    else:
        w = _axis_px(last)
        reach = (w + 6, 0) if ends else (w / 2, w / 2)  # how far the end's words reach left and right of their line
        rooms += [(right, 1 - t), (reach[0] + gap + right, due - t) if t < due else (reach[1] + gap + left, t - due)]
    need = max(px / share if share > 0 else math.inf for px, share in rooms)
    return math.ceil(need) if need <= WIDEST_AXIS else None


def _key_room(room, side):
    """Today's room as a picture's key reads it, a length for its --room, so the key names Today wherever the axis can't
    and never where it can. In a focal card or Goals' card the key measures the page's width, and the axis sits in from
    it by the card's two sides, which the style takes off, and by the picture's side column and its 2px gap, which this
    adds: the column is its longest label `side` and the label's .5rem, 2.75rem at least, in rem so it grows with the
    page's root as the label does, and 1px more, so at no whole width do both close. No room on any axis: always."""
    if not room:
        return "99999px"
    return "calc(%dpx + %srem)" % (room + 3, _f(max(2.75, (math.ceil(_axis_px(side)) + 8) / 16.0)))


def goal_plot(reading, today):
    """The one full plot, the same for every goal, in its own numbers: time across from its start to its due day, and
    up its side the start, the midway and the target. Solid is what's done, dashed the plan, dotted where this pace
    gets to, its open dot at the end and its words at the key's end, where they never cross a line or the key. "" for
    a goal with no plot yet. A goal just started with nothing counted yet has its sentence in place of an empty plot
    (first_to_come)."""
    first = first_to_come(reading)
    if first:
        return m_cap(first)
    if reading["share"] is None or not reading["start"]:
        return ""
    a, d = day(reading["start"]["on"]), day(reading["by"])
    v0, target, unit = reading["start"]["value"], reading["target"], reading.get("unit")
    started = reading["state"] == "started"

    def share(v):
        return _clamp((v - v0) / (target - v0))
    lands = None if started else day(reading["lands"])
    ls = 1.0 if lands else share(reading["reaches"]) if reading["reaches"] is not None and not started else reading["share"]
    end = max(d, lands) if lands else d
    span = max(1, (end - a).days)

    def X(when):
        return _f(_clamp((when - a).days / span) * 100)

    def Y(part):
        return _f(100 - part * 100)
    tx, dx = X(min(today, end)), X(d)
    lx = X(lands) if lands else dx
    ly, ty = Y(ls), Y(reading["share"])
    late = float(dx) < 99.5
    inside = a < today < end  # "Today" only where it's on the plot: on its start or end, the day's own label says it
    tdy = '<i class="tdy" style="left:%s%%"></i>' % tx if inside else ""
    name, by = reading["text"], day_words(d, today)
    goal_end = "%s by %s" % (amount(target, unit), by)
    # Today's name shows where its axis has room for it beside the start's day and the end's words: the room rides on
    # it, and the kit's style closes it on a narrower axis, a phone's or a started plot's, where its line marks it alone
    room = _today_room(float(tx) / 100, day_words(a, today), goal_end, float(dx) / 100 if late else None,
                       float(dx) > 70) if inside else None
    now = '<span class="c now rm" style="left:%s%%;--room:%dpx">Today</span>' % (tx, room) if room else ""
    steps = [(day(p[0]), p[1]) for p in reading["points"] if isinstance(p, (list, tuple)) and len(p) == 2 and day(p[0]) and _is_number(p[1])]
    steps = [(w, v) for w, v in steps if a <= w <= today]
    if not steps or share(steps[-1][1]) != reading["share"]:
        steps.append((min(today, end), reading["value"]))
    path = "M0 100" + "".join("H%sV%s" % (X(w), Y(share(v))) for w, v in steps) + "H%s" % tx
    places = 0 if float(target).is_integer() and float(v0).is_integer() else 1  # a count reads whole: "4 swims"
    reach = target if lands else v0 + ls * (target - v0)
    landing = "%s by %s at this pace" % (amount(round(reach, places), unit), day_words(lands, today) if lands else by)
    plan_value = round(v0 + (reading["plan"] or 0) * (target - v0), places)
    label = "%s, from %s to %s, toward %s. %s so far, and you planned to be at %s by today. %s" % (
        name, day_words(a, today), by, reading["line"], reading.get("figure") or amount(reading["value"], unit),
        amount(plan_value, unit), "There's no pace yet." if started
        else "At this pace it gets to %s." % landing.replace(" at this pace", ""))
    # its side: the target, the midway and the start; a count's midway on a whole thing, its line with it (T14: "3",
    # never "2.5" on a goal of 5), and none where no whole number lies between
    mid_v = int(v0 + (target - v0) / 2 + 0.5) if places == 0 else round(v0 + (target - v0) / 2, 1)
    mid_y = Y(share(mid_v)) if mid_v not in (v0, target) else None
    grid = "M0 0H100" + ("M0 %sH100" % mid_y if mid_y is not None else "")
    labels = [_in(target, unit)] + ([_in(mid_v, unit)] if mid_y is not None else []) + [_in(v0, unit)]
    # where the axis has no room for Today's name (a goal days old, or a phone's axis), the key names its dot instead:
    # on the same room, with the side column the axis sits in by, so the key opens it wherever the axis closes the name
    dot = '<span class="kt" style="--room:%s"><i></i>Today</span>' % _key_room(room, max(labels, key=len)) if inside else ""
    side = ('<div class="yl" aria-hidden="true"><span class="ylw">%s</span><span style="top:0">%s</span>%s'  # the side as wide as its longest label
            '<span style="top:100%%">%s</span></div>') % (esc(max(labels, key=len)), esc(_in(target, unit)), '<span style="top:%s%%">%s</span>' % (mid_y, esc(_in(mid_v, unit))) if mid_y is not None else "",
                                                         esc(_in(v0, unit)))
    if started:
        return ('<figure class="pic" role="img" aria-label="%s">'
                '<p class="key" aria-hidden="true"><span><i></i>Done</span><span><i class="kn"></i>Where you planned to be</span>%s</p>%s'
                '<div class="plot" aria-hidden="true"><svg viewBox="0 0 100 100" preserveAspectRatio="none"><path class="ar" d="%sV100Z"/>'
                '<path class="gd" d="%s"/><path class="bs" d="M0 100H100"/><path class="pn" d="M0 100L%s 0"/><path class="hs" d="%s"/></svg>'
                '%s<i class="pt" style="left:%s%%;top:%s%%"></i></div>'
                '<p class="axl" aria-hidden="true"><span style="left:0">%s</span>%s'
                '<span style="right:0;--end:%dpx">%s</span></p></figure>') % (
            esc(label), dot, side, path, grid, dx, path, tdy, tx, ty, esc(day_words(a, today)), now,
            _end_room(day_words(a, today), goal_end), esc(goal_end))
    return ('<figure class="pic" role="img" aria-label="%s">'
            '<p class="key" aria-hidden="true"><span><i></i>Done</span><span><i class="kn"></i>Where you planned to be</span><span><i class="kp"></i>At this pace</span>'
            '%s<span class="kl">%s</span></p>%s'
            '<div class="plot" aria-hidden="true"><svg viewBox="0 0 100 100" preserveAspectRatio="none"><path class="ar" d="%sV100Z"/>'
            '<path class="gd" d="%s"/><path class="bs" d="M0 100H100"/><path class="pn" d="M0 100L%s 0"/>'
            '<path class="pc" d="M%s %sL%s %s"/><path class="hs" d="%s"/></svg>%s%s'
            '<i class="pt" style="left:%s%%;top:%s%%"></i><i class="pt land" style="left:%s%%;top:%s%%"></i></div>'
            '<p class="axl" aria-hidden="true"><span style="left:0">%s</span>%s'
            '<span %s>%s</span></p></figure>') % (
        esc(label), dot, esc(landing), side, path, grid, dx, tx, ty, lx, ly, path, '<i class="due" style="left:%s%%"></i>' % dx if late else "", tdy, tx, ty, lx, ly,
        esc(day_words(a, today)), now,
        # the due day's name at its line, ending there near the plot's edge rather than running past it
        ('class="%s" style="left:%s%%;--end:%dpx"' % ("e" if float(dx) > 70 else "c", dx,
                                                       _end_room(day_words(a, today), goal_end, float(dx) / 100, float(dx) > 70)))
        if late else 'style="right:0;--end:%dpx"' % _end_room(day_words(a, today), goal_end), esc(goal_end))


def _f(x):
    return ("%.2f" % x).rstrip("0").rstrip(".")


# ---------------------------------------------------------------------------------------------------------------
# Goals' own page: a stack of goal cards that open in place. The open goal is the page's focal card, and every other
# goal is a row. The kit's script opens a pressed row in place, and the address keeps it (?g=).

KEPT = "You update this"  # a goal no page counts: the person tells Claude where it stands, and the check-in asks
SEE_BEHIND = "See what's behind it"  # a counted goal's way to the page that counts it, which leads with it
SEE_SHOP = "See it in the Shop"  # a goal whose page isn't here: that page's own page in the Shop


def _saves(gid):
    """A save's attributes on the page: Goals' action with the goal fixed, and Undo."""
    return dict(data_app="goals", data_undo="undo", data_takes="change",
                data_fixed=json.dumps({"goal": gid}, separators=(",", ":")))


def _back(reading):
    return '<button type="button" class="tb"%s>Bring it back</button>' % _attrs(data_act="back", **_saves(reading["id"]))


def _goal_entry(ent, act, value, placeholder, maxlength, label, gid):
    """A line that opens in place of the row its button sits in (the kit's `.tb[data-edit]`): Return saves it through
    Goals' action, Cancel or Escape close it, and its saved line and Undo show under it. Its label names what it
    changes, so the action's name carries on once its button has made way for it."""
    return ('<div%s><div class="edit" hidden>%s'
            '<button type="button" class="lk" data-cancel>Cancel</button></div>%s</div>') % (
        _attrs("ent", id=ent, data_act=act, data_value=value, **_saves(gid)),
        field(ent + "-i", label, placeholder, maxlength=maxlength), saved_line(ent + "-u"))


def _date_entry(gid, today):
    """A missed goal's new date: a date field in place of its actions, from tomorrow, saved through Goals' set with the
    goal fixed, and Undo."""
    tomorrow = (today + _dt.timedelta(days=1)).isoformat()
    return ('<div%s><div class="edit" hidden>%s<button type="button" class="lk" data-cancel>Cancel</button></div>%s</div>') % (
        _attrs("ent", id="e-date-" + gid, data_act="set", data_field="by", data_value="", **_saves(gid)),
        field("e-date-%s-i" % gid, "New date", "", kind="date", low=tomorrow), saved_line("e-date-%s-u" % gid))


def no_plot(reading):
    """Why a goal has no plot yet, naming only what it still needs: "A goal's plot draws once it has a target and
    its first counted day."""
    return "A goal's plot draws once it has %s." % and_words(list(reading.get("missing") or []) + ["its first counted day"])


def _set_entry(gid, line):
    return _goal_entry("e-set-" + gid, "set", line, "Like '12 swims by Sep 1'", 80, "Target and date", gid)


def _why_entry(gid, why):
    return _goal_entry("e-why-" + gid, "because", why or "", "Why it matters to you", 120, "Why it matters",
                  gid)


def _status(reading):
    """A goal's status line, as its card and its row say it: Goals' reading's whole line, `said`, the number first and
    then the plain pace, with its next step while it's in hand; "Not counted yet." for a goal with no target or date
    that a page will count."""
    if reading["state"] == "new" and not reading["line"] and reading.get("app") not in (None, "goals"):
        return NOT_COUNTED
    said = reading.get("said") or reading["caption"]
    return " ".join(t for t in (said, reading.get("step", "") if reading["in_hand"] else "") if t)


def goal_where(reading):
    """Where a goal stands, as its card and its row say it: its status line, in normal weight, with no verdict word."""
    return esc(_status(reading))


FIRST_NUMBER = "Your first number shows here once you tell Claude how it went."
FIRST_COUNTED = "Your first numbers show here once %s reads them."


def first_to_come(reading):
    """What a goal just started says in place of an empty plot, or "". A goal Goals keeps by hand, with its target and
    date and no number told since it began: "Your first number shows here once you tell Claude how it went.", and so
    before Goals' first run too. A goal a page counts that has counted nothing since it began: "Your first numbers
    show here once Wellbeing reads them." """
    if reading["state"] != "started" or reading.get("missing"):
        return ""
    if reading.get("app") == "goals":
        return "" if reading.get("points") else FIRST_NUMBER
    start = (reading.get("start") or {}).get("value")
    counted = [p[1] for p in reading.get("points") or [] if isinstance(p, (list, tuple)) and len(p) == 2]
    if reading.get("app") and reading.get("value") == start and all(v == start for v in counted):
        return FIRST_COUNTED % (reading.get("app_title") or reading["app"])
    return ""


def kept_by_hand(reading):
    """A goal no page counts: Goals keeps it, from what the person tells Claude, or it has no page at all."""
    return reading.get("app") in (None, "goals")


def goal_keeper(reading, source=""):
    """Who keeps a goal, in its open card's one line: (its symbol's name, the line). Kept by hand, with the day's
    check-in while it's under way, unless its status says that already; or the page that counts it, from where, with
    the way to what's behind it; while it isn't counted yet, what it waits on, unless its status says that already,
    with the way to it; or the page that can count it, from where, with the way to it in the Shop."""
    app, title = reading.get("app"), reading.get("app_title") or ""
    if kept_by_hand(reading):  # the check-in asks only about a goal still under way
        said = CHECKS_IN in (reading.get("caption") or "") or reading["state"] in ("done", "aside")
        return "pencil", esc(KEPT + "." if said else "%s. %s" % (KEPT, CHECKS_IN))
    symbol = app_icon(app)
    source = " ".join(str(source or "").split()).rstrip(".")
    where = ", from " + esc(source) if source else ""
    if not reading.get("installed"):  # a page that isn't here: its own page in the Shop
        return symbol, '<b>%s</b> can count it%s. <a href="/shop/?p=%s" target="_top">%s</a>' % (
            esc(title), where, esc(app), esc(SEE_SHOP))
    if reading["state"] == "new":  # what it waits on, once, and the way to it
        do = reading.get("do")
        href = page_link(do.get("link")) if isinstance(do, dict) and do.get("words") else None
        link = ' <a href="%s" target="_top">%s</a>' % (esc(href or "/%s/" % app), esc(do["words"] if href else "Open %s" % title))
        who = " ".join(str(reading.get("who") or "").split())
        if who and who not in _status(reading):  # its status doesn't say it: "Wellbeing counts it once it has a target."
            return symbol, esc(who) + link
        return symbol, 'Tracked by <b>%s</b>%s.%s' % (esc(title), where, link)
    return symbol, 'Tracked by <b>%s</b>%s. <a href="/%s/" target="_top">%s</a>' % (esc(title), where, esc(app), esc(SEE_BEHIND))


def told_hint(unit):
    """The number field's placeholder, a hint in its unit: "In km", "Amount" for a sum, or "A number"."""
    unit = (unit or "").strip()
    if not unit:
        return "A number"
    return "In %s" % unit if any(ch.isalnum() for ch in unit) else "Amount"


def _goal_tint(reading):
    return tint(reading["app"], reading["accent"]) if reading["app"] else ("", "--c:var(--goals)")


def goal_open(reading, today, shown=True, said=None, source=""):
    """One goal, open: the page's focal card. Its name and where it stands; the counting page's own words for why it
    stands there, one line ("3 km to 6 km since Nov 1, as you told Claude on Jan 16."); the one plot; what the
    person said last, "You said", with its day; who keeps it; for a goal kept by hand, a field that corrects
    today's number, since Today's question on Home is the day's one answer, and before its first number, what fills
    its plot; then its quiet actions, each its own button: "Change target or date", "Edit why", "Set aside" and "Mark
    done" in hand, "Bring it back" once ended. A missed goal's "Set a new date" stands in for the first."""
    gid = reading["id"]
    cls, style = _goal_tint(reading)
    parts = ['<div class="m-gh">%s<p class="m-gst">%s</p></div>' % (m_focal(reading["text"], "h2", "dn-" + gid), goal_where(reading))]
    why = " ".join(str(reading.get("why_pace") or "").split())
    if why and reading["state"] != "started":  # a why this soon can't mean much: a goal just started shows its date
        parts.append(m_line(why))
    plot = goal_plot(reading, today)  # or, just started with nothing counted yet, its sentence in place of one
    if plot:
        parts.append(plot)
    elif reading["in_hand"] and reading["state"] != "done":
        parts.append(m_cap(no_plot(reading)))
    under = []
    words = said.get("words") if isinstance(said, dict) else None
    if isinstance(words, str) and words.strip():
        when = day(said.get("on") or "")
        under.append(you_said(words.strip(), day_words(when, today) if when else ""))
    symbol, line = goal_keeper(reading, source)
    under.append('<p class="m-by">%s<span>%s</span></p>' % (icon(symbol), line))
    parts.append('<div class="m-under">%s</div>' % "".join(under))
    if reading["app"] == "goals" and reading["in_hand"] and reading["state"] != "done" and reading.get("target") is not None:
        told = "e-told-" + gid  # where a goal kept by hand stands, told on the page
        parts.append('<div%s>%s%s</div>' % (
            _attrs("ent told m-field", id=told, data_app="goals", data_act="progress", data_field="value", data_undo="undo",
                   data_takes="change", data_fixed=json.dumps({"goal": gid}, separators=(",", ":"))),
            # nothing to correct before its first number: then it's today's number, the first (day one)
            field(told + "-i", "Today's number" if first_to_come(reading) else "Correct today's number", told_hint(reading.get("unit")), maxlength=24,
                  aria="Today's number, corrected. Return saves it.", button="Save"),
            saved_line(told + "-u")))
    line = reading["line"]
    unset = not line and reading["state"] == "new"  # no target or date yet: its one move is to set them
    missed = reading["state"] == "missed" and reading["in_hand"]
    # by the goal's own status: a goal marked done stays in hand for seven days, and one that reached its target is
    # read as done while it's still active (the kit's read_goal gives `status`, as Goals' reading.py does)
    status = reading.get("status") or ("aside" if reading["state"] == "aside" else "active" if reading["in_hand"] else "done")
    acts, edits = [], ""
    if missed:  # its date has passed: a new date first, its field opening in place of the actions
        acts.append('<button type="button" class="tb" data-edit="e-date-%s">Set a new date</button>' % esc(gid))
        edits += _date_entry(gid, today)
    then = reading.get("then")
    if then and reading["in_hand"]:  # the counting page's one more move, through Goals' own action, with Undo
        acts.append('<button type="button" class="tb"%s>%s</button>' % (_attrs(
            data_act=then["act"], data_app="goals", data_undo="undo", data_takes="change",
            data_fixed=json.dumps(then["fields"], separators=(",", ":"))), esc(then["words"])))
    if status == "active" and unset:
        acts.append('<button type="button" class="tb" data-edit="e-set-%s">Set %s</button>' % (
            esc(gid), esc(and_words(reading.get("missing") or ["a target", "a date"]))))
        edits += _set_entry(gid, line)
    elif status == "active":
        if not missed:
            acts.append('<button type="button" class="tb" data-edit="e-set-%s">%s</button>' % (esc(gid), esc(
                "Change target or date" if line else "Set %s" % and_words(reading.get("missing") or ["a target", "a date"]))))
            edits += _set_entry(gid, line)
        acts.append('<button type="button" class="tb" data-edit="e-why-%s">Edit why</button>' % esc(gid))
        edits += _why_entry(gid, reading["why"])
        acts.append('<button type="button" class="tb"%s>Set aside</button>' % _attrs(data_act="aside", **_saves(gid)))
        acts.append('<button type="button" class="tb"%s>Mark done</button>' % _attrs(data_act="done", **_saves(gid)))
    else:  # done or set aside
        acts.append(_back(reading))
    parts.append('<div class="m-ga">%s</div>%s' % ("".join(acts), edits))
    return "<article%s>%s</article>" % (_attrs(("t m-goal " + cls).strip(), style, id="d-" + gid, data_goal=gid,
                                               aria_labelledby="dn-" + gid, hidden=not shown), "".join(parts))


def goal_closed(reading, shown=True):
    """One goal, closed: a row of 56 that opens it in place, with its name, where it stands, and who keeps it."""
    gid = reading["id"]
    cls, style = _goal_tint(reading)
    if kept_by_hand(reading):
        who = icon("pencil") + esc(KEPT)
    else:
        title = reading.get("app_title") or ""
        who = icon(app_icon(reading["app"])) + esc("Tracked by %s" % title if reading.get("installed") else title)
    return ('<button type="button"%s><span class="nm">%s</span><span class="rt"><span>%s</span><span class="who">%s</span>'
            '</span>%s</button>') % (_attrs(("t m-closed " + cls).strip(), style, data_goal=gid, aria_controls="d-" + gid,
                                           hidden=not shown), esc(reading["text"]), goal_where(reading), who, icon("chev", "ic ch"))


def ended_words(record):
    """The fold's row: "Set aside 1, done 2", "Set aside 1" or "Done 2"."""
    aside = sum(1 for r in record if r["state"] == "aside")
    done = len(record) - aside
    words = ", ".join(w for w in ("set aside %d" % aside if aside else "", "done %d" % done if done else "") if w)
    return capital(words)


def goals_stack(readings, record=(), today=None, selected=None, block="goals", said=None, sources=None):
    """Goals' page: every goal in hand a card, in the file's order, one of them open, the one picked (`selected`,
    else the first); each of the others a row that opens it in place. Under them, the fold with the goals done and set
    aside, the same way; then the strip that asks for another. With no goal at all, the first step alone, with what
    will show here. `said` is each goal's "You said", {"words", "on"}; `sources` each counting page's own words for
    where it counts from, by its id."""
    readings, record, said, sources = list(readings), list(record), said or {}, sources or {}
    if not readings and not record:  # day zero: the first step, and what shows here
        zero = '<article class="t m-goal m-zero"><h2 class="m-focal">%s</h2>%s%s</article>' % (
            esc(DAY_ZERO), say_lines([(PICK_ONE, "")]), m_cap(DAY_ZERO_ROWS))
        return '<section class="m-sec m-goals" data-block="%s" aria-label="Your goals">%s</section>' % (esc(block), zero)
    ids = [r["id"] for r in readings + record]
    if selected not in ids:
        selected = readings[0]["id"] if readings else None
    one = len(readings) == 1 and not record  # one goal in all, in hand, is always open: it has no row

    def pair(r):
        return (goal_open(r, today, shown=r["id"] == selected, said=said.get(r["id"]), source=sources.get(r["app"] or "", ""))
                + ("" if one else goal_closed(r, shown=r["id"] != selected)))

    out = [pair(r) for r in readings]
    if record:
        ended_id = "e-%s-ended" % block
        opened = selected in [r["id"] for r in record]
        out.append('<button type="button" class="t m-closed fold"%s><span class="nm">%s</span>%s</button>' % (
            _attrs(aria_expanded="true" if opened else "false", aria_controls=ended_id), esc(ended_words(record)), icon("chev", "ic ch")))
        out.append('<div%s>%s</div>' % (_attrs("m-ended", id=ended_id, hidden=not opened), "".join(pair(r) for r in record)))
    out.append(add_strip(SOMETHING_ELSE, "message"))
    return '<section class="m-sec m-goals" data-block="%s" aria-label="Your goals">%s</section>' % (esc(block), "".join(out))


def _something_else():
    """The line under goals in hand that asks for another, as Home's goals band draws it."""
    return '<p class="cl0" id="e-add">%s<span>%s</span></p>' % (icon("message"), esc(SOMETHING_ELSE))


def place_of(root):
    """The person's place, {"lat", "lon"}, from <root>/hydra/home/you.json's "place" ({"city", "lat", "lon"}), which
    Claude saves with their yes; None without one. Every page passes it to
    document(), so the sky follows the same sun on every page."""
    you = read_json(os.path.join(root, "hydra", "home", "you.json"), {}) if root else {}
    got = you.get("place") if isinstance(you, dict) else None
    if not isinstance(got, dict) or not _is_number(got.get("lat")) or not _is_number(got.get("lon")):
        return None
    if not (-90 <= got["lat"] <= 90 and -180 <= got["lon"] <= 180):
        return None
    return {"lat": got["lat"], "lon": got["lon"]}


# A page's first-open tip: one or two sentences at the top of its main, in the page's own words, what the page is for
# and the one thing to do there (most often, what to tell Claude). Its words are its header data's "tip", which the
# page may pick as it builds, else its stock layout.json's "tip". It shows on the page's first open, until it's closed
# with Got it or the page goes after it has been up five seconds, and is kept as the page's first-visit walkthrough,
# seen (POST /api/walkthrough, yours/settings.json's "walkthroughs"), under the main app's id for a main app's page,
# as its presses are. While it's up no other tip shows, and a page with a tip draws no first-visit hint.
OPEN_TIP_LONGEST = 160
OPEN_TIP_DONE = "Got it"


def open_tip(header=None, layout=None):
    """A page's first-open tip: its header data's "tip", else its stock layout.json's, as one plain run of words of at
    most 160 characters; "" for none."""
    for doc in (header, layout):
        said = plain(doc.get("tip")) if isinstance(doc, dict) else ""
        if 0 < len(said) <= OPEN_TIP_LONGEST:
            return said
    return ""


def open_tip_html(page, text):
    """The tip at the top of a page's main, for the kit's script, which keeps it seen under `page`, the id the page's
    first-visit walkthrough is kept by."""
    return ('<div class="t m-otip" role="note" data-otip="%s"><p>%s</p><button type="button" class="cta" data-otip-close>%s</button></div>'
            % (esc(page), esc(text), esc(OPEN_TIP_DONE)))


# Tips, not a tour. A page's own tips
# come from its column.json, "tips": [{"id", "block", "at", "text", "when"}], at most three: each one line on its part.
# The kit's script shows them one at a time, at most one a visit, each once, anchored to its part and closed with x;
# Home's server keeps what was seen (POST /api/tips/seen, yours/settings.json "tips"), and a seen tip isn't drawn again.
TIP_AT = ("block", "acts", "field", "drop")  # the block's heading, its first item's buttons, its add field, its drop place
TIP_WHEN = ("data", "first-visit", "day-2", "day-3", "after-review")
TIP_MOST = 3
TIP_LONGEST = 90
TIP_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")  # lowercase letters, digits and dashes


def tips_of(declared, seen=(), most=TIP_MOST, blocks=None):
    """A page's tips as its column.json declares them, the first `most`, those whole, in order, minus those seen:
    [{"id", "block", "at", "text", "when"}]. A tip's text is one plain line of at most 90 characters, and its block one
    the page has (`blocks`, when given)."""
    out = []
    for t in (declared if isinstance(declared, list) else [])[:most]:
        t = t if isinstance(t, dict) else {}
        tip = {"id": t.get("id"), "block": t.get("block"), "at": t.get("at") or "block", "text": plain(t.get("text")), "when": t.get("when") or "data"}
        whole = (isinstance(tip["id"], str) and TIP_ID.fullmatch(tip["id"]) and isinstance(tip["block"], str) and ID.fullmatch(tip["block"])
                 and (blocks is None or tip["block"] in blocks)
                 and tip["at"] in TIP_AT and tip["when"] in TIP_WHEN and 0 < len(tip["text"]) <= TIP_LONGEST)
        if whole and tip["id"] not in seen and all(x["id"] != tip["id"] for x in out):
            out.append(tip)
    return out


# A page's tour: its column.json's "tour", 1 to 5 steps, each one part of the page lit, the rest dimmed, with n of N,
# Back, Next and Done. It plays once, on the page's first open after the person's first session has had Home's own
# tour (the stage record's tour, or set_up), never inside another page's frame, and is kept per page as its first-visit
# walkthrough, seen (POST /api/walkthrough, yours/settings.json's "walkthroughs"), when it's done or closed; a page with
# a tour shows no first-open tip. Help's Show me around this page plays it again (?tour=1) and keeps nothing.
#   [{"block", "at", "title", "text", "else"}]: "block" one the stock layout has; "at" as a tip's (TIP_AT); "title" at
#   most 40 characters; "text" at most 160, which may hold {goal}, the person's newest goal in their words, shortened
#   as Goals shortens it, when "else" says it for no goal yet. Plain words: none of TOUR_WORDS.
TOUR_MOST = 5
TOUR_TITLE = 40
TOUR_TEXT = 160
TOUR_GOAL = "{goal}"
TOUR_GOAL_MOST = 32  # the goal's words in a step, as Goals shortens them: cut with an ellipsis past this
TOUR_WORDS = ("pane", "browser", "localhost", "stage", "hook", "plugin", "command")  # never in what the person reads
TOUR_BANNED = re.compile(r"(?i)\b(%s)s?\b" % "|".join(TOUR_WORDS))  # in any case or plural, so "staged" and "panel" pass
TOUR_KEYS = {"block", "at", "title", "text", "else"}
TOUR_DONE = "Done"


def tour_problems(declared, blocks=None):
    """What's wrong with a column.json's "tour", one line each; [] when it's whole or there's none: 1 to 5 steps, each
    {block, title, text} as words with at and else as they may and no other key; a block the stock layout has (blocks,
    when given); at of TIP_AT; a title of at most 40 characters and a text and else of at most 160, none empty and none
    saying a word of TOUR_BANNED; {goal} once at most, in the text alone, and then with an else. Not held to the
    tips' voice rules, so a tour's own lines stand as written."""
    if declared is None:
        return []
    if not isinstance(declared, list) or not 1 <= len(declared) <= TOUR_MOST:
        return ["a tour is a list of 1 to %d steps" % TOUR_MOST]
    out = []
    for i, t in enumerate(declared, 1):
        if not (isinstance(t, dict) and {"block", "title", "text"} <= set(t) <= TOUR_KEYS and all(isinstance(t[k], str) for k in t)):
            out.append("step %d: block, title and text as words, with at and else as it may" % i)
            continue
        if not ID.fullmatch(t["block"]) or (blocks is not None and t["block"] not in blocks):
            out.append("step %d: its block isn't one the layout has" % i)
        if "at" in t and t["at"] not in TIP_AT:
            out.append("step %d: at is one of %s" % (i, ", ".join(TIP_AT)))
        for key, most in (("title", TOUR_TITLE), ("text", TOUR_TEXT), ("else", TOUR_TEXT)):
            words = t.get(key)
            if words is None:
                continue
            if not words.strip() or len(words) > most:
                out.append("step %d: its %s is 1 to %d characters" % (i, key, most))
            said = TOUR_BANNED.search(words)
            if said:
                out.append("step %d: its %s says %r, which the person never reads" % (i, key, said.group(0)))
        if TOUR_GOAL in t["title"] or TOUR_GOAL in t.get("else", ""):
            out.append("step %d: {goal} goes in its text alone" % i)
        if t["text"].count(TOUR_GOAL) > 1:
            out.append("step %d: {goal} once at most" % i)
        if TOUR_GOAL in t["text"] and not t.get("else"):
            out.append("step %d: a text with {goal} needs an else" % i)
    return out


def goal_short(text, most=TOUR_GOAL_MOST):
    """A goal's words within `most`, as Goals shortens them: cut with an ellipsis that never sits on their own stop."""
    text = plain(text)
    return text if len(text) <= most else text[:most - 1].rstrip(" .,;:") + "\u2026"


def tour_of(declared, goal=None, blocks=None):
    """A page's tour as it plays: [{"block", "at", "title", "text"}], [] when there's none or it isn't whole
    (tour_problems). goal: the person's newest goal's words, for {goal}; a step's else says it when there's none."""
    if not declared or tour_problems(declared, blocks):
        return []
    out = []
    for t in declared:
        text = plain(t["text"])
        if TOUR_GOAL in text:
            text = text.replace(TOUR_GOAL, "\u201c%s\u201d" % goal_short(goal)) if plain(goal) else plain(t["else"])
        out.append({"block": t["block"], "at": t.get("at") or "block", "title": plain(t["title"]), "text": text})
    return out


def tour_html(page, steps, due):
    """The tour's steps, for the kit's script, which plays them (or not) and keeps them seen under `page`: drawn hidden,
    with data-due while it's still to play, and always, so Help's ?tour=1 can play it again."""
    if not steps:
        return ""
    return '<ol class="m-tour" hidden data-tour="%s"%s>%s</ol>' % (esc(page), " data-due" if due else "", "".join(
        '<li data-block="%s" data-at="%s" data-title="%s">%s</li>' % (esc(t["block"]), esc(t["at"]), esc(t["title"]), esc(t["text"]))
        for t in steps))


def first_toured(root):
    """Whether the person's first session has had Home's own tour, done or skipped, or is over: page tours wait till
    then, so a page opened during the first run says nothing of its own. Read from <root>/hydra/panel/stages.json."""
    doc = read_json(os.path.join(root, "hydra", "panel", "stages.json"), {}) if root else {}
    return isinstance(doc, dict) and any(isinstance(doc.get(k), dict) for k in ("tour", "set_up"))


def installed_on(root):
    """The day Hydra-OS was set up on this Mac, from <root>/hydra/config.json's installed_at, or None."""
    cfg = read_json(os.path.join(root, "hydra", "config.json"), {}) if root else {}
    at = moment(cfg.get("installed_at")) if isinstance(cfg, dict) else None
    return at.date() if at else None


def tip_due(tip, today, since=None, reviewed=False):
    """Whether a tip may show today: "day-2" from setup's second day and "day-3" from its third, "after-review" once a
    morning review has run, the others always. The kit's script holds a "data" tip until its block has data."""
    if tip["when"] in ("day-2", "day-3"):
        return since is not None and (today - since).days >= (1 if tip["when"] == "day-2" else 2)
    return reviewed if tip["when"] == "after-review" else True


def tip_line(app_id, tip):
    """A page's one tip, as a line in the page beside its part, not a bubble over it: the first-open tip's own look, with
    Got it. Its room is there from the first paint, so nothing moves when it shows and nothing is covered."""
    return ('<div class="t m-otip m-tipl" role="note" data-tip="%s" data-app="%s" data-for="%s" data-when="%s"><p>%s</p>'
            '<button type="button" class="cta" data-tip-close>%s</button></div>') % (
        esc(tip["id"]), esc(app_id), esc(tip.get("block") or ""), esc(tip.get("when") or "data"), esc(tip["text"]),
        esc(tip.get("done") or "Got it"))


def after_block(markup, block, line):
    """markup with line put straight after the element that carries data-block="<block>", or None when none does."""
    m = re.search(r'<([a-z][a-z0-9]*)\b[^>]*\bdata-block="%s"' % re.escape(block), markup) if block else None
    if not m:
        return None
    depth = 0
    for t in re.finditer(r"<(/?)%s\b[^>]*>" % m.group(1), markup[m.start():]):
        depth += -1 if t.group(1) else 1
        if depth == 0:
            end = m.start() + t.end()
            return markup[:end] + line + markup[end:]
    return None


def with_tip(app_id, tips, markup):
    """The page's markup with its first tip due drawn in place: straight after its block, or at the top of main when its
    part isn't a block (the rail, the sky) or the block isn't drawn. None while the page's first-open tip is there: one
    at a time."""
    if not tips or 'class="t m-otip" role="note" data-otip' in markup:
        return markup
    line = tip_line(app_id, tips[0])
    placed = after_block(markup, tips[0].get("block") or "", line)
    if placed is not None:
        at = placed.index(line)
        for duo in re.finditer(r'<div class="duo"', placed[:at]):  # a half or a third: after its whole row, never in it
            depth, end = 0, None
            for t in re.finditer(r"<(/?)div\b[^>]*>", placed[duo.start():]):
                depth += -1 if t.group(1) else 1
                if depth == 0:
                    end = duo.start() + t.end()
                    break
            if end and end > at:
                rest = placed[:at] + placed[at + len(line):]
                end -= len(line)
                return rest[:end] + line + rest[end:]
        return placed
    m = re.search(r'<main\b[^>]*>\n?', markup)
    return markup[:m.end()] + line + "\n" + markup[m.end():] if m else markup


# The Shop: the main app's catalog of pages to add, each explained, with where it stands, and the buying path: no
# price until the catalog gives one, and "Get" only once a page has a checkout.
CATALOG = os.path.join(os.path.dirname(KIT), "home", "catalog.json")
SHOP_LINE = "Pages you can add to Hydra-OS."
SHOP_NONE = "Every page in the Shop is already in your rail."
SHOP_EMPTY = "No pages to add right now."  # while the catalog in force lists none for sale
SHOP_SEE = "See %s"  # a card's way to its own page, /shop/?p=<id>
SHOP_PARTS = ("What it needs", "Your privacy")  # what it needs, beside its one action; its privacy, under its highlights
SHOP_OPEN = "Open %s"  # a page's own Shop page, once it's in the rail: its one action
SHOP_WATCH = "Watch it: %d seconds"  # on its picture: its scene from the film, played only when pressed
SHOP_CONNECTS = "Connects: %s"  # what a page reads, on its tile and in its hero
# A page with no checkout yet: said plainly where its Get will be, with what happens next, and the key after it.
SHOP_SOON = ("Not available to add yet.", "Pages go on sale when Hydra-OS launches, and you'll get them right here. If you have a key, paste it below.")
SHOP_SOON_CARD = "Not available yet"  # on the Shop's list, in place of a price
SHOP_KEY = ("Have a key?", "A key comes with each page you buy. Paste it here to add the page.")  # the key's tile, the grid's last
SHOP_PRIVACY_MORE = "More in Privacy"  # under a page's privacy on its Shop page, when Privacy says more
HIGHLIGHTS_MOST, HIGHLIGHT_WORDS, HIGHLIGHT_CHARS = 3, (4, 12), (40, 120)  # a page's highlights, and the most words and characters in a title and in a line


KEY_LABEL = "Have a key? Paste it here."
# Under the foot's line, quiet and plain
SHOP_AI = ("Hydra-OS uses Claude, an AI. Its answers can be wrong.", "Hydra-OS isn't affiliated with or endorsed by Anthropic.")
KEY_HINT = "Your key"  # a paste adds its page at once; Return sends a typed one
SHOP_PICTURES = os.path.join(os.path.dirname(KIT), "home", "shop")  # each catalog page's picture, light and dark
HERO_SIZE = (450, 960)  # a page's own Shop page's: the same top of the page, and more of it, to fill its column
PICTURE_SIZE = (450, 312)  # as tests/shop_pictures.mjs makes them: the top of the page at 750 wide, at 0.6


def shop_price(page):
    """The catalog's price, in its own words ("$29, paid once"): one plain line of at most 40
    characters, never an address, else "" and the card shows none."""
    text = " ".join(str(page.get("price") or "").split()) if isinstance(page, dict) else ""
    return "" if len(text) > 40 or "://" in text or "www." in text else text


def shop_picture(page_id, title, hero=False):
    """The card's picture of the page, drawn from made-up data, in the theme that's showing:
    the main app's home/shop/<id>-light.webp and -dark.webp, served beside the Shop. `hero`: its own Shop page's taller
    one, <id>-hero-light.webp and -dark.webp, which fills the column beside its words; the card's while it has none.
    "" while it has neither."""
    name, size = ("%s-hero" % page_id, HERO_SIZE) if hero else (page_id, PICTURE_SIZE)
    if hero and not all(os.path.isfile(os.path.join(SHOP_PICTURES, "%s-%s.webp" % (name, t))) for t in ("light", "dark")):
        name, size = page_id, PICTURE_SIZE
    if not all(os.path.isfile(os.path.join(SHOP_PICTURES, "%s-%s.webp" % (name, t))) for t in ("light", "dark")):
        return ""
    # its own class: `.pic` is the goal plot's grid, which would draw this in a 2.75rem column
    return '<p class="spic">%s</p>' % "".join(
        '<img data-for="%s" src="/home/shop-%s-%s.webp" alt="%s" width="%d" height="%d" loading="%s" decoding="async">' % (
            t, esc(name), t, esc("%s's page, drawn from made-up data" % title), size[0], size[1], "eager" if size == HERO_SIZE else "lazy")
        for t in ("light", "dark"))
SHOP_STATE = {"in-rail": "In your rail", "needs-hydra": "Update Hydra-OS first."}  # and "<Page> <version> is ready"
_VERSION = re.compile(r"\d{1,4}(\.\d{1,4}){0,3}")
MAIN_VERSION = str((read_json(os.path.join(os.path.dirname(KIT), ".claude-plugin", "plugin.json"), {}) or {}).get("version") or "")


def _vt(version):
    """A version as a tuple of numbers, for comparing as the shop does (hydralib/shop.py); () for one that isn't."""
    return tuple(int(x) for x in version.split(".")) if isinstance(version, str) and _VERSION.fullmatch(version) else ()


def shown_version(version):
    """A version as the Shop says it: 1.2.0 as 1.2."""
    return re.sub(r"^(\d+\.\d+)\.0$", r"\1", str(version or ""))


def shop_doc(root=None):
    """The catalog in force: <root>/hydra/shop/catalog.json, the daily read's copy, when it's
    there and whole; otherwise the main app's own (catalog/v1)."""
    for path in ([os.path.join(root, "hydra", "shop", "catalog.json")] if root else []) + [CATALOG]:
        got = read_json(path, None)
        if isinstance(got, dict) and got.get("contract") == "catalog/v1" and isinstance(got.get("pages"), list):
            return got
    return {"contract": "catalog/v1", "pages": []}


def bought(root):
    """The pages added from the Shop, {id: version}, from <root>/hydra/shop/bought.json."""
    doc = read_json(os.path.join(root, "hydra", "shop", "bought.json"), {}) if root else {}
    pages = doc.get("pages") if isinstance(doc, dict) else None
    return {k: v["version"] for k, v in pages.items() if isinstance(v, dict) and _vt(v.get("version"))} if isinstance(pages, dict) else {}


def on_sale(page):
    """Whether the catalog in force lists a page for sale: its pack and its sha256 both given.
    A card goes in early with its buying fields empty, and until the signed catalog lists its pack it
    never shows: no card, no placeholder, and no Shop in the rail for it."""
    return isinstance(page, dict) and all(isinstance(page.get(k), str) and page[k].strip() for k in ("pack", "sha256"))


def catalog(apps, root=None, every=False):
    """The Shop's pages, from the catalog in force: those on sale (on_sale) that aren't installed, or with `every` all
    of those on sale. Each {"id", "title", "icon", "accent", "does", "for_goal", "fits", "reads", "needs", "version",
    "pack", "sha256", "checkout", "min_hydra"}. [] for a page built with no registry."""
    if apps is None:
        return []
    return [p for p in shop_doc(root)["pages"] if isinstance(p, dict) and isinstance(p.get("id"), str) and re.fullmatch(r"[a-z][a-z0-9-]{0,31}", p["id"])
            and (every or p["id"] not in apps) and all(isinstance(p.get(k), str) and p[k].strip() for k in ("title", "does", "reads", "needs"))
            and on_sale(p)]


def shop_state(page, installed, have, hydra=None):
    """Where a catalog page stands, as Home's server says it: "update" (a newer version of a
    page added from the Shop is ready), "in-rail" (added from the Shop, or installed with the rest), "needs-hydra"
    (Update Hydra-OS first), "not-ready" (no pack yet, so it isn't on sale and has no card) or "available". `have` is
    bought(root)."""
    hydra = MAIN_VERSION if hydra is None else hydra
    had = have.get(page["id"], "")
    if had and _vt(page.get("version")) > _vt(had):
        return "update"
    if had or page["id"] in installed:
        return "in-rail"
    if page.get("min_hydra") and _vt(hydra) and _vt(hydra) < _vt(page["min_hydra"]):
        return "needs-hydra"
    return "available" if page.get("pack") and page.get("sha256") else "not-ready"


def shop_open(apps, root=None):
    """Whether the rail shows the Shop: while a catalog page isn't in the rail, or while a newer version of one added
    from the Shop is ready, since its Update is there."""
    if apps is None:
        return False
    have = bought(root)
    return any(shop_state(p, apps, have) != "in-rail" for p in catalog(apps, root, every=True))


def _highlight(h):
    """(title, line) for a highlight that keeps the rules: a title of 4 words and 40 characters at most, and a line of
    12 words and 120 characters, as the core keeps them; else None."""
    title, line = (plain(h.get("title")), plain(h.get("line"))) if isinstance(h, dict) else ("", "")
    if (title and line and len(title.split()) <= HIGHLIGHT_WORDS[0] and len(line.split()) <= HIGHLIGHT_WORDS[1]
            and len(title) <= HIGHLIGHT_CHARS[0] and len(line) <= HIGHLIGHT_CHARS[1]):
        return title, line
    return None


def shop_scene(title):
    """A Shop page's scene from the film (kit/film/scenes/<its title>.json, film-scene/v1): (its id, its seconds), or
    None while it has none."""
    sid = re.sub(r"[^a-z0-9-]", "", str(title or "").lower())
    doc = read_json(os.path.join(KIT, "film", "scenes", "%s.json" % sid), None) if sid else None
    if not isinstance(doc, dict) or doc.get("contract") != "film-scene/v1" or doc.get("id") != sid:
        return None
    seconds = sum(s.get("len") for s in doc.get("shots") or [] if isinstance(s, dict) and isinstance(s.get("len"), (int, float)))
    return (sid, int(round(seconds))) if seconds else None


def shop_highlights(page):
    """A page's highlights, as its catalog card has them ("highlights": [{"title", "line", "tile"}], "tile" the tile or
    section of its page each is about), else as the main app's own card has them: [(title, line)], three at most, any
    that breaks the rules left out; [] for none."""
    got = page.get("highlights") if isinstance(page, dict) else None
    if not (isinstance(got, list) and any(_highlight(h) for h in got)):
        own = next((c for c in (read_json(CATALOG, {}) or {}).get("pages") or [] if isinstance(c, dict) and c.get("id") == (page or {}).get("id")), {})
        got = own.get("highlights") if isinstance(own.get("highlights"), list) else []
    return [h for h in map(_highlight, got) if h][:HIGHLIGHTS_MOST]


def _connects(p):
    """What a page reads, muted: "Connects: <its reads>", or "" for none."""
    reads = plain(p.get("reads"))
    return '<p class="via" data-reads>%s</p>' % esc(SHOP_CONNECTS % reads) if reads else ""


EMAIL = re.compile(r"[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+")
SHOP_REFUND = "Not right for you? Email %s within %d days for a full refund."  # under Get, with the catalog's support block
SHOP_QUESTIONS = ("Questions?", "Email %s.")  # Help's row, with the same block


def shop_support(root=None):
    """The catalog's support block, {"email", "refund_days"}: an address, and a refund window of 1 to 365 days; else
    None, and nothing says either."""
    got = shop_doc(root).get("support")
    email, days = (got.get("email"), got.get("refund_days")) if isinstance(got, dict) else (None, None)
    if not isinstance(email, str) or not EMAIL.fullmatch(email.strip()) or isinstance(days, bool) or not isinstance(days, int) or not 1 <= days <= 365:
        return None
    return {"email": email.strip(), "refund_days": days}


def _shop_card(p, readings, installed, have, pending):
    """What a card and its own page both say: what it does (in your own goal's words when one fits: a goal its page
    measures, or one in a unit it counts), where it stands, whether it's on sale (a checkout and a price both), its line,
    its price and its Set up."""
    units = p["fits"].get("units") if isinstance(p.get("fits"), dict) and isinstance(p["fits"].get("units"), list) else []
    fit = next((r for r in readings if r.get("app") == p["id"] or (r.get("unit") and r.get("unit") in units)), None)
    said = p.get("for_goal") if isinstance(p.get("for_goal"), str) and "{goal}" in p["for_goal"] else ""
    state = shop_state(p, installed, have)
    price = shop_price(p) if state == "available" else ""  # the catalog's; none once it's in the rail
    sale = bool(price) and str(p.get("checkout") or "").startswith("https://")
    price = price if sale else ""  # a price shows only where it can be paid
    return {"does": said.replace("{goal}", fit["text"]) if fit and said else p["does"], "state": state, "sale": sale, "cost": price,
            "line": SHOP_STATE.get(state) or ("%s %s is ready" % (p["title"], shown_version(p.get("version"))) if state == "update" else ""),
            "price": '<span class="price">%s</span>' % esc(price) if price else
                     '<span class="soon" data-soon%s>%s</span>' % ("" if state == "available" else " hidden", esc(SHOP_SOON_CARD)),
            "setup": ""}  # a page in the rail not yet set up: its one step is its own page's chip and Home's, nowhere else


def shop_page(p, readings, installed=(), have=None, pending=(), privacy=None, support=None):
    """A page's own Shop page, /shop/?p=<id>, hidden in the Shop's page until its script shows it in place of the list.
    Its hero, one surface: the picture large beside its name and where it stands, its promise (what it does), what it
    connects, and its one Get while it's on sale with a checkout and a price ("Get Finance for $15", the refund line
    under it with the catalog's `support` block), or its Update; with no checkout the Shop's key takes Get's place,
    moved there by its script into the hero's empty place for it. Under the hero, its highlights (shop_highlights),
    each its icon, title and line; then what it needs and your privacy side by side, in the page's own words:
    `privacy` is ([lines]) for it, else what it reads."""
    c = _shop_card(p, readings, installed, have or {}, pending)
    cls, style = tint(p["id"], p.get("accent"))
    told = [t for t in (privacy or ()) if isinstance(t, str) and t.strip()] or [p["reads"]]
    said = re.findall(r"[^.!?]+[.!?]+(?=\s|$)", told[0].strip()) or [told[0].strip()]
    brief, more = " ".join(x.strip() for x in said[:3]), len(told) > 1 or len(said) > 3  # its first paragraph, three sentences at most
    get = "Get %s for %s" % (p["title"], c["cost"]) if c["cost"] else "Get %s" % p["title"]
    refund = ('<p class="via" data-refund%s>%s</p>' % ("" if c["sale"] else " hidden", esc(SHOP_REFUND % (support["email"], support["refund_days"])))
              if support else "")
    mark = icon(p.get("icon") or "apps")
    shown = "".join('<article class="t shi"><h3>%s%s</h3><p>%s</p></article>' % (mark, esc(t), esc(line)) for t, line in shop_highlights(p))
    notes = '<section class="snotes"><article class="t"><h2 class="h">%s</h2>%s</article></section>' % (esc(SHOP_PARTS[1]), "<p>%s</p>%s" % (
        esc(brief), '<p><a href="/privacy/" target="_top">%s</a></p>' % esc(SHOP_PRIVACY_MORE) if more else ""))
    needs = '<p class="sneed"><b>%s</b> %s</p>' % (esc(SHOP_PARTS[0]), esc(p["needs"]))  # beside its one action, before the key
    picture, scene = shop_picture(p["id"], p["title"], hero=True), shop_scene(p["title"])
    if picture and scene:  # its scene plays over its picture, only when pressed
        picture = picture[:-len("</p>")] + '<button type="button" class="swt" data-film="%s" aria-label="%s">%s%s</button></p>' % (
            esc(scene[0]), esc("%s: %s" % (p["title"], SHOP_WATCH % scene[1])), icon("play"), esc(SHOP_WATCH % scene[1]))
    railed = c["state"] in ("in-rail", "update")
    return ('<section%s data-view="%s" hidden><article%s>%s<div class="sw"><header class="ch"><h2>%s%s</h2><span class="st" data-line>%s</span></header>'
            '<p class="say">%s</p>%s<p class="act0"><button type="button" class="cta" data-get%s>%s</button>'
            '<button type="button" class="cta" data-update%s>Update</button><a class="cta" href="/%s/" target="_top" data-go%s>%s</a></p>'
            '%s%s%s%s<div class="skin" data-keyslot%s></div>'
            '<p class="said" data-said role="status" aria-live="polite"></p></div></article>%s%s</section>') % (
        _attrs(" ".join(x for x in ("spg", cls) if x), style), esc(p["id"]),
        _attrs(" ".join(x for x in ("t", "sc", "sp1", cls) if x), style, id="p-" + p["id"], data_page=p["id"], data_title=p["title"],
               data_state=c["state"]),
        picture, mark, esc(p["title"]), esc(c["line"]), esc(c["does"]), _connects(p),
        "" if c["sale"] else " hidden", esc(get), "" if c["state"] == "update" else " hidden", esc(p["id"]), "" if railed else " hidden",
        esc(SHOP_OPEN % p["title"]), refund, c["setup"],
        '<p class="soon" data-soon%s><b>%s</b> %s</p>' % ("" if c["state"] == "available" and not c["sale"] else " hidden", esc(SHOP_SOON[0]), esc(SHOP_SOON[1])),
        needs, " hidden" if c["sale"] or railed else "",
        '<section class="shl3" aria-label="%s">%s</section>' % (esc("What %s does" % p["title"]), shown) if shown else "", notes)


def shop_body(pages, readings, installed=(), have=None, foot="", pending=(), privacy=None, support=None, lines_card=True):
    """The Shop page. Its header, then a grid of tiles, one per page on sale (on_sale): its picture across the top, its
    name and where it stands ("In your rail", "Finance 1.2 is ready", "Update Hydra-OS first."), its promise (what it
    does, shop_page's words), its highlights' titles, what it connects, muted, and at its foot its price, with a
    checkout, and See <Page>, which opens its own page (shop_page), where its one Get is; Update shows while a newer
    version is ready. The pages to add come first, in the catalog's order, then "Have a key? Paste it here." as the
    grid's last tile, then any with an update ready and those already in the rail, which the stylesheet draws as one
    slim row each. A page in the rail that hasn't run yet (`pending`, its ids) has "Set up <Page>", which hands Claude a
    `setup` request. Each page's own page follows, hidden, then the foot: the catalog's line and the two about Claude.
    Home's own script (home/shop.js) shows a page's own page for ?p=<id> and keeps each tile's state from Home's
    server. `have` is bought(root); `privacy` each page's privacy lines by its id; `support` the catalog's support
    block (shop_support). Returns (header, main)."""
    have = have or {}
    pages = [p for p in pages if on_sale(p)]  # a card with empty buying fields never shows
    head = ('<section data-block="header"><h1 class="crumb"><a href="/" target="_top">Home</a><i aria-hidden="true">/</i>'
            '<span>Shop</span></h1><p class="sub">%s</p></section>') % esc(
        SHOP_LINE if any(p["id"] not in installed and p["id"] not in have for p in pages) else SHOP_NONE if pages else SHOP_EMPTY)
    tiles, rows, own = "", "", ""
    last = {"update": 1, "in-rail": 2}  # sorted() keeps the catalog's order within each
    for p in sorted(pages, key=lambda p: last.get(shop_state(p, installed, have), 0)):
        c = _shop_card(p, readings, installed, have, pending)
        cls, style = tint(p["id"], p.get("accent"))
        see = "/shop/?p=%s" % p["id"]
        shown = shop_highlights(p)
        tile = ('<article%s>%s<header class="ch"><h2>%s<a href="%s" target="_top">%s</a></h2><span class="st" data-line>%s</span></header>'
                '<div class="sw"><p class="say">%s</p>%s%s<p class="act0">%s<a class="cta" href="%s" target="_top" data-see>%s</a>'
                '<button type="button" class="cta" data-update%s>Update</button></p>%s'
                '<p class="said" data-said role="status" aria-live="polite"></p></div></article>') % (
            _attrs(" ".join(x for x in ("t", "sc", cls) if x), style, id="s-" + p["id"], data_page=p["id"], data_title=p["title"], data_state=c["state"]),
            shop_picture(p["id"], p["title"]), icon(p.get("icon") or "apps"), esc(see), esc(p["title"]), esc(c["line"]), esc(c["does"]),
            '<ul class="shl">%s</ul>' % "".join("<li>%s</li>" % esc(t) for t, _ in shown) if shown else "", _connects(p), c["price"],
            esc(see), esc(SHOP_SEE % p["title"]), "" if c["state"] == "update" else " hidden", c["setup"])
        if c["state"] in last:
            rows += tile
        else:
            tiles += tile
        own += shop_page(p, readings, installed, have, pending, (privacy or {}).get(p["id"]), support)
    if not tiles + rows:
        return head, ""
    foot = foot.strip() if isinstance(foot, str) else ""
    key = ('<section class="t skey"><h2>%s%s</h2><p class="via">%s</p>%s<p class="said" id="shop-said" role="status" aria-live="polite"></p></section>') % (
        icon("key"), esc(SHOP_KEY[0]), esc(SHOP_KEY[1]), field("shop-key", KEY_HINT, "", maxlength=160, button=""))
    # its foot's lines: a card of their own, or (lines_card False) none here, for the page's one foot to hold (shop_lines)
    lines = '<section class="t sf">%s%s</section>' % ('<p class="via">%s</p>' % esc(foot) if foot else "", "".join('<p class="via">%s</p>' % esc(t) for t in SHOP_AI)) if lines_card else ""
    return head, '<section class="shop" data-block="shop" aria-label="Pages you can add">%s%s%s</section>\n%s\n%s' % (tiles, key, rows, own, lines)


def shop_lines(foot):
    """The Shop's quiet lines for its page's foot: the catalog's own line, then the two about Claude."""
    foot = " ".join(foot.split()) if isinstance(foot, str) else ""
    return ((foot,) if foot else ()) + SHOP_AI


BACKGROUND = ("learning", "research", "dreams")  # Research and Dreams work in the background: after the person's pages


def rail_apps(apps, root=None):
    """The installed apps the rail holds, after Home, in one fixed order: Goals, then the person's pages in the order of
    the main app's own catalog, then any page it doesn't sell in the kit's order of pages (APPS), then any other as the
    registry lists them, and last Research and Dreams (BACKGROUND), which work in the background. Every registry app
    but the main one; the order they were installed in never counts."""
    ids = [i for i, a in apps.items() if a.get("kind") != "main"]
    sold = [p.get("id") for p in (read_json(CATALOG, {}) or {}).get("pages") or [] if isinstance(p, dict)]
    order = list(APPS)
    return sorted(ids, key=lambda i: (i in BACKGROUND, BACKGROUND.index(i) if i in BACKGROUND else 0, i != "goals",
                                      sold.index(i) if i in sold else len(sold) + (order.index(i) if i in order else len(order)), ids.index(i)))


def rail(apps, current, root=None):
    """Every page's own left rail, each page's symbol with its name under it, in its three quiet groups: Home, Goals and
    the person's pages; then Research and Dreams, after a hairline; then the Shop, always, and Help at its foot
    (rail_apps). Each opens its own page in the same tab, the current one marked, by the registry's titles. On a phone
    the rail is the bar at the window's foot (phone_bar).

    apps     the registry's apps by id (registry_apps), or None for a page built with no root, which has no rail.
    current  "home", "shop", or the id of the app whose page it is.
    root     the Hydra-OS folder, for the catalog in force and what was added from the Shop.
    """
    if apps is None:
        return ""
    ids = rail_apps(apps, root)
    links = [_rail_link("/", "home", "Home", current == "home")]
    for n, app_id in enumerate(ids):
        if app_id in BACKGROUND and (n == 0 or ids[n - 1] not in BACKGROUND):
            links.append('<i class="sep" aria-hidden="true"></i>')
        entry = apps[app_id]
        cls, style = tint(app_id, entry.get("accent"))
        links.append(_rail_link("/%s/" % app_id, app_icon(app_id, entry.get("icon")), _title_of(app_id, entry), current == app_id, cls, style))
    links.append(_rail_link("/shop/", "store", "Shop", current == "shop", "shop"))  # the Shop, always, set apart at the rail's foot
    links.append(_rail_link("/help/", "help", "Help", current == "help", "help"))  # Help, the ? at the rail's very foot, on every page
    return ('<div class="rail"><nav class="nav" aria-label="Your pages"><div class="mark"><img src="/kit/logo/favicon.svg" alt="" width="24" height="24">'
            '<span class="lbl">Hydra-OS</span></div>%s</nav></div>%s') % ("".join(links), phone_bar(apps, ids, current, links))


def _title_of(app_id, entry):
    return entry.get("title") or app_id[:1].upper() + app_id[1:]


def _rail_link(href, symbol, label, on, cls="", style=""):
    return '<a href="%s" target="_top"%s>%s<span class="lbl">%s</span></a>' % (
        esc(href), _attrs(" ".join(c for c in (cls, "on" if on else "") if c), style, aria_current="page" if on else None), icon(symbol), esc(label))


def phone_bar(apps, ids, current, links):
    """The rail on a phone: a bar at the window's foot with Home, Goals, Research and More, which never changes as
    pages are added. More opens every page in a sheet over the bar, and a page that isn't in the bar marks it."""
    third = next((i for i in ids if i in ("learning", "research")), None)  # Research, which comes with Hydra-OS
    shown = [("home", "/", "home", "Home", "", "")] + [
        (i, "/%s/" % i, app_icon(i, apps[i].get("icon")), _title_of(i, apps[i])) + tint(i, apps[i].get("accent"))
        for i in (["goals"] if "goals" in ids else []) + ([third] if third else [])]
    more = current not in [s[0] for s in shown]
    items = "".join('<a href="%s" target="_top"%s>%s<span>%s</span></a>' % (
        esc(href), _attrs(" ".join(c for c in (cls, "on" if current == i else "") if c), style, aria_current="page" if current == i else None),
        icon(symbol, ""), esc(label)) for i, href, symbol, label, cls, style in shown)
    items += '<a href="#m-all"%s>%s<span>More</span></a>' % (_attrs("on" if more else ""), icon("apps", ""))
    return ('<nav class="m-bar" aria-label="Your pages, on a phone" style="--n:%d">%s</nav>'
            '<div class="m-all" id="m-all" role="group" aria-label="Every page">%s<a class="m-x" href="#">Close</a></div>') % (
        len(shown) + 1, items, "".join(l for l in links if l.startswith(("<a ", '<i class="sep"'))))


def page_title(title):
    """A tab's title says where you are: "Goals · Hydra-OS"."""
    title = plain(title)
    return title + " · Hydra-OS" if title and not title.endswith("Hydra-OS") else title or "Hydra-OS"


def document(app_id, title, body, accent=205, built_at="", run="by-hand", as_of="", appearance="sun", place=None,
             contract="v4", styles=(), scripts=(), policy=POLICY, rail=""):
    """A whole page: the kit's head, the sky, the rail, the body, and the kit's
    script last.

    styles and scripts are extra files for a page that isn't an app's, which is Home's alone. rail is rail()'s markup.
    """
    try:
        hue = int(accent) % 360
    except (TypeError, ValueError):
        hue = 205
    where = ""
    if place and _is_number(place.get("lat")) and _is_number(place.get("lon")):
        where = ' data-lat="%s" data-lon="%s"' % (_f(place["lat"]), _f(place["lon"]))
    head = [
        "<!doctype html>",
        '<html lang="en" style="--hue:%d">' % hue,
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">',
        '<meta name="color-scheme" content="light dark">',
        '<meta http-equiv="Content-Security-Policy" content="%s">' % policy,
        '<meta name="referrer" content="no-referrer">',
        '<meta name="robots" content="noindex, nofollow">',
        '<meta name="page-contract" content="%s">' % esc(contract),
        '<meta name="pillar" content="%s">' % esc(app_id),
        '<meta name="built-at" content="%s">' % esc(built_at),
        '<meta name="run" content="%s">' % esc(run),
        '<meta name="as-of" content="%s">' % esc(as_of),
        "<title>%s</title>" % esc(page_title(title)),
        '<link rel="icon" href="/kit/logo/favicon.svg">',  # Hydra-OS's crest, in the tab
        '<link rel="alternate icon" href="/kit/logo/favicon.ico" sizes="16x16 32x32 48x48">',
        '<link rel="stylesheet" href="/kit/style.css">',
        '<script src="/kit/early.js"></script>',  # a page named by its address drawn as itself from the first paint
    ]
    head += ['<link rel="stylesheet" href="%s">' % esc(s) for s in styles]
    head.append("</head>")
    tail = ['<script src="/kit/app.js"></script>'] + ['<script src="%s"></script>' % esc(s) for s in scripts]
    return "\n".join(head) + '\n<body data-app="%s" data-appearance="%s"%s>\n' % (esc(app_id), esc(appearance), where) + (
        '<div class="sky" aria-hidden="true"><i class="stars"></i></div>\n%s<div class="wrap">\n%s\n</div>\n%s\n</body>\n</html>\n'
        % (rail + "\n" if rail else "", body, "\n".join(tail)))


# ---------------------------------------------------------------------------------------------------------------
# The parts every page draws with
#
# Home is today, Goals is the plan, each added page is one part of life in depth, and Research and Dreams work in the
# background. Each page leads with one focal card, the only place its 20px line sits. Claude's words wear Claude's small
# light mark, the person's words their own dark one, and a page's facts wear none. The parts' classes start with m-, so
# no older part is restyled by accident while pages move over to them.

# The seven layout rules, in numbers. The stylesheet holds them, and a page's checks can read them here.
RULES = {
    "grid": {"rail": 76, "side": 24, "side_on_a_phone": 16, "widest": 1200, "columns": 12, "between_columns": 16,
             "widths_at_1060": {"full": 936, "half": 460, "third": 301}, "halves_under": 900, "one_column_under": 600},
    "heights": {"strip": 56, "band": 112, "tile": 200, "focal_at_least": 160, "row": 56, "row_of_two_lines": 72},
    "focal": "One focal card a page, on the first screen. It holds the page's only 20px line.",
    "spacing": (4, 8, 12, 16, 24, 32, 48),
    "between": {"inside_a_card": 24, "inside_a_card_on_a_phone": 16, "cards": 16, "sections": 32, "heading_to_cards": 12},
    "text": {"greeting": 28, "focal": 20, "title": 17, "line": 15, "field": 16, "caption": 13},
    "limits": {"things_in_a_card": 4, "cards_in_a_row": 3, "rows_of_tiles_before_a_fold": 2, "sections": 5,
               "buttons_in_a_card": 1, "tile_line": 60, "because": 90, "asks": 3, "home_words_day_one": 120,
               "home_words_full": 220, "list_page_words": 150, "row_lines": 2},
    "sparse": ("One item shares its row with a dashed slot of the same height. No items is one strip that says what will "
               "show and how. Nothing stretches to fill a row."),
    "first_screen": (1060, 724),
}
LINE_MOST, BECAUSE_MOST = RULES["limits"]["tile_line"], RULES["limits"]["because"]
LEARNING = "Learning your usual: %d %s to go"  # a reading's line before it has its usual
# Words that keep their capital after a colon: names of days, months, pages and Claude, and "I".
NAMED = {"I", "Claude", "Hydra-OS", "Home", "Goals", "Research", "Dreams", "Journal", "Wellbeing", "Finance", "People", "Content",
         "Building", "Inbox", "Shop", "Help", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"} | set(FULL_MONTHS)


def after_colon(text):
    """A sentence as it reads after a colon, "Claude suggests: keep Sunday's run short.": its first letter small, unless
    its first word is a name (a day, a month, a page, Claude or "I") or has a capital inside, as "iPhone" has."""
    text = plain(text)
    first = re.split(r"[\s,.;:!?]", text, maxsplit=1)[0]
    if not first[:1].isupper() or re.split(r"['’]", first, maxsplit=1)[0] in NAMED or any(c.isupper() for c in first[1:]):  # "Sunday's", "I'd"
        return text
    return text[:1].lower() + text[1:]


def who(kind="Claude"):
    """Whose words these are: Claude's small light mark, "Claude", or the person's own dark one, "You" or "You said"."""
    return '<span class="m-who %s">%s</span>' % ("c" if kind == "Claude" else "y", esc(kind))


def says(verb, more=""):
    """The line over what Claude says: its mark, then its verb, "Claude suggests", "Claude asks, from tomorrow"."""
    return '<p class="m-says">%s%s%s</p>' % (who(), esc(verb), esc(more))


NOT_USEFUL = "Not useful"  # the quiet press after each of Claude's suggestions


def suggests(text, app=None, sid=None):
    """Claude's suggestion in one line, at a card's foot: "Claude suggests: lights out by 10:30 on Saturday.", then,
    given its page and its say.json id, its quiet "Not useful" (not_useful)."""
    return '<p class="m-sug">%ssuggests: %s%s</p>' % (who(), esc(after_colon(text)), " " + not_useful(app, sid) if app and sid else "")


def not_useful(app, sid):
    """The quiet "Not useful" after one of Claude's suggestions. The core keeps it, with Undo, the morning review
    suggests something else, and every page leaves that suggestion out (marked)."""
    return '<button type="button" class="lk nu"%s>%s</button>' % (_attrs(
        data_app="hydra", data_act="not-useful", data_fixed=json.dumps({"app": app, "id": sid}, separators=(",", ":")), data_undo="useful"),
        esc(NOT_USEFUL))


def today_pick(root):
    """Today on Home's own pick, {"suggest": (app, id) or None, "question": (app, id) or None}, from
    <root>/hydra/home/today.json, which Home writes at each build: a page leaves Today's question out of its Claude asks,
    so a day has one place to answer, and Today's suggestion off its tiles, so a suggestion shows in one place."""
    doc = read_json(os.path.join(root, "hydra", "home", "today.json"), {}) if root else {}
    out = {"suggest": None, "question": None}
    if isinstance(doc, dict) and doc.get("contract") == "today/v1":
        for k in out:
            v = doc.get(k)
            if isinstance(v, dict) and isinstance(v.get("app"), str) and isinstance(v.get("id"), str):
                out[k] = (v["app"], v["id"])
    return out


def lapsed(q, today):
    """Whether a question has lapsed by its `ends`, the day it stops asking by itself: from that day on. A say.json past
    its stale_after lapses all of its questions too, which the page and Home each know of their own."""
    ends = day(q["ends"]) if isinstance(q, dict) and isinstance(q.get("ends"), str) else None
    return bool(ends and today >= ends)


MARK_DAYS = 90  # a mark lasts this long; the core keeps the file to it


DID_IT = "I did it"  # beside Not useful on Today: the suggestion done, with Undo, and the review reads it


def did_it(app, sid):
    """The quiet "I did it" beside Not useful on Today: the core keeps it, with Undo, and Today shows the suggestion done
    until the next review."""
    return '<button type="button" class="lk dn"%s>%s</button>' % (_attrs(
        data_app="hydra", data_act="did-it", data_fixed=json.dumps({"app": app, "id": sid}, separators=(",", ":")), data_undo="not-done"),
        esc(DID_IT))


def done_marks(root, now=None):
    """The suggestions marked done, {(app, id, words): when}, from <root>/hydra/think/did-it.json (did-it/v1), the core's
    own file, read as not-useful.json is (marked)."""
    return marked(root, now, "did-it.json", "did-it/v1")


def marked(root, now=None, name="not-useful.json", contract="not-useful/v1"):
    """The suggestions marked Not useful in the last 90 days, {(app, id, words): when}, from
    <root>/hydra/think/not-useful.json, the core's own file, read as a plain file: {"contract": "not-useful/v1",
    "marks": [{"at", "app", "id", "text", "why"}]}. A suggestion stays out only when its page, its id and its words all
    match one (is_marked), since a page may give the same id to a different suggestion on another day."""
    doc = read_json(os.path.join(root, "hydra", "think", name), {}) if root else {}
    out = {}
    if not isinstance(doc, dict) or doc.get("contract") != contract:
        return out
    since = (now or _dt.datetime.now().astimezone()) - _dt.timedelta(days=MARK_DAYS)
    for m in doc.get("marks") or []:
        at = moment(m.get("at")) if isinstance(m, dict) else None
        if at and at >= since and isinstance(m.get("app"), str) and isinstance(m.get("id"), str) and plain(m.get("text")):
            key = (m["app"], m["id"], plain(m["text"]))
            out[key] = max(at, out[key]) if key in out else at
    return out


def is_marked(marks, app, sid, text):
    """When this suggestion, by its page, its id and its words, was marked Not useful, or None."""
    return marks.get((app, sid, plain(text))) if sid else None


def said_words(say, sid):
    """A suggestion's own words in its page's say.json, by its id, or "": the words the core keeps a mark with, which
    the page may draw otherwise ("I'd " left off, a title named)."""
    return next((plain(s.get("text")) for s in (say or {}).get("suggestions") or []
                 if isinstance(s, dict) and sid and s.get("id") == sid and plain(s.get("text"))), "") if isinstance(say, dict) else ""


def you_said(words, when=""):
    """The person's own words, as they said them: "You said", the words in quotes, then the day."""
    return '<p class="m-said">%s<span>“%s”</span>%s</p>' % (
        who("You said"), esc(plain(words)), '<span class="m-cap">%s</span>' % esc(when) if plain(when) else "")


def m_focal(text, tag="p", ident=""):
    """The page's one 20px line, in its focal card."""
    return '<%s class="m-focal"%s>%s</%s>' % (tag, ' id="%s"' % esc(ident) if ident else "", esc(text), tag)


def m_line(text):
    """A line or a because, at 15, quieter than the focal line."""
    return '<p class="m-line">%s</p>' % esc(text)


def m_cap(text="", link=None):
    """A caption, at 13: a day, a source, a note. With `link` ({"href", "text"}, out_link's) it leads with that link."""
    source, words = out_link(link), esc(plain(text))
    if source and words:  # a source and its day, the day on one line
        return '<p class="m-cap">%s · <span class="m-nw">%s</span></p>' % (source, words)
    return '<p class="m-cap">%s</p>' % (source or words) if source or words else ""


def slot(title, words):
    """A dashed slot, never filled: the place the next thing goes. In Home's band it sits beside one goal, as the way to
    the next one."""
    return '<p class="m-slot"><b>%s</b>%s</p>' % (esc(title), esc(words))


LIKE = re.compile(r"^(.*\blike) '([^']{2,60})'\.?$")  # "Tell Claude one, like 'Save $5,000 for a trip'."


def add_strip(words, symbol="message", app=None, go=None, say=None):
    """The dashed slot as one strip, 56 tall: where the next page or goal joins, in one line. `app` colours its symbol and
    its link. `go`, {"words", "href"}, is its one link, such as "See it in the Shop". `say` is a line to say to Claude,
    as a chip that copies it; a line that ends "like 'X'." gives its X as that chip, so the ask comes with words to copy."""
    cls, style = tint(app) if app else ("", "")
    like = LIKE.match(words or "") if not say else None
    if like:
        words, say = like.group(1), like.group(2)
    link = '<a class="m-go" href="%s" target="_top">%s%s</a>' % (esc(go["href"]), esc(go["words"]), icon("to")) if isinstance(go, dict) and go.get("words") else ""
    chip = ('%s<span class="cpd" role="status" aria-live="polite" data-ok="%s" data-no="%s"></span>' % (
        copy_chip(say), esc(COPIED[0]), esc(COPIED[1]))) if plain(say) else ""
    return '<p%s><span>%s%s%s</span>%s</p>' % (_attrs(" ".join(c for c in ("t add m-strip", cls) if c), style), icon(symbol), esc(words),
                                               " " + chip if chip else "", link)


def add_tile(title, words, href):
    """The dashed place where the next page joins, a tile's size: its plus, its name and how."""
    return '<a class="t add m-add" href="%s" target="_top">%s<b>%s</b><span class="how">%s</span></a>' % (
        esc(href), icon("plus"), esc(title), esc(words))


def quiet_strips(lines):
    """Research's and Dreams' one quiet line each, 56 tall, under Home's tiles: what Research is looking into and what
    Dreams learned, each opening its page. A line is {"app", "symbol", "lead", "bold", "end", "page", "href"}: it reads
    lead, then bold, then end, and `page` names where it opens. Two share a row."""
    out = ""
    for ln in lines or []:
        cls, style = tint(ln.get("app"))
        out += '<a%s href="%s" target="_top">%s<span class="tx">%s<b>%s</b>%s</span><span class="pg">%s%s</span></a>' % (
            _attrs(" ".join(c for c in ("sp", cls) if c), style, data_eng=ln.get("app")), esc(ln.get("href", "")), icon(ln.get("symbol") or "apps"),
            esc(ln.get("lead", "")), esc(ln.get("bold", "")), esc(ln.get("end", "")), esc(ln.get("page", "")), icon("chev"))
    return '<div class="strip%s">%s</div>' % (" one" if len(lines) == 1 else "", out) if out else ""


def tile(app, title, symbol, finding, picture="", href="", foot="", whole=True, accent=None, **more):
    """A page's tile on Home, 200 tall: its name in its colour, one finding, one picture and one footer, no more. The
    whole tile opens the page. A tile with something of its own to press, a chart that takes the pointer or a button
    in its footer (whole=False), opens it by its name instead, so nothing pressable sits inside a link. `accent` is the
    registry's, for a page the kit has no colour of its own for. `more` are its own attributes, as _attrs takes them."""
    cls, style = tint(app, accent)
    attrs, href = _attrs(" ".join(c for c in ("t m-tile", cls) if c), style, data_app=app, **more), esc(href or "/%s/" % app)
    if whole:
        return '<a%s href="%s" target="_top"><h3 class="kh">%s%s</h3><p class="say">%s</p>%s%s</a>' % (
            attrs, href, icon(symbol), esc(title), esc(finding), picture, foot)
    return '<article%s><h3 class="kh">%s<a href="%s" target="_top">%s</a></h3><p class="say">%s</p>%s%s</article>' % (
        attrs, icon(symbol), href, esc(title), esc(finding), picture, foot)


def section(title, body, ident, own=True, label="", block=None):
    """A section: its name on its plate, 12 over its cards, which sit 16 apart. `own` names it in the page's colour, as
    every page but Home does. With no title, `label` names it for VoiceOver alone. `block` is its data-block."""
    mark = _attrs(data_block=block) if block else ""
    if not title:
        return '<section class="m-sec"%s aria-label="%s">%s</section>' % (mark, esc(label), body)
    return ('<section class="m-sec"%s aria-labelledby="h-%s"><div class="lane"><h2 class="h plate%s" id="h-%s">%s</h2></div>%s</section>'
            % (mark, esc(ident), " hh" if own else "", esc(ident), esc(title), body))


def tile_row(cards, n=None):
    """Cards in a row, sharing one height: three to a row, or `n` of them. From 720 to 899 they're halves, and under 720
    one column."""
    return '<div class="m-row"%s>%s</div>' % (' style="--n:%d"' % n if n else "", "".join(cards))


DID_TODAY = "Today: %s"  # a goal's step told today, under its line on Home's band


def band(readings, slot_html="", block="goals", landed=None, note="", note_tip=""):
    """Home's Goals band, 112 tall: each goal once, its name, one bar (only when there's something on it), then its
    status line. One goal shares its row with a dashed slot, `slot_html`; with none, the slot is the band's one strip.
    Each goal opens its place on Goals, and a goal a page counts names that page in data-by, for the tiles' ring. The
    goal `landed` names wears a soft ring once, and `note` is one quiet line right under the first goal, before the
    slot, kept as seen as the page goes, by its tip's id (`note_tip`)."""
    items = ""
    for r in readings:
        cls, style = _goal_style(r)
        classes = " ".join(c for c in ("g", "off" if r["state"] in ("behind", "missed") else "", "landed" if landed and r.get("id") == landed else "", cls) if c)
        mark = icon(app_icon(r["app"])) if r.get("app") and r["app"] != "goals" else ""  # the page that counts it, by its symbol too: never a colour alone (T15)
        did = '<span class="gdid">%s</span>' % esc(DID_TODAY % r["did"]) if r.get("did") else ""
        items += '<a%s href="/goals/?g=%s" target="_top"><span class="gn">%s%s</span>%s%s%s</a>' % (
            _attrs(classes, style, data_g=r["id"] if r.get("app") else None, data_by=r.get("app") or None), esc(r["id"]), mark, esc(r["text"]),
            goal_bar(r, tick=False) if has_track(r) else "", goal_status(r), did)  # no plan tick on Home's band
    one, zero = len(readings) == 1, not readings
    line = '<p class="m-landed"%s>%s</p>' % (' data-tip="%s"' % esc(note_tip) if note_tip else "", esc(note)) if plain(note) else ""
    return ('<section class="t gband m-band" data-block="%s" aria-labelledby="h-%s"><div class="gt"><h2 class="h" id="h-%s">Goals</h2></div>'
            '<div class="gl5%s"%s>%s%s%s</div></section>') % (
        esc(block), esc(block), esc(block), " one" if one else " zero" if zero else "",
        ' style="--n:%d;--n3:%d"' % (len(readings) if len(readings) <= 5 else (len(readings) + 1) // 2 if len(readings) <= 8 else 5,  # five a row at most
                                       2 if len(readings) == 4 else min(3, len(readings))) if len(readings) > 1 else "",  # narrower, rows of three or two, none left alone (H6)
        items, line, slot_html if one or zero else "")


def _nice(x):
    """A round top for a picture's side, at or over x: 1, 2, 2.5 or 5 times a power of ten."""
    if not x or x <= 0:
        return 1
    step = 10 ** _math_floor_log10(x)
    for m in (1, 2, 2.5, 5, 10):
        if x <= m * step:
            return m * step
    return 10 * step


def _math_floor_log10(x):
    n = 0
    while x >= 10:
        x, n = x / 10, n + 1
    while x < 1:
        x, n = x * 10, n - 1
    return n


def _side(x, unit):
    """A figure on a picture's side: a money amount of 10,000 or more in thousands ("$12k"), else as amount() says it."""
    unit = (unit or "").strip()
    if unit and not any(ch.isalnum() for ch in unit) and abs(x) >= 10000:
        return "%s%sk" % (unit, num(round(x / 1000.0, 1)))
    return amount(x, unit) if unit else num(x)


def _room(*labels):
    """The side's room: its longest label, unseen, so the column fits it and no label runs past the card ("5 workouts")."""
    return '<b class="ylw">%s</b>' % esc(max(labels, key=len))


def _months_on(d, k):
    """The first day of the month k months after d's."""
    m = d.month - 1 + k
    return _dt.date(d.year + m // 12, m % 12 + 1, 1)


def _month_words(d, today):
    """A month as a picture's axis says it: "Mar" in today's year, "Mar 2026" in another."""
    return MONTHS[d.month - 1] if d.year == today.year else "%s %d" % (MONTHS[d.month - 1], d.year)


def _axis(first, now, last, today_at):
    """A picture's axis: its first period, Today ending at its line while it's inside and the axis has room for it
    beside the two (_today_room; on a narrower one, a phone's or a short goal's, its line marks it alone), and its
    last."""
    room = _today_room(float(today_at) / 100, first, last, at_end=True) if now else None
    return ('<p class="axl" aria-hidden="true"><span style="left:0">%s</span>%s<span style="right:0">%s</span></p>' % (
        esc(first), '<span class="c now rm" style="left:%s%%;--room:%dpx">Today</span>' % (today_at, room) if room else "",
        esc(last)))


def sessions_picture(pic, today):
    """A page that counts sessions, such as runs, as Wellbeing's focal card draws them: a block a session, stacked from
    the foot, `per` planned to a week, for `n` calendar weeks, Monday to Sunday, from the one `start` is in. A session
    not taken is an empty outline in the attention tone, as in the finding's grid; a session done is solid, in the
    page's colour in the weeks the finding names (`lit`); a session still to come is dashed, as the kit draws a day that
    hasn't happened. There are no heights to read. Begun midweek, its first
    column runs from `start` to that Sunday: what was done there and nothing needed, its first day its label ("from Wed").
    A week off (`off`, one they told Claude they missed for a reason) needed nothing, so it draws no session not taken
    and none still to come: what was done there stands, never lit, in one quiet slot the height of the week, and the
    key names it last, only when one is drawn.

    pic  {"start": the goal's first day, "n": the weeks drawn, "per": planned a week, "weeks": the sessions in each
          week so far, "lit": weeks the finding names, "open": weeks with sessions still to come, this one included,
          "off": weeks off, "unit": "runs", "keys": [a session, one not taken, one still to come, a week off],
          "label": the picture in one sentence}"""
    start = day(pic.get("start"))
    try:
        n, per = int(pic.get("n")), int(pic.get("per"))
        weeks = [int(w) for w in pic.get("weeks") or []]
    except (TypeError, ValueError):
        raise KitError("a sessions picture has whole numbers for its weeks, its n and its per")
    if not start or not 1 <= per <= 14 or not 1 <= n <= 26 or len(weeks) > n:
        raise KitError("a sessions picture has its start, 1 to 14 a week and 1 to 26 weeks, its weeks no more than n")
    lit, still = set(pic.get("lit") or []), set(pic.get("open") or [])
    off = pic.get("off") if isinstance(pic.get("off"), list) else []
    off = {i for i in off if isinstance(i, int) and not isinstance(i, bool) and 0 <= i < n}  # a week drawn, by its place
    monday = start - _dt.timedelta(days=start.weekday())
    part = start != monday  # begun midweek: a part-week first
    cols = ""
    for i in range(n):
        if i in off:  # a week off: what was done, never lit, in its slot; nothing not taken and nothing to come
            cols += '<div class="m-bk off">%s</div>' % ("<i></i>" * (max(0, min(per, weeks[i])) if i < len(weeks) else 0))
            continue
        if i < len(weeks):
            done, a = max(0, min(per, weeks[i])), i in lit
            gap = "p" if i in still else "o a" if a else "o"
            cells = ("" if i == 0 and part else ('<i class="%s"></i>' % gap) * (per - done)) + ('<i class="a"></i>' if a else "<i></i>") * done
        else:
            cells = '<i class="p"></i>' * per
        cols += '<div class="m-bk">%s</div>' % cells
    end = monday + _dt.timedelta(days=7 * n - 1)
    at = _f(_clamp(((today - monday).days + 1) / (7.0 * n)) * 100)
    inside = start <= today < end
    given = [plain(k) for k in pic.get("keys") or []]
    keys = given[:3] or ["A session", "A session not taken", "Still to come"]
    keys += ["", "", ""][len(keys):]
    # a week off is named last, in its slot's own swatch, only when the picture draws one
    away = '<span><i class="k6"></i>%s</span>' % esc(given[3] if len(given) > 3 and given[3] else "A week off") if off else ""
    # the key's swatch for a session done wears what the done blocks wear: the page's colour when every one is in a
    # week the finding names, both colours when some are, grey when none is (a week off's are never lit)
    done = [i for i in range(len(weeks)) if weeks[i] > 0]
    lit_done = [i for i in done if i in lit and i not in off]
    swatch = "k1 a" if done and len(lit_done) == len(done) else "k1 mix" if lit_done else "k1"
    first, last = ("from %s" % WEEKDAYS[start.weekday()] if part else short_day(start)), short_day(end)
    room = _today_room(float(at) / 100, first, last, at_end=True) if inside else None
    # where the axis has no room for Today's name, the key names its line, as a goal's plot's key does (G5)
    now = '<span class="kt kl-l" style="--room:%s"><i></i>Today</span>' % _key_room(room, amount(per, plain(pic.get("unit")) or "sessions")) if inside else ""
    return ('<div class="m-runs"><figure class="pic bk" role="img" aria-label="%s"><p class="key" aria-hidden="true">'
            '<span><i class="%s"></i>%s</span><span><i class="k3"></i>%s</span><span><i class="k4"></i>%s</span>%s%s</p>'
            # its side names the planned count alone: its blocks stack from the floor, so a 0 there says nothing (the mirror pass)
            '<div class="yl" aria-hidden="true">%s<span style="top:0">%s</span></div>'
            '<div class="plot" aria-hidden="true"><svg viewBox="0 0 100 100" preserveAspectRatio="none"><path class="bs" d="M0 100H100"/></svg>'
            '<div class="m-bks" style="--n:%d;--per:%d">%s</div>%s</div>%s</figure></div>') % (
        esc(plain(pic.get("label")) or "Each week's sessions."), swatch, esc(keys[0]), esc(keys[1]), esc(keys[2]), away, now,
        _room(amount(per, plain(pic.get("unit")) or "sessions")), esc(amount(per, plain(pic.get("unit")) or "sessions")), n, per, cols, '<i class="tdy" style="left:%s%%"></i>' % at if inside else "",
        _axis(first, inside, last, at))


def columns_picture(pic, today):
    """Columns over months or weeks, in the page's own units, as Finance's focal card draws what was kept each month:
    each period done as a column, a dashed line at what's needed each period, and the periods still to come, this one
    included, as dashed outlines at the needed height, to the last one drawn (its lands month), with Today on the axis.
    By week, the columns are calendar weeks, Monday to Sunday; begun midweek, the first runs from `start` to that Sunday,
    with nothing needed there, and its first day is its label ("from Wed").

    pic  {"by": "month" or "week", "start": the first period's first day, "values": each period done so far, "n": the
          periods drawn, "need": the dashed line's value or None, "ahead": a height for each period still to come, this one
          first, at the person's own pace (a period past its end draws at need), "max": the side's top (optional), "unit":
          "$" or a word, "lit": the periods the line names, in the page's colour, "keys": [done, the line, still to come],
          "label"}"""
    by, start = pic.get("by") or "month", day(pic.get("start"))
    values = list(pic.get("values") or [])
    try:
        n = int(pic.get("n") or len(values))
    except (TypeError, ValueError):
        n = 0
    if by not in ("month", "week") or not start or not values or not len(values) <= n <= 36 or not all(_is_number(v) or v is None for v in values):
        raise KitError("a columns picture is by month or week, with its start, its values and 1 to 36 periods")
    need = pic.get("need") if _is_number(pic.get("need")) else None
    ahead = [a if _is_number(a) and a >= 0 else None for a in pic["ahead"]] if isinstance(pic.get("ahead"), list) else []
    unit = plain(pic.get("unit"))
    top = pic.get("max") if _is_number(pic.get("max")) and pic["max"] > 0 else _nice(
        max([v for v in values if _is_number(v)] + [need or 0] + [a for a in ahead if a is not None]) * 1.08)
    lit = set(pic.get("lit") or [])
    monday = start - _dt.timedelta(days=start.weekday())
    part = by == "week" and start != monday  # begun midweek: a part-week first, with nothing needed there
    cols = ""
    for i in range(n):
        if i < len(values):
            v = values[i]
            h = _clamp(v / top) if _is_number(v) else 0.0
            cols += '<div class="m-col"><i%s style="--h:%.3f"></i></div>' % (' class="a"' if i in lit else "", h)
        else:
            a = ahead[i - len(values)] if i - len(values) < len(ahead) else None
            cols += '<div class="m-col"><i class="p" style="--h:%.3f"></i></div>' % (_clamp(a / top) if a is not None else _clamp(need / top) if need else 0.0)
    if by == "month":
        first, ends = _months_on(start, 0), [_months_on(start, k) for k in range(n + 1)]
        last = ends[-1] - _dt.timedelta(days=1)
        here = next((k for k in range(n) if ends[k] <= today < ends[k + 1]), None)
        at = (here + ((today - ends[here]).days + 1) / float((ends[here + 1] - ends[here]).days)) / n if here is not None else None
        words = (_month_words(first, today), _month_words(ends[-2], today))
    else:
        last = monday + _dt.timedelta(days=7 * n - 1)
        at = ((today - monday).days + 1) / (7.0 * n) if start <= today <= last else None
        words = ("from %s" % WEEKDAYS[start.weekday()] if part else short_day(start), short_day(last - _dt.timedelta(days=6)))
    x = _f(_clamp(at) * 100) if at is not None else ""
    keys = [plain(k) for k in pic.get("keys") or []][:3] or ["Done", "Needed each period", "Still to come"]
    keys += ["", "", ""][len(keys):]
    # the key's swatch for what's done wears what the columns wear: the page's colour when every done one is lit
    done = [i for i in range(len(values)) if _is_number(values[i])]
    swatch = "k1 a" if done and all(i in lit for i in done) else "k1"
    room = _today_room(float(x) / 100, words[0], words[1], at_end=True) if x else None
    now = '<span class="kt kl-l" style="--room:%s"><i></i>Today</span>' % _key_room(room, max(_side(top, unit), _side(0, unit), key=len)) if x else ""  # named where the axis can't
    return ('<div class="m-runs"><figure class="pic bk cl" role="img" aria-label="%s"><p class="key" aria-hidden="true">'
            '<span><i class="%s"></i>%s</span>%s<span><i class="k4"></i>%s</span>%s</p>'
            '<div class="yl" aria-hidden="true">%s<span style="top:0">%s</span><span style="top:100%%">%s</span></div>'
            '<div class="plot" aria-hidden="true"><svg viewBox="0 0 100 100" preserveAspectRatio="none"><path class="bs" d="M0 100H100"/></svg>'
            '<div class="m-cols" style="--n:%d">%s</div>%s%s</div>%s</figure></div>') % (
        esc(plain(pic.get("label")) or "Each period, against what's needed."), swatch, esc(keys[0]),
        '<span><i class="k5"></i>%s</span>' % esc(keys[1]) if need else "", esc(keys[2]), now, _room(_side(top, unit), _side(0, unit)),
        esc(_side(top, unit)), esc(_side(0, unit)),
        n, cols, '<i class="m-need" style="bottom:%s%%%s"></i>' % (_f(_clamp(need / top) * 100), ";left:%s%%" % _f(100.0 / n) if part else "") if need else "",
        '<i class="tdy" style="left:%s%%"></i>' % x if x else "", _axis(words[0], bool(x), words[1], x))


NEW_CARD = "What shows here"  # a just-added page's focal card, before it has a name of its own
MARK_AT = 0.6  # where each row's own mark sits on an against picture's track: room past it for a row over its mark


def against_picture(pic):
    """Each thing against its own mark, as Finance's month draws its categories against their plan or their usual: a
    row each, largest first, at most nine: its name, a bar on a hairline with a tick at its mark, and its words. Each
    row is on its own scale, its tick at the same place on every row, so a bar reads how far along its mark it is.

    pic  {"rows": [{"label", "value", "mark", "words", "lit", "of": its whole, optional}], "key": what the tick is ("Where you'd be by today"), drawn
          once under the bars, "tone": "attention" when the lit bars are a problem, "label": the picture in one sentence}"""
    rows = [r for r in pic.get("rows") or [] if isinstance(r, dict) and plain(r.get("label")) and _is_number(r.get("value"))]
    if not 1 <= len(rows) <= 9:
        raise KitError("an against picture has one to nine rows, each its label and value")
    top = max([r["value"] for r in rows] + [r["mark"] for r in rows if _is_number(r.get("mark"))]) or 1
    out = ""
    for r in rows:
        # each row on its own scale, its mark at the same place on every row (F7): a bar reads how far along its own
        # mark it is, so a $60 plan isn't a sliver beside a $1,800 one; the words keep the amounts
        # with its whole ("of", a month's plan), its track ends there, or at what was spent past it, so the bar reads as
        # its words do ("$294 of $600") and its tick sits where it would be by today
        whole = r["of"] if _is_number(r.get("of")) and r["of"] > 0 else None
        own = _is_number(r.get("mark")) and r["mark"] > 0
        scale = max(whole, r["value"]) if whole else None
        x = r["mark"] / scale if whole and own else MARK_AT if own else r["mark"] / top if _is_number(r.get("mark")) else None
        w = r["value"] / scale if whole else r["value"] / r["mark"] * MARK_AT if own else r["value"] / top
        tick = '<i style="--x:%.3f"></i>' % _clamp(x) if x is not None else ""
        out += '<li><span class="nm">%s</span><span class="br"><b%s style="--w:%.3f"></b>%s</span><span class="m-cap">%s</span></li>' % (
            esc(plain(r["label"])), ' class="a"' if r.get("lit") else "", _clamp(w), tick, esc(plain(r.get("words"))))
    key = plain(pic.get("key"))
    return '<ul class="m-ag%s" role="img" aria-label="%s">%s</ul>%s' % (
        " at" if pic.get("tone") == "attention" else "", esc(plain(pic.get("label")) or "Each against its mark."), out,
        '<p class="m-agk" aria-hidden="true"><i></i>%s</p>' % esc(key) if key else "")


def plan_picture(pic):
    """The weeks ahead as a plan holds them, as Content's next videos: a row a calendar week from `start`, its Monday
    and the plan's next title, in order, and the weeks the plan doesn't reach as dashed, empty rows.

    pic  {"start": a Monday, "n": the weeks drawn, 1 to 12, "slots": the titles in order, at most n, each 1 to 60
          characters, "label": the picture in one sentence}"""
    start = day(pic.get("start"))
    try:
        n = int(pic.get("n"))
    except (TypeError, ValueError):
        n = 0
    slots = [plain(t) if isinstance(t, str) else "" for t in pic.get("slots") or []]
    if not start or start.weekday() != 0 or not 1 <= n <= 12 or len(slots) > n or any(not t or len(t) > 60 for t in slots):
        raise KitError("a plan picture starts on a Monday, draws 1 to 12 weeks, and has at most that many titles of 1 to 60 characters")
    rows = "".join('<li%s><span class="d">%s</span>%s</li>' % (
        "" if k < len(slots) else ' class="p"', esc(short_day(start + _dt.timedelta(days=7 * k))),
        '<span class="w">%s</span>' % esc(slots[k]) if k < len(slots) else '<i aria-hidden="true"></i><span class="vh">Nothing planned yet</span>')
        for k in range(n))
    return '<ol class="m-plan" aria-label="%s">%s</ol>' % (esc(plain(pic.get("label")) or "The weeks ahead."), rows)


def grid14(g, today=None):
    """Two kinds on the same fourteen days, a row each, in the kit's dots (Wellbeing's sleep before its runs): a filled
    dot is a yes, one in the page's colour what the finding names, and an outline a session not taken.

    g  {"rows": [[its name, 14 marks]], "to": the last day, "key": the outline's words, "label": the picture in one
        sentence}. A mark is "." for a no, "y" a yes, "a" a yes the finding names, "o" a session not taken."""
    rows = [r for r in g.get("rows") or [] if isinstance(r, (list, tuple)) and len(r) == 2]
    if not 1 <= len(rows) <= 3 or any(len(str(r[1])) != 14 for r in rows):
        raise KitError("a two-kinds picture has one to three rows of 14 marks")
    last = day(g.get("to")) or today
    first = short_day(last - _dt.timedelta(days=13)) if last else ""
    end = "Today" if not last or not today or last == today else short_day(last)  # both ends one form (K32)
    out = "".join('<div class="mr2"><span class="lb">%s</span><span class="dz">%s</span></div>' % (
        esc(plain(name)), "".join('<i%s></i>' % (' class="%s"' % m if m in "ayo" else "") for m in str(marks))) for name, marks in rows)
    key = '<span><i class="o"></i>%s</span>' % esc(plain(g.get("key"))) if plain(g.get("key")) else ""
    return ('<div class="m-g14"%s role="img" aria-label="%s">%s<p class="ax lb" aria-hidden="true"><span>%s</span><span class="ky">%s</span>'
            '<span>%s</span></p></div>') % (' data-tone="attention"' if g.get("tone") == "attention" else "", esc(plain(g.get("label")) or "The last 14 days."),
                                             out, esc(first), key, esc(end))


def week_strip(marks, label=""):
    """A row's last 26 weeks as a slim strip, a mark a week (People's): "y" a week in touch, "a" one the line names, "."
    none. It's read out as its `label`."""
    marks = str(marks or "")
    if len(marks) != 26:
        raise KitError("a week strip has 26 marks, and this one has %d" % len(marks))
    return '<span class="m-wk" role="img" aria-label="%s">%s</span>' % (
        esc(plain(label) or "The last 26 weeks."), "".join('<i%s></i>' % (' class="%s"' % m if m in "ya" else "") for m in marks))


def long_view(lv, today):
    """The long view: a row a kind, each row's sum at its end. By day, six weeks from `start`, a column a day under
    each week's first day; by month, `n` months from `start`, a column a month under its name.

    lv   {"by": "day", "week" or "month", "start": the first day (a Monday by day or week, any day of the first month by
          month), "n": the months, 3 to 12, or the weeks, 4 to 26, "label": the whole picture in one sentence, "rows":
          [{"name", "sum", "more", "kind", "marks" or "values", "lit", "min"}]}
    A row's `sum` is in bold and `more` after it. Its `kind` is "dots" (marks: "y" a yes, "a" a yes the finding names, "."
    a no, "x" no day to show), "ticks" (sessions: "y" one, "a" one the finding names, "o" one not taken, "." none) or
    "bars" (values, each a number or None, to the row's own largest, from its `min` when it has one, so a small move on a
    large figure shows; `lit` the ones in the page's colour). By week, a column a calendar week, every fourth named."""
    by, start = lv.get("by") or "day", day(lv.get("start"))
    rows = [r for r in lv.get("rows") or [] if isinstance(r, dict) and plain(r.get("name"))]
    if by not in ("day", "week", "month") or not start or not 1 <= len(rows) <= 5:
        raise KitError("a long view is by day, week or month, with its start and one to five rows")
    if by == "day":
        count, heads = 42, [short_day(start + _dt.timedelta(days=7 * k)) for k in range(6)]
    elif by == "week":
        try:
            count = int(lv.get("n") or 26)
        except (TypeError, ValueError):
            count = 0
        if start.weekday() != 0 or not 4 <= count <= 26:
            raise KitError("a long view by week starts on a Monday and has 4 to 26 weeks")
        heads = [short_day(start + _dt.timedelta(days=7 * k)) if k % 4 == 0 else "" for k in range(count)]
    else:
        try:
            count = int(lv.get("n") or 12)
        except (TypeError, ValueError):
            count = 0
        if not 3 <= count <= 12:
            raise KitError("a long view by month has 3 to 12 months")
        heads = [MONTHS[_months_on(start, k).month - 1] for k in range(count)]
    cls = {"dots": {"y": "y", "a": "a", "x": "x"}, "ticks": {"y": "", "a": "a", "o": "o"}}

    def marks_of(r):
        kind = r.get("kind") or "dots"
        if kind == "bars":
            vals = list(r.get("values") or [])
            if len(vals) != count:
                raise KitError("a long view's row has a value for each column, and %s has %d of %d" % (plain(r["name"]), len(vals), count))
            hi = max([v for v in vals if _is_number(v)] or [0]) or 1
            lo = r["min"] if _is_number(r.get("min")) and r["min"] < hi else 0
            lit = set(r.get("lit") or [])
            return kind, ['<i%s style="--h:%.3f"></i>' % (' class="a"' if i in lit else "", _clamp((v - lo) / float(hi - lo))) if _is_number(v) else '<i class="n"></i>'
                          for i, v in enumerate(vals)]
        if kind not in cls:
            raise KitError("a long view's row is dots, ticks or bars, and %s is %r" % (plain(r["name"]), kind))
        m = str(r.get("marks") or "")
        if len(m) != count:
            raise KitError("a long view's row has a mark for each column, and %s has %d of %d" % (plain(r["name"]), len(m), count))
        none = "n" if kind == "ticks" else ""
        return kind, ['<i%s></i>' % (' class="%s"' % cls[kind].get(c, none) if cls[kind].get(c, none) else "") for c in m]
    cols = "" if by == "day" else " mo" + (" wk" if by == "week" else "")
    groups = (lambda cells: "".join("<span>%s</span>" % "".join(cells[k * 7:(k + 1) * 7]) for k in range(6))) if by == "day" else \
        (lambda cells: "".join("<span>%s</span>" % c for c in cells))
    out = '<div class="m-ln hd" aria-hidden="true"><span></span><div class="m-days wkl%s"%s>%s</div><span></span></div>' % (
        cols, ' style="--n:%d"' % count if by != "day" else "", "".join("<span>%s</span>" % esc(h) for h in heads))
    for r in rows:
        kind, cells = marks_of(r)
        sm = "<b>%s</b>%s" % (esc(plain(r.get("sum"))), " " + esc(plain(r.get("more"))) if plain(r.get("more")) else "") if plain(r.get("sum")) else esc(plain(r.get("more")))
        out += '<div class="m-ln"><span class="nm">%s</span><div class="m-days%s%s" aria-hidden="true"%s>%s</div><span class="sm">%s</span></div>' % (
            esc(plain(r["name"])), " bars" if kind in ("ticks", "bars") else "", cols, ' style="--n:%d"' % count if by != "day" else "", groups(cells), sm)
    return '<div class="t m-lanes"%s role="group" aria-label="%s">%s</div>' % (
        ' data-tone="attention"' if lv.get("tone") == "attention" else "", esc(plain(lv.get("label")) or "The long view."), out)


# ---------------------------------------------------------------------------------------------------------------
# The block renderer: an app's page from its layout, its say.json and its datasets

def preview_of(root, app_id):
    """The layout Claude proposed for a page, waiting on Keep or Undo:
    <root>/hydra/panel/preview.json while it names this page, {"layout", "change", "blocks"}, else None. `hydra yours`
    writes it, and Home's server drops it on Keep, Undo or after 30 minutes."""
    doc = read_json(os.path.join(root, "hydra", "panel", "preview.json"), None) if root else None
    if not isinstance(doc, dict) or doc.get("app") != app_id or not isinstance(doc.get("layout"), dict):
        return None
    return {"layout": doc["layout"], "change": plain(doc.get("change")) or "This page has a new layout.",
            "blocks": [b for b in doc.get("blocks") or [] if isinstance(b, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", b)]}


def layout_bar(app_id, preview):
    """The layout-changed bar: the change in one line, then Keep and Undo. It belongs to no
    block, and sits at the foot of the window while the page is read; the kit's script outlines the changed blocks."""
    return ('<div class="t lbar" role="region" aria-label="This page\'s new layout" data-yours="%s" data-blocks="%s"><p class="lch">%s</p>'
            '<p class="act0"><button type="button" class="cta" data-yours-keep>Keep</button><button type="button" class="alt" data-yours-drop>Undo</button></p>'
            '<p class="said" role="status" aria-live="polite"></p></div>') % (esc(app_id), esc(" ".join(preview["blocks"])), esc(preview["change"]))


def lay_out(stock, yours=None):
    """The stock layout with the person's own laid over it: order, hidden, widths, titles and added blocks.

    A layout naming a block stock doesn't have falls back to stock for that block, but where stock's `was` names that
    block's new id, {"old-id": "new-id"}, the person's order, hidden, width and title follow it.
    Fixed blocks never move or hide.
    """
    blocks = [dict(b) for b in (stock or {}).get("blocks") or [] if isinstance(b, dict)]
    seen = set()
    for b in blocks:
        if not isinstance(b.get("id"), str) or not b["id"] or b["id"] in seen:
            raise KitError("every block has its own id, and %r is missing or used twice" % b.get("id"))
        if b.get("type") not in TYPES:
            raise KitError("the kit doesn't draw a %r block yet (%s). Ask Home to add it." % (b.get("type"), b["id"]))
        if b.get("width", "full") not in WIDTHS:
            raise KitError("a block's width is full, half or third, and %s has %r" % (b["id"], b.get("width")))
        seen.add(b["id"])
    for kind in FIXED:
        have = [b for b in blocks if b["type"] == kind]
        if len(have) > 1 or (kind in NEEDED and not have):
            raise KitError("a page has %s %s block, and this layout has %d" % ("one" if kind in NEEDED else "at most one", kind, len(have)))
        for b in have:
            b["fixed"] = True
    if not isinstance(yours, dict):
        return blocks
    was = (stock or {}).get("was") if isinstance((stock or {}).get("was"), dict) else {}
    if was:  # a release renamed a block: what the person set for its old id is the new id's
        here = {b["id"] for b in blocks}
        moved = lambda i: was[i] if isinstance(i, str) and i in was and i not in here and was[i] in here else i
        yours = dict(yours, order=[moved(i) for i in yours.get("order") or []], hidden=[moved(i) for i in yours.get("hidden") or []],
                     widths={moved(k): v for k, v in (yours.get("widths") or {}).items()} if isinstance(yours.get("widths"), dict) else {},
                     titles={moved(k): v for k, v in (yours.get("titles") or {}).items()} if isinstance(yours.get("titles"), dict) else {})
    for extra in yours.get("added") or []:
        if isinstance(extra, dict) and isinstance(extra.get("id"), str) and extra["id"] not in seen and extra.get("type") in TYPES \
                and extra["type"] not in FIXED and extra["type"] not in PAGE_ONLY and extra.get("width", "full") in WIDTHS:
            blocks.insert(max(i for i, b in enumerate(blocks) if b["type"] != "questions" and b["type"] != "connections") + 1, dict(extra))
            seen.add(extra["id"])
    hidden = set(yours.get("hidden") or [])
    widths, titles = yours.get("widths") or {}, yours.get("titles") or {}
    for b in blocks:
        if b.get("fixed"):
            continue
        if widths.get(b["id"]) in WIDTHS:
            b["width"] = widths[b["id"]]
        if isinstance(titles.get(b["id"]), str) and titles[b["id"]].strip():
            b["title"] = titles[b["id"]].strip()
    order = [i for i in yours.get("order") or [] if i in seen]
    movable = [b for b in blocks if not b.get("fixed") and b["id"] not in hidden]
    if order:
        place = {i: n for n, i in enumerate(order)}
        movable.sort(key=lambda b: (place.get(b["id"], len(place)), 0))
    by_type = {b["type"]: b for b in blocks if b.get("fixed")}
    return [b for b in (by_type.get("header"), by_type.get("goals")) if b] + movable + [b for b in (by_type.get("questions"), by_type.get("connections")) if b]


AGAIN_SLOT = "<!--kit:again-->"  # where Connections' drop place goes; no app's words can make it, since every one is escaped


class Page(object):
    """One app's page, drawn from its layout. html() gives the page and summary() what it says, from one pass.

    column    the app's column.json: its id, title, accent, home and actions.
    layout    its stock layout.json (layout/v1).
    say       its say.json, or None while it's just installed.
    data      its datasets by name, as page.py worked them out.
    root      <root>, for the registry, yours/ and the other apps' names. None draws without them.
    now       the build's moment, with its offset. run is the run's started_at, or "by-hand".
    answers   what was typed for each answered words question, by its id: the app's own, from its own record.
    move      the one thing the person must do for the app to work, in plain words, or "".
    yours     the person's own layout for this page, or None.
    """

    def __init__(self, column, layout, say=None, data=None, root=None, now=None, run="by-hand", answers=None, move="", yours=None,
                 names=None):
        self.column = column or {}
        self.names = names if isinstance(names, dict) else {}  # {"project": {id: words}}: Claude asks' {project} (fill_names)
        self.app = self.column.get("id") or ""
        # whose actions its presses are: its own, or for a main app's page (Dreams) the main app's, as its column says
        self.acts_app = self.column.get("acts_app") if isinstance(self.column.get("acts_app"), str) and self.column.get("acts_app") else self.app
        if not self.app:
            raise KitError("column.json has no id")
        self.title = self.column.get("title") or self.app.capitalize()
        self.home = self.column.get("home") if isinstance(self.column.get("home"), dict) else {}
        self.say = say if isinstance(say, dict) else None
        self.new = self.say is None
        self._dropped, self._again = False, ""  # a block's day-zero drop place drawn; Connections' drop place, once the readings are in
        self.data = data or {}
        if not self.new:  # only an example, of a block that waits for data: shown before the first run, never after
            self.data = {k: v for k, v in self.data.items() if not (isinstance(v, dict) and set(v) == {"example"})}
        self.root = root
        self.now = now or _dt.datetime.now().astimezone()
        self.today = self.now.date()
        self.run = run
        self.answers = answers or {}
        self.move = move or ""
        self.preview = preview_of(root, self.app)  # Claude's proposed layout, drawn until Keep or Undo
        self.blocks = lay_out(layout, self.preview["layout"] if self.preview else yours)
        self.apps = registry_apps(root) if root else {}
        self.sources = [s for s in (sources_of(root) if root else []) if s["app"] == self.app]
        self.settings = settings_of(root) if root else {"appearance": "sun", "phone": False, "suggestions": True, "review": None}
        self.layout = layout if isinstance(layout, dict) else {}  # its stock layout: its first-open tip's fallback words
        self.marked = marked(root, self.now) if root else {}  # the suggestions marked Not useful, left out everywhere
        self.today_pick = today_pick(root) if root else {"suggest": None, "question": None}  # Today's on Home, shown there alone
        after = moment(self.say.get("stale_after")) if self.say else None
        self.stale = bool(after and self.now > after)
        self.as_of = (self.say.get("as_of") if self.say else None) or self.now.isoformat(timespec="seconds")
        mine = None if self.app == "goals" else self.app  # Goals' own page is every goal; another app's band is the goals it measures
        self.goals = read_goals(root, self.today, mine, self.now) if root else {"goals": [], "record": [], "tally": ""}
        # whether the person has any goal in hand, anywhere: the band's line for a first goal is only for no goal at all
        self.any_goals = bool(self.goals["goals"] if not mine or not root else read_goals(root, self.today, None, self.now)["goals"])
        self._drawn = self._step = None
        self._focal_line = False  # a list card has drawn the page's one 20px line

    # What say.json gives a block

    def insight(self, block_id):
        """The block's conclusion line: the first insight that names it."""
        for i in (self.say or {}).get("insights") or []:
            if isinstance(i, dict) and i.get("block") == block_id and i.get("text"):
                return i
        return None

    def suggestions(self):
        """The suggestions that may show: none past stale_after, none with suggestions off, and none marked Not useful."""
        if self.new or self.stale or not self.settings["suggestions"]:
            return []
        return [s for s in self.say.get("suggestions") or [] if isinstance(s, dict) and s.get("text")
                and not is_marked(self.marked, self.app, s.get("id") if isinstance(s.get("id"), str) else "", s["text"])][:3]

    def _review_off(self):
        """Where a suggestion would show and none does, the line says how to turn the morning review on: never on day
        zero, and never once the data is stale."""
        return review_off(self.settings) and not self.new and not self.stale

    def _suggestion_for(self, block_id):
        if any(b["type"] == "suggestions" for b in self.blocks):
            return None
        ids = {i.get("id") for i in (self.say or {}).get("insights") or [] if isinstance(i, dict) and i.get("block") == block_id}
        return next((s for s in self.suggestions() if s.get("answers") in ids and not s.get("goal")), None)

    def _goal_text(self, goal_id):
        return next((r["text"] for r in self.goals["goals"] + self.goals["record"] if r["id"] == goal_id), "")

    def _block_title(self, block_id):
        return next((b.get("title", "") for b in self.blocks if b["id"] == block_id), "")

    # The blocks

    def _header(self, block, data):
        lines = []
        if isinstance(data.get("line"), str) and data["line"].strip():  # the page's own line, by how its goals stand
            lines.append(" ".join(data["line"].split()))
        # how fresh it is is the foot's to say, in one place (footer)
        do, why, label = "", "", None
        if self._setting_up():  # a page from the Shop not yet set up: its next step is its one ask, so its own move
            pass                 # waits (a page with no first read for another reason keeps its move: a sign-in ended)
        elif isinstance(self.move, dict) and isinstance(self.move.get("text"), str) and self.move["text"].strip():
            # every page leads here: the move, then its why as a quieter line; the
            # summary gets the move's label, never its words, which may hold what a summary can't (Inbox's subject)
            if not lines:
                label = plain(self.move.get("label"))
            lines.append(self.move["text"])
            why = plain(self.move.get("why"))
            href = page_link(self.move.get("link"), self.app)
            words = self._move_words(href) if href and href.startswith("#") else None
            if words:  # under the title, the move's one button: on Wellbeing's page, its drop place
                do = '<p class="hd-act"><a class="cta" href="%s">%s</a></p>' % (esc(href), esc(words))
        elif isinstance(self.move, str) and self.move:
            lines.append(self.move)
        if not lines and not self.new:  # with nothing of its own to say, the page's own line from its column (its Home
            # line), so every page with data has one under its name (K12); a page just added keeps its one way in alone
            home = self.column.get("home") if isinstance(self.column.get("home"), dict) else {}
            if plain(home.get("line")):
                lines.append(plain(home["line"]))
        out = ('<section class="m-hd" data-block="%s"><h1 class="crumb"><a href="/" target="_top">Home</a><i aria-hidden="true">/</i>'
               '<span>%s</span></h1>%s%s%s%s</section>') % (esc(block["id"]), esc(self.title), "".join('<p class="sub">%s</p>' % esc(t) for t in lines),
                                                             '<p class="sub swhy">%s</p>' % esc(why) if why else "", do,
                                                             "" if self._otip_words() else first_visit(data.get("hint"), "%s-page" % self.app, "sub hint"))
        return out, {"id": block["id"], "title": self.title, "says": label if label is not None else (lines[0] if lines else ""), "figures": [], "items": []}

    def _goals(self, block, data):
        """Goals' own page: every goal. The Goals band is Home's alone, so on any other page this block draws nothing: a
        page that counts a goal leads with it, broken down (_breakdown)."""
        if self.app == "goals":
            return self._stack(block, data)
        return "", None

    def _stack(self, block, data):
        """Goals' page: its stack (goals_stack), with the page data's `selected`, the goal it opens on; `said`, each
        goal's "You said"; and `from`, each counting page's own words for where it counts from."""
        hand, record = self.goals["goals"], self.goals["record"]
        rows = hand + record
        out = goals_stack(hand, record, self.today, selected=data.get("selected"), block=block["id"],
                          said=data.get("said") if isinstance(data.get("said"), dict) else None,
                          sources=data.get("from") if isinstance(data.get("from"), dict) else None)
        figures = [{"label": r["text"], "value": r.get("said") or r["caption"] if r["state"] != "new" else r["measured"]}
                   for r in rows]  # the status line, as the stack draws it
        return out, {"id": block["id"], "title": "Goals", "says": "", "figures": figures,  # no tally: the stack draws none
                     "items": [{"id": r["id"], "label": r["text"]} for r in rows]}

    def _lane(self, block):
        return '<div class="lane"><h2 class="h plate hh" id="h-%s">%s</h2></div>' % (esc(block["id"]), esc(block.get("title", "")))

    def _empty(self, data, symbol="apps", title=""):
        """A block's empty state: its own line on what shows there (T8: there's no "Nothing here yet." of the kit's own),
        else its name's."""
        empty = data.get("empty") if isinstance(data.get("empty"), dict) else {}
        action = drop = ""
        if empty.get("action") == "connect" and self.home.get("needs"):
            action = connect(self.app, self.home["needs"])
        elif empty.get("action") == "drop":  # the app's upload source, where it's wanted
            drop = self._drop_place(empty.get("drop") or "Drop your file here.", empty.get("hint"))
            self._dropped = True
        line = empty.get("line") or ("%s fills in once its first read is in." % plain(title) if plain(title) else "This fills in once its first read is in.")
        return empty_state(empty.get("icon") or symbol, line, action, empty.get("via", ""),
                           steps=empty.get("steps") or (), drop=drop, step=empty.get("step"), link=out_link(empty.get("link"), "cta"))

    def _drop_place(self, line, hint=None):
        source = upload_source(self.column)
        if source is None:
            raise KitError("a drop place needs an upload source in column.json, and %s has none" % self.app)
        return drop_place(self.app, source.get("accepts"), line, self.title, hint=hint)

    def _card(self, c, level=3, to=None):
        """One tile, 200 tall, of four things at most: its symbol and name, with today's figure when it has one; its one
        line; one picture; and one footer. Each tile is a place to land, `#c-<card id>`, so a suggestion's link opens the
        page on the tile it answers.

        c   {"id", "icon", "label", "value", "unit", "says": its line, "days": its 14 days (chart) or "grid": two kinds
             on the same 14 days (grid14), or "against": the category bars (against_picture), a card the row's width that
             grows to fit them, or "picture": a focal card's picture (_picture), and "foot": {"kind", "text", "id": a
             suggestion's say.json id, else the kit finds it by its words}, one footer: Claude's suggestion ("suggests"), a
             what-if in the page's voice ("whatif") or the because ("because"), never two; "learning": the days still to
             go before the reading has its usual, while it learns it. As a reading's card had them, "note", "move"
             ({"text", "why"}) and "acts" still draw.}
        to  the last of the 14 days, for a picture that doesn't say its own.
        A suggestion shows only while suggestions are on and the read isn't stale. While a reading learns its usual, its
        line says so, "Learning your usual: 5 days to go", and its days show with no usual and nothing lit: no comparison
        and no verdict."""
        fig = ('<p class="fig"><b>%s</b>%s</p>' % (esc(c.get("value", "")), '<span class="u">%s</span>' % esc(c["unit"]) if c.get("unit") else "")
               if c.get("value") not in (None, "") else "")
        pic, wide = "", False
        learning = c.get("learning") if isinstance(c.get("learning"), int) and not isinstance(c.get("learning"), bool) and c["learning"] > 0 else None
        if c.get("days"):  # a card with no days, as People's person, has no picture
            days = dict(c["days"])
            days.setdefault("to", to)
            if learning:  # no usual to read against yet, and nothing it could light
                days.pop("ref", None)
                days["lit"] = []
            pic = chart(days, to=self.today)
        elif isinstance(c.get("grid"), dict):
            g = dict(c["grid"])
            g.setdefault("to", to)
            pic = grid14(g, self.today)
        elif isinstance(c.get("against"), dict):  # the category bars against their pace: the card takes the row's width and grows to fit them
            pic, wide = against_picture(c["against"]), True
        elif isinstance(c.get("picture"), dict):  # a focal card's picture in a tile, as Content's plan
            pic = self._picture(c["picture"])
        foot = c.get("foot") if isinstance(c.get("foot"), dict) else {}
        kind, text = foot.get("kind"), plain(foot.get("text"))
        end = ""
        if kind == "suggests" and text and self.settings["suggestions"] and not self.stale:
            # its say.json id, given, or the suggestion's whose words these are: with it, its quiet Not useful
            sid = plain(foot.get("id")) or next((s["id"] for s in (self.say or {}).get("suggestions") or []
                                                 if isinstance(s, dict) and isinstance(s.get("id"), str) and plain(s.get("text")) == text), "")
            sid = sid if ID.fullmatch(sid) else ""
            if sid and (self.app, sid) == self.today_pick["suggest"]:  # Today shows it: here, the tile ends with its because
                end = '<p class="m-sug">%s</p>' % esc(plain(foot.get("because"))) if plain(foot.get("because")) else ""
            else:
                end = "" if is_marked(self.marked, self.app, sid, said_words(self.say, sid) or text) else suggests(text, self.app if sid else None, sid or None)
        elif kind in ("whatif", "because") and text:
            end = '<p class="m-sug">%s</p>' % esc(text)
        move = c.get("move") if isinstance(c.get("move"), dict) and isinstance(c["move"].get("text"), str) and c["move"]["text"].strip() else None
        why = move["why"].strip() if move and isinstance(move.get("why"), str) else ""
        mv = '<p class="mv"><b>%s</b>%s</p>' % (esc(move["text"].strip()), "<span>%s</span>" % esc(why) if why else "") if move else ""
        note = '<p class="lnote">%s</p>' % esc(plain(c.get("note"))) if plain(c.get("note")) else ""
        return ('<article class="t rd m-rd%s" id="c-%s" data-item="%s"><div class="rh"><h%d class="kh">%s%s</h%d>%s</div><p class="say">%s</p>%s%s%s%s%s</article>'
                % ((" mv" if end else "") + (" ag" if wide else ""), esc(c["id"]), esc(c["id"]), level, icon(c.get("icon") or "pulse"), esc(c.get("label", "")), level, fig,
                   esc(LEARNING % (learning, "day" if learning == 1 else "days") if learning else c.get("says", "")), note, pic, end, mv,
                   self._acts(c, card=True)))

    def _today(self, block, data):
        """The page's own readings: up to four tiles (_card), three to a row, or two and two."""
        bid = block["id"]
        cards = [c for c in data.get("cards") or [] if isinstance(c, dict) and c.get("id")]
        if self.new or not cards:
            body = '<div class="t e0">%s</div>' % self._empty(data, app_icon(self.app, self.column.get("icon")), block.get("title"))
            return ('<section class="m-sec" data-block="%s" aria-labelledby="h-%s">%s%s</section>' % (esc(bid), esc(bid), self._lane(block), body),
                    {"id": bid, "title": block.get("title", ""), "says": (data.get("empty") or {}).get("line", ""), "figures": [], "items": []})
        if len(cards) > 4:
            raise KitError("a today block shows at most four readings, and %s has %d" % (bid, len(cards)))
        figures = [{"label": c.get("label", ""), "value": "%s%s" % (c["value"], c.get("unit") or "")} for c in cards if c.get("value") not in (None, "")]
        moved = any(isinstance(c.get("move"), dict) and plain(c["move"].get("text")) for c in cards)
        lead = self.insight(bid)
        quiet = not moved and not self.suggestions() and self._review_off() and not any(b["type"] == "suggestions" for b in self.blocks)
        row = tile_row([self._card(c, to=data.get("to")) for c in cards], n=2 if len(cards) == 4 else len(cards) if len(cards) < 3 else None)
        return ('<section class="m-sec" data-block="%s" aria-labelledby="h-%s">%s%s%s</section>' % (
                    esc(bid), esc(bid), self._lane(block), row, '<p class="t nrv">%s %s</p>' % (esc(REVIEW_OFF), REVIEW_ON) if quiet else ""),
                {"id": bid, "title": block.get("title", ""), "says": lead["text"] if lead else cards[0].get("says", ""),
                 "figures": figures, "items": [{"id": c["id"], "label": c.get("label", "")} for c in cards]})

    def _entry(self, block, data, look=""):
        """A block's one entry field, from the action its layout names. With look "m", as the list card holds
        it: no visible label (its `label` names it for VoiceOver), and its `aside` beside it ("or tell Claude")."""
        name = block.get("entry")
        if not name:
            return ""
        action = next((a for a in self.column.get("actions") or [] if isinstance(a, dict) and a.get("name") == name), None)
        if action is None:
            raise KitError("block %s names the entry %r, which column.json doesn't declare" % (block["id"], name))
        words = (action.get("fields") or {}).get("words") or {}
        if words.get("kind") != "words":
            raise KitError("an entry's action has one words field, and %r has none" % name)
        about = data.get("entry") if isinstance(data.get("entry"), dict) else {}
        try:
            most = max(1, min(WORDS_LONGEST, int(words.get("max") or 120)))
        except (TypeError, ValueError):
            most = 120
        fixed = about.get("fixed") if isinstance(about.get("fixed"), dict) else {}
        ident = "e-" + block["id"]
        back = next((a for a in self.column.get("actions") or [] if isinstance(a, dict) and a.get("name") == action.get("undo")), None)
        takes = " ".join(sorted((back.get("fields") or {}).keys())) if back else ""
        if look == "m":
            aside = plain(about.get("aside"))
            return '<div class="ent m-entry"%s><div class="mf">%s</div>%s%s</div>' % (
                _attrs(id=ident, data_app=self.acts_app, data_act=name, data_undo=action.get("undo") or "", data_takes=takes,
                       data_fixed=json.dumps(fixed, separators=(",", ":"))),
                field(ident + "-i", plain(about.get("label")) or plain(about.get("placeholder")) or name.replace("-", " ").capitalize(),
                      "" if plain(about.get("placeholder")) == (plain(about.get("label")) or plain(about.get("placeholder"))) else about.get("placeholder") or "",
                      most, short=about.get("short") or "", label_cls="m-lab"),
                '<span class="m-cap">%s</span>' % esc(aside) if aside else "", saved_line(ident + "-u"))
        return '<div class="ent"%s><div class="mf">%s</div>%s</div>' % (
            _attrs(id=ident, data_app=self.acts_app, data_act=name, data_undo=action.get("undo") or "", data_takes=takes,
                   data_fixed=json.dumps(fixed, separators=(",", ":"))),
            field(ident + "-i", about.get("label") or name.replace("-", " ").capitalize(), about.get("placeholder") or "Say it in a line", most,
                  short=about.get("short") or ""),
            saved_line(ident + "-u"))

    def _section(self, block, data, body, items=(), figures=(), lead=None, live=False):
        """A section's frame: its title with what the engines brought, its entry, its finding, its picture, one caption.

        lead  the block's own first line, {"text", "why", "label"} (a list's), drawn in place of say.json's finding. The
              summary gets its `label`, never its text, which may hold what a summary can't, such as an email's subject.
        live  draw the body whenever there is one, even before the app's first run: a list's or a table's rows are only
              ever what the app gives, such as the person's own plan (Content's), so nothing made up can show."""
        bid = block["id"]
        found = self.insight(bid)
        says = found["text"] if found else ""
        mine = lead if isinstance(lead, dict) and plain(lead.get("text")) else None
        out = '<header class="fh"><h2 class="h hh" id="h-%s">%s</h2></header>' % (esc(bid), esc(block.get("title", "")))
        out += self._entry(block, data)
        if (self.new and not live) or body is None:
            out += self._empty(data, title=block.get("title"))
            says = (data.get("empty") or {}).get("line", "") if isinstance(data.get("empty"), dict) else ""
            items, figures = (), ()
        else:
            if mine:
                why = plain(mine.get("why"))
                out += '<p class="lead">%s</p>%s' % (esc(plain(mine["text"])), '<p class="lwhy">%s</p>' % esc(why) if why else "")
                says = plain(mine.get("label"))
            elif says:
                out += '<p class="lead">%s</p>' % esc(says)
            out += body
            hint = self._suggestion_for(bid)
            if hint:
                out += '<p class="sg"><b>%s</b> <span>%s</span></p>' % (esc(hint["text"]), esc(hint.get("why", "")))
            if data.get("caption"):
                out += '<p class="bcap">%s</p>' % esc(data["caption"])
        return ('<section class="t sec" id="%s" data-block="%s" aria-labelledby="h-%s">%s</section>' % (esc(bid), esc(bid), esc(bid), out),
                {"id": bid, "title": block.get("title", ""), "says": says, "figures": list(figures), "items": list(items)})

    def _chart(self, block, data):
        """A section with one picture. Its dataset's `kind` is "bars", the 14 days as bars, "days", the days as a grid, or
        "months", a bar a month (months_chart)."""
        kind = data.get("kind", "bars")
        if kind == "bars":
            if not data.get("values"):
                return self._section(block, data, None)
            days = dict(data)
            return self._section(block, data, chart(days, to=self.today, block_label=block.get("title")))
        if kind == "days":
            rows = [r for r in data.get("rows") or [] if isinstance(r, dict) and r.get("id")]
            if not rows:
                return self._section(block, data, None)
            return self._section(block, data, self._days(block, data, rows), items=[{"id": r["id"], "label": r.get("label", "")} for r in rows],
                                 figures=[{"label": r.get("label", ""), "value": r["count"]} for r in rows if r.get("count")])
        if kind == "months":
            if not data.get("series"):
                return self._section(block, data, None)
            return self._section(block, data, months_chart(data))
        raise KitError("a chart's kind is bars, days or months, and %s has %r" % (block["id"], kind))

    def _days(self, block, data, rows):
        last = day(data.get("to")) or self.today
        letters = "".join('<span%s>%s</span>' % (' class="now"' if i == 13 else "", WEEKDAYS[(last - _dt.timedelta(days=13 - i)).weekday()][0]) for i in range(14))
        out = '<div class="mr wd" aria-hidden="true"><span></span><span class="dz lb">%s</span><span></span></div>' % letters
        for r in rows:
            marks = list(r.get("marks") or [])
            if len(marks) != 14:
                raise KitError("a row of days has 14 marks, and %s has %d" % (r["id"], len(marks)))
            dots = "".join('<i%s></i>' % {"y": ' class="y"', "a": ' class="a"', "t": ' class="td"'}.get(m, "") for m in marks)
            out += '<div class="mr" aria-hidden="true" data-item="%s"><span class="nm">%s</span><span class="dz">%s</span><span class="ct">%s</span></div>' % (
                esc(r["id"]), esc(r.get("label", "")), dots, esc(r.get("count", "")))
        under = data.get("bars") if isinstance(data.get("bars"), dict) else None
        if under and under.get("values"):
            bars, axis = chart_parts(dict(under, to=data.get("to")), to=self.today)
            mark = '<i class="a"></i>' if under.get("count") and under.get("lit") else ""
            out += '<div class="mr rc" aria-hidden="true"><span class="nm">%s</span><div class="ins">%s</div><span class="ct">%s%s</span></div>' % (
                esc(under.get("label", "")), bars, mark, esc(under.get("count", "")))
            out += '<div class="mr axr" aria-hidden="true"><span></span>%s<span></span></div>' % axis
        return '<div class="wkm" role="img" aria-label="%s">%s</div>' % (esc(data.get("label") or block.get("title", "")), out)

    def _acts(self, item, card=False, look=""):
        """An item's own buttons:
        its `acts`, each {"action", "words", "fields"}, at most three. The action is one the app declares for a button
        (confirm "undo" or "read-back", never one that is only an undo), its words plain and at most 60 characters, and
        its fields only those the action declares, each an id, a listed choice or a day; with `aria`, plain and at most 80
        characters, the name a screen reader gives it, where its words alone don't say which row it acts on ("Not
        waiting" read as "Not waiting: Dana Reyes"). Drawn as Goals' "Set it aside"
        is, which the kit's script saves: a card's first tinted and the rest quiet, a row's all quiet. In the list card (look "quiet") each is quiet words, and on its lead row (look "lead") the first is the card's one
        button; both come with no wrapper, for the row's end."""
        most = 3
        acts = item.get("acts")
        if acts is None or acts == []:
            return ""
        if not isinstance(acts, list) or len(acts) > most:
            raise KitError("%s carries at most %d of its own buttons, and %s has %s" % (
                "a card" if card else "a row", most, item.get("id"), len(acts) if isinstance(acts, list) else "something else"))
        declared = {a["name"]: a for a in self.column.get("actions") or [] if isinstance(a, dict) and isinstance(a.get("name"), str)}
        out = []
        for n, a in enumerate(acts):
            a = a if isinstance(a, dict) else {}
            decl = declared.get(a.get("action"))
            if decl is None or decl.get("confirm") not in ("undo", "read-back"):
                raise KitError("%s's button names %r, which %s doesn't declare as a button's action" % (item.get("id"), a.get("action"), self.app))
            words = plain(a.get("words"))
            if not words or len(words) > 60:
                raise KitError("a button's words are plain text of at most 60 characters, and %s's aren't" % item.get("id"))
            aria = plain(a.get("aria")) if a.get("aria") is not None else None
            if aria is not None and not 0 < len(aria) <= 80:
                raise KitError("a button's aria is plain text of at most 80 characters, and %s's isn't" % item.get("id"))
            fields = {} if a.get("fields") is None else a.get("fields")
            spec = decl.get("fields") if isinstance(decl.get("fields"), dict) else {}
            if not isinstance(fields, dict):
                raise KitError("a button's fields are one object, and %s's aren't" % item.get("id"))
            for k, v in fields.items():
                f = spec.get(k) if isinstance(spec.get(k), dict) else {}
                kind = f.get("kind")
                if not isinstance(v, str) or not ((kind == "id" and ID.fullmatch(v)) or (kind == "choice" and v in (f.get("of") or []))
                                                  or (kind == "date" and DAY.fullmatch(v) and day(v))):
                    raise KitError("%s's button sends %s as %r, which isn't an id, a listed choice or a day %s declares" % (
                        item.get("id"), k, v, decl["name"]))
            kind = ("cta" if n == 0 else "lk") if look == "lead" else "lk" if look == "quiet" else "cta" if n == 0 and card else "alt"
            out.append('<button type="button" class="%s"%s>%s</button>' % (kind, _attrs(
                aria_label=aria, data_app=self.acts_app, data_act=decl["name"], data_fixed=json.dumps(fields, separators=(",", ":"), ensure_ascii=False),
                data_undo=decl.get("undo") or None, data_confirm="read-back" if decl.get("confirm") == "read-back" else None), esc(words)))
        return "".join(out) if look else '<p class="lact">%s</p>' % "".join(out)

    def _list(self, block, data):
        """A list of rows. A row is
        {"id", "title", "label", "tag", "when", "line", "note", "move", "link", "acts"}: its title in the headline weight
        and a quiet tag, then its line, when and note in words, in that order so VoiceOver reads it as one sentence, its
        move ({"text", "why"}, as a card's), its link (out_link) and up to three buttons. The block's
        `lead` comes first, `ordered` numbers the rows, and at most 20 are drawn. The summary and a tap's focus get each
        row's `label`, else its title, never its line: a row whose title is private, such as an invite's, gives a label."""
        bid = block["id"]
        rows = [r for r in data.get("rows") or [] if isinstance(r, dict) and plain(r.get("id"))]
        if len(rows) > ROWS_MOST:
            raise KitError("a list draws at most %d rows, and %s has %d: its caption says how many more" % (ROWS_MOST, bid, len(rows)))
        if not rows:
            return self._section(block, data, None)
        out, items = "", []
        for r in rows:
            title = plain(r.get("title"))
            if not title:
                raise KitError("every row has a title, and %s's %s has none" % (bid, r["id"]))
            tag = plain(r.get("tag"))
            words = "".join('<p class="%s">%s</p>' % (cls, esc(plain(r.get(k)))) for k, cls in (("line", "ll"), ("when", "lw"), ("note", "lnote"))
                            if plain(r.get(k)))
            move = r.get("move") if isinstance(r.get("move"), dict) else {}
            why = plain(move.get("why"))
            mv = '<p class="mv"><b>%s</b>%s</p>' % (esc(plain(move.get("text"))), "<span>%s</span>" % esc(why) if why else "") if plain(move.get("text")) else ""
            link, acts = out_link(r.get("link")), self._acts(r)
            end = '<div class="lend">%s%s</div>' % ('<p class="llink">%s</p>' % link if link else "", acts) if link or acts else ""  # one line
            out += '<li class="lr" id="r-%s-%s" data-item="%s"><p class="lt"><b>%s</b>%s</p>%s%s%s%s</li>' % (
                esc(bid), esc(r["id"]), esc(r["id"]), esc(title), '<span class="ltag">%s</span>' % esc(tag) if tag else "", words,
                measures(r["measures"]) if r.get("measures") is not None else "", mv, end)
            items.append({"id": r["id"], "label": plain(r.get("label")) or title})
        kind = "ol" if data.get("ordered") is True else "ul"
        return self._section(block, data, '<%s class="lst">%s</%s>' % (kind, out, kind), items=items, lead=data.get("lead"), live=True)

    def _table(self, block, data):
        """A real table (Research's projects by its six questions, and How to sell it): `columns`, [{"id", "label"}], each
        a header; `rows`, [{"id", "label", "cells", "acts"}], each its label as the row's header, a cell for each column,
        and up to three buttons. A cell is {"state", "text"}: its look is its state's place in `key`,
        [{"state", "label"}], the first dashed, the second hatched, the third filled in the page's colour; its state is
        in words for VoiceOver, so none rests on its look; its few words show beside it. `key` is drawn under the table,
        and a narrow page scrolls the table in its own box. The summary and a tap's focus get each row's label."""
        bid = block["id"]
        cols = [c for c in data.get("columns") or [] if isinstance(c, dict) and plain(c.get("id")) and plain(c.get("label"))]
        rows = [r for r in data.get("rows") or [] if isinstance(r, dict) and plain(r.get("id")) and plain(r.get("label"))]
        key = [k for k in data.get("key") or [] if isinstance(k, dict) and plain(k.get("state")) and plain(k.get("label"))]
        if len(key) > 3 or len(cols) > 8 or len(rows) > ROWS_MOST:
            raise KitError("a table has at most three states in its key, eight columns and %d rows, and %s has %d, %d and %d" % (
                ROWS_MOST, bid, len(key), len(cols), len(rows)))
        if not rows or not cols:
            return self._section(block, data, None)
        look = {k["state"]: (i, plain(k["label"])) for i, k in enumerate(key)}
        acts = any(r.get("acts") for r in rows)
        head = '<thead><tr><td></td>%s%s</tr></thead>' % ("".join('<th scope="col">%s</th>' % esc(plain(c["label"])) for c in cols), "<td></td>" if acts else "")
        body, items = "", []
        for r in rows:
            cells = r.get("cells") if isinstance(r.get("cells"), list) else []
            if len(cells) != len(cols):
                raise KitError("a table's row has a cell for each column, and %s's %s has %d of %d" % (bid, r["id"], len(cells), len(cols)))
            tds = ""
            for c in cells:
                c = c if isinstance(c, dict) else {}
                state = plain(c.get("state"))
                if state not in look:
                    raise KitError("a cell's state is one its table's key names, and %r isn't" % state)
                n, said = look[state]
                text = plain(c.get("text"))
                tds += '<td class="tc s%d"><i class="tcm" aria-hidden="true"></i><span class="vh">%s.</span>%s</td>' % (
                    n, esc(said), '<span class="tcw">%s</span>' % esc(text) if text else "")
            body += '<tr id="t-%s-%s" data-item="%s"><th scope="row">%s</th>%s%s</tr>' % (
                esc(bid), esc(r["id"]), esc(r["id"]), esc(plain(r["label"])), tds, '<td class="tact">%s</td>' % self._acts(r) if acts else "")
            items.append({"id": r["id"], "label": plain(r["label"])})
        label = plain(data.get("label"))
        shown = '<p class="tkey" aria-hidden="true">%s</p>' % "".join(
            '<span class="s%d"><i class="tcm"></i>%s</span>' % (i, esc(said)) for i, said in sorted(look.values())) if key else ""
        table = '<div class="tblw"><table class="tbl"%s>%s<tbody>%s</tbody></table></div>%s' % (
            ' aria-label="%s"' % esc(label) if label else "", head, body, shown)
        return self._section(block, data, table, items=items, lead=data.get("lead"), live=True)

    def _note(self, block, data):
        """A section that is its finding and one caption alone."""
        body = "" if self.insight(block["id"]) or data.get("caption") else None
        return self._section(block, data, body)

    def _suggestions(self, block, data):
        hints = self.suggestions()
        bid = block["id"]
        if not hints:
            if not self._review_off():
                return "", None
            title = block.get("title") or "Claude suggests"
            return (('<section class="t sec" data-block="%s" aria-labelledby="h-%s"><h2 class="h hh" id="h-%s">%s</h2><p class="nrv">%s %s</p></section>')
                    % (esc(bid), esc(bid), esc(bid), esc(title), esc(REVIEW_OFF), REVIEW_ON), {"id": bid, "title": title, "says": REVIEW_OFF, "figures": [], "items": []})
        cells = "".join('<div class="nmv"><b>%s</b><span>%s</span>%s</div>' % (
            esc(s["text"]), esc(s.get("why", "")), not_useful(self.app, s["id"]) if isinstance(s.get("id"), str) and ID.fullmatch(s["id"]) else "")
            for s in hints)
        out = ('<section class="t sec" data-block="%s" aria-labelledby="h-%s"><h2 class="h hh" id="h-%s">%s</h2>'
               '<div class="sgs" style="--n:%d">%s</div></section>') % (esc(bid), esc(bid), esc(bid), esc(block.get("title") or "Claude suggests"), max(2, len(hints)), cells)
        return out, {"id": bid, "title": block.get("title") or "Claude suggests", "says": hints[0]["text"], "figures": [], "items": []}

    def _questions(self, block, data):
        if data.get("hidden"):  # Goals' page data hides Claude asks before any goal
            return "", None
        texts = {r["id"]: r["text"] for r in self.goals["goals"] + self.goals["record"]}
        shown = [fill_goal(q, texts) for q in (self.say or {}).get("questions") or [] if isinstance(q, dict) and q.get("id") and q.get("text")]
        shown = [q for q in shown if q]
        shown = [q for q in (fill_names(q, self.names) for q in shown) if q]  # {project}, from the app's own names (Research's)
        # nothing piles up: a question lapses at its `ends` or at the say.json's stale_after, whichever comes first, and
        # shows nowhere after, answered or not; three show at most in all, the open ones first, then those answered
        shown = [q for q in shown if not self.stale and not lapsed(q, self.today) and (self.app, q.get("id")) != self.today_pick["question"]]
        # one question a page at most, the review's first, answered or not: an answered one stays with its answer and Undo
        # until the next run, and the next waits for it. Today's is Today's alone.
        shown = shown[:1]
        if not shown:  # no question of its own, before its first run or on a quiet day, or Today on Home is asking it
            return "", None
        items = [question(q, self.app, accent=self.column.get("accent"), words=self.answers.get(q["id"])) for q in shown]  # no "For [goal]" tags
        out = asks(items, block=block["id"], m=True)
        return out, {"id": block["id"], "title": "Claude asks", "says": "", "figures": [],
                     "items": [{"id": q["id"], "label": q["text"]} for q in shown]}

    def _move_words(self, href):
        """The button for a move that opens a place on this page: the page's own words for that place, from a foot row
        whose button opens it ("Update from your iPhone"), else the kit's (MOVE_DO), else none."""
        foot = self.data.get("connections") if isinstance(self.data.get("connections"), dict) else {}
        for row in foot.get("rows") or []:
            do = row.get("do") if isinstance(row, dict) and isinstance(row.get("do"), dict) else {}
            if plain(do.get("words")) and page_link(do.get("link") or "", self.app) == href:
                return plain(do["words"])
        return MOVE_DO.get(href[1:])

    def _counts(self, block, data):
        """"What counts your goals" and Wellbeing's "Where this comes from": the data's `title` and one row each, with no "Internal", "External" or run line. A line row
        ({"line", "icon"}) may carry its one action, `do` ({"words", "link"}), and `tint` true wears the page's colour. A
        line row whose `do` opens its own page's drop place ("<app>#drop") is that place (drop_row), while the page has
        no other. A row's `app` is named
        and linked by its registry entry, says what it counts (its `what`; its day is the foot's), and takes its `do` as the kit's
        tinted action under its words; a row's `name` is plain, a colon after it; a row's `line` is drawn as it's written.
        Under the rows, a newer file's place from `drop` once the app has run, as Connections has it, then the `foot`."""
        bid, items = block["id"], ""
        for row in data.get("rows") or []:
            if not isinstance(row, dict):
                continue
            if row.get("app"):
                reg = self.apps.get(row["app"])
                if not reg:
                    continue  # an app that isn't installed counts nothing here
                cls, style = tint(row["app"], reg.get("accent"))
                said = "%s." % row.get("what", "")  # its day is the foot's (footer's data_to)
                do = row.get("do") if isinstance(row.get("do"), dict) and row["do"].get("words") else None
                act = ('<a class="cta" href="%s" target="_top">%s</a>' % (
                    esc(page_link(do.get("link") or "")), esc(do["words"])) if do else "")
                items += '<li%s>%s<span><a href="/%s/" target="_top">%s</a>: %s</span>%s</li>' % (
                    _attrs(cls, style), icon(app_icon(row["app"], reg.get("icon"))), esc(row["app"]),
                    esc(reg.get("title") or row["app"].capitalize()), esc(said), act)
            elif row.get("name"):
                items += "<li>%s<span><b>%s</b>: %s.</span></li>" % (
                    icon(row.get("icon") or "pencil"), esc(row["name"]), esc(row.get("what", "")))
            elif isinstance(row.get("line"), str) and row["line"].strip():
                do = row.get("do") if isinstance(row.get("do"), dict) and row["do"].get("words") else None
                source = upload_source(self.column) if do and page_link(do.get("link") or "", self.app) == "#drop" else None
                if source and not self._dropped:  # its one action opens its own page's drop place: the row is that place
                    items += drop_row(self.app, source.get("accepts"), row["line"].strip(), do["words"], self.title, row.get("icon") or "file",
                                      row.get("tint") is True)
                    self._dropped = True
                    continue
                service = plain(row.get("connect"))  # a source not yet connected, once setup has run: the kit's own Connect
                end = (connect(self.app, "Connect", service=service, label="Connect " + service) if service else
                       '<a class="cta" href="%s" target="_top">%s</a>' % (esc(page_link(do.get("link") or "", self.app) or ""), esc(do["words"])) if do else "")
                items += "<li%s>%s<span>%s</span>%s</li>" % (' style="--c:var(--app)"' if row.get("tint") is True else "", icon(row.get("icon") or "pencil"),
                                                         esc(row["line"].strip()), end)
        again = data.get("drop").strip() if isinstance(data.get("drop"), str) else ""
        if again and not self.new:  # a newer file's place, as Connections has it (_draw fills the slot)
            self._again = self._drop_place(again)
        foot = data.get("foot").strip() if isinstance(data.get("foot"), str) else ""
        title = data.get("title") or "Where this comes from"
        out = ('<section class="t conn" data-block="%s" aria-labelledby="h-%s"><h2 class="h hh" id="h-%s">%s</h2><ul class="cn%s">%s</ul>%s%s'
               "</section>") % (esc(bid), esc(bid), esc(bid), esc(title), " nc" if "data-connect" in items else "", items, AGAIN_SLOT if again and not self.new else "",
                                '<p class="lim">%s</p>' % esc(foot) if foot else "")
        return out, {"id": bid, "title": title, "says": foot, "figures": [], "items": []}

    def _connections(self, block, data):
        """"Where this comes from": one quiet list of the outside sources, with no "Internal" or "External", whatever
        the page passes. A page's own `rows` are drawn as given (_counts). Otherwise the kit makes them: each recorded
        source by the name the page's column.json declares for its id, and the recorded text only for an id it doesn't
        declare, or before any, what the page waits on with its Connect. The pages that feed this one and the person's
        own answers aren't listed: a because carries those. Under them, a newer file's place and the run line."""
        if isinstance(data.get("rows"), list):  # Goals' "What counts your goals", Wellbeing's own rows
            return self._counts(block, data)
        bid, items = block["id"], ""
        declared = {s["id"]: (s.get("name") or s.get("source") or "").strip() for s in self.column.get("sources") or []
                    if isinstance(s, dict) and isinstance(s.get("id"), str) and isinstance(s.get("name") or s.get("source") or "", str)}
        via_icons = {"connector": "world", "api": "world", "browser": "world", "mac": "apps", "file": "file", "typed": "pencil"}
        hints = {r.get("service"): r for r in data.get("external") or [] if isinstance(r, dict) and r.get("service")}
        by_id = {r["id"]: r for r in data.get("external") or [] if isinstance(r, dict) and isinstance(r.get("id"), str)}
        if self.sources:
            merged = []
            for s in self.sources:
                name = declared.get(s.get("id")) or s.get("source", "")
                same = next((m for m in merged if m["name"] == name and m["reads"] == s.get("reads")), None)
                if same:
                    same["accounts"].append(s.get("account") or "")
                else:
                    merged.append({"name": name, "source": s.get("source", ""), "reads": s.get("reads", ""), "via": s.get("via"),
                                   "accounts": [s.get("account") or ""], "id": s.get("id")})
            for m in merged:
                accounts = [a for a in m["accounts"] if a]
                who = ", " + (" and ".join(accounts) if len(accounts) < 3 else ", ".join(accounts[:-1]) + " and " + accounts[-1]) if accounts else ""
                hint = by_id.get(m["id"]) or hints.get(m["source"]) or hints.get(m["name"]) or {}
                what = m["reads"] or hint.get("what", "")
                if m["id"] == "":
                    what = "recorded, and %s can't read it yet" % self.title
                items += "<li>%s<span><b>%s</b>%s%s</span></li>" % (icon(hint.get("icon") or via_icons.get(m["via"], "world")), esc(m["name"]), esc(who),
                                                                    esc(": " + what if what else ""))
        else:
            plain = file_only(self.column)  # its one way in is its drop place, so no line here files a request
            for row in data.get("external") or []:
                if not isinstance(row, dict) or not (row.get("service") or row.get("name")):
                    continue
                name = row.get("service") or row["name"]
                # before the page's first run, its sources are listed with no Connect: the chip is its one way in
                button = connect(self.app, "Connect", service=row["service"], label="Connect " + row["service"]) if row.get("service") and not plain and not self.new else ""
                items += "<li>%s<span><b>%s</b>%s%s</span>%s</li>" % (icon(row.get("icon") or "world"), esc(name), esc(", " + row["how"]) if row.get("how") else "",
                                                                       esc(": " + row["what"] if row.get("what") else ""), button)
        # Once the readings are in, a newer file has its own place here: the app's `drop` line, drawn once the app has
        # run and only when no block's empty state holds the first one (_draw fills the slot when every block is in).
        again = data.get("drop").strip() if isinstance(data.get("drop"), str) else ""
        if again and not self.new:
            self._again = self._drop_place(again)
        ran = self._run_line()
        last = " ".join(t for t in (data.get("never", ""), ran) if t)
        title = data.get("title") or "Where this comes from"
        out = ('<section class="t conn" data-block="%s" aria-labelledby="h-%s"><h2 class="h hh" id="h-%s">%s</h2><ul class="cn%s">%s</ul>%s%s</section>') % (
            esc(bid), esc(bid), esc(bid), esc(title), " nc" if "data-connect" in items else "", items,
            AGAIN_SLOT if again and not self.new else "", '<p class="lim">%s</p>' % esc(last) if last else "")
        return out, {"id": bid, "title": title, "says": last, "figures": [], "items": []}

    def _stands(self, reading):
        """Where a counted goal stands, opening its place on Goals: its status line, the number first in normal weight,
        then the plain pace ("$11,500 of $20,000 · on track for Jun 13")."""
        if reading["state"] == "new" and not reading.get("line"):
            return '<p class="m-gst">%s</p>' % esc(NOT_COUNTED)
        return '<a class="m-gst" href="/goals/?g=%s" target="_top">%s%s</a>' % (esc(reading["id"]), esc(_status(reading) or reading["word"]), icon("chev"))

    def _picture(self, pic, reading=None):
        """A focal card's one picture, by its `kind`: "sessions" (sessions_picture), "columns" (columns_picture),
        "against" (against_picture), "plan" (plan_picture), "days" (the 14 days, chart) or "plot" (the goal's own plot,
        goal_plot)."""
        if not isinstance(pic, dict):
            return ""
        kind = pic.get("kind")
        if kind == "sessions":
            return sessions_picture(pic, self.today)
        if kind == "columns":
            return columns_picture(pic, self.today)
        if kind == "against":
            return against_picture(pic)
        if kind == "plan":
            return plan_picture(pic)
        if kind == "days":
            return chart(pic, to=self.today)
        if kind == "plot":
            return goal_plot(reading, self.today) if reading else ""
        raise KitError("a focal card's picture is sessions, columns, against, plan, days or plot, and this one is %r" % kind)

    def _breakdown(self, block, data):
        """A paid page's focal card: the goal it counts, broken down, or with none what the page itself is about. Then,
        in the same section, a dashed strip when the data gives one, and what moves it: up to three tiles (_card).

        data  {"goal": the id of a goal this page counts: its name, and where it stands opening it on Goals, are Goals'
               own reading; "title": with no goal, the card's own name, else the block's title; "status": with no goal,
               {"word", "said"}, where it stands in the page's words; "line": the page's one 20px line; "picture": one
               picture (_picture); "slot": a dashed strip's line under the card, such as no goal relying on the page yet;
               "moves": {"title", "cards"}, up to three tiles; "empty" for a page that hasn't run yet; "more": the page's
               own line and picture for each other goal it counts, by its id ({"line", "picture"}), else that goal's
               plot}

        Every other goal in hand the page counts shows closed under the focal card, its name and where it stands, and
        opens in place as Goals' cards do: one card open at a time, the others each a row."""
        bid = block["id"]
        reading = next((r for r in self.goals["goals"] if r["id"] == data.get("goal")), None) if data.get("goal") else None
        if reading:
            title, stands = reading["text"], self._stands(reading)
        else:
            # just added, with no name of its own: what it is, not the page's name again under the page's name
            title = plain(data.get("title")) or block.get("title") or (NEW_CARD if self.new else self.title)
            st = data.get("status") if isinstance(data.get("status"), dict) else {}
            word, said = plain(st.get("word")), plain(st.get("said"))
            stands = '<p class="m-gst">%s%s</p>' % (esc(word), "&nbsp;\u00b7 %s" % esc(said) if said else "") if word else ""  # no bold verdict
        head = '<div class="m-bh"><h2 class="h hh" id="h-%s">%s</h2>%s</div>' % (esc(bid), esc(title), stands)
        if self.new:
            empty = data.get("empty") if isinstance(data.get("empty"), dict) else {}
            return ('<section class="m-sec" data-block="%s" aria-labelledby="h-%s"><article class="t m-brk">%s%s</article></section>' % (
                        esc(bid), esc(bid), head, self._empty(data, title=block.get("title"))),
                    {"id": bid, "title": title, "says": plain(empty.get("line")), "figures": [], "items": []})
        line = plain(data.get("line"))
        others = [r for r in self.goals["goals"] if r["id"] != reading["id"]] if reading else []  # the other goals it counts, in hand
        if others:
            more = data.get("more") if isinstance(data.get("more"), dict) else {}
            card = self._goal_brk(reading, head, line, self._picture(data.get("picture"), reading), True)
            for r in others:
                own = more.get(r["id"]) if isinstance(more.get(r["id"]), dict) else {}
                h = '<div class="m-bh"><h2 class="h hh" id="h-%s-%s">%s</h2>%s</div>' % (esc(bid), esc(r["id"]), esc(r["text"]), self._stands(r))
                card += self._goal_brk(r, h, plain(own.get("line")), self._picture(own.get("picture") if isinstance(own.get("picture"), dict) else {"kind": "plot"}, r), False)
        else:
            card = '<article class="t m-brk">%s%s%s</article>' % (head, m_focal(line) if line else "", self._picture(data.get("picture"), reading))
        strip = add_strip(plain(data["slot"])) if plain(data.get("slot")) else ""
        moves = data.get("moves") if isinstance(data.get("moves"), dict) else {}
        cards = [c for c in moves.get("cards") or [] if isinstance(c, dict) and plain(c.get("id"))]
        if len(cards) > 3:
            raise KitError("what moves it is three tiles at most, and %s has %d" % (bid, len(cards)))
        # its group of tiles a section's level (h2), so the page's outline never jumps from its title to h3, and each
        # tile's name the next (h3)
        more = ('<div class="lane"><h2 class="h plate hh">%s</h2></div>%s' % (
            esc(plain(moves.get("title")) or "What moves it"), tile_row([self._card(c, level=3) for c in cards], n=len(cards) if len(cards) < 3 else None))
            if cards else "")
        figures = [{"label": r["text"], "value": r.get("said") or r["caption"]} for r in ([reading] + others if reading else [])]
        return ('<section class="m-sec%s" data-block="%s" aria-labelledby="h-%s">%s%s%s</section>' % (" m-brks" if others else "", esc(bid), esc(bid), card, strip, more),
                {"id": bid, "title": title, "says": line, "figures": figures,
                 "items": [{"id": c["id"], "label": plain(c.get("label"))} for c in cards]})

    def _goal_brk(self, reading, head, line, pic, shown):
        """One goal of several on a page's focal card: its card, open or hidden, then its row, which opens it in place
        (app.js, as Goals' stack): the name, and where it stands."""
        gid = reading["id"]
        return ('<article%s>%s%s%s</article><button type="button"%s><span class="nm">%s</span><span class="rt"><span>%s</span></span>%s</button>' % (
            _attrs("t m-brk", None, id="d-" + gid, data_goal=gid, hidden=not shown), head, m_focal(line) if line else "", pic,
            _attrs("t m-closed", None, data_goal=gid, aria_controls="d-" + gid, hidden=shown), esc(reading["text"]), goal_where(reading), icon("chev", "ic ch")))

    def _rows_of(self, rows, bid):
        rows = [r for r in rows or [] if isinstance(r, dict) and plain(r.get("id")) and plain(r.get("title"))]
        if len(rows) > ROWS_MOST:
            raise KitError("a list draws at most %d rows, and %s has %d: its caption says how many more" % (ROWS_MOST, bid, len(rows)))
        return rows

    def _row(self, bid, r, lead=False, watching=False):
        """One row of the list card, two lines at most: its title (and a quiet line under it), its line (and its
        source and day, or its 26 weeks), then the caption at its end and its one action. A row with more than one
        opens in place, as Goals' closed cards do: its name is the press, and the others show under it."""
        under, line, right = plain(r.get("under")), plain(r.get("line")), plain(r.get("right"))
        acts = re.findall(r"<button .*?</button>", self._acts(r, look="lead" if lead else "quiet"), re.S)
        rid, many = "%s-%s" % (bid, r["id"]), len(acts) > 1
        quiet = '<p class="m-cap">%s</p>' % esc(under) if under else ""
        if many:
            name = '<div><button type="button" class="m-rn" aria-expanded="false" aria-controls="rx-%s"><span class="nm">%s</span>%s</button>%s</div>' % (
                esc(rid), esc(plain(r["title"])), icon("chev", "ic ch"), quiet)
        else:
            name = '<div><p class="nm">%s</p>%s</div>' % (esc(plain(r["title"])), quiet)
        mid = '<p class="%s">%s</p>' % ("fd q" if r.get("quiet") is True else "fd", esc(line)) if line else ""
        mid += m_cap(r.get("when"), r.get("link"))
        aside = plain((r.get("aside") or {}).get("text")) if isinstance(r.get("aside"), dict) else ""
        if aside:  # a line of Claude's under it, marked as Claude's: the Journal's read of an area
            mid += '<p class="m-aside">%s%s</p>' % (who(), esc(aside))
        if r.get("weeks"):
            mid += week_strip(r["weeks"], r.get("weeks_label"))
        # Its one action in a wrapper of its own (the card's one button, on the lead row), the others in the row's
        # place that opens: a save puts its saved line and Undo in place of the action, and its caption stays.
        return '<div class="m-r%s%s" id="r-%s" data-item="%s">%s<div>%s</div><div class="rt">%s%s</div>%s</div>' % (
            " w" if watching else "", " many" if many else "", esc(rid), esc(r["id"]), name, mid,
            '<span class="m-cap">%s</span>' % esc(right) if right else "", '<span class="m-ra">%s</span>' % acts[0] if acts else "",
            '<div class="m-rx" id="rx-%s" hidden>%s</div>' % (esc(rid), "".join(acts[1:])) if many else "")

    def _rows(self, block, data):
        """The list card: Research's "Looking into", Dreams' "What Claude has learned" and People's "This
        week". Its name, then, as a page's focal card, its one 20px line; the field to steer it (the block's entry); a
        row for each thing (_row); what's still being watched; one quiet caption; and the stopped ones, folded under
        their count, opening in place.

        data  {"line": the 20px line, "entry": {"label", "placeholder", "aside"}, "rows": [row], "watching": {"title",
               "rows"}, "fold": {"title", "rows"}, "caption": one quiet line, "empty": {"line"} with no rows, or "slot":
               {"title", "line"}, a dashed place pointing to the chat, "night": true
               for Dreams' night glass, "button": true when the lead row's first action is the card's one button, "says":
               what the summary says of it when say.json has no insight for it}
        row   {"id", "title", "under": a quiet line under the title, "line": the finding, "quiet": true when the line is
               a state ("First look Monday."), "link": its source (out_link) with "when", its day; "aside": {"text"}, a
               line of Claude's under it, marked as Claude's; "weeks": 26 marks and
               "weeks_label" (week_strip); "right": the caption at its end; "acts": its actions, quiet words but for the
               card's one button; "label": what the summary and a tap's focus get, else its title}"""
        bid = block["id"]
        rows = self._rows_of(data.get("rows"), bid)
        watch = data.get("watching") if isinstance(data.get("watching"), dict) else {}
        fold = data.get("fold") if isinstance(data.get("fold"), dict) else {}
        wrows, frows = self._rows_of(watch.get("rows"), bid), self._rows_of(fold.get("rows"), bid)
        empty = data.get("empty") if isinstance(data.get("empty"), dict) else {}
        line = plain(data.get("line"))
        # the page's one 20px line is its focal card's: with a breakdown drawn (one that has its dataset), or after another
        # list card, this one's is at the body size
        focal = not self._focal_line and not any(b["type"] == "breakdown" and isinstance(self.data.get(b.get("data") or b["id"]), dict)
                                                 for b in self.blocks)
        self._focal_line = self._focal_line or bool(line and focal)
        said = (m_focal(line) if focal else m_line(line)) if line else ""
        out = '<h2 class="h hh" id="h-%s">%s</h2>%s%s' % (esc(bid), esc(block.get("title", "")), said, self._entry(block, data, look="m"))
        if rows:
            out += '<div class="m-rows">%s</div>' % "".join(self._row(bid, r, lead=data.get("button") is True and n == 0) for n, r in enumerate(rows))
        elif isinstance(data.get("slot"), dict) and plain(data["slot"].get("title")):  # while it's empty, the dashed place for what comes
            out += slot(plain(data["slot"]["title"]), plain(data["slot"].get("line")))
        elif plain(empty.get("line")):
            out += '<p class="m-line m-none">%s</p>' % esc(plain(empty["line"]))
        if wrows:
            out += '<p class="m-sub">%s</p>%s' % (esc(plain(watch.get("title")) or "Still watching"), "".join(self._row(bid, r, watching=True) for r in wrows))
        if plain(data.get("caption")):
            out += '<p class="m-cap m-rcap">%s</p>' % esc(plain(data["caption"]))
        if frows:
            # its preview: the first row's name, unless the fold gives its own ("" for none: a day says nothing of a note)
            pv = plain(fold["preview"]) if isinstance(fold.get("preview"), str) else plain(frows[0]["title"])
            out += ('<details class="m-fd"><summary class="m-fold">%s<b>%s</b><span class="m-cap">%d</span>%s</summary>'
                    '<div class="m-rows">%s</div></details>') % (icon("chev"), esc(plain(fold.get("title")) or "Stopped"), len(frows),
                                                              '<span class="pv m-cap">%s</span>' % esc(pv) if pv else "", "".join(self._row(bid, r) for r in frows))
        found = self.insight(bid)
        return ('<section class="t m-list%s" data-block="%s" aria-labelledby="h-%s">%s</section>' % (
                    " night" if data.get("night") is True else "", esc(bid), esc(bid), out),
                {"id": bid, "title": block.get("title", ""), "says": found["text"] if found else plain(data.get("says")) or plain(empty.get("line")),
                 "figures": [], "items": [{"id": r["id"], "label": plain(r.get("label")) or plain(r["title"])} for r in rows + wrows + frows]})

    def _long(self, block, data):
        """The long view (long_view), under its section's name. Before the page's first run, its empty state."""
        bid, title = block["id"], block.get("title", "")
        found = self.insight(bid)
        if self.new or not data.get("rows"):
            empty = data.get("empty") if isinstance(data.get("empty"), dict) else {}
            return (section(title, '<div class="t e0">%s</div>' % self._empty(data, title=title), bid, block=bid),
                    {"id": bid, "title": title, "says": plain(empty.get("line")), "figures": [], "items": []})
        return (section(title, long_view(data, self.today), bid, block=bid),
                {"id": bid, "title": title, "says": found["text"] if found else plain(data.get("says")), "figures": [], "items": []})

    def _run_line(self):
        """The last and the next run, in one quiet line."""
        at = (self.column.get("schedule") or {}).get("at") if isinstance(self.column.get("schedule"), dict) else None
        try:
            hh, mm = (int(x) for x in str(at).split(":"))
            due = _dt.time(hh, mm)
        except (TypeError, ValueError):
            due = None
        ran = moment(self.run) if self.run and self.run != "by-hand" else None
        parts = []
        if ran:
            local = ran.astimezone(self.now.tzinfo)
            when = "today" if local.date() == self.today else "yesterday" if (self.today - local.date()).days == 1 else weekday_day(local.date())
            parts.append("Ran %s at %s." % (when, clock(local)))
        if due:
            nxt = "today" if self.now.time() < due and not (ran and ran.astimezone(self.now.tzinfo).date() == self.today) else "tomorrow"
            parts.append("Next at %s %s." % (clock(due), nxt) if ran else "Runs daily at %s." % clock(due))
        return " ".join(parts)

    # The whole page

    def _example(self, block, data, out, drawer):
        """A block with nothing of the person's yet, drawn from its page's sample dataset (its data's "example", the
        block's own dataset in the same shape) so they see what will show there: under an "Example" tag with its empty
        line, in a quieter tint, inert, so nothing in it can be pressed or saved, and counted nowhere, as the page's
        summary keeps the empty block's entry. Their own data replaces it, block by block, the moment it's there."""
        ex = data.get("example") if isinstance(data.get("example"), dict) else None
        if not ex or not self.new or block["type"] in FIXED or not ('class="es"' in out or 'class="m-line m-none"' in out):
            return out  # only before the page's first run: a block the person emptied since says so, with no example
        was = self.new, self.say
        self.new, self.say = False, self.say or {}  # the example is drawn as a page that has run, with nothing said
        try:  # with the block's own entry, so the field over it is the same, and live; none of the example's extras or
            # its lead line, which would come before the entry and take the field into the example
            drawn, _ = drawer(block, dict(ex, example=None, entry=data.get("entry"), caption=None, fold=None, watching=None,
                                          line=data.get("line")))
        except (KitError, KeyError, TypeError, ValueError, AttributeError):
            return out  # an example the block can't draw leaves the empty state as it was
        finally:
            self.new, self.say = was
        if not drawn or 'class="es"' in drawn or "</" not in drawn:
            return out
        empty = data.get("empty") if isinstance(data.get("empty"), dict) else {}
        tag = '<p class="extag"><b>%s</b>%s</p>' % (esc(EXAMPLE_TAG), " %s" % esc(empty["line"]) if plain(empty.get("line")) else "")
        start = example_split(out, drawn)
        live = out.rfind('class="ent')  # a live entry never goes into the example, nor out of the page
        if live >= 0 and start <= live:
            return out
        gone = element_end(out, start)  # the empty element the example stands in for, else everything to the block's end
        gone = out.rindex("</") if gone is None else gone
        return out[:start] + tag + '<div class="exm" inert>' + drawn[start:drawn.rindex("</")] + "</div>" + out[gone:]

    def _draw(self):
        if self._drawn is not None:
            return self._drawn
        draw = {"header": self._header, "goals": self._goals, "today": self._today, "chart": self._chart, "note": self._note,
                "suggestions": self._suggestions, "list": self._list, "table": self._table, "questions": self._questions,
                "connections": self._connections, "breakdown": self._breakdown, "rows": self._rows, "long": self._long}
        parts, entries = [], []
        for block in self.blocks:
            data = self.data.get(block.get("data") or block["id"])  # a block's dataset is the one it names, else the one with its id
            if not isinstance(data, dict):
                if block.get("data") and block["type"] not in FIXED:
                    continue  # a block whose dataset is missing isn't drawn
                data = {}
            out, entry = draw[block["type"]](block, data or {})
            out = self._old(block, out)  # no made-up example on the person's own page: an empty block says its one line
            if not out:
                continue
            parts.append((block, out))
            if entry is not None:
                entries.append(entry)
        head = next((out for b, out in parts if b["type"] == "header"), "")
        rest, row = [], []

        def flush():
            if len(row) == 1:
                rest.append(row[0][1])
            elif row:
                rest.append('<div class="duo" style="--n:%d">%s</div>' % (len(row), "".join(out for _, out in row)))
            del row[:]
        for block, out in parts:
            if block["type"] == "header":
                continue
            width = WIDTHS.get(block.get("width", "full"), 1)
            if width == 1 or block["type"] in FIXED or (row and (WIDTHS.get(row[0][0].get("width"), 1) != width or len(row) == width)):
                flush()
            if width == 1 or block["type"] in FIXED:
                rest.append(out)
            else:
                row.append((block, out))
        flush()
        rest = [out.replace(AGAIN_SLOT, "" if self._dropped else self._again) for out in rest]
        chip = self._chip()
        if chip:
            rest.insert(0, chip)
        otip = self._otip()
        if otip:  # first, over the next step: what the page is for, once
            rest.insert(0, otip)
        tour = self._tour()
        if tour:  # hidden: the kit's script plays it
            rest.append(tour)
        header = self.data.get("header") if isinstance(self.data.get("header"), dict) else {}
        body = "%s\n<main class=\"pg m\">\n%s\n</main>" % (head, "\n".join(rest + [footer(built_at=
            None if self.new else self.now, last=self._remove_row(), data_to=self._data_to(header), stale=self.stale)]))
        summary = {
            "contract": "summary/v1", "app": self.app, "built_at": self.now.isoformat(timespec="seconds"), "as_of": self.as_of,
            "headline": (self.say or {}).get("headline", "") if not self.new else self.home.get("line", ""),
            "blocks": entries, "suggestions": [s.get("id", "") for s in self.suggestions()],
            "open_questions": [q["id"] for q in [q for q in (self.say or {}).get("questions") or [] if isinstance(q, dict) and q.get("id") and q.get("text")
                                                 and not lapsed(q, self.today) and not self.stale and (self.app, q.get("id")) != self.today_pick["question"]][:1]
                               if not isinstance(q.get("answer"), dict)],  # as Claude asks shows them: its one question, while it's open
        }
        self._drawn = (body, summary)
        return self._drawn

    def html(self):
        body, _ = self._draw()
        body = with_tip(self.acts_app, self.tips(), body)  # its one tip due, in place, kept under the app its presses post as
        if self.preview:
            body += "\n" + layout_bar(self.app, self.preview)
        return document(self.app, self.title, body, accent=self.column.get("accent"), built_at=self.now.isoformat(timespec="seconds"),
                        run=self.run or "by-hand", as_of=self.as_of, appearance=self.settings["appearance"],
                        place=place_of(self.root), rail=rail(registry_apps(self.root) if self.root else None, self.app, self.root))

    def summary(self):
        return self._draw()[1]

    def _remove_row(self):
        """The page's own Remove, the foot's very last quiet line, never a button's look and never higher on the page,
        asked in its own place, then done by Home's server with no
        Claude, and Home opens. None for Hydra-OS's own pages (the main app's, and Goals, which holds every goal), for
        a page not in the registry, and for a page built with no root."""
        entry = self.apps.get(self.app) if self.root else None
        own = {a for e in self.apps.values() if isinstance(e, dict) and e.get("kind") == "main" for a in e.get("apps") or [] if isinstance(a, str)}
        if not entry or entry.get("kind") == "main" or self.app in own or self.app == "goals":
            return ""
        return ('<p class="rm"><button type="button" class="alt" data-do="remove" data-fields=\'{"app": "%s", "confirm": true}\' data-yes="Remove" '
                'data-then="home" data-question="%s">Remove %s\u2026</button></p>') % (esc(self.app), esc(PAGE_REMOVE_ASK % self.title), esc(self.title))

    def _setting_up(self):
        """A page from the Shop that hasn't run yet: its next step at its top is "Finish setting up"."""
        return bool(self.root and self.new and needs_setup(self.column)
                    and self.app in {p.get("id") for p in shop_doc(self.root)["pages"] if isinstance(p, dict)})

    def _next_step(self):
        """The page's next step, at its top (next_step). A page from the Shop that hasn't run yet (no say.json) sets up
        first: its column.json's home words, what it needs and how, with Set up Finance, which hands Claude a setup
        request. Else the step its header data gives ("next"), while the page needs the person. "" for neither: a page
        with nothing to set up (needs_setup) starts by itself, and a page built with no root has none."""
        if self._setting_up():
            return next_step({"text": NEXT_FINISH % (self.title, self.title), "copy": SET_UP % self.title}, self.app, setup=True)
        head = self.data.get("header")
        return next_step(head.get("next"), self.app) if isinstance(head, dict) else ""

    def _data_to(self, header):
        """The day the page's data runs to, for its foot: its header's `to`; else, on a stale page, its last read's day,
        so "Updated today" never stands alone over data from another day."""
        if isinstance(header.get("to"), str) and day(header["to"]):
            return day(header["to"])
        when = day(self.as_of) if self.stale and self.as_of else None
        return when if when and when < self.today else None

    def _old(self, block, out):
        """A stale page says on each block whose data it shows when that data last came in (T8): "Last read Jun 16", the
        last read's day, under the block's name in Caption, or beside it on a name's chip over the sky. The foot keeps
        its one line for the whole page."""
        if not self.stale or not out or block["type"] in FIXED or re.search(r"\bas of [A-Z]", out):
            return out  # (a block whose own status already says "as of Jun 16" isn't told twice)
        when = day(self.as_of)
        if not when or when >= self.today:
            return out
        words = "Last read %s" % day_words(when, self.today)  # what the day is: the read this block shows, in the one date form
        plate = re.search(r'<h2 class="h plate[^"]*"[^>]*>.*?(?=</h2>)', out)
        if plate:
            return out[:plate.end()] + '<span class="m-old">%s</span>' % esc(words) + out[plate.end():]
        head = re.search(r"</h[23]>", out)
        if head:
            return out[:head.end()] + '<p class="m-old">%s</p>' % esc(words) + out[head.end():]
        return out

    def _otip_words(self):
        """The page's first-open tip's words (open_tip), whether or not it's been seen."""
        return open_tip(self.data.get("header") if isinstance(self.data, dict) else None, self.layout)

    def _otip(self):
        """The page's first-open tip, while its first-visit walkthrough isn't seen, kept under the main app's id for a
        main app's page; "" for none, for a page built with no root, and for a page with a tour, which says it instead."""
        words = self._otip_words()
        if not words or not self.root or self._tour_steps() or self.acts_app in self.settings.get("walkthroughs", []):
            return ""
        return open_tip_html(self.acts_app, words)

    def _tour_steps(self):
        """The page's tour as it plays (tour_of), with the newest goal this page counts for {goal} (Goals' page: any of
        theirs), so a step never names a goal another page keeps; none, and the step says its else."""
        mine = [r for r in self.goals["goals"] if self.app == "goals" or r.get("app") == self.app] if self.root else []
        newest = mine[-1].get("text") if mine else None
        return tour_of(self.column.get("tour"), newest, {b.get("id") for b in self.blocks})

    def _tour(self):
        """The tour's markup (tour_html): due once the first session has had Home's tour and its walkthrough isn't
        seen; "" for none, and for a page built with no root."""
        steps = self._tour_steps() if self.root else []
        due = bool(steps) and first_toured(self.root) and self.acts_app not in self.settings.get("walkthroughs", [])
        return tour_html(self.acts_app, steps, due)

    def _chip(self):
        """The page's next step (_next_step), made once: the band under it says what shows there instead of asking."""
        if self._step is None:
            self._step = self._next_step()
        return self._step

    def tips(self):
        """This page's tips still to show (tips_of), those due today; one at the drop place only before the page's first
        run, as it points at the way in, and the file is in after it. A page built with no root has none."""
        if not self.root:
            return []
        since = installed_on(self.root)
        here = {b.get("id") for b in self.blocks}  # a block the page draws
        return [t for t in tips_of(self.column.get("tips"), self.settings["tips"].get(self.acts_app, []), blocks=here)
                if tip_due(t, self.now.date(), since) and (t["at"] != "drop" or self.new)]


def render_blocks(layout, yours, say, data, column, root=None, now=None, run="by-hand", answers=None, move=""):
    """The one function that turns a layout into a page: (the page's HTML, its summary). Page does the work."""
    page = Page(column, layout, say=say, data=data, root=root, now=now, run=run, answers=answers, move=move, yours=yours)
    return page.html(), page.summary()


def theirs(value):
    """A dataset as it's written, the person's own: its "example" (made-up rows from the page's sample, a dict, which the
    page draws before its first run) is for the drawing alone, since Claude reads page/data/ as theirs."""
    if isinstance(value, dict) and isinstance(value.get("example"), dict):
        return {k: v for k, v in value.items() if k != "example"}
    return value


def no_examples(folder):
    """Each file in a page's data folder that an older kit wrote with an example in it, written again as the person's
    own, or gone when the example was all it held. It never raises: a build's own error is the one said."""
    try:
        names = sorted(n for n in os.listdir(folder) if n.endswith(".json"))
    except OSError:
        return
    for name in names:
        path = os.path.join(folder, name)
        doc = read_json(path)
        if not (isinstance(doc, dict) and isinstance(doc.get("example"), dict)):
            continue
        own = theirs(doc)
        try:
            if own:
                write_whole(path, json.dumps(own, ensure_ascii=False, indent=1) + "\n")
            else:
                os.remove(path)
        except OSError:
            pass


def build(plugin, record, root=None, now=None, run="by-hand", data=None, answers=None, move="", names=None):
    """Build an app's page into its record: page/data/<name>.json, page/index.html and page/summary.json.

    plugin  the plugin's folder, for column.json and layout.json.
    record  the app's record folder, which must exist: say.json is read from it, and page/ is made in it.
    data    the app's datasets by name. Returns {"path", "blocks", "bytes"}: a path and counts, never a name or a figure.
            A dataset's "example" is drawn and never written (theirs).
    names   the app's own things a question names, {"project": {id: words}} (fill_names), read from its store.
    """
    if not os.path.isdir(record):
        raise KitError("no record folder to build the page in")
    folder = os.path.join(record, "page")
    try:
        return _build(plugin, record, folder, root, now, run, data, answers, move, names)
    finally:  # even when it stops partway, or before it writes: no file of theirs keeps a made-up example
        no_examples(os.path.join(folder, "data"))


def _build(plugin, record, folder, root, now, run, data, answers, move, names):
    column = read_json(os.path.join(plugin, "column.json"))
    layout = read_json(os.path.join(plugin, "layout.json"))
    if not isinstance(column, dict) or not isinstance(layout, dict):
        raise KitError("the plugin needs its column.json and its layout.json")
    yours = read_json(os.path.join(root, "yours", "layouts", "%s.json" % column.get("id"))) if root else None
    page = Page(column, layout, say=read_json(os.path.join(record, "say.json")), data=data, root=root, now=now, run=run,
                answers=answers, move=move, yours=yours, names=names)
    text, summary = page.html(), page.summary()
    packed = json.dumps(summary, ensure_ascii=False, indent=1)
    if len(packed.encode("utf-8")) > SUMMARY_MAX:
        raise KitError("the page's summary is over 24 KB")
    if len(text.encode("utf-8")) > 1024 * 1024:
        raise KitError("the page is over 1 MB")
    for path in (folder, os.path.join(folder, "data")):
        os.makedirs(path, mode=0o700, exist_ok=True)
        os.chmod(path, 0o700)
    for name, value in sorted((data or {}).items()):
        if not isinstance(name, str) or not name.replace("-", "").replace("_", "").isalnum():
            raise KitError("a dataset's name is letters, digits, - and _, and %r isn't" % name)
        own, path = theirs(value), os.path.join(folder, "data", name + ".json")
        if own == {} and own is not value and not os.path.exists(path):
            continue  # only its example, on a block that never had data of theirs: no file, as before examples
        body = json.dumps(own, ensure_ascii=False, indent=1) + "\n"
        if len(body.encode("utf-8")) > 256 * 1024:
            raise KitError("the dataset %s is over 256 KB" % name)
        write_whole(path, body)  # an emptied one of theirs still overwrites the old
    write_whole(os.path.join(folder, "summary.json"), packed + "\n")
    write_whole(os.path.join(folder, "index.html"), text)
    return {"path": os.path.join(folder, "index.html"), "blocks": len(summary["blocks"]), "bytes": len(text.encode("utf-8"))}
