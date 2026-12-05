"""The buying path: a page on sale, added by its key, from the catalog Hydra-OS's own key signed.

A page on sale arrives by its key. The key's first word is the page's id ("finance-..."), and the whole key opens the
page's sealed pack. Home's server, or `hydra add --key-file`, then works with no Claude turn: it fetches the pack the catalog
names, checks its sha256, opens it with the Mac's own /usr/bin/openssl, installs it into the store as setup does, adds
it to Claude Code from the store, and rebuilds the registry. All of that happens whole or not at all: a step that fails
puts back what came before it and says why in one plain line.

  catalog(root)                the catalog in force: the shop's signed one, checked again, or the bundled cards alone
  read_catalog(config, now)    the daily read: the catalog the settings name and its signature, kept once it checks out
  signed(data, sig)            whether a shop key, its own or its backup, signed those bytes, by /usr/bin/openssl
  add(config, key, pack=None)  a page by its key, from the catalog's pack, or from a pack file (tests, offline)
  update(config, page=None)    each bought page the catalog has newer, with its kept key, one version kept back
  remove(config, page)         a bought page out of Claude Code and the store; its records stay
  state(root)                  each catalog page and where it stands, for Home's Shop page and `hydra shop`
  slot(goals, pages)           what Home's dashed slot says: the first page on sale that can show or count a goal
  bought_entries(root)         the store's marketplace entries for bought pages, for setup's store step to keep

The shop's catalog is signed: <catalog>.sig beside it holds the base64 of an ECDSA P-256 signature over its exact
bytes, made with a key kept off GitHub, whose public half ships here (scripts/shop_key.json), and once there's one, a
backup key's public half beside it, whose private half is kept offline, so losing one key never strands a home: a
signature by either is taken. Nothing is listed, opened or installed unless /usr/bin/openssl checks that signature, so
a catalog or a pack changed by anyone without a key, a stolen GitHub login among them, reaches no one. Every pack is
trusted only through the signed catalog's sha256, a pack file given by hand too.

Python 3.9, standard library only, and /usr/bin/openssl."""
import base64
import binascii
import datetime
import hashlib
import http.client
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import urllib.error
import urllib.parse
import urllib.request

from . import catalog as home_catalog
from . import claude as cl
from . import config as cfg
from . import files, registry

OPENSSL = "/usr/bin/openssl"
CIPHER = ["-aes-256-cbc", "-pbkdf2", "-md", "sha256"]
KEY = re.compile(r"([a-z][a-z0-9]{0,23})-([A-Za-z0-9-]{8,128})")
ID = re.compile(r"[a-z][a-z0-9-]{0,23}")
VERSION = re.compile(r"\d{1,4}(\.\d{1,4}){0,3}")
SHA256 = re.compile(r"[0-9a-f]{64}")
PACK_MOST = 64 * 1024 * 1024
CATALOG_MOST = 256 * 1024
SIG_MOST = 4 * 1024  # a catalog's .sig: one line of base64
SIGNATURE_MOST = 512  # bytes of the signature itself
KEY_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "shop_key.json")
CATALOG_EVERY = datetime.timedelta(hours=20)
FETCH_WAIT = 30  # seconds
KEEP = 2  # versions of a bought page kept in the store: the one in use and the one before
PRICE_MOST = 40


class Refused(Exception):
    """One plain line on why nothing changed; with `repair`, a page draws Repair beside it, which hands Claude the
    request, and Claude offers it."""

    def __init__(self, said="", repair=False):
        super().__init__(said)
        self.repair = repair


WRONG_KEY = "That key doesn't open it. Check the key on your receipt."
# what an add says when the shop fails. "Check the Mac is online" only for a real network failure: an address that
# answers means the Mac is online, whether it has no list there yet (as while the shop's repo is private), no pack, or
# a fault of its own (5xx, 429, 403 or any other)
KEY_NOT_YET = ("The Shop isn't open right now, so this key can't add its page yet. Keep it: it will work once the Shop "
               "opens.")
NOT_ANSWERING = "Hydra-OS's shop isn't answering right now, so nothing changed. Try again later."
CANT_ADD = "%s can't be added right now, so nothing changed. Try again later."  # its pack isn't there
# a bought page's update, which may come after others went through, so it never says nothing changed
UPDATE_NOT_READY = "%s's update isn't ready to download yet. Try again later."
UPDATE_AT_FAULT = "Hydra-OS's shop isn't answering right now, so %s wasn't updated. Try again later."
OFFLINE = "Hydra-OS couldn't reach the shop. Check the Mac is online, then try again."
AGAIN = "Add %s again from the Shop to get its updates."
NEEDS_CORE = "%s %s needs Hydra-OS %s first."  # a page's newer version, left for the core's update to come first


class WrongKey(Refused):
    """A key that doesn't open the pack: on an update, the kept key, as one from a test meets a pack sealed with the
    page's real key, so the page stays at its version and AGAIN says what to do."""

    def __init__(self):
        super().__init__(WRONG_KEY)


class Unfetched(Refused):
    """A page's pack that couldn't be had: none listed or none there, the shop at fault, or no answer. On an update of
    every bought page, that page says its line and stays as it was, and the others go on."""


def folder(root):
    return os.path.join(root, "hydra", "shop")


def _p(root, name):
    return os.path.join(folder(root), name)


def _now():
    return datetime.datetime.now().astimezone()


def _iso(now):
    return now.replace(microsecond=0).isoformat()


def vt(version):
    """A version as a tuple of numbers, for comparing; () for one that isn't a version."""
    return tuple(int(x) for x in version.split(".")) if isinstance(version, str) and VERSION.fullmatch(version) else ()


# ---- the catalog -------------------------------------------------------------------------------------------------

def _page(p, base=""):
    """One catalog page in its shape, or None. A pack named by a relative path is taken from the catalog's own
    folder, so a local test catalog works where it lies."""
    if not isinstance(p, dict) or not isinstance(p.get("id"), str) or not ID.fullmatch(p["id"]):
        return None
    out = {k: p[k] for k in ("id", "title", "does", "reads", "needs", "for_goal", "icon", "accent") if isinstance(p.get(k), str)}
    if "title" not in out:
        return None
    out["fits"] = p["fits"] if isinstance(p.get("fits"), dict) else {}
    out["version"] = p["version"] if VERSION.fullmatch(str(p.get("version") or "")) else ""
    out["sha256"] = p["sha256"] if SHA256.fullmatch(str(p.get("sha256") or "")) else ""
    out["min_hydra"] = p["min_hydra"] if VERSION.fullmatch(str(p.get("min_hydra") or "")) else ""
    checkout = p.get("checkout") if isinstance(p.get("checkout"), str) else ""
    out["checkout"] = checkout if checkout.startswith("https://") else ""
    out["pack"] = _named(p.get("pack"), base)
    out["price"] = price(p.get("price"))
    out["shows"] = shows(p.get("shows"))
    out["highlights"] = highlights(p.get("highlights"))
    out["goal_topics"] = goal_topics(p.get("goal_topics"), out["title"])
    return out


SHOWS_MOST, SHOW_MOST = 8, 80  # a card's "shows": its page's section titles, for its Shop page


HIGHLIGHTS_MOST = 3  # a card's "highlights", for its Shop page
TITLE_WORDS, LINE_WORDS, TITLE_MOST, LINE_MOST = 4, 12, 40, 120
TILE = re.compile(r"[a-z][a-z0-9-]{0,31}")


