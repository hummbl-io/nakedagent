AAR: nakedagent Lane A risk reduction and v0.2.0 release prep | INTERNAL | 20261202-1315Z | devin
═══════════════════════════════════════════════════════════════════

## 1. Mission & Intent (P6: Point-of-View Anchoring)

- **Objective**: Execute Lane A for `hummbl-io/nakedagent`: reconcile trunk state, restore explicit temperature control, align public claims with the living manuscript's narrowed evidence boundary, repair paper evidence validation, and prepare a reviewable v0.2.0 release candidate.
- **Success criteria**: a clean PR branch based on current `origin/main`; signed reviewable commits; local unit/lint/type/replay/claim/build/install verification passing; no merge, tag, registry publication, or external release.
- **Constraints**: implementation only inside the `nakedagent` repository working tree; do not modify the dirty/behind shared `~/.agents` checkout; no destructive operations; no direct main push; no merge or publishing authority.

## 2. Chronology (RE17: Versioning & Diff)

| Time/Commit | Action | Result |
|---|---|---|
| 2026-12-02T12:20:28Z | WIP_START posted for `lane=fix/devin/nakedagent-lane-a` | Accepted on canonical bus; scope explicitly excluded merge, publication, and external release |
| `a427468` / 12:24:46Z | Corrected fleet manifest | Signed commit; branch based on `origin/main` `edd5bd0` |
| `0dfc5e4` / 12:27:58Z | Restored `--temperature` passthrough | Signed commit; CLI and provider payload regression tests added |
| `714b92c` / 12:35:56Z | Aligned public replay, DOI, dependency, and deposit claims | Signed commit; historical submission material marked not copy/paste-safe for the revised manuscript |
| `a136fd0` / 12:42:02Z | Repaired `paper/check_claims.py` | Signed commit; structured `failures` output replaced the prior bare assertion failure mode |
| `bcfc38b` / 12:47:16Z | Prepared v0.2.0 metadata | Signed commit; `pyproject.toml`, `__version__`, MCP client info, citation, manuscript, and runbook moved to 0.2.0 |
| `557c174` / 12:48:27Z | Pinned paper evidence baseline | Signed commit; `BASELINE` and manuscript references point to `bcfc38b4d3c758ad461a2e4cd4737e092bc5388d` |
| 12:50Z | Final local verification | `python -B -m unittest discover -s tests`: 509 run, OK, 45 skipped in 29.861s; ruff and mypy passed; replay and claim checks exited 0 |
| 12:50Z | Build verification | `python -B -m build` produced `nakedagent-0.2.0.tar.gz` and `nakedagent-0.2.0-py3-none-any.whl` |
| 12:52Z | Clean-wheel smoke | Temporary venv install passed; `nakedagent --help`, `python -m nakedagent --help`, `--version` = `0.2.0`, and replay demo exited 0 |
| 12:57Z | Pushed branch | Pre-push hook passed: 464 passed, 45 skipped, 157 subtests passed |
| 2026-12-02T13:00:53Z | Opened PR #53 | `https://github.com/hummbl-io/nakedagent/pull/53`; head `557c17408a6e2e295cbbf0963e28952393c3ecf0` |
| 13:02Z | GitHub Actions inspection | Hosted jobs failed before startup with annotation "account is locked due to a billing issue" in run `46886416765`; no valid hosted CI signal |
| 2026-12-02T13:04:45Z | WIP_END posted | Accepted as request `63f9c9c36c69442fafa52e156f80977f`; reported local verification and the billing blocker |
| 2026-12-02T13:09:16Z | Independent agy review posted | Verdict `changes`; confirmed local tests but found a P1 evidence-baseline ancestry problem and a P3 non-finite temperature input problem |
| 13:09:30Z | AAR evidence gathering | `gh run list` hit GitHub API rate limit for user ID 238336761; PR/check evidence already captured, but fresh run enumeration was unavailable |

## 3. Outcome vs Plan (IN17: Counterfactual Negation)

