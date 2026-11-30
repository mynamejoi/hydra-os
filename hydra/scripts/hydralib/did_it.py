"""The suggestions a person marked done: "I did it", beside "Not useful" after Today's suggestion on Home, keeps that
suggestion's own words in <root>/hydra/think/did-it.json (`did-it/v1`), so the morning review builds on what they did
and suggests none of it again as new. Undo takes it back out. The file's shape, its 90 days and its 200 are
hydralib/marks.py's.

  read(root, now)                  the marks in force, newest first
  mark(root, app, sid, said, now)  keep a page's suggestion as done; True when it's kept
  unmark(root, app, sid)           take its mark back out; True when there was one
  for_page(root, app, now)         the morning review's view of one page's marks: its newest 10, {"text", "why", "at"}

Python 3.9 standard library only."""
from .marks import Kind

CONTRACT = "did-it/v1"
KIND = Kind("did-it.json", CONTRACT)
path, read, mark, unmark, for_page = KIND.path, KIND.read, KIND.mark, KIND.unmark, KIND.for_page