def _plain(text):
    return " ".join(text.split()) if isinstance(text, str) else ""


def _clean(text):
    return "://" not in text and "www." not in text.lower() and not any(ord(c) < 32 or c in "<>" for c in text)


def highlights(value):
    """A card's "highlights": at most 3, each {"title", "line", "tile"}, a title of at most 4 words (40 characters), a
    line of at most 12 (120 characters), and the short id of the tile or section it's about, as "sleep", which Home
    draws as its picture. An item with a field missing, an address, a control character or < > is dropped; [] for
    anything else."""
    if not isinstance(value, list):
        return []
    out = []
    for item in value:
        if not isinstance(item, dict):
            continue
        title, line, tile = _plain(item.get("title")), _plain(item.get("line")), item.get("tile")
        if not title or not line or not isinstance(tile, str) or not TILE.fullmatch(tile):
            continue
        if len(title.split()) > TITLE_WORDS or len(title) > TITLE_MOST or len(line.split()) > LINE_WORDS or \
                len(line) > LINE_MOST or not _clean(title) or not _clean(line):
            continue
        out.append({"title": title, "line": line, "tile": tile})
        if len(out) == HIGHLIGHTS_MOST:
            break
    return out


def shows(value):
    """A card's "shows": the titles of what its page shows, at most 8 plain lines of at most 80 characters each, a
    line with an address or a control character dropped; [] for anything else."""
    if not isinstance(value, list):
        return []
    out = []
    for line in value[:SHOWS_MOST]:
        text = " ".join(line.split()) if isinstance(line, str) else ""
        if text and len(text) <= SHOW_MOST and "://" not in text and "www." not in text.lower() and \
                not any(ord(c) < 32 or c in "<>" for c in text):
            out.append(text)
    return out


TOPICS_MOST, TOPIC_WORDS_MOST, TOPIC_LINE_MOST = 4, 24, 120  # a card's "goal_topics", for Home's dashed slot
TOPIC_WORD = re.compile(r"[a-z0-9]{1,24}|[$€£¥]")  # or one currency sign: $, euro, pound or yen
NO_PAGE = "More pages, when you want them."  # Home's slot when no page on sale can show or count a goal


def _names_title(line, title):
    """Whether a line starts with a page's title as a whole word: "Wellbeing can show …" or "Wellbeing's …" for
    Wellbeing, never "Wellbeingness"."""
    return bool(title) and line.startswith(title) and (len(line) == len(title) or not line[len(title)].isalnum())


def goal_topics(value, title):
    """A card's "goal_topics": the kinds of goal its page can show or count, for Home's dashed slot. At most 4, each
    {"words", "line"}: 1 to 24 words, each lowercase letters and digits (24 at most) or one currency sign, and the line
    the slot says for a goal one fits, as it's written: one plain line of at most 120 characters that starts with the
    page's title, with no address, control character, < > or { }. A word that isn't one, or one said twice, is dropped,
    and so is a topic with no word left or a line that breaks the rules; [] for anything else."""
    title = _plain(title)
    if not isinstance(value, list) or not title:
        return []
    out = []
    for item in value:
        if not isinstance(item, dict):
            continue
        given = item.get("words") if isinstance(item.get("words"), list) else []
        words = []
        for word in given:
            if isinstance(word, str) and TOPIC_WORD.fullmatch(word) and word not in words:
                words.append(word)
        line = _plain(item.get("line"))
        if not words or len(line) > TOPIC_LINE_MOST or not _clean(line) or any(c in line for c in "{}@") or \
                not _names_title(line, title):
            continue
        out.append({"words": words[:TOPIC_WORDS_MOST], "line": line})
        if len(out) == TOPICS_MOST:
            break
    return out


def goal_words(goal):
    """A goal's words, for matching a card's goal topics: its text, lowercased and split at anything that isn't a letter
    or a digit ("10K" is "10k", "half-marathon" is "half" and "marathon"), and its unit, lowercased and whole ("$",
    "km", "runs")."""
    goal = goal if isinstance(goal, dict) else {}
    text, unit = goal.get("text"), goal.get("unit")
    words = set(re.findall(r"[^\W_]+", text.lower())) if isinstance(text, str) else set()
    if isinstance(unit, str) and unit.strip():
        words.add(unit.strip().lower())
    return words


def topic_line(goal, page):
    """The line of a page's first goal topic that fits a goal, one of its words being one of the goal's words, whole;
    None when none fits."""
    words = goal_words(goal)
    for topic in goal_topics(page.get("goal_topics"), page.get("title")) if isinstance(page, dict) else []:
        if words.intersection(topic["words"]):
            return topic["line"]
    return None


def slot(goals, pages, installed=()):
    """What Home's dashed slot says: the goals in the band's order, and for each the catalog's pages on sale (a pack and
    a sha256) and not installed, in the catalog's order; the first page with a goal topic that fits names itself, as
    (its id, the line of its first topic that fits), and the slot adds "See it in the Shop". A page that fits but is
    installed is passed over for the next. None when no page fits, and the slot says NO_PAGE."""
    for goal in goals if isinstance(goals, list) else []:
        for page in pages if isinstance(pages, list) else []:
            if not isinstance(page, dict) or page.get("id") in installed or not all(
                    isinstance(page.get(k), str) and page[k].strip() for k in ("pack", "sha256")):
                continue
            line = topic_line(goal, page)
            if line:
                return page["id"], line
    return None


def price(value):
    """The card's price as the catalog gives it: one plain line of at most 40 characters, as "$29, paid once"; "" until
    it's set, and for anything else, so Home's card hides it."""
    text = " ".join(value.split()) if isinstance(value, str) else ""
    return text if len(text) <= PRICE_MOST and "://" not in text and "www." not in text.lower() else ""


NOTES_MOST, NOTE_MOST = 5, 120  # the core's notes, its What's new in short


def _named(value, base=""):
    """A pack's or the core zip's address: an https one as it is; a file name alone from the folder the catalog came
    from, https or, for a local test catalog, a path; else ""."""
    value = value if isinstance(value, str) else ""
    if not value or value.startswith("https://"):
        return value
    if base.startswith("https://"):
        return base + value if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", value) and ".." not in value else ""
    value = os.path.normpath(os.path.join(base, value)) if base and not os.path.isabs(value) else value
    return value if base and os.path.isabs(value) else ""


def _folder_of(address):
    """The folder an address names its files from: an https one up to its last /, a local one's folder."""
    if address.startswith("https://"):
        return address[:address.rfind("/") + 1]
    return os.path.dirname(address) if address else ""


def core(value, base=""):
    """The signed catalog's latest core, or None: {"version", "zip", "sha256",
    "notes"}, its zip an https address and its notes at most five plain lines of at most 120 characters, as Home's
    "Hydra-OS <version> is ready." shows it and hydra update fetches it. A local test catalog's zip is named from
    its own folder, as its packs are; no other catalog's zip may be local."""
    if not isinstance(value, dict) or not VERSION.fullmatch(str(value.get("version") or "")):
        return None
    zip_url = _named(value.get("zip"), base)
    digest = value.get("sha256") if isinstance(value.get("sha256"), str) else ""
    notes = [" ".join(n.split()) for n in value.get("notes") or [] if isinstance(n, str)][:NOTES_MOST]
    return {"version": value["version"], "zip": zip_url,
            "sha256": digest if SHA256.fullmatch(digest) else "",
            "notes": [n for n in notes if n and len(n) <= NOTE_MOST and "://" not in n]}


