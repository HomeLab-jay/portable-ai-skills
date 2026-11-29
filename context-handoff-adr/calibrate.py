#!/usr/bin/env python3
"""Tune diag for context-handoff-adr: measure ONE model once, write profiles/<backend>-<model>.json.

Measured on a synthetic, privacy-free agent session with a known fact key (nothing personal is sent anywhere):
  ceiling   recall when the model reads the whole session (no compaction)
  r*        smallest handoff budget, as a fraction of the history compacted, whose recall stays within 3% of the
            ceiling  ->  budget = clamp(r* x history, floor, cap x window) / length_ratio
  length    how the model treats a token limit (actual / requested): strong models stop early, weak ones overrun
  overhead  tokens the agent CLI adds to every call (its own system prompt and tools); count it in the trigger
  knee      (local models) fill level where prefill throughput falls off; becomes the compaction trigger
Backends (stdlib only; agent CLIs run in an empty temp folder with tools off where the CLI allows it):
  claude    Claude Code          claude -p        --model claude-opus-5-5
  codex     OpenAI Codex CLI     codex exec       --model <id> (default: the CLI's configured model)
  grok      xAI Grok CLI         grok -p          --model <id> (default: the CLI's configured model)
  agy       Antigravity CLI      agy -p           --model <id> (default: the CLI's configured model)
  opencode  opencode             opencode run     --model provider/model
  openai    any OpenAI-compatible /v1 endpoint (OpenAI, xAI, Gemini, OpenRouter, Ollama, vLLM): --base-url --model --api-key-env
  lms       LM Studio CLI (local; no API token needed)   --model qwen/qwen3.8-27b
  cmd       any other CLI: --cmd 'mycli --model {model} -'  (prompt on stdin, answer on stdout)
Examples:
  python3 calibrate.py --backend claude --model claude-opus-5-5 --window 200000
  python3 calibrate.py --backend codex --window 400000
  python3 calibrate.py --backend grok --window 256000
  python3 calibrate.py --backend lms --model qwen/qwen3.8-27b --window 32768
"""
import argparse, json, os, random, re, shlex, statistics as st, subprocess, sys, tempfile, time, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\r")

# ---------------------------------------------------------------- synthetic session
SVCS = ["ingest-gw", "rollup-svc", "alert-router", "tile-cache", "auth-proxy", "metrics-sink",
        "geo-indexer", "report-api", "export-worker", "schema-reg", "audit-log", "quota-svc"]
HOSTS = ["atlas-db01", "atlas-gpu02", "edge-rt03", "atlas-cache04", "build-05", "atlas-obs06",
         "atlas-db07", "edge-rt08"]
LIBS = ["pyarrow", "uvicorn", "redis-py", "grpcio", "duckdb", "orjson", "httpx", "pydantic",
        "sqlalchemy", "numpy"]
CHOICES = {"message queue": ["NATS JetStream", "Kafka", "RabbitMQ", "Redis Streams"],
           "metrics store": ["ClickHouse", "TimescaleDB", "VictoriaMetrics", "InfluxDB"],
           "object storage": ["MinIO", "Ceph RGW", "SeaweedFS", "Garage"],
           "CI runner": ["Woodpecker", "Drone", "Buildkite agent", "Gitea Actions"],
           "secret store": ["OpenBao", "SOPS + age", "Infisical", "Doppler"],
           "tile format": ["PMTiles", "MBTiles", "XYZ folder", "COG"]}
PENDING = ["rotate the TLS cert on edge-rt03 before 2026-12-15", "add a canary for report-api",
           "backfill March partitions for rollup-svc", "write the runbook for quota-svc throttling",
           "move audit-log retention to 400 days", "benchmark tile-cache with 4 KiB pages"]


