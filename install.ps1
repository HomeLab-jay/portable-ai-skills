# Install the skills in this pack into every coding agent present on this machine (Windows).
#
#   .\install.ps1                        all skills -> Claude Code, Codex, Grok, Cursor (opencode reads Claude's folder)
#   .\install.ps1 context-handoff-adr    just one skill
#   .\install.ps1 -Compaction            also wire the ADR handoff into Claude Code's and Codex's own compaction
#
# Antigravity is skipped on purpose: it ships its own handoff in its harness.
# Re-running is safe: old skill folders move to ~/.skill-backups/, config files are backed up before they change.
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
    if (Test-Path $dst) {                       # keep the old copy outside every skills folder, so no agent loads it
      $bk = Join-Path "$HOME\.skill-backups\$stamp" (Split-Path (Split-Path $target) -Leaf)
      New-Item -ItemType Directory -Force $bk | Out-Null
      $dest = Join-Path $bk $s; $i = 1
      while (Test-Path $dest) { $dest = Join-Path $bk "$s-$i"; $i++ }     # same-second re-run
      Move-Item $dst $dest; "backed up existing $s to $dest"
    }
    Copy-Item $src $dst -Recurse
    Get-ChildItem $dst -Recurse -Directory -Filter __pycache__ | Remove-Item -Recurse -Force
    "installed $s -> $target"; $installed++
  }
}
if ($installed -eq 0) { "no supported agent folders found (.claude .codex .grok .cursor in $HOME)" }

if ($Compaction) {
  $adr = Join-Path $Here "context-handoff-adr"
  # Claude Code: its compactor follows a "Compact Instructions" section in CLAUDE.md (any heading level, any case)
  if (Test-Path "$HOME\.claude") {
    $md = "$HOME\.claude\CLAUDE.md"; $newFile = Join-Path $adr "claude-compact-instructions.md"
    $newLines = Get-Content $newFile
    $heading = '^#{1,6} *compact instructions'                      # Select-String / -match are case-insensitive
    if ((Test-Path $md) -and (Select-String -Path $md -Pattern $heading -Quiet)) {
      $old = Get-Content $md
      if (($old -match 'context-handoff-adr skill') -and -not ($old -contains $newLines[2])) {
        Copy-Item $md "$md.bak.$stamp"
        $out = @(); $skip = $false
        foreach ($l in $old) {
          if ($l -match $heading) { $out += $newLines; $skip = $true; continue }
          if ($skip -and $l -match '^##? ') { $skip = $false }
          if (-not $skip) { $out += $l }
        }
        Set-Content $md $out
        "Claude Code: updated the ADR Compact Instructions in $md (old copy: $md.bak.$stamp)"
      } else {
        "Claude Code: Compact Instructions already present in $md (left as is)"
      }
    } else {
      if (Test-Path $md) { Copy-Item $md "$md.bak.$stamp"; Add-Content $md "" }
      $newLines | Add-Content $md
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