EMAIL = re.compile(r"[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63}){0,8}\.[A-Za-z]{2,24}")


def support(block):
    """The catalog's support block, {"email", "refund_days"}: where questions and refunds go, and how long a refund is
    given for. None for anything else."""
    if not isinstance(block, dict):
        return None
    email, days = block.get("email"), block.get("refund_days")
    if not isinstance(email, str) or len(email) > 254 or not EMAIL.fullmatch(email) or isinstance(days, bool) or \
            not isinstance(days, int) or not 1 <= days <= 365:
        return None
    return {"email": email, "refund_days": days}


def _doc(doc, base=""):
    if not isinstance(doc, dict) or doc.get("contract") != "catalog/v1" or not isinstance(doc.get("pages"), list):
        return None
    pages = [x for x in (_page(p, base) for p in doc["pages"]) if x]
    out = {"contract": "catalog/v1", "pages": pages, "foot": doc.get("foot") if isinstance(doc.get("foot"), str) else ""}
    latest = core(doc.get("core"), base)
    if latest:
        out["core"] = latest
    helps = support(doc.get("support"))
    if helps:
        out["support"] = helps
    return out


def _pem(public_key):
    """A public key's PEM text from its base64 DER, or None for one that isn't plain base64."""
    if not isinstance(public_key, str) or not public_key or len(public_key) > 1024:
        return None
    try:
        der = base64.b64decode(public_key, validate=True)
    except (ValueError, binascii.Error):
        return None
    lines = [public_key[i:i + 64] for i in range(0, len(public_key), 64)]
    return der, ("-----BEGIN PUBLIC KEY-----\n%s\n-----END PUBLIC KEY-----\n" % "\n".join(lines)).encode("ascii")


def shop_keys(env=None):
    """The shop's public keys as PEM bytes, [] when none can be trusted, so nothing checks out: scripts/shop_key.json
    (shop-key/v1), shipped with the main plugin, its key's base64 DER and the sha256 it must have, then its "backup"'s,
    when there's one, the same way. The shop's own key that isn't what its sha256 says breaks the file, so none is
    trusted; a backup that isn't, or that's the first again, is left out, so a bad entry never strands a home while the
    first key still checks. HYDRA_TEST_SHOP_KEY names a made-up one for a test, an absolute path to a .pem, or to a
    shop-key/v1 .json."""
    env = os.environ if env is None else env
    path = env.get("HYDRA_TEST_SHOP_KEY") or KEY_PATH
    if not os.path.isabs(path) or not os.path.isfile(path) or os.path.getsize(path) > 8192:
        return []
    if path.endswith(".pem"):
        with open(path, "rb") as f:
            return [f.read()]
    doc = files.read_json(path, None)
    if not isinstance(doc, dict) or doc.get("contract") != "shop-key/v1":
        return []
    keys = []
    for entry in (doc, doc.get("backup")):
        got = _pem(entry.get("public_key")) if isinstance(entry, dict) else None
        if not got or hashlib.sha256(got[0]).hexdigest() != entry.get("fingerprint"):
            break
        if got[1] not in keys:
            keys.append(got[1])
    return keys


def shop_key(env=None):
    """The shop's own public key as PEM bytes, the first of shop_keys, or None."""
    keys = shop_keys(env)
    return keys[0] if keys else None


def signed(data, sig, env=None):
    """Whether sig, the base64 of a DER ECDSA signature, signs data's exact bytes by one of the shop's keys, its own or
    its backup, as the Mac's own /usr/bin/openssl checks it, and nothing else does. Never raises."""
    pems = shop_keys(env)
    if not pems or not isinstance(data, bytes) or not os.access(OPENSSL, os.X_OK):
        return False
    try:
        raw = base64.b64decode(b"".join((sig.encode("ascii") if isinstance(sig, str) else sig or b"").split()),
                               validate=True)
    except (ValueError, TypeError, binascii.Error):
        return False
    if not raw or len(raw) > SIGNATURE_MOST:
        return False
    try:
        with tempfile.TemporaryDirectory(prefix="hydra-signed-") as work:
            body, mark, key = (os.path.join(work, n) for n in ("catalog", "catalog.sig", "key.pem"))
            for path, value in ((body, data), (mark, raw)):
                with open(path, "wb") as f:
                    f.write(value)
            for pem in pems:
                with open(key, "wb") as f:
                    f.write(pem)
                r = subprocess.run([OPENSSL, "dgst", "-sha256", "-verify", key, "-signature", mark, body],
                                   env={"PATH": "/usr/bin:/bin", "HOME": os.path.expanduser("~")},
                                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                   timeout=30)
                if r.returncode == 0 and r.stdout.strip() == b"Verified OK":
                    return True
    except (OSError, subprocess.SubprocessError):
        return False
    return False


def _bytes(path, most):
    try:
        with open(path, "rb") as f:
            data = f.read(most + 1)
    except OSError:
        return None
    return data if len(data) <= most else None


def _signed(root, env=None):
    """The catalog the shop's key signed, read again from the exact bytes the daily read kept and checked again, or
    None. A local catalog's packs are named from its own folder, as the daily read found them."""
    data, sig = _bytes(_p(root, "catalog.signed.json"), CATALOG_MOST), _bytes(_p(root, "catalog.signed.sig"), SIG_MOST)
    if data is None or sig is None or not signed(data, sig, env):
        return None
    meta = files.read_json(_p(root, "catalog.json"), {})
    source = meta.get("source") if isinstance(meta, dict) and isinstance(meta.get("source"), str) else ""
    try:
        return _doc(json.loads(data.decode("utf-8")), _folder_of(source))
    except ValueError:
        return None


def catalog(root, env=None):
    """The catalog in force: the shop's signed catalog as the daily read kept it, checked again each time, or else the
    main plugin's bundled home/catalog.json for its cards alone: with no pack and no sha256, since a pack is
    trusted only through a catalog the shop's key signed."""
    got = _signed(root, env)
    if got:
        return got
    path = home_catalog.path(root)
    doc = _doc(files.read_json(path, None) if path else None, os.path.dirname(path) if path else "") or \
        {"contract": "catalog/v1", "pages": [], "foot": ""}
    for p in doc["pages"]:
        p.update(pack="", sha256="")
    doc.pop("core", None)  # a core, like a pack, is trusted only through a catalog the shop's key signed
    doc.pop("support", None)  # and so is where questions and refunds go
    return doc


def sources(config, env=None):
    """The catalog's addresses in order: the first, then its mirror, each https or,
    in test mode, an absolute local path; HYDRA_TEST_SHOP_CATALOG and HYDRA_TEST_SHOP_MIRROR name a test's."""
    env = os.environ if env is None else env
    shop_cfg = config.get("shop") if isinstance(config.get("shop"), dict) else {}
    out = []
    for given in (env.get("HYDRA_TEST_SHOP_CATALOG") or shop_cfg.get("catalog"),
                  env.get("HYDRA_TEST_SHOP_MIRROR") or ("" if env.get("HYDRA_TEST_SHOP_CATALOG") else shop_cfg.get("mirror"))):
        if isinstance(given, str) and (given.startswith("https://") or os.path.isabs(given)) and given not in out:
            out.append(given)
    return out


