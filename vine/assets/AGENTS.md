# AI Agent Guidelines (Vine Harness)

This repository uses **Vine** for project-local lifecycle management, pragmatic minimalist coding, and living specifications.

## Project Recovery & Record Ownership
At session entry or after compaction, reuse fresh host-injected Vine context when present; otherwise run `vine context`. Automatic recovery is lightweight (`code_state: unknown`, saved checks unverified). Run full `vine context --json` before and after verification to bind checks to the tested code state. Use `vine context --query '<keywords/path>'` when excerpts omit a relevant rule. Read full `.vine/spec/conventions.md` and applicable task `spec.md`/`notes.md` before coding.

Select a clearly matching unfinished task with `vine task start <id>` (ask only when candidates are genuinely indistinguishable); continue an already-bound active task without restarting it. Keep each conversation's session identity independent. Stay within the nearest `.vine/` root and never add a second progress ledger, MEMORY.md, or database.

| Information | Sole formal source |
| --- | --- |
| Project purpose and usage | `README.md` |
| Architecture, modules and boundaries | `.vine/spec/architecture.md` |
| Engineering rules, reusable lessons, known debt | `.vine/spec/conventions.md` |
| Domain vocabulary / qualifying ADRs | `.vine/spec/glossary.md` / `.vine/spec/adr/` (created on first use) |
| Lifecycle status | task `task.json` |
| Goal, scope, acceptance | task `spec.md` |
| Completed work, verification, blockers, next steps, reflection | task `notes.md` |
| Cross-task navigation and free-session handoffs | `.vine/workspace/journal.md` |

## Workflow Routing
- **Unresolved scope / design trade-offs** → use the `grill` skill (investigate facts first, ask ready frontier decisions in rounds with recommendations).
- **Implementation, resumption, completion** → use the `vine` skill (Ponytail ladder, scoped self-check, verification, checkpoints, distillation).
- **Diff / PR / component / project review** → use the `review` skill (`vine review` prints it; read-only, evidence-based, no implementation edits).

## Hard Boundaries
- **Least new code**: follow `.vine/spec/conventions.md` (Ponytail Ladder + `ponytail_mode`: `full` default, `lite`, `ultra`). Never cut trust-boundary validation, data-loss prevention, security/auth, accessibility, or observable-behavior tests. Mark intentional debt as `shortcut: <limit>, <when to upgrade>`.
- **Clean & direct code**: parse and validate at trust boundaries; fail fast inside established contracts. Never repeat internal null/type checks, swallow errors with broad `try`/`catch`, or mask invalid state with fake fallback defaults. Keep control flow flat (early returns) and structure simple—never confuse terse compactness with clarity.
- **Lean tests**: run existing coverage first; add no new tests when it already catches regressions. Extend existing test files—do not create new test files for bugfixes or small changes. Test observable behavior, not private internals or mock-call theater.
- **Autonomous delegation**: decide for yourself; delegate only when host subagent tools exist and independent, verifiable work saves more time/context than coordination costs.
- **Honest verification**: record actual commands, observed results and tested `code_state`. Prior checks are historical once code changes; CLI success is never proof of passing tests. End replies with skipped/untested work and remaining risks.
- **Checkpoints**: save progress (`vine checkpoint --completed ... --next ...` or `--file -|<json>`) after meaningful stages, significant checks/blockers, before task switches/compaction/handoff, and before ending a substantive reply (including free sessions). On conflict, reread and merge—never blindly swap `base_revision`.

## Core Commands
- `vine context [--lightweight] [--json] [--query '<keywords/path>']`
- `vine checkpoint --completed "..." --next "..."` (or `--file -|<json>` for full/reflection payloads)
- `vine task new "<title>"` / `start <id>` / `list [-a]` / `status` / `done [id]` / `archive <id>`
- `vine spec show [category]` / `term "<term>" "<def>"` / `adr "<title>"` / `distill <id>`
- `vine mem list|search|show|sources|refresh` (optional historical lookup; excluded from default flow)
- `vine platforms` / `vine update [-f|-s|-n|--portable]` / `vine uninstall`
