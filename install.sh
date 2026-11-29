#!/bin/sh
# Install the skills in this pack into every coding agent present on this machine (macOS / Linux).
#
#   ./install.sh                 all skills -> Claude Code, Codex, Grok, Cursor (opencode reads Claude's folder)
#   ./install.sh context-handoff-adr        just one skill
#   ./install.sh --compaction    also wire the ADR handoff into Claude Code's and Codex's own compaction
#
# Antigravity is skipped on purpose: it ships its own handoff in its harness.
# Re-running is safe: old skill folders move to ~/.skill-backups/, config files are backed up before they change.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
COMPACT=0; SKILLS=""
for a in "$@"; do
  case "$a" in
    --compaction) COMPACT=1 ;;
    -h|--help) sed -n '2,9p' "$0"; exit 0 ;;
    *) SKILLS="$SKILLS $a" ;;
  esac
done
# (if/fi, not `[ ] && printf`: a trailing folder without SKILL.md, e.g. programming/, must not end the loop with
#  status 1, which `set -e` would turn into a silent exit before anything is installed)
[ -n "$SKILLS" ] || SKILLS=$(cd "$HERE" && for d in */; do if [ -f "$d/SKILL.md" ]; then printf '%s ' "${d%/}"; fi; done)
BACKUP="$HOME/.skill-backups/$(date +%Y%m%d%H%M%S)"   # outside every skills folder, so no agent loads a stale copy

installed=0
for target in "$HOME/.claude/skills" "$HOME/.codex/skills" "$HOME/.grok/skills" "$HOME/.cursor/skills"; do
  [ -d "$(dirname "$target")" ] || continue            # that agent is not installed here
  mkdir -p "$target"
  for s in $SKILLS; do
    [ -f "$HERE/$s/SKILL.md" ] || { echo "skip $s: no SKILL.md"; continue; }
    if [ -e "${target:?}/$s" ]; then                     # keep the old copy instead of deleting it
      agent=$(basename "$(dirname "$target")"); mkdir -p "$BACKUP/$agent"
      dest="$BACKUP/$agent/$s"; i=1
      while [ -e "$dest" ]; do dest="$BACKUP/$agent/$s-$i"; i=$((i + 1)); done   # same-second re-run
      mv "$target/$s" "$dest"; echo "backed up existing $s to $dest"
    fi
    cp -R "$HERE/$s" "$target/$s"
    find "$target/$s" -name __pycache__ -prune -exec rm -rf {} +
    echo "installed $s -> $target"; installed=$((installed + 1))
  done
done
[ "$installed" -gt 0 ] || echo "no supported agent folders found (~/.claude ~/.codex ~/.grok ~/.cursor)"

if [ "$COMPACT" = 1 ]; then
  ADR="$HERE/context-handoff-adr"
  # Claude Code: its compactor follows a "Compact Instructions" section in CLAUDE.md (any heading level, any case)
  if [ -d "$HOME/.claude" ]; then
    md="$HOME/.claude/CLAUDE.md"; new="$ADR/claude-compact-instructions.md"; stamp=$(date +%Y%m%d%H%M%S)
    if [ -f "$md" ] && grep -qi '^#\{1,6\} *compact instructions' "$md"; then
      if grep -q 'context-handoff-adr skill' "$md" && ! grep -qF "$(sed -n 3p "$new")" "$md"; then
        # our section from an older version: replace it (up to the next level 1-2 heading), keep everything else
        cp "$md" "$md.bak.$stamp"
        awk -v f="$new" 'tolower($0) ~ /^#+ *compact instructions/ {skip=1; while ((getline l < f) > 0) print l; next}
             skip && /^##? / {skip=0} !skip' "$md.bak.$stamp" > "$md"
        echo "Claude Code: updated the ADR Compact Instructions in $md (old copy: $md.bak.$stamp)"
      else
        echo "Claude Code: Compact Instructions already present in $md (left as is)"
      fi
    else
      if [ -f "$md" ]; then                        # test before writing: `>>` creates the file first
        cp "$md" "$md.bak.$stamp"; printf '\n' >> "$md"
      fi
      cat "$new" >> "$md"
      echo "Claude Code: added Compact Instructions to $md"
    fi
  fi
  # Codex: experimental_compact_prompt_file replaces its compaction prompt with the ADR prompt
  if [ -f "$HOME/.codex/config.toml" ]; then
    prompt="$HOME/.codex/adr-compact-prompt.md"
    # extract the ```text block and fill the placeholders (fixed 6500 = about the Codex profile's cap for a 200K-token history; edit to taste)
    awk '/^```text/{on=1; next} /^```/{on=0} on' "$ADR/compaction-prompt.md" \
      | sed -e 's/{budget}/6500/' -e 's/{chars}/26000/' -e 's/{history}/?/' -e 's/{count}/?/' -e 's/{n}/?/' > "$prompt"
    cfg="$HOME/.codex/config.toml"; cp "$cfg" "$cfg.bak.$(date +%Y%m%d%H%M%S)"
    grep -v '^experimental_compact_prompt_file' "$cfg" > "$cfg.tmp" || true
    { printf 'experimental_compact_prompt_file = "%s"\n' "$prompt"; cat "$cfg.tmp"; } > "$cfg"; rm -f "$cfg.tmp"
    echo "Codex: compaction prompt -> $prompt (set in $cfg)"
  fi
fi
