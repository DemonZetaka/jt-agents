#!/usr/bin/env bash
# =============================================================================
# brain-sync.sh — keeps the agents' knowledge base and memory in JT's private
# "brain" repo (github.com/DemonZetaka/jt-agents-brain), so Owl, Vicki, Mouse
# and Rydia have the same knowledge and memory on the PC and in cloud sessions.
#
# Run by the plugin's hooks (hooks/hooks.json):
#   brain-sync.sh pull   SessionStart: clone or update the brain, then make
#                        sure ~/.claude/knowledge and each agent's memory
#                        folder point into it.
#   brain-sync.sh push   Stop / SessionEnd: if anything in the brain changed,
#                        commit it and push it.
#
# How the linking works: the agents keep reading and writing the paths they
# always used (~/.claude/knowledge, ~/.claude/agent-memory/<agent>/). Those
# paths become links into the brain clone (a symlink on Linux/macOS, a
# directory junction on Windows), so every note an agent writes lands inside
# the git repo without the agents knowing anything changed.
#
# Safety rules:
#   - It never deletes or overwrites a real folder. If ~/.claude/knowledge is
#     still a normal folder (a PC that has not run BRAIN.md yet), it leaves it
#     alone and says so.
#   - It never fails the session: every path ends in exit 0, and problems are
#     reported as one line that Claude sees at session start.
#
# Settings (environment variables, all optional):
#   JT_BRAIN_REPO   clone URL   (default: the private jt-agents-brain repo)
#   JT_BRAIN_DIR    clone path  (default: ~/jt-agents-brain)
#   JT_BRAIN_OFF=1  do nothing  (escape hatch)
# =============================================================================

MODE="${1:-pull}"
[ "${JT_BRAIN_OFF:-0}" = "1" ] && exit 0

BRAIN_REPO="${JT_BRAIN_REPO:-https://github.com/DemonZetaka/jt-agents-brain}"
BRAIN_DIR="${JT_BRAIN_DIR:-$HOME/jt-agents-brain}"
# Claude Code's own folder; CLAUDE_CONFIG_DIR overrides it when set.
CLAUDE_DIR="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"

# One-line status for Claude. SessionStart hook stdout is added to the
# session's context, so the main session knows whether the brain loaded.
say()  { echo "jt-brain: $*"; }
# Problems go to stdout too (stderr from a hook is only shown in debug mode),
# prefixed so they are easy to spot.
warn() { echo "jt-brain WARNING: $*"; }

# Git with an identity even on a fresh cloud machine (no global user.name),
# and with no interactive prompt that could hang a hook.
g() {
  GIT_TERMINAL_PROMPT=0 git -C "$BRAIN_DIR" \
    -c user.name="${GIT_AUTHOR_NAME:-JT agents}" \
    -c user.email="${GIT_AUTHOR_EMAIL:-jt-agents@users.noreply.github.com}" \
    "$@"
}

# True on Windows shells (Git Bash / MSYS / Cygwin), where symlinks need admin
# rights but directory junctions do not.
is_windows() {
  case "$(uname -s 2>/dev/null)" in MINGW*|MSYS*|CYGWIN*) return 0;; esac
  return 1
}

# True if PATH is a symlink or a Windows junction (Git Bash's -L sees both).
is_link() { [ -L "$1" ]; }

