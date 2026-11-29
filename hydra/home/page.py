#!/usr/bin/env python3
"""Home, Hydra-OS's hub: the greeting, Toward your goals, a tile for each installed app with Add a
widget after them, and Claude asks, with the frame that holds every page, drawn with the main plugin's kit.

What Home says is its own; what each app found is the app's. It reads, and nothing else:
  <root>/hydra/registry.json            which apps are installed, and how each looks before it has run
  <root>/yours/goals.json, sources.json, settings.json and layouts/home.json
  each app's home.json (home/v3), and its say.json for the goals it measures
  Health's day/1 offer, found through the registry, for tonight's lights out in the greeting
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
BAND = ("goals",)                 # Goals is the band across the top, never a tile
ENGINES = ("research", "dreams")  # they read across every app: a row each under the apps, never a tile
ADD = ("Add a widget", "Shows here as your pages fill in.")  # the grid's last tile; this build has no store
ADD_NONE = "More from your pages"  # the tile's name while there's nothing to add: an empty state, never a button's look
RESEARCH_EMPTY = "What Research finds about your goals shows here."  # under Research's tile before its first look
RESEARCH_WHEN = "Research looks into your goals each week, starting the next morning."  # the one truth on its timing
# The first run: a full-frame welcome on the first open, then Show me around's tour of Home filled with examples, then
# the hand-off to the chat for the first goal. Each stage is kept in <root>/hydra/panel/stages.json, which Home's page
# and Claude both read; Home's script writes the welcome, the tour and the hand-off (POST /api/stage).
WELCOME = ("Welcome to Hydra-OS", "A home for your goals. Claude keeps it up to date for you.")
WELCOME_BEATS = ("1. You tell Claude.", "2. It shows up here.", "3. Each morning, Claude leaves you one suggestion.")
WELCOME_PICTURE = {"chat": "Claude", "said": "I want to run a 10K by spring", "reply": "Reply to Claude", "hello": "Good morning.",
                   "goal": "Run a 10K by spring", "saved": "Saved just now", "idea": "Run 20 easy minutes today.", "at": "7:40"}
WELCOME_ACTS = ("Show me around \u00b7 1 minute", "Skip for now")
SHOW_AROUND = "Show me around"
# Show me around's tour: each step's part (a selector; several parts, comma-separated, are lit together), the part
# to light where that isn't shown (the footer's Help where there's no rail), its title and its line.
# Home's first line says it's all an example only while it is. A step whose part isn't on this Home is left out.
TOUR = (("header.head", "", "This is Home", "Your day in one place: your goals, and one suggestion from Claude each morning."),
        (".gband", "", "Goals", "What you're working toward lives here. There are no forms. You tell Claude, and it appears."),
        (".card[data-app=learning]", "", "Research", "Once a week, Claude searches the web for things that help with your goals, like a beginner "
                                                     "running plan or budget travel tips, and leaves them here."),
        (".sgt", "", "Every morning at 7:40", "While the Claude app is open, Claude reads your pages and leaves one suggestion here. You "
                                              "don't have to do anything. Just look."),
        ('.rail a.shop, .rail a[href="/help/"]', ".foot .fl", "Shop and Help", "The Shop will have extra pages for money, wellbeing, people, inbox "
                                                                                 "and content. Nothing to buy today. Help brings this tour back any time."))
TOUR_EXAMPLES = "Everything here now is an example. It disappears when you add your own."  # step 1's second sentence, while it is
# The examples, from the tour until the first real goal, each a step quieter and marked Example.
EXAMPLE = "Example"
EXAMPLE_GOAL = ("Run a 10K by spring", "On pace. Week 3 of 12.")
EXAMPLE_IDEA = "Run 20 easy minutes today, slow enough to talk."
EXAMPLE_FIND = ("A beginner running plan, three runs a week", "Searched in general words: \u2018beginner running plan\u2019.")
# The hand-off, after the welcome's skip or the tour, until a real goal exists.
HANDOFF = ("Your turn. Tell Claude your first goal.", "In the chat beside this page, type what you want to make happen. Or copy one of these:",
           "Cards marked Example go away when you add your own.")
PILLS = ("I want to run a 10K by spring", "I want to save $5,000 for a trip", "I want to read 12 books this year", "Help me pick a goal")
COPIED = "Copied. Paste it in the chat."
SLOT = "Your first goal lands here."
# The suggestion tile under the goals band: the morning review's one suggestion.
SUGGEST = {"head": "This morning\u2019s suggestion", "first": "Your first suggestion", "held": "Your latest suggestion", "new": "New this morning",
           "every": "Each morning at 7:40, Claude leaves you one suggestion here.",
           "practice": "From the practice review Claude just ran. Tomorrow at 7:40 there\u2019s a new one.",
           "morning": "From this morning\u2019s review, at %s.", "yesterday": "From yesterday\u2019s review.", "on": "From the review on %s.",
           "why": "See why on %s",
           "late": "Your morning review runs while the Claude app is open. Say \u2018run my morning review\u2019 in the chat, and Claude runs it now."}
HELP_TOUR = ("Show me around", "The welcome and Home\u2019s one-minute tour, again.", "Start")  # Help's first row
# While Wellbeing offers a widget that isn't on Home, the tile names its findings.
ADD_OFFERS = "Choose one to add:"  # then each offer still off Home, its own button
ADD_ALL = "Every finding your pages offer is on Home."
OFFER = re.compile(r"[a-z0-9-]{1,24}")  # an offer's id
QUOTE = {"text": "First say to yourself what you would be; and then do what you have to do.", "by": "Epictetus"}  # lines.json unread
LINES = os.path.join(HERE, "lines.json")  # about ninety short public-domain lines, one a day by the date
# Home's own tips, in their order, each pointing at its part by a selector of its own: the first real goal's card the
# visit it lands, Claude asks at its first question, a page's suggestion on a morning the review ran, from day three;
# on day two only the rail's Shop; and from day three any page grows by asking Claude, the sky while no city is set,
# and Add a widget.
TIPS = (
    {"id": "home-goals", "block": "goals", "sel": ".gband li.g:not(.exm)", "text": "Your goal is here. Claude keeps it up to date.", "when": "first-visit", "done": "Got it"},
    {"id": "home-asks", "block": "questions", "sel": "[data-block=questions] .qs > *", "text": "Answer here. It saves on the page, no chat needed.", "when": "data"},
    {"id": "home-review", "block": "", "sel": ".web .sg", "text": "This came from this morning's review.", "when": "after-review"},
    {"id": "home-shop", "block": "", "sel": ".rail a.shop", "text": "The Shop has more pages to add.", "when": "day-2"},  # day two's only tip: start tiny
    {"id": "home-grow", "block": "", "sel": ".web .card", "text": "Want a new chart or new data on any page? Ask Claude, in the chat beside this page.", "when": "day-3"},
    {"id": "home-sky", "block": "", "sel": ".head .orb.sun, .head .orb.moon", "text": "Your sky can follow your sun. Tell Claude your city.", "when": "day-3"},
    {"id": "home-widget", "block": "", "sel": ".web .add", "text": "More of your pages' findings can go here.", "when": "day-3"},
)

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
    """Home's tips still to show today: not seen (yours/settings.json's "tips"), and due (kit.tip_due). The sky's waits
    while their city is set, the morning review's until hydra think has run today (ran_today) and, on a home that knows
    its first day, until day three, as day one's review is the practice one and day two's one tip is the Shop's; the
    Shop's waits while every page it lists is in the rail, and the widget's while no page offers one that isn't on Home."""
    root = model.get("root")
    if not root:
        return []
    seen, since = kit.settings_of(root)["tips"].get("home", []), kit.installed_on(root)
    reviewed = ran_today(root, model["now"])
    return [t for t in TIPS if t["id"] not in seen and kit.tip_due(t, model["now"].date(), since, reviewed=reviewed)
            and not (t["id"] == "home-sky" and model["place"]) and not (t["id"] == "home-widget" and not model.get("offers_left"))
            and not (t["id"] == "home-shop" and not set(model.get("sold") or ()) - set(model["apps"]))
            and not (t["id"] == "home-review" and since is not None and (model["now"].date() - since).days < 2)]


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
            if isinstance(q, dict) and q.get("id") and q.get("text"):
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
        "tiles": [t for t in tiles if not t["engine"] and not t["hidden"]], "engines": [t for t in tiles if t["engine"]], "asked": asked[:3],
        "grid": grid(tiles, layout), "offers_left": offers_left(tiles, layout), "offers_any": any(t["offers"] for t in tiles),
        "name": name.strip().split(" ")[0][:24], "name_from": you.get("name_from") if isinstance(you, dict) else None,
        "practice_owed": isinstance(you, dict) and you.get("practice_later") is True,  # the first day closed outside the folder
        "first_done": isinstance(you, dict) and you.get("first_at") == "done",  # the first session done, as Hydra-OS reads it
        "out": lights_out(root, apps, today),
        "helpers": helpers_of(root),
        "sold": {p.get("id") for p in kit.shop_doc(root)["pages"] if isinstance(p, dict)},  # the Shop's pages, which a tile sets up
        "quote": day_quote(root, today, goals),
        "new": not any(t["home"] for t in tiles if not t["hidden"]),  # nothing has run yet: the day-zero hub. Goals has no tile, so its run doesn't end it
        "has_goals_app": "goals" in apps,
        "place": kit.place_of(root), "root": root,
        "ready": core_ready(root, apps), "whats_new": whats_new(root, apps),  # a newer Hydra-OS, and what's new after an update
        "sourced": sourced,
        "first": first_run(root, goals),
    }
    model["suggestion"] = suggestion(model)  # the morning review's one suggestion, for the tile under the band
    return model


