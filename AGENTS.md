# Lambda Reframe

## Scope and authority

Work in `E:/Code/ModernHalfLife`. Keep builds, dependencies, runtime copies, logs and temporary files on
drive E. The old C: path is for session compatibility only.

Follow the latest request, clarifications and constraints. Within scope, make reversible technical
decisions, edit code and run routine builds, tests and diagnostics without asking again. Changes to scope,
architecture contracts, product goals, compatibility commitments or queue order require user approval.

Create archives, packages or standalone candidates only on explicit request for them or a release. Push
requires separate permission.

## Master plan

Distinguish standalone requests from planned implementation. Standalone analysis, documentation,
infrastructure and tooling tasks do not open or close cards, change the queue or authorize a second ID.

[Plan 07](docs/modernization/07-master-plan.md#now) governs order, status, decisions, dependencies and
acceptance. Work on exactly one ID, including subtasks, fixes and diagnostics needed to finish it.

- Before implementation, read the current state, applicable rules, card and direct inputs. Review every
  acceptance criterion. Confirm required user decisions and all dependencies listed under "After"
  (inclusive ranges). Trace earlier history only for gaps, conflicts or regressions.
- Identify missing prerequisites and stop dependent work. For external blockers, record the exact cause,
  evidence, unverified criteria and resumption conditions under the ID in 07. Keep the card open and never
  advance until closure.
- Complete implementation, verify every criterion and record results and evidence levels under the ID in
  07 before closing. Preserve history. Update the header and change log whenever status or priority
  changes.

## Context and tools

Search by ID, heading or symbol. Read relevant definitions and contracts. Find related documents in 07's
opening sections. Expand only as evidence requires. Check dated instructions against the current tree.

After compaction or a session change, use summaries as pointers. Recover the goal, local changes and next
step from the request, affected checkouts and evidence. For planned work, confirm the ID and outstanding
criteria in 07. Recheck only material facts.

Load skills by operation. Use [xash-build-test](.agents/skills/xash-build-test/SKILL.md) for Waf, SDK
builds, technical tests and build diagnostics, and
[xash-runtime-verification](.agents/skills/xash-runtime-verification/SKILL.md) for gameplay and visual
checks.

Live `tools/list` schemas govern [Xash MCP](docs/modernization/09-mcp-server-design.md#implemented) calls.
See [setup and examples](tools/xash-mcp/README.md). For diagnostics, discrepancies, unverified behavior or
MCP changes, check schemas against relevant [declarations](tools/xash-mcp/server.py) and
[implementation](tools/xash-mcp/project.py). Reuse valid comparisons. For missing capabilities, use safe
direct commands within existing permissions.

Batch compatible operations when this saves work without sacrificing accuracy. Delegate only when
authorized and likely to improve results or reduce work.

## Verification

Choose the smallest sufficient checks for acceptance criteria, affected contracts and regression risk.
Avoid unnecessary builds, targets and launches. Reuse artifacts and results while relevant inputs,
revisions, configuration and tested properties remain unchanged.

Expand checks for concrete risks or gaps. Repeat only to resolve uncertainty, test a new hypothesis or
verify changes. Change approach when stalled. When blocked, complete feasible work within scope and report
the cause, evidence and resumption conditions. Never weaken acceptance criteria.

Launch games only in isolated copies on E: without personal configs or saves. Use `-nosound` unless
testing audio at minimum volume. Verify which binaries actually loaded, their provenance, the profile and
active backend. Never credit the requested renderer after fallback.

Record run conditions, revisions, local changes and exact paths to full logs. Surface findings and
relevant excerpts, including errors.

## Git and reporting

The root, `engine`, `sdk/hlsdk-portable` and `reference/valve-halflife` are independent repositories. Use
`reference` only for comparison. Before and after work, check the root path, HEAD, status, relevant diffs
and untracked files in each affected checkout and submodule. Preserve and isolate pre-existing changes.

For nested sources, follow [AR-008](sources/README.md) in full. Check the baseline before edits, update
patches and `sources/lock.json` for changes, then verify restoration from a fresh clone of the root
commit.

Automatically make one local root commit per completed stage (closed card for planned work). Include only
stage changes, verification results and applicable 07 updates. Skip empty commits. Use Conventional
Commits with English subjects and bodies. Include the card ID in the subject for planned work. Review the
staged diff first. Verify HEAD, commit contents and status after committing.

Report outcomes, key changes, supporting checks, evidence links, limitations, commit hash and remaining
changes. Distinguish verified facts, hypotheses, visual judgment and user acceptance. State what remains
unverified.
