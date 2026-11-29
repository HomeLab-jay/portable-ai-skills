#!/bin/sh
# Install the skills in this pack into every coding agent present on this machine (macOS / Linux).
#
#   ./install.sh                 all skills -> Claude Code, Codex, Grok, Cursor (opencode reads Claude's folder)
#   ./install.sh context-handoff-adr        just one skill
#   ./install.sh --compaction    also wire the ADR handoff into Claude Code's and Codex's own compaction
#
# Antigravity is skipped on purpose: it ships its own handoff in its harness.
# Re-running is safe: each skill folder is replaced, config files are backed up before they change.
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
[ -n "$SKILLS" ] || SKILLS=$(cd "$HERE" && for d in */; do [ -f "$d/SKILL.md" ] && printf '%s ' "${d%/}"; done)

installed=0
for target in "$HOME/.claude/skills" "$HOME/.codex/skills" "$HOME/.grok/skills" "$HOME/.cursor/skills"; do
  [ -d "$(dirname "$target")" ] || continue            # that agent is not installed here
  mkdir -p "$target"
  for s in $SKILLS; do
    [ -f "$HERE/$s/SKILL.md" ] || { echo "skip $s: no SKILL.md"; continue; }
    if [ -e "${target:?}/$s" ]; then                     # keep the old copy instead of deleting it
      mv "$target/$s" "$target/.$s.bak.$(date +%Y%m%d%H%M%S)"; echo "backed up existing $s in $target"
    fi
    cp -R "$HERE/$s" "$target/$s"
    find "$target/$s" -name __pycache__ -prune -exec rm -rf {} +
    echo "installed $s -> $target"; installed=$((installed + 1))
  done
done
[ "$installed" -gt 0 ] || echo "no supported agent folders found (~/.claude ~/.codex ~/.grok ~/.cursor)"

if [ "$COMPACT" = 1 ]; then
  ADR="$HERE/context-handoff-adr"
  # Claude Code: its compactor follows a "## Compact Instructions" section in ~/.claude/CLAUDE.md
  if [ -d "$HOME/.claude" ]; then
    md="$HOME/.claude/CLAUDE.md"
    if [ -f "$md" ] && grep -q '^## Compact Instructions' "$md"; then
      echo "Claude Code: Compact Instructions already present in $md (left as is)"
    else
      [ -f "$md" ] && cp "$md" "$md.bak.$(date +%Y%m%d%H%M%S)"
      { [ -f "$md" ] && printf '\n'; cat "$ADR/claude-compact-instructions.md"; } >> "$md"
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