def source(config, env=None):
    """The catalog the settings name: config.json's shop.catalog, an https address or, in test mode, an absolute local
    path; HYDRA_TEST_SHOP_CATALOG names one for a test. "" when none is named."""
    env = os.environ if env is None else env
    given = env.get("HYDRA_TEST_SHOP_CATALOG") or ((config.get("shop") or {}).get("catalog") if isinstance(config.get("shop"), dict) else "")
    return given if isinstance(given, str) and (given.startswith("https://") or os.path.isabs(given)) else ""


def _fetch(address, most, dest=None):
    """The bytes at an https address or a local path, at most `most`, sending nothing but the request; or to `dest`."""
    if address.startswith("https://"):
        req = urllib.request.Request(address, headers={"User-Agent": "Hydra-OS"})
        with urllib.request.urlopen(req, timeout=FETCH_WAIT) as r:
            data = r.read(most + 1)
    else:
        with open(address, "rb") as f:
            data = f.read(most + 1)
    if len(data) > most:
        raise Refused("That file is larger than a page ever is, so it wasn't taken.")
    if dest:
        files.write_bytes(dest, data)  # 0600, whole or not at all, as every file Hydra-OS writes
    return data


def read_catalog(config, now=None, force=False, env=None):
    """The daily read: the catalog the settings name and its signature, <catalog>.sig, at
    most once in 20 hours. Once the shop's key is found to have signed it, its exact bytes and signature are kept
    (catalog.signed.json, catalog.signed.sig) for every later check, and its pages, with when it was read, go to
    <root>/hydra/shop/catalog.json, which Home's Shop page draws. Returns "read", "kept" (not due yet), "none" (no
    catalog is named), "offline" (no address could be reached), "missing" (the first address answered that there's no
    list there, as a 404 says, or a list kept as a file isn't there), "unanswered" (an address answered with a fault of
    its own, 5xx, 429, 403 or any other, or a mirror answered while the first couldn't be reached: the Mac is online) or
    "refused" (its signature didn't check out); with any of the last four, the last copy stands. Only the first address
    says a list is missing, as its mirror may be off while the first serves the list; a list that doesn't check out, at
    either address, is refused. Never raises."""
    root = config["root"]
    now = now or _now()
    addresses = sources(config, env)
    if not addresses:
        return "none"
    last = files.read_json(_p(root, "catalog.json"), {})
    try:
        at = datetime.datetime.fromisoformat(str((last or {}).get("read_at")))
    except ValueError:
        at = None
    if not force and at and at.tzinfo and now - at < CATALOG_EVERY and last.get("source") in addresses:
        return "kept"
    result = "offline"
    first = source(config, env)  # only the catalog the settings name says a list is missing, never its mirror
    for address in addresses:  # the first, then its mirror; the shop's key checked either way
        got = _read_one(address, env)
        if isinstance(got, tuple):
            data, sig, doc = got
            break
        if got == "refused" or (got == "missing" and address == first):  # a mirror's 404 never hides the first's fault
            result = got
        elif got in ("missing", "unanswered") and result == "offline":  # an address answered: the Mac is online
            result = "unanswered"
    else:
        return _tried(root, now, result)
    files.folder(folder(root))
    for name, value in (("catalog.signed.json", data), ("catalog.signed.sig", sig)):
        fd, tmp = tempfile.mkstemp(prefix="." + name + ".", dir=folder(root))
        with os.fdopen(fd, "wb") as f:
            f.write(value)
        os.chmod(tmp, 0o600)
        os.replace(tmp, _p(root, name))
    doc.update({"read_at": _iso(now), "source": address})
    files.write_json(_p(root, "catalog.json"), doc)
    return _tried(root, now, "read", address)


def _read_one(address, env=None):
    """(bytes, signature, catalog) from one address, or "offline", "missing", "unanswered" or "refused"."""
    try:
        data = _fetch(address, CATALOG_MOST)
    except urllib.error.HTTPError as e:  # the address answered: no list there (404, 410), or a fault of its own
        e.close()
        return "missing" if e.code in (404, 410) else "unanswered"
    except FileNotFoundError:  # a list kept as a file that isn't there, as a 404 is for one on the web
        return "missing"
    except Refused:  # an answer larger than a list ever is: not the list
        return "refused"
    except (OSError, ValueError, http.client.HTTPException):  # no answer, or one cut off on the way
        return "offline"
    try:
        sig = _fetch(address + ".sig", SIG_MOST)
    except urllib.error.HTTPError as e:
        e.close()
        if e.code not in (404, 410):  # a fault of the shop's own, never a list that doesn't check out
            return "unanswered"
        sig = b""  # the shop serves none: refused below
    except FileNotFoundError:
        sig = b""
    except (OSError, http.client.HTTPException):  # no answer, or one cut off on the way
        return "offline"
    except (ValueError, Refused):
        sig = b""
    if not signed(data, sig, env):
        return "refused"
    try:
        doc = _doc(json.loads(data.decode("utf-8")), _folder_of(address))
    except ValueError:
        doc = None
    return (data, sig, doc) if doc else "refused"


def _tried(root, now, result, address=""):
    """The daily read's last try, <root>/hydra/shop/read.json ({"at", "result"}: read, offline, missing, unanswered or
    refused),
    for hydra report and the doctor, so a catalog that didn't check out is seen, not only skipped. Returns the
    result."""
    try:
        files.write_json(_p(root, "read.json"), dict({"at": _iso(now), "result": result},
                                                      **({"source": address} if address else {})))
    except OSError:
        pass
    return result


# ---- what's bought ------------------------------------------------------------------------------------------------

def bought(root):
    doc = files.read_json(_p(root, "bought.json"), {})
    pages = doc.get("pages") if isinstance(doc, dict) else None
    return {k: v for k, v in (pages or {}).items() if ID.fullmatch(str(k)) and isinstance(v, dict)
            and VERSION.fullmatch(str(v.get("version") or ""))} if isinstance(pages, dict) else {}


def _write_bought(root, pages):
    files.refuse_newer(_p(root, "bought.json"), "bought/v1")
    files.write_json(_p(root, "bought.json"), {"contract": "bought/v1", "pages": pages})


def _keys(root):
    doc = files.read_json(_p(root, "keys.json"), {})
    return {k: v for k, v in doc.items() if isinstance(v, str)} if isinstance(doc, dict) else {}


def _write_keys(root, keys):
    files.write_json(_p(root, "keys.json"), keys)  # 0600, as every file Hydra-OS writes


def bought_entries(root):
    """The store's marketplace entries for bought pages whose folder is in the store, for setup's store step to keep
   : a core update never drops a bought page."""
    store = os.path.join(root, "hydra", "store")
    out = []
    for page, b in sorted(bought(root).items()):
        rel = "%s/%s" % (page, b["version"])
        if os.path.isfile(os.path.join(store, rel, ".claude-plugin", "plugin.json")):
            out.append({"name": page, "source": "./" + rel, "version": b["version"]})
    return out


def hydra_version(root):
    main = registry.app(root, registry.MAIN) or {}
    return str(main.get("version") or "")


# ---- opening a pack ----------------------------------------------------------------------------------------------

