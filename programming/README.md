# Programming skills

These skills replace `local-agentic-coding`. Each is copied verbatim (frontmatter included) from its source. The only edits are portability edits:
- `superpowers:<skill>` cross-references are shortened to the plain skill name.
- The plan folder `docs/superpowers/plans` is now `docs/plans`.

Nothing else was rewritten.

| Skill | What it's for | Source | License |
|---|---|---|---|
| `systematic-debugging/` | Four-phase root-cause debugging before any fix. Includes root-cause-tracing, defense-in-depth and condition-based-waiting notes and `find-polluter.sh`. | superpowers (Jesse Vincent) | MIT, Copyright (c) 2025 Jesse Vincent |
| `test-driven-development/` | Red-green-refactor: write the failing test first. Includes testing-anti-patterns. | superpowers (Jesse Vincent) | MIT, Copyright (c) 2025 Jesse Vincent |
| `verification-before-completion/` | Run the check and read its output before claiming anything is done or passing. | superpowers (Jesse Vincent) | MIT, Copyright (c) 2025 Jesse Vincent |
| `writing-plans/` | Turn a spec into a bite-sized, testable implementation plan. Includes a plan-reviewer prompt. | superpowers (Jesse Vincent) | MIT, Copyright (c) 2025 Jesse Vincent |
| `executing-plans/` | Execute a written plan in batches with review checkpoints. | superpowers (Jesse Vincent) | MIT, Copyright (c) 2025 Jesse Vincent |
| `requesting-code-review/` | Get an independent reviewer pass before merging. Includes the reviewer prompt template. | superpowers (Jesse Vincent) | MIT, Copyright (c) 2025 Jesse Vincent |
| `receiving-code-review/` | Verify review feedback technically before acting on it, with no performative agreement. | superpowers (Jesse Vincent) | MIT, Copyright (c) 2025 Jesse Vincent |
| `principle-fix-root-causes/` | Fix where the system first went wrong; a guard counts as a fix only for legitimate states. | pstack (Lauren Tan), github.com/cursor/plugins | MIT, Copyright (c) 2026 Lauren Tan |
| `principle-prove-it-works/` | Verify against the real artifact, not a proxy or "it compiles". | pstack (Lauren Tan), github.com/cursor/plugins | MIT, Copyright (c) 2026 Lauren Tan |
| `principle-test-behavior-not-implementation/` | Tests assert observable behavior, so they survive refactors and catch real breaks. | pstack (Lauren Tan), github.com/cursor/plugins | MIT, Copyright (c) 2026 Lauren Tan |

The full license texts are in `LICENSES/`. Both MIT licenses require keeping the copyright and permission notice with copies.

**Notes**
- A few cross-references point to superpowers skills that are not in this pack: `using-git-worktrees`, `subagent-driven-development` and `finishing-a-development-branch`. They are optional, and everything here works without them.
- The three `principle-*` skills set `disable-model-invocation: true`. They are meant to be invoked or referenced explicitly, not auto-loaded. Remove that line if you want your agent to pick them up automatically.
- **Install:** `install.sh` / `install.ps1` install top-level skill folders only. To install these, copy the folders under `programming/` into your agent's skills directory.
