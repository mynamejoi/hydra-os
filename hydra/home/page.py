#!/usr/bin/env python3
"""Home, Hydra-OS's hub: the greeting, Toward your goals, a tile for each installed app with Add a
widget after them, and Claude asks, with the frame that holds every page, drawn with the main plugin's kit.

What Home says is its own; what each app found is the app's. It reads, and nothing else:
  <root>/hydra/registry.json            which apps are installed, and how each looks before it has run
  <root>/yours/goals.json, sources.json, settings.json and layouts/home.json
  each app's home.json (home/v3), and its say.json for the goals it measures
  Health's day/1 offer, found through the registry, for tonight's bedtime in the greeting
  its own files in <root>/hydra/home/: you.json {"name"} and quote.json {"text", "by"}, either of them optional
  lines.json beside it: the lines of the day, one a day by the date

It writes only <root>/hydra/home/page/: index.html and frame.html (both Home; the server shows frame.html at /), the scripts and the
stylesheet they load, summary.json and stamp. Each whole or not at all, mode 0600.

  fresh(root)                     what Home's server calls before it serves Home: it rebuilds
                                  only when something Home reads has changed, and it never raises
  python3 page.py --root DIR [--now ISO]     build it by hand, or for a test

Python 3.9, standard library only. No model call and no request.
"""
import argparse
import datetime
import hashlib
import html
import importlib.util
import json
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))


