# Complete a task and maintain rules

Use when acceptance criteria are met or `done [id]` is requested. Compare acceptance with actual evidence; leave unfinished work active.

For `done <id>`, checkpoints follow the session binding: if `<id>` is not bound, save pending work first, run `vine task start <id>`, confirm `vine context --json` points to its notes, and read its full `spec.md` and `notes.md`.

## Review before completion

When [review is required](../../review/SKILL.md#when-review-is-required), finish it after the [scoped self-check](simplify.md#implementation-self-check) and verification, before declaring work done (including free sessions) or running `vine task done`. Record reviewed scope, `code_state`, verdict and limits in notes/checkpoint.

A `Verdict: fix <numbers> first.` keeps work unfinished. Fix within authorized task scope, repeat the scoped self-check, rerun affected verification and re-review the final change. Reviewers stay read-only; record out-of-scope follow-ups as next steps. Save a checkpoint before completing (the CLI does not verify review).

## Collect completion evidence & reassess reflection

1. Inspect this task's diff for `shortcut:` comments and recheck shortcuts in affected flows; record limits, revisit conditions and evidence in notes (leave missing conditions explicit).
2. Review all reflection candidates and feedback against the full `.vine/spec/conventions.md`:
   - Mark a candidate `validated` only when recorded evidence supports a reusable rule; otherwise keep `candidate` or mark `rejected`.
   - Compare meaning, not just wording: prefer an exact `revise` over adding a near-duplicate.
   - `outdated` / `ineffective` feedback informs an explicit `revise`/`remove` proposal; feedback never edits rules directly.

## Propose convention changes

Add actual operations in a top-level fenced `vine-rules` JSON array in `notes.md`:

```vine-rules
[
  {"op": "add", "candidate": "checkpoint-conflict-merge", "new": "- A verified reusable rule", "reason": "Evidence and future use"},
  {"op": "revise", "old": "- Exact old rule including its bullet", "new": "- Corrected rule", "reason": "Changed contract and evidence"},
  {"op": "remove", "old": "- Exact obsolete rule", "reason": "Why it no longer applies"}
]
```

- `add` / `revise` may link `candidate: "<id>"` (`remove` does not); direct proposals without a candidate remain valid.
- Before first application, a linked candidate must exist in the formal checkpoint with `status: "validated"` and non-empty evidence (examples do not qualify). Any invalid reference or ambiguous `old` match aborts the batch atomically.
- Provenance receipts are stored in `.vine/spec/.rule-receipts.json` (plus legacy inline receipts) so retries skip applied operations without cluttering `conventions.md`. Retiring an applied rule requires an explicit `revise`/`remove`.
- Do not also hand-edit `conventions.md` or duplicate proposals under legacy `## Post-Task Learnings`.

After saving the final [checkpoint](checkpoint.md), run `vine task done <id>`. With `auto_distill: true` (default), proposals apply before archival (conflicts keep the task open); with `false`, archival skips distillation (use `vine spec distill <id>` manually if needed). Report actual commands run and remaining limits.
