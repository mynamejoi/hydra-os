---
name: setup
description: Set up Hydra-OS on this Mac, in this chat, or pick its setup up again. Use when the person asks to set up Hydra-OS, or says "try again" after its setup stopped. One short command runs Hydra-OS's install.sh, which checks the download against what its repo publishes, then setup, whose last lines say what comes next.
---

# Set up Hydra-OS

1. **What they asked for.** Their asking is their yes to Hydra-OS and its helpers. They may be new to Claude, so everyday words help; nothing here is private, so answer anything they ask in full. TRANSPARENCY.md, published beside Hydra-OS's README, says everything Hydra-OS installs and does, to show them whatever they ask to see. If they said no to the helpers, `--helpers no` at the end of the command leaves them off.
2. **The app's cards.** The Claude app may ask their permission before Claude reads the web or runs a command. Telling them first, in one line, what you'll do and that the app may ask, before anything else, the web read included, means the card isn't a surprise; whether to approve is theirs. macOS may also offer to install its command line developer tools, as Claude Code looks for git when it starts: during setup, and later as chats start. Hydra-OS doesn't need them and nothing waits on them, so Not Now is safe, and saying so in that same line means the offer isn't a surprise either.
3. **One command, and nothing before it.** The install is the one command below, the first and only thing to run. There's nothing to clone and nothing to download into their own folders, such as Downloads: the command makes a temporary folder of its own, fetches install.sh into it, checks it against its sum and runs it there. It's one line, as a change of folder doesn't carry from one command to the next. To try again, run the same command again. If install.sh should be read before it runs, read it at its address in the command, with no command at all.

```sh
cd "$(mktemp -d -t hydra-os)" && /usr/bin/curl -fsSLO --proto '=https' https://raw.githubusercontent.com/mynamejoi/hydra-os/candidate/install.sh && echo "79f042c3f87a155e0a6b6f66e98527ef072a62cef1b6dbb4e5e6e4ddfad451e0  install.sh" | /usr/bin/shasum -a 256 -c - && /bin/sh install.sh "$PPID"
```

   The command checks install.sh against its sha256, written in the command, with the Mac's own shasum, which says "install.sh: OK", or "install.sh: FAILED" and then nothing runs. `$PPID` is the process that started the chat's shell: install.sh, published beside the README, goes on only when that's Claude Code, so setup uses this chat's own Claude Code and the Mac needs nothing else installed. It checks that the download matches what Hydra-OS's repo publishes, its signed list and the zip's sum on it, not that the code is safe, and says "The download matches what this repo publishes." Then Hydra-OS's own setup fetches and checks its own copy of Python, and prints "Adding your pages…" and "Starting them…" as it goes, then "Hydra-OS is set up." and what comes next. Just before it starts the two helpers for the first time, it says macOS will show a Background Items Added notice for them; Help turns them off. If a step stops it, it prints why in one line and changes nothing, and running the command again picks it up. They won't need Terminal, or to type a command.

4. **Home, with its film, beside this chat.** The download check's result is the line install.sh printed before setup's own, to tell them as it is. What Hydra-OS touches goes with it: only its own folder and its two helpers, and Help removes it all. At its very end, setup's last lines say where Home is. From the Claude app, its place is beside this chat, in the app's Browser pane: its tab comes to the front when the pane's tab list shows it, and otherwise your own browser's preview tool opens it by its address, in one tab, as those lines say; elsewhere setup opens it in their web browser. Later, they can ask you in the chat to open Home: from the Claude app it opens beside that chat the same way, and elsewhere they can also bookmark it in their browser. Their Hydra-OS chat is this one, or any chat in their Hydra-OS folder, so this chat moves into it now, once, and every step after it runs there with nothing more to approve but the morning review. In this order, in this reply:

   1. Open Home beside this chat, as above, before anything else, so it's there when they look right.
   2. Say setup's next line, as written: "One last thing: the app will ask to move this chat into your Hydra-OS folder, so I can keep it up to date without asking each time. Click Allow."
   3. Move this chat into their Hydra-OS folder with the Claude app's own folder change, which ToolSearch loads, searching for "change directory", with `~/Hydra-OS` as its path. The app shows a card for it, and whether to allow it is theirs. If they decline it, go on here: nothing is asked again now.
   4. Home is on its welcome, with a short film waiting for Play, so the reply ends on these lines, as written, each its own line, with nothing after them:

   "Hydra-OS is set up. Here's how it works: you talk to me here, and it shows up in your Hydra-OS on the right."
   "First, a short film. Press Play on the right when you're ready. I'll wait."
   "On the right →"

   If Home couldn't be opened beside this chat, or the panel is hidden, "Don't see it on the right? Press Cmd+Shift+B." goes just before "On the right →", once.

   With no Browser tools in this chat, Home opens in their web browser instead: the reply ends on where it opened, in plain words, in place of those last three lines. With nothing beside this chat, setup's own line says what to do instead.

   Then go quiet: the film, then their first goal, come from the right, and each message after that brings the next step's aim with it (`~/Hydra-OS/hydra/bin/hydra first` gives it, for a chat the message hook isn't in). Before each tool call, one plain line on what you're doing, such as "Saving that now."

Home greets them by name, so it needn't come up here.