def ran_at(root):
    """When the morning review last ran (hydra think's ran.json), or None."""
    doc = kit.read_json(os.path.join(root, "hydra", "think", "ran.json"), {}) if root else {}
    return kit.moment(doc.get("at")) if isinstance(doc, dict) and isinstance(doc.get("at"), str) else None


def first_run(root, goals):
    """The first run's stages, from <root>/hydra/panel/stages.json, as Home reads it ({stage: {"at", "how"}}), and what
    they mean for Home: the examples show until the first real goal; the welcome is due on the first open before it; the
    hand-off shows once the welcome was skipped or the tour reached, until the first goal."""
    doc = kit.read_json(os.path.join(root, "hydra", "panel", "stages.json"), {}) if root else {}
    stages = {k: v for k, v in doc.items() if isinstance(v, dict) and isinstance(v.get("how"), str)} if isinstance(doc, dict) else {}
    kept = kit.read_json(os.path.join(root, "yours", "goals.json"), {}) if root else {}
    rows = [g for g in (kept.get("goals") if isinstance(kept, dict) else None) or [] if isinstance(g, dict)]
    examples = not ("first_goal" in stages or rows or goals["goals"] or goals.get("record"))
    return {"stages": stages, "examples": examples, "welcome": examples and "welcome" not in stages,
            "handoff": examples and ("tour" in stages or (stages.get("welcome") or {}).get("how") == "skipped"),
            "recorded": isinstance(doc, dict) and doc.get("contract") == "stages/v1"}  # a home from before the record has none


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
    """The morning review's one suggestion, for the tile under the goals band: an example before the first goal; else
    the first page's, in Home's order, as the review left it, and when it came (the practice review's first, the
    morning's new one, or an older one); else its empty line."""
    if model["first"]["examples"]:
        return {"state": "example", "text": EXAMPLE_IDEA, "note": SUGGEST["every"], "app": ""}
    for t in model["tiles"]:
        s = (t["home"] or {}).get("suggest")
        if not (isinstance(s, dict) and isinstance(s.get("text"), str) and s["text"].strip()) or t["stale"]:
            continue
        ran, today = ran_at(model["root"]), model["today"]
        if ran and model.get("now") and model["now"].tzinfo:
            ran = ran.astimezone(model["now"].tzinfo)  # its day and time where they are
        practice = model["first"]["stages"].get("practice_review") or {}
        practiced = practice.get("how") == "done" and str(practice.get("at") or "")[:10] == today.isoformat()
        if ran and ran.date() == today:
            state, note = ("first", SUGGEST["practice"]) if practiced else ("new", SUGGEST["morning"] % minutes_said(ran.hour * 60 + ran.minute))
        elif ran:
            state, note = "held", SUGGEST["yesterday"] if (today - ran.date()).days == 1 else SUGGEST["on"] % DAYS[ran.weekday()]
        else:
            state, note = "held", ""
        return {"state": state, "text": kit.capital(s["text"].strip()), "note": note, "app": t["id"], "title": t["title"],
                "link": kit.page_link(s.get("link")) or "/%s/" % t["id"]}
    return {"state": "empty", "text": SUGGEST["every"], "note": "", "app": ""}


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
    from the Shop that hasn't run, finished in the chat, "Finish setting up Finance: type 'set up Finance' in the chat
    beside this page."; its add filed the request already, and the same step shows nowhere else."""
    for t in model["tiles"]:
        if t["id"] in model.get("sold", ()) and t["setup"] and not t["home"] and not t["reading"] and t["id"] not in model["sourced"]:
            return {"text": kit.NEXT_FINISH % (t["title"], t["title"])}, t["id"]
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
    goal needs; "" while Home doesn't need the person. Before the first goal, the hand-off is the step (handoff())."""
    step, app_id = first_step(model)
    if not step:
        step, app_id = later_step(model)
    return kit.next_step(step, app_id, here="home") if step else ""


