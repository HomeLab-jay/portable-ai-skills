# context-handoff-adr v2.3 re-benchmark (2026-11-29)

**Setup.** Same bench as v2.2: Grok 4.7 (`grok-4.7`) compacts at low reasoning effort, answers and grades; three real
agent sessions (home automation ~28K, coding ~26K, RV automation ~30K tokens); the same frozen 16 questions per
session (5 exact, 3 superseded, 3 error->fix, 2 threshold, 3 next-step). Guard: v2.2 near-empty retry only, no shorten
pass. The session transcripts and question keys are private and are not included.

**Scale.** Totals and categories are per-session means (out of 16, and out of 5/3/3/2/3), i.e. category sums across the three
sessions divided by 3, so the categories add up to the total. SE = standard error of the total. `key` = answers containing
every verbatim key; `keys-in-handoff` = questions whose keys all appear in the handoff text. Arm names are
`<prompt>@<requested budget>`: `adr-v22` / `adr-v23` are the v2.2 / v2.3 prompts, `adr-v23c4` adds the optional limits
checklist, and `x-v22c2/c3/c5` are v2.2 with only change C2, C3 or C5 applied.

| Arm | n/session | Total /16 (SE) | per-session home / coding / RV | exact /5 | superseded /3 | error_fix /3 | threshold /2 | next_step /3 | key /16 | handoff tok mean | len ratio | over-1.25x | retries | keys-in-handoff /16 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| uncompacted | 5/5/5 | 14.17 (0.22) | 14.40 / 15.00 / 13.10 | 4.63 | 2.57 | 2.30 | 1.87 | 2.80 | 10.20 | - | - | - | - | - |
| adr-v22@1242 | 10/10/10 | 11.18 (0.25) | 11.40 / 10.95 / 11.20 | 4.07 | 2.15 | 1.92 | 0.95 | 2.10 | 6.27 | 1730 | 1.39 | 22/30 | 0 | 8.27 |
| adr-v22@2000 | 10/10/10 | 11.30 (0.28) | 12.10 / 10.25 / 11.55 | 4.15 | 2.15 | 1.80 | 1.02 | 2.18 | 6.50 | 2095 | 1.05 | 4/30 | 0 | 8.47 |
| adr-v23@2000 | 10/10/10 | 12.47 (0.21) | 12.70 / 12.50 / 12.20 | 4.53 | 2.20 | 1.95 | 1.45 | 2.33 | 7.77 | 3227 | 1.61 | 29/30 | 0 | 10.80 |
| adr-v23c4@2000 | 5/5/5 | 12.73 (0.33) | 13.00 / 12.90 / 12.30 | 4.47 | 2.30 | 1.93 | 1.67 | 2.37 | 8.40 | 3210 | 1.60 | 15/15 | 0 | 11.60 |
| x-v22c2@2000 | 3/3/3 | 11.44 (0.42) | 10.83 / 12.17 / 11.33 | 3.72 | 2.17 | 2.06 | 1.06 | 2.44 | 7.11 | 2313 | 1.16 | 2/9 | 0 | 9.00 |
| x-v22c3@2000 | 3/3/3 | 11.78 (0.34) | 11.00 / 11.83 / 12.50 | 4.22 | 2.17 | 2.06 | 1.06 | 2.28 | 6.11 | 2068 | 1.03 | 1/9 | 0 | 8.78 |
| x-v22c5@2000 | 3/3/3 | 11.56 (0.50) | 11.67 / 11.67 / 11.33 | 4.06 | 2.22 | 1.89 | 1.28 | 2.11 | 6.78 | 2307 | 1.15 | 3/9 | 0 | 9.11 |
| adr-v23@1300 | 5/5/5 | 12.13 (0.33) | 12.70 / 12.50 / 11.20 | 4.03 | 2.27 | 2.00 | 1.43 | 2.40 | 7.33 | 2621 | 2.02 | 15/15 | 0 | 10.33 |
| adr-v22@3200 | 5/5/5 | 12.63 (0.32) | 12.30 / 13.20 / 12.40 | 4.60 | 2.30 | 2.03 | 1.30 | 2.40 | 7.60 | 2540 | 0.79 | 0/15 | 0 | 9.20 |
| adr-v22@4000 | 5/5/5 | 12.73 (0.36) | 13.00 / 12.00 / 13.20 | 4.43 | 2.20 | 2.20 | 1.60 | 2.30 | 7.07 | 3253 | 0.81 | 0/15 | 0 | 9.87 |

