# 01: Freeze reviewed baselines

**What to build:** A repeatable before-change comparison for the five core battlemats and 14 local candidate exports, including gameplay checks that distinguish an accurate-looking draft from a usable one.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] Verify the 14 ready ingest pairs against their recorded hashes and IDs. Load them locally without changing default case registration. Confirm all five core pairs are available.
- [x] Retain core probes. Review local probes against art and answer keys for narrow connectors, the east door, single and double doors, adjacent sight lines, open passages and painted wall visibility. Record expected outcomes and key limitations.
- [x] Capture fresh references before detector changes. Record revision, dirty state, commands, inputs, probes, grid rankings, both strategies, Auto, light counts, known failures and render locations for each case.
- [x] Self-compare all 19 cases with unchanged inputs and probes. Require zero deltas, no new failures and no skipped or incompatible cases. Existing failures remain visible.
- [x] Hand off reproducible local reference and probe locations to subsequent tickets. Keep licensed inputs, local probes, reports and renders out of Git.

## Comments

Frozen at clean `8db5e5d`: 19/19 identical reports, 627 unchanged metrics,
364 passing and 131 pre-existing failing probe results across three tracks.
From the worktree under test, set `$d` to the main checkout's ignored
`benchmark\da-20261220`. Run `uv run python "$d\run.py" <fresh-name>`
(optionally append full case IDs). See `$d\README.md`, `candidate-probes.json`,
`reference\<id>\report.json` and `self\summary.md` there.
