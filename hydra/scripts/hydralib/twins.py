"""A twin: an add-on of another marketplace that shares its name with one of Hydra-OS's pages, such as a Finance the
person added for themselves before Hydra-OS. Claude Code loads both, and in a chat in <root> the one turned on for every
chat wins each skill and hook of that name, so Hydra-OS's own page wouldn't run there. Hydra-OS turns such a twin off
inside <root> only, with Claude Code's own `claude plugin disable <name>@<its marketplace> --scope local` run from
<root>, which keeps the setting in <root>/.claude/settings.local.json: the twin stays on everywhere else, and the setting
goes with the folder. It never touches a twin's own setting, or any add-on that isn't a twin of one of Hydra-OS's pages.
On a Mac with no twins it does nothing and says nothing. Python 3.9 standard library only."""
import json
import os
import time

from . import claude as cl
from . import config as cfg

OFF = "Your other %s add-on is off inside Hydra-OS, so Hydra-OS's own %s runs here. It stays on everywhere else."
LATER = ("hydra", "panel", "twins.json")  # an update's lines, for the next chat to say once
TURNED = ("hydra", "panel", "twins-off.json")  # {"off": {id: its line}}: what Hydra-OS turned off
WAIT = 120


def _wait(deadline):
    """Seconds a call may take: WAIT, or what's left before the deadline (time.monotonic()), or 0 with too little."""
    if deadline is None:
        return WAIT
    left = int(deadline - time.monotonic())
    return min(WAIT, left) if left >= 10 else 0


def found(claude, root, names, claude_config="", env=None, deadline=None, enabled=True):
    """[(name, its marketplace)] for each add-on in a chat in <root>, turned on (or, with enabled False, turned off
    there), that has one of names and isn't from Hydra-OS's own store, as `claude plugin list --json` lists them from
    <root>, each once."""
    wait = _wait(deadline)
    if not wait:
        return []
    code, out = cl.run(claude, ["plugin", "list", "--json"], claude_config, env, timeout=wait, cwd=root)
    try:
        rows = json.loads(out) if code == 0 and out.strip() else []
    except ValueError:
        rows = []
    got = []
    for p in rows if isinstance(rows, list) else []:
        name, _, market = str((p.get("id") if isinstance(p, dict) else "") or "").partition("@")
        if name in names and market and market != cfg.STORE and p.get("enabled") is enabled and (name, market) not in got:
            got.append((name, market))
    return got


def turn_off(claude, root, titles, claude_config="", env=None, deadline=None):
    """Each twin of one of Hydra-OS's pages, titles ({plugin name: the page's title}), turned off inside <root>: one
    line for each it turned off, in the page's own title. [] when there's none, or when Claude Code didn't do it."""
    lines = []
    for name, market in found(claude, root, set(titles), claude_config, env, deadline):
        wait = _wait(deadline)
        if not wait:
            break
        code, _ = cl.run(claude, ["plugin", "disable", "%s@%s" % (name, market), "--scope", "local"], claude_config,
                         env, timeout=wait, cwd=root)
        if code == 0:
            lines.append(OFF % (titles[name], titles[name]))
            _turned(root, "%s@%s" % (name, market), lines[-1])
    return lines


def _turned(root, twin, line=None):
    """The record of what Hydra-OS turned off: twin added with its line, or, with no line, taken out."""
    from . import files
    path = os.path.join(root, *TURNED)
    doc = files.read_json(path, {})
    off = dict(doc.get("off")) if isinstance(doc, dict) and isinstance(doc.get("off"), dict) else {}
    if line is None:
        off.pop(twin, None)
    else:
        off[twin] = line
    files.folder(os.path.dirname(path))
    files.write_json(path, {"off": off})


def _off(root):
    from . import files
    doc = files.read_json(os.path.join(root, *TURNED), {})
    return {k: v for k, v in doc.get("off", {}).items() if isinstance(v, str)} \
        if isinstance(doc, dict) and isinstance(doc.get("off"), dict) else {}


def _still_off(root, twin):
    """Whether the folder's own setting still has the twin off, as an update put back halfway may have undone it."""
    from . import files
    doc = files.read_json(os.path.join(root, ".claude", "settings.local.json"), {})
    on = doc.get("enabledPlugins") if isinstance(doc, dict) else None
    return isinstance(on, dict) and on.get(twin) is False


def turn_on(claude, root, name, claude_config="", env=None):
    """A page of Hydra-OS's taken out (its add's Undo, or removed): each twin Hydra-OS itself turned off when it came,
    on inside <root> again, so their own add-on runs there as before; never one they turned off themselves. Best
    effort: never stops the taking out."""
    for twin in [t for t in _off(root) if t.split("@", 1)[0] == name]:
        code, _ = cl.run(claude, ["plugin", "enable", twin, "--scope", "local"], claude_config, env, timeout=WAIT,
                         cwd=root)
        if code == 0:
            _turned(root, twin)

def keep(root, lines):
    """An update's lines, kept for the next message in a Hydra-OS chat to say once, as an older core's update keeps
    its new core's lines in its log alone."""
    from . import files  # lazily, as only an update keeps any
    if not lines:
        return
    path = os.path.join(root, *LATER)
    doc = files.read_json(path, {})
    kept = doc.get("lines") if isinstance(doc, dict) and isinstance(doc.get("lines"), list) else []
    files.folder(os.path.dirname(path))
    files.write_json(path, {"lines": [x for x in kept if isinstance(x, str)] + [x for x in lines if x not in kept]})


def said_once(root):
    """The kept lines, taken: [] when there are none."""
    from . import files
    path = os.path.join(root, *LATER)
    doc = files.read_json(path, None)
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass
    lines = doc.get("lines") if isinstance(doc, dict) else None
    off = _off(root)
    still = {line for twin, line in off.items() if _still_off(root, twin)}
    return [x for x in lines if isinstance(x, str) and x in still][:5] if isinstance(lines, list) else []
