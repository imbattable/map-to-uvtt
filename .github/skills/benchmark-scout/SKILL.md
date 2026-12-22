---
name: benchmark-scout
description: Research and rank new battlemats for the detection benchmark.
disable-model-invocation: true
---

# Benchmark Scout

Research new battlemats for the detection benchmark without supervision. Work from public, authorized sources; keep any permitted research assets local and git-ignored. Finish with a ranked, cited report under `.scratch/`.

## Before researching

Read these current sources of truth:

- `AGENTS.md` and `.gitignore` for benchmark asset handling.
- `benchmark/manifest.md` for current coverage and source identities.
- `.scratch/battlemat-to-uvtt/research/benchmark-sources.md` for prior candidate research, including leads and rejections.
- `GLOSSARY.md` for benchmark terms.
- `docs/benchmark-validation.md` for validation needs and known failure modes.

Use the manifest and prior research to build a deduplication list before searching. A previously researched listing can inform deduplication but does not count toward this run's source limit. A known creator does not disqualify a genuinely new map, but it does not earn creator-novelty points.

## Research loop

1. **Inventory gaps.** Compare coverage by style and creator, geometry, lighting and shadows, portals, grid variants, and light-source types. Prioritize unrepresented styles and creators, irregular or curved walls, difficult lighting, doors and windows, gridded/gridless pairs, and meaningful visible light sources.
2. **Find sources.** Search public creator, publisher, VTT package, and map-library pages. Prefer primary sources and independently authored answer keys: DD2VTT/UVTT files first, then Foundry scene data. Use secondary pages only to discover leads; verify claims against the creator or publisher.
3. **Track each source.** Count one distinct source per newly investigated public map, product, or package listing. A bundle listing counts once regardless of how many maps it contains; track each considered map separately so candidates and rejections are not hidden in the source count. Multiple searches, mirrors, variants, or previously researched listings do not add to the count. Record each investigated source and its disposition in the report before moving to the next source. Record rejected maps and a specific reason.
4. **Verify candidates.** Confirm public availability, applicable license/terms for private local benchmark use, map-image availability, answer-key provenance and contents, and whether the key represents the visible map. Inspect the actual answer-key data when accessible; note whether it includes walls, portals, and lights, and any mismatches or conversion limits. Mark unresolved claims as leads, not verified candidates.
5. **Deduplicate.** Compare the map, creator, source package, art, and key against both the existing manifest and all prior research, including rejected or unresolved entries. Explain material differences when a variant is genuinely useful rather than a duplicate.
6. **Rank incremental value.** Score each verified candidate from 0–2 on each dimension: visual-style/creator novelty; irregular or curved geometry; lighting and shadow difficulty; portals; grid/gridless variants; useful light-source coverage. Award points only for verified evidence. Rank by total score, then by answer-key completeness and provenance. Explain the testing value and any limitations; a high score never overrides licensing or answer-key uncertainty.

### Source limits

Investigate at least 30 distinct sources. After reaching 30, stop when either 50 sources have been investigated or 10 genuinely new candidates are verified, whichever happens first. In other words, stop only when the minimum is met and at least one upper limit is met. Check the stopping condition after recording each source. Do not pad the count with repeated listings or search-result snippets.

## Durable progress and report

Use `.scratch/benchmark-scout/` for the working report. Resume an incomplete report if one exists; never overwrite a completed report. Otherwise create a new dated report. Write the source ledger incrementally—after every investigated source—so interruption leaves usable progress. Keep candidate evidence, rejection reasons, and ranking in that same report.

For each source, record its title, creator, URL, source type, date checked, candidate/map identity, status, evidence, and disposition. Cite the exact public pages supporting availability, license, map variants, and key contents; distinguish firsthand evidence from search-only leads.

The completed report must include:

- Search scope and investigation date.
- Source count and verified-candidate count, with a source ledger.
- Rejected candidates and specific rejection reasons.
- A ranked list of verified candidates, with cited evidence, score breakdown, answer-key suitability, license status, and limitations.
- A separate promising-leads list; state exactly what remains unverified.
- Remaining benchmark coverage gaps and recommended next steps.
- Any assets saved locally, their source and license basis, and their local paths.

Clearly label **verified candidate** versus **promising lead** throughout. A source blocked by access controls, login, payment, rate limits, or unavailable pages is skipped; record the blocker and do not retry through alternate access, mirrors, or circumvention.

## Local assets and scope

Only acquire the smallest files needed to assess a candidate, and only when the public source and its terms authorize that local use. Before saving, confirm the destination is ignored by git. Keep new candidate files in a new, isolated directory under `benchmark\\_candidates\\<candidate-slug>\\`; never overwrite or modify existing benchmark material. If authorization or ignore status is unclear, do not download; record the reason and classify the candidate as a lead or rejection.

Do not run downloaded code or installers. Do not publish, stage, or commit benchmark assets. Leave existing benchmarks, detector code, and benchmark validation data untouched. Do not ask clarification questions; make conservative choices, skip blocked or ambiguous sources, and complete the report with the evidence available.
