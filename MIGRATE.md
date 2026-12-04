# Move JT's agents into this plugin

Instructions for Claude Code, run once on JT's PC from inside this repository.

The agent files in `plugins/jt-agents/agents/` were written without seeing
JT's current agents. JT's own prompts are the source of truth. This merges
them in.

## Ground rules

- Before changing anything, copy `~/.claude/agents/` and `~/.claude/skills/`
  (on Windows, under `%USERPROFILE%\.claude\`) to
  `~/.claude/backup-YYYY-MM-DD/`, using today's date.
- If one of JT's four agents (owl, vicki, mouse, rydia) is missing from
  `~/.claude/agents/`, keep the plugin's version and say so in the summary.
- Do not delete anything from `~/.claude/` until step 4, and only with JT's
  yes.

## Step 1: Merge each agent's prompt

For each agent, open JT's file in `~/.claude/agents/` (find it by the `name`
in its frontmatter, ignoring case) and the plugin's file in
`plugins/jt-agents/agents/`.

- **Prompt body:** replace the plugin file's role section (everything above
  `## Memory`) with JT's prompt body, word for word. Keep the plugin's
  `## Memory` section and topic list after it. If JT's prompt already has a
  memory section, merge the two and keep JT's wording where they overlap.
- **Keep from the plugin file:** `model`, `effort`, `memory` and `skills`.
- **Keep from JT's file:** `description` and `tools`.
- **Drop:** `hooks`, `mcpServers` and `permissionMode`. Plugin agents ignore
  these. List any that were present in the summary, with their values, so JT
  can move them into project settings.

## Step 2: Create the prop-pipeline skill

Skip this step if `plugins/jt-agents/skills/prop-pipeline/SKILL.md` already
has a section called "0. Find the kit and its Python". That is the working
pipeline with its toolkit (v1.2.0 onward); do not overwrite it.

Read Rydia's prompt body from JT's file.

- If it contains the step-by-step prop-building procedure (Blender build
  through to packing for Unity), move that procedure into
  `plugins/jt-agents/skills/prop-pipeline/SKILL.md`, word for word. Do not
  rewrite, reorder or improve the steps. Use this frontmatter:

  ```yaml
  name: prop-pipeline
  description: JT's procedural prop-building process for Blender-built game assets packed for Unity. Use when building, exporting or packing a 3D prop.
  ```

  Remove the procedure from Rydia's agent body, keeping her role, when she
  acts, how she reports, and the line about the `jt-agents:prop-pipeline`
  skill.
- If there is no clear procedure, leave Rydia's body as merged, remove
  `prop-pipeline` from her `skills` list, and say so in the summary.

## Step 3: Bring over existing memory

If `~/.claude/agent-memory/<agent>/` exists for any of the four, list its
files in the summary. Do not copy them into this repository: memory is now
per project, under each project's `.claude/agent-memory/<agent>/`. JT decides
which notes go to which project.

## Step 4: Validate, install and switch over

1. Run `claude plugin validate .` and fix anything it reports.
2. From the folder that contains this repository, run
   `claude plugin marketplace add ./jt-agents`, then
   `claude plugin install jt-agents@jt-workshop`. (A bare `.` is rejected as a
   source; the path must start with `./`.)
3. Give JT the summary from steps 1 to 3.
4. Ask JT whether to remove the old copies from `~/.claude/agents/`. Until they
   are removed, both copies load locally. Remove them only on a yes.
5. Commit and push this repository.
