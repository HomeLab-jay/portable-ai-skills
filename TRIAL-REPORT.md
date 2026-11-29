# Trial report: context-handoff-adr v2.2 and v2.3

This is how the pack was tested and refined. Only methodology and aggregate numbers are included. The real sessions,
their question keys, the handoff texts and the raw runs are private and are not part of this repository.

## Method

- **Sessions:** three real agent sessions of 26K-30K tokens each (home automation, coding, RV automation). Tool calls and
  tool results were kept, with each result cut at 2,500 characters, and a secret-pattern redaction pass ran first.
- **Questions:** 16 per session (48 total), drafted by the model from the full session before any run: 5 exact values,
  3 superseded decisions (the final value is the answer), 3 error -> fix pairs, 2 thresholds said in passing, and 3 items
  still open at the end. Every answer key was checked verbatim against the session and spot-checked by hand.
- **Run:** compact the session with the prompt under test at a given token request (reasoning effort low), answer the
  16 questions from the handoff alone, then grade each answer 1 / 0.5 / 0 with a strict LLM grader. A verbatim-key
  score was recorded as a second check. Model: Grok 4.7 over the xAI API for every step.
- **Scale:** scores are per-session means out of 16. Category scores are sums across the three sessions divided by 3,
  so they add up to the total.

## Round 1: v2 -> v2.2 (3 compactions per arm per session)

| Arm | Score (of 16) | Handoff tokens | Over 1.25x request |
|---|---|---|---|
| Full history, no compaction | 14.11 | ~27,400 | - |
| Generic "summarize so far" prompt | 6.00 | 847 | - |
| v2 at its rule budget (~520) | 9.28 | 988 | 9/9 |
| v2 at 2,000 | 9.83 | 1,610 | 0/9 |
| v2 at 4,000 | 11.94 | 2,054 | 0/9 |
| v2.1 (hard cap plus a "shorten it" pass) at 2,000 | 9.72 | 1,532 | 0/9 |
| v2.2 at its rule budget (~520) | 8.72 | 1,014 | 9/9 |
| **v2.2 at 2,000** | **12.28** | 2,102 | 2/9 |
| v2.2 at 4,000 | 12.50 | 3,209 | 0/9 |

Findings:
1. ADR handoffs beat a generic summary by a wide margin (9.3-12.5 vs 6.0). The generic summary loses almost every
   threshold and most exact values.
2. The synthetic-tune budget (~520 tokens) is too small for real sessions. A 2,000-token floor for real sessions over
   20K tokens was the biggest single gain.
3. Grok under-fills large budgets. Telling it to "use 80-100% of the budget" helped a lot at 2,000.
4. At equal handoff size, v2.2's structure (a separate Errors & Workarounds section and explicit threshold lines) beat
   v2 (12.28 vs 11.94), mostly on thresholds and error -> fix.
5. A second "shorten it" pass to enforce a hard cap cut recall and still missed the cap, so v2.2 flags overruns instead.
6. A near-empty guard (length plus required headings, one retry at 2x budget, never replace history with a failed
   handoff) catches the 1-token handoff a plain blank check misses. No empty handoffs occurred over the API.

## Round 2: v2.2 -> v2.3

A five-model review panel proposed five changes. Only an anonymized description of the bench went to the panel,
with no session text and no answer keys.

- **C1:** apply the 2,000-token real-session floor to the request after length correction. v2.2 divided after the
  floor, which sent 1,242 on Grok.
- **C2:** rebuild Open Questions / Next Steps as a typed sweep of the whole history with a resume point, and never
  cut it.
- **C3:** give Thresholds & Limits its own section.
- **C4 (optional):** a secret-filtered checklist of threshold-like lines, inserted between the history and the prompt.
- **C5:** the latest mention wins; write the current value first.

Results (10 compactions per session for the main arms, 5 or 3 for the others):

