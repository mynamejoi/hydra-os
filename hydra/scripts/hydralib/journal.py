"""The Journal: the person's own notes, and Claude's one read of each of their areas once it has enough of them.

  <root>/hydra/journal/notes.json   {"contract": "journal-notes/v1", "notes": [{"id", "at", "words", "from", "area"}]},
                                    oldest first. Its one writer is the main app's `note`, with Undo `unnote`.
  <root>/hydra/journal/asked.json   what tonight's review was given, kept at its step for its save, then gone
  <root>/hydra/journal/given.json   {"contract": "journal-given/v1", "areas": {area: {"note", "not_right"}}}: what
                                    each area's last review was given, so it's given again only for something new
  <root>/hydra/journal/reads.json   {"contract": "journal-reads/v1", "reads": [{"id", "area", "read", "because",
                                    "move", "at", "notes", "not_right"?}]}, at most one an area, written by the nightly
                                    review only, and only for an area with READ_AFTER notes or more. "Not right?"
                                    (`forget-read`) marks one, and its Undo `bring-back-read` takes the mark off.

A note is the person's own words, one plain line, kept as they wrote it: it never goes into home.json, a page's say.json
or any file another page reads. An area shows once the person has it: goals and thoughts always, health once
Wellbeing is added, projects once Building or Content is, and money once Finance is. Each change is one rename of one
file, under Dreams' lock, which the review's save holds too; a file left with nothing in it is no file, so each Undo
puts things back byte for byte. Python 3.9 standard library only."""
import datetime
import os
import re
import secrets

from . import dreams, files, registry

NOTES, READS, GIVEN = "journal-notes/v1", "journal-reads/v1", "journal-given/v1"
ASKED = "asked.json"  # what tonight's review was given, kept at its step for its save
WORDS_MOST = 500
AREAS = ("goals", "thoughts", "health", "projects", "money")
AREA_APP = {"health": ("health",), "projects": ("building", "content"), "money": ("finance",)}  # once one is added
FROMS = ("today", "chat")
READ_AFTER = 5  # an area's notes before Claude writes its read of it
GIVEN_MOST = 12  # an area's newest notes, given to the review
READ_MOST, WHY_MOST = 200, 120  # characters of a read, and of its because and its move
SAVED, TAKEN = "Saved to your journal.", "Taken out of your journal."
SET_ASIDE, BACK = "That read won't show again.", "It's back."
# what a read never says: a health judgment, a call about their body or mind, or a cure
HEALTH_CALL = re.compile(r"\b(diagnos\w*|disorders?|depress\w*|anxiety|anxious|illness\w*|diseases?|symptoms?|"
                         r"medicat\w*|medicine|prescri\w*|therap\w*|obes\w*|overweight|underweight|unhealthy|"
                         r"addict\w*|bmi|blood pressure|insomnia|burn-?out|calori\w*|diet\w*|weight\w*|weigh-?ins?|"
                         r"kilos?|kgs?|lbs?|body|bodies|belly|waist\w*|slimm\w*|bloat\w*|food\w*|meals?|breakfast\w*|"
                         r"lunch\w*|dinner\w*|dessert\w*|snack\w*|sugar\w*|carbs?|fat|fats|fasting|fasted|fasts|eat|"
                         r"eats|eating|eaten|ate|overeat\w*|binge\w*|portions?|hungry|hunger|appetite|drink\w*|drank|"
                         r"alcohol|wines?|beers?|drunk|coffee|caffeine|weigh|weighs|weighed|slim|slimmer|fatter|"
                         r"thinner|heavier|skinny)\b|\bweigh(?:ed|s)? in\b", re.I)
POUNDS = re.compile(r"\bpounds?\b", re.I)  # a weight, but for the money area's own reads
SECOND = re.compile(r"[.!?]\s+\S")  # a second sentence
# what a note never keeps: an address, a number to reach anyone, a key or a home folder (Dreams' own list, but for its
# rule for a site's name, which SITE below holds more narrowly)
PRIVATE = dreams.PRIVATE[:-1]
# a site's name, which the route's own list of endings may lack ("made-up.example", "kids.museum", "bakery.shop"): a
# dotted name whose ending, all lowercase or all capitals, is a country's two letters or three letters or more, but a
# file's type. So "Node.js" (no country's), "app.py", "the slides.pdf" and a missed space before a capitalised word
# ("the book.Then") are kept.
COUNTRIES = ("ac ad ae af ag ai al am ao aq ar as at au aw ax az ba bb bd be bf bg bh bi bj bm bn bo br bs bt bw by bz ca "
             "cc cd cf cg ch ci ck cl cm cn co cr cu cv cw cx cy cz de dj dk dm do dz ec ee eg er es et eu fi fj fk fm fo "
             "fr ga gb gd ge gf gg gh gi gl gm gn gp gq gr gs gt gu gw gy hk hm hn hr ht hu id ie il im in io iq ir is it "
             "je jm jo jp ke kg kh ki km kn kp kr kw ky kz la lb lc li lk lr ls lt lu lv ly ma mc md me mg mh mk ml mm mn "
             "mo mp mq mr ms mt mu mv mw mx my mz na nc ne nf ng ni nl no np nr nu nz om pa pe pf pg ph pk pl pm pn pr ps "
             "pt pw py qa re ro rs ru rw sa sb sc sd se sg sh si sk sl sm sn so sr ss st su sv sx sy sz tc td tf tg th tj "
             "tk tl tm tn to tr tt tv tw tz ua ug uk us uy uz va vc ve vg vi vn vu wf ws ye yt za zm zw").split()
