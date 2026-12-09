# Move the knowledge base and agent memory into the brain repo

> Since plugin 1.8.0 the session-start hook does steps 4 and 5 by itself for
> `~/.claude/knowledge` and each agent memory folder. Use this file only for
> a hands-on migration, such as Mouse's and Rydia's old per-project memory.

Instructions for Claude Code, run once on JT's PC (Windows) from inside this
repository. Afterwards the PC and every cloud session share one knowledge base
and one memory per agent, kept in JT's private repo
`DemonZetaka/jt-agents-brain`.

What changes: `~/.claude/knowledge` and `~/.claude/agent-memory/<agent>/`
stop being normal folders and become junctions into a clone of the brain repo
at `~/jt-agents-brain`. The agents keep using the same paths. The plugin's
hooks pull at session start and push at the end of each turn.

## Ground rules

- **Merge, never overwrite.** The brain already holds notes written in cloud
  sessions (first ones on 2026-12-04). Both sides' notes must survive.
- Before changing anything, copy `~/.claude/knowledge` and
  `~/.claude/agent-memory` (on Windows, under `%USERPROFILE%\.claude\`) to
  `~/.claude/backup-brain-YYYY-MM-DD/`, using today's date. Check the copy's
  file count matches before going on.
- Never put passwords, keys or tokens in the brain. If you find any in the
  knowledge base or memory, leave them out and tell JT.
- Delete nothing. Originals are renamed, and removed only on JT's yes in
  step 6.
- The Genesiels canon (`Documents\CANON_GENESIELS`) is out of scope. Do not
  move it.

## Step 1: Tools and plugin version

1. Check `git --version` and `bash --version` work from the shell Claude Code
   uses for hooks (Git for Windows provides both). If `bash` is missing, stop
   and tell JT: the hooks need it.
2. Update the plugin so it has the brain hooks (version 1.7.0 or later):
   `claude plugin marketplace update jt-workshop`, then
   `claude plugin update jt-agents@jt-workshop`. Confirm the installed version.
   If those commands are not available in this Claude Code version, reinstall
   with `/plugin install jt-agents --marketplace DemonZetaka/jt-agents`.

## Step 2: Clone the brain

Clone `https://github.com/DemonZetaka/jt-agents-brain` to
`%USERPROFILE%\jt-agents-brain` (in Git Bash, `~/jt-agents-brain`). It is
private: if Git Credential Manager opens a GitHub sign-in, let JT complete it.
If `~/jt-agents-brain` already exists (a hook got there first), run
`git pull` in it instead.

## Step 3: Find the real memory folder names

Plugin agents may store user memory under a name other than the bare agent
name. List `~/.claude/agent-memory/`. If the team's folders are named
differently (for example `jt-agents-mouse`), rename the brain's
`agent-memory/<agent>/` folders to the names Claude Code actually uses, so
the hook links the right paths. Say in the summary which names you found.

## Step 4: Merge into the brain

Work inside `~/jt-agents-brain`.

1. **Knowledge base.** Copy everything in `~/.claude/knowledge/` into
   `knowledge/`, keeping the same layout (`preferences.md`, `topics.md`,
   `inbox/`, `library/`, `library/INDEX.md`, `briefs/`, `seen-sources.txt`).
   Where a file exists on both sides with different content, merge it: keep
   every line from both, PC lines first, no duplicates. For `INDEX.md` and
   `seen-sources.txt`, merge line by line and keep the sort order. Remove the
   `.gitkeep` files from folders that now have content.
2. **Owl and Vicki** (user memory, `~/.claude/agent-memory/<agent>/`): copy
   into `agent-memory/<agent>/`, merging same-named files as above.
   `MEMORY.md` is an index: merge its entries into one list.
3. **Mouse and Rydia** used project memory until now, at
   `<project>/.claude/agent-memory/<agent>/`. Find those folders in JT's
   projects (search his user folder and drives a few levels deep, skipping
   `AppData`, `node_modules`, `Library` and `Temp`; known projects include the
   Panel de Pon clone, Monkey's Paw, Chronomancer Remake and TopDownShooter).
   For each one:
   - lessons that hold in any project (style corrections, tool gotchas,
     export settings, Blender quirks) go to the top-level file of the same
     name in `agent-memory/<agent>/`, merged;
   - notes about that project only (for example Mouse's `architecture.md`) go
     to `agent-memory/<agent>/projects/<project-name>/`, using a short
     lowercase name for the project;
   - add a line for each project folder to the agent's top-level `MEMORY.md`.
   Leave the project copies where they are for now.
4. Show JT a short list of what was merged and any file that had real
   differences on both sides, then commit
   (`brain: migrate PC knowledge and memory`) and push.

## Step 5: Switch the folders to junctions

1. Rename `~/.claude/knowledge` to `~/.claude/knowledge.pre-brain`, and each
   team memory folder `~/.claude/agent-memory/<agent>` to
   `<agent>.pre-brain`.
2. Run the hook by hand: `bash <installed plugin>/scripts/brain-sync.sh pull`
   (find the installed plugin folder under `~/.claude/plugins/`). It creates
   the junctions and prints one line. A `WARNING` line means something is
   still a real folder: fix it and run it again.
3. Check: `~/.claude/knowledge/preferences.md` and each
   `~/.claude/agent-memory/<agent>/MEMORY.md` open through the junction and
   show the merged content.
4. Start a new Claude Code session in any project. Its first context should
   include the `jt-brain: brain synced` line. Ask Vicki "what do we know
   about input-system?" or any topic in the library and confirm she answers
   from filed cards.

## Step 6: Tidy up, only with JT's yes

Ask JT whether to:

- delete the `.pre-brain` folders and `~/.claude/backup-brain-*`,
- delete the old `.claude/agent-memory/mouse` and `rydia` folders inside the
  projects (their notes are now in the brain).

Do each only on a yes.

## Summary for JT

Report in a few lines: the memory folder names found, how many knowledge
files and memory files went into the brain, every merge with real
differences on both sides, anything left out (secrets, unreadable files), and
whether the step 5 checks passed.
