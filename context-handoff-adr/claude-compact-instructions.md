## Compact Instructions

When compacting, keep all the standard summary sections and add these parts of the context-handoff-adr skill (v2.3.3):

- **Thresholds & Limits:** one line per number tied to a condition, limit or schedule, even if said once in passing or only in tool output: `<what it governs>: <condition> <value with unit> -> <consequence>` (alert levels, percentages, timeouts, retries, rate limits, caps, schedules).
- **Exact Values Ledger:** one line per exact current value, written `<what> = <value>`. Include ports, paths, hostnames, IDs and file names, commit hashes, versions, model names, commands and flags, measured numbers and counts. Copy verbatim and never round.
- **Errors & Workarounds:** one line per error or failed approach: `<what failed> (<exact error or cause>) -> <fix or workaround used>`, or `-> unresolved`. Never drop these lines.
- **Decisions & Latest mention wins:** write every changed decision or value current first, `x = current (was old) — Rationale: why it stands (preserve exact ratios, limits, licenses, measurements, or root causes verbatim)`, so no fact has two current values and the reasoning behind a change is never lost.
- **Open Questions / Next Steps:** start with a resume point (the user's last request, what was in progress, the next action), then sweep the whole conversation for anything still pending: `<item> | owner | waiting on | resume when`. Never shorten this part.

Never include passwords, tokens, API keys, raw logs or base64; write `<redacted>` in place of a secret.
