# Tuning context-handoff-adr for a model

One fixed number ("under 900 tokens", "compact at 60%") cannot fit every model. Windows run from 32K to 1M tokens;
agent CLIs add their own 17K–40K tokens to every call; reasoning models spend hidden tokens; strong models stop
writing early while weak ones overrun; local models slow down sharply as the window fills. So the skill uses a
rule with five numbers and measures them once per model.

## The rule

```
trigger:  compact when context (including the CLI's own overhead) >= trigger_fraction x window
budget:   B = clamp(budget_ratio x history_tokens, budget_floor, budget_cap_fraction x window) / length_ratio
floor:    B = max(2000, B) when compacting 20K+ tokens of real history (applied LAST, after length correction)
```

| Knob | Default | How `calibrate.py` sets it |
|---|---|---|
| `trigger_fraction` | 0.60 | Local models: prefill throughput is probed at 25/50/75% fill; trigger = first fill where throughput drops below 75% of the 25% value, minus 0.05 (range 0.40–0.60). Cloud: 0.60. |
| `budget_ratio` | 0.04 | Smallest ratio in the grid whose recall stays within 3% of the no-compaction ceiling. |
| `budget_floor` | 400 | Fixed; small histories still get a usable handoff. |
| `budget_cap_fraction` | 0.05 | Fixed; the handoff never takes more than 5% of the window. |
| `length_ratio` | 1.0 | Median of actual / requested handoff length across the grid. Request `B / length_ratio`. |

## What calibrate.py does

1. Builds a synthetic agent session (seeded, privacy-free) with a known fact key: services moved between ports
   (old → new), config paths, hosts, pinned and rejected versions, decisions with rejected alternatives, benchmark
   ratios, MTUs, error fixes, multi-step parameter changes, open items, plus the facts real compactions lose first:
   thresholds said in passing, IDs that only appear in tool output, exact error strings and flip-flopped decisions.
   About 43% of it is harness-style listing noise with decoy ports, roughly like a real agent session.
2. Sends one trivial call to measure the CLI's fixed overhead.
3. Measures the ceiling: the model answers every question with the whole session in context.
4. For each budget ratio in the grid: compacts with `compaction-prompt.md` (thinking off or low), then answers the
   same questions from the handoff alone. Bare numbers must match exactly (35 does not match 350).
5. Local backends: probes time-to-first-token at three fill levels.
6. Writes `profiles/<backend>-<model>.json`.

All sizes come from the text (about 4 characters per token), not from each CLI's usage report, so profiles compare
across CLIs that count differently or not at all.

## Running it

```sh
python3 calibrate.py --backend claude --model claude-opus-5-5 --window 200000
python3 calibrate.py --backend codex --window 400000 --session-tokens 8000 --grid 0.03,0.08   # lean: 6 calls
python3 calibrate.py --backend grok --window 256000 --session-tokens 8000 --grid 0.03,0.08
python3 calibrate.py --backend openai --base-url https://api.x.ai/v1 --api-key-env XAI_API_KEY --model <id> --window <W>
python3 calibrate.py --backend lms --model qwen/qwen3.8-27b --window 32768
python3 calibrate.py --backend cmd --cmd 'mycli --model {model} -' --model <id> --window <W>
```

Cost is roughly `(2 + 2 × grid points) × (session + CLI overhead)` tokens. The lean form above is 6 calls. Re-run
after changing model, quantization, context length or `compaction-prompt.md`.

## Measured profiles (2026-11-28)

| Backend / model | Window | CLI overhead per call | Ceiling | Budget ratio | Length ratio | Notes |
|---|---|---|---|---|---|---|
| claude / claude-opus-5-5 | 200K | ~0.6K | 100/100 | 0.02 | 0.89 | Lossless at every grid point; writes ~2.1K tokens whatever the budget. |
| codex / gpt-6.1-sol | 400K | 27.0K | 33/33 | 0.03 | 1.13 | Lossless at the floor (~550-token handoff). |
| grok / grok-4.7-build | 256K | 40.3K | 33/33 | 0.03 | 1.61 | 32/33 at the floor (~650-token handoff). Overshoots length; spent ~1.2K thinking tokens on compaction even at low effort; one empty CLI response (now retried automatically). |

**Real sessions:** on three real 26K-30K-token agent sessions (benchmarks section 4), the grok profile's
rule budget (~520 tokens) kept 9.3/16 and v2.2 at 2,000 tokens kept 12.3/16. Use `budget_floor = 2000` for real
sessions over 20K tokens.

**v2.3 (2026-11-29):** apply that 2,000 floor to the request *after* dividing by `length_ratio` (v2.2's order sent
1,242 on Grok). Re-measured with the v2.3 prompt on the same sessions: 1,300 -> 2,621 and 2,000 -> 3,227 tokens
(actual ~= 81.4 x request^0.48), 12.47/16 at 2,000 vs v2.2's 11.30. A single `length_ratio` only describes the request
size it was measured at; `calibrate.py` now also writes `length_fit` (a, k) and the prompt version. See
`benchmarks/context-handoff-adr/RESULTS-v2.3.md`.

The synthetic sample is easier than a real session: strong models are lossless on it at the smallest grid point, so
for them the measured ratio is a floor, and the default 0.04 adds margin. On a real 164K-token agent session
(benchmarks/context-handoff-adr), Opus 5.5 recalled 16/16 facts uncompacted, 14.5/16 with this v2 prompt at the
rule's budget, 12.5/16 with v1.2 at 900 tokens and 11.3/16 with a generic summary.

**v2.3.3 (2026-11-29):** the compaction template ends with a writing guide (what to record, what to skip, three weak/strong example lines). Tested on 8 recorded sessions with frozen questions: Haiku 5.5 +0.53 facts of 18 (CI 0.10 to 0.97, n=15 paired), Fable/Opus/Sonnet +0.12 (CI 0.00 to 0.24, n=45). Prompt grows by about 330 tokens; handoffs by about 3%. Re-run calibrate.py: a length_ratio measured on v2.3.2 is stale.
