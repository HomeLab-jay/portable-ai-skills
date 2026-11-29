# Portable AI Agent Skills

A small, vendor-neutral pack of `SKILL.md` agent skills, built around a benchmarked **ADR-style context handoff**
(compaction) skill. Each skill is a folder with a YAML-frontmatter `SKILL.md`, so it drops into Claude Code, Codex,
Grok CLI, Cursor, opencode, or any agent runtime that reads that format.

## What's inside

| Path | Category | Purpose |
|---|---|---|
| `context-handoff-adr/` | agent | **v2.3.3.** Write and carry forward structured handoffs when compacting, checkpointing, or briefing a helper. Seven sections: Context / Goal, Decisions Made (ADR), Thresholds & Limits, Exact Values Ledger, Errors & Workarounds, Key State, Open Questions / Next Steps (with a resume point). Per-model sizing rule, near-empty and template-echo guards, and no "shorten it" pass. |
| `context-handoff-adr/compaction-prompt.md` | template | Drop-in compaction system prompt with `{budget}`, `{chars}`, `{history}`, `{count}`, `{n}` placeholders. |
| `context-handoff-adr/calibrate.py` + `TUNING.md` | tool | One-time tune per model (Claude Code, Codex, Grok CLI, Antigravity, opencode, any OpenAI-compatible API, LM Studio, or any CLI). Uses a synthetic, privacy-free session and writes `profiles/<backend>-<model>.json`. |
| `context-handoff-adr/handoff_runtime.py` | tool | Optional stdlib helper: request sizing with the floor applied last, the handoff guard, a power-law length fit, and a secret-filtered thresholds checklist. Run it to self-test. |
| `context-handoff-adr/claude-compact-instructions.md` | template | A `## Compact Instructions` block for Claude Code's built-in compactor. |
| `programming/` | dev | Ten portable coding skills: systematic-debugging, test-driven-development, verification-before-completion, writing-plans, executing-plans, requesting-code-review, receiving-code-review, and three engineering principles. MIT, from superpowers and pstack (see `THIRD-PARTY-NOTICES.md`). |
| `environment-topology-template/` | infrastructure | A generic procedure for working on your own machines and network: sanctioned routes first, SSH only with explicit approval per machine, read before write, and a per-agent environment note that never holds secrets. Contains no real hosts or addresses. |
| `media-generation/` | media | Find-or-make rules for photos and video: search for real things, generate originals with reference images, confirm long video, never invent URLs. Tool names follow one agent platform; rename them to yours. |

## Benchmark summary

Method: an agent compacts a real session with the handoff prompt, a fresh call answers 16 frozen questions from the
handoff alone, and a strict LLM grader scores each answer 1 / 0.5 / 0. The questions cover exact values, superseded
decisions, error -> fix pairs, thresholds said in passing, and open items. The sessions and question keys are private
and are not in this repo; only aggregate numbers are.

**v2.3 vs v2.2** (Grok 4.7, 3 real agent sessions of 26K-30K tokens: home automation, coding, RV automation; 10
compactions per session per arm)

| Arm | Score (of 16) | Handoff tokens |
|---|---|---|
| Full history, no compaction | 14.17 | ~28,000 |
| **v2.3 at a 2,000-token request** | **12.47** | 3,227 |
| v2.2 at 2,000 | 11.30 | 2,095 |
| v2.2 at 1,242 (v2.2's sizing order) | 11.18 | 1,730 |
| v2.2 at 4,000 | 12.73 | 3,253 |

v2.3 beats v2.2 at the same request by +1.17 (95% CI +0.55 to +1.87). Most of that comes from v2.3 making the model
write longer handoffs: v2.2 asked for 4,000 ties it. Details: `benchmarks/context-handoff-adr/RESULTS-v2.3.md`.

**Earlier rounds**

| Round | Setup | Result |
|---|---|---|
| v2.2 | Grok 4.7, same 3 sessions, 9 runs per arm | 12.28 at 2,000 vs 9.28 for v2 at its small rule budget and 6.00 for a generic summary |
| v2.0 | Opus 5.5, one real 164K-token coding session | 14.5 of 16 vs 16.0 uncompacted, 12.5 for v1.2, 11.3 for a generic summary; about 10x cheaper per turn than uncompacted |
| v1 | local 32K-window models, 8 questions | matched uncompacted 8/8; 59% fewer prompt tokens per turn |

See `benchmarks/context-handoff-adr/RESULTS.md` and `TRIAL-REPORT.md`.

## Install

```sh
./install.sh                          # macOS / Linux: every top-level skill -> each agent found on the machine
./install.sh context-handoff-adr      # one skill only
./install.sh --compaction             # also wire the ADR handoff into Claude Code's and Codex's own compaction
```

On Windows: `.\install.ps1`, `.\install.ps1 context-handoff-adr` or `.\install.ps1 -Compaction`.

- Skills go to `~/.claude/skills`, `~/.codex/skills`, `~/.grok/skills` and `~/.cursor/skills`, for whichever of those
  agents exist. opencode reads `~/.claude/skills`. Antigravity is skipped because it ships its own handoff.
- `--compaction` adds a `## Compact Instructions` section to `~/.claude/CLAUDE.md` and points Codex's
  `experimental_compact_prompt_file` at the ADR prompt.
- opencode compaction: use the plugin at https://github.com/johnstonjay/opencode-adr-context-handoff.
- Config files are backed up before any change. An existing skill folder with the same name is moved to
  `~/.skill-backups/<timestamp>/<agent>/`, outside the skills folders, so agents never load an old copy.
- Re-running `--compaction` updates an older ADR Compact Instructions section in place and leaves any other Compact
  Instructions section alone.
- The installers handle top-level folders only. For `programming/`, copy the skill folders you want into your agent's
  skills directory.
- Other runtimes: copy the skill folders into the runtime's skills directory, and paste the text block of
  `context-handoff-adr/compaction-prompt.md` into its compaction prompt override.

## Calibrate a new model

Run the tune once per model. It builds a synthetic agent session with a known fact key, so nothing personal is sent.

```sh
cd context-handoff-adr
python3 calibrate.py --backend claude --model claude-opus-5-5 --window 200000
python3 calibrate.py --backend codex --window 400000
python3 calibrate.py --backend grok --window 256000
python3 calibrate.py --backend openai --base-url https://api.example.com/v1 --api-key-env MY_API_KEY_VAR --model <id> --window <W>
python3 calibrate.py --backend lms --model <local-model> --window 32768
```

It measures the uncompacted ceiling, the smallest budget ratio that stays within 3% of it, how the model treats a
length limit (`length_ratio`, plus a power-law `length_fit`), and CLI overhead, then writes
`profiles/<backend>-<model>.json`. The sizing rule in `SKILL.md` uses that profile:

```
request = clamp(budget_ratio x history, budget_floor, budget_cap_fraction x window) / length_ratio
request = max(2000, request)   # when compacting 20K+ tokens of real history; floor applied last
```

The synthetic session is easier than a real one, so the 2,000-token floor matters on real sessions. See `TUNING.md`.

## Security

- Handoffs never carry passwords, tokens, API keys, private keys, raw logs or base64; the prompt writes `<redacted>`
  in place of a secret.
- `calibrate.py` reads an API key only from the environment variable you name and never prints it.
- `handoff_runtime.py`'s self-test uses obviously fake credentials built at runtime.

## License

MIT, see `LICENSE`. The `programming/` skills keep their own MIT licenses; see `THIRD-PARTY-NOTICES.md`.
