# AGENTS.md

## Agent skills

### Issue tracker

Issues live as local markdown files under `.scratch/<feature>/`. See `docs/agents/issue-tracker.md`.

### Triage labels

Default vocabulary: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one root `GLOSSARY.md` plus `docs/adr/`. See `docs/agents/domain.md`.

## Worktrees

- **Benchmark** art lives only in the main checkout's git-ignored `benchmark/`. From a worktree, pass `--benchmark <main checkout>/benchmark` or set `MAP_TO_UVTT_BENCHMARK`.
- **Merging** a ticket branch: run `scripts\merge-ticket.ps1 <branch>` on the target branch. Hand off to a merger subagent only when it exits 2 (conflicts).

## Model routing

Pick the pairing that matches the session model's family:

| Session model | Implementation | Code review |
|---|---|---|
| Claude (e.g. `claude-opus-5.5`) | `claude-sonnet-5.5`, effort `medium` | `claude-opus-5.5`, effort `medium` |
| GPT | `gemini-4-neon`, effort `medium` | `gpt-6.3-astra`, effort `medium` |

- **Implementation:** in `/implement-spec`, every implementer, merger, and review-fix subagent runs on the pairing's implementation model. For `/implement`, the human picks it for the session.
- **Code review:** whenever `/code-review` runs inside `/implement` or `/implement-spec`, run it in a subagent on the pairing's review model, not in the implementing session.
- **Detection changes (GPT sessions):** after implementation and before committing substantial detector changes, run an independent code review in a fresh subagent on the review model. Visual benchmark inspection does not replace code review.
- **Detection benchmarks (GPT sessions):** use the review model to inspect rendered outputs directly against the battlemat and answer key, alongside the scores.
- **Planning** (`/wayfinder`, grilling, `/to-spec`, `/to-tickets`): the session model.
