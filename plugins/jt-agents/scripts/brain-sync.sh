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

# Files that must never go into the brain (passwords, keys, tokens).
is_secret() {
  case "$(basename "$1" | tr '[:upper:]' '[:lower:]')" in
    .env|.env.*|*.pem|*.key|*.pfx|*.p12|id_rsa*|id_ed25519*|*secret*|*token*|*credential*|*password*) return 0;;
  esac
  return 1
}

# merge_into SRC DST
# Copy every file in SRC into DST without losing anything on either side:
# a file DST lacks is copied; an identical one is skipped; one that differs is
# copied beside DST's as <name>.pc-<date>.<ext> for JT (or Vicki) to reconcile.
# Secrets are left out. Prints "<copied> <conflicts> <secrets>".
merge_into() {
  local src="$1" dst="$2" stamp copied=0 conflicts=0 secrets=0 f rel d alt
  stamp="$(date +%Y-%m-%d)"
  while IFS= read -r -d '' f; do
    rel="${f#"$src"/}"
    if is_secret "$f"; then secrets=$((secrets + 1)); continue; fi
    d="$dst/$rel"
    mkdir -p "$(dirname "$d")"
    if [ ! -e "$d" ]; then
      cp -p "$f" "$d" && copied=$((copied + 1))
    elif ! cmp -s "$f" "$d"; then
      case "$(basename "$d")" in
        *.*) alt="${d%.*}.pc-$stamp.${d##*.}" ;;
        *)   alt="$d.pc-$stamp" ;;
      esac
      cp -p "$f" "$alt" && conflicts=$((conflicts + 1))
    fi
  done < <(find "$src" -type f -print0 2>/dev/null)
  echo "$copied $conflicts $secrets"
}

# create_link LINK TARGET: make the symlink or junction. Returns non-zero on
# failure, and only succeeds if LINK really is a link afterwards.
create_link() {
  local link="$1" target="$2"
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
      >/dev/null 2>&1 || return 1
  else
    ln -s "$target" "$link" || return 1
  fi
  is_link "$link"
}

# make_link LINK TARGET
# Point LINK at TARGET. Already a link: left as is. Empty folder: replaced.
# A real folder with notes in it (an agent or a plugin update wrote there
# before the link existed, or the PC was never migrated): its notes are merged
# into the brain, the folder is backed up and renamed <name>.pre-brain-<time>,
# and the link takes its place. If the link cannot be made, the folder is put
# back exactly as it was. Turn this off with JT_BRAIN_AUTOMIGRATE=0.
make_link() {
  local link="$1" target="$2"
  if is_link "$link"; then
    return 0
  fi
  if [ -e "$link" ] && [ -z "$(ls -A "$link" 2>/dev/null)" ]; then
    # An empty real folder holds nothing to lose; replace it with the link.
    rmdir "$link" 2>/dev/null || { warn "could not replace empty folder $link"; return 0; }
  fi
  if [ ! -e "$link" ]; then
    create_link "$link" "$target" || warn "could not create link $link"
    return 0
  fi

  # A real folder with content.
  if [ "${JT_BRAIN_AUTOMIGRATE:-1}" = "0" ]; then
    warn "$link is a real folder, not linked to the brain (auto-migrate is off). Run BRAIN.md to migrate it."
    return 0
  fi
  local now backup moved result
  now="$(date +%Y%m%d-%H%M%S)"
  backup="$CLAUDE_DIR/backup-brain-$now/${link#"$CLAUDE_DIR"/}"
  mkdir -p "$(dirname "$backup")"
  if ! cp -a "$link" "$backup" 2>/dev/null; then
    warn "$link is a real folder; backup failed, so it was left alone."
    return 0
  fi
  mkdir -p "$target"
  result="$(merge_into "$link" "$target")"
  moved="$link.pre-brain-$now"
  if ! mv "$link" "$moved" 2>/dev/null; then
    warn "$link is a real folder and could not be renamed (in use?). Notes were merged into the brain; it will retry next session."
    return 0
  fi
  if create_link "$link" "$target"; then
    set -- $result
    say "migrated $link into the brain: $1 new, $2 conflict copies (.pc-*), $3 secret-looking files left out. Old folder: $moved"
    [ "$2" != "0" ] && warn "$2 notes differed between the PC folder and the brain; the PC versions are saved beside them as *.pc-$(date +%Y-%m-%d).* for reconciling."
  else
    # Undo: remove anything half-made and put the folder back.
    { is_link "$link" && rm -f "$link"; } 2>/dev/null
    rmdir "$link" 2>/dev/null
    mv "$moved" "$link" 2>/dev/null
    warn "could not link $link to the brain; the folder was restored. Merged notes are in the brain."
  fi
}

# check_links: one line saying which team paths are NOT links into the brain.
check_links() {
  local bad="" p
  for p in "$CLAUDE_DIR/knowledge" "$CLAUDE_DIR"/agent-memory/*; do
    [ -e "$p" ] || continue
    case "$p" in *.pre-brain-*) continue;; esac
    # Only the brain's own folders and the knowledge base count.
    if [ "$p" != "$CLAUDE_DIR/knowledge" ] && [ ! -d "$BRAIN_DIR/agent-memory/$(basename "$p")" ]; then continue; fi
    is_link "$p" || bad="$bad $(basename "$p")"
  done
  [ -n "$bad" ] && warn "still not linked to the brain:$bad"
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

  check_links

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
