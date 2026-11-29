---
name: environment-topology-template
description: "Before you probe, connect to or change the user's own computers, servers, network or home devices: sanctioned routes first, SSH only with an approval card, and a per-bot environment note with no secrets"
version: 2.0.0
category: infrastructure
tags: [infrastructure, topology, servers, network, ssh, approval, home-automation, ops, notes]
status: published
confidence: 0.85
source: custom
created: "2026-11-28T00:00:00Z"
updated: "2026-11-28T00:00:00Z"
---

## When to Use

Before you probe, connect to or change the user's own computers, servers, network or home devices: sanctioned routes first, SSH only with an approval card, and a per-bot environment note with no secrets.

## Before touching anything

1. **Check your notes first.** Look in your own store or notes folder for an environment note (for example `environment.md`). If one exists, trust it over guessing, and re-verify only what the task depends on.
2. **Prefer sanctioned routes.** To reach one of the user's computers, use its registered machine: call ListMachines, then pass `machineId` to Shell or Read. Those routes carry the user's own approval. Read-only web UIs or APIs the user already pointed you at come second.
3. **SSH needs an approval card.** Never SSH from the box into the user's machines, or run remote commands on them, without the user's explicit approval for that machine. Ask through the approval card, not a chat message. One approval covers a short window on that one machine; ask again after it lapses or for another machine. A denial or block is final: report it, and don't route around it with another tool, key or jump host.
4. **Read before write.** Probe read-only first (status pages, `df`, `uptime`, config reads). Make a timestamped backup (`<file>.bak-YYYYMMDD-<tag>`) before editing any config, unit file or database, and note the rollback command.

## Keeping the environment note

- Keep one note per bot, in that bot's own store, never in the shared skill library. A filled-in note describes one person's network.
- Record facts you verified, each with the date you checked it:
  - **Hosts:** name, role, OS, how to reach it (registered machine, URL or port), and whether SSH needs approval.
  - **Services:** URL and port, what reads or writes it, and the health check you used.
  - **Devices:** read-only endpoints, units, and the thresholds that matter (alert levels, limits).
  - **Known issues:** symptom -> cause -> fix or workaround.
- When a fact changes, write it as `old -> new` with the date. Don't leave both looking current.

## Never

- Never write passwords, API keys, tokens, private keys or recovery codes into the note, a chat or a handoff. Write where a secret lives (the vault entry name or env var name), never its value. Never print env vars that hold keys.
- Never copy private keys off the box or paste them anywhere.
- Never share the note with another bot or a person unless the user asks.

## Verification

- Every host or service you used in this task is in the note, with today's date on what you checked.
- No secret values appear in the note.
- Every SSH session in this task had an approval card for that machine.