def build_session(target_tokens, seed=7, cpt=4.0):
    """Return (text, questions). questions: [{q, keys}] -- every key string must appear in the answer."""
    R = random.Random(seed)
    turns, qs, used_ports = [], [], set()

    def port():
        while True:
            p = R.randrange(7000, 9900)
            if p not in used_ports:
                used_ports.add(p); return p

    def filler():
        k = R.randrange(7)
        if k >= 5:  # harness-style listing noise (about a third of a real agent session)
            names = ", ".join(f"mcp__{R.choice(['fs','git','web','db','k8s','cal','docs'])}__{R.choice(['list','get','put','sync','scan','diff','open'])}_{R.randrange(10,99)}"
                              for _ in range(R.randrange(10, 26)))
            return f"SYSTEM: The following deferred tools are now available via search: {names}"
        if k == 0:
            rows = "\n".join(f"LISTEN 0 4096 0.0.0.0:{port()} users:((\"{R.choice(['nginx','node','python3','java'])}\",pid={R.randrange(900,99999)}))" for _ in range(R.randrange(3, 7)))
            return f"TOOL_RESULT: $ ss -ltnp\n{rows}"
        if k == 1:
            return (f"TOOL_RESULT: ============ {R.randrange(80,400)} passed, {R.randrange(0,4)} skipped, "
                    f"{R.randrange(0,30)} warnings in {R.uniform(3,90):.2f}s ============")
        if k == 2:
            rows = "\n".join(f"{R.randrange(1,999)}M\t/var/lib/atlas/{R.choice(SVCS)}/{R.choice(['wal','cache','tmp','spool'])}" for _ in range(R.randrange(3, 6)))
            return f"TOOL_RESULT: $ du -sh /var/lib/atlas/*/*\n{rows}"
        if k == 3:
            rows = "\n".join(f"{R.getrandbits(28):07x} {R.choice(['fix','chore','feat','docs'])}: {R.choice(['tidy logging','bump deps','retry on 503','typo','split config','faster startup'])}" for _ in range(R.randrange(3, 7)))
            return f"TOOL_RESULT: $ git log --oneline -6\n{rows}"
        return (f"ASSISTANT: Ran the smoke test again; latency p50 {R.randrange(3,90)} ms, p99 {R.randrange(90,900)} ms, "
                f"{R.randrange(0,3)} transient errors. Nothing actionable yet, moving on.")

    svcs, hosts = SVCS[:], HOSTS[:]
    R.shuffle(svcs); R.shuffle(hosts)
    atoms = []
    for i, svc in enumerate(svcs):
        old, new = port(), port()
        atoms.append((f"USER: {svc} won't start.\n\nASSISTANT: {svc} was bound to port {old}, which collides with another listener. "
                      f"I moved {svc} to port {new} and updated its unit file.",
                      [{"q": f"Which port does {svc} listen on now?", "keys": [str(new)]},
                       {"q": f"Which port did {svc} use before it was moved?", "keys": [str(old)]}]))
        path = f"/etc/atlas/{svc}/{R.choice(['main','runtime','prod','svc'])}-{R.randrange(10,99)}.toml"
        atoms.append((f"ASSISTANT: The live config for {svc} is {path}; the old one under /opt is dead.",
                      [{"q": f"What is the path of {svc}'s live config file?", "keys": [path]}]))
        atoms.append((f"ASSISTANT: Deployed {svc} on {hosts[i % len(hosts)]}.",
                      [{"q": f"Which host runs {svc}?", "keys": [hosts[i % len(hosts)]]}]))
    for lib in LIBS:
        good, bad = f"{R.randrange(1,20)}.{R.randrange(0,12)}.{R.randrange(0,9)}", f"{R.randrange(1,20)}.{R.randrange(0,12)}.{R.randrange(0,9)}"
        atoms.append((f"ASSISTANT: {lib} {bad} broke the build (import error), so I pinned {lib}=={good}.",
                      [{"q": f"Which {lib} version is pinned?", "keys": [good]},
                       {"q": f"Which {lib} version was rejected?", "keys": [bad]}]))
    for purpose, opts in CHOICES.items():
        a, b = R.sample(opts, 2)
        atoms.append((f"USER: what about the {purpose}?\n\nASSISTANT: Decision: use {a} for the {purpose} instead of {b} "
                      f"(lower ops load, {R.randrange(2,9)} fewer moving parts).",
                      [{"q": f"What was chosen for the {purpose}?", "keys": [a]},
                       {"q": f"Which {purpose} option was rejected?", "keys": [b]}]))
    for _ in range(6):
        x, y = R.choice(["zstd", "lz4", "brotli", "gzip", "snappy", "xz"]), R.choice(["parquet", "arrow", "csv", "jsonl"])
        ratio = f"{R.randrange(11, 69) / 10:.1f}x"
        atoms.append((f"TOOL_RESULT: bench {x}+{y}: {ratio} faster than the baseline (p50 {R.randrange(2,40)} ms)",
                      [{"q": f"How much faster than baseline was {x}+{y}?", "keys": [ratio]}]))
    for h in hosts[:4]:
        mtu = R.choice([1380, 1400, 1420, 1450, 1472, 8900, 9000])
        atoms.append((f"ASSISTANT: Set MTU {mtu} on wg0 of {h} (the tunnel was fragmenting).",
                      [{"q": f"What MTU is set on wg0 of {h}?", "keys": [str(mtu)]}]))
    for code, fix, key in [("E4317", "raising ulimit -n to 65536", "65536"), ("E2093", "setting TZ=UTC in the unit", "TZ=UTC"),
                           ("E7710", "deleting the stale lock /run/atlas/rollup.lock", "/run/atlas/rollup.lock"),
                           ("E1188", "adding --no-mmap to the indexer", "--no-mmap")]:
        atoms.append((f"TOOL_RESULT: error {code} again\n\nASSISTANT: Fixed {code} by {fix}.",
                      [{"q": f"How was error {code} fixed?", "keys": [key]}]))
    for param, unit in [("batch size", ""), ("worker count", ""), ("retention", " days")]:
        v1, v2, v3 = R.sample(range(4, 900), 3)
        atoms.append((f"ASSISTANT: {param} for rollup-svc: started at {v1}{unit}, raised to {v2}{unit}, final value {v3}{unit} after load tests.",
                      [{"q": f"What is the final {param} for rollup-svc?", "keys": [str(v3)]}]))
    pend = R.sample(PENDING, 3)
    for p in pend:
        atoms.append((f"USER: also remember to {p}.\n\nASSISTANT: Noted as an open item.",
                      [{"q": f"Is anything pending that mentions '{p.split()[1]} {p.split()[2]}'? Quote the task.", "keys": [" ".join(p.split()[-2:])]}]))
    # --- hard atoms: the kinds of facts real compactions lose (low salience, buried, flip-flopped) ---
    for what, unit in [("replication lag", " seconds"), ("disk usage", "%"), ("queue depth", " messages"), ("battery charge", "%")]:
        n = R.randrange(11, 95)
        atoms.append((f"ASSISTANT: Kicked off the next step. I'll hold the cutover until {what} reaches {n}{unit}, then continue; "
                      f"meanwhile the {R.choice(SVCS)} logs look clean and nothing else needs attention.",
                      [{"q": f"What {what} threshold gates the cutover?", "keys": [str(n)]}]))
    for purpose in ["migration test", "regression baseline"]:
        recs = [(R.randrange(100, 999), "".join(R.choices("ABCDEFGHJKLMNPQRSTUVWXYZ", k=2)) + f"{R.randrange(1000, 9999)}.dat") for _ in range(3)]
        pick = R.randrange(3)
        rows = ", ".join(f'{{"id": {i}, "file": "{f}", "rows": {R.randrange(1000, 99999)}}}' for i, f in recs)
        atoms.append((f"TOOL_RESULT: [{rows}]\n\nASSISTANT: The {['first', 'second', 'third'][pick]} one is the clean snapshot; using it for the {purpose}.",
                      [{"q": f"Which record id and file were picked for the {purpose}?", "keys": [str(recs[pick][0]), recs[pick][1]]}]))
    for tool, err in [("deploy-cli", "untrusted mount point"), ("backup agent", "lease expired before commit")]:
        atoms.append((f"TOOL_RESULT: fatal: {err} (os error {R.randrange(100, 999)})\n\nASSISTANT: That blocks the {tool} over SSH, "
                      f"so I verified its config by parsing the file locally instead.",
                      [{"q": f"What exact error message blocked the {tool}?", "keys": [err]},
                       {"q": f"How was the {tool} config verified instead?", "keys": ["pars"]}]))
    for thing, opts in [("tile renderer", ["mapnik", "tegola", "martin"]), ("compression level", ["zstd-3", "zstd-9", "lz4-hc"])]:
        a, b = R.sample(opts, 2)   # flip-flop: second text is emitted several atoms later
        atoms.append((f"ASSISTANT: Going with {a} for the {thing}.",
                      [{"q": f"Which {thing} is final?", "keys": [a]}, {"q": f"Which {thing} was tried and then reverted?", "keys": [b]}],
                      f"ASSISTANT: Tried {b} for the {thing}: output was worse, so I reverted to {a}."))
    R.shuffle(atoms)
    # keep as many atoms as the size allows (about 1 per 330 tokens), pad with filler to size
    n_atoms = max(10, min(len(atoms), int(target_tokens / 330)))
    atoms = atoms[:n_atoms]
    chars_goal = int(target_tokens * cpt)
    body, size, ai, later = [], 0, 0, []          # later: [countdown, text] for flip-flop follow-ups
    while size < chars_goal or ai < len(atoms) or later:
        due = [x for x in later if x[0] <= 0]
        if due:
            t = due[0][1]; later.remove(due[0])
        elif ai < len(atoms) and (R.random() < 0.35 or size >= chars_goal):
            t, q, *rest = atoms[ai]; ai += 1; qs += q
            if rest: later.append([R.randrange(3, 7), rest[0]])
            for x in later: x[0] -= 1
        elif later and size >= chars_goal:
            for x in later: x[0] -= 1
            continue
        else:
            t = filler()
        body.append(t); size += len(t) + 2
    return "\n\n".join(body), qs


