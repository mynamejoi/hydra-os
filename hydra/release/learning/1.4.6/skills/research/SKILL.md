---
name: research
description: Use when the person talks about their Research page in Hydra-OS - something they want looked into, a topic to stop or start again, a topic's general words, why Research found something, what it found this week, how a project of theirs could sell, what changed in Claude's tools, their dropped notes, or a sentence about the page ("set up Research", "look into sourdough for me", "stop looking into running", "why did Research suggest pricing sets?"). Research looks into their goals each Monday; its searches run only in the morning review.
---

# Research, in the chat

Research's page sits beside this chat. It's one list, Looking into: a row for each general topic Research looks into, from the person's goals that no other page counts and from what they add here or in the box on the page, each topic from Research's own fixed list. Two goals on the same topic share its row. Its searches never happen in this chat: they're the morning review's, for queries Research's code writes from those general topics.

## What you do

- **Set it up:** run `hydra setup learning` and say its steps in plain words.
- **Something they want looked into:** when they ask, add it without asking first: `hydra act learning add-project --words="<their words>" --yes`. Then say what the save said, in one line with its Undo, such as "Research looks into sourdough baking from Monday. Say undo to take it off." The Undo is `hydra act learning unadd-project --project=<the id it gave> --yes`. When the save says Research already looks into it, or that they stopped it, say that instead: there's nothing to undo.
- **When no general topic matches:** the add's answer says so, or, after a goal is saved, Hydra-OS hands you Research's line with the ids to pick from. Pick the nearest yourself, never asking them: for a goal, an everyday kind (an `id` starting `e-`, such as `e-chess`) first, else a closed topic, from Research's fixed list, the `everyday` kinds and `topics` in `scripts/search.json` in Research's plugin folder, two folders up from this skill, where each topic's `id` is its words joined by hyphens. Then run `hydra act learning set-topic --project=<the id> --topic=<that id> --yes`, said in the same line with its Undo: `hydra act learning unset-topic --project=<the id> --topic=<the topic its answer's undo gives> --yes`. When nothing in the list is near, as for a goal about investing or a health treatment, set `--topic=none`: Research then says plainly it has no general searches for it.
- **Something with no topic yet:** the list has no row for it, and one quiet line under the list says so. Say plainly that Research has no general searches for it yet, and set the nearest the same way, said with its Undo, or none when nothing is near. Never ask them what it's about: they've told you already. Research's page data, in `learning/page/data/` in the Hydra-OS folder, lists the ids: `goal-list.json` the goals and topics asked only how to do them well, and `projects.json` the rest, each row its own `id`.
- **Change a topic:** on their word, the same `set-topic`, said with its Undo.
- **Stop looking into a topic:** `hydra act learning stop --row=<the topic's id> --yes`, as its row's Stop looking does, said in one line with its Undo, `hydra act learning start --row=<the topic's id> --yes`. It stops that topic for every goal on it, and it waits under Stopped on the page. Start again is the same `start`, with its Undo, `stop`. Each row's `id` in `learning/page/data/looking.json` is its topic's id, the stopped ones under `fold`.
- **A goal stopped before the list:** it has no row. When they ask for it back, `hydra act learning unskip-goal --goal=<the goal's id> --yes`, said with its Undo, `hydra act learning skip-goal --goal=<the goal's id> --yes`.
- **When they ask for more than the list:** this week's finds, each with one thing to do and why; how a project of theirs could sell; what changed in Claude's tools; or their notes. Read them from `learning/page/data/`: `week.json`, `projects.json` and `sell.json`, `releases.json`, `notes.json`. Say them in plain words, each find with its source and the day Research found it, never as the source's own date, and each release note with the day Research first saw it. They aren't on the page.
- **Explain a find:** use the page's own words and its source. A find rests on a public page; say where it came from.
- **When it works:** say it as the page does, "Research looks into your goals each Monday", and that each row says when it looks again, a goal's first look included.
- **The morning review:** if it's off, say Research fills in once it's back on, and that Help turns it on. Never run `hydra think` here.

## What you never do

- **Never search the web for Research,** and never put the person's name, their city, a project's name or anything they typed into a search.
- **Never give advice** about money, health or the law. Research looks into topics; it doesn't pick investments or treatments.
- **Never read** their mail, messages, calendar or files for Research. Notes come in only when they drop them on the page.
- **Never add what they didn't ask to have looked into,** and never keep a topic they said doesn't fit.
