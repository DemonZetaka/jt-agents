# jt-agents

JT's agent team as a Claude Code plugin, so it loads on the PC and in cloud
sessions.

| Agent | Role | Model | Effort |
|:--|:--|:--|:--|
| `jt-agents:owl` | Scout and architect | claude-opus-5-6 | low |
| `jt-agents:vicki` | Librarian and canon keeper | claude-opus-5-6 | medium |
| `jt-agents:mouse` | Coder | claude-opus-5-6 | high |
| `jt-agents:rydia` | 3D prop builder | claude-opus-5-6 | high |

Skills: `jt-agents:jt-code-style` (preloaded into Mouse),
`jt-agents:prop-pipeline` (preloaded into Rydia) and
`jt-agents:vicki-remember-this` (preloaded into Vicki: open a message with
"Vicki please remember this." to file Chronomancer canon as Book or Game). The prop-pipeline skill
carries Rydia's toolkit in `skills/prop-pipeline/kit/`: the mesh, texture and
page libraries, the Unity pipeline, a commented template builder and the
finished builders for earlier props.

## Set up

Install on any machine (Claude Code 2.1.275 or later):

```
/plugin install jt-agents --marketplace DemonZetaka/jt-agents
```

Optional: `neon-usage`, a spacecraft-style usage console above the prompt, with a
button for each agent to propose a task (needs `jt-agents` installed for the
buttons to launch work):

```
/plugin install neon-usage --marketplace DemonZetaka/jt-agents
```

Skip this on a machine that already has it in `~/.claude/skills/neon-usage`.

First-time migration from older agent files:

1. Push this folder to GitHub as `jt-agents`.
2. On the PC, open Claude Code in this folder and say:
   "Read MIGRATE.md and follow it."
3. In each project you want the team in, add the contents of
   `examples/project-settings.json` to the project's `.claude/settings.json`,
   and commit it. Cloud
   sessions on that project then install the plugin when they start.

## Knowledge and memory: the brain repo

The knowledge base (`~/.claude/knowledge`) and all four agents' memory
(`~/.claude/agent-memory/<agent>/`) live in JT's **private** repo
`DemonZetaka/jt-agents-brain`, so the agents have them on the PC and in
cloud sessions. This public repo holds only the sync code, never the notes.

The plugin's hooks (`plugins/jt-agents/hooks/hooks.json`) run
`scripts/brain-sync.sh`:

- **Session start:** clone or update the brain at `~/jt-agents-brain`, then
  make `~/.claude/knowledge` and each agent's memory folder links into it
  (a junction on Windows). If one of those paths is still a normal folder
  with notes in it, the script migrates it on the spot: backs it up to
  `~/.claude/backup-brain-<time>/`, merges its notes into the brain (a note
  that differs from the brain's copy is kept beside it as `*.pc-<date>.*`,
  and secret-looking files are left out), renames the folder
  `<name>.pre-brain-<time>` and puts the link in its place. If the link cannot
  be made, the folder is put back as it was. Then it checks every team path
  and prints a `WARNING` line for any that is still not linked. Set
  `JT_BRAIN_AUTOMIGRATE=0` to get the old warn-only behaviour.
- **End of every turn and session end:** if anything in the brain changed,
  commit and push it.

All four agents use `memory: user`. Mouse and Rydia keep per-project notes
under `projects/<project>/` in their memory folder, because the game projects
stay off GitHub and project-scoped memory could never reach the cloud.

Setting it up:

- **PC:** nothing to do. The next Claude Code session migrates and links
  the folders by itself. `BRAIN.md` is still there for a hands-on migration
  (for example, Mouse's and Rydia's old per-project memory).
- **Cloud sessions:** the private brain repo must be reachable from the
  session (add it to the session's or environment's repositories). If it is
  not, the start-up line says so and the agents run without it.
- Turn the sync off for a session with `JT_BRAIN_OFF=1`.

## Limits in the cloud

- Plugin agents ignore `hooks`, `mcpServers` and `permissionMode`. Put MCP
  servers and hooks in project settings instead.
- The Blender MCP server and the Unity CLI (which Mouse now prefers over a
  Unity MCP server) run on the PC, so Rydia and Mouse lose them in cloud
  sessions. Rydia still builds there: her toolkit runs Blender
  headless as a Python module (Python 3.11, `bpy==4.2.0`), which she installs
  at the start of a cloud session. She cannot open Unity from the cloud.

## Changing an agent

Edit the file under `plugins/jt-agents/`, raise `version` in
`plugins/jt-agents/.claude-plugin/plugin.json`, then commit and push.
Installed copies stay on the old version until the version changes.

## Optional: Unity's official plugin

Unity ships skills for Claude Code written by its own teams (UI Toolkit,
Render Graph review, 2D, localization and more). They sit alongside Mouse;
`jt-code-style` stays the authority on style. Inside Claude Code:

```
/plugin marketplace add Unity-Technologies/unity-agent-plugin
/plugin install unity@unity-agent-plugin
```

Mouse drives the open Editor through the Unity CLI and the
`com.unity.pipeline` package (`unity command eval`). The Unity Hub installs
the CLI; add the Pipeline package to each project.

## Keeping the team cheap

- `claude plugin details jt-agents` shows how many tokens the plugin adds to
  every session (its agent and skill descriptions). Short descriptions keep it
  low.
- `/skill-doctor` lists skills that are loaded but never used.
- `/usage` shows what share of your usage each subagent and plugin takes.
- `claude plugin eval jt-agents@jt-workshop` runs test prompts with and
  without the plugin, so you can check an upgrade actually helps.
