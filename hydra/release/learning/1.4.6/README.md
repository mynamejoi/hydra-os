# Research

Research looks into your goals each Monday: what's new, what you're missing, and how it could sell.

Research is a page in Hydra-OS. It runs on your Mac, inside your own Claude, and keeps everything it learns in a folder on your Mac.

## What it does

- **Looking into** is its page: one list, with a row for each topic it looks into, from your goals and anything you add. A goal's row says what's looked into, like "Beginner running plans", and a topic you added keeps your own words. Each row has the newest thing it found, with its source and the day Research found it, and when it looks again. Two goals on the same topic share one row, and its searches.
- **Each Monday,** your morning review runs a few web searches for three of those topics, the ones looked into longest ago, so each gets its turn, and Claude writes up to six finds from what comes back, each with the page it came from.
- **Add a topic** in the box at the top of the list, or tell Claude in the chat. **Stop looking** takes a topic off and keeps it under Stopped, with Start again.
- **Ask Claude for more:** this week's finds with one thing to do for each, how a project of yours could sell, what changed in Claude's tools, and your notes. They're kept on your Mac, off the page.
- **Every morning,** Research reads the public release notes for Claude Code, the Claude app, the Claude API and the plugin marketplace, so Claude can tell you what changed in Claude's tools.
- **Your own notes,** dropped on the page as text files, back what the searches find.

## What leaves your Mac

- **The Monday searches,** run with Claude's own web search during your morning review. Research searches in general words, like "beginner running plan". It never searches your name, where you live, or anything that identifies you. Research writes each search in code from its own list of general phrases and the month, and Hydra-OS checks each one again before it runs. Each goal, and each topic you add, is matched to its phrases on your Mac, or Claude picks the closest in your chat when none matches. The morning review sees only the general topics.
- **Plain requests for the public release-note pages** listed in `allow.json`, with no sign-in and nothing of yours in them.

Nothing else is sent anywhere. Your notes, what you add and the finds stay on your Mac.

## What it never does

- It never reads your mail, messages, calendar, contacts or any file you didn't drop on its page.
- It never sends a message or posts anything.
- It never gives advice about money, health or the law.
- Its daily run never starts Claude. Only the Monday step of your morning review uses Claude, under your own account.

## How much of your Claude plan it uses

Its Monday review uses some of your Claude plan, and so does its first scout, at the first morning review after it has one of your goals or a topic you added. Other mornings use none, unless Monday's searches couldn't run; then the next morning tries once more.

## Where its files live

In `~/Hydra-OS/learning/` on your Mac: what you added, the finds of the last twelve weeks, your notes and the release notes it has read. Nothing is kept on a server.

## Setting it up

Research comes with Hydra-OS, free, beside Home and Goals. There's nothing to buy or set up: Research looks into your goals each Monday, and anything you add on its page or tell Claude to look into. [SETUP.md](SETUP.md) says what it uses.

## Removing it

Tell Claude to remove Research from Hydra-OS. Its folder stays until you delete it.

## What's changed

See [CHANGELOG.md](CHANGELOG.md).