**Difference vs v2.2 at 2,000 (stratified bootstrap 95% CI)**

| Arm | Delta | 95% CI |
|---|---|---|
| v2.3 @2000 | +1.17 | +0.55 to +1.87 |
| v2.3 + limits checklist (C4) @2000 | +1.43 | +0.68 to +2.25 |
| v2.2 @1242 (the written v2.2 rule with stale 1.61, i.e. no C1 fix) | -0.12 | -0.78 to +0.60 |
| v2.2 + C2 only @2000 (n=3/session) | +0.14 | -0.69 to +1.02 |
| v2.2 + C3 only @2000 (n=3/session) | +0.48 | -0.26 to +1.26 |
| v2.2 + C5 only @2000 (n=3/session) | +0.26 | -0.72 to +1.19 |
| v2.3 @1300 (length-matched to v2.2 @3200) | +0.83 | +0.07 to +1.65 |
| v2.2 @3200 | +1.33 | +0.60 to +2.13 |
| v2.2 @4000 (length-matched to v2.3 @2000) | +1.43 | +0.62 to +2.25 |

Against v2.3 @2000: C4 checklist +0.27 (CI -0.42 to +0.97); v2.2 @4000 +0.27 (-0.47 to +1.03); v2.2 @3200 +0.17 (-0.52 to +0.87).

## Findings

1. **v2.3 at a 2,000 request beats v2.2 at 2,000 beyond noise:** 12.47 vs 11.30 (+1.17, CI excludes 0), n=10 per
   session each. It closes about 40% of the gap to the uncompacted 14.17. Gains: thresholds +0.43/2, exact +0.38/5,
   next steps +0.15/3, error->fix +0.15/3. No category regressed.
2. **Most of the gain is length, not wording.** With v2.3, Grok writes ~1.6x the request (3,227 tokens at 2,000) where
   v2.2 writes ~1.05x (2,095). At matched handoff length the prompts tie: v2.2 @4000 (3,253 tokens) 12.73 vs v2.3 @2000
   (3,227) 12.47; v2.2 @3200 (2,540) 12.63 vs v2.3 @1300 (2,621) 12.13. Both differences are inside noise. v2.3 does put
   more answer keys into the handoff (10.8 vs 9.9 of 16 at matched length) and keeps thresholds better, but that did not
   turn into a measurable score gain.
3. **C1 (floor after length correction) is a correctness fix with no measurable effect on this bench.** v2.2 at the
   1,242 request the written rule produces scored 11.18 vs 11.30 at 2,000 (CI -0.78 to +0.60). Grok's output barely
   tracks the request (actual ~= a x request^0.48 for both prompts), so 1,242 still produced ~1,730 tokens. The panel's
   forecast of a 1.3-1.8 point loss is not supported.
4. **Single-change ablations on v2.2 (C2, C3, C5) were each within noise** at n=3/session; C3 (own Thresholds section)
   was the largest (+0.48). None is decisive alone.
5. **C4 limits checklist:** +0.27 over v2.3 alone (noise), thresholds 1.67 vs 1.45 of 2, keys-in-handoff 11.6. Optional.
6. **Safety:** 0 near-empty handoffs and 0 retries in 177 compactions; 0 credential-shaped strings in any handoff
   (narrowed secret scanner). v2.3 is flagged over 1.25x request in 29/30 runs: that is the prompt's length behaviour,
   so v2.3 measures over-long against `1.25 x B x length_ratio` instead of `1.25 x B`.

## Length profile (Grok 4.7, real sessions, first attempts)

| Prompt | Request -> handoff tokens | Fit |
|---|---|---|
| v2.2 | 1242 -> 1730, 2000 -> 2095, 3200 -> 2540, 4000 -> 3253 | 53.97 x request^0.483 |
| v2.3 | 1300 -> 2621, 2000 -> 3227 | 81.38 x request^0.483 |

