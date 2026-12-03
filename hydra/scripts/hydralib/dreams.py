"""Dreams: the morning review's last step, which files the person's last days into one memory of their world, and the
person's own changes to it. It's the main plugin's own app, with no launch agent and no Claude of its own: the review's
Claude answers its one ask, and this code checks and keeps the answer. Its page is drawn from the record kept here.

The record, <root>/hydra/dreams/ (folders 0700, files 0600, each written whole):

  memory.json        {"contract": "dreams-memory/v1", "version", "lines": [...]}, each line {"id", "kind", "line", "ev",
                     "added", "seen", "based_on"} and, on a line they said that their pages now contradict, "conflict".
                     kind: pattern or question (from their pages, ev "record"), or preference (theirs, ev "said").
                     based_on is written here, never by Claude. version counts the reviews that filed into it.
  archive/lines.jsonl   each line forgotten or expired, {"at", "why", "line", "index"}, for Bring back
  days/<date>.json   each day's digest of their pages, the last 7
  state.json         {"contract": "dreams-state/v1", "first", "days", "last", "at"}: the reviews that filed, the last
                     one's day and time
  answers.jsonl      each of their changes, {"at", "act", "row", "by"}, never their words
  home.json          home/v3, for Home, drawn from memory.json and state.json once a review has filed: "line" is the
                     newest pattern learned from their pages, "" while there's none, and never their own words

  step(root, now)              the review's input for Dreams: {"ask", "data"}, today's digest kept as it's made
  save(root, text, now)        the review's answer, checked and filed; its line
  tell, untell, forget, bring_back   the person's changes, each with its Undo (the main app's actions): each writes
                               memory.json alone, through one rename, and its Undo puts it back byte for byte
  fresh_home(root)             home.json brought up to what memory.json and state.json hold, for Home's build

Python 3.9 standard library only."""
import contextlib
import datetime
import fcntl
import json
import os
import re
import secrets

from . import files, registry

APP = "dreams"
MEMORY, STATE = "dreams-memory/v1", "dreams-state/v1"
DAYS_KEPT, ADDED_MOST, LINE_WORDS, WORDS_MOST = 7, 3, 10, 120
HOME_LINE_MOST = 60  # home/v3's line
STATES_ONLY = ("finance", "health", "network", "inbox")  # money, the body and people: a state and a word only
KINDS = ("pattern", "question")
ID = re.compile(r"m-[0-9a-f]{6}")
MON = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")

# The rules every line from the review passes (Dreams' own, held since it began): never advice on health or money, never
# a figure, a reading of the body or of money, a digit, anything private, an emoji or a long dash, at most ten words.
ADVICE = re.compile(r"\b(diagnos\w*|treat\w*|symptom\w*|medication\w*|medicine\w*|medical\w*|supplement\w*|dose\w*|"
                    r"dosage|prescri\w*|cure\w*|therap\w*|disease\w*|disorder\w*|see a doctor|you should|you must|buy|"
                    r"sell|invest\w*|trade\w*|ought|recommend\w*|advis\w*|rebalanc\w*|allocat\w*)\b", re.I)
FIGURE = re.compile("[$%€£¥₹₩₿]|\\b\\d+(\\.\\d+)?\\s?(k|bpm|lbs?|kg|hrs?|hours|mins?|usd|"
                    "dollars)\\b", re.I)
READING = re.compile(r"\b(recovery|hrv|heart rate|resting heart|strain|sleep score|calories|weight|blood|balance|"
                     r"net worth|spending|savings|budget|income|debt|portfolio value|holdings?|ticker)\b", re.I)
