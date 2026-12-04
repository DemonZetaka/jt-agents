# jt-agents

JT's agent team as a Claude Code plugin, so it loads on the PC and in cloud
sessions.

| Agent | Role | Model | Effort |
|:--|:--|:--|:--|
| `jt-agents:owl` | Scout and architect | haiku | low |
| `jt-agents:vicki` | Librarian and canon keeper | sonnet | medium |
| `jt-agents:mouse` | Coder | opus | high |
| `jt-agents:rydia` | 3D prop builder | sonnet | high |

Skills: `jt-agents:jt-code-style` (preloaded into Mouse). `jt-agents:prop-pipeline`
is created from Rydia's current prompt by `MIGRATE.md`.

## Set up

1. Push this folder to GitHub as `jt-agents`.
2. On the PC, open Claude Code in this folder and say:
   "Read MIGRATE.md and follow it."
3. In each project you want the team in, add the contents of
   `examples/project-settings.json` to the project's `.claude/settings.json`,
   with your GitHub name in place of `YOUR-GITHUB-NAME`, and commit it. Cloud
   sessions on that project then install the plugin when they start.

## Memory

All four agents use `memory: project`, so their notes live in each project at
`.claude/agent-memory/<agent>/` and travel with the repository. In cloud
sessions the agents are told to commit and push their notes before finishing.

## Limits in the cloud

- Plugin agents ignore `hooks`, `mcpServers` and `permissionMode`. Put MCP
  servers and hooks in project settings instead.
- The Blender and Unity MCP servers run on the PC, so Rydia and Mouse lose them
  in cloud sessions.

## Changing an agent

Edit the file under `plugins/jt-agents/`, raise `version` in
`plugins/jt-agents/.claude-plugin/plugin.json`, then commit and push.
Installed copies stay on the old version until the version changes.