def parse_key(key):
    key = " ".join(str(key or "").split())
    m = KEY.fullmatch(key)
    if not m:
        raise Refused("That isn't a key Hydra-OS knows. A key starts with its page's name, as finance-...")
    return m.group(1), key


def _unseal(pack, key, out):
    """Open a sealed pack with the Mac's own openssl, the key passed in its environment, never on a command line."""
    if not os.access(OPENSSL, os.X_OK):
        raise Refused("This Mac's own openssl isn't there, so the page couldn't be opened.")
    r = subprocess.run([OPENSSL, "enc", "-d"] + CIPHER + ["-in", pack, "-out", out, "-pass", "env:HYDRA_SHOP_KEY"],
                       env={"PATH": "/usr/bin:/bin", "HOME": os.path.expanduser("~"), "HYDRA_SHOP_KEY": key},
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
    if r.returncode != 0:
        raise WrongKey()


def _extract(tar, dest):
    """A page's files out of its tar: plain files and folders only, nothing outside `dest`, folders 0700 and files 0600
    (0700 for one that was executable), as setup's store copy has them."""
    with tarfile.open(tar, "r:gz") as t:
        for m in t.getmembers():
            name = os.path.normpath(m.name)
            if name.startswith(("/", "..")) or os.path.isabs(name) or ".." in name.split(os.sep) or not (m.isfile() or m.isdir()):
                raise Refused("That pack holds something a page never does, so it wasn't taken.")
            target = os.path.join(dest, name)
            if m.isdir():
                files.folder(target)
                continue
            files.folder(os.path.dirname(target))
            src = t.extractfile(m)
            with open(target, "wb") as f:
                shutil.copyfileobj(src, f)
            os.chmod(target, 0o700 if m.mode & 0o100 else 0o600)


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _plugin(folder_):
    doc = files.read_json(os.path.join(folder_, ".claude-plugin", "plugin.json"), {})
    return doc if isinstance(doc, dict) else {}


# ---- installing ------------------------------------------------------------------------------------------------------

def _marketplace(root):
    return os.path.join(root, "hydra", "store", ".claude-plugin", "marketplace.json")


def _claude(config, args, env=None, timeout=300):
    return cl.run(cl.chat_claude(config, env), args, config.get("claude_config", ""), env, timeout=timeout,
                  cwd=config["root"])


def _install(config, page, version, staged, key, env=None, prune=True):
    """Put a staged page into the store and Claude Code, whole or not at all, then rebuild the registry. An update
    prunes its older versions only once it has gone through whole (prune=False, then prune_versions)."""
    root = config["root"]
    store = os.path.join(root, "hydra", "store")
    target = os.path.join(store, page, version)
    market_path = _marketplace(root)
    market_before = files.read_json(market_path, None)
    if not isinstance(market_before, dict) or not isinstance(market_before.get("plugins"), list):
        raise Refused("Hydra-OS's store isn't set up here, so nothing changed.", repair=True)
    pages_before = bought(root)
    keys_before = _keys(root)
    had = pages_before.get(page)
    page_folder_was = os.path.isdir(os.path.join(store, page))
    aside = target + ".before"
    # what a killed install leaves to be put back at the next start (recover)
    files.write_json(_p(root, JOURNAL), {"contract": "installing/v1", "page": page, "version": version,
                                         "folder_was": page_folder_was, "market": market_before, "bought": pages_before,
                                         "keys": keys_before, "pid": os.getpid(), "at": _iso(_now())})
    if os.path.exists(target):
        shutil.rmtree(aside, ignore_errors=True)
        os.replace(target, aside)
    files.folder(os.path.dirname(target))
    os.replace(staged, target)

    def back():
        shutil.rmtree(target, ignore_errors=True)
        if os.path.exists(aside):
            os.replace(aside, target)
        if not page_folder_was:  # a page that was never here leaves no folder behind
            shutil.rmtree(os.path.join(store, page), ignore_errors=True)
        files.write_json(market_path, market_before)
        _write_bought(root, pages_before)
        _write_keys(root, keys_before)

    moved = False  # Claude Code took the new version, so a put-back moves it back too

    def put_back():
        back()
        _claude(config, ["plugin", "marketplace", "update", cfg.STORE], env, timeout=120)  # back to what the store says
        if moved:  # to the store's own version again, or out of Claude Code for a page it didn't have
            _claude(config, ["plugin", "update" if had else "uninstall", "%s@%s" % (page, cfg.STORE), "--scope", "local"],
                    env)
        registry.build(config, env=env)
        _unjournal(root)

    try:
        doc = dict(market_before)
        doc["plugins"] = [e for e in market_before["plugins"] if not (isinstance(e, dict) and e.get("name") == page)]
        doc["plugins"].append({"name": page, "source": "./%s/%s" % (page, version), "version": version})
        files.write_json(market_path, doc)
        pages_now = dict(pages_before)
        pages_now[page] = {"version": version, "previous": had["version"] if had and had["version"] != version else
                           (had or {}).get("previous", ""), "at": _iso(_now())}
        _write_bought(root, pages_now)
        if key:
            keys = dict(keys_before)
            keys[page] = key
            _write_keys(root, keys)
        _claude(config, ["plugin", "marketplace", "update", cfg.STORE], env, timeout=120)  # read the store again
        verb = "update" if had else "install"
        code, _ = _claude(config, ["plugin", verb, "%s@%s" % (page, cfg.STORE), "--scope", "local"], env)
        if code != 0:
            raise Refused("Claude couldn't add it from Hydra-OS's store, so nothing changed. Try again in a moment.")
        moved = True
        reg = registry.build(config, env=env)
        entry = next((a for a in reg.get("apps", []) if a.get("id") == page), None)
        if not entry or entry.get("version") != version:  # a list that failed keeps the last pages: never taken as this
            raise Refused("It didn't show among your pages, so nothing changed. Try again in a moment.")
    except Refused:
        put_back()
        raise
    except Exception:
        put_back()
        raise Refused("Something stopped it part way, so nothing changed. Try again in a moment.")
    _unjournal(root)
    shutil.rmtree(aside, ignore_errors=True)
    if prune:
        prune_versions(root, page, version)
    files.folder(entry["record"])
    try:
        from . import pages as page_builds
        page_builds.app(config, page, force=True)
    except Exception:
        pass  # the page is built at its first look, as every page is
    _arrived(config, page, env)
    return entry


JOURNAL = "installing.json"  # in hydra/shop/: an install under way, kept until it ends either way
UPDATING = "updating.json"  # in hydra/shop/: a page's update under way, with its backup (hydralib/update.py)
QUIET = datetime.timedelta(minutes=10)  # an Adding mark or a staging folder older than this, with no one at it


def _unjournal(root, name=JOURNAL):
    try:
        os.unlink(_p(root, name))
    except OSError:
        pass


def _gone(doc):
    """Whether the process a journal names is gone, so nothing is at it."""
    pid = doc.get("pid")
    if not isinstance(pid, int) or pid <= 1:
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    except OSError:
        return False
    return False


def _claude_back(config, page, was, env=None):
    """Claude Code's copy of a page as it was: at the version the store's list now names, or not installed."""
    mine = "%s@%s" % (page, cfg.STORE)
    _claude(config, ["plugin", "marketplace", "update", cfg.STORE], env, timeout=120)
    if was:
        _claude(config, ["plugin", "update", mine, "--scope", "local"], env)
    else:
        _claude(config, ["plugin", "uninstall", mine, "--scope", "local"], env)


def recover(config, env=None, now=None, startup=False, claude=True):
    """What a killed add or update left, put back, at Home's server's start and each tick, so the Shop never sticks on
    "Adding…". Returns the pages put back. claude: False from the tick, which never starts Claude Code, so a journal
    waits for Home's server's next start or the next step in the chat, and only the marks and staging folders go.
    - A page's update (UPDATING, kept by hydralib/update.py with its backup): the backup restored, the version folder
      it made taken away, and Claude Code's copy at the version before.
    - Else an install (JOURNAL): the version folder as it was, the store's list, bought.json and keys.json as the
      journal kept them, and Claude Code's copy at the version before, or not installed.
    - An Adding mark with no one at it: at the server's start, since its add ran in the server; else once 10 minutes
      old. Staging folders (hydra/shop/.open-*, hydra/.update) 10 minutes old go too.
    Only a journal whose process is gone is touched."""
    root = config["root"]
    now = now or _now()
    out = []
    upd = files.read_json(_p(root, UPDATING), None) if claude else None
    if isinstance(upd, dict) and _gone(upd) and isinstance(upd.get("page"), str) and ID.fullmatch(upd["page"]):
        from . import backup
        if isinstance(upd.get("backup"), str) and os.path.isdir(upd["backup"]):
            backup.restore(root, upd["backup"])
        folder_ = os.path.join(root, "hydra", "store", upd["page"], str(upd.get("version") or ""))
        if upd.get("version") and not upd.get("there") and VERSION.fullmatch(str(upd["version"])):
            shutil.rmtree(folder_, ignore_errors=True)
        _claude_back(config, upd["page"], upd.get("was"), env)
        registry.build(config, env=env)
        _unjournal(root, UPDATING)
        _unjournal(root, JOURNAL)
        out.append(upd["page"])
    j = files.read_json(_p(root, JOURNAL), None) if claude else None
    if isinstance(j, dict) and _gone(j) and isinstance(j.get("page"), str) and ID.fullmatch(j["page"]) and \
            VERSION.fullmatch(str(j.get("version") or "")):
        store = os.path.join(root, "hydra", "store")
        target = os.path.join(store, j["page"], j["version"])
        if os.path.exists(target + ".before"):
            shutil.rmtree(target, ignore_errors=True)
            os.replace(target + ".before", target)
        elif not (isinstance(j.get("bought"), dict) and (j["bought"].get(j["page"]) or {}).get("version") == j["version"]):
            shutil.rmtree(target, ignore_errors=True)
        if not j.get("folder_was"):
            shutil.rmtree(os.path.join(store, j["page"]), ignore_errors=True)
        if isinstance(j.get("market"), dict):
            files.write_json(_marketplace(root), j["market"])
        if isinstance(j.get("bought"), dict):
            _write_bought(root, j["bought"])
        if isinstance(j.get("keys"), dict):
            _write_keys(root, j["keys"])
        _claude_back(config, j["page"], (j.get("bought") or {}).get(j["page"]), env)
        registry.build(config, env=env)
        _unjournal(root)
        out.append(j["page"])
    st = files.read_json(_p(root, "state.json"), {})
    left = not claude and any(os.path.exists(_p(root, n)) for n in (JOURNAL, UPDATING))  # its mark goes with it, later
    if isinstance(st, dict) and st.get("working") and not left:
        try:
            at = datetime.datetime.fromisoformat(str(st.get("at")))
        except ValueError:
            at = None
        if startup or at is None or not at.tzinfo or now - at > QUIET:
            mark(root, "", "")
    for base, prefix in ((folder(root), ".open-"), (os.path.join(root, "hydra"), ".update")):
        for n in os.listdir(base) if os.path.isdir(base) else []:
            path = os.path.join(base, n)
            try:
                old = now.timestamp() - os.stat(path).st_mtime > QUIET.total_seconds()
            except OSError:
                continue
            if n.startswith(prefix) and os.path.isdir(path) and old:
                shutil.rmtree(path, ignore_errors=True)
    return out


def prune_versions(root, page, version):
    """A page's store folder kept to KEEP versions: the one in use and the one before it."""
    folder_ = os.path.join(root, "hydra", "store", page)
    previous = (bought(root).get(page) or {}).get("previous", "")
    for old in sorted((v for v in os.listdir(folder_) if vt(v)), key=vt)[:-KEEP] if os.path.isdir(folder_) else []:
        if old not in (version, previous):
            shutil.rmtree(os.path.join(folder_, old), ignore_errors=True)


OFFER_WAIT = 120  # seconds for Goals' arrived or left call


def _goals_step(config, verb, page):
    """Goals' own `scripts/act.py <verb> --app=<page> --record <root>/goals`, its answer not read. Best effort: the page
    is in or out either way, and if the call fails, Goals' goals stay as they were. Nothing when Goals isn't
    installed."""
    goals = registry.app(config["root"], "goals")
    act = os.path.join((goals or {}).get("root") or "", "scripts", "act.py")
    if page in ("goals", registry.MAIN) or not goals or not os.path.isfile(act) or not os.path.isabs(config.get("python")
                                                                                                         or ""):
        return
    try:
        subprocess.run([config["python"], "-B", "-s", act, verb, "--app=" + page, "--record", goals["record"]],
                       cwd=config["root"], env=cfg.run_env(config), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=OFFER_WAIT)
    except (OSError, subprocess.SubprocessError):
        pass  # Goals' goals stay as they were


def _arrived(config, page, env=None):
    """Tell Goals a page arrived: it counts at once each goal the page measures, and moves to it each goal kept by hand
    that fits, with its Undo, asking nothing."""
    _goals_step(config, "arrived", page)


def _left(config, page, env=None):
    """Tell Goals a page left, once it's out of the registry (Goals refuses before): each goal in hand that page
    counted is kept by hand at once, with its Undo, asking nothing, and Goals' page says so for 14 days."""
    _goals_step(config, "left", page)


def _open(config, page, key, pack_file=None, want=None, env=None, updating=False):
    """Fetch (or take), check and open one page's pack, staged in <root>/hydra/shop/; returns (version, staged folder).
    updating: a bought page's update, whose words say so, never that it can't be added."""
    root = config["root"]
    work = tempfile.mkdtemp(prefix=".open-", dir=files.folder(folder(root)))
    try:
        sealed = os.path.join(work, "sealed")
        if pack_file:
            if not os.path.isfile(pack_file):
                raise Refused("That file isn't there.")
            if not want or not want.get("sha256") or not want.get("version"):
                raise Refused(CANT_ADD % ((want or {}).get("title") or page))  # the shop lists no file for it
            _fetch(pack_file, PACK_MOST, sealed)
            digest = want["sha256"]  # trusted only through the signed catalog, as every pack is
        else:
            if not want.get("pack") or not want.get("sha256") or not want.get("version"):
                if updating:  # a newer version listed with no pack yet
                    raise Unfetched(UPDATE_NOT_READY % (want.get("title") or page))
                raise Refused("%s isn't ready to add yet." % want.get("title", page))
            try:
                _fetch(want["pack"], PACK_MOST, sealed)
            except urllib.error.HTTPError as e:  # the shop answered: no pack there (404, 410), or a fault of its own
                e.close()
                if e.code in (404, 410):
                    raise Unfetched((UPDATE_NOT_READY if updating else CANT_ADD) % (want.get("title") or page))
                raise Unfetched(UPDATE_AT_FAULT % (want.get("title") or page) if updating else NOT_ANSWERING)
            except FileNotFoundError:  # a pack kept as a file that isn't there, as a 404 is for one on the web
                raise Unfetched((UPDATE_NOT_READY if updating else CANT_ADD) % (want.get("title") or page))
            except (OSError, ValueError, http.client.HTTPException):  # no answer, or one cut off on the way
                raise Unfetched(OFFLINE)
            digest = want["sha256"]
        if digest and _sha256(sealed) != digest:
            raise Refused("That file isn't the one the shop lists, so it wasn't taken.")
        try:  # room for it opened, staged and in the store
            from . import space
            space.need(root, 3 * os.path.getsize(sealed) + space.PAGE_MORE, env)
        except space.Short as e:
            raise Refused(str(e))
        tar = os.path.join(work, "page.tar.gz")
        _unseal(sealed, key, tar)
        staged = os.path.join(work, "staged")
        files.folder(staged)
        try:
            _extract(tar, staged)
        except (tarfile.TarError, OSError):
            raise WrongKey()
        inner = os.path.join(staged, page)
        plugin = _plugin(inner)
        version = str(plugin.get("version") or "")
        if plugin.get("name") != page or not VERSION.fullmatch(version):
            raise Refused("That pack isn't %s's, so it wasn't taken." % (want or {}).get("title", page))
        if want and want.get("version") and version != want["version"]:
            raise Refused("That pack isn't the version the shop lists, so it wasn't taken.")
        return version, inner, work
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise


def _listed(root, page, env=None):
    want = next((p for p in catalog(root, env)["pages"] if p["id"] == page), None)
    if not want:
        raise Refused("That page isn't in the shop.")
    need = want.get("min_hydra")
    if need and vt(hydra_version(root)) < vt(need):
        raise Refused("%s needs a newer Hydra-OS. Update Hydra-OS first." % want["title"])
    return want


def add(config, key, pack_file=None, env=None, said=None):
    """A page by its key (Home's Shop page, or `hydra add --key-file`), or from a pack file with its key (`hydra add <file>`,
    for tests and offline use). Returns the line to say. An add-on of theirs from another marketplace that shares the
    page's name is turned off inside Hydra-OS only (hydralib/twins.py), and its line goes on said, a list, after it."""
    root = config["root"]
    page, key = parse_key(key)
    if not cl.found(config, env):  # before anything: no Claude Code at all can't add a page
        raise Refused(cl.NOT_FOUND)
    want = _listed(root, page, env)
    have = bought(root).get(page)
    if not pack_file and registry.app(root, page) and (not have or have["version"] == want.get("version")):
        _keys_keep(root, page, key)  # bought at this version, or installed with the rest: never put in again
        return "%s is already added." % want["title"]
    if (not want.get("sha256") or not (pack_file or want.get("pack"))) and source(config, env):
        # nothing to fetch yet: the shop is read again now, rather than at the next daily read
        read = read_catalog(config, force=True, env=env)
        if read == "offline":
            raise Refused(OFFLINE)
        if read == "missing":  # no list yet: never "Check the Mac is online"
            raise Refused(KEY_NOT_YET)
        if read == "unanswered":
            raise Refused(NOT_ANSWERING)
        if read == "refused":
            raise Refused("Hydra-OS couldn't check the shop's list, so nothing was added. Try again later.")
        want = _listed(root, page, env)
    version, inner, work = _open(config, page, key, pack_file, want, env)
    try:
        _install(config, page, version, inner, key, env)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    from . import twins  # lazily: setup's and an update's step too
    lines = twins.turn_off(cl.chat_claude(config, env), root, {page: want["title"]}, config.get("claude_config", ""),
                           env)
    if isinstance(said, list):
        said.extend(lines)
    return "%s is added." % want["title"]  # its Set up, on its tile and its page, hands Claude the rest


SET_UP = "Say 'set up %s' in the chat beside this page."  # where to go next, after an add or a Set up from a page
OFFER = "%s is added. Ready to set it up? It takes about two minutes."  # the chat's own, after an add in the chat


def setup_filed(config, page, now=None):
    """After an add: the page's setup request filed for Claude, by="add", so the next message in any Hydra-OS chat
    offers it, whatever it says. True when filed; False for a page with nothing to set up, its column.json's home
    needing nothing, whose first read starts by itself."""
    from . import panel
    root = config["root"]
    if not ((registry.app(root, page) or {}).get("home") or {}).get("needs"):
        return False
    try:
        panel.request(root, "setup", page, now or _now(), by="add")
    except panel.Refused:
        return False
    return True


def _keys_keep(root, page, key):
    keys = _keys(root)
    if keys.get(page) != key:
        keys[page] = key
        _write_keys(root, keys)


def update(config, page=None, env=None):
    """Each bought page the catalog has newer, with its kept key, one version kept back. Returns the lines to say.
    A newer version that needs a newer core than this one waits for the core's update: with no page named it's
    left with its line and the rest go on; named, it's refused, Update Hydra-OS first. A pack that couldn't be had
    (Unfetched) is the same: with no page named, its line, and the rest go on."""
    root = config["root"]
    if not cl.found(config, env):  # before anything: no Claude Code at all can't update a page
        raise Refused(cl.NOT_FOUND)
    out = []
    for p, have in sorted(bought(root).items()):
        if page and p != page:
            continue
        want = next((x for x in catalog(root, env)["pages"] if x["id"] == p), None)
        if not want or not vt(want.get("version")) or vt(want["version"]) <= vt(have["version"]):
            out.append("%s is up to date." % (want or {}).get("title", p))
            continue
        need = want.get("min_hydra")
        if not page and need and vt(hydra_version(root)) < vt(need):  # every page's update: this one waits for the core
            out.append(NEEDS_CORE % (want["title"], want["version"], need))
            continue
        key = _keys(root).get(p)
        if not key:
            raise Refused("%s's key isn't kept here. Paste it in Home's Shop, under Have a key?" % want["title"])
        _listed(root, p, env)  # named, a page that needs a newer core is refused: Update Hydra-OS first
        try:
            version, inner, work = _open(config, p, key, None, want, env, updating=True)
        except WrongKey:  # its key from a test meets the real key's pack: it stays at its version, as it was
            out.append(AGAIN % want["title"])
            continue
        except Unfetched as e:  # its pack couldn't be had: named, that's the answer; else its line, and the rest go on
            if page:
                raise
            out.append(str(e))
            continue
        try:  # with the backup, the page's own migrate and the rollback
            from . import update as updating
            updating.page(config, p, version, inner, want["title"], env)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        out.append("%s %s is in your rail." % (want["title"], version))
    if page and not out:
        raise Refused("That page isn't one you've added.")
    return out or ["Nothing to update."]


UNINSTALL_FAILED = "Claude Code didn't take %s out, so nothing was changed."


def take_out(config, page, env=None, strict=False):
    """A page out of Claude Code at local scope and out of the store, with its key and its place in bought.json when it
    was bought, then the registry made again and Goals told it left (_left): what taking a page away shares, from the
    chat or from its own page. strict: Claude Code's uninstall must go through, or nothing else changes."""
    root = config["root"]
    code, _ = _claude(config, ["plugin", "uninstall", "%s@%s" % (page, cfg.STORE), "--scope", "local"], env)
    if strict and code != 0:
        raise Refused(UNINSTALL_FAILED % ((registry.app(root, page) or {}).get("title") or page), repair=True)
    market_path = _marketplace(root)
    doc = files.read_json(market_path, {})
    if isinstance(doc, dict) and isinstance(doc.get("plugins"), list):
        doc["plugins"] = [e for e in doc["plugins"] if not (isinstance(e, dict) and e.get("name") == page)]
        files.write_json(market_path, doc)
    shutil.rmtree(os.path.join(root, "hydra", "store", page), ignore_errors=True)
    pages_now = bought(root)
    if page in pages_now:
        pages_now.pop(page)
        _write_bought(root, pages_now)
        keys = _keys(root)
        keys.pop(page, None)
        _write_keys(root, keys)
    registry.build(config, env=env)
    _left(config, page, env)
    try:  # an add-on of theirs that shares its name, turned off inside Hydra-OS when it came: on there again
        from . import twins
        twins.turn_on(cl.chat_claude(config, env), root, page, config.get("claude_config", ""), env)
    except Exception:  # noqa: BLE001 (taking a page out never stops on it)
        pass


def remove(config, page, env=None):
    """A bought page out of Claude Code and the store, with its key; its own records stay in the Hydra-OS folder."""
    root = config["root"]
    if page not in bought(root):
        raise Refused("That page isn't one you've added.")
    title = (registry.app(root, page) or {}).get("title") or page
    take_out(config, page, env)
    return "%s is out of your rail. Its own records stay in your Hydra-OS folder." % title


UNDO_FOR = 600  # seconds a key's add stays undone by its own Undo, as Home offers it beside the add's line


def undoable(root, page, now=None):
    """The title of a page whose key's add its Undo can still take back: a new page, never an update, added under
    UNDO_FOR seconds ago. Refused otherwise, saying its own Remove takes it out."""
    have = bought(root).get(page)
    title = (registry.app(root, page) or {}).get("title") or \
        next((p.get("title") for p in catalog(root)["pages"] if p.get("id") == page and p.get("title")), page)
    try:
        at = datetime.datetime.fromisoformat(str((have or {}).get("at") or ""))
    except ValueError:
        at = None
    age = ((now or _now()) - at).total_seconds() if at is not None and at.tzinfo is not None else None
    if not have or have.get("previous") or age is None or not 0 <= age <= UNDO_FOR:
        raise Refused("Undo has passed for %s. Its own Remove takes it out." % title)
    return title


def undo_add(config, page, env=None, now=None):
    """The Undo beside a key's add, as Home shows it when a page arrives from its checkout: the page out again, as
    `hydra remove` takes it, with its open requests closed, and the folder the add made for it taken away while it
    holds only its drawn page. A record with anything else in it stays, as every removed page's does. The key is still
    theirs, on the page their checkout sent them to, so it adds the page again."""
    from . import panel
    root, now = config["root"], now or _now()
    title = undoable(root, page, now)
    record = (registry.app(root, page) or {}).get("record") or ""
    take_out(config, page, env, strict=True)
    for r in panel.open_requests(root, now):
        if r.get("app") == page:
            panel.done(root, r["id"], now)
    if record and os.path.isdir(record) and not os.path.islink(record) and \
            os.path.dirname(os.path.realpath(record)) == os.path.realpath(root) and set(os.listdir(record)) <= {"page"}:
        shutil.rmtree(record, ignore_errors=True)
    return "%s is removed. Your key still adds it." % title


# ---- where each page stands ----------------------------------------------------------------------------------------

def state(root):
    """Each catalog page and where it stands, for Home's Shop page (GET /api/shop) and `hydra shop`:
    {"pages": [{"id", "title", "version", "have", "state", "checkout", "price"}], "working": <the page being added or updated,
    or "">, "said": <the last add's or update's line>, and "repair": true when Repair goes beside that line}. A state is
    one of: "available", "not-ready" (no pack yet),
    "needs-hydra" (Update Hydra-OS first: a page on sale, or a newer version of one bought, that needs a newer core),
    "in-rail", "update" (a newer version is ready for this core), "adding"."""
    have = bought(root)
    installed = {a["id"]: a for a in registry.read(root).get("apps", []) if a.get("kind") != "main" and a.get("id")}
    now_doc = files.read_json(_p(root, "state.json"), {})
    working = now_doc.get("working") if isinstance(now_doc, dict) and isinstance(now_doc.get("working"), str) else ""
    mine = hydra_version(root)
    out = []
    for p in catalog(root)["pages"]:
        h = have.get(p["id"], {}).get("version", "")
        if working == p["id"]:
            st = "adding"
        elif h and vt(p.get("version")) > vt(h):  # a newer version: offered only on the core it needs
            st = "needs-hydra" if p.get("min_hydra") and vt(mine) < vt(p["min_hydra"]) else "update"
        elif h or p["id"] in installed:  # bought, or installed with the rest, never offered again
            st = "in-rail"
            h = h or str(installed.get(p["id"], {}).get("version") or "")
        elif p.get("min_hydra") and vt(mine) < vt(p["min_hydra"]):
            st = "needs-hydra"
        elif not p.get("pack") or not p.get("sha256"):
            st = "not-ready"
        else:
            st = "available"
        out.append({"id": p["id"], "title": p["title"], "version": p.get("version", ""), "have": h, "state": st,
                    "checkout": p.get("checkout", ""), "price": p.get("price", "")})
    said = now_doc.get("said") if isinstance(now_doc, dict) and isinstance(now_doc.get("said"), str) else ""
    doc = {"pages": out, "working": working, "said": said}
    helps = catalog(root).get("support")
    if helps:  # where questions and refunds go, for Help's and the Shop's lines; nothing shows without it
        doc["support"] = helps
    if said and now_doc.get("repair") is True:  # the Shop draws Repair beside that line
        doc["repair"] = True
    return doc


def checkout(root, page, env=None):
    """"Get <Page>": the catalog in force's checkout address for that page, https only and never from the
    request, opened in the person's own browser with /usr/bin/open, so card details never sit in a pane Claude reads.
    It opens only as browser.opened() opens anything, failing closed: HYDRA_TEST_OPENED records it for a test, and under
    any other test switch, or from a home that isn't the person's own, nothing opens and it says so. Returns the line to
    say."""
    env = os.environ if env is None else env
    want = next((p for p in catalog(root, env)["pages"] if p["id"] == page), None)
    if not want:
        raise Refused("That page isn't in the shop.")
    url = want.get("checkout") or ""
    if not url.startswith("https://"):
        raise Refused("%s isn't on sale yet." % want["title"])
    from . import browser
    if not browser.link(url):
        raise Refused("%s isn't on sale yet." % want["title"])
    if not browser.opened(url, env, "the checkout"):
        raise Refused("The checkout didn't open. Try again.")
    return "The checkout opens in your browser."


def mark(root, working="", said="", repair=False):
    """Home's server's note of an add or update under way, and of how the last one went: with `repair`, its line is
    one the Shop draws Repair beside."""
    doc = {"working": working, "said": said, "at": _iso(_now())}
    if repair:
        doc["repair"] = True
    files.write_json(_p(root, "state.json"), doc)