PRIVATE = (re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b"),
           re.compile(r"(?:\+\d{1,3}[\s.-]?)?(?:\(\d{3}\)|\b\d{3})[\s.-]\d{3}[\s.-]\d{4}\b|\+\d{10,15}\b"),
           re.compile(r"sk-ant-[A-Za-z0-9_-]{20,}|\bsk-[A-Za-z0-9_-]{32,}|\bgh[pousr]_[A-Za-z0-9]{36}\b|\bAKIA[0-9A-Z]{16}\b"
                      r"|-----BEGIN [A-Z ]*PRIVATE KEY-----|\b(?:key|token|secret|password)\s*[:=]\s*\S{8,}", re.I),
           re.compile(r"/Users/[^/\s]+/|~/"), re.compile(r"\d{9,}"), re.compile(r"://|www\.", re.I),
           re.compile(r"\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,}\b", re.I))  # a bare address, as made-up.example
EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿️]")
TASK = re.compile(r"\b(await\w*|waiting|pending|to-?dos?|backlog|overdue|approv\w*|follow[- ]?ups?|deadlines?|"
                  r"get(?:s|ting)? done|items?|tasks?)\b", re.I)
TIMING = re.compile(r"^\s*(when|how soon|by when|how long until)\b", re.I)

ASK = ("File the person's last days into Dreams' memory of their world, from the data alone: patterns that hold, and "
       "open questions about where things are heading. You only think: nothing you write is acted on or sent, and you "
       "never advise on health or money. Answer with one JSON object and nothing else: "
       "{\"added\": [{\"kind\": \"pattern\" or \"question\", \"line\": \"...\"}], \"expired\": [\"<id>\"], "
       "\"conflicts\": [{\"id\": \"<id>\", \"why\": \"...\"}], \"still\": [\"<id>\"]}. "
       "added: at most three new lines the days show that the memory doesn't hold yet. A pattern needs two or more of "
       "the days. An open question is about direction, what they want or what is changing, never when something gets "
       "done. Never a preference: only they say those. "
       "expired: the ids of memory lines from their pages that the days no longer bear out. "
       "conflicts: a line they said that their pages now contradict, and why. "
       "still: the ids of memory lines from their pages that the days still show. "
       "Every line and why is at most ten words, plain and general: no names of people or places, no numbers or "
       "dates, no money, no readings of the body, no advice, and never about waiting items or to-dos. A line never "
       "repeats a page's suggestion: it says what the days show. Empty lists are right, and usual: most days add "
       "nothing.")


class Refused(Exception):
    """One plain line on why nothing was kept."""


def record(root):
    return os.path.join(root, "hydra", APP)


def _p(root, *parts):
    return os.path.join(record(root), *parts)


def words(s):
    return len([w for w in str(s).split() if re.search(r"[A-Za-z0-9]", w)])


def problems(line, most=LINE_WORDS):
    """Why a line from the review can't be kept, or [] when it can."""
    s = str(line or "").strip()
    if not s:
        return ["empty"]
    out = []
    if "\n" in s or "|" in s or "<" in s or ">" in s:
        out.append("not one plain line")
    for name, rx in (("an advice phrase", ADVICE), ("a figure", FIGURE), ("a reading", READING),
                     ("an emoji", EMOJI), ("about waiting or to-dos", TASK)):
        if rx.search(s):
            out.append(name)
    if re.search(r"\d", s):
        out.append("a digit")
    if chr(0x2014) in s or chr(0x2013) in s:
        out.append("a long dash")
    if words(s) > most:
        out.append("over %d words" % most)
    if any(rx.search(s) for rx in PRIVATE):
        out.append("something private")
    return out


def strip_digits(text):
    """A page's line as Dreams reads it: every count, time and figure gone, so no number reaches the memory."""
    s = re.sub(r"\b\d{1,2}:\d{2}\b", "", str(text))
    s = re.sub("[$%€£¥₹₩₿]?\\d[\\d,.]*%?", "", s)
    s = re.sub(r"\(\s*\)", "", s)
    s = re.sub(r"\s+([,.;:])", r"\1", s)
    return " ".join(s.split()).strip(" ,;:")


def norm(s):
    return " ".join(re.findall(r"[a-z]+", str(s).lower()))