# a file's type people name in a journal: documents, sheets, slides, pictures, sound, video, archives and code, the
# few that are a site's ending too (md, mobi, mov, py, rs, zip) taken as the file
FILE_TYPES = ("pdf txt rtf doc docx odt pages md epub mobi xls xlsx csv tsv ods numbers ppt pptx odp key jpg jpeg png "
              "gif heic heif webp svg tif tiff bmp psd raw wav aif aiff flac aac ogg opus mov mkv avi webm zip rar dmg "
              "pkg iso tar tgz html htm css scss json xml yaml yml toml ini cfg log py rs cpp hpp java swift sql ipynb "
              "jsx tsx vue mjs cjs lock plist").split()
SITE = re.compile(r"(?<![\w-])(?<![\w-]\.)[\w-]+(?:\.[\w-]+)*\.(?!(?:%s)(?![a-z]))(%s|[a-z]{3,})(?!\.?[\w-])"
                  % ("|".join(FILE_TYPES), "|".join(COUNTRIES)), re.I)  # a run of dots may come before it, as "So..."
SITE_SAID = "A note can't keep a website's name. If a dot joins two words, put a space after it."


class Refused(Exception):
    """A change the journal can't make, with a line that says why."""


def _p(root, name):
    return os.path.join(root, "hydra", "journal", name)


def areas(root):
    """The areas the person has, in AREAS' order: goals and thoughts always, the others once their page is added."""
    ids = {a.get("id") for a in registry.read(root).get("apps", []) if isinstance(a, dict)}
    return [a for a in AREAS if a not in AREA_APP or ids & set(AREA_APP[a])]


def _doc(root, name, contract, key):
    doc = files.read_json(_p(root, name), None)
    if not isinstance(doc, dict) or doc.get("contract") != contract or not isinstance(doc.get(key), list):
        return {"contract": contract, key: []}
    return doc


def _put(root, name, doc, key):
    """The file whole, by one rename, or no file (and no folder left empty) when it holds nothing."""
    path = _p(root, name)
    if doc[key]:
        files.folder(os.path.dirname(path))
        files.write_json(path, doc)
        return
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass
    try:
        os.rmdir(os.path.dirname(path))  # only when nothing else is in it
    except OSError:
        pass


def _new_id(prefix, taken):
    while True:
        i = prefix + secrets.token_hex(3)
        if i not in taken:
            return i


def _good_note(n):
    return isinstance(n, dict) and isinstance(n.get("id"), str) and isinstance(n.get("words"), str) \
        and n.get("area") in AREAS


def notes(root):
    """Their notes as kept, oldest first, each in the journal's shape."""
    return [n for n in _doc(root, "notes.json", NOTES, "notes")["notes"] if _good_note(n)]


def reads(root):
    """Claude's reads as kept, one an area at most, in AREAS' order."""
    got = {}
    for r in _doc(root, "reads.json", READS, "reads")["reads"]:
        if isinstance(r, dict) and isinstance(r.get("id"), str) and r.get("area") in AREAS:
            got[r["area"]] = r
    return [got[a] for a in AREAS if a in got]


def note_rows(root):
    """The ids unnote may name."""
    return [n["id"] for n in notes(root)]


def read_rows(root):
    """The ids forget-read and bring-back-read may name."""
    return [r["id"] for r in reads(root)]


# ---- their own changes ---------------------------------------------------------------------------------------------

def note_words(said):
    """Their words as the journal keeps them: typed words as the route takes them (one line, no control character,
    link, key or home folder), up to WORDS_MOST, with no address, number to reach anyone or site's name (SITE);
    Refused otherwise."""
    from . import act as route  # lazily: the route's own rule for typed words, so the script refuses what it refuses
    line = route.words(said, WORDS_MOST) if isinstance(said, str) else None
    if line is None or any(rx.search(line) for rx in PRIVATE):
        raise Refused("A note is one plain line of %d characters at most, with no address, link or number to reach "
                      "anyone." % WORDS_MOST)
    if any(m.group(1).islower() or m.group(1).isupper() for m in SITE.finditer(line)):  # "book.Then": a missed space
        raise Refused(SITE_SAID)
    return line


