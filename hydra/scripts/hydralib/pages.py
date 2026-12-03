"""Pages built on request: before Home's server serves a page, it makes sure the
page is as new as what it's drawn from.

- **Home** is built by Home's own `fresh(root)`, which rebuilds it only
  when something Home reads has changed. It runs in a process of its own, so nothing in it can stop the server.
  Dreams' home.json is drawn again from its memory first (hydralib/dreams.py), since a change on Dreams' page writes
  its memory alone.
- **Dreams' page**, the main app's own, is built by its own `fresh(root)`, as Home's, when its memory or state, or what
  draws its rail, changed.
- **An app's page** is built when it's missing, was built on another day, or is older than any installed app's
  `say.json`, `yours/goals.json`, `yours/sources.json`, `yours/settings.json`, the app's layout,
  `yours/layouts/<app>.json`, the registry, `hydra/registry.json`, or `hydra/home/you.json` (so a page added or removed
  puts every rail right, and their name or place reaches every page), or `hydra/think/not-useful.json` or
  `hydra/think/did-it.json` (so a suggestion marked Not useful leaves the page at once, and one marked done shows as
  done), or `hydra/home/today.json` (Home's pick for Today, which a page leaves off): the app's
  `scripts/page.py --record <record>`, from its installed release. Home's own pick is never Home's own input.

Each build is at most once a second for each page, never two at once, and stopped after 30 seconds. A build skipped
because the build lock is taken (an update, or another build) builds nothing and counts for nothing: an app's page is
built at the first ask after, and the background check tries Home and Dreams again at its next run. Home's goes past
that limit when anything it reads changed after its last build started, told to the nanosecond, so a press on a page or
a save in the chat within the second is never served the page from before it; with nothing changed, the limit holds. A
failure leaves the last page standing. Builds run with config.json's python, run_env's environment and only the system's PATH, so
nothing they start finds claude.

An open page learns of a new build from `GET /api/panel`'s `built`, so the same check also runs from that poll, in the
background (Freshener): each app's page when it's stale, and Home's fresh(root) when anything Home reads is newer
than at its last run, and at least once a minute for its time-of-day lines."""
import contextlib
import datetime
import fcntl
import os
import signal
import subprocess
import threading
import time

from . import config as cfg
from . import dreams, registry

TIMEOUT = 30
EVERY = 1.0  # seconds between two builds of one page
HOME_EVERY = 60.0  # seconds: while a page polls, Home's fresh(root) runs at least this often
PATH = "/usr/bin:/bin:/usr/sbin:/sbin"
HOME = "home"
YOURS = ("goals.json", "sources.json", "settings.json")
SHARED = (("hydra", "registry.json"), ("hydra", "home", "you.json"),  # what every page's rail, sky and words take
          ("hydra", "think", "not-useful.json"),  # and the suggestions marked Not useful, which every page leaves out,
          ("hydra", "think", "did-it.json"),  # and those marked done, which show as done,
          ("hydra", "home", "today.json"))  # and Home's pick for Today, which a page leaves off (never Home's input)

_BUILD = threading.Lock()
BUILD_LOCK = (".build.lock",)  # <root>/hydra/.build.lock: held by each page build, and by an update from before its
# backup to its end, so no build writes a folder an update is backing up or putting back
_LAST = {}
_SAW = {}  # per page: the newest time, in nanoseconds, of what Home reads, as its last build started


def _mtime(path, ns=False):
    try:
        st = os.stat(path)
    except OSError:
        return None
    return st.st_mtime_ns if ns else st.st_mtime


def newest_input(root, app):
    """The newest time among what an app's page is drawn from, or 0."""
    times = [_mtime(os.path.join(root, "yours", n)) for n in YOURS]
    times.append(_mtime(os.path.join(root, "yours", "layouts", app + ".json")))
    times += [_mtime(os.path.join(root, *parts)) for parts in SHARED]
    for a in registry.read(root).get("apps", []):
        if a.get("kind") != "main" and a.get("record"):
            times.append(_mtime(os.path.join(a["record"], "say.json")))
    return max([t for t in times if t is not None] or [0])


DRAW_WAIT = 10  # seconds for one page's draw: one that runs over is stopped


