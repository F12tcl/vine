# Scoped simplification

Use **Checks** during implementation or review; the editing steps below apply only while implementing an authorized change. Project conventions and task acceptance stay authoritative.

## Checks

- **Reuse by contract**: search implementations, exports, callers and tests before duplicating. Reuse when behavior, validation/error contracts and state semantics match; keep differing contracts separate rather than adding mode flags.
- **High cohesion**: keep logic for one responsibility together; split when a concrete responsibility, nesting, or testing boundary calls for it—never into single-use thin wrappers just to lower line counts.
- **Low coupling**: use established module interfaces and dependency direction; avoid private-state reach, cycles, and forwarding wrappers.
- **Flat & clear flow**: prefer guard clauses and early returns so the happy path stays flat; separate pure logic from I/O, locks, and subprocess calls. Express intent through names and data flow; delete comments that merely narrate *what* the code does while preserving *why*, invariant, and hazard comments. Simplicity beats terse density.
- **No defensive bloat**: parse and validate once at trust boundaries. A type annotation does not validate untrusted input. **Delete** redundant internal null/type checks, `.get()`/`getattr()` fallbacks on guaranteed fields, unreachable `else` branches, broad `try`/`catch` that swallows errors, and silent fake defaults that smear bad state downstream. **Keep** guards only for trust boundaries, documented optional-input behavior, explicit failure recovery, or mutable/shared state that can go stale.
- **Lean tests**: merge or delete unnecessary new test files, duplicate cases, trivial pass-through tests, private-helper tests, and brittle mock-call theater. Keep compact observable-behavior cases that catch concrete regressions existing tests would miss.
- **Behavior**: preserve public interfaces, success/error contracts, side effects and failure recovery without weakening any trust boundary.

## Implementation self-check

1. Inspect this task's diff against its starting revision and pre-existing edits (include new task files in full; leave ambiguous edits untouched and note them).
2. Apply **Checks** within the task's changed ranges using surrounding callers for context. Record broader refactors as separate next steps.
3. Make only concrete improvements one file at a time; skip edits if the diff is already clean.
4. Re-verify affected checks using [verification fingerprints](checkpoint.md) after the final edit, and record changes, actual commands/results and limits in the checkpoint.
