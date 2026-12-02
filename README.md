# Hydra-OS

**A test copy, not for sale yet.**

Your day, your goals and what you're curious about, on pages that live inside Claude. Hydra-OS is a set of pages for Claude Code in the Claude app on a Mac: Home, Goals, Research and the Journal come with it, free, and they fill in from what you tell Claude, kept as files on your Mac in one folder, `~/Hydra-OS`.

1. Open the Claude app's Code tab and start a new chat.
2. Paste the line below and send it.
3. Say yes when Claude asks.

The rest of this page is detail for the curious.

**[TRANSPARENCY.md](TRANSPARENCY.md)** says everything Hydra-OS installs, runs and reaches, and how to remove it, if you'd like every detail.

## Install it through Claude

Hydra-OS puts your pages in a Hydra-OS folder on your Mac, with its own copy of Python. Two helpers start when you log in, to show your pages and keep them fresh. On your first day, Claude asks whether you'd like a short morning review, which leaves one suggestion on Home and uses a little of your Claude plan. Research looks into your goals each Monday. Nothing about you is sent anywhere. Turn any of it off, or remove Hydra-OS, in Help.

Paste this line into a new chat in the Claude app's Code tab and send it. Claude sets everything up in about a minute. The app may show a card asking your permission before a command runs; whether to allow it is yours. When it's done, Home opens in your web browser, and your first goal comes next, in this chat.

```text
First tell me in one line what you'll do and that the Claude app may ask my permission, then go ahead. Install Hydra-OS from https://github.com/mynamejoi/hydra-os/tree/candidate with its helpers: read its README on the web, run only its one install command, and put nothing else on my computer. Then, in the same reply, ask me its first-goal question with its three examples to pick from.
```

To open Home again later, ask Claude in a Hydra-OS chat to open it, or bookmark it in your browser. A Hydra-OS chat is the one you installed from, or any chat in your Hydra-OS folder.

You need a Mac with macOS 13 or later, the Claude app and a Claude plan (Pro or higher), and nothing else: no Apple developer tools, no Terminal.

## What the install does

This part is for the person and for the assistant setting Hydra-OS up alike: what happens, and why.

- **What they asked for.** The person asked for Hydra-OS and its helpers. They may be new to Claude, so everyday words help; nothing here is private, so answer anything they ask in full. If their message didn't ask for the helpers, ask them, as the helpers start at login: `--helpers no` at the end of the command leaves them off.
- **The app's cards.** The Claude app may ask their permission before Claude reads the web or runs a command. Telling them first, in one line, what you'll do and that the app may ask, before anything else, the web read included, means the card isn't a surprise; whether to approve is theirs.
- **One command, and nothing before it.** The install is the one command below, the first and only thing to run. There's nothing to clone and nothing to download into their own folders, such as Downloads: the command makes a temporary folder of its own, fetches install.sh into it and runs it there. It's one line, as a change of folder doesn't carry from one command to the next:

```sh
cd "$(mktemp -d -t hydra-os)" && /usr/bin/curl -fsSLO --proto '=https' https://raw.githubusercontent.com/mynamejoi/hydra-os/candidate/install.sh && /bin/sh install.sh "$PPID"
```

- **Why `$PPID`.** It's the process that started the chat's shell. [install.sh](install.sh), published beside this README, goes on only when that's Claude Code, so setup can use this chat's own Claude Code and the Mac needs nothing else installed. Run any other way, it says so in one line and goes no further.
- **What install.sh checks.** It fetches this repo's signed list of what it publishes, `catalog.json`, checks the signature with Hydra-OS's public key, written out in install.sh, then fetches the Hydra-OS zip the list names and checks its sum against the list. That confirms the download matches what this repo publishes, not that the code is safe; read it at its address first if you wish. What Hydra-OS touches is only its own folder and its two helpers, and Help removes it all. When both match, it says "The download matches what this repo publishes." and runs setup; when either doesn't, it says so in one line and changes nothing. To try again, run the same command again.
- **Reading it first.** If install.sh should be read before it runs, read it at its address in the command, as this README is read, with no command at all.
- **Hydra-OS's own setup.** It fetches Hydra-OS's own copy of Python and checks it against what its makers publish. Then it makes their Hydra-OS folder, readable only by them, adds Home, the Journal, Goals and Research to Claude Code for chats in that folder only, and starts the two helpers. It prints its steps, and at its very end it opens Home in their web browser. Their first goal comes next, in this chat, with no new chat to open. If a step stops it, it says why in one line and changes nothing.
- **The morning review isn't made here.** The first day asks them, and it's made only at their yes.

Nothing in it uses git, Apple's developer tools or the Mac's own Python. [TRANSPARENCY.md](TRANSPARENCY.md) has every detail.

## What's in it

- **Home:** your day and your goals on one page.
- **Goals:** what you're working toward, and how it's going.
- **Research:** it looks into your goals each Monday, and its finds show on Home.
- **The Journal:** how things are going, in your own words, with Claude's short read once there's enough.

More pages are on Home's Shop page, Wellbeing among them: your sleep, resting heart and workouts, from your iPhone's Health data. Nothing is for sale yet.

## Your data

Your records stay as files on your Mac, in `~/Hydra-OS`. There's no server of ours, and Hydra-OS sends nothing about you anywhere. TRANSPARENCY.md shows how each download is checked, and how to check it yourself.

## Remove it

Say "remove Hydra-OS" in a Hydra-OS chat. Claude asks first, then stops the helpers, takes Hydra-OS's pages out of Claude Code, and moves your Hydra-OS folder to the Trash whole, so you can take it back. Your Claude chats stay in Claude. TRANSPARENCY.md has the steps by hand.

Questions: see the [download page](https://mynamejoi.github.io/hydra-os/).

---

Hydra-OS uses Claude, an AI. Its answers can be wrong. Hydra-OS isn't affiliated with or endorsed by Anthropic.
