# Issue tracker: GitHub

Use `gh` for specs and tickets. Before the first write, verify that
`gh repo view --json nameWithOwner` returns `imbattable/map-to-uvtt`
and `gh api user --jq .login` returns `imbattable`. Stop on mismatch.

## Conventions

- Publish: `gh issue create --title "..." --body-file -`. Pass Markdown on stdin.
- Fetch: `gh issue view <n> --json number,title,body,labels,comments`.
- List: `gh issue list --state open`. Filter with `--label`.
- Link tickets to a spec: use `--parent <spec>` on creation or
  `gh issue edit <spec> --add-sub-issue <n>` later.
- Record blockers: use `--blocked-by <n>,<m>` on creation or
  `gh issue edit <ticket> --add-blocked-by <n>` later.
  A ticket is ready when all blockers are closed.
- Comment: `gh issue comment <n> --body-file -`.
- Triage: `gh issue edit <n> --add-label <new> --remove-label <old>`.
  Use `triage-labels.md` for label names.
- Close: post the reason first, then run `gh issue close <n>`.
  For a replacement, link the new issue in the reason.

## Pull requests as a triage surface

**PRs as a request surface: no.**

## Wayfinding operations

- Map: one issue with the `wayfinder:map` label and sections for
  Notes, Decisions so far, and Fog.
- Children: use sub-issues with `wayfinder:<type>` labels for research,
  prototype, grilling, or task. Create missing labels on first use.
- Frontier: select the first open, unassigned child in map order with
  `issue_dependencies_summary.blocked_by` equal to zero. List children
  with `gh api --paginate 'repos/{owner}/{repo}/issues/<map>/sub_issues'`.
- Claim: `gh issue edit <n> --add-assignee @me` before starting work.
- Resolve: comment with the answer, close the child, then add a summary
  and link under Decisions so far.
