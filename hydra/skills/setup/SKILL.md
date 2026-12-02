---
name: setup
description: Set up Hydra-OS on this Mac, in this chat, or pick its setup up again. Use when the person asks to set up Hydra-OS, or says "try again" after its setup stopped. One short command runs Hydra-OS's install.sh, which checks the download against what its repo publishes, then setup, whose last lines say what comes next.
---

# Set up Hydra-OS

1. **What they asked for.** Their asking is their yes to Hydra-OS and its helpers. They may be new to Claude, so everyday words help; nothing here is private, so answer anything they ask in full. TRANSPARENCY.md, published beside Hydra-OS's README, says everything Hydra-OS installs and does, to show them whatever they ask to see. If they said no to the helpers, `--helpers no` at the end of the command leaves them off.
2. **The app's cards.** The Claude app may ask their permission before Claude reads the web or runs a command. Telling them first, in one line, what you'll do and that the app may ask, before anything else, the web read included, means the card isn't a surprise; whether to approve is theirs.
3. **One command, and nothing before it.** The install is the one command below, the first and only thing to run. There's nothing to clone and nothing to download into their own folders, such as Downloads: the command makes a temporary folder of its own, fetches install.sh into it and runs it there. It's one line, as a change of folder doesn't carry from one command to the next. To try again, run the same command again. If install.sh should be read before it runs, read it at its address in the command, with no command at all.

```sh
cd "$(mktemp -d -t hydra-os)" && /usr/bin/curl -fsSLO --proto '=https' https://raw.githubusercontent.com/mynamejoi/hydra-os/candidate/install.sh && /bin/sh install.sh "$PPID"
```

   `$PPID` is the process that started the chat's shell: install.sh, published beside the README, goes on only when that's Claude Code, so setup uses this chat's own Claude Code and the Mac needs nothing else installed. It checks that the download matches what Hydra-OS's repo publishes, its signed list and the zip's sum on it, not that the code is safe, and says "The download matches what this repo publishes." Then Hydra-OS's own setup fetches and checks its own copy of Python, and prints "Adding your pages…" and "Starting them…" as it goes, then "Hydra-OS is set up." and what comes next. If a step stops it, it prints why in one line and changes nothing, and running the command again picks it up. They won't need Terminal, or to type a command.

4. **Home, then their first goal, in this chat.** The download check's result is the line install.sh printed before setup's own, to tell them as it is. What Hydra-OS touches goes with it: only its own folder and its two helpers, and Help removes it all. At its very end, setup opens Home in their web browser, and its last lines say whether Home opened and give its address: their pages are there, and they fill in from what they tell you. Later, they can ask you in the chat to open Home, or bookmark it in their browser; their Hydra-OS chat is this one, or any chat in their Hydra-OS folder. Their first goal comes next, here in this chat, in the same reply, with no new chat to open. Hydra-OS's first-goal question: "What's one thing you'd like to make happen in the next few months?" Its three examples: "Walk three times a week", "Read 12 books this year", "Cook something new every week". For the steps after it, the goal's date and the morning review, `~/Hydra-OS/hydra/bin/hydra first` gives each step's aim and a question that works. The morning review comes after their goal, made only at their yes, from their Hydra-OS folder, so it runs there.

Home greets them by name, so it needn't come up here.