def draws(root):
    """Each installed page that declares "draw" in its column.json, as a script in its own folder and its arguments,
    [(entry, [script, args...])]: Research redraws its tile from what it holds, so a goal just saved shows at once."""
    import json as _json
    out = []
    for entry in registry.read(root).get("apps", []):
        if entry.get("kind") == "main" or not entry.get("root") or not entry.get("record"):
            continue
        try:
            with open(os.path.join(entry["root"], "column.json"), encoding="utf-8") as f:
                cmd = _json.load(f).get("draw")
        except (OSError, ValueError, AttributeError):
            continue
        if not (isinstance(cmd, list) and cmd and all(isinstance(c, str) and c for c in cmd)):
            continue
        script = os.path.normpath(os.path.join(entry["root"], cmd[0]))
        if not cmd[0].startswith("scripts/") or ".." in cmd[0].split("/") or not cmd[0].endswith(".py") or \
                not script.startswith(os.path.normpath(entry["root"]) + os.sep) or not os.path.isfile(script):
            continue
        out.append((entry, [script] + cmd[1:]))
    return out


def _run_out(root):
    """The app whose run holds the tick's lock now, as the lock file names it, or "" (runs.Lock writes it)."""
    import json as _json
    try:
        with open(os.path.join(root, "hydra", "tick.lock"), encoding="utf-8") as f:
            doc = _json.loads(f.read() or "{}")
    except (OSError, ValueError):
        return ""
    return doc.get("app") or "" if isinstance(doc, dict) else ""


def draw_all(config, now=None, lines=None):
    """After a save that changed their goals: each page's declared draw, run as the tick runs a page, with its own
    Python, HYDRA_ROOT, --record and --now, best effort, and stopped with anything it started after DRAW_WAIT seconds
    (act.start, which reads at most its MAX_OUT of what it prints). A draw that fails is noted in the log and stops
    nothing. Returns the ids drawn. lines: a dict when the save came from the chat, given each drawn page's last printed
    line, for act.relay to check. A line is never logged, since it may quote their goal."""
    import datetime as _dt
    from . import act, applog, config as cfg
    now = now or _dt.datetime.now().astimezone()
    drawn = []
    out = _run_out(config["root"])
    for entry, cmd in draws(config["root"]):
        if entry["id"] == out:  # its own run is out, and draws anyway: two writers on its say.json never race
            continue
        env = dict(cfg.run_env(config), HYDRA_ROOT=config["root"])
        argv = cmd + ["--record", entry["record"], "--now", now.isoformat(timespec="seconds")]
        try:
            code, said = act.start(config, entry["root"], argv, env, time.monotonic() + DRAW_WAIT)
        except act.Answer:  # it couldn't start, ran over or printed too much
            code, said = None, b""
        if code != 0:
            applog.note("pages", "%s's draw didn't finish" % entry["id"])
            continue
        drawn.append(entry["id"])
        printed = [x.strip() for x in said.decode("utf-8", "replace").splitlines() if x.strip()]
        if lines is not None and printed:
            lines[entry["id"]] = printed[-1]
    return drawn


def stale(root, app, record, today=None):
    """True when the page is missing, was built on another day than today, or is older than anything it's drawn
    from."""
    built = _mtime(os.path.join(record, "page", "index.html"))
    if built is None:
        return True
    if datetime.date.fromtimestamp(built) != (today or datetime.date.today()):
        return True
    return built < newest_input(root, app)


def _env(config):
    env = cfg.run_env(config)
    env["PATH"] = PATH
    return env


def _run(config, argv, cwd):
    """True when argv ran to a clean exit within its time; its output is never read or kept."""
    python = config.get("python") or ""
    if not os.path.isabs(python) or not os.access(python, os.X_OK):
        return False
    try:
        p = subprocess.Popen([python, "-B", "-s"] + argv, cwd=cwd, env=_env(config), stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, start_new_session=True)
    except OSError:
        return False
    try:
        return p.wait(timeout=TIMEOUT) == 0
    except subprocess.TimeoutExpired:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
        p.wait()
        return False


