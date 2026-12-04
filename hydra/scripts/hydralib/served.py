"""Where this core's Hydra-OS is served from, and a home's stored addresses moved to it.

  of(plugin)          the core's served.json (served/v1), as its build wrote it: the catalog of pages and updates, its
                      mirror, and a test channel's catalog, a %s for the branch; else the placeholder's, which can't
                      resolve, so a core run from the source alone reaches no one's host
  for_core(plugin)    (catalog, mirror) a home on this core reads: its test channel's, with no mirror, when its own
                      channel.json names one, else main's
  real(address)       whether an address can be served: https, and never on the placeholder's .invalid name
  moved(shop, plugin) the shop settings a home moves to on this core, or None to keep its own: setup again and every
                      update move a home that names no catalog, or another https address, and only to a real one, so
                      a home keeps working after the address it was set up with changes; "keep": true keeps it

Each home keeps its addresses in config.json's shop, so a core that names new ones moves it, never a test's (a run with
any HYDRA_TEST_ switch names no shop) or one on a local catalog. Python 3.9 standard library only.
"""
import os
import re
import urllib.parse

from . import files

PLACEHOLDER = "https://downloads.hydra-os.invalid"  # a core's address before one is chosen; .invalid never resolves
CHANNEL = re.compile(r"[a-z][a-z0-9-]{0,30}")
FILE = "served.json"


def _host(value):
    """An https address's host, lowercased, its trailing dot dropped, or "" when it has none, or a user, a password,
    a query or a fragment."""
    try:
        parts = urllib.parse.urlsplit(value)
    except ValueError:
        return ""
    if parts.scheme != "https" or "@" in parts.netloc or parts.query or parts.fragment:
        return ""
    return (parts.hostname or "").rstrip(".").lower()


def _https(value, branch=False):
    """value when it's a whole https address, with a host and no user, fragment, query or spaces, at most 300
    characters, one %s for a branch when branch."""
    if not isinstance(value, str) or len(value) > 300 or any(c in value for c in " \t\n#?\\@"):
        return None
    if value.count("%s") != (1 if branch else 0) or "%" in value.replace("%s", ""):
        return None
    return value if _host(value.replace("%s", "x")) else None


def of(plugin):
    """{"catalog", "mirror", "channel"} for the core at plugin, from its served.json; each value checked, a mirror
    may be "" for none; else the placeholder's: <PLACEHOLDER>/catalog.json, no mirror, <PLACEHOLDER>/%s/catalog.json."""
    default = {"catalog": PLACEHOLDER + "/catalog.json", "mirror": "", "channel": PLACEHOLDER + "/%s/catalog.json"}
    doc = files.read_json(os.path.join(plugin, FILE), None)
    if not isinstance(doc, dict) or doc.get("contract") != "served/v1":
        return default
    catalog, channel = _https(doc.get("catalog")), _https(doc.get("channel"), branch=True)
    mirror = doc.get("mirror") if doc.get("mirror") == "" else _https(doc.get("mirror"))
    if not catalog or not channel or mirror is None:
        return default
    return {"catalog": catalog, "mirror": mirror, "channel": channel}


def for_core(plugin):
    """(catalog, mirror) for a home on this core: its test channel's, with no mirror, when its channel.json names a
    branch other than main, so its Shop, packs and updates stay there; else main's."""
    served = of(plugin)
    doc = files.read_json(os.path.join(plugin, "channel.json"), {})
    branch = doc.get("branch") if isinstance(doc, dict) else None
    if isinstance(branch, str) and CHANNEL.fullmatch(branch) and branch != "main":
        return served["channel"] % branch, ""
    return served["catalog"], served["mirror"]


def real(address):
    """Whether an address can be served: https, and its host never the placeholder's .invalid name."""
    host = _host(address) if isinstance(address, str) else ""
    return bool(host) and not (host == "invalid" or host.endswith(".invalid"))


def moved(shop_cfg, plugin):
    """The shop settings a home moves to on this core, or None to keep its own: when this core's catalog is real, and
    the home names none, or another https address, or the mirror beside it differs. So a home moves with its core's
    channel too: a test channel's core to its branch's catalog, with no mirror, and main's back to main's. A local
    catalog, a core on the placeholder, settings that aren't a dict, and a home whose shop says "keep": true, as a
    tester's pointed elsewhere by hand, keep what they have."""
    if shop_cfg is None:
        shop_cfg = {}
    if not isinstance(shop_cfg, dict) or shop_cfg.get("keep") is True:
        return None
    catalog, mirror = for_core(plugin)
    named = shop_cfg.get("catalog")
    if not real(catalog) or (named and (not isinstance(named, str) or not named.startswith("https://"))):
        return None
    if named == catalog and (shop_cfg.get("mirror") or "") == mirror:
        return None
    return dict(shop_cfg, catalog=catalog, mirror=mirror)
