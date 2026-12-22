# 05: Verify the complete portal pass

**What to build:** One portal detector that meets the same accuracy and usability requirements across all 19 cases, rather than separate successes on individual layouts.

**Blocked by:** 02: Recover doors in narrow connectors; 03: Distinguish doors from open pixel-art passages; 04: Separate painted portals from furnishings

**Status:** resolved

- [x] Run the combined portal changes against every frozen reference. Resolve interactions with focused synthetic regression tests, without branching on map identity or weakening the matcher.
- [x] Require one-to-one Auto matches within 0.75 grid for every keyed portal, no misses and no extras per case. Explicitly verify zero portals on Hollow Deeps and all Bone Crypt exports.
- [x] Require all selected Auto door probes to pass attachment and closed/open checks. Report centre matches separately from verified operation. Check passages, sight and wall visibility.
- [x] Enforce both strategies and Auto on core under the existing comparison rules; report both strategies and require no newly failed Auto probes on candidates. Inspect overlays and available fog previews.
- [x] Record per-case results. If any hard target remains unmet, stop the portal pass for review with the best result and blocking examples. Leave the clean baseline available for independent passes.

## Comments

Clean `63c3efc` vs `8db5e5d`: all 19 exports met their Auto targets.
111 centre matches, no misses or extras, including zero portals on Hollow
Deeps and all six Bone Crypt exports. All 37 sampled crossings attached at
both ends, blocked closed and cleared open. No new probe failures on any
track. Weeping's lower SW enclosure and Sixth's hall sight and visibility
still fail on Auto. No interaction fixes needed; 59 focused tests passed.

All 165 core metrics improved (22) or held (143). Comparison exit 1 reflects
only candidate deltas already seen in tickets 02 and 04: both Cinder dents,
Izudin ground precision and basement near misses. No exceptions applied.
Local `benchmark\da-20261220\da05-integrated\review.md` lists per-case
before/after results and deltas; `cases*.jpg` and `fog*.jpg` show overlays
and 23 available viewpoints.