@contextlib.contextmanager
def build_lock(root, wait=0.0):
    """The lock every page build holds, across processes. A build takes it at once or not at all (wait 0) and then
    skips, as an update holds it; an update waits up to `wait` seconds for a build under way. Yields whether it's
    held."""
    try:
        fd = os.open(os.path.join(root, "hydra", *BUILD_LOCK), os.O_RDWR | os.O_CREAT, 0o600)
    except OSError:
        yield False
        return
    try:
        end = time.monotonic() + wait
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                held = True
                break
            except OSError:
                if time.monotonic() >= end:
                    held = False
                    break
                time.sleep(0.1)
        yield held
    finally:
        os.close(fd)


def _due(key):
    """True, and the time noted, when this page wasn't built in the last second."""
    now = time.monotonic()
    if now - _LAST.get(key, -EVERY) < EVERY:
        return False
    _LAST[key] = now
    return True


def _own(config, name, newest):
    """Run one of the main plugin's own pages' fresh(root) (Home's, Dreams'), at most once a second, or at once when
    what it reads (newest(), to the nanosecond) changed after its last build started. Returns True when it ran and
    ended cleanly, None when the build lock was taken (an update, or another build), so nothing ran and the caller may
    try again, and False otherwise."""
    main = registry.app(config["root"], registry.MAIN)
    mine = name == HOME or name in ((main or {}).get("apps") or [])  # Home always; another when the release has it
    folder = os.path.join(main["root"], name) if main and main.get("root") and mine else ""
    if not folder or not os.path.isfile(os.path.join(folder, "page.py")):
        return False
    with _BUILD:
        key = (config["root"], name)
        seen = newest()
        if not _due(key):
            if seen <= _SAW.get(key, -1):
                return False
            _LAST[key] = time.monotonic()  # this build is the second's own
        with build_lock(config["root"]) as held:
            if not held:  # an update is putting files in place: the last page stands until it's done
                return None
            _SAW[key] = seen
            code = "import sys; sys.path.insert(0, sys.argv[1]); import page; page.fresh(sys.argv[2])"
            return _run(config, ["-c", code, folder, config["root"]], folder)


def home(config):
    """Run Home's own fresh(root), at most once a second, or at once when anything Home reads (home_newest, to the
    nanosecond) changed after its last build started: a press on Help straight after it was built, a helpers row that
    changed later in its own step, a save in the chat. Dreams' home.json is brought up to its memory first, so a line
    told or forgotten on Dreams' page reaches Home. Returns what _own does: True when it ran and ended cleanly, None
    when the build lock was taken."""
    dreams.fresh_home(config["root"])
    return _own(config, HOME, lambda: home_newest(config["root"], ns=True))


def dreams_page(config):
    """Run Dreams' own fresh(root), as Home's: at once when its memory, its state or what draws its rail changed after
    its last build started, so a line told or forgotten shows on the page that told it. Returns what _own does."""
    return _own(config, dreams.APP, lambda: dreams_newest(config["root"], ns=True))


def dreams_newest(root, ns=False):
    """The newest time among what Dreams' page reads, as its page.py inputs() lists it: Dreams' memory and state, the
    registry, the person's settings and the Shop's catalog and what was bought."""
    paths = [os.path.join(dreams.record(root), n) for n in ("memory.json", "state.json")]
    paths += [os.path.join(root, "hydra", "registry.json"), os.path.join(root, "yours", "settings.json"),
              os.path.join(root, "hydra", "shop", "catalog.json"), os.path.join(root, "hydra", "shop", "bought.json")]
    return max([t for t in (_mtime(p, ns) for p in paths) if t is not None] or [0])


def app(config, app_id, force=False):
    """Build an installed app's page when it's stale (or force), at most once a second. Returns True when it built."""
    entry = registry.app(config["root"], app_id)
    if not entry or entry.get("kind") == "main" or not entry.get("root") or not entry.get("record"):
        return False
    script = os.path.join(entry["root"], "scripts", "page.py")
    if not os.path.isfile(script) or not os.path.isdir(entry["record"]):
        return False
    if not force and not stale(config["root"], app_id, entry["record"]):
        return False
    with _BUILD:
        if not force and not stale(config["root"], app_id, entry["record"]):  # built while this one waited
            return False
        key = (config["root"], app_id)
        last = _LAST.get(key)
        if not _due(key):
            return False
        with build_lock(config["root"]) as held:
            if not held:  # an update is putting files in place: the last page stands until it's done, and this
                # skipped build isn't the second's own, so the first ask after the update builds the page
                if last is None:
                    _LAST.pop(key, None)
                else:
                    _LAST[key] = last
                return False
            return _run(config, ["scripts/page.py", "--record", entry["record"]], entry["root"])