# make_link LINK TARGET
# Point LINK at TARGET, unless LINK is already a link (left as is) or a real
# folder (never touched: that is BRAIN.md's job, with JT watching).
make_link() {
  local link="$1" target="$2"
  if is_link "$link"; then
    return 0
  fi
  if [ -e "$link" ]; then
    # A real folder with content: the PC before migration. Leave it.
    if [ -n "$(ls -A "$link" 2>/dev/null)" ]; then
      warn "$link is a real folder, not linked to the brain. Run BRAIN.md on this machine to migrate it."
      return 0
    fi
    # An empty real folder holds nothing to lose; replace it with the link.
    rmdir "$link" 2>/dev/null || { warn "could not replace empty folder $link"; return 0; }
  fi
  mkdir -p "$(dirname "$link")" "$target"
  if is_windows; then
    # A junction needs Windows-style paths; cygpath converts the Git Bash ones.
    # Not `cmd //c mklink /J`: MSYS re-quotes its arguments for cmd, so a path
    # with a space (C:\Users\Demon Zetaka) reaches mklink as an invalid switch.
    # PowerShell gets each path as a single-quoted literal instead; a ' inside
    # a path is doubled, which is how PowerShell escapes it.
    local wlink wtarget
    wlink="$(cygpath -w "$link" | sed "s/'/''/g")"
    wtarget="$(cygpath -w "$target" | sed "s/'/''/g")"
    powershell.exe -NoProfile -NonInteractive -Command \
      "\$ErrorActionPreference = 'Stop'; New-Item -ItemType Junction -Path '$wlink' -Target '$wtarget' | Out-Null" \
      >/dev/null 2>&1 \
      || warn "could not create junction $link"
  else
    ln -s "$target" "$link" || warn "could not create link $link"
  fi
}

do_pull() {
  command -v git >/dev/null 2>&1 || { warn "git not found; brain not loaded"; exit 0; }

  if [ ! -d "$BRAIN_DIR/.git" ]; then
    # First run on this machine: clone. In a cloud session this only works if
    # the private brain repo is attached to the session / environment.
    if ! GIT_TERMINAL_PROMPT=0 git clone --quiet "$BRAIN_REPO" "$BRAIN_DIR" 2>/dev/null; then
      warn "could not clone $BRAIN_REPO (no access from this session?). Agents run without knowledge base or memory."
      exit 0
    fi
  else
    # Update. --autostash keeps any uncommitted notes from a crashed session.
    if ! g pull --quiet --rebase --autostash 2>/dev/null; then
      g rebase --abort >/dev/null 2>&1
      warn "could not update the brain (offline or a merge conflict in $BRAIN_DIR). Using the local copy."
    fi
  fi

  # The knowledge base.
  make_link "$CLAUDE_DIR/knowledge" "$BRAIN_DIR/knowledge"

  # One link per agent memory folder found in the brain, so other subagents'
  # memory (not JT's team) stays out of the repo.
  mkdir -p "$CLAUDE_DIR/agent-memory"
  for dir in "$BRAIN_DIR"/agent-memory/*/; do
    [ -d "$dir" ] || continue
    name="$(basename "$dir")"
    make_link "$CLAUDE_DIR/agent-memory/$name" "$BRAIN_DIR/agent-memory/$name"
  done

  say "brain synced from $BRAIN_DIR (knowledge base + agent memory for: $(ls "$BRAIN_DIR/agent-memory" 2>/dev/null | tr '\n' ' '))"
}

do_push() {
  [ -d "$BRAIN_DIR/.git" ] || exit 0
  # Nothing changed: the common case at the end of every turn, and cheap.
  [ -z "$(g status --porcelain 2>/dev/null)" ] && exit 0

  g add -A >/dev/null 2>&1
  g commit --quiet -m "brain: notes from $(hostname 2>/dev/null || echo session), $(date -u +%Y-%m-%dT%H:%MZ)" >/dev/null 2>&1

  # Take in anything another machine pushed meanwhile, then push. Memory files
  # are small markdown notes, so a real conflict is rare; if one happens, the
  # rebase is undone, the commit stays local, and the next push retries.
  if ! g pull --quiet --rebase 2>/dev/null; then
    g rebase --abort >/dev/null 2>&1
    warn "brain notes committed locally but not pushed: merge conflict in $BRAIN_DIR."
    exit 0
  fi
  g push --quiet 2>/dev/null || warn "brain notes committed locally but the push failed (offline or no write access)."
}

case "$MODE" in
  pull) do_pull ;;
  push) do_push ;;
  *)    warn "unknown mode '$MODE' (use pull or push)" ;;
esac
exit 0
