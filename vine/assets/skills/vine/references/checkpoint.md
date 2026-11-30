# Verify and save a cumulative handoff

Read before verification and before saving progress. Save after meaningful stages, significant
checks/blockers, before task switches, compaction or handoff, and before ending a substantive
reply. Free sessions need checkpoints too; only saved work survives sudden closure.

At a meaningful checkpoint, reflect when the work includes a user correction, a verified fix or a
settled reusable decision. Record actual evidence and applicability. A quiet stage needs no lesson.

## Tie verification to the code tested

Run full `vine context --json` before checks and again afterward. Record the initial `code_state`
only if unchanged; otherwise recheck or label the old results historical. Lightweight injected
context is insufficient. Fingerprints cover tracked and nonignored files except `.vine/`, not
ignored files, dependencies or external services. `unknown` is valid when Git cannot fingerprint.
A matching fingerprint does not prove a command ran or adequately covered the change.

## Save without losing another writer's work

1. Run `vine context --json` and read the full record at `checkpoint.target`. For a task, merge
   the task's current handoff regardless of author. For the shared journal, merge only the
   handoff whose `session` matches the current context; if none exists, start with no prior work.
   `checkpoint.base_revision` covers the **whole target file** in both cases.
2. Preserve completed work, checks (with their original fingerprints), current blockers and
   unfinished next steps. Write UTF-8 JSON, normally under `.vine/`. This example records work
   before verification; replace its values with your own:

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

   Record completed work or a concrete blocker. For each check, include `command`, `result` and
   the `code_state` tested; `validation: []` means none ran. `next` is required: only a finished
   free session with no blockers may use `[]`.

3. Run `vine checkpoint --file <json>`. On conflict, confirm the intended target and repeat the
   read and merge before retrying; never refresh just the token. The CLI stamps the session and time.

## Capture optional reflection

Add `reflection` only when there is experience worth preserving. Both of its arrays are optional,
and older checkpoints without `reflection` remain valid.

Each candidate has:

- `id`: a lowercase slug of at most 64 letters, digits and hyphens, starting with a letter or digit.
- `trigger`: `correction`, `verified_fix` or `decision`.
- `lesson`, `applies_when` and, optionally, `exceptions`: the reusable experience, its applicability
  and any limits.
- `evidence`: an array of nonempty strings. It may be empty while status is `candidate`, but
  `validated` requires at least one evidence item.
- `status`: `candidate`, `validated` or `rejected`.

Each feedback entry has:

- `id`: a stable unique identifier with the same slug format as candidate IDs.
- `rule`: the exact current or historical rule text that was used.
- `outcome`: `helpful`, `ineffective` or `outdated`.
- `evidence`: a nonempty array of nonempty strings describing the observed result.

Reflect on rules actually used, not rules merely noticed. The working agent judges whether evidence
supports a candidate and compares it with the full conventions for semantic duplicates and
conflicts. The CLI validates structure and references; it does not establish truth or reuse, and no
background model performs that judgment.

Reflection arrays are upserts by `id`. Repeating an `id` updates that entry. Omitting an array or
sending `[]` retains saved entries, so a checkpoint never erases reflection through omission. To
retire a candidate, upsert it with status `rejected`; it remains historical but cannot be promoted.

Normal checkpoint saves upsert records. When a free session's detailed handoff moves into an
existing task, a same-`id` record with distinct content is an identity conflict: the merge must
surface it and preserve both sources instead of silently replacing either. Resolve the record
identity, reread, and retry.

Task checkpoints update the notes' handoff region; journal keeps a result sentence and link.
Selecting/creating a task moves the free session's detailed handoff and reflection into task notes.
If the task already has a checkpoint, its progress and validation stay current. Read the imported
free-session handoff separately and reconcile relevant details in the next checkpoint.

Candidates remain checkpoint evidence. [Completion](completion.md) decides whether one is reusable
and proposes any convention change; storing a candidate never changes a formal rule by itself.