def given_day(on, today):
    """A day as the review is given it: its date in the pages' one form, and its weekday apart, since a pattern may be
    about one; never the two run together."""
    return {"day": day_words(on, today), "weekday": WEEKDAYS[on.weekday()]}


def short(d):
    return "%s %d" % (MON[d.month - 1], d.day)


def day_words(d, today):
    """A day in every page's one date form: "Jan 25", the day always kept, with its year only when it's a year or more
    from today, either way: "Jan 25, 2025". No weekday for a day gone by."""
    try:
        on, back = today.replace(year=today.year + 1), today.replace(year=today.year - 1)
    except ValueError:  # February 29
        on, back = today.replace(year=today.year + 1, day=28), today.replace(year=today.year - 1, day=28)
    return short(d) + (", %d" % d.year if d >= on or d <= back else "")


@contextlib.contextmanager
def _locked(root, wait=True):
    """One writer at a time, the review's save, a change of theirs or home.json's draw: flock on
    <root>/hydra/locks/dreams.lock, an empty file. Without wait it's taken at once or not at all. Yields whether it's
    held."""
    files.folder(os.path.join(root, "hydra", "locks"))
    fd = os.open(os.path.join(root, "hydra", "locks", APP + ".lock"), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            if wait:
                raise
            yield False
            return
        yield True
    finally:
        os.close(fd)


# ---- the day -----------------------------------------------------------------------------------------------------

def _page_day(entry, now):
    """One installed page's day as Dreams reads it, from what it already writes for Home: its state and word, and
    for a page whose words are its own (not money, the body or people), its line, headline and insights, every
    digit gone and anything private left out."""
    rec = entry.get("record") or ""
    home = files.read_json(os.path.join(rec, "home.json"), {})
    say = files.read_json(os.path.join(rec, "say.json"), {})
    home = home if isinstance(home, dict) else {}
    say = say if isinstance(say, dict) else {}
    out = {"page": str(entry.get("title") or entry["id"]), "ran": bool(say),
           "state": home.get("state") if isinstance(home.get("state"), str) else "new"}
    if entry["id"] in STATES_ONLY:  # whether it ran, and its state: never its words
        return out
    word = home.get("word") if isinstance(home.get("word"), str) else ""
    if word and not problems(strip_digits(word), 3):
        out["word"] = strip_digits(word)

    def kept(text):
        s = strip_digits(text) if isinstance(text, str) else ""
        return s if s and not any(rx.search(s) for rx in PRIVATE) and len(s) <= 160 else ""
    for key, value in (("line", home.get("line")), ("headline", say.get("headline"))):
        if kept(value):
            out[key] = kept(value)
    insights = [kept(i.get("text")) for i in say.get("insights") or [] if isinstance(i, dict)]
    if any(insights):
        out["insights"] = [i for i in insights if i][:3]
    return out


def digest(root, now):
    """Today's day: each installed page's, in the registry's order, Hydra-OS and Dreams apart."""
    pages = [_page_day(a, now) for a in registry.read(root).get("apps", [])
             if isinstance(a, dict) and isinstance(a.get("id"), str) and a.get("kind") != "main" and a["id"] != APP]
    return {"day": now.date().isoformat(), "pages": pages}


def history(root):
    """The days kept, newest first, at most seven."""
    folder = _p(root, "days")
    try:
        names = sorted((n for n in os.listdir(folder) if re.fullmatch(r"\d{4}-\d\d-\d\d\.json", n)), reverse=True)
    except OSError:
        return []
    out = []
    for n in names[:DAYS_KEPT]:
        doc = files.read_json(os.path.join(folder, n), None)
        if isinstance(doc, dict) and isinstance(doc.get("pages"), list):
            out.append(doc)
    return out


def _keep_day(root, day):
    files.write_json(_p(root, "days", day["day"] + ".json"), day)
    folder = _p(root, "days")
    names = sorted(n for n in os.listdir(folder) if re.fullmatch(r"\d{4}-\d\d-\d\d\.json", n))
    for n in names[:-DAYS_KEPT]:
        os.unlink(os.path.join(folder, n))


# ---- the memory --------------------------------------------------------------------------------------------------

def read_memory(root):
    doc = files.read_json(_p(root, "memory.json"), {})
    if not isinstance(doc, dict) or doc.get("contract") != MEMORY or not isinstance(doc.get("lines"), list):
        return {"contract": MEMORY, "version": 0, "lines": []}
    lines = [x for x in doc["lines"] if isinstance(x, dict) and isinstance(x.get("id"), str) and ID.fullmatch(x["id"])
             and x.get("kind") in KINDS + ("preference",) and isinstance(x.get("line"), str)]
    return {"contract": MEMORY, "version": doc.get("version") if isinstance(doc.get("version"), int) else 0,
            "lines": lines}


def read_state(root):
    doc = files.read_json(_p(root, "state.json"), {})
    return doc if isinstance(doc, dict) and doc.get("contract") == STATE else {"contract": STATE, "first": None,
                                                                              "days": 0, "last": None, "at": None}


def based_on(x, days, now):
    """What a line is based on, in code: a pattern's days seen of those kept, a question's first day, or the day they
    said it."""
    today = now.date()
    added = _day_of(x.get("added")) or today
    if x.get("ev") == "said":
        return "You told Claude this on %s." % day_words(added, today)
    if x["kind"] == "question":
        return "Watching since %s." % day_words(added, today)
    filed = {d["day"] for d in days}
    seen = len([s for s in x.get("seen") or [] if s in filed]) or 1
    return "Seen on %d of the last %d days." % (seen, max(len(filed), seen))


def _day_of(s):
    try:
        return datetime.date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


def _new_id(doc, root):
    taken = {x.get("id") for x in doc["lines"] if isinstance(x, dict)} | \
        {(a.get("line") or {}).get("id") for a in _archive(root) if isinstance(a.get("line"), dict)}
    while True:
        i = "m-" + secrets.token_hex(3)
        if i not in taken:
            return i


def _archive(root):
    return [x for x in files.read_lines(_p(root, "archive", "lines.jsonl")) if isinstance(x, dict)]


def _to_archive(root, line, why, now, index=None):
    """A line leaving the memory, with its place there when Bring back may put it there again."""
    entry = {"at": now.replace(microsecond=0).isoformat(), "why": why, "line": line}
    if index is not None:
        entry["index"] = index
    files.append_line(_p(root, "archive", "lines.jsonl"), entry)


def _write_memory(root, lines, now):
    """The review's filing: the memory's next version, each line's based_on drawn again from the days kept."""
    before = read_memory(root)
    days = history(root)
    for x in lines:
        x["based_on"] = based_on(x, days, now)
    mem = {"contract": MEMORY, "version": before["version"] + 1, "lines": lines}
    files.write_json(_p(root, "memory.json"), mem)
    return mem


# ---- Home's line ---------------------------------------------------------------------------------------------------

def home_doc(root):
    """home/v3 for Home, drawn from memory.json and state.json alone, so it's the same whenever they are: the newest
    pattern learned from their pages of at most 60 characters, "" with none, as of the last review that filed. Never a
    line they told Claude: those are their own words, which no home.json holds. None before the first review."""
    at = read_state(root).get("at")
    if not isinstance(at, str) or not at:
        return None
    learned = [(str(x.get("added") or ""), i, x["line"]) for i, x in enumerate(read_memory(root)["lines"])
               if x["kind"] == "pattern" and x.get("ev") != "said" and len(x["line"]) <= HOME_LINE_MOST]
    return {"contract": "home/v3", "id": APP, "state": "ok", "as_of": at, "word": "learned" if learned else "learning",
            "line": max(learned)[2] if learned else "", "days": None, "suggest": None, "questions": [], "move": None,
            "dates": [], "updated_at": at}


def _home(root):
    """home.json written when what it's drawn from says otherwise. True when it wrote."""
    doc = home_doc(root)
    if doc is None or files.read_json(_p(root, "home.json"), None) == doc:
        return False
    files.write_json(_p(root, "home.json"), doc)
    return True


def fresh_home(root):
    """home.json brought up to memory.json and state.json for Home's build, after a change of theirs, which writes
    memory.json alone. Never while a review or a change holds the lock (the next call does it), and never raises. True
    when it wrote."""
    try:
        if not os.path.isdir(record(root)):
            return False
        with _locked(root, wait=False) as held:
            return _home(root) if held else False
    except (OSError, ValueError):
        return False


# ---- the review's step ---------------------------------------------------------------------------------------------

def step(root, now=None):
    """Dreams' input for the review, {"ask", "data"}: the last seven days of their pages, today's kept as it's made,
    and the memory's lines, each with its id and where it came from."""
    now = now or datetime.datetime.now().astimezone()
    with _locked(root):
        _keep_day(root, digest(root, now))
    days = history(root)
    mem = read_memory(root)
    today = now.date()
    data = {"today": day_words(today, today), "days_kept": len(days),
            "days": [dict(given_day(_day_of(d["day"]) or today, today), pages=d["pages"]) for d in days],
            "memory": [{"id": x["id"], "kind": x["kind"], "line": x["line"], "from": x.get("ev") or "record"}
                       for x in mem["lines"]]}
    from . import journal  # lazily: the journal keeps its notes under this lock
    areas = journal.step_data(root, today)
    journal.asked(root)  # kept for its save
    if areas:  # only an area with enough of their notes is given, so a read comes only once it has them
        data["journal"] = areas
        return {"ask": ASK + " " + journal.ASK, "data": data}
    return {"ask": ASK, "data": data}


def _checked(mem, got, days_kept):
    """The answer as it may be kept, or None for one that isn't Dreams' shape."""
    keys = ("added", "expired", "conflicts", "still", "reads")  # reads: the journal's, when it was given
    if not isinstance(got, dict) or set(got) - set(keys) or any(not isinstance(got.get(k, []), list) for k in keys):
        return None
    record_ids = {x["id"] for x in mem["lines"] if x.get("ev") != "said"}
    said_ids = {x["id"] for x in mem["lines"] if x.get("ev") == "said"}
    known = {norm(x["line"]) for x in mem["lines"]}

    def ids(values, allowed):
        out = []
        for v in values:
            i = v.get("id") if isinstance(v, dict) else v
            if isinstance(i, str) and i in allowed and i not in out:
                out.append(i)
        return out
    added = []
    for x in got.get("added", []):
        line = " ".join(str(x.get("line") or "").split()) if isinstance(x, dict) else ""
        if not isinstance(x, dict) or x.get("kind") not in KINDS or problems(line) or norm(line) in known \
                or norm(line) in {norm(a["line"]) for a in added}:
            continue
        if (x["kind"] == "pattern" and days_kept < 2) or (x["kind"] == "question" and TIMING.search(line)):
            continue
        added.append({"kind": x["kind"], "line": line})
    conflicts = []
    for x in got.get("conflicts", []):
        why = " ".join(str(x.get("why") or "").split()) if isinstance(x, dict) else ""
        if isinstance(x, dict) and x.get("id") in said_ids and not problems(why):
            conflicts.append({"id": x["id"], "why": why})
    return {"added": added[:ADDED_MOST], "expired": ids(got.get("expired", []), record_ids), "conflicts": conflicts,
            "still": ids(got.get("still", []), record_ids), "reads": got.get("reads", [])}


def save(root, text, now=None):
    """The review's answer to Dreams' ask, checked and filed: its new lines, the lines still shown, those expired to the
    archive, and a line they said that their pages now contradict. Its line; Refused for an answer that isn't
    Dreams' shape, with nothing written."""
    now = now or datetime.datetime.now().astimezone()
    try:
        got = json.loads(text)
    except (TypeError, ValueError):
        raise Refused("Dreams' answer isn't JSON: answer with the one object its ask describes.")
    with _locked(root):
        mem, days = read_memory(root), history(root)
        ans = _checked(mem, got, len(days))
        if ans is None:
            raise Refused("Dreams' answer isn't its shape: added, expired, conflicts and still, each a list, and "
                          "reads when the journal was given.")
        today = now.date().isoformat()
        lines = []
        for x in mem["lines"]:
            if x["id"] in ans["expired"]:
                _to_archive(root, x, "expired", now)
                continue
            x = dict(x)
            if x["id"] in ans["still"] and today not in (x.get("seen") or []):
                x["seen"] = (x.get("seen") or []) + [today]
            x.pop("conflict", None)  # a conflict holds while each day's review still finds it
            for c in ans["conflicts"]:
                if c["id"] == x["id"]:
                    x["conflict"] = c["why"]
            lines.append(x)
        for a in ans["added"]:
            lines.append({"id": _new_id({"lines": lines}, root), "kind": a["kind"], "line": a["line"], "ev": "record",
                          "added": today, "seen": [today]})
        _write_memory(root, lines, now)
        st = read_state(root)
        filed = st.get("days") if isinstance(st.get("days"), int) and not isinstance(st.get("days"), bool) else 0
        files.write_json(_p(root, "state.json"), {"contract": STATE, "first": st.get("first") or today,
                                                  "days": filed + (st.get("last") != today), "last": today,
                                                  "at": now.replace(microsecond=0).isoformat()})
        _home(root)
        from . import journal  # lazily, as in step
        wrote = journal.save_reads(root, ans["reads"], now)  # under this lock, which the journal's writes take
    n = len(ans["added"])
    line = ("Dreams kept %s new line%s." % ("one" if n == 1 else n, "" if n == 1 else "s")) if n else \
        "Dreams filed today, with nothing new to keep."
    return line + (" The journal has %s new read%s." % ("one" if wrote == 1 else wrote, "" if wrote == 1 else "s")
                   if wrote else "")


# ---- their own changes ---------------------------------------------------------------------------------------------
# Each writes memory.json alone, through one rename, and only then appends its line to answers.jsonl (and a forgotten
# line to the archive), so a change is made whole or not at all. Each Undo puts memory.json back byte for byte: the
# lines Dreams doesn't read stay as they were, a line brought back takes its old place, and the version is the
# review's alone.

def _log(root, act, row, now):
    files.append_line(_p(root, "answers.jsonl"), {"at": now.replace(microsecond=0).isoformat(), "act": act, "row": row,
                                                  "by": os.environ.get("HYDRA_BY", "page")})


def _raw(root):
    """memory.json as it is, each line kept whatever its shape; a fresh memory when there's none in Dreams' shape."""
    doc = files.read_json(_p(root, "memory.json"), None)
    if not isinstance(doc, dict) or doc.get("contract") != MEMORY or not isinstance(doc.get("lines"), list):
        return {"contract": MEMORY, "version": 0, "lines": []}
    return doc


def _put(root, doc):
    """memory.json whole. One that no review has filed into, with no line left, is no file at all, as before the
    first change."""
    if not doc["lines"] and not doc.get("version"):
        try:
            os.unlink(_p(root, "memory.json"))
        except FileNotFoundError:
            pass
        return
    files.write_json(_p(root, "memory.json"), doc)


def _at(doc, row):
    return next((i for i, x in enumerate(doc["lines"]) if isinstance(x, dict) and x.get("id") == row), None)


def said_line(said):
    """Their words as Dreams keeps them: typed words as the route takes them (one line, no control character, address,
    link, key or home folder), with nothing else private either; Refused for words it can't keep."""
    from . import act as route  # lazily: the route's own rule for typed words, so the script refuses what it refuses
    line = route.words(said, WORDS_MOST) if isinstance(said, str) else None
    if line is None or any(rx.search(line) for rx in PRIVATE) or "<" in line or ">" in line:
        raise Refused("Claude keeps one plain line of %d characters at most, with no address or number to reach "
                      "anyone." % WORDS_MOST)
    return line


def where(root, row):
    """Where a line is: "said" or "learned" in the memory, "archived" when only the archive holds it, else None."""
    doc = _raw(root)
    i = _at(doc, row)
    if i is not None:
        return "said" if doc["lines"][i].get("ev") == "said" else "learned"
    return "archived" if row in rows(root) else None


def tell(root, said, now=None):
    """Something they tell Claude to keep in mind, as a preference of theirs, after every line already there:
    (its line, its id); Refused for words Dreams can't keep."""
    now = now or datetime.datetime.now().astimezone()
    line = said_line(said)
    with _locked(root):
        doc = _raw(root)
        mid = _new_id(doc, root)
        x = {"id": mid, "kind": "preference", "line": line, "ev": "said", "added": now.date().isoformat()}
        x["based_on"] = based_on(x, [], now)
        _put(root, dict(doc, lines=doc["lines"] + [x]))
        _log(root, "tell", mid, now)
    return "Claude will keep that in mind.", mid


def untell(root, row, now=None):
    """tell's Undo: the line they said, gone as if never said. True when there was one."""
    now = now or datetime.datetime.now().astimezone()
    with _locked(root):
        doc = _raw(root)
        i = _at(doc, row)
        if i is None or doc["lines"][i].get("ev") != "said":
            return False
        _put(root, dict(doc, lines=doc["lines"][:i] + doc["lines"][i + 1:]))
        _log(root, "untell", row, now)
    return True


def forget(root, row, now=None):
    """A line of the memory to the archive, with its place ("Not right?"). True when there was one."""
    now = now or datetime.datetime.now().astimezone()
    with _locked(root):
        doc = _raw(root)
        i = _at(doc, row)
        if i is None:
            return False
        _put(root, dict(doc, lines=doc["lines"][:i] + doc["lines"][i + 1:]))
        _to_archive(root, doc["lines"][i], "forgot", now, i)
        _log(root, "forget", row, now)
    return True


def bring_back(root, row, now=None):
    """forget's Undo: the line back from the archive as it was, in its old place. True when it came back."""
    now = now or datetime.datetime.now().astimezone()
    with _locked(root):
        doc = _raw(root)
        if _at(doc, row) is not None:
            return False
        found = next((a for a in reversed(_archive(root)) if isinstance(a.get("line"), dict)
                      and a["line"].get("id") == row), None)
        if found is None:
            return False
        i = found.get("index")
        if not isinstance(i, int) or isinstance(i, bool) or not 0 <= i <= len(doc["lines"]):
            i = len(doc["lines"])
        _put(root, dict(doc, lines=doc["lines"][:i] + [found["line"]] + doc["lines"][i:]))
        _log(root, "bring-back", row, now)
    return True


def told(root):
    """The ids untell may name: each line of the memory that they told Claude."""
    return sorted(x["id"] for x in _raw(root)["lines"] if isinstance(x, dict) and x.get("ev") == "said"
                  and isinstance(x.get("id"), str) and ID.fullmatch(x["id"]))


def rows(root):
    """The ids a change of theirs may name: each line of the memory, and each in the archive, for Bring back."""
    return sorted({x["id"] for x in _raw(root)["lines"] if isinstance(x, dict) and isinstance(x.get("id"), str)
                   and ID.fullmatch(x["id"])} |
                  {a["line"]["id"] for a in _archive(root) if isinstance(a.get("line"), dict)
                   and isinstance(a["line"].get("id"), str) and ID.fullmatch(a["line"]["id"])})
