# context-handoff-adr: v1.2 vs v2.0 benchmark (2026-11-28)

> The real-session corpus, its question key and the raw runs are private and are not part of this pack. The tune diag
> (`calibrate.py`) uses only a synthetic session, so it can be shared and re-run anywhere.

## 1. Real agent session, Opus 5.5

**Setup**
- **Corpus:** a 164K-token slice of a real Claude Code session (image pipeline, desktop setup, SSH troubleshooting).
  36% of it is harness boilerplate (tool and skill listings), as in real agent sessions.
- **Answer key:** 16 questions written before any run, covering ports, paths, numbers, superseded decisions and open
  items.
- **Isolation:** every call is an isolated `claude -p` with no settings, hooks, tools or MCP, on the same model.
- **Grading:** a strict Opus grader against the key; 3 answer runs per arm.

| Arm | Recall (of 16) | Min–max | Handoff tokens* | Input tokens per turn | Cost per turn | Time per turn | One-time compaction | Client peak RAM |
|---|---|---|---|---|---|---|---|---|
| uncompacted | 16.0 | 16.0–16.0 | — | 163,827 | $0.491 | 16.2 s | — | 306 MB |
| generic summary | 11.33 | 11.0–11.5 | ~1,400 | 3,616 | $0.046 | 16.2 s | $1.36, 26 s | 298 MB |
| ADR v1.2 (900) | 12.5 | 12.0–13.5 | ~1,400 | 3,735 | $0.044 | 14.5 s | $1.36, 25 s | 291 MB |
| ADR v1.2 at 1,800 | 13.5 | 13.5–13.5 | ~1,822 | 4,496 | $0.044 | 14.2 s | $1.38, 34 s | 298 MB |
| ADR v1.2 at 3,600 | 13.67 | 13.5–14.0 | ~1,758 | 4,407 | $0.046 | 13.4 s | $1.38, 38 s | 297 MB |
| **ADR v2 (rule: 3,665)** | **14.5** | 14.5–14.5 | ~2,229 | 5,326 | $0.048 | 15.0 s | $1.43, 51 s | 299 MB |

\* Handoff tokens are estimated from the text at about 4 characters per token. The CLI's output count also includes
thinking.

**What it shows**
1. **Ranking:** ADR beats a generic summary, and v2 beats v1.2 at every budget. v2 closes 57% of v1.2's gap to
   uncompacted, going from 3.5 missed facts to 1.5.
2. **What v2 fixed:** the Exact Values Ledger fixed exactly what v1.2 lost:
   - a threshold said once in passing (0/3 runs → 3/3);
   - IDs that only appeared in tool output (0 → 1.0);
   - a superseded choice (0.67 → 1.0).

   v2's remaining misses are all half-marks on secondary details. It has no full misses.
3. **Budget is a ceiling for Opus:** at 1,800 and 3,600 it wrote the same ~1.8K tokens.
4. **Cost:** compaction makes each turn about 10× cheaper. It costs about 3 turns of uncompacted context, so it pays
   off after about 3 turns.
5. **Load:** for a cloud model, time per turn barely changes, and the client process peaks at about 300 MB in every
   arm. Memory pressure and GPU load are on the provider's side.

## 2. Tune diag, synthetic session (`calibrate.py`)

| Backend / model | Session | Questions | CLI overhead per call | Ceiling | Recall at smallest budget | Handoff | Ratio chosen | Length ratio |
|---|---|---|---|---|---|---|---|---|
| claude / claude-opus-5-5 | 24K | 100 | ~0.6K | 100/100 | 100/100 at 922 budget | ~2.0K | 0.02 | 0.89 |
| codex / gpt-6.1-sol | 8K | 33 | 27.0K | 33/33 | 33/33 at 400 budget | ~530 | 0.03 | 1.13 |
| grok / grok-4.7-build | 8K | 33 | 40.3K | 33/33 | 32/33 at 400 budget | ~650 | 0.03 | 1.61 |

Strong cloud models are lossless on the synthetic sample at the smallest budget tried, so their measured ratio is a
floor. The real session above is the stricter test.

## 3. Local model notes (Qwen 3.8 27B, 48 GB unified-memory laptop)

- **Prefill:** about 225 tokens/s at 13K tokens, so 59 s to first token. Decode runs at about 57–64 tokens/s.
- **GPU baseline:** idle use is 15–18% with several desktop apps open. A request whose client was
  killed keeps running on the server at 83–98% until the model is unloaded.

## 4. v2.2 check: three real agent sessions, grok-4.7 (2026-11-28)

**Setup**
- **Corpus:** three real agent sessions (home automation, coding, RV automation), 26K-30K tokens each, tool calls
  and tool results included (results cut at 2,500 characters).
- **Answer key:** 16 questions per session (48 total): 5 exact values, 3 superseded decisions, 3 error -> fix, 2
  thresholds said in passing, 3 open items. Drafted by grok-4.7 from the full session, keys checked verbatim against
  the session, spot-checked by hand.
- **Calls:** xAI API, grok-4.7; compaction at reasoning effort low; answers and grading at default effort. Strict
  LLM grader, 1 / 0.5 / 0 per question. 3 independent compactions per arm per session (9 runs per arm).
- **Rule budget:** the shipped grok profile (ratio 0.03, floor 400, length 1.61) gives 491-557 tokens here.

| Arm | Recall (of 16, mean of 9) | Handoff tokens (mean) | Over 1.25x budget | Empty |
|---|---|---|---|---|
| uncompacted | 14.11 | ~27,400 history | - | - |
| generic summary | 6.00 | 847 | - | 0 |
| v2 at rule budget (~520) | 9.28 | 988 | 9 of 9 | 0 |
| v2 at 2,000 | 9.83 | 1,610 | 0 of 9 | 0 |
| v2 at 4,000 | 11.94 | 2,054 | 0 of 9 | 0 |
| v2.2 at rule budget (~520) | 8.72 | 1,014 | 9 of 9 | 0 |
| **v2.2 at 2,000** | **12.28** | 2,102 | 2 of 9 | 0 |
| v2.2 at 4,000 | 12.50 | 3,209 | 0 of 9 | 0 |

By category (summed over the three sessions; uncompacted / v2 at 2,000 / v2.2 at 2,000): thresholds 5.67 / 1.17 /
4.00 of 6, error -> fix 6.83 / 5.00 / 6.67 of 9, exact values 13.83 / 10.50 / 13.17 of 15.

**What it shows**
1. The rule budget is far too small for real sessions on Grok: about 9 of 16. Use a 2,000-token floor.
2. Grok writes well under a large budget (v2 asked for 4,000, wrote ~2,050). v2.2's "use 80-100%" line fixes that.
3. At the same handoff size (~2,050-2,100 tokens), v2.2 beat v2 (12.28 vs 11.94), mainly on thresholds (4.00 vs 2.67)
   and error -> fix (6.67 vs 5.67), from the threshold lines and the separate Errors & Workarounds section.
4. A "shorten it" pass to force the cap (tried in v2.1) cut recall: 33/33 -> 26/33 on the synthetic set, and lower
   real-session scores. v2.2 flags overruns instead.

## Reproducing

- **Tune diag:** `context-handoff-adr/calibrate.py` reproduces section 2 on any model.
- **Real-session A/B:** section 1 needs a long real transcript and a question key you write before running. The
  harness used here is kept outside this pack because its inputs are private.