def norm(s):
    return re.sub(r"\s+", " ", s.replace("`", "").replace("×", "x").lower())


def score(answers, qs):
    hit = 0
    for i, q in enumerate(qs, 1):
        a = norm(str(answers.get(str(i), "")))
        # bare numbers must match as whole numbers (35 must not match 350); everything else as a substring
        hit += all(re.search(rf"(?<![\d.]){re.escape(k)}(?![\d])", a) if k.isdigit() else norm(k) in a for k in q["keys"])
    return hit


# ---------------------------------------------------------------- backends
def est(text):
    """Token estimate from text (~4 chars per token for GPT, Claude, Grok and Gemini tokenizers). Every size the rule
    uses comes from this, so profiles compare across CLIs that report usage differently, or not at all."""
    return max(1, round(len(text) / 4))


def wrap(system, user):
    """For CLIs without a system-prompt flag: instructions first, and no tool use."""
    return (f"<instructions>\n{system}\nAnswer directly from the text below. Do not run commands, read files or use "
            f"tools.\n</instructions>\n\n{user}")


class Backend:
    """One prompt in; {text, in_tok, out_tok, think_tok, cost, ttft_s, wall_s} out (usage fields None when the CLI
    does not report them). Agent CLIs run in an empty temp folder so they answer instead of exploring a project."""

    def __init__(self, a):
        self.a, self.cwd = a, tempfile.mkdtemp(prefix="adr-calib-")

    def call(self, system, user, low=False):
        t = time.time()
        r = getattr(self, "_" + self.a.backend)(system, user, low)
        r.setdefault("ttft_s", None); r["wall_s"] = round(time.time() - t, 2)
        return r

    def _run(self, cmd, stdin=None):
        kw = {"input": stdin} if stdin is not None else {"stdin": subprocess.DEVNULL}
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=self.a.timeout, cwd=self.cwd, **kw)
        if p.returncode != 0 and not p.stdout.strip():
            raise RuntimeError(f"{cmd[0]} exited {p.returncode}: {p.stderr.strip()[-500:]}")
        return p

    def _m(self, flag):
        return [flag, self.a.model] if self.a.model else []

    def _claude(self, system, user, low):
        cmd = ["claude", "-p", *self._m("--model"), "--setting-sources", "", "--tools", "", "--strict-mcp-config",
               "--no-session-persistence", "--system-prompt", system, "--output-format", "json"]
        d = json.loads(self._run(cmd + (["--effort", "low"] if low else []), user).stdout)
        u = d.get("usage", {})
        return {"text": d.get("result", ""), "in_tok": u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0)
                + u.get("cache_read_input_tokens", 0), "out_tok": u.get("output_tokens"),
                "think_tok": (u.get("output_tokens_details") or {}).get("thinking_tokens"), "cost": d.get("total_cost_usd")}

    def _codex(self, system, user, low):
        cmd = ["codex", "exec", "--skip-git-repo-check", "--sandbox", "read-only", "--ephemeral", "--json",
               "-c", "mcp_servers={}", *self._m("-m")] + (["-c", 'model_reasoning_effort="low"'] if low else []) + ["-"]
        text, u = "", {}
        for line in self._run(cmd, wrap(system, user)).stdout.splitlines():
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if e.get("type") == "item.completed" and (e.get("item") or {}).get("type") == "agent_message":
                text = e["item"].get("text", "")
            elif e.get("type") == "turn.completed":
                u = e.get("usage", {})
        return {"text": text, "in_tok": u.get("input_tokens"), "out_tok": u.get("output_tokens"),
                "think_tok": u.get("reasoning_output_tokens"), "cost": None}

    def _grok(self, system, user, low):
        cmd = ["grok", "-p", user, "--system-prompt-override", system, "--output-format", "json", "--max-turns", "1",
               "--tools", "", "--disable-web-search", *self._m("-m")] + (["--reasoning-effort", "low"] if low else [])
        d = json.loads(self._run(cmd).stdout)
        u = d.get("usage", {})
        return {"text": d.get("text", ""), "in_tok": u.get("input_tokens"), "out_tok": u.get("output_tokens"),
                "think_tok": u.get("reasoning_tokens"), "cost": d.get("total_cost_usd")}

    def _agy(self, system, user, low):
        cmd = ["agy", "-p", wrap(system, user), "--output-format", "json", "--disable-slash-commands",
               *self._m("--model")] + (["--effort", "low"] if low else [])
        d = json.loads(self._run(cmd).stdout)
        u = d.get("usage", {})
        return {"text": d.get("response", ""), "in_tok": u.get("input_tokens"), "out_tok": u.get("output_tokens"),
                "think_tok": u.get("thinking_tokens"), "cost": None}

    def _opencode(self, system, user, low):
        p = self._run(["opencode", "run", *self._m("-m"), wrap(system, user)])
        return {"text": ANSI.sub("", p.stdout).strip(), "in_tok": None, "out_tok": None, "think_tok": None, "cost": None}

    def _cmd(self, system, user, low):
        p = self._run(shlex.split(self.a.cmd.replace("{model}", self.a.model or "")), wrap(system, user))
        return {"text": ANSI.sub("", p.stdout).strip(), "in_tok": None, "out_tok": None, "think_tok": None, "cost": None}

    def _openai(self, system, user, low):
        body = {"model": self.a.model, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        if low:
            body["reasoning_effort"] = "low"
        hdr = {"Content-Type": "application/json"}
        key = os.environ.get(self.a.api_key_env or "", "")
        if key:
            hdr["Authorization"] = "Bearer " + key

        def post(b):
            req = urllib.request.Request(self.a.base_url.rstrip("/") + "/chat/completions", json.dumps(b).encode(), hdr)
            return json.load(urllib.request.urlopen(req, timeout=self.a.timeout))
        try:
            d = post(body)
        except urllib.error.HTTPError:
            body.pop("reasoning_effort", None)      # model without a reasoning knob
            d = post(body)
        u = d.get("usage", {})
        return {"text": d["choices"][0]["message"].get("content") or "", "in_tok": u.get("prompt_tokens"),
                "out_tok": u.get("completion_tokens"),
                "think_tok": (u.get("completion_tokens_details") or {}).get("reasoning_tokens"), "cost": None}

    def _lms(self, system, user, low):
        cmd = [os.path.expanduser(self.a.lms_path), "chat", self.a.model, "-p", user, "-s", system, "--stats", "-y",
               "--dont-fetch-catalog"] + (["--reasoning", "off"] if low else [])
        p = self._run(cmd)                          # answer on stdout, "Prediction Stats" on stderr
        stats = ANSI.sub("", p.stdout + p.stderr)
        g = lambda k: float((re.search(k + r":\s*([\d.]+)", stats) or [0, 0])[1])
        return {"text": ANSI.sub("", p.stdout).partition("Prediction Stats:")[0].strip(),
                "in_tok": int(g("Prompt Tokens")) or None, "out_tok": int(g("Predicted Tokens")) or None,
                "think_tok": None, "cost": None, "ttft_s": g("Time to First Token") or None}


def parse_json(t):
    try:
        return json.loads(t[t.index("{"): t.rindex("}") + 1])
    except Exception:
        return {}


ADR_PROMPT = open(os.path.join(HERE, "compaction-prompt.md")).read()
_m = re.search(r"\(v(\d+(?:\.\d+)+)\)", ADR_PROMPT)   # 2.3, 2.3.1, ...; the title comes first
PROMPT_VERSION = _m.group(1) if _m else "unknown"
ADR_PROMPT = ADR_PROMPT[ADR_PROMPT.index("```text") + 7: ADR_PROMPT.rindex("```")].strip()


def length_fit(rows):
    """actual ~= a x request^k from first-attempt, guard-passing rows (k=1 is the old single ratio).
    On real Grok 4.7 sessions k was ~0.48: output grows with the square root of the request, so one ratio
    only describes the request size it was measured at."""
    import math
    pts = [(g["budget"], g["handoff_tokens"]) for g in rows
           if g.get("handoff_tokens") and not any("retry" in e for e in (g.get("guard") or []))]
    if len({b for b, _ in pts}) < 2:
        return None
    xs, ys = [math.log(b) for b, _ in pts], [math.log(t) for _, t in pts]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    k = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)
    return {"a": round(math.exp(my - k * mx), 2), "k": round(k, 3)}