def check_note(root, words, area, frm):
    """The note as it would be kept, (words, area, from); Refused for one the journal can't keep."""
    line = note_words(words)
    if area not in areas(root):
        have = areas(root)
        raise Refused("That area isn't in your journal yet: it keeps %s and %s." % (", ".join(have[:-1]), have[-1]))
    if frm not in FROMS:
        raise Refused("A note comes from Today or from the chat.")
    return line, area, frm


def note(root, words, area, frm, now=None):
    """A note of theirs, after every note already there: its id. Refused for one the journal can't keep, or when the
    notes file is there but isn't the journal's, which a note would write over."""
    now = now or datetime.datetime.now().astimezone()
    line, area, frm = check_note(root, words, area, frm)
    with dreams._locked(root):
        doc = _doc(root, "notes.json", NOTES, "notes")
        if not doc["notes"] and os.path.exists(_p(root, "notes.json")):
            raise Refused("Your journal's file can't be read just now, so nothing was saved.")
        nid = _new_id("j-", {n.get("id") for n in doc["notes"] if isinstance(n, dict)})
        x = {"id": nid, "at": now.replace(microsecond=0).isoformat(), "words": line, "from": frm, "area": area}
        _put(root, "notes.json", dict(doc, notes=doc["notes"] + [x]), "notes")
    return nid


def unnote(root, row):
    """note's Undo, or a note taken out of the Journal's list: gone as if never written. True when there was one."""
    with dreams._locked(root):
        doc = _doc(root, "notes.json", NOTES, "notes")
        kept = [n for n in doc["notes"] if not (isinstance(n, dict) and n.get("id") == row)]
        if len(kept) == len(doc["notes"]):
            return False
        _put(root, "notes.json", dict(doc, notes=kept), "notes")
    return True


def _mark(root, row, on):
    with dreams._locked(root):
        doc = _doc(root, "reads.json", READS, "reads")
        out, changed = [], False
        for r in doc["reads"]:
            if isinstance(r, dict) and r.get("id") == row and bool(r.get("not_right")) != on:
                r = dict(r)
                if on:
                    r["not_right"] = True
                else:
                    r.pop("not_right", None)
                changed = True
            out.append(r)
        if changed:
            _put(root, "reads.json", dict(doc, reads=out), "reads")
    return changed


def forget_read(root, row):
    """"Not right?" on Claude's read: it stops showing, and the next review is told. True when it changed."""
    return _mark(root, row, True)


def bring_back_read(root, row):
    """forget-read's Undo: the read shows again, byte for byte as before. True when it changed."""
    return _mark(root, row, False)


# ---- the nightly review's step -------------------------------------------------------------------------------------

ASK = ("Then the journal: for each area under \"journal\", one read of how things are going there, from the person's "
       "own notes alone, in the same object as \"reads\": [{\"area\": \"<area>\", \"read\": \"...\", \"because\": "
       "\"...\", \"move\": \"...\"}]. read: one sentence of at most twenty-five words, to them as \"you\", on what "
       "their notes show; because: what in their notes shows it; move: one small step they could take next. Plain and "
       "kind, and never a health judgment: no diagnosis, condition, symptom, medication or therapy, and nothing about "
       "their body, weight or food. No names of people or places, and no address or number to reach anyone. In a read, "
       "its because and its move, a date is the date alone, as \"Nov 30\", never with its weekday; a weekday alone, as "
       "\"on Saturday\", is only for a day ahead. An area "
       "whose last_read is not_right: they said it wasn't right, so write a different read or none. An empty list is "
       "right when their notes don't show anything yet.")


def _day(at):
    try:
        return datetime.datetime.fromisoformat(at).date()
    except (TypeError, ValueError):
        return None


def _given(root):
    """What each area's last review was given: {area: {"note": its newest note's id, "not_right": the read marked not
    right it was told of}}, kept in given.json by the review's save."""
    doc = files.read_json(_p(root, "given.json"), None)
    areas = doc.get("areas") if isinstance(doc, dict) and doc.get("contract") == GIVEN else None
    return {a: v for a, v in areas.items() if isinstance(v, dict)} if isinstance(areas, dict) else {}


