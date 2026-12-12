---
name: review
description: "Review a diff, branch, PR, component or project for concrete defects, test gaps and unnecessary code; report evidence and minimal fixes without editing implementation."
---

# Review: correctness before brevity

Review the requested scope (for project-wide or integration reviews, trace full flows across the repository; if unnamed, inspect uncommitted changes or the last commit when clean). State the scope and assumed load. **Reviewers do not edit implementation code.** During an authorized implementation task, the implementer fixes findings within task scope; a review-only request never authorizes edits.

## When review is required

Assess actual changed behavior and affected callers before declaring any implementation (including free sessions) finished. Full review is required when any condition applies:

| Condition | Changes that require review |
| --- | --- |
| Explicit request | The user asks for review, even for a small or low-risk change. |
| Security or trust boundaries | Input validation, auth/authz, secrets or access to untrusted data/resources. |
| Persistent writes | Saving, overwriting, deleting or migrating durable data; write ordering, retries or failure recovery. |
| Public contracts | APIs, CLI behavior, config/data formats, compatibility or observable success/error contracts. |
| Concurrency | Shared state, locking, async coordination or multiple writers. |
| Module boundaries | Dependency direction, shared interfaces or responsibilities moving across modules. |

Judge changed behavior, not file count. Docs altering a public contract or agent policy can also require review; routine notes/checkpoint updates alone do not. If risk is unclear after investigation, review. When none applies, the scoped self-check and relevant checks suffice with no review note.

Prefer an independent read-only reviewer for high-risk work when host delegation is available and useful; otherwise review in-session and note the limitation. Handle findings and completion via [review before completion](../vine/references/completion.md#review-before-completion) (the CLI does not enforce review).

## Establish the facts

1. Recover context (reuse fresh host context or run `vine context`; see [context recovery](../vine/references/context.md)). Read full `.vine/spec/conventions.md` (including debt), relevant architecture, task spec/notes and README claims. Treat checkpoints and summaries as reports to verify, never proof. Do not create placeholder specs during review.
2. Trace the full execution path: inputs, validation, state writes, callers/consumers, outputs and failure recovery. Search callers, imports, config and tests outside the diff.
3. State realistic load (single call, multiple sessions, concurrent writers, growing history) and check upstream integration contracts where applicable.

## Check in this order

- **Correctness**: wrong outputs, broken callers, stale state, empty/boundary inputs.
- **Safety**: missing trust-boundary validation, data loss/exposure, unsafe write ordering, swallowed errors, fake fallbacks masking contract violations, retry safety after partial failure.
- **Expected load**: races, repeated discovery, unbounded history, work proportional to unrelated data.
- **Verification**: flag a test gap only when a concrete wrong outcome would pass existing tests (an uncovered branch alone is not a finding). Conversely, flag unnecessary new test files, duplicate cases, or brittle mock-call theater introduced by the diff. Run targeted checks; distinguish reproduced defects from unverified risks.
- **Performance**: trace hot paths with measurements or operation counts before claiming a slowdown matters.
- **Lean & clean implementation**: apply the [shared checks](../vine/references/simplify.md#checks) (reuse by contract, cohesion, coupling, flat/clear flow, pure-vs-I/O separation, and anti-defensive bloat). Flag redundant internal guards (proving where the contract is established and why it stays valid), error-swallowing catches, fake fallback defaults, deep avoidable nesting, and thin single-use wrappers.

A documented `shortcut: <limit>, <when to upgrade>` is an accepted trade-off unless current requirements or expected load cross its limit.

## Recheck historical debt in scope

For project-wide or debt reviews, search non-ignored source files in scope for `shortcut:` and legacy `ponytail:` comments, discarding examples or unrelated UI shortcut comments. For narrower reviews, recheck shortcuts in affected flows. Report crossed limits with concrete evidence. Flag missing revisit conditions as `no-trigger` (remedy: ask the owner for the real limit and trigger; do not invent triggers or speculative designs). Keep still-valid trade-offs.

## Admit a finding only with a case

For every finding: cite the exact location, trace the triggering input/caller, confirm the consequence (reproduce when uncertain), and offer the smallest fix—preferably deleting or reusing code. Exclude style preferences, generic advice, and unreachable hypotheticals. Never claim an unrun check passed.

## Report

Lead with numbered findings in the user's language, highest severity first, omitting empty groups:
- **Must fix**: demonstrated bugs or safety risks.
- **Should fix**: concrete gaps or avoidable work.
- **Nice to have**: optional improvements.

Each item needs source location, failing case/evidence, impact, and minimal fix. State scope and verification limits; if nothing was found, say so plainly. End with `Verdict: Ship.` or `Verdict: fix <numbers> first.`

Save substantial review progress, findings and next steps via `vine checkpoint` (see [checkpoints](../vine/references/checkpoint.md)), preserving existing implementation progress without editing code or completing unfinished tasks.
