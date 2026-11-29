#!/usr/bin/env python3
"""Reference helpers for the context-handoff-adr v2.3.3 procedure changes.

Stdlib only. Token estimates are characters / 4, the same estimator the skill uses.

  request_budget()      sizing: real-session target, then length correction, then the request floor LAST
  fit_length_model()    actual = a * request**k, from first-attempt, guard-passing handoffs only
  guard()               v2.3.2 Handoff Guard (near_empty, template_echo, over_long)
  limit_candidates()    deterministic threshold/limit sweep for the optional checklist block
  checklist_block()     text to insert between the history and the compaction prompt
  missing_candidates()  monitoring only: candidates whose numbers never reached the handoff

Run this file to execute the self-test.
"""
from __future__ import annotations

import math
import re


def est_tokens(text: str) -> float:
    return len(text or "") / 4.0


# ----------------------------------------------------------------------------- sizing

def real_target(history_tokens: float, window: float, cap_fraction: float = 0.05,
                abs_cap: float = 8000, ref_tokens: float = 2000, ref_history: float = 25000,
                min_tokens: float = 600) -> float:
    """Sublinear target for real sessions, anchored at the one measured point (~2,000 tokens at ~25-30K).
    Unvalidated above 30K: check it on one 60-160K real session before trusting it there."""
    t = ref_tokens * math.sqrt(history_tokens / ref_history)
    return max(min_tokens, min(t, cap_fraction * window, abs_cap))


def fit_length_model(points):
    """points: [(requested_tokens, actual_tokens)] from FIRST attempts that PASSED the guard.
    Never feed retries or failed handoffs in. One request size gives k=1 (the old scalar ratio)."""
    pts = [(float(r), float(a)) for r, a in points if r > 0 and a > 0]
    if not pts:
        return None
    if len({r for r, _ in pts}) == 1:
        r = pts[0][0]
        return {"a": sum(a for _, a in pts) / len(pts) / r, "k": 1.0}
    xs = [math.log(r) for r, _ in pts]
    ys = [math.log(a) for _, a in pts]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    k = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)
    return {"a": math.exp(my - k * mx), "k": k}


def request_for_target(target: float, model=None, lo: float = 0.5, hi: float = 2.0,
                       min_k: float = 0.15) -> float:
    """Invert actual = a * request**k, clamped to [lo*target, hi*target].
    Near-inelastic models (k < min_k, e.g. Claude ~0.05) get the target as-is: their output barely
    responds to the request, so chasing it only distorts the length instruction."""
    if not model or model.get("k", 1.0) < min_k:
        return target
    r = (target / model["a"]) ** (1.0 / model["k"])
    return min(max(r, lo * target), hi * target)


def request_budget(history_tokens: float, window: float, model=None, real_session: bool = True,
                   request_floor: float = 2000, real_min_history: float = 20000, legacy=None) -> int:
    """The {budget} to send. The floor is applied LAST, to the request itself, so a stale or
    miscalibrated length correction can never push a real-session request below it."""
    if real_session:
        target = real_target(history_tokens, window)
    else:
        p = legacy or {"budget_ratio": 0.04, "budget_floor": 400, "budget_cap_fraction": 0.05}
        target = max(p["budget_floor"],
                     min(p["budget_ratio"] * history_tokens, p["budget_cap_fraction"] * window))
    req = request_for_target(target, model)
    if real_session and history_tokens >= real_min_history:
        req = max(req, request_floor)
    return int(round(req))


def v22_documented_budget(history_tokens, window, ratio, floor, cap_fraction, length_ratio):
    """The v2.2 Sizing Rule exactly as written: clamp(ratio*H, floor, cap*W) / length_ratio.
    Note the floor is applied BEFORE the division."""
    return max(floor, min(ratio * history_tokens, cap_fraction * window)) / length_ratio


# ----------------------------------------------------------------------------- guard (v2.3.2)

CORE_HEADINGS = ("ADR Context Handoff", "Decisions", "Exact Values Ledger", "Open Questions")