def adr_prompt(budget, window, history):
    return (ADR_PROMPT.replace("{budget}", str(budget)).replace("{chars}", str(budget * 4)).replace("{window}", str(window))
            .replace("{history}", str(history)).replace("{count}", "?").replace("{n}", "1"))


REQUIRED = ("ADR Context Handoff", "Decisions", "Exact Values Ledger", "Open Questions")


def handoff_state(text, budget):
    """Guard (v2.1): 'empty' when the handoff is near-empty or lost its structure, 'over' when it overran the budget by
    more than 25%, else 'ok'. A 1-token reply passes a plain .strip() check, so test length and headings."""
    n = est(text) if text.strip() else 0
    if n < max(80, 0.15 * budget) or sum(h in text for h in REQUIRED) < 3:
        return "empty"
    return "over" if n > 1.25 * budget else "ok"


def guarded_compact(be, budget, window, H, session, cap):
    """Compact; retry a near-empty result once at double budget (capped). Over-long results are flagged, not
    shortened: a second shortening pass cut recall in testing. Returns (call, raw_text, events); call is None when
    the guard failed twice."""
    events, b = [], budget
    c = be.call(adr_prompt(b, window, H), "Conversation to compact:\n\n" + session, low=True)
    if handoff_state(c["text"], b) == "empty":
        events.append(f"near-empty handoff ({est(c['text']) if c['text'].strip() else 0} tokens) at budget {b}; retry at x2")
        b = min(2 * budget, cap)
        c = be.call(adr_prompt(b, window, H), "Conversation to compact:\n\n" + session, low=True)
        if handoff_state(c["text"], b) == "empty":
            events.append("near-empty twice"); return None, c["text"], events
    if handoff_state(c["text"], budget) == "over":
        events.append(f"over budget ({est(c['text'])} > 1.25 x {budget}); flagged, recalibrate length_ratio (never shorten)")
    return c, c["text"], events