def step_data(root, today=None):
    """The areas for the review: each with READ_AFTER notes or more, and a newer note than its last review was given,
    or a read marked not right that no review was told of yet, with how many notes it has, its newest notes (the day
    and their words) and its last read. [] when no area needs one, so a night with nothing new gives the review
    nothing more to read, and a review that wrote none for an area isn't asked again until a new note comes. A note's
    day is in the pages' one form, as of today (the review's own day), never with its weekday."""
    today = today or datetime.date.today()
    mine, last, told = notes(root), {r["area"]: r for r in reads(root)}, _given(root)
    out = []
    for area in areas(root):
        got = [n for n in mine if n["area"] == area]
        was, seen = last.get(area), told.get(area) or {}
        wrong = bool(was and was.get("not_right") and seen.get("not_right") != was.get("id"))
        if len(got) < READ_AFTER or (seen.get("note") == got[-1]["id"] and not wrong):
            continue
        x = {"area": area, "count": len(got),
             "notes": [{"day": dreams.day_words(_day(n.get("at")) or today, today), "words": n["words"]}
                       for n in got[-GIVEN_MOST:]]}
        if area in last:
            x["last_read"] = {"read": last[area].get("read"), "not_right": bool(last[area].get("not_right"))}
        out.append(x)
    return out


def _told_now(root):
    """{area: {"note", "not_right"}} for each area step_data gives now: its newest note, and its read marked not right."""
    mine, last = notes(root), {r["area"]: r for r in reads(root)}
    out = {}
    for x in step_data(root):
        newest = [n["id"] for n in mine if n["area"] == x["area"]][-1:]
        was = last.get(x["area"]) or {}
        out[x["area"]] = {"note": newest[0] if newest else "", "not_right": was.get("id", "") if was.get("not_right") else "",
                          "count": x["count"]}
    return out


def asked(root):
    """The review's step: what it's given, kept for its save, so a note written while it runs is never counted seen."""
    now = _told_now(root)  # kept on every night, an empty one too, so its save never reads the files again
    files.folder(os.path.dirname(_p(root, ASKED)))
    files.write_json(_p(root, ASKED), {"contract": GIVEN, "areas": now})
    return now


# a weekday's name run into a month and its day: a read keeps the date alone, as every page gives one
RUN_IN = re.compile(r"\b(?:mon|tues?|wed(?:nes)?|thu(?:rs?)?|fri|sat(?:ur)?|sun)(?:day)?\.?,?\s+"
                    r"(?=(?:jan|feb|mar|apr|may|june?|july?|aug|sept?|oct|nov|dec)[a-z]*\.?\s+\d{1,2}\b)", re.I)


def _clean(text, most, area=None):
    t = RUN_IN.sub("", " ".join(text.split())) if isinstance(text, str) else ""
    if not 1 <= len(t) <= most or any(rx.search(t) for rx in dreams.PRIVATE) or HEALTH_CALL.search(t) \
            or dreams.EMOJI.search(t) or SECOND.search(t.rstrip(".!?")) or (area != "money" and POUNDS.search(t)):
        return None
    return t


def save_reads(root, got, now=None):
    """The review's reads, kept: for each area it was given (READ_AFTER notes or more), one read, its because and its
    move, each one plain sentence and never a health judgment; the area's read before it is replaced, and an area it
    wrote none for keeps its own. The caller holds Dreams' lock, as the review's save does. How many it kept."""
    now = now or datetime.datetime.now().astimezone()
    if not isinstance(got, list):
        return 0
    doc = files.read_json(_p(root, ASKED), None)  # what this review's step gave it
    shown = doc.get("areas") if isinstance(doc, dict) and isinstance(doc.get("areas"), dict) else _told_now(root)
    given = {a: v.get("count", 0) for a, v in shown.items() if isinstance(v, dict)}
    have = {r["area"]: r for r in reads(root)}
    kept = []
    for x in got:
        if not isinstance(x, dict) or x.get("area") not in given or x["area"] in kept:
            continue
        read, because, move = (_clean(x.get("read"), READ_MOST, x["area"]), _clean(x.get("because"), WHY_MOST, x["area"]),
                               _clean(x.get("move"), WHY_MOST, x["area"]))
        if read and because and move:
            have[x["area"]] = {"id": _new_id("r-", {r["id"] for r in have.values()}), "area": x["area"], "read": read,
                               "because": because, "move": move, "at": now.replace(microsecond=0).isoformat(),
                               "notes": given[x["area"]]}
            kept.append(x["area"])
    if kept:
        _put(root, "reads.json", {"contract": READS, "reads": [have[a] for a in AREAS if a in have]}, "reads")
    if shown:  # each area given is told: its newest note then, and the not-right read it was told of
        told = _given(root)
        for area, v in shown.items():
            if isinstance(v, dict):
                told[area] = {"note": v.get("note", ""), "not_right": v.get("not_right", "")}
        _put(root, "given.json", {"contract": GIVEN, "areas": told}, "areas")
    try:
        os.unlink(_p(root, ASKED))
    except FileNotFoundError:
        pass
    return len(kept)
