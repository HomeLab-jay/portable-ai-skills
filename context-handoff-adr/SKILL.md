---
name: context-handoff-adr
description: "Emit and carry forward structured ADR-style context handoffs when summarizing, checkpointing, compacting, briefing a helper, or continuing long threads; sizes the handoff budget per model and guards against empty or over-long handoffs"
version: 2.3.3
category: agent
tags: [context, compaction, handoff, adr, summary, continuity, long-chat, calibration, brief, checkpoint]
status: published
confidence: 0.85
source: custom
created: "2026-11-28T00:00:00Z"
updated: "2026-11-29T00:00:00Z"
---

## When to Use

Summarizing, checkpointing or handing off a long thread; writing a brief for a helper or another bot; saving task notes or memory that a later session must resume from; when context fill reaches the trigger below; or when a thread starts with an `ADR Context Handoff` or a conversation summary.

## Sizing Rule (any model)

`W` = context window, `H` = tokens being compacted (including the previous handoff), profile = `profiles/<backend>-<model>.json` (made by `calibrate.py`).

1. **Trigger:** compact when context >= `trigger_fraction x W`, counting the agent CLI's own overhead (17K-40K tokens per call on some CLIs).
2. **Target, then request:** `T = clamp(budget_ratio x H, budget_floor, budget_cap_fraction x W)`; request `B = T / length_ratio`.
3. **Real-session request floor, applied LAST:** when the handoff replaces 20K+ tokens of real history, `B = max(2000, B)`. The floor is on the number you actually send, after any length correction, so a profile's `length_ratio` can never push a real-session request below 2,000. (v2.2 divided after the floor: with Grok's 1.61 that sent 1,242.) If the window cap is below 2,000, the cap wins and say so.
4. **No profile yet:** use defaults `trigger 0.60, ratio 0.04, floor 400, cap 0.05, length 1.0`. Fit `length_ratio` only on first-attempt handoffs that passed the guard, with this prompt version; a ratio measured on an older prompt is stale.
5. **Handoffs you write yourself** (helper briefs, task notes, memory): no profile needed; aim for 600-3,000 tokens and keep every section.

Small writers (v2.3.3): Haiku-class and local models write longer handoffs but keep less, because they spend space on narration and repeated values and drop measured results, reasons and exact error text. The template ends with a short writing guide for this. On real recorded sessions (questions frozen before the change, blind grading) it raised Haiku 5.5 by 0.53 facts of 18 (95% interval 0.10 to 0.97) and changed Fable 5.2, Opus 5.5 and Sonnet 5.5 by +0.12 (0.00 to 0.24). A code-side facts checklist was also tested and added nothing measurable, so it is not part of the skill.

Tested (Grok 4.7, three real 26K-30K-token sessions, 16 frozen questions each): at a 2,000 request this prompt kept 12.5 of 16 facts (v2.2: 11.3; full uncompacted history: 14.2). Grok writes about 1.6x the request with this prompt (~3,200 tokens at 2,000), and most of the gain comes from that extra length: v2.2 asked for 3,200-4,000 scored about the same.

## Procedure

1. **Continuing from a handoff:** treat its decisions, ledger values, thresholds and invariants as settled; do not re-ask or re-litigate. Start from its Resume point.
2. **Compacting:** fill the compaction prompt below (`{budget}`, `{chars}`, `{history}`, `{count}`, `{n}`), turn thinking off (lowest effort) for that call with an output cap well above the budget, send the filled prompt as the system message and the history as the user message (the tested shape), and pass the previous handoff in to be merged: one handoff, never stacked.
3. **Guard the result** (below) before the history is dropped.
4. **Checkpoint on request:** same structure and budget rule, without discarding the live context.
5. **Optional limits checklist:** a runtime may insert a secret-filtered list of threshold/limit lines between the history and the prompt (`handoff_runtime.py`: `limit_candidates()` + `checklist_block()`). In testing it nudged thresholds up (1.67 vs 1.45 of 2) but the total gain (+0.27) was within noise; treat it as optional.

## Handoff Guard

- **Near-empty:** under `max(80, 0.15 x B)` tokens, or missing 2+ of the headings `ADR Context Handoff`, `Decisions`, `Exact Values Ledger`, `Open Questions`. A plain "is it blank" check misses this: one tuning run returned a 1-token handoff and scored 0/33. Retry once at `2 x B`. If it fails again, keep the history and report the failure; never replace history with it.
- **Template-echo (v2.3.2):** output echoes literal prompt instructions/placeholders (`"The objective, in one or two sentences."`, `<what> = <value>`, `<what is pending> | owner:`) or misses >= 85% of deterministic threshold candidates (when >= 5 candidates exist). Treat identically to near-empty: retry once (preferring a stronger / full-GPU model if available) and keep the full history on a second failure.
- **Over-long:** over `1.25 x B x length_ratio` (1.25 times the length the profile predicts for that request). Flag it and recalibrate `length_ratio`; never lower a real-session request below the 2,000 floor because of it. Do not run a second "shorten it" pass: in testing it cut recall and still missed the budget.
- **Secrets:** scan the finished handoff for credential shapes and replace any with `<redacted>` before it is stored.

## Pitfalls

- Lost first: a threshold said in passing, an ID that only appeared in tool output, an exact error string, why an approach failed plus what was done instead, and pending items mentioned early in a long session. Thresholds & Limits, the Exact Values Ledger, Errors & Workarounds and the whole-history Open Questions sweep exist for them.
- The latest mention wins. Write a changed value current first, `x = current (was old)`; never leave two values looking current.
- Strong models treat the budget as a ceiling and stop early; weak ones overrun it. `length_ratio` and the guard correct for both.
- No passwords, tokens, keys, private keys, raw logs or base64 in a handoff; write `<redacted>` in place of a secret and keep the rest of the line.

## Verification

- Seven sections present: Context / Goal, Decisions Made (ADR), Thresholds & Limits, Exact Values Ledger, Errors & Workarounds, Key State, Open Questions / Next Steps (with a Resume point).
- Every number, ID, path, port, version, threshold and hostname appears verbatim with units, current value first.
- Every pending item names its owner, what it waits on, and when to resume.
- A fresh turn reading only the handoff can resume without re-discovering anything.

## Compaction Prompt

The template is in `compaction-prompt.md` (v2.3.3). `calibrate.py` reads it from there.
