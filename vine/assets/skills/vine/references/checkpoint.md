# Verify and save a cumulative handoff

Save after meaningful stages, significant checks/blockers, before task switches/compaction/handoff, and before ending a substantive reply (including free sessions).

## Tie verification to the code tested

Run full `vine context --json` before and after running checks. Record the captured `code_state` only if unchanged across the run; otherwise rerun or label old results historical. Lightweight context leaves `code_state: unknown`. Fingerprints cover Git-tracked and nonignored project files excluding `.vine/` (not ignored files, dependencies or external services).

## Save without losing another writer's work

### Option A: Incremental CLI flags (preferred for routine progress, no temp files)

```bash
vine checkpoint \
  --completed "Updated the retry limit" \
  --validation '{"command":"npm test","result":"25 passed","code_state":"sha256:..."}' \
  --next "Run review"
```

The CLI merges under the project OS lock, preserving prior `completed`, `validation` and `reflection` entries. Use `--blocker "..."` / `--clear-blockers` to update current blockers, `--clear-next` only for a finished free session with no blockers, and optionally `--target` + `--base-revision` for strict conflict checking.

### Option B: Full JSON payload via stdin (`--file -`) or file (`--file <path>`)

Use this when adding/updating `reflection` or replacing the full handoff:

1. Run `vine context --json` (or `--lightweight --json` when no checks ran) and read the full record at `checkpoint.target`.
2. Merge the task's current handoff (or, in `journal.md`, only the handoff matching your `session`). `base_revision` covers the whole target file.
3. Pipe UTF-8 JSON to `vine checkpoint --file -` (avoids leaving temp files in `.vine/`):

```json
{
  "target": "<context.checkpoint.target>",
  "base_revision": "<context.checkpoint.base_revision>",
  "completed": ["Updated the retry limit"],
  "validation": [],
  "blockers": [],
  "next": ["Run the retry regression test"]
}
```

Record completed work or a concrete blocker. `next: []` is allowed only for a finished free session with no blockers. On conflict, confirm the target, reread and merge—never just swap `base_revision`.

## Capture optional reflection

Include `reflection` only for a user correction, verified fix, or settled reusable decision (skip quiet stages). Both arrays are optional and upsert by `id` (omitting or sending `[]` preserves saved entries; retire a candidate by upserting `status: "rejected"`):

- `candidates[]`: `id` (`[a-z0-9][a-z0-9-]{0,63}`), `trigger` (`correction` | `verified_fix` | `decision`), `lesson`, `applies_when`, optional `exceptions`, `evidence` (string array; required non-empty when `status: "validated"`), `status` (`candidate` | `validated` | `rejected`).
- `feedback[]`: `id` (slug), `rule` (exact current/historical rule text actually used), `outcome` (`helpful` | `ineffective` | `outdated`), `evidence` (non-empty string array).

The working agent judges truth, reuse and semantic duplicates; the CLI checks schema and references only.

## Migration & journal behavior

Task checkpoints update `notes.md` and write a short link in `journal.md`. Creating or starting a task moves a free session's handoff and reflection into `notes.md`; if the task already has a checkpoint, its progress stays authoritative and the free handoff is appended separately for reconciliation. Same-`id` reflection conflicts with distinct content block migration until resolved.
