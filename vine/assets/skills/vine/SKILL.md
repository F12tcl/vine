---
name: vine
description: "Implement or resume work in a Vine project, including context recovery, checkpoint reflection and task lifecycle."
---

# Vine: implement and carry work forward

Complete requested work with the least new code. Preserve the user's scope, settled choices and authorization; a clear request needs no interview.

## Choose the action

| Request | Action |
| --- | --- |
| Implementation, or no argument | Recover context, implement, self-check, verify, checkpoint. |
| `new <title>` | Run `vine task new "<title>"`; settle scope and acceptance before coding. |
| `status` | Run `vine task status`; report progress, blockers and next steps from notes. |
| `start <id>` or resume | Bind/resume without restarting an active bound task; read `spec.md` + `notes.md`. |
| `done [id]` | Follow [completion](references/completion.md); complete only with acceptance evidence. |
| `review` | Use the sibling [review skill](../review/SKILL.md). |

Use [grill](../grill/SKILL.md) only when a material product, compatibility, risk or scope decision remains unresolved.

## Recover context

1. Reuse fresh host-injected context or run `vine context` (use `--query "<keywords/path>"` if excerpts omit relevant rules). Read full `.vine/spec/conventions.md` and the active task's `spec.md`/`notes.md` before editing.
2. Match the request to the bound task or unfinished tasks (`vine task start <id>` only to bind or move `planning` → `active`, then refresh context). Keep single-session work free; create a task only when cross-session handoff or separately tracked acceptance is needed.
3. Treat prior checks and checkpoint reflection entries as reports/evidence, not proof or formal rules. See [context recovery](references/context.md) for host-specific session identity and boundary edge cases.

## Implement the smallest complete change

Record the starting revision and pre-existing edits to isolate this task's diff. Search callers, tests, fixtures, config and exports before editing. Fix bugs at the shared cause unless caller contracts differ, and verify all affected callers.

Take the first option on the **Ponytail Ladder** that fully solves the task:
1. Omit unrequested features, options and flexibility.
2. Reuse an existing compatible helper, component or pattern (same behavior, validation, error and state contracts).
3. Use the standard library or native platform, respecting canonical project wrappers.
4. Use an already-installed dependency; never add a package for a small helper.
5. Write the simplest direct implementation—clear, readable structure over clever compactness.

Respect `ponytail_mode` from context or `.vine/config.json`:
- `full` (default): follow the ladder within the requested scope.
- `lite`: build what was asked; name a materially smaller option in one sentence if available and let the user pick before changing scope.
- `ultra`: also push back on requested complexity unsupported by current use cases and settle it before coding. Honor already-settled decisions.

### Clean & direct code

- **Parse at boundaries, fail fast inside**: normalize untrusted input once at the boundary into a known shape. Inside established contracts, use values directly—do **not** repeat `None`/type guards, use `.get()`/`getattr()` fallbacks for guaranteed fields, add unreachable `else` branches, or wrap code in broad `try`/`catch` that swallows errors or substitutes fake defaults (`""`, `[]`, `{}`). Let broken internal invariants fail loudly.
- **Flat flow, clean shape**: handle edge and error cases with early returns so the happy path stays flat and left-aligned. Keep pure decision/transform logic separate from I/O, locking, or subprocess shells. Avoid both deeply nested monoliths and single-use thin forwarding wrappers.
- **Self-explaining code**: convey intent via exact names and direct data flow. Never write comments that restate *what* the code does; keep comments only for *why*, invariants, or non-obvious hazards.
- **Lean, high-signal tests**: add no new tests if existing coverage already catches the regression. When a concrete regression would slip through, extend the module's existing test file—do **not** spawn new test files for bugfixes or small changes (create a new test file only for a new subsystem or when no matching test file exists). Test observable contracts with compact cases or parameterized tables; skip trivial pass-throughs, repetitive permutations, private-helper unit tests, and brittle mock-call theater.

Never cut requested behavior, trust-boundary validation, data-loss prevention, security, accessibility, or observable-behavior tests. Mark deliberate debt as `shortcut: <limit>, <when to upgrade>`.

## Scoped self-check & required review

After coding, inspect **only this task's diff** before final verification:
- Reuse by matching contract; keep differing contracts separate rather than adding mode flags.
- High cohesion, low coupling (established interfaces, no private-state reach, cycles, or thin forwarding wrappers).
- Flat control flow, pure-vs-I/O clarity, and zero defensive bloat (delete redundant internal guards, error-swallowing catches, and fake fallbacks while preserving real boundary validation, failure recovery, and rationale comments).
- See [scoped simplification](references/simplify.md#implementation-self-check) for the keep-vs-delete checklist; record broader refactors as separate next steps.

After verification, perform a full [review](../review/SKILL.md#when-review-is-required) **only when triggered** (explicit request, security/trust boundaries, persistent writes/recovery, public contracts/CLI/formats, concurrency/shared state, or module boundary changes—including in free sessions). Prefer an independent read-only subagent for high-risk work when available. Fix any blocking `Verdict: fix ... first.` findings, re-verify, and re-review before finishing; see [review before completion](references/completion.md#review-before-completion).

## Delegate autonomously

Use host subagents only for bounded, independent work where parallelism or context savings beat coordination overhead. Keep quick lookups, evolving design and tightly dependent steps direct. Give each subagent exact context, deliverable, verification expectations and non-overlapping write (or read-only) scope; verify returned changes before integrating.

## Verify, reflect and checkpoint

- **Before/after checks**: run `vine context --json` before and after verification; attach `code_state` only when unchanged across the run.
- **Fast checkpoint (preferred, zero temp files)**:
  ```bash
  vine checkpoint --completed "Implemented X" --next "Run regression tests"
  ```
  Add `--validation '{"command":"...","result":"...","code_state":"..."}'`, `--blocker "..."` / `--clear-blockers`, or `--clear-next` (finished free session without blockers only). Use `vine checkpoint --file -` (stdin) for full JSON or `reflection` payloads.
- **Reflect when warranted**: at meaningful checkpoints with a user correction, verified fix or settled decision, record `reflection` candidates/rule-use feedback via `--file -` (skip quiet stages). Full schema and conflict-merge procedure: [checkpoints](references/checkpoint.md).

Save checkpoints after meaningful stages, checks/blockers, before switches/compaction/handoff, and before ending a substantive reply (including free sessions). For completed tasks, follow [completion](references/completion.md) to validate candidates, propose `vine-rules` if justified, and run `vine task done <id>`. End replies in the user's language with skipped/untested work and concrete remaining risks.
