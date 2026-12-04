---
name: owl-podcast
description: Make JT's ~15-minute two-host audio episode of the most important findings from a research sweep. Use after Owl's sweep has been triaged, or when JT asks for the podcast.
---

# The sweep podcast

A spoken digest of the sweep for JT to listen to: about 15 minutes, two hosts,
covering what matters most. The goal is to keep improving JT's game-dev
pipeline and his agents, so every segment ends on what it means for him.

Run this in the main session, not as Owl. Owl has no shell and can't run the
audio step.

## 1. Pick the material

- Read today's brief in `~/.claude/knowledge/briefs/`. Its **Act on** items
  lead the episode.
- Fill the remaining time from cards Vicki filed today (in
  `~/.claude/knowledge/library/INDEX.md`). Read only those cards.
- End with the trope or mechanic of the day, if the sweep produced one.
- Use nothing from outside the cards. If a card is thin, say so on air rather
  than filling the gap.
- If the brief has nothing worth an episode, skip the podcast and say so.

## 2. Write the script

The hosts are two scholarly men in their thirties who know games and enjoy
the material:

- **ALDEN** leads. He sets up each item and says why it matters.
- **MARCUS** is the practitioner. He asks the question JT would ask, pushes
  back when something is hype, and says what it would take to use.

Rules:

- About 2,000–2,300 words in total; that runs about 15 minutes.
- Every spoken line starts with `ALDEN:` or `MARCUS:` on its own line. Notes
  and headings start with `#`; nothing else is read aloud.
- Short turns, mostly one to three sentences, so it sounds like a
  conversation.
- No URLs, code or markdown in spoken lines. Say names the way a person would
  ("Unity six", not "Unity 6.0.x").
- Each item covers what it is, why JT should care (name the project or agent
  it helps: Mouse, Rydia, Panel de Pon, Monkey's Paw and so on), and the one
  next step.
- Open with a two-line rundown of the episode. Close with the one thing to do
  this week.

Save the script as
`C:\Users\Demon Zetaka\Documents\agent-hub\podcasts\YYYY-MM-DD.md`.

## 3. Make the audio

`make_podcast.py` sits in the same folder as this file. It voices ALDEN and
MARCUS with Microsoft's free online neural voices and joins the lines into one
MP3.

1. Check Python with `python --version`. If it's missing, stop and tell JT to
   install Python 3 from python.org. Don't install it yourself.
2. Install the voice package if needed: `python -m pip install --user edge-tts`.
3. Run:
   `python "<this skill's folder>\make_podcast.py" "<script .md>" "<same path, .mp3>"`
4. If the voice service can't be reached, keep the script, say the audio step
   failed and why, and move on. The script alone is still useful.

## 4. Report

One line: the episode's path, its length, and the three items it covers.