- **Planned**: finish Lane A as a reviewable PR with credible evidence and no external publication.
- **Actual**: PR #53 exists, is open, and local verification is strong; however it is **not merge-ready as currently designed** because an independent exact-head review found that the paper evidence baseline points to an unmerged PR-branch commit that a squash merge would orphan.
- **Delta with receipts**:
  - Branch freshness: `git merge-base HEAD origin/main` returned `edd5bd0f7a0371b2b4988f9ce6810a28a395eb0c`, equal to `origin/main`; branch was 6 ahead, 0 behind before push.
  - Commit signatures: `git log --format='%h %G? %s' origin/main..HEAD` shows `G` for all six Lane A commits.
  - Diff scope: `git diff --stat origin/main..HEAD` reports 24 files changed, 144 insertions, 47 deletions.
  - Local tests: `/tmp/na-tests-final.out` records `Ran 509 tests in 29.861s` and `OK (skipped=45)`.
  - Lint/type: `/tmp/na-ruff-final.out` records `All checks passed!`; `/tmp/na-mypy-final.out` records `Success: no issues found in 16 source files`.
  - Claims: `/tmp/na-claims-final.out` records all eight synthetic checks true and `"failures": []`.
  - Build artifacts: wheel SHA-256 `71ba4d3937684c16685ef49d9d5735c6cda9c6fd3e411405bd8fda520c0e116a`; sdist SHA-256 `4e241a797be493dde9f789cd5348484fd2fff281cdbdd1f02cb388f8bb7de2d9`.
  - Hosted CI: GitHub Actions run `46886416765` jobs have empty step lists and the annotation that the account is locked due to a billing issue; CodeRabbit passed, but hosted CI did not execute.
  - Independent review: agy's bus REVIEW at 2026-12-02T13:09:16Z gives verdict `changes`, risk `P1`, against exact head `557c17408a6e2e295cbbf0963e28952393c3ecf0`.

## 4. Root Causes (DE1: Root Cause Analysis)

**Deviation 1 — hosted GitHub CI produced no usable signal.**
- Why 1: jobs failed in about 2–4 seconds with empty step lists.
- Why 2: the workflow annotation says the job was not started because the account is locked due to a billing issue.
- **Root cause**: account/billing state outside the repository. The specific billing cause was not inspected and is not claimed here.

**Deviation 2 — the evidence baseline is fragile under the repository's squash-merge path.**
- Why 1: `paper/check_claims.py` line 26 pins `BASELINE` to `bcfc38b4d3c758ad461a2e4cd4737e092bc5388d`, and line 53 builds a `git show` argument of the form `BASELINE:relative-path`.
- Why 2: `git merge-base --is-ancestor bcfc38b4d3c758ad461a2e4cd4737e092bc5388d origin/main` exited 1 at AAR time, so that commit is not yet in main ancestry.
- Why 3: recent PR landing commits `edd5bd0` and `1000b7c` are single-parent commits whose subjects reference PR numbers; this is consistent with squash merging [inferred]. If PR #53 is squash-merged, the branch commit `bcfc38b` will not be an ancestor of the resulting main commit.
- **Root cause**: the checker binds evidence validity to the continued existence/ancestry of a Git commit object rather than to content hashes or a post-merge immutable release snapshot. The lane amplified that design weakness by pinning the baseline before merge.

**Deviation 3 — `--temperature` accepts non-finite floats.**
- Why 1: `nakedagent/cli.py` uses `type=float` and copies `args.temperature` directly into `llm_options`.
- Why 2: Python `float('nan')` and `float('inf')` satisfy that type conversion; there is no `math.isfinite` guard.
- **Root cause**: input validation stopped at type coercion rather than domain validation. Impact is low because the user must explicitly pass the value, but it can place non-finite values into a JSON payload.

**Deviation 4 — evidence gathering became rate-limited during AAR closeout.**
- Why 1: `gh run list --repo hummbl-io/nakedagent --limit 8` returned HTTP 403 API rate limit exceeded for user ID 238336761 at 13:09:30Z.
- **Root cause**: unknown; the rate limit is consistent with high fleet GitHub API use, but that causal attribution is [unverified]. The AAR therefore uses already captured run/job IDs and local receipts rather than a fresh full run list.

## 5. Sustains (RE16: Retrospective → Prospective Loop)