# v2.3.2: Literal instruction / placeholder markers from the system prompt template.
# A model that echoes the prompt template verbatim (seen on partial-offload local models
# with thinking disabled) satisfies CORE_HEADINGS and token count while carrying zero
# real session state. Matching >= 2 distinct markers flags 'template_echo'.
TEMPLATE_ECHO_MARKERS = (
    "the objective, in one or two sentences.",
    "one line per decision: **decision:** what stands now",
    "<what> = <value>",
    "<what> = <current> (was <first>",
    "<what failed> (<exact error or cause>)",
    "<what is pending> | owner:",
    "<what it governs>: <condition> <value with unit>",
    "one line per workstream: done, in progress, or blocked, naming files or artifacts",
    "standing rules and user preferences: one line each, in the user's words.",
    "sweep the whole history, not only the final turns, for everything still unfinished",
    # v2.3.3: the writing guide's example lines (an echo of them is not session state)
    "resize with libvips lanczos3",
    "re-ran with --cacert certs/lab-ca.pem",
    "30d is already the default, so setting it would free no disk",
)


def is_template_echo(text: str, cands=None, min_marker_hits: int = 2,
                     min_cands: int = 5, max_missing_ratio: float = 0.85) -> bool:
    """Return True if text appears to be an echoed compaction prompt template rather than real state."""
    lower = (text or "").lower()
    hits = sum(1 for m in TEMPLATE_ECHO_MARKERS if m in lower)
    if hits >= min_marker_hits:
        return True
    if cands and len(cands) >= min_cands:
        missed = len(missing_candidates(text or "", cands))
        if (missed / len(cands)) >= max_missing_ratio:
            return True
    return False


def guard(text: str, budget: float, cands=None) -> str:
    """'near_empty' / 'template_echo' -> retry once at 2 x budget (or stronger model); if that fails too, keep history.
    'over_long' -> flag only; never run a second shorten pass."""
    t = est_tokens(text)
    missing = sum(1 for h in CORE_HEADINGS if h not in (text or ""))
    if t < max(80, 0.15 * budget) or missing >= 2:
        return "near_empty"
    if is_template_echo(text, cands=cands):
        return "template_echo"
    if t > 1.25 * budget:
        return "over_long"
    return "ok"


# ----------------------------------------------------------------------------- limit sweep

_UNIT = (r"(?:%|percent|ms|msec|s|sec|secs|seconds?|min|mins|minutes?|h|hr|hrs|hours?|days?|weeks?|"
         r"[KMGT]i?B|[KMG]?bps|req/s|req/min|rps|qps|/s|/min|/h|/day|per (?:second|minute|hour|day)|"
         r"k?Wh|[kM]?W|mV|V|mA|A|°C|°F|[kMG]?Hz|rpm|x|tokens?|retries|attempts|requests?|"
         r"connections?|workers?|threads?|lines?|chars?|characters?)")
_NUM_UNIT = re.compile(r"(?<![\w.])\d+(?:\.\d+)?\s?" + _UNIT + r"(?![A-Za-z0-9])")
_COMPARE = re.compile(r"(?<![-=<>])(?:>=|<=|≥|≤|>|<)\s?\d")
_KV_NUM = re.compile(r"[A-Za-z][\w.\-]*\s*[:=]\s*\d+(?:\.\d+)?(?![\w.])")
_CLOCK = re.compile(r"\b(?:[01]?\d|2[0-3]):[0-5]\d\b")
_SCHED = re.compile(r"(?i)\b(?:at|every|daily|nightly|hourly|cron|schedul\w*)\b")
_CUE = re.compile(
    r"(?i)\b(?:threshold|limits?|max|maximum|min|minimum|cap|capped|ceiling|floor|at least|at most|"
    r"no more than|up to|above|below|over|under|exceed\w*|timeout|time out|ttl|expir\w*|retr(?:y|ies)|"
    r"backoff|back off|delay|interval|every|cron|schedul\w*|nightly|daily|hourly|rate|quota|budget|"
    r"alert\w*|alarm\w*|warn\w*|trigger\w*|trip\w*|retention|deadline|within)\b")
