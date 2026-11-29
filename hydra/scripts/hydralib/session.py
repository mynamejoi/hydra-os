"""What the hooks do for a Hydra-OS chat besides their words:

  start(root, environ, now, session)  at the chat's start: Claude's Bash commands get Hydra-OS's own small tools, TMPDIR
                                      and Python through CLAUDE_ENV_FILE, which Claude Code sources before each
                                      Bash command (its hooks docs), the mark that this chat is the Hydra-OS folder's
                                      own (MARK, which think.inside reads), and HYDRA_CLAUDE, the Claude Code running
                                      this chat, so hydra's own steps in it use the same one; then, with the helpers
                                      off, Home's server and one tick (hydralib/helpers.py)
  end(root, environ, now, session)    at the chat's end: with the helpers off and no Hydra-OS chat left, Home's server
                                      stopped

The Claude Code running this chat is the hook's own parent process, when it's a program named claude: Hydra-OS never
looks anywhere else for one. Neither says a word to Claude, and a chat outside the Hydra-OS folder never gets here.
Under any HYDRA_TEST_ switch, no parent is read and nothing is started, unless the test names its own
(HYDRA_TEST_CHAT_CLAUDE, HYDRA_TEST_CHAT_START=1). Python 3.9 standard library only."""
import contextlib
import fcntl
import os
import shlex

from . import config as cfg
from . import files, helpers, tools

EXPORTED = ("TMPDIR", "HYDRA_PYTHON", "CLAUDE_CODE_DISABLE_GIT_INSTRUCTIONS")
# this chat's own folder is the Hydra-OS folder named: only such a chat's start hook writes it, beside the PATH line, so
# it rides every command of that chat wherever its shell has moved, and no command anywhere else has it
MARK = "HYDRA_CHAT_FOLDER"
CHATS = ("hydra", "folder-chats.json")  # the folder's own chats by session id, {"contract", "chats": {id: {"at",
# "primed"}}}: never helpers' chats.json, the chats open now
CHATS_MOST = 200  # the newest kept


def chats_path(root):
    return os.path.join(root, *CHATS)


@contextlib.contextmanager
def _chats_locked(root):
    fd = os.open(os.path.join(root, "hydra", ".folder-chats.lock"), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def _chats(root):
    doc = files.read_json(chats_path(root), {})
    got = doc.get("chats") if isinstance(doc, dict) else None
    return {k: v for k, v in got.items() if isinstance(k, str) and k and isinstance(v, dict)} \
        if isinstance(got, dict) else {}


def record(root, session, now, primed=False, started=False):
    """This chat is the folder's own: one of the folder's hooks acted in it, its start, or its message hook for a chat
    the Claude app moved into the folder, which gets no start. primed: its primer given. started: its chat start ran,
    so its env file put hydra on its PATH. Kept by session id only, the newest CHATS_MOST, and written only when it's
    new, newly primed or newly started."""
    if not session:
        return
    with _chats_locked(root):
        chats = _chats(root)
        mine = chats.get(session)
        had = mine or {}
        if mine is not None and (had.get("primed") is True or not primed) and (had.get("started") is True or not started):
            return
        chats[session] = {"at": had.get("at") or now.replace(microsecond=0).isoformat(),
                          "primed": bool(primed or had.get("primed") is True),
                          "started": bool(started or had.get("started") is True)}
        newest = sorted(chats.items(), key=lambda kv: str(kv[1].get("at", "")))[-CHATS_MOST:]
        files.write_json(chats_path(root), {"contract": "folder-chats/v1", "install": install_chat(root),
                                            "chats": dict(newest)})


def set_install(root, session):
    """The chat setup ran in, by its session id, kept apart from the folder's own chats: its own words asked for the
    morning review, so that's where the review is announced rather than asked. Never counted as in the folder."""
    if not session:
        return
    with _chats_locked(root):
        files.write_json(chats_path(root), {"contract": "folder-chats/v1", "install": session, "chats": _chats(root)})


def install_chat(root):
    """The session id of the chat setup ran in, or ""."""
    doc = files.read_json(chats_path(root), {})
    got = doc.get("install") if isinstance(doc, dict) else ""
    return got if isinstance(got, str) else ""


def recorded(root, session):
    """Whether one of the folder's own hooks acted in this chat."""
    return bool(session) and session in _chats(root)


def started(root, session):
    """Whether this chat's start ran in the folder, so plain hydra is on its PATH: never for a chat the app moved in."""
    return bool(session) and _chats(root).get(session, {}).get("started") is True


def primed(root, session):
    """Whether this chat has had its primer, from its start or with a first message's guidance."""
    return bool(session) and _chats(root).get(session, {}).get("primed") is True


def env_lines(config, environ):
    """The export lines for CLAUDE_ENV_FILE: Hydra-OS's own tools first on PATH, then the mark that this chat is the
    Hydra-OS folder's own (MARK), then the rest as session_env has them. Every value is quoted, so a home with a space
    or an accented letter in its path is fine."""
    env = cfg.session_env(config, environ)
    lines = ['export PATH=%s:"$PATH"' % shlex.quote(tools.bin_dir(config["root"])),
             "export %s=%s" % (MARK, shlex.quote(config["root"]))]
    lines += ["export %s=%s" % (k, shlex.quote(env[k])) for k in EXPORTED if env.get(k)]
    return lines


def write_env_file(path, lines):
    """Add each line not there yet, so a resumed or compacted session doesn't stack them."""
    try:
        with open(path, encoding="utf-8") as f:
            have = set(f.read().splitlines())
    except OSError:
        have = set()
    new = [line for line in lines if line not in have]
    if new:
        with open(path, "a", encoding="utf-8") as f:
            f.write("\n".join(new) + "\n")
    return new


def _claude_file(path):
    return isinstance(path, str) and os.path.isabs(path) and os.path.basename(path) == "claude" and \
        os.path.isfile(path) and os.access(path, os.X_OK)


def _comm(pid):
    return helpers.ps(pid, "comm")


def chat_claude(environ, ppid=None, look=_comm):
    """The Claude Code running this chat: the hook's own parent, by its full path, when it's a program named claude;
    else None."""
    if any(k.startswith("HYDRA_TEST_") for k in environ):
        given = environ.get("HYDRA_TEST_CHAT_CLAUDE") or ""
        return given if _claude_file(given) else None
    path = look(os.getppid() if ppid is None else ppid)
    return path if _claude_file(path) else None


def _testing(environ):
    return any(k.startswith("HYDRA_TEST_") for k in environ) and environ.get("HYDRA_TEST_CHAT_START") != "1"


def start(root, environ, now, session=""):
    config = cfg.load(root)
    claude = chat_claude(environ)
    path = environ.get("CLAUDE_ENV_FILE")
    if path:
        lines = env_lines(config, environ)
        if claude:
            lines.append("export HYDRA_CLAUDE=%s" % shlex.quote(claude))
        write_env_file(path, lines)
    if claude and claude != config.get("claude"):  # the app moves its own copy at each of its updates
        raw = files.read_json(cfg.path(root), {})
        if isinstance(raw, dict) and raw.get("contract") == cfg.CONTRACT:
            raw["claude"] = files.tilde(claude)
            cfg.write(root, raw)
            config = cfg.load(root)
    if not _testing(environ):
        helpers.chat_start(config, session, now)


def end(root, environ, now, session=""):
    if not _testing(environ):
        helpers.chat_end(cfg.load(root), session, now)