def handoff(model):
    """The hand-off to the chat for the first goal, at Home's top while the examples show: hidden until the welcome was
    skipped or the tour reached, so home.js shows it as they end, and while a page from the Shop is still to set up,
    whose step comes first. Its pills copy a goal to paste in the chat."""
    f = model["first"]
    if not f["examples"]:
        return ""
    shown = f["handoff"] and not first_step(model)[0]
    pills = "".join('<button type="button" class="pill" data-copy="%s">%s</button>' % (esc(t), esc(t)) for t in PILLS)
    return ('<section class="t hoff" data-block="handoff"%s%s aria-labelledby="hoff-h"><span class="nsi" aria-hidden="true">%s</span>'
            '<div class="hoffw"><h2 id="hoff-h">%s</h2><p>%s</p><div class="pills">%s</div>'
            '<p class="hsaid" role="status" aria-live="polite" data-copied="%s"></p><p class="hoff-ex">%s</p></div></section>') % (
        "" if shown else " hidden", "" if "handoff" in f["stages"] else " data-mark", kit.icon("message"), esc(HANDOFF[0]), esc(HANDOFF[1]),
        pills, esc(COPIED), esc(HANDOFF[2]))


def welcome(model):
    """The welcome, full-frame, for home.js: due on the first open before the first goal (data-due), and played again by
    /?tour=1. Its picture is three beats in a calm loop, still under reduced motion."""
    p = WELCOME_PICTURE
    pic = ('<div class="wlc-pic" aria-hidden="true"><div class="wlc-chat"><span class="wlc-who">%s</span><span class="wlc-ln a"></span>'
           '<span class="wlc-ln b"></span><span class="wlc-ln c"></span><span class="wlc-bub">%s</span><span class="wlc-inp">%s</span></div>'
           '<div class="wlc-home"><span class="wlc-hi">%s</span><span class="wlc-sky"><i class="wlc-orb"></i><span class="wlc-clock">%s</span></span>'
           '<span class="wlc-card wlc-goal"><b>%s</b><span class="wlc-bar"><i></i></span><span>%s</span></span>'
           '<span class="wlc-card wlc-idea">%s<b>%s</b></span></div></div>') % (
        esc(p["chat"]), esc(p["said"]), esc(p["reply"]), esc(p["hello"]), esc(p["at"]), esc(p["goal"]), esc(p["saved"]), kit.icon("sun"), esc(p["idea"]))
    return ('<div class="wlc" role="dialog" aria-modal="true" aria-labelledby="wlc-h" hidden%s><div class="wlc-in"><h1 id="wlc-h">%s</h1>'
            '<p class="wlc-sub">%s</p>%s<ol class="wlc-caps">%s</ol><p class="wlc-acts"><button type="button" class="wlc-go" data-go>%s</button>'
            '<button type="button" class="wlc-skip" data-skip>%s</button></p></div></div>') % (
        " data-due" if model["first"]["welcome"] else "", esc(WELCOME[0]), esc(WELCOME[1]), pic, "".join("<li>%s</li>" % esc(b) for b in WELCOME_BEATS),
        esc(WELCOME_ACTS[0]), esc(WELCOME_ACTS[1]))


def tour(model):
    """Show me around's tour, for home.js: five steps on Home, each its part, the part to light where that isn't shown,
    its title and its line. Home's first line says it's all an example only while it is."""
    steps = "".join('<li data-sel="%s" data-alt="%s" data-title="%s">%s</li>' % (
        esc(sel), esc(alt), esc(title), esc(line + (" " + TOUR_EXAMPLES if i == 0 and model["first"]["examples"] else "")))
        for i, (sel, alt, title, line) in enumerate(TOUR))
    return '<ol class="htour" hidden>%s</ol>' % steps


def suggestion_tile(model):
    """The suggestion tile, full width under the goals band: its sun, what it is, the suggestion and where it came from,
    with See why on its page; the example marked Example, the morning's new one with its lime dot. Its line for a
    review that hasn't run this morning, in the page's hidden markup, is shown by home.js while Home's server says
    it's late."""
    s = model["suggestion"]
    head = {"first": SUGGEST["first"], "held": SUGGEST["held"]}.get(s["state"], SUGGEST["head"])
    side = ('<span class="extag">%s</span>' % esc(EXAMPLE) if s["state"] == "example"
            else '<span class="sgn"><i></i>%s</span>' % esc(SUGGEST["new"]) if s["state"] == "new" else "")
    quiet = s["state"] == "empty"
    said = [esc(s["note"])] if s["note"] else []
    if s.get("link"):
        said.append('<a href="%s" target="_top">%s</a>' % (esc(s["link"]), esc(SUGGEST["why"] % s["title"])))
    more = '<p class="sgm">%s</p>' % " ".join(said) if said else ""
    late = '<p class="sgx sgt-late" hidden>%s</p>' % esc(SUGGEST["late"]) if s["state"] in ("empty", "held") else ""
    late_head = ' data-late="%s"' % esc(SUGGEST["head"]) if late and head != SUGGEST["head"] else ""  # the late line is under this morning's head
    return ('<section class="t sgt%s" data-block="suggestion" data-state="%s" aria-labelledby="sgt-h"><span class="sgsun" aria-hidden="true">%s</span>'
            '<p class="sgh"><span id="sgt-h"%s>%s</span>%s</p><p class="sgx%s">%s</p>%s%s</section>') % (
        " exm" if s["state"] == "example" else "", s["state"], kit.icon("sun"), late_head, esc(head), side, " quiet" if quiet else "", esc(s["text"]), more, late)