def _kit():
    folder = os.environ.get("HYDRA_KIT") or os.path.join(os.path.dirname(HERE), "kit")
    spec = importlib.util.spec_from_file_location("hydra_kit", os.path.join(folder, "kit.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


kit = _kit()
esc = kit.esc

OWN = ("home.js", "shop.js", "help.js")  # Home's own file, copied beside the page so /home/<file> serves it
FILM_DIR = os.path.join(HERE, "film")  # the welcome's film, copied beside the page whole, so /home/film/<file> serves it
FILM_TYPES = (".js", ".png", ".webp", ".jpg", ".mp4", ".json")


def film_files():
    """The welcome's film, {relative path: its bytes' path}: its files of FILM_TYPES, none hidden, in at most two
    levels (film.js, lib/, assets/). {} while it has none."""
    out = {}
    for top, dirs, names in os.walk(FILM_DIR):
        rel = os.path.relpath(top, FILM_DIR)
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and (rel == "." or rel.count(os.sep) < 1))
        for n in sorted(names):
            if not n.startswith(".") and n.endswith(FILM_TYPES):
                out[os.path.normpath(os.path.join("film", rel, n))] = os.path.join(top, n)
    return out
BAND = ("goals",)                 # Goals is the band across the top, never a tile
ENGINES = ("research", "learning", "dreams")  # they work in the background: a quiet line each under the pages, never a tile
RESEARCH_WHEN = "Research looks into your goals each Monday."  # the one truth on its timing
# The first run: Home opens as itself. Before the first goal its band is one dashed strip that says where the goal
# goes; the first goal takes its place with a soft ring, once, and one quiet line under the band, kept as seen as a tip
# is (TIPS' home-first-goal, never drawn as one).
FIRST_GOAL = ("Your first goal goes here.", "Tell Claude, in the chat beside this page, what you'd like to make happen, and it shows here.")
# While the first day's step asks for the goal, the band only says what shows there, so it isn't asked twice.
LANDED_TIP = "home-first-goal"
# The suggestion tile under the goals band: the morning review's one suggestion.
SUGGEST = {"head": "This morning\u2019s suggestion", "first": "Your first suggestion", "held": "Your latest suggestion", "new": "New this morning",
           "every": "Each morning at %s, Claude leaves you one suggestion here.",  # the review's own time (review_said)
           "practice": "From the practice review Claude just ran. Tomorrow at %s there\u2019s a new one.",
           "morning": "From this morning\u2019s review, at %s.", "yesterday": "From yesterday\u2019s review.", "on": "From the review on %s.",
           "why": "See why on %s",
           "late": "Today\u2019s suggestion comes when the Claude app is open. Open it, or say \u2018run my morning review\u2019 in the chat beside this page."}
# Until the morning review is on, Today promises no time: one quiet line in the suggestion's place, with the way to turn
# it on. A morning it hasn't run with the app closed, Today's stamp says it's waiting, as its late line does.
NOT_YET = ("Claude can leave you one suggestion here each morning.", "Say yes when it asks, or turn it on in", "Help")
# The same place in the first run, which already says what to do: when it comes, not how.
FD_TODAY = {"goal": "It starts once you have a goal.", "ask": "It starts with your morning review."}
LATE_STAMP = "Waiting for the Claude app"
NOT_SET_UP = "Not set up yet."  # a page from the Shop, just added, before its setup
# The film, in Help: what Hydra-OS does in about a minute, one day under its sky; it plays only when pressed.
FILM = ("Watch the film", "About a minute: a day with Hydra-OS, from overnight to evening. Nothing plays until you press Play.", "Watch", "overview")
SHOW_AGAIN = ("Show me around", "The film and Home's tour again, at your pace.", "Show me around")  # Help's first row: Home at ?tour=1, nothing recorded
PAGE_AROUND = "Show me around this page"  # each page with a tour, in its own section: the page at ?tour=1
# While Wellbeing offers a widget that isn't on Home, the tile names its findings.
OFFER = re.compile(r"[a-z0-9-]{1,24}")  # an offer's id
QUOTE = {"text": "First say to yourself what you would be; and then do what you have to do.", "by": "Epictetus"}  # lines.json unread
LINES = os.path.join(HERE, "lines.json")  # about ninety short public-domain lines, one a day by the date
# Home's own tips, in their order, each pointing at its part by a selector of its own: the band's first goal, where its
# moment's line (home-first-goal, the last) hasn't said it, Today's question once there is one, Today's suggestion on a
# morning the review ran, from day three; on day two only the rail's Shop; and from day three any page grows by asking
# Claude, and the sky while no city is set.
TIPS = (
    {"id": "home-goals", "block": "goals", "sel": ".m-band a.g", "text": "Your goal is here. Claude keeps it up to date.", "when": "first-visit", "done": "Got it"},
    {"id": "home-asks", "block": "today", "sel": ".m-tq .ask", "text": "Today's question saves on the page, no chat needed.", "when": "data"},
    {"id": "home-review", "block": "today", "sel": ".m-today p.sgx", "text": "This came from your morning review. Press I did it when it's done, or Not useful.", "when": "after-review"},
    {"id": "home-shop", "block": "", "sel": ".rail a.shop", "text": "The Shop has more pages to add.", "when": "day-2"},  # day two's only tip: start tiny
    {"id": "home-grow", "block": "apps", "sel": ".web .m-tile", "text": "Want a new chart or new data on any page? Ask Claude, in the chat beside this page.", "when": "day-3"},
    {"id": "home-sky", "block": "", "sel": ".head .orb.sun, .head .orb.moon", "text": "Your sky can follow your sun. Tell Claude your city.", "when": "day-3"},
    # the first goal's line under the band, kept as seen as these are, and never drawn as a tip (landed())
    {"id": "home-first-goal", "block": "goals", "sel": ".m-band a.g", "text": "Your first goal is on Home. Tell Claude how it's going, and it moves.",
     "when": "first-goal"},
)
LANDED = next(t["text"] for t in TIPS if t["id"] == LANDED_TIP)

# What's new, once after an update: each of its version's lines by its title.
TITLED = re.compile(r"\*\*(.+?)\*\*\s*(.*)$")  # a CHANGELOG line's "**Title.**"

DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")


# ---------------------------------------------------------------------------------------------------------------
# What Home reads

def page_dir(root):
    return os.path.join(root, "hydra", "home", "page")


def offer(root, apps, name):
    """The file an installed app offers under this name ("day/1"), or None. Found through the registry, never by a path of Home's own."""
    for entry in apps.values():
        if name in (entry.get("offers") or []) and entry.get("root"):
            column = kit.read_json(os.path.join(entry["root"], "column.json"), {})
            for o in (column.get("offers") if isinstance(column, dict) else None) or []:
                if isinstance(o, dict) and "%s/%s" % (o.get("name"), o.get("version")) == name and isinstance(o.get("file"), str):
                    path = os.path.normpath(os.path.join(kit.record_of(root, entry["id"], apps), o["file"]))
                    if path.startswith(os.path.normpath(kit.record_of(root, entry["id"], apps)) + os.sep):
                        return path
    return None


def drop_only(entry):
    """True when every way in the app's column.json declares is a file dropped on its own page,
    as Health's export is. Its tile then opens that page at the drop place, since Claude has nothing to connect."""
    return kit.file_only(column_of(entry))


def column_of(entry):
    """An installed app's column.json, from its registry entry's root, or {}."""
    return kit.read_json(os.path.join(entry["root"], "column.json"), {}) if isinstance(entry, dict) and isinstance(entry.get("root"), str) else {}


# While a dropped file waits to be read, on every page's tile and Wellbeing's page alike:
# one state, one phrase, whatever the file.
READING = "Reading your file…"


def inbox(root, entry, apps):
    """The folder an app's upload source files into, or None."""
    column = kit.read_json(os.path.join(entry["root"], "column.json"), {}) if isinstance(entry.get("root"), str) else {}
    source = kit.upload_source(column)
    if not source:
        return None
    return os.path.join(kit.record_of(root, entry["id"], apps), str(source.get("folder") or "inbox/").strip("/"))


def unread(root, entry, apps, home):
    """True while a file dropped on the app's page waits to be read: one in its upload folder that's newer than its last
    home.json, or any before its first. home.json's `updated_at` is the start of the run
    that wrote it, to the second, and Home's server starts that run only once the file is filed, so
    a file from that same second is one the run has read: an app that keeps its file, as Finance keeps the bank's, would
    otherwise read as "Reading…" for good. A stamp with fractions is held to the instant."""
    box = inbox(root, entry, apps)
    try:
        names = [n for n in os.listdir(box) if not n.startswith(".") and os.path.isfile(os.path.join(box, n))] if box else []
        newest = max((os.stat(os.path.join(box, n)).st_mtime for n in names), default=None)
    except OSError:
        return False
    if newest is None:
        return False
    ran = kit.moment((home or {}).get("updated_at") or (home or {}).get("as_of"))
    if not ran:
        return True
    started = ran.timestamp()
    return int(newest) > started if started == int(started) else newest > started


def tiles_order(apps, layout, root=None):
    """The installed apps that get a tile, in the person's order when they have one, else the rail's (kit.rail_apps: the
    pages that came with Hydra-OS first, then the pages added). Goals is the band, so it has none, and an app that isn't
    installed has none."""
    ids = [i for i in kit.rail_apps(apps, root) if i not in BAND and i not in ENGINES]
    if isinstance(layout, dict):
        hidden = set(layout.get("hidden") or [])
        want = [i for i in layout.get("order") or [] if i in ids]
        ids = [i for i in want + [i for i in ids if i not in want] if i not in hidden]
    return ids


def ran_today(root, now):
    """Whether the morning review ran today: hydra think's <root>/hydra/think/ran.json, {"at"}."""
    doc = kit.read_json(os.path.join(root, "hydra", "think", "ran.json"), {})
    at = kit.moment(doc.get("at")) if isinstance(doc, dict) else None
    return bool(at and at.tzinfo) and at.astimezone(now.tzinfo).date() == now.date()


def tips(model):
    """Home's tips still to show today: not seen (yours/settings.json's "tips"), and due (kit.tip_due). The first
    goal's waits while its moment's line says it, and goes once that's said; the sky's waits
    while their city is set, the morning review's until hydra think has run today (ran_today), so its I did it and Not
    useful are introduced with the first suggestion, the practice review's on day one; the
    Shop's waits while every page it lists is in the rail, and the question's while Today has none to answer."""
    root = model.get("root")
    if not root:
        return []
    seen, since = kit.settings_of(root)["tips"].get("home", []), kit.installed_on(root)
    reviewed = ran_today(root, model["now"])
    return [t for t in TIPS if t["id"] not in seen and t["id"] != LANDED_TIP and kit.tip_due(t, model["now"].date(), since, reviewed=reviewed)
            and not (t["id"] == "home-goals" and (LANDED_TIP in seen or landed(model)))  # the first goal's moment says it
            and not (t["id"] == "home-goals" and not model["goals"]["goals"])  # a tip stands by its part: no goal, no goal's tip
            and not (t["id"] == "home-review" and (model.get("suggestion") or {}).get("state") == "empty")  # nothing came from a review
            and not (t["id"] == "home-sky" and model["place"]) and not (t["id"] == "home-asks" and not daily_question(model))
            and not (t["id"] == "home-shop" and not set(model.get("sold") or ()) - set(model["apps"]))]


def lights_out(root, apps, today):
    """Tonight's lights out in minutes after midnight, from Health's day/1 offer for today, or None."""
    path = offer(root, apps, "day/1")
    got = kit.read_json(path, {}) if path else {}
    if not isinstance(got, dict) or got.get("day") != today.isoformat() or not isinstance(got.get("lights_out"), str):
        return None
    try:
        hh, mm = (int(x) for x in got["lights_out"].split(":"))
    except ValueError:
        return None
    if not (0 <= hh < 24 and 0 <= mm < 60):
        return None
    minutes = hh * 60 + mm
    return minutes + 1440 if minutes < 300 else minutes  # a lights out after midnight belongs to the evening before it


def day_lines():
    """The bundled lines of the day, in their order: [{"text", "by", "from"}]."""
    got = kit.read_json(LINES, {})
    lines = got.get("lines") if isinstance(got, dict) else None
    return [q for q in lines if isinstance(q, dict) and isinstance(q.get("text"), str) and q["text"].strip()] if isinstance(lines, list) else []


def own_why(goals, today):
    """On a Monday, their own why: one goal a Monday, from the
    active goals with a why, in goals.json's order, turn by turn by the week. None on any other day, or with no why."""
    whys = [r for r in goals["goals"] if r.get("status") == "active" and isinstance(r.get("why"), str) and r["why"].strip()]
    if today.weekday() != 0 or not whys:
        return None
    r = whys[today.toordinal() // 7 % len(whys)]
    return {"text": r["why"].strip(), "by": "You, on %s" % r["text"].strip()}


def day_quote(root, today, goals):
    """The quote under the greeting: their own why on a Monday; else quote.json's, when they've set one; else the day's
    bundled line, by the date."""
    own = own_why(goals, today)
    if own:
        return own
    quote = kit.read_json(os.path.join(root, "hydra", "home", "quote.json"), {})
    if isinstance(quote, dict) and isinstance(quote.get("text"), str) and quote["text"].strip():
        return quote
    lines = day_lines()
    return lines[today.toordinal() % len(lines)] if lines else QUOTE


def past_due(root, app_id, apps, now):
    """True once an app's say.json is past its stale_after: its tile then says how old it
    is, as its goals do."""
    say = kit.read_json(os.path.join(kit.record_of(root, app_id, apps), "say.json"))
    after = kit.moment(say.get("stale_after")) if isinstance(say, dict) else None
    return bool(after and now > after)


def read(root, now=None):
    """Everything Home says, as plain data, from the files alone."""
    now = now or clock()
    today = now.date()
    apps = kit.registry_apps(root)
    settings = kit.settings_of(root)
    layout = kit.read_json(os.path.join(root, "yours", "layouts", "home.json"))
    goals = kit.read_goals(root, today, now=now)
    tiles, asked, offers = [], [], {}
    texts = {r["id"]: r["text"] for r in goals["goals"] + goals["record"]}
    hand = {r["id"] for r in goals["goals"]}
    # Goals has no tile, but its questions, like a new goal's why and the day's check-in, are Claude asks' as every
    # app's are, and come first there: the check-in is also the first question Claude asks in the chat.
    shown = tiles_order(apps, layout, root)
    every = tiles_order(apps, dict(layout, hidden=[]), root) if isinstance(layout, dict) else shown  # a hidden tile's added widgets still show
    for app_id in [i for i in BAND if i in apps] + every + [i for i in ENGINES if i in apps]:
        entry = apps[app_id]
        about = entry.get("home") if isinstance(entry.get("home"), dict) else {}
        home = kit.read_json(os.path.join(kit.record_of(root, app_id, apps), "home.json"))
        if not isinstance(home, dict) or home.get("contract") != "home/v3" or home.get("state") == "new":
            home = None
        stale = past_due(root, app_id, apps, now)  # its say.json past its stale_after
        if app_id not in BAND:
            tiles.append({"id": app_id, "title": entry.get("title") or app_id.capitalize(), "accent": entry.get("accent"), "icon": entry.get("icon"),
                          "about": about, "home": home, "engine": app_id in ENGINES, "schedule": entry.get("schedule") if isinstance(entry.get("schedule"), dict) else {},
                          "feeds": [r["id"] for r in goals["goals"] if r["app"] == app_id], "drop": drop_only(entry),
                          "setup": kit.needs_setup(column_of(entry)),  # a connector to connect or a file to give
                          # a stale or failed tile shows how old it is, never "Reading your file…": its run has
                          # stopped, so a file can look unread for good
                          "reading": unread(root, entry, apps, home) and not stale and (home or {}).get("state") not in ("stale", "failed"),
                          "hidden": app_id in every and app_id not in shown, "offers": offers_of(home), "stale": stale})
        if app_id in every and app_id not in shown:
            continue  # a hidden tile's questions stay off Claude asks
        for q in (home or {}).get("questions") or []:
            if isinstance(q, dict) and q.get("id") and q.get("text") and not stale and not kit.lapsed(q, today):  # a lapsed one shows nowhere
                q = kit.fill_goal(q, texts)  # "Why does '{goal}' matter to you?", in the goal's own words from goals.json
                if q and app_id in BAND and kit.offer_app(q):  # an offer of Goals' older builds: Goals offers nothing now
                    continue
                if q:
                    asked.append((app_id, entry.get("title") or app_id.capitalize(), entry.get("accent"), q))
    asked = [a for a in asked if not isinstance(a[3].get("answer"), dict)] + [a for a in asked if isinstance(a[3].get("answer"), dict)]
    you = kit.read_json(os.path.join(root, "hydra", "home", "you.json"), {})
    name = you.get("name") if isinstance(you, dict) and isinstance(you.get("name"), str) else ""
    measured = [r for r in goals["goals"] if r["state"] != "new"]
    # They said no to the morning review: while no tile ends in a suggestion, the first that would says how to turn it
    # on, once.
    live = [t for t in tiles if t["home"] and not t["engine"] and not t["hidden"] and not t["stale"] and not t["reading"]
            and t["home"].get("state") not in ("stale", "failed")] if kit.review_off(settings) else []
    quiet = [] if any(isinstance(t["home"].get("suggest"), dict) and str(t["home"]["suggest"].get("text") or "").strip() for t in live) \
        else [t["id"] for t in live]
    sourced = {s["app"] for s in kit.sources_of(root)}
    model = {
        "now": now, "today": today, "apps": apps, "settings": settings, "goals": goals, "measured": bool(measured),
        "review_tile": quiet[0] if quiet else None, "offers": offers,
        "tiles": [t for t in tiles if not t["engine"] and not t["hidden"]], "engines": [t for t in tiles if t["engine"]], "asked": asked,
        "grid": grid(tiles, layout), "offers_left": offers_left(tiles, layout), "offers_any": any(t["offers"] for t in tiles),
        "name": name.strip().split(" ")[0][:24], "name_from": you.get("name_from") if isinstance(you, dict) else None,
        "practice_owed": isinstance(you, dict) and you.get("practice_later") is True,  # the first day closed outside the folder
        "first_day": kit.installed_on(root) == today,  # Hydra-OS's first day: Today says its suggestions grow more personal
        "first_done": isinstance(you, dict) and you.get("first_at") == "done",  # the first session done, as Hydra-OS reads it
        "out": lights_out(root, apps, today),
        "helpers": helpers_of(root),
        "sold": {p.get("id") for p in kit.shop_doc(root)["pages"] if isinstance(p, dict)},  # the Shop's pages, which a tile sets up
        "quote": day_quote(root, today, goals),
        "new": not any(t["home"] for t in tiles if not t["hidden"]),  # nothing has run yet: the day-zero hub. Goals has no tile, so its run doesn't end it
        "has_goals_app": "goals" in apps,
        "place": kit.place_of(root), "root": root,
        "ready": core_ready(root, apps), "whats_new": whats_new(root, apps), "health": health_now(root, now),  # a newer Hydra-OS, and what's new after an update
        "sourced": sourced,
        "first": first_run(root, goals),
        "journal": journal_notes(root),  # for Today's How are you doing?, once answered today
    }
    model["suggestion"] = suggestion(model)  # the morning review's one suggestion, for the tile under the band
    return model


def ran_at(root):
    """When the morning review last ran (hydra think's ran.json), or None."""
    doc = kit.read_json(os.path.join(root, "hydra", "think", "ran.json"), {}) if root else {}
    return kit.moment(doc.get("at")) if isinstance(doc, dict) and isinstance(doc.get("at"), str) else None


def first_run(root, goals):
    """The first run's stages, from <root>/hydra/panel/stages.json, as Home reads it ({stage: {"at", "how"}}); whether
    the first goal is still to come ("before"): no first_goal stage, no goal kept and none read; and when it came in:
    its first_goal stage ("first_at") and the earliest goal kept ("set_at"), for moment_day()."""
    doc = kit.read_json(os.path.join(root, "hydra", "panel", "stages.json"), {}) if root else {}
    stages = {k: v for k, v in doc.items() if isinstance(v, dict) and isinstance(v.get("how"), str)} if isinstance(doc, dict) else {}
    kept = kit.read_json(os.path.join(root, "yours", "goals.json"), {}) if root else {}
    rows = [g for g in (kept.get("goals") if isinstance(kept, dict) else None) or [] if isinstance(g, dict)]
    before = not ("first_goal" in stages or rows or goals["goals"] or goals.get("record"))
    sets = [kit.moment(g["set"].get("at")) if isinstance(g.get("set"), dict) else None for g in rows]
    return {"stages": stages, "before": before, "first_at": kit.moment((stages.get("first_goal") or {}).get("at")),
            "set_at": min(sets) if sets and all(sets) else None,
            "recorded": isinstance(doc, dict) and doc.get("contract") == "stages/v1"}  # a home from before the record has none


def moment_day(first, now):
    """Whether the first goal came in on now's day: its first_goal stage, and every goal kept, from that day. The core
    records the stage the first time it sees a goal kept, so a home from before the record gets one late, its goals
    from before it."""
    days = [m.astimezone(now.tzinfo).date() for m in (first.get("first_at"), first.get("set_at")) if m]
    return len(days) == 2 and days[0] == days[1] == now.date()


# The day a page arrives from the Shop and takes a goal kept by hand, the band says so under it, as Goals' own page does
# for two weeks (its store/arrived.json, goal-arrivals/v1).
COUNTED = "%s is now counted by %s."
ARRIVED = ("store", "arrived.json")


def counted_now(model):
    """The first goal in hand a page took today when it arrived, {"text", "app_title"}, from Goals' own record of
    arrivals; else None. A goal counted for longer has nothing to say."""
    root, apps = model.get("root"), model.get("apps") or {}
    if not root or "goals" not in apps:
        return None
    doc = kit.read_json(os.path.join(kit.record_of(root, "goals", apps), *ARRIVED), {})
    came = doc.get("apps") if isinstance(doc, dict) and doc.get("contract") == "goal-arrivals/v1" and isinstance(doc.get("apps"), dict) else {}
    readings = {r.get("id"): r for r in model["goals"]["goals"]}
    for app, got in came.items():
        at = kit.moment(got.get("at")) if isinstance(got, dict) else None
        if not at or at.astimezone(model["now"].tzinfo).date() != model["today"] or app not in apps:
            continue
        for gid in got.get("goals") or []:
            r = readings.get(gid)
            if r and r.get("app") == app:
                return {"text": r["text"], "app_title": apps[app].get("title") or r.get("app_title") or app}
    return None


def landed(model):
    """The first goal's moment: on the day it came in (moment_day()), while a goal is in hand, until Home's server
    keeps its line as seen (yours/settings.json's tips, as the page goes). A first goal from another day, or a home
    from before the stage record, has none."""
    root, now = model.get("root"), model.get("now")
    if not (root and now and model["goals"]["goals"] and moment_day(model.get("first") or {}, now)):
        return False
    return LANDED_TIP not in kit.settings_of(root)["tips"].get("home", [])


def review_waits(model):
    """Whether the morning review is on but its task isn't made yet, which only the practice review makes, in a chat
    inside the Hydra-OS folder: on a home with the first run's stage record, before practice_review is in it (done, or
    off and turned on again, when Claude makes the task at the next message), and before a first day set up with no
    practice review owed (set_up, as an update records an older home's first day, or you.json's first_at done, as
    Hydra-OS reads it too; you.json's practice_later when the day closed outside the folder). A home with no record,
    from before it, has its task already."""
    f = model.get("first") or {}
    stages = f.get("stages") or {}
    if model["settings"].get("review") is not True or not f.get("recorded") or "practice_review" in stages:
        return False
    return not (("set_up" in stages or model.get("first_done")) and not model.get("practice_owed"))


def suggestion(model):
    """The morning review's one suggestion, for Today: an example before the first goal; else the first page's, in
    Home's order, as the review left it, and when it came (the practice review's first, the morning's new one, or
    yesterday's until the review runs); else its empty line. Nothing piles up: after days away Today shows today, never
    an older suggestion. A suggestion marked Not useful stays out, and once Today's own is set aside no other shows
    until the next review."""
    empty = {"state": "empty", "text": SUGGEST["every"] % review_said(model), "note": "", "app": ""}
    ran, today = ran_at(model["root"]), model["today"]
    if ran and model.get("now") and model["now"].tzinfo:
        ran = ran.astimezone(model["now"].tzinfo)  # its day and time where they are
    marks = kit.marked(model["root"], model.get("now")) if model.get("root") else {}
    done = kit.done_marks(model["root"], model.get("now")) if model.get("root") else {}
    first = True
    for t in model["tiles"] + model["engines"]:  # Research's too: on the first days, the suggestion is often its find
        s = (t["home"] or {}).get("suggest")
        if not (isinstance(s, dict) and isinstance(s.get("text"), str) and s["text"].strip()) or t["stale"]:
            continue
        sid = s["id"] if isinstance(s.get("id"), str) and kit.ID.fullmatch(s["id"]) else ""
        say = kit.read_json(os.path.join(kit.record_of(model["root"], t["id"], model["apps"]), "say.json"), {}) if sid and model.get("root") else {}
        words = kit.said_words(say, sid) or s["text"]  # a mark keeps say.json's own words, which its home.json may say otherwise
        at = kit.is_marked(marks, t["id"], sid, words)
        if at:  # marked Not useful: if it was Today's own since the last review, nothing else until the next one
            if first and ((at >= ran) if ran else at.date() == today):
                return empty
            first = False
            continue
        first = False
        if ran and (today - ran.date()).days > 1:
            return empty  # days away: Today shows today, and the next review brings today's
        practice = model["first"]["stages"].get("practice_review") or {}
        practiced = practice.get("how") == "done" and str(practice.get("at") or "")[:10] == today.isoformat()
        if ran and ran.date() == today:
            state, note = ("first", SUGGEST["practice"] % review_said(model)) if practiced else ("new", SUGGEST["morning"] % minutes_said(ran.hour * 60 + ran.minute))
        elif ran:
            state, note = "held", SUGGEST["yesterday"] if (today - ran.date()).days == 1 else SUGGEST["on"] % DAYS[ran.weekday()]
        else:
            state, note = "held", ""
        source = s["source"] if isinstance(s.get("source"), dict) and kit.out_link(  # an outside source, linking out, as "Source: <text>" fits
            dict(s["source"], text="Source: %s" % kit.plain(s["source"].get("text")))) else None
        at_done = kit.is_marked(done, t["id"], sid, words)  # marked done: shown so until the next review
        return {"state": state, "text": kit.capital(s["text"].strip()), "note": note, "app": t["id"], "title": t["title"],
                "link": kit.page_link(s.get("link")) or "/%s/" % t["id"], "why": kit.plain(s.get("why")), "ran": ran, "id": sid, "source": source,
                "done": bool(at_done and (not ran or at_done >= ran))}
    return empty


# ---------------------------------------------------------------------------------------------------------------
# Drawing it

def greeting(model):
    """The greeting for the build's own minute, by one hour rule in every state. The page's script keeps it to the
    clock from then on. With tonight's lights out it's "Still up?" after it; with none known, after midnight."""
    now, name, out = model["now"], model["name"], model["out"]
    t = now.hour * 60 + now.minute
    m = t + 1440 if t < 300 else t
    tail = ", " + name if name else ""
    if m >= (out or 1440):
        return "Still up%s?" % tail
    if out and m >= out - 90:
        return "Winding down%s." % tail
    return ("Good morning" if m < 720 else "Good afternoon" if m < 1020 else "Good evening") + tail + "."


def first_step(model):
    """Home's first next step (kit.next_step's {"text"}, and the page it's for), or (None, ""): a page
    from the Shop that hasn't run, finished in the chat, "Finish setting up Finance: type 'set up Finance' in the
    chat."; its add filed the request already, and the same step shows nowhere else."""
    for t in model["tiles"]:
        if t["id"] in model.get("sold", ()) and t["setup"] and not t["home"] and not t["reading"] and t["id"] not in model["sourced"]:
            return {"text": kit.NEXT_FINISH % (t["title"], t["title"]), "copy": kit.SET_UP % t["title"]}, t["id"]
    return None, ""


def later_step(model):
    """Home's next step after that, once there's a goal: while nothing has run, what the page that will count a goal
    needs, with its button: its page's drop place for a file, else what it needs, which hands Claude the request. Else
    none, since each tile says when it fills in."""
    if not model["goals"]["goals"] or not model["new"]:
        return None, ""
    for t in model["tiles"]:
        needs = (t["about"].get("needs") or "").strip()
        if needs and t["feeds"] and t["id"] not in model["sourced"] and not t["reading"]:
            words = " ".join(w.rstrip(".") + "." for w in (needs, (t["about"].get("via") or "").strip()) if w)
            if t["id"] in model.get("sold", ()) and t["setup"]:
                do = {"label": "Set up %s" % t["title"], "kind": "setup"}
            elif t["drop"]:
                do = {"label": "Open %s" % t["title"], "link": "%s#drop" % t["id"]}
            else:
                do = {"label": needs, "kind": "connect"}
            return {"text": words, "do": do}, t["id"]
    return None, ""


def next_step(model):
    """Home's one step at the top of the page: a page from the Shop to finish setting up, else what a page counting a
    goal needs; "" while Home doesn't need the person. Never during the first run, which says each step itself."""
    if first_run_on(model) and "set_up" not in (model.get("first") or {}).get("stages", {}):
        return ""
    step, app_id = first_step(model)
    if not step:
        step, app_id = later_step(model)
    return kit.next_step(step, app_id, here="home") if step else ""


def _you(root):
    doc = kit.read_json(os.path.join(root, "hydra", "home", "you.json"), {}) if root else {}
    return doc if isinstance(doc, dict) else {}


def minutes_said(m):
    """Minutes after midnight, as the page says a time: 1260 -> "9:00 pm"."""
    m %= 1440
    return "%d:%02d %s" % (m // 60 % 12 or 12, m % 60, "am" if m < 720 else "pm")


def date_more(model):
    """What follows the date: tonight's bedtime when Health has it, which home.js joins to
    the sunset once a place is set. One dot at most."""
    out, place = model["out"], model["place"]
    if not out and not place:
        return ""
    attrs = (' data-lo="%s"' % esc(minutes_said(out)) if out else "") + (" data-sunset" if place else "")
    return '<span data-more%s>%s</span>' % (attrs, esc(" \u00b7 Bedtime %s" % minutes_said(out)) if out else "")


NAME_ROW = ("Your name", "Home greets you as %s.", "Home greets you with no name.", "Not you?")


def not_you(model):
    """Help's row for the name Home greets with: Not you? opens a field under it, and Save changes it on the page
    (POST /api/name, in help.js); an empty one means no name. Home's greeting itself says the name and the date alone.
    The row's (said, button, field)."""
    said = NAME_ROW[1] % model["name"] if model.get("name") else NAME_ROW[2]
    return (said, '<button type="button" class="cta" data-rename>%s</button>' % esc(NAME_ROW[3]),
            '<div class="nmf" hidden>%s<p class="said" role="status" aria-live="polite"></p></div>' % kit.field(
                "nm-f", "What should we call you?", "First name", maxlength=60, button="Save"))


def head(model):
    today, quote = model["today"], model["quote"]
    cite = "<cite>%s</cite>" % esc(quote["by"]) if isinstance(quote.get("by"), str) and quote["by"].strip() else ""
    return ('<header class="head"><i class="orb sun" aria-hidden="true"></i><i class="orb moon" aria-hidden="true"></i><div class="top"><div>'
            '<div class="hi"><h1 data-greet data-name="%s" data-out="%s">%s</h1>%s</div>%s<p class="date">%s, %s %d%s</p>%s</div>'
            '<blockquote class="quote"><p>“%s”</p>%s</blockquote></div></header>') % (
        esc(model["name"]), model["out"] or "", esc(greeting(model)), "", "", DAYS[today.weekday()], MONTHS[today.month - 1], today.day,
        date_more(model),  # bedtime, and sunset once their place is set: home.js, from the kit's sun
        "", esc(quote["text"].strip()), cite)


MORE_GOALS = kit.SOMETHING_ELSE


def band_rows(model):
    """The band's goals as it says them: Goals' reading's status line, the number first and then the plain pace
    ("$11,500 of $20,000 · on track for Apr 2026"), and no third line, neither a next step nor that Claude checks in,
    which Today holds; no period and no due day after a pace; a goal not counted yet keeps its sentences as Goals wrote
    them; and a goal the person updates with nothing else to say says so."""
    rows = []
    for r in model["goals"]["goals"]:
        caption = r["caption"].replace(kit.CHECKS_IN, "").strip() or (kit.KEPT + "." if r["caption"] == kit.CHECKS_IN else r["caption"])
        said = r.get("said") or caption
        if r["state"] != "new":
            said = re.sub(r", due [^,]+$", "", said.rstrip("."))  # the short status, its due day on Goals
        rows.append(dict(r, step="", caption=caption, said=said))
    return rows


def band_said(r):
    """A goal's status as the band shows it, in plain words: "$11,500 of $20,000 · on track for Apr 2026"."""
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", kit.goal_status(r))).split())


def band(model):
    """Goals: every goal in hand, a line each, read as Goals reads them, with the dashed slot for the next beside one.
    The first goal, on the day it lands, wears a soft ring once, with one quiet line under the band (landed()). Before
    the first goal, one dashed strip that says where it goes; with no goal after that, the field for the next."""
    if model["goals"]["goals"]:  # one line a goal: its name, one bar when there's something on it, its word and its date
        lead, rest = MORE_GOALS.split("? ", 1)
        first = landed(model)
        if first and first_run_on(model):  # the first run's own landing line says it, with Show me around
            return kit.band(band_rows(model), kit.slot(lead + "?", rest), landed=model["goals"]["goals"][0]["id"])
        if first:
            return kit.band(band_rows(model), kit.slot(lead + "?", rest), landed=model["goals"]["goals"][0]["id"], note=LANDED, note_tip=LANDED_TIP)
        moved = counted_now(model)  # else a goal a page took today, on the day it arrived
        return kit.band(band_rows(model), kit.slot(lead + "?", rest), note=COUNTED % (moved["text"], moved["app_title"]) if moved else "")
    if model["first"]["before"]:  # nothing to show yet: where the first goal lands, and no button; the first run says it its way
        if first_run_on(model):
            return kit.band([], '<p class="m-slot"><b>%s</b></p>' % esc(FR_WORDS["slot"]))
        return kit.band([], kit.slot(*FIRST_GOAL))
    title = '<a href="/goals/" target="_top">Goals</a>' if model["has_goals_app"] else "Goals"
    top = '<div class="gt"><h2 class="h" id="h-goals">%s</h2></div>' % title
    body = '<div class="g0"><ul class="g0l"></ul>%s</div>' % kit.goal_field(first=True, quiet=True)
    return '<article class="t gband" data-block="goals" aria-labelledby="h-goals">%s%s</article>' % (top, body)


def offers_of(home):
    """An app's offers Home may draw as widgets: up to six from its home.json, each with an id
    and a name."""
    got = (home or {}).get("offers")
    return [o for o in got[:6] if isinstance(o, dict) and isinstance(o.get("id"), str) and OFFER.fullmatch(o["id"])
            and isinstance(o.get("title"), str) and 1 <= len(o["title"].strip()) <= 20] if isinstance(got, list) else []


def added_ids(layout):
    """The widgets added from apps' offers, each once, in the order added: yours/layouts/home.json's `added`."""
    got = layout.get("added") if isinstance(layout, dict) else None
    out = []
    for a in got if isinstance(got, list) else []:
        wid = a.get("id") if isinstance(a, dict) else None
        if isinstance(wid, str) and wid.count(".") == 1 and wid not in out:
            out.append(wid)
    return out


def grid(tiles, layout):
    """The grid in order: each app's tile, then the widgets added from its offers, in the order
    added, each drawn from the app's current offer. A hidden tile or widget isn't drawn, a hidden tile's widgets still
    are, and an offer the app no longer makes draws nothing."""
    hidden = set(layout.get("hidden") or []) if isinstance(layout, dict) else set()
    added, out = added_ids(layout), []
    for t in tiles:
        if t["engine"]:
            continue
        if not t["hidden"]:
            out.append(("tile", t))
        offers = {o["id"]: o for o in t["offers"]}
        for wid in added:
            app_id, _, oid = wid.partition(".")
            if app_id == t["id"] and oid in offers and wid not in hidden:
                out.append(("widget", {"id": wid, "tile": t, "offer": offers[oid]}))
    return out


def offers_left(tiles, layout):
    """The offers not on Home yet, in the tiles' order: each {"id": "<app>.<offer>", "title"}, so Add a widget makes
    each its own button that adds it on the page."""
    added = set(added_ids(layout))
    return [{"id": "%s.%s" % (t["id"], o["id"]), "title": o["title"].strip()} for t in tiles for o in t["offers"]
            if "%s.%s" % (t["id"], o["id"]) not in added]


def charted(days):
    """Whether a tile or widget draws its 14 days: only with two days of values at least. One bar alone over thirteen
    empty days says nothing, and nothing over fourteen says less, so the tile is its word and line alone."""
    values = days.get("values") if isinstance(days, dict) else None
    return isinstance(values, list) and len(values) == 14 and sum(v is not None for v in values) >= 2


def web(model):
    """Home, as a day reads it: the Goals band; Today, Claude's one suggestion beside the day's one question; the person's
    added pages, a tile each, with the dashed place for the next; then Research's and Dreams' quiet line each. What
    belongs together lights together: a goal rings the tiles that count it."""
    return ('<div class="web%s" data-to="%s" data-today="%s">%s\n%s\n%s\n%s</div>') % (
        " new" if model["new"] else "", window_end(model).isoformat(), model["today"].isoformat(), band(model), today_card(model), pages(model),
        background(model))


LATE = '<p class="m-focal sgt-late" hidden>%s</p>' % esc(SUGGEST["late"])  # in place of an older suggestion or the empty line
DONE = "Done."  # a suggestion marked done, in place of its presses, until the next review
FIRST_DAY = "Suggestions get more personal as Claude learns your usual."  # Today's one more line on Hydra-OS's first day
TODAY_NEXT = "The next one comes tomorrow at %s"  # Today's stamp while there's no suggestion yet (review_said)
REVIEW_AT = "07:40"  # the morning review's time when they haven't chosen another: hydra think's


def review_said(model):
    """The morning review's time, as the page says it: the one they chose (settings' review_at), else 7:40, said as
    Claude's own lines say it ("7:40", "18:05"), so the page and the chat never give it two ways."""
    at = (model.get("settings") or {}).get("review_at") or REVIEW_AT
    hour, minute = (int(x) for x in at.split(":"))
    return "%d:%02d" % (hour, minute)
ASK_LATER = ("asks, from tomorrow", "How it went, in your own words. Your answer updates your progress.")  # before the first check-in
ASK_FIRST = ("asks, once you have a goal", "How it went, in your own words. Your answer updates your progress.")
ASK_MOVES = "Your answer updates your progress."
# The journal, on Today: one optional line under the goal question, and on a day with no goal question due, Today's
# question is how they're doing. Each saves a note to the journal (the main app's note, with Undo), the "thoughts" area.
MORE = ("Anything else on your mind?", "A few words")  # its label says where it goes
HOW = "How are you doing?"
HOW_SAYS = ("Your answer goes in your journal.", "In your journal.")  # before it's answered, and after
JOURNAL_MOST = 500
ADD_PAGE = ("Add a page", "More in the Shop, or describe one to Claude.")  # the dashed tile after the person's pages
NO_PAGE = "More pages, when you want them."  # the dashed slot when no page on sale can show or count a goal
SEE_SHOP = "See it in the Shop"


def daily_question(model):
    """The day's one question for Today: Goals' check-in, open first, else one answered since its run. Every other
    page's questions wait on that page."""
    return next((a for a in model["asked"] if a[0] == "goals"), None)


def today_stamp(model):
    """When Claude wrote Today's suggestion: "7:40 this morning", the review's day for an older one, or when the next
    comes."""
    s = model["suggestion"]
    ran = s.get("ran")
    if s["state"] == "new" and ran:
        t = kit.clock(ran)
        return "%s this morning" % t.rsplit(" ", 1)[0] if ran.hour < 12 else "%s today" % t
    if s["state"] == "held":
        return s["note"].rstrip(".")
    return TODAY_NEXT % review_said(model) if review_on(model) else ""  # a time is promised only once they've said yes to the review


def review_on(model):
    """They said yes to the morning review."""
    return model["settings"].get("review") is True


def today_card(model):
    """Today, Home's focal card. On the left, Claude's one suggestion: its words, its because, and the way to its page.
    On the right, the day's one question, Goals' check-in, answered here, with one optional line under it for the journal;
    on a day with no goal question due, how they're doing, a journal note; before the first goal, and on the day the
    goals were set, when the check-in comes. It names a goal only when there are two or more to tell apart."""
    s, readings = model["suggestion"], model["goals"]["goals"]
    asked = daily_question(model)
    q = asked[3] if asked else None
    about = next((r for r in readings if q and r["id"] == q.get("goal")), None) if len(readings) >= 2 else None
    when = today_stamp(model)
    late = s["state"] in ("empty", "held") and review_on(model)  # a morning the review may not run: its stamp says it's waiting
    head = '<div class="m-th"><h2 class="h" id="h-today">Today</h2>%s%s</div>' % (
        kit.m_cap("For " + about["text"]) if about else "", '<p class="m-stamp"%s%s>%s%s</p>' % (
            ' data-late="%s"' % esc(LATE_STAMP) if late else "", "" if when else " hidden", kit.icon("sun"), esc(when)) if when or late else "")
    if s["state"] == "empty":  # Today's line is the page's one 20px line, whatever it says
        quiet = kit.review_off(model["settings"]) and not model["first"]["before"]  # they said no to the morning review: how to turn it on, in its place, from the first goal
        # in the first run, which says each step itself, Today says when its first comes, not how
        day = (None if not first_run_on(model) or review_on(model)
               else FD_TODAY["goal"] if not model["goals"]["goals"] else FD_TODAY["ask"])
        left = '%s%s%s' % (kit.says("suggests"),
                           '<p class="m-focal nrv">%s %s</p>' % (esc(kit.REVIEW_OFF), kit.REVIEW_ON) if quiet  # one line, with its Turn on
                           else '<p class="m-focal sgx">%s</p>%s' % (esc(NOT_YET[0]), kit.m_cap(day)) if day
                           else '<p class="m-focal sgx">%s</p>' % esc(SUGGEST["every"] % review_said(model)) if review_on(model)
                           else '<p class="m-focal sgx">%s</p><p class="m-cap">%s <a href="/help/" target="_top">%s</a>.</p>' % tuple(map(esc, NOT_YET)), LATE)
    else:
        # its quiet I did it and Not useful, together, apart from the way to its page: the next review reads either
        nu = kit.did_it(s["app"], s["id"]) + kit.not_useful(s["app"], s["id"]) if s.get("id") and not s.get("done") else ""
        if s.get("source"):  # its reason from outside: "Source: <title>", linking out
            go = '<p class="m-cap sgm">%s%s</p>' % (kit.out_link(dict(s["source"], text="Source: " + kit.plain(s["source"].get("text")))), nu)
        elif s["app"] not in ENGINES:  # from the person's own data: the way to that page
            cls, style = kit.tint(s["app"])
            go = '<p class="m-acts sgm"><a%s href="%s" target="_top">Open %s</a>%s</p>' % (
                kit._attrs(" ".join(c for c in ("cta", cls) if c), style), esc(s["link"]), esc(s["title"]), nu)
        else:  # no suggestion sends people to Research
            go = '<p class="m-acts sgm">%s</p>' % nu if nu else ""
        # 3. its because is the suggestion's own, so when the late line takes the suggestion's place it goes too (.sgb)
        if s.get("done"):  # done: struck through and quiet, with "Done." in place of its presses, until the next review
            go = '<p class="m-cap sgm">%s</p>' % esc(DONE)
        left = '%s<p class="m-focal sgx%s">%s</p>%s%s%s%s' % (
            kit.says("suggests"), " done" if s.get("done") else "", esc(s["text"]), '<p class="m-line sgb">%s</p>' % esc(s["why"]) if s.get("why") else "", go,
            '<p class="m-cap">%s</p>' % esc(FIRST_DAY) if model.get("first_day") else "", LATE if s["state"] == "held" else "")
    if q:
        app_id, title, accent, _ = asked
        right = '%s%s%s%s' % (kit.says("asks"), kit.question(q, app_id, accent=accent), kit.m_cap(ASK_MOVES), journal_line(model))
    elif readings and not set_today(model):  # no goal question due: how they're doing, a note
        right = how_are_you(model)
    else:
        verb, line = ASK_LATER if readings else ASK_FIRST
        right = '<p class="m-says">%s%s</p>%s' % (kit.who(), esc(verb), kit.m_line(line))
    return ('<section class="t m-today" data-block="today" data-state="%s" aria-labelledby="h-today">%s<div class="m-ts">%s</div>'
            '<div class="m-tq">%s</div></section>') % (s["state"], head, left, right)


def set_today(model):
    """Whether every goal kept was set today, so the goal question comes from tomorrow: the earliest goal's own day."""
    at = (model.get("first") or {}).get("set_at")
    return bool(at) and at.astimezone(model["now"].tzinfo).date() == model["today"]


def journal_line(model):
    """Under the goal question, one optional line: "Anything else on your mind?", saved as a journal note with Undo."""
    return kit.action_field("hydra", "note", "unnote", "row", "e-more", MORE[0], MORE[1], JOURNAL_MOST, fixed={"area": "thoughts", "from": "today"})


def told_today(model):
    """Today's own answer to How are you doing?, the newest note saved from Today today, or None."""
    for n in reversed(model.get("journal") or []):
        if n.get("from") == "today" and n["at"].astimezone(model["now"].tzinfo).date() == model["today"]:
            return n
    return None


def how_are_you(model):
    """Today's question on a day with no goal question due: how they're doing, saved as a journal note; once answered
    today, their words, as the goal question's answer shows them."""
    said = told_today(model)
    if said:
        return '%s<div class="ask done"><p class="q">%s</p><p class="said">%s%s</p></div>%s' % (
            kit.says("asked"), esc(HOW), kit.who("You said"), esc(said["words"]), kit.m_cap(HOW_SAYS[1]))
    return '%s%s%s' % (kit.says("asks"), kit.action_field("hydra", "note", "unnote", "row", "e-how", HOW, "A few words", JOURNAL_MOST,
                                                         label_cls="q", fixed={"area": "thoughts", "from": "today"}), kit.m_cap(HOW_SAYS[0]))


def journal_notes(root):
    """The journal's notes from Today, oldest first, each {"at", "words", "from"}, as the core keeps them
    (<root>/hydra/journal/notes.json, journal-notes/v1); a note out of shape is left out."""
    doc = kit.read_json(os.path.join(root, "hydra", "journal", "notes.json"), {}) if root else {}
    if not isinstance(doc, dict) or doc.get("contract") != "journal-notes/v1":
        return []
    out = []
    for n in doc.get("notes") or []:
        words, at = (kit.plain(n.get("words")), kit.moment(n.get("at"))) if isinstance(n, dict) else ("", None)
        if words and len(words) <= JOURNAL_MOST and at:
            out.append({"at": at, "words": words, "from": n.get("from")})
    return out


def not_set_up(t, model):
    """A page from the Shop, added and not set up yet: its source isn't in and it hasn't read."""
    return t["id"] in model.get("sold", ()) and bool(t["setup"]) and not t["home"] and t["id"] not in model.get("sourced", ())


def page_tile(t, model):
    """One of the person's pages, as a tile: its name, its one line, its last 14 days, and one footer: how old its read
    is, or the one thing it needs. Its chart takes the pointer, so its name opens its page. A goal it counts lights it."""
    home, about = t["home"], t["about"]
    symbol = kit.app_icon(t["id"], t["icon"])
    more = dict(tabindex="0" if home and not model["new"] else None, data_item=t["id"], data_name=t["title"], data_feeds=" ".join(t["feeds"]) or None)
    if not home:  # just installed: its line, which says what will show, and the one thing it needs, if any; no empty chart
        needs, via = (about.get("needs") or "").strip(), (about.get("via") or "").strip()
        foot = ""
        if t["reading"]:  # the file is in: nothing to do but wait for its read
            pass
        elif t["id"] in model.get("sold", ()) and t["setup"]:  # a page from the Shop: its one step is Home's chip and its own page's
            foot = '<p class="m-cap">%s</p>' % esc(via) if via else ""
        elif needs and t["drop"]:  # its one way in is a file: the tap opens its page at the drop place, and files nothing
            foot = '<p class="m-acts"><a class="cta" href="/%s/#drop" target="_top">%s</a></p>' % (esc(t["id"]), esc(needs))
        elif needs:
            foot = '<p class="m-acts">%s</p>' % kit.connect(t["id"], needs)
        said = READING if t["reading"] else NOT_SET_UP if not_set_up(t, model) else kit.capital(about.get("line") or "")
        return kit.tile(t["id"], t["title"], symbol, said, "", "", foot, whole=False, accent=t["accent"], **more)
    stale = home.get("state") in ("stale", "failed") or t["stale"]  # or its say.json is past its stale_after
    as_of = kit.moment(home.get("as_of"))
    move = home.get("move") if isinstance(home.get("move"), dict) and home["move"].get("text") else None
    said = READING if t["reading"] else kit.capital(move["text"] if move else home.get("line") or "")  # every tile line starts with a capital
    days = home.get("days") if isinstance(home.get("days"), dict) else None
    pic = kit.chart(days, to=model["today"], group=True, says=days.get("says")) if charted(days) else ""  # "Your usual" in the key, as a page has it (T14): on its line it crossed a bar
    href = kit.page_link(move.get("link")) if move else None
    words = kit.MOVE_DO.get(href.rpartition("#")[2]) if href and "#" in href else None
    if words and not t["reading"]:  # the move's one button: older data's "Add a newer file"
        foot = '<p class="m-acts"><a class="cta" href="%s" target="_top">%s</a></p>' % (esc(href), esc(words))
    elif stale and as_of:
        foot = kit.m_cap("As of " + kit.weekday_day(as_of.date()))
    else:
        foot = ""
    return kit.tile(t["id"], t["title"], symbol, said, pic, "", foot, whole=False, accent=t["accent"], **more)


def goal_words(goal):
    """A goal's words, as the Shop's own match reads them: its text, lowercased, split at anything that isn't a letter or
    a digit, and its unit, lowercased and whole."""
    text, unit = goal.get("text"), goal.get("unit")
    words = set(re.findall(r"[^\W_]+", text.lower())) if isinstance(text, str) else set()
    if isinstance(unit, str) and unit.strip():
        words.add(unit.strip().lower())
    return words


def slot_page(model):
    """The page Home's dashed slot names: the goals in the band's order, and for each the Shop's pages on sale and not
    installed, in the catalog's order; the first with a goal topic one of whose words is one of the goal's names itself,
    with that topic's line, as the Shop's own match does. None when none fits."""
    pages = kit.catalog(model["apps"], model.get("root"))
    for goal in model["goals"]["goals"]:
        words = goal_words(goal)
        for p in pages:
            title = kit.plain(p.get("title"))
            for topic in p.get("goal_topics") if isinstance(p.get("goal_topics"), list) else []:
                said = [w for w in topic.get("words") or [] if isinstance(w, str)] if isinstance(topic, dict) else []
                line = kit.plain(topic.get("line")) if isinstance(topic, dict) else ""
                if line and title and line.startswith(title) and len(line) <= 120 and words.intersection(said):
                    return {"id": p["id"], "title": title, "line": line, "symbol": kit.app_icon(p["id"], p.get("icon"))}
    return None


def pages(model):
    """The person's added pages, a tile each, three to a row, then the dashed place for the next, the same size. With no
    page added, the dashed slot alone, as one line: the page the Shop has for one of their goals, else more when they
    want them."""
    slot = slot_page(model)
    shop = kit.shop_open(model["apps"], model.get("root"))
    tiles = [page_tile(t, model) for t in model["tiles"]]
    if tiles:
        add = (kit.add_tile(ADD_PAGE[0], slot["line"] if slot else ADD_PAGE[1], "/shop/?p=%s" % slot["id"] if slot else "/shop/") if shop
               else '<div class="t add m-add">%s<b>%s</b><span class="how">%s</span></div>' % (kit.icon("plus"), esc(ADD_PAGE[0]), esc(kit.GOAL_LINE)))
        return ('<section class="m-sec" data-block="apps" aria-labelledby="h-apps"><div class="lane"><h2 class="h plate" id="h-apps">Your pages</h2>'
                '<div class="dayw"><p class="plate day" aria-live="polite"></p></div></div>%s</section>') % kit.tile_row(tiles + [add], n=2 if len(tiles) == 1 else None)  # one tile and the add place share the row (H7)
    if slot:
        strip = kit.add_strip(slot["line"], slot["symbol"], slot["id"], {"words": SEE_SHOP, "href": "/shop/?p=%s" % slot["id"]})
    else:
        strip = kit.add_strip(NO_PAGE, "apps", go={"words": "Open the Shop", "href": "/shop/"})  # the line that points to the Shop opens it (H10)
    return kit.section("", strip, "add", label="Pages you can add", block="apps")


def day_said(d, today):
    """A day ahead as a line says it: "today", its weekday within the week ("Monday"), else "Mon Jan 18"."""
    n = (d - today).days
    return "today" if n == 0 else DAYS[d.weekday()] if 0 < n < 7 else kit.weekday_day(d)


def quiet_line(t, model, two):
    """Research's or Dreams' one quiet line under the pages. Research: what it's looking into, and when it looks again,
    from its home.json's `looking`, else its own line. Dreams: what it has learned, from its home.json's line, and
    None until it has learned one."""
    home = t["home"] or {}
    line = kit.plain(home.get("line"))
    out = {"app": t["id"], "symbol": kit.app_icon(t["id"], t["icon"]), "page": t["title"], "href": "/%s/" % t["id"], "lead": "", "bold": "", "end": ""}
    if t["id"] in ("learning", "research"):
        looking = home.get("looking") if isinstance(home.get("looking"), dict) else None
        topic = kit.plain((looking or {}).get("topic"))
        if topic:
            d = kit.day(looking.get("day"))
            again = (". Looks again %s." if looking.get("again") is True else ". First look %s.") % day_said(d, model["today"]) if d and not two else "."
            return dict(out, lead="Looking into ", bold=topic, end=again)
        return dict(out, lead=line or RESEARCH_WHEN)
    return dict(out, lead="Learned: ", bold=kit.after_colon(line).rstrip("."), end=".") if line else None


def background(model):
    """Research and Dreams work in the background: a quiet line each, two sharing a row. Dreams' waits for its first
    learned line; until then Research has the row to itself, and says when it looks again."""
    engines = [t for t in model["engines"] if t["id"] in ENGINES and (t["id"] != "dreams" or kit.plain((t["home"] or {}).get("line")))]
    lines = [quiet_line(t, model, len(engines) > 1) for t in engines]
    return kit.section("", kit.quiet_strips(lines), "background", label="In the background") if lines else ""




def window_end(model):
    """The last day of the tiles' 14 days, for home.js's day read-out: the charts' own when they all end on one day, like
    an old export's last day, else today."""
    ends = {kit.day((t["home"].get("days") or {}).get("to")) for t in model["tiles"] if t["home"] and isinstance(t["home"].get("days"), dict)}
    ends.discard(None)
    return ends.pop() if len(ends) == 1 else model["today"]


def summary(model, built_at):
    """What Home says, for Claude to read when the person asks about it, and for the focus taps (summary/v1)."""
    goals = model["goals"]
    rows = band_rows(model)  # as the band says them, with no tally
    blocks = [{"id": "goals", "title": "Goals", "says": "",
               "figures": [{"label": r["text"], "value": band_said(r)} for r in rows],
               "items": [{"id": r["id"], "label": r["text"]} for r in goals["goals"]] if model["measured"] else []},
              {"id": "apps", "title": "Your pages", "says": "",
               "figures": [{"label": t["title"], "value": ((t["home"].get("move") or {}).get("text") or t["home"].get("line") or "") if t["home"] else NOT_SET_UP if not_set_up(t, model) else t["about"].get("line") or ""} for t in model["tiles"]],
               "items": [{"id": t["id"], "label": t["title"]} for t in model["tiles"]]}]
    asked = daily_question(model)
    said = model["suggestion"]["text"] if model["suggestion"]["state"] != "empty" else ""
    blocks.insert(1, {"id": "today", "title": "Today", "says": said,
                      "figures": [], "items": [{"id": asked[3]["id"], "label": asked[3]["text"]}] if asked else []})
    return {"contract": "summary/v1", "app": "home", "built_at": built_at, "as_of": built_at, "headline": said, "blocks": blocks,
            "suggestions": [], "open_questions": [asked[3]["id"]] if asked and not isinstance(asked[3].get("answer"), dict) else []}


def said_list(words):
    """["Home", "Goals", "Wellbeing"] -> "Home, Goals and Wellbeing"."""
    return words[0] if len(words) == 1 else "%s and %s" % (", ".join(words[:-1]), words[-1])




# Help: plain answers, a report, and the two lines about Claude and Anthropic.
DESCRIPTION = ("Hydra-OS is a set of plugins for Claude Code. It requires your own Claude plan (Pro or higher); you sign in "
               "with Anthropic directly. Hydra-OS never sees your login and doesn't include or resell Claude usage.")
HELP = (
    ("about", "What is Hydra-OS?", DESCRIPTION),
    ("free", "What comes with Hydra-OS?",
     "Home, Goals, Research and the Journal come with it, free. Wellbeing, Finance, People, Inbox and Content are pages you can add from the Shop."),
    ("home", "How do I open Home again?", "Ask Claude to open Home, in any Hydra-OS chat. You could say:", "Open Home"),
    ("chat", "Where's the chat?", "It's the chat beside this page, in the Claude app: the chat you set up Hydra-OS in, or any chat in your Hydra-OS folder."),
    ("devtools", "My Mac asked to install developer tools. What do I do?",  # Claude Code itself may run git and bring up Apple's window
     "Choose Not Now. Hydra-OS doesn't need them, and Claude works without them."),
    ("goal", "How do I set a goal?",
     "Tell Claude what you're working toward, in the chat beside this page. Goals keeps it, and the page that can count it does. "
     "Not sure yet? You could say:", "Help me pick one"),
    ("current", "How do my pages stay up to date?",
     "Each page updates every morning by itself. Pages that read your accounts do it in the morning review, which runs in your "
     "Claude app each morning. The more pages you have, the more of your plan it uses. Others read a file you drop on them."),
    ("limit", "What happens at my Claude plan's limit?", "The morning review can't run while you're at your plan's limit, so that morning may bring no new suggestion. "
     "Your pages keep what they last read."),
    ("time", "Can the morning review run at another time?", "Yes. Tell Claude in the chat beside this page when you'd like it. "
     "You could say:", "Run my morning review at 6:30"),
    ("repair", "A page says it hasn't updated. What do I do?",
     "Choose Repair above. Hydra-OS checks itself, fixes what it can and says what it changed."),
    ("shop", "How do I add a page from the Shop?",
     "Open the Shop at the foot of the rail. Choose Get, or paste the key you were given in the Shop, and the page joins "
     "your rail. Then Claude sets it up with you in the chat beside this page. For Finance, say:", "set up Finance"),
    ("update", "How do I update Hydra-OS?",
     "When a newer Hydra-OS is ready, Home says so at the top. Choose Update there, and Hydra-OS updates itself, then shows "
     "what's new. Your goals, your pages' records and your own changes stay."),
    ("remove", "How do I remove Hydra-OS?", "Choose Remove Hydra-OS\u2026 at the foot of this page. It asks you first, right there."),
    ("records", "Where are my records?", "As files on your Mac, in the Hydra-OS folder in your home folder. There's no server of ours."),
    ("leaves", "What leaves my Mac?",
     "What Claude reads for each page, under your own account; the Shop's daily list, which sends nothing about you; and Research's "
     "searches, in general words only. The Privacy page says it all."),
)
# Who to contact, last: the support address when there is one, else the report and who to send it to.
CONTACT_QA = ("Who do I contact?", "Email %s. Copy a report above first: it shows how Hydra-OS is running.",
              "Copy a report above, and send it to the person who gave you Hydra-OS.")
REPORT = ("Something's wrong. Who do I tell?", "Copy a report", "It shows how Hydra-OS is running, never your records, and you see all of it before you copy it.")
REMOVE_ASK = ("Remove Hydra-OS? Your Hydra-OS folder goes to the Trash, so you can take it back. "
              "Your Claude chats stay in Claude.")  # asked on the page, in Remove's place
HELP_FILE = os.path.join(HERE, "help.json")  # the contact address, once one is set
# Things to say to Claude, by what they're for, each a line to copy; each page's own lines are in its own section
SAY_GROUPS = (
    ("Your goals", [(kit.PICK_ONE, "Claude asks a question or two, one at a time, until there's a goal."),
                    ("Change my goal's date to the end of April", "Claude asks which goal, then moves it.")]),
    ("Connections", [("What does each of my pages read?", ""),
                     ("What can I connect?", "Claude says what each of your pages can read, and connects the one you pick.")]),
    ("The morning review", [("Set up my morning review", "It asks first: it uses a little of your Claude plan."),
                            ("Run my morning review at 6:30", "")]),
    ("Changing a page", [("Move the part I look at most to the top of a page", "Claude asks which, shows the change, and you keep it or undo it.")]),
)
SAY_TITLE, PAGES_TITLE = "Things to say to Claude", "Your pages"
OWN_FOLDERS = {"dreams": os.path.join(os.path.dirname(HERE), "dreams")}  # the main app's own pages, beside Home


def pages_help(apps, root=None):
    """Each page in the rail, in its order: (title, what it does, its chore or "", its lines to say), from the page's own
    onboarding.json's "help"; a page with none is left out."""
    out = []
    for app_id in kit.rail_apps(apps or {}, root):
        entry = (apps or {}).get(app_id) or {}
        folder = entry.get("root") if isinstance(entry.get("root"), str) else OWN_FOLDERS.get(app_id)
        doc = kit.read_json(os.path.join(folder, "onboarding.json"), {}) if folder else {}
        got = doc.get("help") if isinstance(doc, dict) and isinstance(doc.get("help"), dict) else {}
        does = got.get("does") if isinstance(got.get("does"), str) else ""
        say = [t for t in got.get("say") or [] if isinstance(t, str) and t.strip()]
        if does and say:
            title = entry.get("title") or kit.OWN_PAGES.get(app_id, {}).get("title") or app_id
            column = kit.read_json(os.path.join(folder, "column.json"), {}) if folder else {}
            toured = isinstance(column, dict) and bool(column.get("tour")) and not kit.tour_problems(column.get("tour"))
            out.append((title, does, got.get("chore") if isinstance(got.get("chore"), str) else "", say,
                        "/%s/?tour=1" % app_id if toured else ""))
    return out
# Help's first line and its rows.
HELP_LINE = "Ask Claude anything in the chat beside this page."
# Hydra-OS's two background helpers, Home's server and the tick, as config.json's "helpers" says: the line under Help's row
HELPERS = {"on": "Home and the daily reads start when you log in.", "off": "Home and the daily reads start with a Hydra-OS chat."}
HELP_ROWS = {"review": "Each morning Claude reads your pages and leaves one suggestion on Home. It uses a little of your Claude plan each morning.",  # its plan use
             "review_waits": "Starts after your practice review.",  # on, before the practice review has made its task
             "repair": "For a page that hasn't updated. Hydra-OS checks itself, fixes what it can and says what it changed.",
             "privacy": "What stays on your Mac, and what leaves it."}
CONTACT = re.compile(r"[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+")


# A newer Hydra-OS, and what's new after an update. An update goes through Claude.
CHANGELOG = os.environ.get("HYDRA_TEST_CHANGELOG") or os.path.join(os.path.dirname(HERE), "CHANGELOG.md")  # the main plugin's: "## <version>", then its "- " lines; a test names a made-up one
READY = "Hydra-OS %s is ready."  # then its Update button, which updates on the page


def installed(apps):
    """The installed main plugin's version: the registry's main entry, else this plugin's own."""
    main = next((a for a in apps.values() if isinstance(a, dict) and a.get("kind") == "main" and kit._vt(a.get("version"))), None)
    return main["version"] if main else kit.MAIN_VERSION


def core_ready(root, apps):
    """The catalog in force's core version while it's newer than the installed one, else ""."""
    core = kit.shop_doc(root).get("core")
    if not isinstance(core, dict) or not kit._vt(core.get("version")):
        return ""
    return core["version"] if kit._vt(core["version"]) > kit._vt(installed(apps)) else ""


def changelog():
    """The CHANGELOG's versions in its order, each with its lines: under its own "## <version>", each "- " line, plain,
    at most five of 120."""
    try:
        with open(CHANGELOG, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return []
    out = []
    for line in text.splitlines():
        if line.startswith("## "):
            out.append((line[3:].strip(), []))
        elif out and line.startswith("- "):
            said = " ".join(line[2:].split())
            if 0 < len(said) <= 120 and len(out[-1][1]) < 5:
                out[-1][1].append(said)
    return out


def notes_for(version):
    """The CHANGELOG's lines for a version: under its own "## <version>", each "- " line, plain, at most five of 120."""
    return next((lines for v, lines in changelog() if v == version), [])


def whats_new(root, apps):
    """(version, lines) once after an update: setup keeps the installed version as seen (yours/settings.json's whats_new),
    so a first install shows nothing, and an update shows what's new until it's seen: the lines of the one version since
    the one seen that has any, as after an update from the version before; after a jump over several with news, each
    one's first line, newest first, three at most, so no version's news is missed. None when none since has any, as
    from 1.4.1 to 1.4.2, which has no notes."""
    have = installed(apps)
    seen = (kit.read_json(os.path.join(root, "yours", "settings.json"), {}) or {}).get("whats_new")
    if not isinstance(seen, str) or not seen or seen == have:
        return None
    since, upto = kit._vt(seen), kit._vt(have)
    between = sorted(((kit._vt(v), lines) for v, lines in changelog() if since and upto and lines and since < kit._vt(v) <= upto), reverse=True)
    lines = [got[0] for _, got in between[:3]] if len(between) > 1 else between[0][1] if between else notes_for(have)
    return (have, lines) if lines else None


def just_installed(root, apps):
    """The pages in the rail that haven't run yet, installed or added from the Shop: no home.json in their record, or
    one that says "new". Their Shop card has Set up until their first run."""
    out = set()
    for app_id in set(a for a, e in apps.items() if e.get("kind") != "main") | set(kit.bought(root)):
        home = kit.read_json(os.path.join(kit.record_of(root, app_id, apps), "home.json"))
        if not isinstance(home, dict) or home.get("contract") != "home/v3" or home.get("state") == "new":
            out.add(app_id)
    return out


# What's wrong right now, as the core's health check finds it (<root>/hydra/health.json's "now", health/v1, which
# /api/panel carries too): one plain line atop Home, the first in this order, gone once the check no longer finds it,
# and nothing at all from a check more than NOW_FRESH old, since a check that stopped can't say what's still true.
# "closed" (the review's time gone by with the Claude app shut) gives way to Today's late line once that's up (home.js).
NOW_ORDER = ("disk-low", "offline", "limit", "closed", "caught-up")
NOW_MOST = 200
NOW_FRESH = datetime.timedelta(hours=2)
CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")


def health_now(root, now=None):
    """The conditions the core's last health check found, [{"code", "said"}] in NOW_ORDER's order, each once; [] with
    none, with no health.json of its shape, or from a check more than NOW_FRESH before now."""
    doc = kit.read_json(os.path.join(root, "hydra", "health.json"), {}) if root else {}
    got = doc.get("now") if isinstance(doc, dict) and doc.get("contract") == "health/v1" and isinstance(doc.get("now"), list) else []
    checked = kit.moment(doc.get("checked_at")) if got else None
    if got and now is not None and not (checked and checked.tzinfo and now - NOW_FRESH <= checked <= now + NOW_FRESH):
        return []
    said = {}
    for c in got:
        code, words = (c.get("code"), c.get("said")) if isinstance(c, dict) else (None, None)
        if code in NOW_ORDER and code not in said and isinstance(words, str) and words.strip() \
                and len(words.strip()) <= NOW_MOST and not CONTROL_CHARS.search(words):
            said[code] = words.strip()
    return [{"code": c, "said": said[c]} for c in NOW_ORDER if c in said]


def updates(model):
    """The quiet lines atop Home's grid: what's wrong right now (health_now's first, else the line hidden, for home.js
    to fill from the panel); a newer Hydra-OS ready, with Update, which updates on the page (POST
    /api/update) and opens the new build once it's in; and What's new, once after an update, its version's first three
    lines, or after a jump each version's first, by their titles, gone after one visit (home.js tells Home's server it
    was seen as the page goes)."""
    first = (model.get("health") or [None])[0]
    out = '<p class="t upd" data-block="now" role="status"%s>%s</p>\n' % ("" if first else " hidden", esc(first["said"]) if first else "")
    if model.get("ready"):
        out += ('<p class="t upd" data-block="update"><span>%s</span><button type="button" class="cta" data-do="update">Update</button></p>\n'
                % esc(READY % kit.shown_version(model["ready"])))
    if model.get("whats_new"):
        version, lines = model["whats_new"]
        said = []
        for line in lines[:3]:
            m = TITLED.match(line)
            said.append((m.group(1).strip() if m else line.strip()).rstrip(".") + ".")
        out += '<p class="t upd wn" data-block="whats-new">What\'s new in Hydra-OS %s: %s</p>\n' % (esc(kit.shown_version(version)), esc(" ".join(said)))
    return out


def helpers_of(root):
    """Whether Hydra-OS's background helpers are on: <root>/hydra/config.json's "helpers", "on" or "off", as setup and
    `hydra helpers` write it. None when it can't be read or says anything else, so Help draws no row rather than guess."""
    doc = kit.read_json(os.path.join(root, "hydra", "config.json"), {})
    state = doc.get("helpers") if isinstance(doc, dict) else None
    return state if state in ("on", "off") else None


def help_page(model):
    """Help at /help/: its first line, then its rows, each button done on the page:
    the morning review, On with Turn off or Off with Turn on, and while it's on but its task isn't made yet, when it
    starts, with Turn off; the background helpers, the same, and no row when
    config.json can't say which; Copy a report, whose button shows the report's exact text before its
    Copy (help.js); Repair; Privacy; and the contact address once help.json holds one. Then the plain answers under a
    quiet "Questions", each opening on a tap, so the first view stays clean; the two lines about Claude and Anthropic;
    the footer."""
    contact = (kit.read_json(HELP_FILE, {}) or {}).get("contact")
    contact = contact if isinstance(contact, str) and CONTACT.fullmatch(contact) else ""
    _, button, line = REPORT
    on = model["settings"].get("review") is True
    helpers = model.get("helpers")
    turn = {"on": "off", "off": "on"}.get(helpers)  # the button turns the helpers the other way
    row = lambda name, said, end="", more="", ident="": '<li class="hr"%s><div><b>%s</b><p>%s</p></div>%s%s</li>' % (
        ' id="%s"' % ident if ident else "", esc(name), esc(said), end, more)
    rows = [row(SHOW_AGAIN[0], SHOW_AGAIN[1], '<a class="cta" href="/?tour=1" target="_top">%s</a>' % esc(SHOW_AGAIN[2]),
                ident="again"),  # Home plays the film and its tour again, and records nothing
            row(FILM[0], FILM[1], '<button type="button" class="cta" data-film="%s">%s</button>' % (esc(FILM[3]), esc(FILM[2])), ident="film"),
            row(NAME_ROW[0], not_you(model)[0], not_you(model)[1], not_you(model)[2], ident="name"),
            row("Morning review: %s" % (HELP_ROWS["review_waits"] if review_waits(model) else "On." if on else "Off."), HELP_ROWS["review"],
                '<button type="button" class="cta" id="do-review" data-do="review" data-fields=\'{"on": %s}\' data-then="reload">Turn %s</button>'
                % ("false" if on else "true", "off" if on else "on"), ident="review")]
    if turn:
        rows.append(row("Background helpers: %s." % helpers.capitalize(), HELPERS[helpers],
                        '<button type="button" class="cta" id="do-helpers" data-do="helpers" data-fields=\'{"on": %s}\' data-then="reload">Turn %s</button>'
                        % ("true" if turn == "on" else "false", turn)))
    rows += [row(button, line, '<button type="button" class="cta" id="rep-show">%s</button>' % esc(button),
                '<div class="rep" id="rep" hidden><pre class="rept" id="rep-text" tabindex="0" aria-label="The report"></pre>'
                '<p class="act0"><button type="button" class="cta" id="rep-copy">Copy</button></p></div>'
                '<p class="said" id="rep-said" role="status" aria-live="polite"></p>', ident="report"),
            row("Repair", HELP_ROWS["repair"], '<button type="button" class="cta" data-do="repair" data-fields=\'{"app": ""}\'>Repair</button>'),
            # a beginner looks for privacy in Help: its row stays, beside the foot's link
            row("Privacy", HELP_ROWS["privacy"], '<a class="cta" href="/privacy/" target="_top">Read it</a>')]
    support = kit.shop_support(model.get("root"))
    if support:  # the catalog's support block: questions to its address
        rows.append(row(kit.SHOP_QUESTIONS[0], kit.SHOP_QUESTIONS[1] % support["email"], ident="support"))
    elif contact:  # no address drawn until one is set
        rows.append('<li class="hr"><div><b>Write to us</b><p>%s</p></div></li>' % esc(contact))
    address = support["email"] if support else contact
    asked = HELP + (("contact", CONTACT_QA[0], CONTACT_QA[1] % address if address else CONTACT_QA[2]),)
    items = "".join('<details class="qa" id="q-%s"><summary>%s</summary><p class="ha">%s</p>%s</details>' % (
        q[0], esc(q[1]), esc(q[2]), kit.say_lines([(q[3], "")]) if len(q) > 3 else "") for q in asked)
    says = "".join('<div class="hsay"><h3>%s</h3>%s</div>' % (esc(name), kit.say_lines(lines)) for name, lines in SAY_GROUPS)
    pages = "".join('<article class="hpg"><h3>%s</h3><p>%s</p>%s%s%s</article>' % (
        esc(title), esc(does), '<p class="hch">%s</p>' % esc(chore) if chore else "", kit.say_lines([(t, "") for t in say]),
        '<p class="hround"><a href="%s" target="_top">%s</a></p>' % (esc(around), esc(PAGE_AROUND)) if around else "")
        for title, does, chore, say, around in pages_help(model.get("apps"), model.get("root")))
    body = ('<section data-block="header" class="hph"><h1 class="crumb"><a href="/" target="_top">Home</a><i aria-hidden="true">/</i><span>Help</span></h1>'
            '<p class="sub">%s</p></section>\n<main class="pg hp">\n'
            '<section class="t sec" data-block="help" aria-labelledby="h-help"><h2 class="h" id="h-help">Your Hydra-OS</h2><ul class="hrows">%s</ul></section>\n'
            '<section class="t sec" data-block="say" aria-labelledby="h-say"><h2 class="h" id="h-say">%s</h2>%s</section>\n'
            '%s'
            '<section class="t sec" data-block="answers" aria-labelledby="h-questions"><h2 class="h" id="h-questions">Questions</h2>%s</section>\n'
            '</main>\n%s') % (
        esc(HELP_LINE), "".join(rows), esc(SAY_TITLE), says,
        '<section class="t sec" data-block="pages" aria-labelledby="h-pages"><h2 class="h" id="h-pages">%s</h2>%s</section>\n' % (esc(PAGES_TITLE), pages)
        if pages else "", items,
        # one foot: the two lines about Claude, how fresh, then Remove Hydra-OS… as its last quiet line
        kit.footer(model["now"], privacy=True, lines=kit.SHOP_AI, last=(
            '<p class="rm"><button type="button" class="alt" data-do="remove" data-fields=\'{"confirm": true}\' data-yes="Remove" '
            'data-question="%s">Remove Hydra-OS\u2026</button></p>') % esc(REMOVE_ASK)))
    return kit.document("help", "Help", body, accent=205, built_at=model["now"].isoformat(timespec="seconds"), run="by-hand",
                        as_of=model["now"].isoformat(timespec="seconds"), appearance=model["settings"]["appearance"], place=model["place"],
                        scripts=("/home/help.js", "/kit/film.js"), rail=kit.rail(model["apps"], "help", None if model.get("root") is None else model["root"]))


# Privacy. Its two facts, where the logs are and what removing Hydra-OS does, are the install's; until both are in,
# no Privacy page is written.
PRIVACY_FACTS = {"log": "~/Hydra-OS/hydra/logs",
                 "remove": "It asks first, then moves your Hydra-OS folder to the Trash whole, so you can take it back. Your Claude chats stay in Claude."}
ANTHROPIC_PRIVACY = "https://www.anthropic.com/legal/privacy"
PRIVACY_PAGES = (
    ("Wellbeing", "your iPhone's Health data, the file you drop in, read on your Mac. It never gives a diagnosis, medical advice or a diet plan."),
    ("Goals", "what you tell Claude, and what your pages count."),
    ("Finance", "Monarch and Robinhood through your own connectors, read only, or a file from your bank. It never trades, moves money or "
                "says what to buy or sell."),
    ("People", "Gmail and Google Calendar through your own connectors, read only. It reads who and when, never a message's words or its "
               "subject. It never sends, drafts or changes anything."),
    ("Inbox", "Gmail and Google Calendar through your own connectors, read only. It reads who, when and the subject, never a message's "
              "words. It never sends, drafts or changes anything.",
     ("Claude Code, which runs your chats, keeps its own record of each chat on your Mac. That record can hold what your mail and calendar "
      "sent back, even the parts Claude was never shown. Hydra-OS's pages never keep a message's words. You can delete a chat in the "
      "Claude app at any time.",)),  # a line under it
    ("Research", "it searches the web for topics like yours, in general words, never your name, your city or anything you've typed. "
                 "Your notes stay on your Mac."),
    ("Content", "your YouTube Studio data, the file you drop in, read on your Mac. It never reads revenue, comments, or anyone's name."),
)
def shop_privacy():
    """Each page's privacy lines, as Privacy says them, for its own Shop page: {page id: [lines]}, by the catalog's
    titles, the first line's first letter a capital."""
    titles = {p.get("title"): p.get("id") for p in kit.shop_doc().get("pages") or [] if isinstance(p, dict)}
    out = {}
    for row in PRIVACY_PAGES:
        if row[0] in titles:
            first = row[1][:1].upper() + row[1][1:]
            out[titles[row[0]]] = [first] + list(row[2] if len(row) > 2 else ())
    return out


PRIVACY_LEAVES = (
    "What Claude reads goes to Anthropic under your account.",
    "Once a day, Hydra-OS checks our public list of pages for updates. That request sends nothing about you. Like any web request, "
    "it shows the site your Mac's internet address.",
    "Research's searches, in general words.",
    "Research also reads public release notes, with no sign-in.",
)


def privacy_page(model):
    """Privacy at /privacy/, its facts filled from the build; None until both are in."""
    log, remove = (" ".join(str(PRIVACY_FACTS.get(k) or "").split()) for k in ("log", "remove"))
    if not log or not remove:
        return None
    sec = lambda title, inner: '<h2 class="hq">%s</h2>%s' % (esc(title), inner)
    para = lambda text: '<p class="ha">%s</p>' % esc(text)
    body = ('<section data-block="header" class="hph"><h1 class="crumb"><a href="/" target="_top">Home</a><i aria-hidden="true">/</i><span>Privacy</span></h1>'
            '<p class="sub">Your records stay as files on your Mac. There\'s no server of ours.</p></section>\n<main class="pg hp">\n'
            '<section class="t sec" data-block="privacy" aria-label="Privacy">%s</section>\n</main>\n%s') % (
        sec("What stays on your Mac", para("Your goals, notes, answers and every page's records stay in Hydra-OS, in your home folder "
                                            "(~/Hydra-OS). We never receive them."))
        + sec("What Claude reads", '<p class="ha">%s <a href="%s" data-open rel="noopener noreferrer">%s</a></p>' % (
            esc("When Claude helps you, in your chat or in the morning review, it reads what each page uses, under your own Claude account, "
                "as in any Claude chat. Anthropic's privacy policy covers that:"), esc(ANTHROPIC_PRIVACY),
            # the address without its https://www., the same place in fewer characters (the mirror pass)
            esc(re.sub(r"^https?://(www\.)?", "", ANTHROPIC_PRIVACY)))
            + para("The morning review uses a little of your Claude plan each morning, and more as you add pages."))
        + sec("Page by page", '<ul class="hl">%s</ul>' % "".join("<li><b>%s:</b> %s%s</li>" % (esc(p[0]), esc(p[1]), '<ul class="hl">%s</ul>' % "".join(
            "<li>%s</li>" % esc(t) for t in p[2]) if len(p) > 2 else "") for p in PRIVACY_PAGES))
        + sec("What leaves your Mac", '<ul class="hl">%s</ul>' % "".join("<li>%s</li>" % esc(t) for t in PRIVACY_LEAVES))
        + sec("Your log", para("Hydra-OS keeps a log of what ran, in %s, with keys, passwords and email addresses taken out. It stays on "
                               "your Mac. \"Copy a report\" on the Help page shares only how Hydra-OS is running, never your records, and shows "
                               "you all of it before you copy it." % log))
        + sec("Removing Hydra-OS", para("Choose Remove Hydra-OS\u2026 at the foot of Help. %s" % remove)),
        kit.footer(model["now"], lines=kit.SHOP_AI))  # one foot: the two lines about Claude, then how fresh
    return kit.document("privacy", "Privacy", body, accent=205, built_at=model["now"].isoformat(timespec="seconds"), run="by-hand",
                        as_of=model["now"].isoformat(timespec="seconds"), appearance=model["settings"]["appearance"], place=model["place"],
                        rail=kit.rail(model["apps"], "privacy", model.get("root")))


# ---------------------------------------------------------------------------------------------------------------
# The first run on Home's side, one idea said the same way every time: you talk to Claude on the left, and it shows up
# in your Hydra-OS on the right. One side leads at a time. Home leads with a lime edge and a "Your turn"
# tag; while the chat leads, Home fades back and nothing new appears on it. Every move is the person's: Play, Skip,
# Show me around, Done, or a message in the chat, which the message hook keeps as the stage record's "chat". The page
# draws every part, hidden, and home.js shows the one the stage record (GET /api/panel's stages, each second) asks for,
# so a step that lands changes nothing else on the page.
FR_WORDS = {
    "welcome": "Welcome to Hydra-OS", "welcome_sub": "See what it does in about a minute.", "play": "Play",
    "skip": "Skip", "sound_off": "Sound off", "sound_on": "Sound on",
    "end": "That's Hydra-OS.",
    "end_say": "Now try it yourself. In the chat on the left, tell Claude one thing you want to make happen in the next "
               "few months, and watch it show up here.",
    "left": "← On the left", "pick": "Not sure yet? Type 'help me pick one'.", "again": "Watch again",
    "slot": "Your first goal lands here.",
    "land": "Your goal is on Home. Want a one-minute look around?", "around": "Show me around",
    "try": "That's your Hydra-OS.",
    "try_say": "One last thing to try. In the chat, tell Claude something you did toward your goal today, even something "
               "small.",
    "set": "You're set.", "set_say": "Tell Claude, and it shows up here.",
    "set_more": "Your first morning suggestion comes tomorrow at %s.",
    "turn": "Your turn", "added": "Just added",
}
# Home's tour, four steps, each at something real on the page: their goal, Research, the morning's slot, the Shop.
FR_TOUR = (
    ("main [data-block=goals] .g", "Your goal",
     "Claude keeps it up to date. Just tell it how things are going. No forms."),  # true of a goal with a number or none
    ("main a[data-eng=learning], main a[data-eng=research]", "Research",
     "Each week, Claude searches the web for help with “{goal}” and leaves the best finds here. The first look "
     "is tomorrow."),  # {goal}: the newest goal Research looks into, one no other page counts; with none, FR_RESEARCH_ELSE
    ("main [data-block=today]", "Every morning at %s",
     "While the Claude app is open, Claude reads your pages and leaves one thing to do today. You just look."),
    (".rail a[href=\"/shop/\"]", "The Shop",
     "The pages from the film live here: Finance, Wellbeing, Content, People and Inbox. Add one whenever you're ready."),
)
FR_RESEARCH_ELSE = "Each week, Claude searches the web for help with your goals and leaves the best finds here."
FR_PAGE = ("film", "tour")  # what Home's page records; the rest is Hydra-OS's, from the chat


def first_run_on(model):
    """Whether Home shows the first run: the home has the stage record, and its first session isn't over, or ended
    today, when "You're set" still closes it."""
    f = model.get("first") or {}
    if not (model.get("root") and f.get("recorded")):
        return False
    done = kit.moment((f.get("stages", {}).get("set_up") or {}).get("at"))
    return done is None or done.astimezone(model["now"].tzinfo).date() == model["today"]


def first_run_html(model):
    """The first run's parts for home.js, hidden till it shows each: the welcome with the film, its end card, the
    landing line under a goal just added, the card after the tour, "You're set", Home's four tour steps, and the edge
    with its "Your turn" tag. "" once the first run is behind them."""
    if not first_run_on(model):
        return ""
    w, at = FR_WORDS, review_said(model)
    stages = {k: v for k, v in ((model.get("first") or {}).get("stages") or {}).items() if isinstance(v, dict)}
    doc = kit.read_json(os.path.join(model["root"], "hydra", "panel", "stages.json"), {})
    if isinstance(doc, dict) and isinstance(doc.get("chat"), dict) and isinstance(doc["chat"].get("at"), str):
        stages["chat"] = {"at": doc["chat"]["at"]}  # a message in the chat: the page opens faded, as the poll would say
    skipped = "goal" in (_you(model["root"]).get("skipped") or [])
    # Research looks into the goals no other page counts: the newest of those, as Research's step says it
    looked = [r for r in model["goals"]["goals"] if r.get("app") in (None, "goals")]
    goal = kit.goal_short(looked[-1]["text"]) if looked and looked[-1].get("text") else ""
    pill = lambda words: '<p class="fr-hand"><span>%s</span></p>' % esc(words)
    film = ('<section class="fr-wel" hidden aria-labelledby="fr-wel-h"><div class="fr-card">'
            '<div class="fr-film" data-film-src="/home/film/film.js"%s>'
            '<canvas class="fr-canvas" width="1920" height="1080" aria-hidden="true"></canvas>'
            '<button type="button" class="fr-play" data-fr-play><span class="fr-tri" aria-hidden="true"></span>%s</button>'
            '<p class="fr-cap" aria-live="polite"></p></div>'
            '<div class="fr-bar" aria-hidden="true"><i></i></div>'
            '<div class="fr-row"><h2 id="fr-wel-h">%s</h2><p class="fr-sub">%s</p></div>'
            '<div class="fr-ctl"><button type="button" class="fr-snd" data-fr-sound aria-pressed="false" '
            'data-on="%s" data-off="%s">%s</button><button type="button" class="fr-skip" data-fr-skip>%s</button></div>'
            '</div></section>') % (" data-sound" if any(n.endswith(".mp4") for n in film_files()) else "", esc(w["play"]), esc(w["welcome"]), esc(w["welcome_sub"]), esc(w["sound_on"]),
                                   esc(w["sound_off"]), esc(w["sound_off"]), esc(w["skip"]))
    end = ('<section class="fr-end" hidden aria-labelledby="fr-end-h"><div class="fr-card fr-say">'
           '<h2 id="fr-end-h">%s</h2><p>%s</p>%s<p class="fr-small">%s <button type="button" class="fr-link" '
           'data-fr-again>%s</button></p></div></section>') % (
        esc(w["end"]), esc(w["end_say"]), pill(w["left"]), esc(w["pick"]), esc(w["again"]))
    land = ('<div class="fr-land t" hidden><p><b>%s</b> %s</p><button type="button" class="fr-go" data-fr-around>%s</button>'
            '</div>') % tuple(esc(x) for x in (w["land"].split(". ", 1)[0] + ".", w["land"].split(". ", 1)[1], w["around"]))
    tried = ('<section class="fr-try t" hidden aria-labelledby="fr-try-h"><h2 id="fr-try-h">%s</h2><p>%s</p>%s</section>'
             % (esc(w["try"]), esc(w["try_say"]), pill(w["left"])))
    review = stages.get("review_set", {}).get("how") != "declined" and model["settings"].get("review") is True
    done = ('<section class="fr-set t" hidden aria-labelledby="fr-set-h"><h2 id="fr-set-h">%s</h2><p>%s%s</p></section>'
            % (esc(w["set"]), esc(w["set_say"]), (" " + esc(w["set_more"] % at)) if review else ""))
    steps = "".join('<li data-sel="%s" data-title="%s">%s</li>' % (
        esc(sel), esc(title % at if "%s" in title else title),
        esc(text.replace("{goal}", goal) if goal else FR_RESEARCH_ELSE if "{goal}" in text else text))
        for sel, title, text in FR_TOUR)
    edge = '<div class="fr-edge" hidden aria-hidden="true"><span>%s</span></div>' % esc(w["turn"])
    data = json.dumps({"stages": stages, "skipped": skipped, "added": w["added"]}, separators=(",", ":"))
    return ('<div class="fr" data-fr="%s">%s%s%s%s%s<ol class="htour" hidden>%s</ol>%s</div>'
            % (esc(data), film, end, land, tried, done, steps, edge))


def home_page(model):
    built = model["now"].isoformat(timespec="seconds")
    body = "%s\n%s<main class=\"m hm\">\n%s%s%s\n%s\n</main>\n%s" % (head(model), first_run_html(model), updates(model), next_step(model), web(model),
                                                         kit.footer(model["now"], privacy=True),
                                                         '<template id="nsi-chat">%s</template>' % kit.icon("message"))  # the arrival chip's mark, for home.js
    due = [t for t in tips(model) if t["id"] != "home-grow" or "m-tile" in body]  # the tiles' tip, when there are tiles
    body = kit.with_tip("home", due, body)  # its one tip due, in place beside its part
    return kit.document("home", "Home", body, accent=205, built_at=built, run="by-hand", as_of=built, appearance=model["settings"]["appearance"],
                        contract="home/v3", scripts=("/home/home.js",), place=model["place"], rail=kit.rail(model["apps"], "home", model.get("root")))


# ---------------------------------------------------------------------------------------------------------------
# Building it, and keeping it fresh

def inputs(root):
    """Every file Home's page is drawn from: what it reads, and its own code and the kit's."""
    apps = kit.registry_apps(root)
    paths = [os.path.join(root, "hydra", n) for n in ("registry.json", "config.json")]  # config.json: the helpers' state, for Help
    paths += [os.path.join(root, "yours", n) for n in ("goals.json", "sources.json", "settings.json", os.path.join("layouts", "home.json"))]
    paths += [os.path.join(root, "hydra", "home", n) for n in ("you.json", "quote.json")]
    paths.append(os.path.join(root, "hydra", "journal", "notes.json"))  # a note from Today answers How are you doing?
    for app_id in apps:
        record = kit.record_of(root, app_id, apps)
        paths += [os.path.join(record, "home.json"), os.path.join(record, "say.json")]
        box = inbox(root, apps[app_id], apps)  # a file dropped on its page changes the folder, so Home says it's being read
        if box:
            paths.append(box)
    day = offer(root, apps, "day/1")
    if day:
        paths.append(day)
    paths += [os.path.join(HERE, n) for n in ("page.py", "lines.json") + OWN] + [CHANGELOG] + sorted(film_files().values())
    paths += [os.path.join(kit.KIT, n) for n in ("kit.py", "icons.json")] + [kit.CATALOG] + [os.path.join(root, "hydra", "shop", n) for n in ("catalog.json", "bought.json")]
    paths.append(os.path.join(root, "hydra", "think", "ran.json"))  # the morning review's run, for its tip and Today's suggestion
    paths.append(os.path.join(root, "hydra", "think", "not-useful.json"))  # the suggestions marked Not useful, which Today leaves out
    paths.append(os.path.join(root, "hydra", "think", "did-it.json"))  # and those marked done, which Today shows as done
    # (hydra/home/today.json is Home's own output, never its input, so a build never sets off another)
    if os.path.isdir(kit.SHOP_PICTURES):
        paths += [os.path.join(kit.SHOP_PICTURES, n) for n in sorted(os.listdir(kit.SHOP_PICTURES)) if n.endswith(".webp")]
    return paths


def stamp(root, today, now=None):
    """One line that changes when anything Home reads does, or the day does, or (with `now`) an app's say.json passes
    its stale_after, which changes no file."""
    h = hashlib.sha256(today.isoformat().encode("utf-8"))
    if now is not None:
        apps = kit.registry_apps(root)
        h.update(("past due: %s\n" % " ".join(sorted(a for a in apps if past_due(root, a, apps, now)))).encode("utf-8"))
    # the first run's stages as Home draws them, not the record's time: a stage that changes nothing here rebuilds nothing
    first = first_run(root, {"goals": [], "record": []})
    # (whether there's a record at all isn't part of it: setup, or an update, makes it before Home is first built)
    h.update(("first run: %s %s %s %s\n" % (first["before"], now is not None and moment_day(first, now),
                                             (first["stages"].get("practice_review") or {}).get("at", ""), "set_up" in first["stages"])).encode("utf-8"))
    for path in inputs(root):
        try:
            st = os.stat(path)
            h.update(("%s\0%d\0%d\n" % (path, st.st_mtime_ns, st.st_size)).encode("utf-8"))
        except OSError:
            h.update(("%s\0none\n" % path).encode("utf-8"))
    return h.hexdigest()


def build(root, now=None):
    """Build Home into <root>/hydra/home/page/, whole or not at all. Returns its built_at."""
    now = now or clock()
    # The stamp of what's read is taken before the read, so a file that changes mid-build (Goals' save, say) leaves the
    # stamp behind, and the next fresh() builds again.
    mark = stamp(root, now.date(), now)
    model = read(root, now)
    built = now.isoformat(timespec="seconds")
    home = home_page(model)  # / shows Home itself, in the Claude app's Browser pane
    # the Shop, served at /shop/, from the catalog in force, with what was added from it
    head, cards = kit.shop_body(kit.catalog(model["apps"], root, every=True), model["goals"]["goals"], installed=model["apps"],
                                have=kit.bought(root), foot=kit.shop_doc(root).get("foot"), privacy=shop_privacy(), support=kit.shop_support(root),
                                pending={a for a in just_installed(root, model["apps"])  # Set up, while its column can't say it has none
                                         if a not in model["apps"] or kit.needs_setup(column_of(model["apps"][a]))},
                                lines_card=False)  # its lines in its one foot, as Help's and Privacy's
    shop = kit.document("shop", "Shop", "%s\n<main class=\"pg\">\n%s\n</main>\n%s" % (
        head, cards, kit.footer(model["now"], lines=kit.shop_lines(kit.shop_doc(root).get("foot")))), accent=205,
                        built_at=built, run="by-hand", as_of=built, appearance=model["settings"]["appearance"], place=model["place"],
                        scripts=("/home/shop.js", "/kit/film.js"), rail=kit.rail(model["apps"], "shop", root))
    privacy = privacy_page(dict(model, root=root))  # written once its two facts are in
    pages = {"index.html": home, "frame.html": home, "shop.html": shop, "help.html": help_page(dict(model, root=root)),
             **({"privacy.html": privacy} if privacy else {}),
             "summary.json": json.dumps(summary(model, built), ensure_ascii=False, indent=1) + "\n"}
    for name in OWN:
        with open(os.path.join(HERE, name), encoding="utf-8") as f:
            pages[name] = f.read()
    pictures = {}  # the Shop's pictures of each catalog page, light and dark, served beside it
    for name in sorted(os.listdir(kit.SHOP_PICTURES)) if os.path.isdir(kit.SHOP_PICTURES) else []:
        if name.endswith(".webp") and not name.startswith("."):
            with open(os.path.join(kit.SHOP_PICTURES, name), "rb") as f:
                pictures["shop-" + name] = f.read()
    folder = page_dir(root)
    os.makedirs(folder, mode=0o700, exist_ok=True)
    for path in (os.path.join(root, "hydra", "home"), folder):
        os.chmod(path, 0o700)
    for name, text in pages.items():
        kit.write_whole(os.path.join(folder, name), text)
    for name, src in film_files().items():  # the welcome's film, beside the page
        with open(src, "rb") as f:
            pictures[name] = f.read()
    for name, data in pictures.items():
        os.makedirs(os.path.dirname(os.path.join(folder, name)), mode=0o700, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.join(folder, name)), prefix=".kit-")
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.chmod(tmp, 0o600)
        os.replace(tmp, os.path.join(folder, name))
    kit.write_whole(os.path.join(folder, "stamp"), mark + "\n")
    write_today(root, model)
    return built


def write_today(root, model):
    """Today's own pick, <root>/hydra/home/today.json (today/v1): the suggestion and the question Today shows, each its
    page and its id, so a page leaves them out and the chat's check-in asks Today's question. Written only when it
    changes, as pages rebuild when it does."""
    s, asked = model["suggestion"], daily_question(model)
    doc = {"contract": "today/v1",
           "suggest": {"app": s["app"], "id": s["id"]} if s.get("id") and s["state"] != "empty" else None,
           "question": {"app": asked[0], "id": asked[3]["id"]} if asked else None}
    path = os.path.join(root, "hydra", "home", "today.json")
    if kit.read_json(path, None) != doc:
        kit.write_whole(path, json.dumps(doc, ensure_ascii=False, indent=1) + "\n")


def built_at(root):
    """When the page that stands was built, or None when there's none."""
    got = kit.read_json(os.path.join(page_dir(root), "summary.json"), {})
    return got.get("built_at") if isinstance(got, dict) and isinstance(got.get("built_at"), str) else None


def clock():
    """The moment a build is for: the Mac's clock. A test pins it with HYDRA_NOW, an ISO 8601 moment with its offset."""
    return kit.moment(os.environ.get("HYDRA_NOW")) or datetime.datetime.now().astimezone()


def fresh(root):
    """Make sure Home is as new as what it's drawn from, and say when it was built. It never raises: a failure leaves the last page standing."""
    try:
        root = os.path.abspath(os.path.expanduser(root))
        if not os.path.isdir(os.path.join(root, "hydra")):
            return None
        now = clock()
        try:
            with open(os.path.join(page_dir(root), "stamp"), encoding="utf-8") as f:
                last = f.read().strip()
        except OSError:
            last = ""
        if last and last == stamp(root, now.date(), now) and all(os.path.isfile(os.path.join(page_dir(root), n)) for n in ("index.html", "frame.html", "shop.html", "help.html", "summary.json") + OWN):
            return built_at(root)
        # An open page reloads only for a build that's newer than its own, so a rebuild in the same second still moves on.
        before = kit.moment(built_at(root))
        if before and now <= before:
            now = before + datetime.timedelta(seconds=1)
        return build(root, now)
    except Exception:
        try:
            return built_at(root)
        except Exception:
            return None


def main(argv=None):
    ap = argparse.ArgumentParser(description="Build Hydra-OS's Home into <root>/hydra/home/page/")
    ap.add_argument("--root", default=os.environ.get("HYDRA_ROOT"))
    ap.add_argument("--now", help="the build's moment, ISO 8601 with its offset (default: the clock)")
    args = ap.parse_args(argv)
    if not args.root or not os.path.isdir(os.path.join(os.path.expanduser(args.root), "hydra")):
        print("no Hydra-OS folder at --root", file=sys.stderr)
        return 1
    now = None
    if args.now:
        now = kit.moment(args.now)
        if now is None:
            print("--now is a moment with its offset, like 2025-06-16T10:30:00-04:00", file=sys.stderr)
            return 1
    root = os.path.abspath(os.path.expanduser(args.root))
    try:
        build(root, now)
    except (OSError, ValueError) as e:
        print("Home wasn't built: %s" % type(e).__name__, file=sys.stderr)
        return 1
    print("%s: built" % os.path.join(page_dir(root), "index.html"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