| Arm | Score (SE) | exact /5 | superseded /3 | error_fix /3 | threshold /2 | next_step /3 | Handoff tokens |
|---|---|---|---|---|---|---|---|
| Full history | 14.17 (0.22) | 4.63 | 2.57 | 2.30 | 1.87 | 2.80 | - |
| v2.2 at 2,000 | 11.30 (0.28) | 4.15 | 2.15 | 1.80 | 1.02 | 2.18 | 2,095 |
| v2.2 at 1,242 (no C1) | 11.18 (0.25) | 4.07 | 2.15 | 1.92 | 0.95 | 2.10 | 1,730 |
| **v2.3 at 2,000** | **12.47 (0.21)** | 4.53 | 2.20 | 1.95 | 1.45 | 2.33 | 3,227 |
| v2.3 + C4 checklist at 2,000 | 12.73 (0.33) | 4.47 | 2.30 | 1.93 | 1.67 | 2.37 | 3,210 |
| v2.2 + C2 only | 11.44 (0.42) | 3.72 | 2.17 | 2.06 | 1.06 | 2.44 | 2,313 |
| v2.2 + C3 only | 11.78 (0.34) | 4.22 | 2.17 | 2.06 | 1.06 | 2.28 | 2,068 |
| v2.2 + C5 only | 11.56 (0.50) | 4.06 | 2.22 | 1.89 | 1.28 | 2.11 | 2,307 |
| v2.3 at 1,300 | 12.13 (0.33) | 4.03 | 2.27 | 2.00 | 1.43 | 2.40 | 2,621 |
| v2.2 at 3,200 | 12.63 (0.32) | 4.60 | 2.30 | 2.03 | 1.30 | 2.40 | 2,540 |
| v2.2 at 4,000 | 12.73 (0.36) | 4.43 | 2.20 | 2.20 | 1.60 | 2.30 | 3,253 |

Findings:
1. At the same 2,000 request, v2.3 beats v2.2 beyond noise: +1.17 (95% CI +0.55 to +1.87). No category regressed.
2. Most of the gain comes from length. v2.3 makes Grok write about 1.6x the request; v2.2 writes about 1.05x. At
   matched handoff length the two prompts tie within noise (v2.2 at 4,000: 12.73 vs v2.3 at 2,000: 12.47).
3. C1 is a correctness fix with no measurable effect here (-0.12, CI -0.78 to +0.60). Grok's output length grows
   roughly with the square root of the request (actual ~= a x request^0.48), so a smaller request still produced
   a long handoff.
4. C2, C3 and C5 alone were each within noise. C3 was the largest (+0.48).
5. The C4 checklist added +0.27 over v2.3, which is within noise, with thresholds at 1.67 vs 1.45. It ships as an optional
   helper.
6. Safety: 0 near-empty handoffs and 0 retries in 177 compactions, and 0 credential-shaped strings in any handoff.

v2.3 was adopted because it cleared the pre-set bar (at least +0.5 at the same request, no error -> fix regression, no
empty handoffs, no leaks) and adds a resume point, merging of a previous handoff, in-place `<redacted>` and a typed
pending list, none of which a single-pass bench measures. An equally good, cheaper alternative is the v2.2 prompt at a
~3,200-token request.

## Limitations

- The sessions are 26K-30K tokens. Repeated compactions were not measured. One 164K-token session on Opus 5.5 was
  checked afterwards: v2.3.1 15.17/16, v2.3 14.67, v2.0 14.50 at the same request (see `RESULTS-v2.3.md`).
- One model family compacted, answered, graded and drafted the questions. The keys are verbatim-checked, but the setup
  isn't fully blind.
- Run-to-run spread is large (single runs range from about 4.5 to 15). Use the CIs, not single runs.
- The full-history ceiling is about 14.1-14.2, not 16, so a few questions are ambiguous.
- Calls went through the API, not the agent CLIs, so CLI overhead was not reproduced.
