"""Home beside the chat: the Claude app's Browser pane, where Claude opens Home with its own browser's preview tool.
Words only, for Claude to read: nothing here opens anything.

  in_app(env)          whether this runs from the Claude app, whose Claude Code says so in CLAUDE_CODE_ENTRYPOINT
  HIDDEN               the line for them when the pane is hidden
  pages_at(env)        where their pages are, as Claude's first turn says it
  where(home, hydra, hidden)
                       where Home goes from the Claude app, described for Claude: the pane's tab list first (that tab
                       to the front), else the preview tool by Home's address alone, in one tab; the tab list again for
                       a hidden pane, and then what's said (hidden, a clause; HIDDEN, the line for them, unless given);
                       no launch.json outside the folder; their web browser for a chat with no Browser tools
"""
import os

ENTRYPOINT = "claude-desktop"  # the Claude app's Claude Code; its own Terminal panel, and Terminal, carry no such mark
HIDDEN = "Home is ready. Press Cmd+Shift+B to show it beside this chat."


def in_app(env=None):
    """Whether this runs from the Claude app, whose Claude Code says so in CLAUDE_CODE_ENTRYPOINT: Home then goes beside
    the chat, in the app's Browser pane, and nothing opens it in their web browser unless they ask."""
    env = os.environ if env is None else env
    return env.get("CLAUDE_CODE_ENTRYPOINT") == ENTRYPOINT


def pages_at(env=None):
    """Where their pages are, for Claude's first turn: beside this chat from the Claude app, or their web browser where
    the chat has no Browser tools; their web browser anywhere else."""
    return ("beside this chat, or in their web browser where this chat has no Browser tools" if in_app(env)
            else "in their web browser")


def where(home, hydra, hidden=None):
    """Where Home goes from the Claude app, as a fact for Claude, who opens it: the pane, at home; the pane's tab list
    first, so an open tab comes to the front, else the preview tool by that address, in one tab; the tab list read again
    for a hidden pane, and then what's said: hidden, a whole clause ending in its stop, as setup's close points to its
    own line, else HIDDEN, the line for them; the address alone from a chat outside the folder; with no Browser tools,
    Settings, and `<hydra> open browser` for their web browser meanwhile."""
    said = hidden or "the line for them is \"%s\"" % HIDDEN
    return ("in the Claude app's Browser pane, at %s. If the pane's tab list shows that address, that tab comes to the "
            "front; if not, your own browser's preview tool opens it by that address, in one tab. Read again once Home "
            "is open, the tab list says whether the pane is displayed or hidden, and with the pane hidden, %s Home's "
            "launch.json entry is for chats in their Hydra-OS folder; from a chat outside it, the address alone opens "
            "it, with no launch.json needed. With no Browser tools in this chat, they can turn them on in the Claude "
            "app's Settings, and `%s open browser` opens Home in their web browser in the meantime." % (home, said, hydra))