def minutes_said(m):
    """Minutes after midnight, as the page says a time: 1260 -> "9:00 pm"."""
    m %= 1440
    return "%d:%02d %s" % (m // 60 % 12 or 12, m % 60, "am" if m < 720 else "pm")


def date_more(model):
    """What follows the date: tonight's lights out when Health has it, which home.js joins to
    the sunset once a place is set. One dot at most."""
    out, place = model["out"], model["place"]
    if not out and not place:
        return ""
    attrs = (' data-lo="%s"' % esc(minutes_said(out)) if out else "") + (" data-sunset" if place else "")
    return '<span data-more%s>%s</span>' % (attrs, esc(" \u00b7 Lights out %s" % minutes_said(out)) if out else "")


def not_you(model):
    """Not you?: while the name Home greets with is the Mac account's first name, as setup kept it (you.json's
    "name_from": "account"), a small button beside the greeting lets them change it on the page (POST /api/name, in
    home.js), its field opening under them; an empty one means no name. Once the name is theirs, it goes.
    (button, field), or ("", "")."""
    if not model["name"] or model.get("name_from") != "account":
        return "", ""
    return ('<button type="button" class="nm" data-rename>Not you?</button>',
            '<div class="nmf" hidden>%s<p class="said" role="status" aria-live="polite"></p></div>' % kit.field(
                "nm-f", "What should we call you?", "First name", maxlength=60, button="Save"))


def head(model):
    today, quote = model["today"], model["quote"]
    cite = "<cite>%s</cite>" % esc(quote["by"]) if isinstance(quote.get("by"), str) and quote["by"].strip() else ""
    return ('<header class="head"><i class="orb sun" aria-hidden="true"></i><i class="orb moon" aria-hidden="true"></i><div class="top"><div>'
            '<div class="hi"><h1 data-greet data-name="%s" data-out="%s">%s</h1>%s</div>%s<p class="date">%s, %s %d%s</p>%s</div>'
            '<blockquote class="quote"><p>“%s”</p>%s</blockquote></div></header>') % (
        esc(model["name"]), model["out"] or "", esc(greeting(model)), *not_you(model), DAYS[today.weekday()], MONTHS[today.month - 1], today.day,
        date_more(model),  # lights out, and sunset once their place is set: home.js, from the kit's sun
        "", esc(quote["text"].strip()), cite)


def shown_goals(model):
    """The band's goals as it draws them, and the tally it shows, which the summary says too: with one or two goals, a
    goal that's behind says why from its measuring app, and there's no tally."""
    readings = model["goals"]["goals"]
    if len(readings) <= 2:
        return [dict(r, caption=r["why_pace"]) if r["state"] == "behind" and r["why_pace"] else r for r in readings], ""
    return readings, model["goals"]["tally"]


MORE_GOALS = kit.SOMETHING_ELSE


def goal_card(reading):
    """One of a few goals, as a card in the band: its name, its bar, its pace, its next step, and which page counts it,
    or, kept by hand, that Claude checks in on it with them, as Goals says it. A goal not counted yet says what it waits
    for in its own line."""
    by = ""
    if reading["state"] != "new" and reading.get("app"):
        by = '<span class="gby">%s%s</span>' % (kit.icon(kit.app_icon(reading["app"])), esc(
            kit.CHECKS_IN if reading["app"] == "goals" else "%s counts it." % (reading.get("app_title") or reading["app"].capitalize())))
    return kit.goal_item(reading, home=True, under=by)


def goal_slot():
    """The band's room for the next goal, shaped like Add a widget's dashed tile. It points to the chat, where a new goal
    is shaped and saved: no button, and nothing more to do."""
    lead, rest = MORE_GOALS.split("? ", 1)
    return '<li class="gadd">%s<b>%s?</b> <span>%s</span></li>' % (kit.icon("message"), esc(lead), esc(rest))


def band(model):
    """Toward your goals: every goal in hand, read as Goals reads them. Until one is measured, each row says who will
    measure it, over the line that invites the next goal, as under goals in hand everywhere. Before the first goal, an
    example goal, a step quieter and marked Example, beside the slot the first one lands in; with no goal after that,
    what shows here, with a few goals in plain words."""
    readings = model["goals"]["goals"]
    title = '<a href="/goals/" target="_top">Goals</a>' if model["has_goals_app"] else "Goals"
    rows, tally = shown_goals(model)  # the tally shows only from three goals
    top = '<div class="gt"><h2 class="h" id="h-goals">%s</h2>%s</div>' % (title, kit._tally(tally))
    if 1 <= len(readings) <= 3:  # a few goals use the space: each a card, then the room for the next one
        body = '<ul class="gl5 gcards n%d" style="--n:%d">%s%s</ul>' % (len(readings), len(readings), "".join(goal_card(r) for r in rows), goal_slot())
    elif model["measured"]:
        n, few = len(readings), len(readings) <= 2
        if few:  # one or two: each row spans the tile, and a goal that's behind says why, from its measuring app
            body = '<ul class="gl5 few" style="--n:1;--n3:1;--n2:1">%s</ul><p class="gq">%s</p>' % (
                "".join(kit.goal_item(r, home=True) for r in rows), esc(MORE_GOALS))
        else:
            cols = "--n:%d;--n3:%d;--n2:%d" % (max(2, min(5, n)), max(2, min(3, n)), 2)
            body = '<ul class="gl5" style="%s">%s</ul>' % (cols, "".join(kit.goal_item(r, home=True) for r in readings))
    else:
        rows = "".join('<li%s><span class="gn">%s</span>%s%s</li>' % (kit._attrs(*kit._goal_style(r)), esc(r["text"]), kit.goal_bar(r) if kit.has_track(r) else "",
                                                                      kit.goal_status(r))
                       for r in readings)
        if not readings and model["first"]["examples"]:  # an example goal, a step quieter, beside the slot the first one lands in
            body = ('<ul class="gl5 gcards n1" style="--n:1"><li class="g exm" style="--c:var(--goals);--at:25%%;--due:28%%"><span class="extag">%s</span>'
                    '<span class="gn">%s</span><span class="gb" role="img" aria-label="An example, a quarter of the way."><i></i><b></b></span>'
                    '<span class="gs">%s</span></li><li class="gadd gslot">%s<b>%s</b></li></ul>') % (
                esc(EXAMPLE), esc(EXAMPLE_GOAL[0]), esc(EXAMPLE_GOAL[1]), kit.icon("target"), esc(SLOT))
        else:
            body = '<div class="g0"><ul class="g0l">%s</ul>%s</div>' % (rows, kit._something_else() if readings else kit.goal_field(first=True, examples=True))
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


def widget(w, model):
    """An added widget: one of an app's other findings in the one tile shape, from its current
    offer: the app's symbol with the finding's name, how it stands, its line and its 14 days, then the button that takes
    it off Home (POST /api/widget/remove, in home.js)."""
    t, o = w["tile"], w["offer"]
    cls, style = kit.tint(t["id"], t["accent"])
    title = o["title"].strip()
    name = '%s<a href="/%s/" target="_top">%s</a>' % (kit.icon(kit.app_icon(t["id"], t["icon"])), esc(t["id"]), esc(title))
    word = o["word"].strip() if isinstance(o.get("word"), str) else ""
    as_of = kit.moment(t["home"].get("as_of"))
    if (t["home"].get("state") in ("stale", "failed") or t["stale"]) and as_of:
        word = "As of " + kit.short_day(as_of.date())
    status = '<span class="st%s">%s</span>' % (" off" if word.lower().endswith(("behind", "missed")) else "", esc(word)) if word else ""
    body = '<header class="ch"><h2>%s</h2>%s</header><p class="say">%s</p>' % (name, status, esc(kit.capital(o["line"].strip()) if isinstance(o.get("line"), str) else ""))
    days = o.get("days") if isinstance(o.get("days"), dict) else None
    if charted(days):  # two days with values at least: one bar alone, or none, is no chart
        body += kit.chart(days, to=model["today"], label_on_line=True, group=True, says=days.get("says"))
    if isinstance((days or {}).get("caption"), str) and days["caption"].strip():
        body += '<p class="gl"><span class="cap">%s</span></p>' % esc(days["caption"].strip())
    body += '<p class="act0"><button type="button" class="tb" data-remove="%s">Take off Home</button></p>' % esc(w["id"])
    return "<article%s>%s</article>" % (kit._attrs(" ".join(c for c in ("t", "card", "wd", cls) if c), style, tabindex="0",
                                                  data_widget=w["id"], data_name=title), body)


def example_find(t, model):
    """Research's example find, a step quieter and marked Example, under its tile until the first goal."""
    if t["id"] != "learning" or not model["first"]["examples"]:
        return ""
    return '<div class="exf exm"><span class="extag">%s</span><b>%s</b><span>%s</span></div>' % (esc(EXAMPLE), esc(EXAMPLE_FIND[0]), esc(EXAMPLE_FIND[1]))


def tile(t, model):
    """One app's tile, in the one shape: its symbol and name, how it stands, the finding, the 14 days, and the goal it moves."""
    cls, style = kit.tint(t["id"], t["accent"])
    home, about = t["home"], t["about"]
    name = '%s<a href="/%s/" target="_top">%s</a>' % (kit.icon(kit.app_icon(t["id"], t["icon"])), esc(t["id"]), esc(t["title"]))
    attrs = kit._attrs(" ".join(c for c in ("t", "card", cls) if c), style, tabindex="0" if home and not model["new"] else None, data_app=t["id"],
                       data_item=t["id"], data_name=t["title"], data_feeds=" ".join(t["feeds"]))
    if not home:  # just installed: its name, its line, which says what will show, and the one thing it needs, if any; no empty chart
        needs, via = (about.get("needs") or "").strip(), (about.get("via") or "").strip()
        body = '<header class="ch"><h2>%s</h2></header><p class="say0">%s</p>%s' % (
            name, esc(READING if t["reading"] else kit.capital(about.get("line") or "")),
            # Research's line says how it works, so it adds what will show there, in its own words
            '<p class="via es1">%s</p>' % esc(RESEARCH_EMPTY) if t["id"] == "learning" else "")
        if t["reading"]:  # the file is in: nothing to do but wait for its read
            pass
        elif t["id"] in model.get("sold", ()) and t["setup"]:  # a page from the Shop: its line; its one step is Home's chip and its own page's
            body += '<p class="act0"><span class="via">%s</span></p>' % esc(via) if via else ""
        elif needs and t["drop"]:  # its one way in is a file: the tap opens its page at the drop place, and files nothing
            body += '<p class="act0"><a class="cta" href="/%s/#drop" target="_top">%s</a><span class="via">%s</span></p>' % (
                esc(t["id"]), esc(needs), esc("The %s page shows you how." % t["title"]))
        elif needs:
            body += '<p class="act0">%s%s</p>' % (kit.connect(t["id"], needs), '<span class="via">%s</span>' % esc(via) if via else "")
        return "<article%s>%s%s</article>" % (attrs, body, example_find(t, model))
    word = (home.get("word") or "").strip()
    stale = home.get("state") in ("stale", "failed") or t["stale"]  # or its say.json is past its stale_after
    as_of = kit.moment(home.get("as_of"))
    if stale and as_of:
        word = "As of " + kit.short_day(as_of.date())
    status = '<span class="st%s">%s</span>' % (" off" if word.lower().endswith(("behind", "missed")) else "", esc(word)) if word else ""  # Goals' "2 behind" too
    move = home.get("move") if isinstance(home.get("move"), dict) and home["move"].get("text") else None
    said = READING if t["reading"] else kit.capital(move["text"] if move else home.get("line") or "")  # every tile line starts with a capital
    body = '<header class="ch"><h2>%s</h2>%s</header><p class="say">%s</p>' % (name, status, esc(said))
    days = home.get("days") if isinstance(home.get("days"), dict) else None
    if charted(days):  # two days with values at least: one bar alone, or none, is no chart
        body += kit.chart(days, to=model["today"], label_on_line=True, group=True, says=days.get("says"))
    href = kit.page_link(move.get("link")) if move else None
    words = kit.MOVE_DO.get(href.rpartition("#")[2]) if href and "#" in href else None
    if words and not t["reading"]:  # the move's one button, under the chart: an old export's "Add a fresh export"
        body += '<p class="act0"><a class="cta" href="%s" target="_top">%s</a></p>' % (esc(href), esc(words))
    goal = next((r for r in model["goals"]["goals"] if r["app"] == t["id"]), None)
    caption = (days or {}).get("caption") or ""
    if goal or caption:
        body += '<p class="gl">%s%s</p>' % (kit.icon("target") + esc(goal["text"]) if goal else "", '<span class="cap">%s</span>' % esc(caption) if caption else "")
    suggest = home.get("suggest") if isinstance(home.get("suggest"), dict) and isinstance(home["suggest"].get("text"), str) else None
    if suggest and suggest["text"].strip() and not stale and (model.get("suggestion") or {}).get("app") != t["id"]:  # the tile ends in its suggestion, none once it's stale, and none the suggestion tile says
        body += '<p class="sg">%s<a href="%s" target="_top">See why on %s</a></p>' % (
            esc(kit.capital(suggest["text"].strip())), esc(kit.page_link(suggest.get("link")) or "/%s/" % t["id"]), esc(t["title"]))
    elif t["id"] == model.get("review_tile"):  # where its suggestion would be, while they said no to the morning review
        body += '<p class="sg nrv">%s %s</p>' % (esc(kit.REVIEW_OFF), kit.REVIEW_ON)
    return "<article%s>%s%s</article>" % (attrs, body, example_find(t, model))


def add_tile(model):
    """Add a widget, the grid's last tile, in the target's shape. Each of the pages' offers not on Home yet is its own
    button, which adds it on the page (POST /api/widget/add), with no turn in the chat. With none, the tile says where
    they'll come from, or that every one is on Home already."""
    offers = model["offers_left"]
    if not offers:  # nothing to add: a quiet empty state, with no button's look and no mark
        return '<div class="t add none" data-block="add"><b>%s</b><span class="how">%s</span></div>' % (
            esc(ADD_NONE), esc(ADD_ALL if model.get("offers_any") else ADD[1]))
    how = '<span class="how">%s</span><span class="offs">%s</span>' % (esc(ADD_OFFERS), "".join(
        '<button type="button" class="alt" data-do="widget/add" data-fields=\'{"id": "%s"}\' data-then="hide">%s</button>' % (esc(o["id"]), esc(o["title"]))
        for o in offers))
    return '<div class="t add" data-block="add"><b>%s</b>%s</div>' % (esc(ADD[0]), how)


def engine(t, model):
    """Research or Dreams: one row under the apps, stating its top item, or when it starts."""
    cls, style = kit.tint(t["id"], t["accent"])
    link = '<a class="go" href="/%s/" target="_top"><b>%s</b></a>' % (esc(t["id"]), esc(t["title"]))
    if t["home"] and t["home"].get("line"):
        words = "%s: <span>%s</span>" % (link, esc(t["home"]["line"]))
    elif t["id"] == "research":
        words = "%s %s" % (link, RESEARCH_WHEN.split(" ", 1)[1].rstrip("."))  # the one truth on its timing
    else:
        at = None
        try:
            hh, mm = (int(x) for x in str(t["schedule"].get("at")).split(":"))
            at = datetime.time(hh, mm)
        except (TypeError, ValueError):
            pass
        words = "%s %s" % (link, "runs tonight at %s, after your first day" % kit.clock(at) if at else "runs overnight, after your first day")
    return '<div%s>%s<span>%s</span></div>' % (kit._attrs(" ".join(c for c in ("sp", cls) if c), style, role="group", tabindex="0" if t["home"] else None,
                                                         aria_label=t["title"], data_eng=t["id"]), kit.icon(kit.app_icon(t["id"], t["icon"])), words)


def web(model):
    """The goals band, the apps that feed it with Add a widget after them, and the engines under them, when they're
    installed. What belongs together lights together."""
    cards = "".join(tile(x, model) if kind == "tile" else widget(x, model) for kind, x in model["grid"])
    dock = '<div class="gdock" aria-hidden="true"><div class="gbar" style="--n:%d"></div></div>' % max(2, min(5, len(model["goals"]["goals"]))) if model["measured"] else ""
    strip = '<div class="strip">%s</div>' % "".join(engine(t, model) for t in model["engines"]) if model["engines"] else ""
    return ('<section class="web%s" data-to="%s" data-today="%s" aria-label="Your goals, and the pages that feed them.">%s%s'
            '<div class="lane"><h2 class="h plate" id="h-apps">Your pages</h2><div class="dayw"><p class="plate day" aria-live="polite"></p></div></div>'
            '<div class="grid" data-block="apps" role="group" aria-labelledby="h-apps">%s%s</div>%s</section>') % (
        " new" if model["new"] else "", window_end(model).isoformat(), model["today"].isoformat(), dock, band(model) + suggestion_tile(model), cards,
        add_tile(model), strip)


ASKS_NOTE = "Written from your goals and your last two weeks. Your answers shape tomorrow's page."
ASKS_EMPTY = "Nothing to ask yet. Questions show here after your first goal."  # before any goal
ASKS_HINT = "When a page has a question for you, it asks here, and you answer in a line."  # what shows here, on a quiet day


def window_end(model):
    """The last day of the tiles' 14 days, for home.js's day read-out: the charts' own when they all end on one day, like
    an old export's last day, else today."""
    ends = {kit.day((t["home"].get("days") or {}).get("to")) for t in model["tiles"] if t["home"] and isinstance(t["home"].get("days"), dict)}
    ends.discard(None)
    return ends.pop() if len(ends) == 1 else model["today"]


def ask_tag(title, goal, text):
    """A question's label in Claude asks: its page, and the goal it's about, unless its own words already name that goal,
    as the check-in's "How's '<goal>' going?" does."""
    if goal and "'%s'" % goal in text:
        goal = ""
    return " \u00b7 ".join(t for t in (title, goal) if t)


def asks(model):
    """Claude asks: its questions under one note, and nothing at all until there's a question."""
    texts = {r["id"]: r["text"] for r in model["goals"]["goals"]}
    items = [kit.question(q, app_id, tag=ask_tag(title, texts.get(q.get("goal"), ""), q.get("text") or ""), accent=accent)
             for app_id, title, accent, q in model["asked"]] if model["goals"]["goals"] else []
    return kit.asks(items, note=ASKS_NOTE, own=False) if items else ""


def summary(model, built_at):
    """What Home says, for Claude to read when the person asks about it, and for the focus taps (summary/v1)."""
    goals = model["goals"]
    rows, tally = shown_goals(model)  # as the band says them
    blocks = [{"id": "goals", "title": "Goals", "says": tally,
               "figures": [{"label": r["text"], "value": " ".join(x for x in (r["word"], "· " + r["caption"] if r["word"] and r["caption"] else r["caption"]) if x)} for r in rows],
               "items": [{"id": r["id"], "label": r["text"]} for r in goals["goals"]] if model["measured"] else []},
              {"id": "apps", "title": "Your pages", "says": "",
               "figures": [{"label": t["title"], "value": ((t["home"].get("move") or {}).get("text") or t["home"].get("line") or "") if t["home"] else t["about"].get("line") or ""} for t in model["tiles"]]
                          + [{"label": w["offer"]["title"].strip(), "value": w["offer"].get("line") or ""} for kind, w in model["grid"] if kind == "widget"],
               "items": [{"id": t["id"], "label": t["title"]} for t in model["tiles"]]}]
    if model["goals"]["goals"] and model["asked"]:  # Claude asks, as the page draws it: only with a question
        blocks.append({"id": "questions", "title": "Claude asks", "says": "", "figures": [], "items": [{"id": q["id"], "label": q["text"]} for _, _, _, q in model["asked"]]})
    return {"contract": "summary/v1", "app": "home", "built_at": built_at, "as_of": built_at, "headline": tally, "blocks": blocks,
            "suggestions": [], "open_questions": [q["id"] for _, _, _, q in model["asked"] if not isinstance(q.get("answer"), dict)]}


def said_list(words):
    """["Home", "Goals", "Wellbeing"] -> "Home, Goals and Wellbeing"."""
    return words[0] if len(words) == 1 else "%s and %s" % (", ".join(words[:-1]), words[-1])




# Help: plain answers, a report, and the two lines about Claude and Anthropic.
DESCRIPTION = ("Hydra-OS is a set of plugins for Claude Code. It requires your own Claude plan (Pro or higher); you sign in "
               "with Anthropic directly. Hydra-OS never sees your login and doesn't include or resell Claude usage.")
HELP = (
    ("about", "What is Hydra-OS?", DESCRIPTION),
    ("free", "What comes with Hydra-OS?",
     "Home, Goals and Research come with it, free. Wellbeing, Finance, People, Inbox and Content are pages you can add from the Shop."),
    ("devtools", "My Mac asked to install developer tools. What do I do?",  # Claude Code itself may run git and bring up Apple's window
     "Choose Not Now. Hydra-OS doesn't need them, and Claude works without them."),
    ("goal", "How do I set a goal?",
     "Tell Claude what you're working toward, in the chat beside this page. Goals keeps it, and the page that can count it does."),
    ("current", "How do my pages stay up to date?",
     "Each page updates every morning by itself. Pages that read your accounts do it in the morning review, which runs in your "
     "Claude app each morning. The more pages you have, the more of your plan it uses. Others read a file you drop on them."),
    ("repair", "A page says it hasn't updated. What do I do?",
     "Choose Repair above. Hydra-OS checks itself, fixes what it can and says what it changed."),
    ("shop", "How do I add a page from the Shop?",
     "Open the Shop at the foot of the rail. Choose Get, or paste the key you were given in the Shop, and the page joins "
     "your rail. Then type 'set up' and its name in the chat beside this page, like 'set up Finance', and Claude sets it up with you."),
    ("update", "How do I update Hydra-OS?",
     "When a newer Hydra-OS is ready, Home says so at the top. Choose Update there, and Hydra-OS updates itself, then shows "
     "what's new. Your goals, your pages' records and your own changes stay."),
    ("remove", "How do I remove Hydra-OS?", "Choose Remove Hydra-OS\u2026 at the foot of this page. It asks you first, right there."),
    ("records", "Where are my records?", "As files on your Mac, in the Hydra-OS folder in your home folder. There's no server of ours."),
    ("leaves", "What leaves my Mac?",
     "What Claude reads for each page, under your own account; the Shop's daily list, which sends nothing about you; and Research's "
     "searches, in general words only. The Privacy page says it all."),
)
REPORT = ("Something's wrong. Who do I tell?", "Copy a report", "It shows how Hydra-OS is running, never your records, and you see all of it before you copy it.")
REMOVE_ASK = ("Remove Hydra-OS? Your Hydra-OS folder goes to the Trash, so you can take it back. "
              "Your Claude chats stay in Claude.")  # asked on the page, in Remove's place
HELP_FILE = os.path.join(HERE, "help.json")  # the contact address, once one is set
# Help's first line and its rows.
HELP_LINE = "Ask Claude anything in the chat beside this page."
# Hydra-OS's two background helpers, Home's server and the tick, as config.json's "helpers" says: the line under Help's row
HELPERS = {"on": "Home and the daily reads start when you log in.", "off": "Home and the daily reads start with a Hydra-OS chat."}
HELP_ROWS = {"review": "Each morning Claude reads your pages and puts the day's moves on Home. It uses some of your Claude plan each morning.",  # its plan use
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


def notes_for(version):
    """The CHANGELOG's lines for a version: under its own "## <version>", each "- " line, plain, at most five of 120."""
    try:
        with open(CHANGELOG, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return []
    out, inside = [], False
    for line in text.splitlines():
        if line.startswith("## "):
            inside = line[3:].strip() == version
        elif inside and line.startswith("- "):
            said = " ".join(line[2:].split())
            if 0 < len(said) <= 120:
                out.append(said)
    return out[:5]


def whats_new(root, apps):
    """(version, lines) once after an update: setup keeps the installed version as seen (yours/settings.json's whats_new),
    so a first install shows nothing, and an update shows its own lines until Close. None otherwise."""
    have = installed(apps)
    seen = (kit.read_json(os.path.join(root, "yours", "settings.json"), {}) or {}).get("whats_new")
    if not isinstance(seen, str) or not seen or seen == have:
        return None
    lines = notes_for(have)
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


def updates(model):
    """The quiet lines atop Home's grid: a newer Hydra-OS ready, with Update, which updates on the page (POST
    /api/update) and opens the new build once it's in; and What's new, once after an update, its version's first three
    lines by their titles, gone after one visit (home.js tells Home's server it was seen as the page goes)."""
    out = ""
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
    rows = [row(HELP_TOUR[0], HELP_TOUR[1], '<a class="cta" href="/?tour=1" target="_top">%s</a>' % esc(HELP_TOUR[2]), ident="tour"),  # replays the welcome and the tour
            row("Morning review: %s" % (HELP_ROWS["review_waits"] if review_waits(model) else "On." if on else "Off."), HELP_ROWS["review"],
                '<button type="button" class="cta" id="do-review" data-do="review" data-fields=\'{"on": %s}\' data-then="reload">Turn %s</button>'
                % ("false" if on else "true", "off" if on else "on"))]
    if turn:
        rows.append(row("Background helpers: %s." % helpers.capitalize(), HELPERS[helpers],
                        '<button type="button" class="cta" id="do-helpers" data-do="helpers" data-fields=\'{"on": %s}\' data-then="reload">Turn %s</button>'
                        % ("true" if turn == "on" else "false", turn)))
    rows += [row(button, line, '<button type="button" class="cta" id="rep-show">%s</button>' % esc(button),
                '<div class="rep" id="rep" hidden><pre class="rept" id="rep-text" tabindex="0" aria-label="The report"></pre>'
                '<p class="act0"><button type="button" class="cta" id="rep-copy">Copy</button></p></div>'
                '<p class="said" id="rep-said" role="status" aria-live="polite"></p>', ident="report"),
            row("Repair", HELP_ROWS["repair"], '<button type="button" class="cta" data-do="repair" data-fields=\'{"app": ""}\'>Repair</button>'),
            row("Privacy", HELP_ROWS["privacy"], '<a class="cta" href="/privacy/" target="_top">Read it</a>')]
    support = kit.shop_support(model.get("root"))
    if support:  # the catalog's support block: questions to its address
        rows.append(row(kit.SHOP_QUESTIONS[0], kit.SHOP_QUESTIONS[1] % support["email"], ident="support"))
    elif contact:  # no address drawn until one is set
        rows.append('<li class="hr"><div><b>Write to us</b><p>%s</p></div></li>' % esc(contact))
    items = "".join('<details class="qa" id="q-%s"><summary>%s</summary><p class="ha">%s</p></details>' % (i, esc(t), esc(a)) for i, t, a in HELP)
    body = ('<section data-block="header" class="hph"><h1 class="crumb"><a href="/" target="_top">Home</a><i aria-hidden="true">/</i><span>Help</span></h1>'
            '<p class="sub">%s</p></section>\n<main class="pg hp">\n'
            '<section class="t sec" data-block="help" aria-label="Help"><ul class="hrows">%s</ul></section>\n'
            '<section class="t sec" data-block="answers" aria-labelledby="h-questions"><h2 class="hq0" id="h-questions">Questions</h2>%s</section>\n'
            '<p class="t rm"><button type="button" class="alt" data-do="remove" data-fields=\'{"confirm": true}\' data-yes="Remove" '
            'data-question="%s">Remove Hydra-OS\u2026</button></p>\n'
            '<div class="t foot ai">%s</div>\n</main>\n%s') % (
        esc(HELP_LINE), "".join(rows), items, esc(REMOVE_ASK), "".join("<p>%s</p>" % esc(t) for t in kit.SHOP_AI), kit.footer(model["now"]))
    return kit.document("help", "Help", body, accent=205, built_at=model["now"].isoformat(timespec="seconds"), run="by-hand",
                        as_of=model["now"].isoformat(timespec="seconds"), appearance=model["settings"]["appearance"], place=model["place"],
                        scripts=("/home/help.js",), rail=kit.rail(model["apps"], "help", None if model.get("root") is None else model["root"]))


# Privacy. Its two facts, where the logs are and what removing Hydra-OS does, are the install's; until both are in,
# no Privacy page is written.
PRIVACY_FACTS = {"log": "~/Hydra-OS/hydra/logs",
                 "remove": "It asks first, then moves your Hydra-OS folder to the Trash whole, so you can take it back. Your Claude chats stay in Claude."}
ANTHROPIC_PRIVACY = "https://www.anthropic.com/legal/privacy"
PRIVACY_PAGES = (
    ("Wellbeing", "the Apple Health export you drop in, read on your Mac. It never gives a diagnosis, medical advice or a diet plan."),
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
    ("Content", "the YouTube Studio export you drop in, read on your Mac."),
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
            '<section class="t sec" data-block="privacy" aria-label="Privacy">%s</section>\n<div class="t foot ai">%s</div>\n</main>\n%s') % (
        sec("What stays on your Mac", para("Your goals, notes, answers and every page's records stay in Hydra-OS, in your home folder "
                                            "(~/Hydra-OS). We never receive them."))
        + sec("What Claude reads", '<p class="ha">%s <a href="%s" data-open rel="noopener noreferrer">%s</a></p>' % (
            esc("When Claude helps you, in your chat or in the morning review, it reads what each page uses, under your own Claude account, "
                "as in any Claude chat. Anthropic's privacy policy covers that:"), esc(ANTHROPIC_PRIVACY), esc(ANTHROPIC_PRIVACY))
            + para("The morning review uses some of your Claude plan each morning, and more as you add pages."))
        + sec("Page by page", '<ul class="hl">%s</ul>' % "".join("<li><b>%s:</b> %s%s</li>" % (esc(p[0]), esc(p[1]), '<ul class="hl">%s</ul>' % "".join(
            "<li>%s</li>" % esc(t) for t in p[2]) if len(p) > 2 else "") for p in PRIVACY_PAGES))
        + sec("What leaves your Mac", '<ul class="hl">%s</ul>' % "".join("<li>%s</li>" % esc(t) for t in PRIVACY_LEAVES))
        + sec("Your log", para("Hydra-OS keeps a log of what ran, in %s, with keys, passwords and email addresses taken out. It stays on "
                               "your Mac. \"Copy a report\" on the Help page shares only how Hydra-OS is running, never your records, and shows "
                               "you all of it before you copy it." % log))
        + sec("Removing Hydra-OS", para("Choose Remove Hydra-OS\u2026 at the foot of Help. %s" % remove)),
        "".join("<p>%s</p>" % esc(t) for t in kit.SHOP_AI), kit.footer(model["now"]))
    return kit.document("privacy", "Privacy", body, accent=205, built_at=model["now"].isoformat(timespec="seconds"), run="by-hand",
                        as_of=model["now"].isoformat(timespec="seconds"), appearance=model["settings"]["appearance"], place=model["place"],
                        rail=kit.rail(model["apps"], "privacy", model.get("root")))


def home_page(model):
    built = model["now"].isoformat(timespec="seconds")
    body = "%s\n<main>\n%s%s%s%s\n%s\n</main>\n%s\n%s%s%s%s" % (head(model), updates(model), next_step(model), handoff(model), web(model), asks(model),
                                                        kit.footer(model["now"]), kit.tips_html("home", tips(model)), welcome(model), tour(model),
                                                        '<template id="nsi-chat">%s</template>' % kit.icon("message"))  # the arrival chip's mark, for home.js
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
    for app_id in apps:
        record = kit.record_of(root, app_id, apps)
        paths += [os.path.join(record, "home.json"), os.path.join(record, "say.json")]
        box = inbox(root, apps[app_id], apps)  # a file dropped on its page changes the folder, so Home says it's being read
        if box:
            paths.append(box)
    day = offer(root, apps, "day/1")
    if day:
        paths.append(day)
    paths += [os.path.join(HERE, n) for n in ("page.py", "lines.json") + OWN] + [CHANGELOG]
    paths += [os.path.join(kit.KIT, n) for n in ("kit.py", "icons.json")] + [kit.CATALOG] + [os.path.join(root, "hydra", "shop", n) for n in ("catalog.json", "bought.json")]
    paths.append(os.path.join(root, "hydra", "think", "ran.json"))  # the morning review's run, for its tip and the suggestion tile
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
    h.update(("first run: %s %s %s %s %s %s\n" % (first["examples"], first["welcome"], first["handoff"], "handoff" in first["stages"],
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
                                         if a not in model["apps"] or kit.needs_setup(column_of(model["apps"][a]))})
    shop = kit.document("shop", "Shop", "%s\n<main class=\"pg\">\n%s\n</main>\n%s" % (head, cards, kit.footer(model["now"])), accent=205,
                        built_at=built, run="by-hand", as_of=built, appearance=model["settings"]["appearance"], place=model["place"],
                        scripts=("/home/shop.js",), rail=kit.rail(model["apps"], "shop", root))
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
    for name, data in pictures.items():
        fd, tmp = tempfile.mkstemp(dir=folder, prefix=".kit-")
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.chmod(tmp, 0o600)
        os.replace(tmp, os.path.join(folder, name))
    kit.write_whole(os.path.join(folder, "stamp"), mark + "\n")
    return built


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
