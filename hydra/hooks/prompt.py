#!/usr/bin/env python3
"""The main plugin's one UserPromptSubmit hook, on each message, in this order:

1. The secret guard. A message holding what looks like a password or a key is blocked: it never reaches Claude, the
   person is told why and where it goes instead, and nothing else happens, no focus and no log.
2. The focus hook (hydralib/context.py): the first session's step, with the stage record's "chat" kept as now, so
   Home's page fades back while the chat has the move; one block of page context, given as data, and one `asked` log
   line; then,
   after the data, what to do with each tap still open there (context.taps). The chat is recorded as the folder's own
   (hydralib/session.py), and a chat whose primer never came, as one the Claude app moved into the folder with no
   start of its own, gets it once, first.

It runs before anything is imported from the plugin's library, so the guard stands even when the rest can't load.
The message's words are never written anywhere. Python 3.9 standard library only, run as python3 -I.
"""
import json
import os
import re
import sys

BLOCKED = ("That message looks like it holds a password or a key, so it wasn't sent to Claude. Sign in on the "
           "service's own page instead. If it was a real password, consider changing it.")
# a page's key from the shop, as its receipt gives it: the page's id, a hyphen, then exactly 24 letters and digits,
# a lowercase letter and a capital or a digit among them (make_pack's new_key: all but about 2 in a million), so a git
# hash, a longer name or a plain word passes; it goes in Home's Shop alone, never to Claude
PAGE_KEY = (r'(?<![A-Za-z0-9])[A-Za-z][A-Za-z0-9]{0,23}-(?=[A-Za-z0-9]{0,23}[a-z])(?=[A-Za-z0-9]{0,23}[A-Z0-9])'
            r'[A-Za-z0-9]{24}(?![A-Za-z0-9])')
BLOCKED_KEY = ("That message looks like it holds a page's key, so it wasn't sent to Claude. Paste it in Home's Shop, "
               "under Have a key?, to add its page. If it wasn't a key, say it another way.")
VALUE = r'(?=\S*(?:\d|_|[^\w\s](?=\S)))\S{6,}'  # one word holding a digit, or a symbol inside it, so "stored" or "saved," never counts
PATTERNS = [
    r'\b(?:password|passcode|passwd|pwd|pin)\b\s*(?:is|was|=|:)\s*' + VALUE,
    r'\b(?:client[ _-]?secret|api[ _-]?key|access[ _-]?token|secret[ _-]?key|token)\b\s*(?:is|=|:)\s*' + VALUE,
    r'\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}',
    r'\bgithub_pat_[A-Za-z0-9_]{20,}',
    r'\bsk-[A-Za-z0-9_\-]{20,}',
    r'\bxox[abpr]-[A-Za-z0-9\-]{10,}',
    r'\bAKIA[0-9A-Z]{16}\b',
]


def secret(text):
    return any(re.search(p, text, re.I) for p in PATTERNS)


def main():
    try:
        event = json.load(sys.stdin)
    except Exception:
        return 0
    if not isinstance(event, dict):
        return 0
    text = event.get("prompt")
    if isinstance(text, str) and re.search(PAGE_KEY, text):
        print(json.dumps({"decision": "block", "reason": BLOCKED_KEY}))
        return 0
    if isinstance(text, str) and secret(text):
        print(json.dumps({"decision": "block", "reason": BLOCKED}))
        return 0
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
        from hydralib import context
        root = context.root_for(event.get("cwd") if isinstance(event.get("cwd"), str) else None)
        review = bool(root) and context.review_session(text)
        block = "" if review or not root else context.focus(root)
    except Exception:  # a broken panel file never stops a message
        return 0
    sid = str(event.get("session_id") or "")
    primer, hydra, note = "", "hydra", ""
    if root:
        try:
            import datetime
            from hydralib import session
            first = bool(sid) and not review and not session.primed(root, sid)  # once: only a chat it can tell
            primer = context.primer(root) if first else ""
            session.record(root, sid, datetime.datetime.now().astimezone(), primed=bool(primer))
            if sid and not review and not session.started(root, sid):  # moved in: no start, so no hydra on its PATH
                hydra = context.full_hydra(root)
                note = context.HYDRA_HERE % hydra
        except Exception:  # its record or its primer never stops a message
            primer, hydra, note = "", "hydra", ""
    if review:  # the morning review's own session, with nobody there: one line, and nothing of theirs changed
        block = context.REVIEW_ONLY
    else:
        try:  # the first session's current step, as guidance before the data
            step = context.step_now(root, session=sid, hydra=hydra) if root else ""
        except Exception:
            step = ""
        try:  # a message in the first session: the chat has the move, so Home's page fades back (the record's "chat")
            if step and root:
                from hydralib import stages
                stages.chat_now(root)
        except Exception:  # the record never stops a message
            pass
        try:  # the day's check-in, once the first session is done (Goals' open question for today)
            check = context.checkin_now(root, session=str(event.get("session_id") or "")) if root and not step else ""
        except Exception:
            check = ""
        try:  # an update's add-on line, said once
            told = context.twins_told(root) if root else ""
        except Exception:
            told = ""
        try:  # what ran or changed since their last message
            news = "\n".join(t for t in (told, context.since(root) if root else "") if t)
        except Exception:
            news = told
        try:  # what to do with each open tap, as guidance after the data
            taps = context.taps(root, session=sid, hydra=hydra) if root and block else ""
        except Exception:
            taps = ""
        block = "\n".join(t for t in (primer, note, step, check, news, block, taps) if t)
    if block:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": block}}))
    return 0


if __name__ == "__main__":
    os.umask(0o077)  # what this process and its children make is this user's alone, whatever umask started it
    sys.exit(main())
