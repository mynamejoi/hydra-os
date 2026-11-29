---
name: setup
description: Set up Hydra-OS on this Mac, in this chat, or pick its setup up again. Use when the person asks to set up Hydra-OS, or says "try again" after its setup stopped. Says what's about to happen, runs one self-contained command that checks the download, says in plain words what was checked, and moves the chat into their Hydra-OS folder with Home beside it.
---

# Set up Hydra-OS

1. **Their asking is their yes.** This person may be new to Claude and reads everything you write here, as you work too, so write all of it in everyday words they know, such as "the download", "your Hydra-OS folder" or "the morning review", rather than words such as checksum, signature, key, fingerprint, path, version, hook, task, plugin, scope, repo or projects, which are for when they ask. Whenever they ask about anything you checked or did, answer fully and plainly. TRANSPARENCY.md, published beside Hydra-OS's README, says everything Hydra-OS installs and does: show them anything they ask to see.
2. **Before anything else you do here, a check of your own included, a command or a look at a page,** write this line in the chat, so they read it before the app's card: "I'm setting up Hydra-OS on this Mac. The app may show a card asking permission. That's the app checking with you before I add anything. If it does, click Allow. Everything stays on this Mac." Then check whatever you like; each command of yours may bring its own card. The command below checks the download itself, so tell them what any check found, yours too, once it has run, in setup's one line about it; more is for when they ask.
3. **Run this one command, whole, as it is.** Keep it one command: a change of folder and a shell variable don't carry from one command to the next. To try again, run the same command again; it picks up where it was left. If they said no to the helpers, add `--helpers no` to its hydra-setup line.

```sh
claude_code="$(ps -o comm= -p $PPID)"
if [ "${claude_code##*/}" != claude ]; then
  echo "This didn't run from a chat in the Claude app's Code tab, so nothing was changed. Start a new chat there and paste the install line again."
else
  get="$(mktemp -d -t hydra-os)" && cd "$get" && from=https://raw.githubusercontent.com/mynamejoi/hydra-os/candidate &&
  { /usr/bin/curl -fsSL --proto '=https' -O "$from/catalog.json" -O "$from/catalog.json.sig" &&
    printf '%s\n' '-----BEGIN PUBLIC KEY-----' 'MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEDftLcdylOmR9zkw9faD4TsIB1nvQsT64WnVvsiY32R0TN/VDaS1pZegQumClEySA08LDiEiN1hqBZnp65slBmQ==' '-----END PUBLIC KEY-----' > key.pem &&
    /usr/bin/openssl base64 -d -A -in catalog.json.sig -out catalog.der &&
    /usr/bin/openssl dgst -sha256 -verify key.pem -signature catalog.der catalog.json >/dev/null 2>&1 &&
    zip="$(/usr/bin/plutil -extract core.zip raw -o - catalog.json)" &&
    sum="$(/usr/bin/plutil -extract core.sha256 raw -o - catalog.json)" &&
    /usr/bin/curl -fsSL --proto '=https' -o core.zip "$from/$zip" &&
    got="$(/usr/bin/openssl dgst -sha256 core.zip)" && [ "${got##* }" = "$sum" ] &&
    /usr/bin/ditto -x -k core.zip core && echo "The download is the real Hydra-OS." ||
    { echo "The download didn't match the real Hydra-OS, so nothing was changed."; false; }; } &&
  /bin/sh core/bin/hydra-setup --claude "$claude_code"
fi
```

   The command uses the Claude Code running this chat. It checks the download against Hydra-OS's own list, says "The download is the real Hydra-OS.", then runs Hydra-OS's own setup, which fetches and checks its own copy of Python, and prints "Adding your pages…" and "Starting them…" as it goes, then "Hydra-OS is set up." and what to do next. TRANSPARENCY.md has every detail. If a step stops it, it prints why in one line and changes nothing; tell them in your own words, and offer to try again. Never ask them to open Terminal or to type a command.

4. **The folder, then Home beside the chat.** Start your reply with this line, on its own, in these words: "I checked the download, and it's the real Hydra-OS." Keep the check to that line; more is for when they ask. Then write this line in the chat before you call the folder change, so they read it before the app's cards: "Installed. Now I'm moving this chat into your new Hydra-OS folder, so I can save things for you, and opening Home beside it. If the app asks, click Allow." Then move this chat into `~/Hydra-OS` with the Claude app's own folder change. Then open Home in the Browser pane by the address setup's last lines give, `http://localhost:<its port>`, in one tab: this chat hasn't moved yet in this turn, so open it by that address, never by a launch file. Then say, in these words: "Hydra-OS is open beside this chat. Press Show me around on the page. It takes a minute. I'll be here when you're done." If the app says the Browser pane is hidden, say instead, in these words: "Home is ready. Press Cmd+Shift+B to show it beside this chat. Press Show me around on the page. It takes a minute. I'll be here when you're done." From their next message until the first day is done, this chat leads it, moved or not: at each of their messages, whatever it says, "OK." included, that comes with no Hydra-OS first-session guidance of its own, run `~/Hydra-OS/hydra/bin/hydra first` and follow what it prints. Never tell them to open a new chat. Leave the morning review to the first day's steps, which make it from their Hydra-OS folder, so it runs there.

Home greets them by name, so never ask it. The rest of the first run follows from what they tell you next.