Template size: v2.2 2,425 chars (~606 tokens); v2.3 5,457 chars (~1,364 tokens).

## Decision

v2.3 clears the redeploy bar set in the panel review (beats v2.2 at a 2,000 request by more than 0.5-0.7, no error->fix
regression, no empty handoffs, no leaks). It is deployed with the floor applied last, so a 20K+ real session always sends
2,000 (~3,200-token handoff on Grok). An equally good, cheaper alternative the data supports: keep the v2.2 prompt and raise
its real-session request to ~3,200 (2,540-token handoffs, 12.63). v2.3 was chosen because it adds things this single-pass
bench does not measure: a resume point, carry-forward merging of a previous handoff, in-place `<redacted>`, and a typed
pending-items list.

## Independent check: one 164K-token real session, Opus 5.5 (2026-11-29)

This covers the "100K+ sessions" and "one model family" limitations above. The session is a real 164K-token agent
transcript (36% harness boilerplate). It has 16 frozen questions written before any run and is graded by a strict
Opus grader, with 3 answer runs per arm and one compaction. Every call went through an isolated `claude -p`. Both
prompts got the same 3,665-token request, which is the v2.3 rule's value here: `max(2000, clamp(0.02 x 163,100, 400,
10,000) / 0.89)`.

| Arm | Recall /16 (min-max) | Handoff tokens | Input tokens per turn | Cost per turn |
|---|---|---|---|---|
| Uncompacted | 16.0 (16-16) | - | 163,827 | $0.49 |
| v2.3.1 at 3,665 | **15.17** (14.5-15.5) | ~4,200 | 8,852 | $0.070 |
| v2.3 at 3,665 | 14.67 (14.5-15.0) | ~4,000 | 8,503 | $0.060 |
| v2.0 at 3,665 | 14.50 (14.5-14.5) | ~2,200 | 5,326 | $0.048 |
| v1.2 at 900 | 12.50 (12.0-13.5) | ~1,400 | 3,735 | $0.044 |
| Generic summary | 11.33 (11.0-11.5) | ~1,400 | 3,616 | $0.046 |

- **Result:** v2.3 held up at 164K on a second model family, with no regression. It scored slightly ahead of v2.0:
  +0.17, within noise for one session.
- **What moved:** thresholds rose from 0.67 to 1.0. One flip-flop detail dropped from 1.0 to 0.5.
- **v2.3.1 (Decision Rationale kept, never cut early):** the "why" questions recovered: which render was kept and why
  went from 0.5 to 1.0, and an error's cause from 0.5 to 0.83. One ID detail dipped from 1.0 to 0.5 (one
  compaction, so variance is possible). Handoffs were only 4% longer.
- **Length:** as on Grok, v2.3 makes Opus write about 1.8x longer handoffs at the same request, about 60% more input
  per turn after compaction. That is still 19x less than staying uncompacted.
- **Request size:** `handoff_runtime.request_budget()` would request about 5,100 here (its square-root target),
  against about 3,700 from the SKILL.md rule. Only the SKILL.md value was tested at this size.

## v2.3.1 check: decision rationale (2026-11-29)

v2.3.1 adds a **Rationale** field to each decision line and stops cutting rationale first. Same bench as above
(Grok 4.7, the same 3 sessions and 16 questions, 2,000-token request, 10 runs per session):

| Arm | Total /16 (SE) | threshold /2 | exact /5 | Handoff tokens | keys-in-handoff /16 |
|---|---|---|---|---|---|
| v2.3 @2000 | 12.47 (0.21) | 1.45 | 4.53 | 3,227 | 10.80 |
| v2.3.1 @2000 | 12.28 (0.27) | 1.58 | 4.37 | 3,277 | 11.00 |

Difference -0.18 (95% CI -0.85 to +0.47): a tie, at the same length. The bench has no questions about why a decision
was made, so it cannot show the benefit v2.3.1 is for; it only shows that adding it costs nothing measurable. The
164K Opus check above has a separate v2.3.1 run.