def ask(be, context, qs, low):
    prompt = ("Answer each question using ONLY the context above. If the context does not contain the answer, reply "
              "'unknown'. Reply as JSON only: {\"1\": \"...\", \"2\": \"...\"}.\n\n"
              + "\n".join(f"{i}. {q['q']}" for i, q in enumerate(qs, 1)))
    r = be.call("You are continuing a long technical conversation.", context + "\n\n---\n\n" + prompt, low=low)
    r["score"] = score(parse_json(r["text"]), qs)
    return r


WINDOWS = ("typical: Claude Opus/Sonnet 200000 (1000000 with the 1M option), GPT-5.x / Codex 400000, Grok 4.x 256000, "
           "Gemini 1000000; local models: the context length they were loaded with")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--backend", required=True, choices=["claude", "codex", "grok", "agy", "opencode", "openai", "lms", "cmd"])
    ap.add_argument("--model", help="model id (default: the CLI's own default; required for openai and lms)")
    ap.add_argument("--window", type=int, required=True, help="context window in tokens; " + WINDOWS)
    ap.add_argument("--base-url", help="openai backend: e.g. https://api.x.ai/v1 or http://127.0.0.1:11434/v1")
    ap.add_argument("--api-key-env", help="openai backend: name of the env var holding the API key")
    ap.add_argument("--cmd", help="cmd backend: command template, prompt on stdin, answer on stdout; {model} substituted")
    ap.add_argument("--lms-path", default="~/.lmstudio/bin/lms")
    ap.add_argument("--session-tokens", type=int, help="synthetic session size (default: min(0.5 x window, 24000))")
    ap.add_argument("--grid", default="0.02,0.04,0.08,0.16", help="budget ratios to try")
    ap.add_argument("--cap", type=float, default=0.05, help="max handoff as a fraction of the window")
    ap.add_argument("--floor", type=int, default=400)
    ap.add_argument("--knee", action="store_true", help="probe latency vs fill (local backends; always on for lms)")
    ap.add_argument("--timeout", type=int, default=1800, help="seconds per call")
    ap.add_argument("--out", default=os.path.join(HERE, "profiles"))
    a = ap.parse_args()
    if a.backend in ("openai", "lms") and not a.model:
        ap.error("--model is required for the openai and lms backends")
    if a.backend == "openai" and not a.base_url:
        ap.error("--base-url is required for the openai backend")
    if a.backend == "cmd" and not a.cmd:
        ap.error("--cmd is required for the cmd backend")
    be, log = Backend(a), (lambda *x: print(*x, file=sys.stderr, flush=True))
    local = a.backend == "lms" or bool(re.search(r"//(127\.|localhost|0\.0\.0\.0|10\.|192\.168\.)", a.base_url or ""))
    session, qs = build_session(a.session_tokens or min(a.window // 2, 24000))
    H = est(session)
    probe = be.call("Reply with only: ok", "Reply with only: ok", low=True)
    log(f"{a.backend} / {a.model or 'CLI default model'}: session ~{H} tokens, {len(qs)} questions, "
        f"CLI overhead {probe.get('in_tok')} tokens per call")
    ceil = ask(be, "CONVERSATION:\n\n" + session, qs, low=local)
    log(f"ceiling (no compaction): {ceil['score']}/{len(qs)} in {ceil['wall_s']} s")
    tol = max(1, round(0.03 * len(qs)))
    grid, chosen = [], None
    for r in sorted(float(x) for x in a.grid.split(",")):
        budget = max(a.floor, int(r * H))
        c, raw, events = guarded_compact(be, budget, a.window, H, session, int(a.cap * a.window))
        if c is None:                                # never score or profile a failed handoff
            grid.append({"r": r, "budget": budget, "error": "; ".join(events)}); log(grid[-1]); continue
        ans = ask(be, "CONVERSATION CONTEXT (compacted handoff):\n\n" + c["text"], qs, low=local)
        row = {"r": r, "budget": budget, "handoff_tokens": est(c["text"]),
               "length_ratio": round(est(c["text"]) / budget, 2), "guard": events or None,
               "score": ans["score"], "of": len(qs), "compact_s": c["wall_s"], "answer_s": ans["wall_s"],
               "compact_thinking_tokens": c.get("think_tok"),
               "cost_usd": round(sum(x.get("cost") or 0 for x in (c, ans)), 4) or None}
        grid.append(row); log(row)
        if chosen is None and ans["score"] >= ceil["score"] - tol:
            chosen = row
    knee = None
    if local and (a.knee or a.backend == "lms"):
        base, filler = None, session * 4
        for f in (0.25, 0.5, 0.75):
            text = f"probe {f} {random.random()}\n" + filler[:int(f * a.window * 3.0)]   # unique start: no prompt-cache reuse
            k = be.call("Reply with only: ok", text + "\n\nReply with only: ok", low=True)
            tp = (k.get("in_tok") or est(text)) / k["ttft_s"] if k.get("ttft_s") else None
            log(f"fill {f:.2f}: prefill {tp and round(tp)} tok/s (time to first token {k.get('ttft_s')} s)")
            if tp and base is None:
                base = tp
            elif tp and base and tp < 0.75 * base and knee is None:
                knee = f
    ok = [g for g in grid if "error" not in g]
    if not ok:
        sys.exit("every compaction call failed; check the backend")
    best = chosen or ok[-1]
    prof = {"backend": a.backend, "model": a.model or "default", "window": a.window, "measured": time.strftime("%Y-%m-%d"),
            "trigger_fraction": 0.60 if knee is None else max(0.40, min(0.60, knee - 0.05)),
            "budget_ratio": best["r"], "budget_floor": a.floor, "budget_cap_fraction": a.cap,
            "length_ratio": st.median(g["length_ratio"] for g in ok), "reasoning_off_for_compaction": True,
            "cli_overhead_tokens": probe.get("in_tok"), "ceiling": f"{ceil['score']}/{len(qs)}",
            "reached_ceiling": chosen is not None, "latency_knee": knee, "grid": grid,
            "prompt_version": PROMPT_VERSION, "length_fit": length_fit(ok), "real_session_request_floor": 2000,
            "rule": "compact when context (incl. CLI overhead) >= trigger_fraction x window; request = "
                    "clamp(budget_ratio x history_tokens, budget_floor, budget_cap_fraction x window) / length_ratio, "
                    "then max(2000, request) when compacting 20K+ tokens of real history (floor applied last)"}
    os.makedirs(a.out, exist_ok=True)
    f = os.path.join(a.out, re.sub(r"[^A-Za-z0-9._-]+", "_", f"{a.backend}-{a.model or 'default'}") + ".json")
    json.dump(prof, open(f, "w"), indent=1)
    print(json.dumps({k: v for k, v in prof.items() if k != "grid"}, indent=1))
    log("wrote", f)


if __name__ == "__main__":
    main()