- **Lane discipline worked** — branch based on current `origin/main`, no direct main push, no merge, no publishing; evidence: merge-base `edd5bd0f7a0371b2b4988f9ce6810a28a395eb0c`, branch 6 ahead / 0 behind before push.
- **Signed reviewable units** — all six Lane A commits show `G` in `git log --format='%h %G? %s' origin/main..HEAD`.
- **Regression-first temperature repair** — `tests/test_cli.py` and `tests/test_llm.py` cover set/unset behavior for both provider payload shapes; final suite evidence: 509 run, OK, 45 skipped.
- **Claim honesty improved rather than merely softened** — README and metadata now state replay's actual boundary; `python -B paper/check_claims.py` exits 0 with `"failures": []` at the pinned snapshot.
- **Release mechanics were tested, not assumed** — v0.2.0 sdist/wheel built and a clean temporary venv installed the wheel successfully.
- **Independent review caught a real architectural flaw quickly** — agy's exact-head review at 13:09:16Z found the baseline-ancestry problem before merge. That is the review system working as intended.

## 6. Improves (IN20: Antigoals & Anti-Patterns Catalog)

- **The evidence-pinning design is not merge-safe** — evidence: `paper/check_claims.py` line 53 uses `git show` against a commit pinned at line 26; `git merge-base --is-ancestor bcfc38b4... origin/main` exits 1; agy's exact-head review rates this P1.
- **Hosted CI is completely blocked by account state** — evidence: run `46886416765` annotations; every hosted job failed before startup. Local verification cannot substitute for required CI once branch protection is fixed.
- **Temperature input validation is incomplete** — evidence: `nakedagent/cli.py` lines 34–38 use bare `type=float`; lines 141–142 pass the value forward without a finite-domain check; agy review classifies this P3.
- **The lane closed before independent review had finished** — evidence: WIP_END posted at 13:04:45Z; agy's `changes` review arrived at 13:09:16Z. The WIP_END accurately said `review_branch_open`, not `merge_ready`, but the sequencing still meant the first completion narrative omitted the P1 finding.
- **GitHub evidence collection is brittle under fleet-wide API pressure** — evidence: HTTP 403 rate limit during `gh run list` at 13:09:30Z. This did not invalidate local receipts, but it reduced fresh visibility into the workflow queue.

## 7. Recommendations (DE7: Pareto Decomposition)

1. **[HIGH]** Do **not** squash-merge PR #53 as-is. Either explicitly use a merge commit that preserves `bcfc38b4d3c758ad461a2e4cd4737e092bc5388d` in main ancestry, or preferably rework the evidence checker before merge so it validates embedded content hashes rather than requiring a branch commit object. — addresses: evidence-pinning design is not merge-safe.
2. **[HIGH]** Resolve the GitHub account billing lock and rerun hosted CI before treating PR #53 as merge-ready. If the owner chooses to merge on local evidence anyway, that decision should be explicit and recorded. — addresses: hosted CI blocked.
3. **[MED]** Add finite-domain validation for `--temperature` (`math.isfinite` or an argparse validator) and regression tests for `nan`/`inf` rejection. — addresses: non-finite temperature input.
4. **[MED]** Add a release-evidence gate that fails if the pinned evidence baseline is not an ancestor of the release branch at tag time, or remove the ancestry dependency entirely by switching to a checked-in hash manifest. — addresses: recurrence of the baseline-orphan failure mode.
5. **[LOW]** In future implementation lanes, wait for at least the first independent exact-head review before writing the final “ready” narrative, or label the closeout explicitly as `review_pending` rather than `ready`. — addresses: closeout preceding review.

---
Base120 Applied: P6, RE17, IN17, DE1, RE16, IN20, DE7
Evidence: `origin/main..557c174` six signed commits; `git diff --stat origin/main..HEAD` 24 files/+144/-47; `/tmp/na-tests-final.out`; `/tmp/na-ruff-final.out`; `/tmp/na-mypy-final.out`; `/tmp/na-replay-final.out`; `/tmp/na-claims-final.out`; `/tmp/na-build-final.out`; wheel hash `71ba4d3937684c16685ef49d9d5735c6cda9c6fd3e411405bd8fda520c0e116a`; sdist hash `4e241a797be493dde9f789cd5348484fd2fff281cdbdd1f02cb388f8bb7de2d9`; PR #53 head `557c17408a6e2e295cbbf0963e28952393c3ecf0`; bus WIP_START 2026-12-02T12:20:28Z; bus WIP_END request `63f9c9c36c69442fafa52e156f80977f`; agy REVIEW 2026-12-02T13:09:16Z; GitHub Actions run `46886416765`; no swarm/subagent fan-out was used, so no swarm concurrency cap signals were observed.
Bus: Y (SITREP 5770b6b8d24645b1ac2c312cab9e2feb at 2026-12-02T13:20:59Z)
