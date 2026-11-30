---
name: setup
description: Set up Hydra-OS on this Mac, in this chat, or pick its setup up again. Use when the person asks to set up Hydra-OS, or says "try again" after its setup stopped. One short command runs Hydra-OS's install.sh, which checks the download against what its repo publishes, then setup, whose last lines say what comes next.
---

# Set up Hydra-OS

1. **What they asked for.** Their asking is their yes to Hydra-OS and its helpers. They may be new to Claude, so everyday words help; nothing here is private, so answer anything they ask in full. TRANSPARENCY.md, published beside Hydra-OS's README, says everything Hydra-OS installs and does, to show them whatever they ask to see. If they said no to the helpers, `--helpers no` at the end of the command leaves them off.
2. **The app's cards.** The Claude app may ask their permission before commands run. Telling them first, in a line, means the card isn't a surprise; whether to approve is theirs.
3. **One command does the install.** It's one line, as a change of folder doesn't carry from one command to the next. To try again, run the same command again.

```sh
cd "$(mktemp -d -t hydra-os)" && /usr/bin/curl -fsSLO --proto '=https' https://raw.githubusercontent.com/mynamejoi/hydra-os/candidate/install.sh && /bin/sh install.sh "$PPID"
```

   `$PPID` is the process that started the chat's shell: install.sh, published beside the README, goes on only when that's Claude Code, so setup uses this chat's own Claude Code and the Mac needs nothing else installed. It checks that the download matches what Hydra-OS's repo publishes, its signed list and the zip's sum on it, not that the code is safe, and says "The download matches what this repo publishes." Then Hydra-OS's own setup fetches and checks its own copy of Python, and prints "Adding your pages…" and "Starting them…" as it goes, then "Hydra-OS is set up." and what comes next. If a step stops it, it prints why in one line and changes nothing, and running the command again picks it up. They won't need Terminal, or to type a command.

4. **Home, then their first goal.** The download check's result is the line install.sh printed before setup's own, to tell them as it is. At its very end, setup opens Home in their web browser, where its walkthrough starts; its last button opens a Claude chat in their Hydra-OS folder for their first goal, and setup's last lines say whether Home opened and give its address. If they tell you their goal here instead, `~/Hydra-OS/hydra/bin/hydra first` prints the first day's next step. The morning review isn't made here: the first day asks them, and it's made only at their yes, from their Hydra-OS folder, so it runs there.

Home greets them by name once they give it, so it needn't come up here. The first day goes on in the chat the walkthrough opens, from their goal.
