"""The suggestions a person marked "Not useful": a quiet press after one of Claude's suggestions, on Today on Home or
on a page's own, keeps that suggestion's own words in <root>/hydra/think/not-useful.json (`not-useful/v1`), so the
morning review suggests something else and every page leaves it out. Undo takes it back out. The file's shape, its 90
days and its 200 are hydralib/marks.py's.

  read(root, now)                  the marks in force, newest first
  mark(root, app, sid, said, now)  keep a page's suggestion as not useful; True when it's kept
  unmark(root, app, sid)           take its mark back out; True when there was one
  for_page(root, app, now)         the morning review's view of one page's marks: its newest 10, {"text", "why", "at"}

Python 3.9 standard library only."""
from .marks import APP, DAYS, ID, MOST, REVIEW_MOST, Kind  # noqa: F401  (APP and ID for the act script's checks)

CONTRACT = "not-useful/v1"
KIND = Kind("not-useful.json", CONTRACT)
path, read, mark, unmark, for_page = KIND.path, KIND.read, KIND.mark, KIND.unmark, KIND.for_page
