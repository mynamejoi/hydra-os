"""A link that leaves a page, opened in the person's own browser: Research's sources, Inbox's "Open in Gmail". Never
inside the Claude app's pane, where Claude can read what a
page shows, and https only, as the checkout is.

  link(text)              the link as it opens, or None: https, a host, and no user info, port, space or hidden character
  open_link(text, env)    opened with /usr/bin/open; HYDRA_TEST_OPENED records it for a test instead
  opened(url, env, what)  the one way anything opens, failing closed: HYDRA_TEST_OPENED records it; under any other
                          HYDRA_TEST_ switch, or from a home that isn't the person's own, nothing opens, the log notes
                          it, and False comes back, so the page says it couldn't open
"""
import os
import subprocess
import unicodedata
import urllib.parse

from . import applog

MOST = 1000  # characters in one link, within the server's 1 KB for a small write
OPEN = "/usr/bin/open"


def link(text):
    """The link as it opens, or None when it isn't one Hydra-OS opens: https only, with a host, and no user info, no
    port, no space and no control or format character, in at most 1,000 characters."""
    if not isinstance(text, str) or not text or len(text) > MOST:
        return None
    if any(c.isspace() or unicodedata.category(c) in ("Cc", "Cf", "Co", "Cs", "Cn") for c in text):
        return None
    try:
        u = urllib.parse.urlsplit(text)
        port = u.port
    except ValueError:
        return None
    if u.scheme != "https" or not u.hostname or "@" in u.netloc or port is not None or not text.startswith("https://"):
        return None
    return text


def _own_home(env):
    """Whether this runs in the person's own home folder, as both this process and the environment it was given say:
    the account's own home, never a test's throwaway one."""
    try:
        import pwd
        mine = os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir)
    except (KeyError, OSError):
        return False
    homes = {os.path.realpath(os.path.expanduser("~"))}
    if env.get("HOME"):
        homes.add(os.path.realpath(env["HOME"]))
    return homes == {mine}


def opened(url, env=None, what="a link"):
    """url opened in the person's own browser, failing closed, as launchctl is kept from a test: HYDRA_TEST_OPENED
    records it for a test instead; under any other HYDRA_TEST_ switch, or from a home that isn't the person's own, nothing
    opens, the log says so, and False comes back, so the page says it couldn't open. True once it's opened or recorded."""
    env = os.environ if env is None else env
    record = env.get("HYDRA_TEST_OPENED") or os.environ.get("HYDRA_TEST_OPENED")
    if record:
        with open(record, "a") as f:
            f.write(url + "\n")
        return True
    if any(k.startswith("HYDRA_TEST_") for k in list(env) + list(os.environ)) or not _own_home(env):
        applog.note("open", "%s not opened: a test, or a home that isn't the person's own" % what)
        return False
    subprocess.run([OPEN, url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   timeout=30)
    return True


def open_link(text, env=None):
    """Open a link in the person's own browser; raise ValueError for one link() refuses, and OSError when it isn't
    opened here (opened())."""
    url = link(text)
    if url is None:
        raise ValueError("not a link Hydra-OS opens")
    if not opened(url, env):
        raise OSError("not opened here")