_STRONG = re.compile(r"(?i)\b(?:threshold|limit|alert|alarm|trigger|timeout|ttl|quota|retention|cap|max|min|warn)")
# v2.3 (narrowed): named credential shapes only. Bare 32+ hex and 40+ base64-alphabet runs are NOT treated
# as secrets any more, so commit hashes, Drive/file IDs, checksums and UUIDs survive. A long base64-looking run
# only counts when it has '+' or '=' padding AND mixes upper, lower and digits (typical of encoded keys).
_NAMED_SECRET = re.compile(
    r"\b(?:password|passwd|pwd|secret|client[_-]?secret|api[_-]?key|access[_-]?key|private[_-]?key|"
    r"auth[_-]?token|access[_-]?token|refresh[_-]?token)\s*[:=]\s*\S|"
    r"\bbearer\s+[A-Za-z0-9._~+/=-]{16,}|\bauthorization\s*:\s*\S|"
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|AGE-SECRET-KEY-1[0-9A-Z]{20,}|\bAKIA[0-9A-Z]{16}\b|"
    r"\bgh[pousr]_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{30,}|\bglpat-[A-Za-z0-9_-]{20,}|"
    r"\bsk-[A-Za-z0-9_-]{20,}|\bxai-[A-Za-z0-9_-]{20,}|\bxox[abposr]-[A-Za-z0-9-]{10,}|\bAIza[0-9A-Za-z_-]{35}\b|"
    r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.", re.I)
_B64_RUN = re.compile(r"[A-Za-z0-9+/]{40,}={0,2}")


def _is_encoded_key(run: str) -> bool:
    if not ("+" in run or run.endswith("=")):
        return False
    return bool(re.search(r"[A-Z]", run) and re.search(r"[a-z]", run) and re.search(r"\d", run))


class _SecretMatcher:
    """search(text) is truthy if text looks like it carries a credential."""
    def search(self, text):
        text = text or ""
        return _NAMED_SECRET.search(text) or next((m for m in _B64_RUN.finditer(text) if _is_encoded_key(m.group())), None)


_SECRET = _SecretMatcher()


def redact(text: str) -> str:
    """In-place redaction for a finished handoff: replace each credential with <redacted>, keep the line."""
    text = _NAMED_SECRET.sub("<redacted>", text or "")
    return _B64_RUN.sub(lambda m: "<redacted>" if _is_encoded_key(m.group()) else m.group(), text)


def _segments(text: str):
    for line in (text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        if len(line) <= 240:
            yield line
        else:
            for part in re.split(r"(?<=[.;!?])\s+", line):
                if part.strip():
                    yield part.strip()


def _clip(seg: str, width: int = 160) -> str:
    if len(seg) <= width:
        return seg
    m = _NUM_UNIT.search(seg) or _COMPARE.search(seg) or _KV_NUM.search(seg) or _CLOCK.search(seg)
    c = m.start() if m else 0
    start = max(0, min(c - width // 2, len(seg) - width))
    return ("..." if start else "") + seg[start:start + width] + ("..." if start + width < len(seg) else "")


def limit_candidates(history, max_lines: int = 60):
    """history: a string, or a list of (role, text). Returns candidate lines in transcript order.
    A segment qualifies if it has a number with a unit, a comparator, a `key: number` pair, or a
    clock time with a schedule word, AND a limit/schedule cue word. Any segment that looks like it
    carries a secret is dropped whole, never redacted in place."""
    msgs = [("", history)] if isinstance(history, str) else list(history)
    found, seen, pos = [], set(), 0
    for role, text in msgs:
        for seg in _segments(text):
            pos += 1
            if _SECRET.search(seg):
                continue
            norm = re.sub(r"[_\-]", " ", seg)  # so poll_interval / max-retries hit the cue words
            numeric = _NUM_UNIT.search(seg) or _COMPARE.search(seg) or _KV_NUM.search(seg)
            clock = _CLOCK.search(seg) and _SCHED.search(seg)
            if not (numeric or clock) or not _CUE.search(norm):
                continue
            clip = _clip(seg)
            key = re.sub(r"\s+", " ", clip.lower())
            if key in seen:
                continue
            seen.add(key)
            score = ((2 if _STRONG.search(norm) else 0) + (1 if _COMPARE.search(seg) else 0)
                     + (1 if role in ("user", "assistant") else 0) - (1 if len(seg) > 200 else 0))
            found.append((pos, score, clip))
    if len(found) > max_lines:
        found = sorted(sorted(found, key=lambda t: (-t[1], t[0]))[:max_lines], key=lambda t: t[0])
    return [c for _, _, c in found]


def checklist_block(cands) -> str:
    """Insert between the history and the compaction prompt. Empty string if there is nothing."""
    if not cands:
        return ""
    lines = "\n".join(f"- {c}" for c in cands)
    return ("Checklist (auto-extracted by the runtime from the history above; may include noise, "
            "examples and old values; later lines are newer):\n" + lines + "\n"
            "Every line above that is a real threshold, limit or schedule from this session must appear "
            "under Thresholds & Limits with its current value (`old -> new` if it changed). Skip noise. "
            "Do not copy this list into the handoff.")


_NUMS = re.compile(r"\b(?:[01]?\d|2[0-3]):[0-5]\d\b|\d+(?:\.\d+)?")


def missing_candidates(handoff: str, cands):
    """Monitoring only (log it, do not append it): candidates none of whose numbers appear in the handoff."""
    out = []
    for c in cands:
        nums = set(_NUMS.findall(c))
        if nums and not any(re.search(rf"(?<![\d.]){re.escape(n)}(?![\d.])", handoff or "") for n in nums):
            out.append(c)
    return out


# ----------------------------------------------------------------------------- self-test

if __name__ == "__main__":
    # Obviously fake credentials for the self-test, assembled at runtime so this file contains no credential-shaped
    # literal. None of these is, or was ever, a real key.
    FAKE_SK = "sk" + "-" + "FAKE" * 6
    FAKE_XAI = "xai" + "-" + "FAKE" * 6
    FAKE_GHP = "ghp" + "_" + "FAKE" * 9
    FAKE_AKIA = "AKIA" + "FAKE" * 4
    FAKE_AGE = "AGE-SECRET" + "-KEY-1" + "FAKE" * 6
    FAKE_B64 = "FAKE+base64+" + "Fake0" * 8 + "=="
    # 1) The sizing-order discrepancy, on a 28.0K-token real session (Grok 256K window).
    documented = v22_documented_budget(28000, 256000, 0.03, 2000, 0.05, 1.61)
    print(f"v2.2 rule as written, floor 2000, shipped Grok length_ratio 1.61 -> request {documented:.0f}")
    grok_v22 = fit_length_model([(523, 1014), (2000, 2102), (4000, 3209)])
    claude = fit_length_model([(922, 2015), (1845, 2177), (3691, 2233), (7383, 2226)])
    print(f"Grok v2.2 fit: a={grok_v22['a']:.1f} k={grok_v22['k']:.2f}; Claude fit: k={claude['k']:.2f}")
    for H in (27400, 50000, 164000):
        print(f"H={H:>6}: target {real_target(H, 256000):.0f}; request no-model {request_budget(H, 256000)}, "
              f"Grok-v2.2 {request_budget(H, 256000, grok_v22)}, Claude {request_budget(H, 200000, claude)}")
    assert round(documented) == 1242
    assert request_budget(27400, 256000, grok_v22) == 2000          # floor wins after correction
    assert request_budget(27400, 200000, claude) == 2094            # inelastic: target as-is

    # 2) Guard behaviour is unchanged.
    good = ("## ADR Context Handoff\n### Decisions Made (ADR)\n### Exact Values Ledger\n"
            "### Open Questions / Next Steps\n" + "x" * 8000)
    assert guard(".", 2000) == "near_empty"
    assert guard("## ADR Context Handoff\n### Decisions\n" + "y" * 400, 2000) == "near_empty"
    assert guard(good, 2000) == "ok"
    assert guard(good + "z" * 4000, 2000) == "over_long"
    echoed_template = (
        "## ADR Context Handoff\n"
        "### Context / Goal\n- The objective, in one or two sentences.\n"
        "### Decisions Made (ADR)\n- One line per decision: **Decision:** what stands now; **Rationale:** why\n"
        "### Thresholds & Limits\n- <what it governs>: <condition> <value with unit> -> <consequence>\n"
        "### Exact Values Ledger\n- One line per exact current value: `<what> = <value>`.\n"
        "### Errors & Workarounds\n- <what failed> (<exact error or cause>) -> <fix>\n"
        "### Open Questions / Next Steps\n- <what is pending> | owner: <user>\n" + "x" * 1600
    )
    assert guard(echoed_template, 1600) == "template_echo"
    echoed_guide = good + "\n- **Decision:** resize with libvips Lanczos3; 500 JPEGs took 41.2 s\n- upload.sh -> re-ran with --cacert certs/lab-ca.pem\n"
    assert guard(echoed_guide, 2000) == "template_echo"
    # Also verify candidate-miss fail-safe (>=5 cands, >=85% missing -> template_echo)
    sample_cands = [f"threshold_{i}: max {10 + i} ms -> abort" for i in range(6)]
    assert guard(good, 2000, cands=sample_cands) == "template_echo"
    good_with_nums = good + "\n" + "\n".join(f"- limit {10 + i} ms" for i in range(6))
    assert guard(good_with_nums, 2000, cands=sample_cands) == "ok"

    # 3) Limit sweep on a toy transcript.
    demo = [
        ("user", "Set up the battery monitor. Alert me if the pack drops below 20% and never charge above 90%."),
        ("assistant", "I'll write the config and run the service on port 8443."),
        ("tool", "config.yaml:\n  poll_interval: 30s\n  max_retries: 5\n  timeout: 15 s\n  log_dir: /var/log/bms"),
        ("tool", "Filesystem Size Used Avail Use% Mounted\n/dev/sda1 100G 91G 9G 91% /"),
        ("tool", "api_key = " + FAKE_SK + " max 100 requests"),
        ("user", "The 15 s timeout is too short, raise it to 120 s."),
        ("assistant", "Done. Nightly backup is scheduled at 02:30; retention is 14 days."),
        ("tool", "usage: tool [--max-depth N] [--verbose]\n  --max-depth N   maximum recursion depth (default: 8)"),
    ]
    cands = limit_candidates(demo)
    print("\nCandidates:")
    for c in cands:
        print("  -", c)
    joined = "\n".join(cands)
    assert "20%" in joined and "poll_interval: 30s" in joined and "max_retries: 5" in joined
    assert "120 s" in joined and "02:30" in joined
    assert "sk-" not in joined and "91%" not in joined and "8443" not in joined
    handoff = "### Thresholds & Limits\n- battery alert = below 20%\n- BMS timeout = 15 s -> 120 s"
    print("\nMissing from a thin handoff (monitoring):")
    for c in missing_candidates(handoff, cands):
        print("  -", c)
    print("\nChecklist block preview:\n" + checklist_block(cands[:2]))
    # 4) v2.3 narrowed secret filter: commit hashes / file IDs survive, credentials are dropped.
    keep = ["commit 0123456789abcdef0123456789abcdef01234567 fixed the 30 s timeout",
            "file id EXAMPLE-file-id-00000000000000000 retention 14 days",
            "sha256 0000000000000000000000000000000000000000000000000000000000000000 max 5 retries",
            "uuid 00000000-0000-4000-8000-000000000000 timeout 60s",
            "path /tmp/example/attachments/0123456789abcdef0123456789abcdef limit 10 requests"]
    drop = ["export EXAMPLE_API_KEY=" + FAKE_XAI + " timeout 30s",
            "api_key: not-a-real-password max 100 requests", "Authorization: " + "Bear" + "er " + "FAKE" * 5 + " limit 5",
            "token " + FAKE_GHP + " retry 3",
            "key " + FAKE_B64 + " cap 9 GB",
            FAKE_AGE + " max 2", FAKE_AKIA + " limit 4"]
    for k in keep:
        assert not _SECRET.search(k), k
        assert limit_candidates(k), ("candidate lost", k)
    for d in drop:
        assert _SECRET.search(d), d
        assert not limit_candidates(d), ("secret leaked", d)
    assert FAKE_XAI not in redact(drop[0]) and "<redacted>" in redact(drop[0])
    assert "0123456789abcdef0123456789abcdef01234567" in redact(keep[0])
    print("narrowed secret filter: %d kept, %d dropped" % (len(keep), len(drop)))
    print("\nself-test passed")
