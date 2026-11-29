# Install the skills in this pack into every coding agent present on this machine (Windows).
#
#   .\install.ps1                        all skills -> Claude Code, Codex, Grok, Cursor (opencode reads Claude's folder)
#   .\install.ps1 context-handoff-adr    just one skill
#   .\install.ps1 -Compaction            also wire the ADR handoff into Claude Code's and Codex's own compaction
#
# Antigravity is skipped on purpose: it ships its own handoff in its harness.
# Re-running is safe: each skill folder is replaced, config files are backed up before they change.
param([switch]$Compaction, [Parameter(ValueFromRemainingArguments = $true)][string[]]$Skills)
$ErrorActionPreference = "Stop"
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $Skills) { $Skills = Get-ChildItem $Here -Directory | Where-Object { Test-Path (Join-Path $_.FullName "SKILL.md") } | ForEach-Object Name }
$stamp = Get-Date -Format yyyyMMddHHmmss

$installed = 0
foreach ($target in "$HOME\.claude\skills", "$HOME\.codex\skills", "$HOME\.grok\skills", "$HOME\.cursor\skills") {
  if (-not (Test-Path (Split-Path $target))) { continue }          # that agent is not installed here
  New-Item -ItemType Directory -Force $target | Out-Null
  foreach ($s in $Skills) {
    $src = Join-Path $Here $s
    if (-not (Test-Path (Join-Path $src "SKILL.md"))) { "skip ${s}: no SKILL.md"; continue }
    $dst = Join-Path $target $s
    if (Test-Path $dst) { Move-Item $dst (Join-Path $target ".$s.bak.$stamp"); "backed up existing $s in $target" }
    Copy-Item $src $dst -Recurse
    Get-ChildItem $dst -Recurse -Directory -Filter __pycache__ | Remove-Item -Recurse -Force
    "installed $s -> $target"; $installed++
  }
}
if ($installed -eq 0) { "no supported agent folders found (.claude .codex .grok .cursor in $HOME)" }

if ($Compaction) {
  $adr = Join-Path $Here "context-handoff-adr"
  # Claude Code: its compactor follows a "## Compact Instructions" section in ~/.claude/CLAUDE.md
  if (Test-Path "$HOME\.claude") {
    $md = "$HOME\.claude\CLAUDE.md"
    if ((Test-Path $md) -and (Select-String -Path $md -Pattern '^## Compact Instructions' -Quiet)) {
      "Claude Code: Compact Instructions already present in $md (left as is)"
    } else {
      if (Test-Path $md) { Copy-Item $md "$md.bak.$stamp"; Add-Content $md "" }
      Get-Content (Join-Path $adr "claude-compact-instructions.md") | Add-Content $md
      "Claude Code: added Compact Instructions to $md"
    }
  }
  # Codex: experimental_compact_prompt_file replaces its compaction prompt with the ADR prompt
  $cfg = "$HOME\.codex\config.toml"
  if (Test-Path $cfg) {
    $prompt = "$HOME\.codex\adr-compact-prompt.md"
    $text = Get-Content (Join-Path $adr "compaction-prompt.md") -Raw
    $block = [regex]::Match($text, '(?s)```text\r?\n(.*?)\r?\n```').Groups[1].Value
    $block = $block.Replace("{budget}", "6500").Replace("{chars}", "26000").Replace("{history}", "?").Replace("{count}", "?").Replace("{n}", "?")
    [IO.File]::WriteAllText($prompt, $block)
    Copy-Item $cfg "$cfg.bak.$stamp"
    $lines = Get-Content $cfg | Where-Object { $_ -notmatch '^experimental_compact_prompt_file' }
    $key = "experimental_compact_prompt_file = '" + $prompt + "'"       # TOML literal string: backslashes kept
    [IO.File]::WriteAllLines($cfg, @($key) + $lines)
    "Codex: compaction prompt -> $prompt (set in $cfg)"
  }
}
