"""The suggestions a person marked "Not useful": a quiet press after one of Claude's suggestions, on Today on Home or
on a page's own, keeps that suggestion's own words here, so the morning review suggests something else and every page
leaves it out. Undo takes it back out.

<root>/hydra/think/not-useful.json, written whole, mode 0600:

    {"contract": "not-useful/v1", "marks": [{"at", "app", "id", "text", "why"}, ...]}

newest first. `app` is the page the suggestion was on and `id` its id in that page's say.json; `text` and `why` are its
own words, kept at the press, since the page's next run writes a new say.json. A mark lasts 90 days, and at most 200
are kept.

  read(root, now)                  the marks in force, newest first
  mark(root, app, sid, said, now)  keep a page's suggestion as not useful; True when it's kept
  unmark(root, app, sid)           take its mark back out; True when there was one
  for_page(root, app, now)         the morning review's view of one page's marks: its newest 10, {"text", "why", "at"}

Python 3.9 standard library only."""
import datetime
import os
import re

from . import files

CONTRACT = "not-useful/v1"
DAYS, MOST, REVIEW_MOST = 90, 200, 10
TEXT_MOST, WHY_MOST = 120, 140  # a suggestion's own limits in say.json
APP = re.compile(r"[a-z][a-z0-9-]{0,39}")
ID = re.compile(r"[A-Za-z0-9._:][A-Za-z0-9._:-]{0,63}")


def path(root):
    return os.path.join(root, "hydra", "think", "not-useful.json")


def _plain(text, most):
    text = " ".join(text.split()) if isinstance(text, str) else ""
    return text if 0 < len(text) <= most and not any(ord(c) < 32 for c in text) else ""


def _at(mark):
    try:
        at = datetime.datetime.fromisoformat(mark.get("at"))
    except (TypeError, ValueError):
        return None
    return at if at.tzinfo else None


def _kept(mark):
    """A mark in its shape, or None."""
    if not isinstance(mark, dict) or not isinstance(mark.get("app"), str) or not APP.fullmatch(mark["app"]) \
            or not isinstance(mark.get("id"), str) or not ID.fullmatch(mark["id"]) or _at(mark) is None:
        return None
    text = _plain(mark.get("text"), TEXT_MOST)
    if not text:
        return None
    return {"at": mark["at"], "app": mark["app"], "id": mark["id"], "text": text,
            "why": _plain(mark.get("why"), WHY_MOST)}


def read(root, now=None):
    """The marks in force, newest first: each in its shape, from the last 90 days, at most 200."""
    now = now or datetime.datetime.now().astimezone()
    doc = files.read_json(path(root), {})
    marks = doc.get("marks") if isinstance(doc, dict) and doc.get("contract") == CONTRACT else None
    out = [m for m in (_kept(x) for x in marks or []) if m and now - _at(m) <= datetime.timedelta(days=DAYS)]
    out.sort(key=_at, reverse=True)
    return out[:MOST]


def _write(root, marks):
    files.write_json(path(root), {"contract": CONTRACT, "marks": marks[:MOST]})


def mark(root, app, sid, said, now=None):
    """Keep a page's suggestion as not useful, `said` being its entry in that page's say.json: its own words and why,
    as the newest mark, in place of an earlier mark of the same suggestion. False, and nothing written, for a
    suggestion with no words of its own."""
    now = now or datetime.datetime.now().astimezone()
    new = _kept({"at": now.replace(microsecond=0).isoformat(), "app": app, "id": sid,
                 "text": said.get("text") if isinstance(said, dict) else None,
                 "why": said.get("why") if isinstance(said, dict) else None})
    if new is None:
        return False
    _write(root, [new] + [m for m in read(root, now) if (m["app"], m["id"]) != (app, sid)])
    return True


def unmark(root, app, sid, now=None):
    """Take a suggestion's mark back out, and with none left, the file too, so an Undo puts back what was there before
    the first mark. False, and nothing written, when it has none."""
    marks = read(root, now)
    left = [m for m in marks if (m["app"], m["id"]) != (app, sid)]
    if len(left) == len(marks):
        return False
    if left:
        _write(root, left)
    else:
        try:
            os.unlink(path(root))
        except FileNotFoundError:
            pass
    return True


def for_page(root, app, now=None):
    """One page's marks as the morning review is given them: its newest 10, each {"text", "why", "at"}, `at` its day."""
    mine = [m for m in read(root, now) if m["app"] == app]
    return [{"text": m["text"], "why": m["why"], "at": m["at"][:10]} for m in mine[:REVIEW_MOST]]