def home_newest(root, ns=False):
    """The newest time among what Home reads, in seconds, or with ns in nanoseconds, as Home's page.py inputs() lists
    it: the registry, config.json (the helpers' state, for Help), health.json, the person's goals, sources, settings and
    Home layout, Home's own you.json and quote.json (the name and the quote, set in the chat, which fresh(root) never
    writes: it writes only hydra/home/page/), the morning review's run, the suggestions marked Not useful or done, the
    Shop's catalog and what was bought, Dreams' home.json, and each app's home.json, say.json, offers under shared/ and
    its upload folder, inbox/, whose time moves on a drop (a name saved with Home open showed only at the once-a-minute
    run)."""
    paths = [os.path.join(root, "hydra", "registry.json"), os.path.join(root, "hydra", "config.json"),
             os.path.join(root, "hydra", "health.json"),
             os.path.join(root, "yours", "goals.json"), os.path.join(root, "yours", "sources.json"),
             os.path.join(root, "yours", "settings.json"), os.path.join(root, "yours", "layouts", "home.json"),
             os.path.join(root, "hydra", "home", "you.json"), os.path.join(root, "hydra", "home", "quote.json"),
             os.path.join(root, "hydra", "think", "ran.json"), os.path.join(root, "hydra", "think", "not-useful.json"),
             os.path.join(root, "hydra", "think", "did-it.json"), os.path.join(root, "hydra", "shop", "catalog.json"),
             os.path.join(root, "hydra", "shop", "bought.json"), os.path.join(dreams.record(root), "home.json")]
    for a in registry.read(root).get("apps", []):
        rec = a.get("record")
        if a.get("kind") == "main" or not rec:
            continue
        paths += [os.path.join(rec, "home.json"), os.path.join(rec, "say.json"), os.path.join(rec, "inbox")]
        try:
            paths += [os.path.join(rec, "shared", n) for n in os.listdir(os.path.join(rec, "shared"))]
        except OSError:
            pass
    return max([t for t in (_mtime(p, ns) for p in paths) if t is not None] or [0])


class Freshener:
    """Runs the pages' check in one background thread when kicked (each GET /api/panel), so the poll answers at once
    and its next answer carries the new `built`."""

    def __init__(self, config):
        self.config = config
        self.lock = threading.Lock()
        self.busy = False
        self.again = False
        self.home_seen = -1.0
        self.home_at = -HOME_EVERY
        self.dreams_seen = -1.0
        self.dreams_at = -HOME_EVERY

    def kick(self):
        with self.lock:
            if self.busy:
                self.again = True
                return
            self.busy = True
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while True:
            try:
                self.sweep()
            except Exception:  # a broken input never stops the server; the next kick tries again
                pass
            with self.lock:
                if not self.again:
                    self.busy = False
                    return
                self.again = False

    def sweep(self):
        root = self.config["root"]
        dreams.fresh_home(root)  # first, so a line told or forgotten on Dreams' page is a change Home's check sees
        newest = home_newest(root)
        if newest > self.home_seen or time.monotonic() - self.home_at >= HOME_EVERY:
            if home(self.config) is not None:  # a taken lock built nothing: the next check tries again
                self.home_seen, self.home_at = max(newest, home_newest(root)), time.monotonic()
        newest = dreams_newest(root)
        if newest > self.dreams_seen or time.monotonic() - self.dreams_at >= HOME_EVERY:
            if dreams_page(self.config) is not None:
                self.dreams_seen, self.dreams_at = max(newest, dreams_newest(root)), time.monotonic()
        for a in registry.read(root).get("apps", []):
            if a.get("kind") != "main":
                app(self.config, a.get("id"))
