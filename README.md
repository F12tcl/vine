<div align="center">

# 🌿 Vine

**Project-local lifecycle and memory for AI coding agents.**

Give Claude Code, Codex, Pi and Antigravity a shared workflow for planning, implementation,
review and handoff. Keep the project's knowledge in readable files alongside the code.

[![npm](https://img.shields.io/npm/v/vine-harness?logo=npm&label=npm)](https://www.npmjs.com/package/vine-harness)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)](pyproject.toml)
[![Node 16+](https://img.shields.io/badge/node-16%2B-339933?logo=node.js&logoColor=white)](package.json)
[![Hosts](https://img.shields.io/badge/hosts-Claude%20Code%20%7C%20Codex%20%7C%20Pi%20%7C%20Antigravity-8a2be2)](#supported-hosts)

[Quick start](#quick-start) · [Workflow](#the-everyday-workflow) · [Commands](#command-reference) · [中文说明](#中文说明)

</div>

Agent work often spans multiple conversations, machines and coding tools. Without an explicit
handoff, the next session has to reconstruct the goal, repeat investigations and guess which
checks still apply. Vine gives that work a durable home: project rules, task specs, execution
notes and versioned checkpoints.

**The agent investigates, makes decisions, writes code and evaluates evidence. The CLI assembles
context, validates records and saves them.** Vine uses the Python standard library at runtime;
it does not call a model or require a memory service. Your coding host supplies the agent.

## Contents

- [Why Vine](#why-vine)
- [Quick start](#quick-start)
- [Installation options](#installation-options)
- [The everyday workflow](#the-everyday-workflow)
- [Three skills, one workflow](#three-skills-one-workflow)
- [Project records](#project-records)
- [Context and session recovery](#context-and-session-recovery)
- [Checkpoints and verification](#checkpoints-and-verification)
- [From experience to project rules](#from-experience-to-project-rules)
- [Supported hosts](#supported-hosts)
- [Configuration](#configuration)
- [Command reference](#command-reference)
- [Upgrades and removal](#upgrades-and-removal)
- [Troubleshooting](#troubleshooting)
- [How the project is organized](#how-the-project-is-organized)
- [Contributing](#contributing)
- [中文说明](#中文说明)
- [License and acknowledgements](#license-and-acknowledgements)

## Why Vine

- **Resume with the right context.** `vine context` brings together the project's purpose,
  architecture, conventions and unfinished work. Topic and path queries help find relevant rules.
- **Carry work between hosts.** A task's scope, decisions, validation and next steps remain in
  the project when you switch between Claude Code, Codex, Pi and Antigravity.
- **Keep handoffs trustworthy.** Checkpoints use record revisions and a short OS lock to detect
  competing writers. Validation records retain the code state they actually tested.
- **Write the smallest complete solution.** Search for compatible existing code first, prefer
  standard-library features and keep responsibilities cohesive and dependencies explicit.
- **Review according to risk.** The workflow requires review for security, persistent writes,
  public contracts, concurrency and module-boundary changes, as well as explicit review requests.
- **Turn verified experience into better rules.** Candidate lessons and rule-use feedback stay
  inspectable in notes. Explicit proposals add, revise or remove conventions on task completion.
- **Keep each fact in one place.** Lifecycle status, acceptance criteria, architecture and
  execution evidence have separate owners, so a handoff does not create another progress ledger.

Vine is useful for long-running changes, interrupted work, projects with several agent windows,
and teams that want readable task history and engineering rules. It also works with a single host.
Small changes can use a free-session checkpoint without creating a task.

### What's new in 0.6.0

- **Recovery is cheaper and cache-aware.** The Pi extension reuses a project fingerprint instead of re-injecting identical context, `vine context --lightweight` returns the short record without hashing the working tree, and a handoff can be written with `vine checkpoint --file -` (stdin) or lock-merged incremental flags (`--completed`/`--validation`/`--blocker`/`--next`), so no temp file or full rewrite is needed.
- **Corrupt state is reported, not overwritten.** An unreadable `.vine/.template-hashes.json`, `config.json` or saved checkpoint block stops uninstall, install/update, `vine add` and incremental checkpoint appends while leaving your files intact; `vine update -f` rebuilds ownership from the templates when you choose to start over.
- **Distilled rules survive interruption.** Provenance receipts moved to `.vine/spec/.rule-receipts.json`, are written before the rule text, and are trusted only once their effect is present. A crash between the two writes is reconciled by the next distill instead of dropping the rule or failing on a vanished old text.
- **Portable hooks for shared repos.** `--portable` emits PATH python and a Codex resolver that locates `.vine/hooks` from any subdirectory, and update/uninstall still recognize and remove Vine's own entries without touching look-alike user commands.
- **Transcript search reads less.** ASCII prefiltering, bounded foreign-file probes, concrete line hits, a written negative cache for rejected foreign transcripts, eviction of caches reattributed to another project, and compaction summaries that stay searchable even when canonical messages are deduplicated.
- **Smaller rules, sharper review.** `AGENTS.md` and the skills are about 26% shorter and now state clean-code and lean-test policies explicitly; task resolution prefers the active task and bounds generated slugs to 64 characters.

To upgrade an existing npm installation, run `npm install -g vine-harness@0.6.0`, then `vine update --dry-run` and `vine update` in each project. Pre-existing user `AGENTS.md` / `CLAUDE.md` files are never overwritten; Vine-installed `AGENTS.md` copies refresh when unedited or report a conflict when customized.

### What's new in 0.5.1

- **Verification matches the files on disk.** `code_state()` hashes the bytes and modes of Git-tracked and nonignored working files instead of trusting Git index metadata, so `assume-unchanged`, `skip-worktree` and staging unchanged content can no longer make an old check look current. Unreadable files, symlinks and submodules report `unknown`. The fingerprint format changed, so checks saved by earlier versions need a fresh run.
- **One lock covers installation, configuration and removal.** A root-level `.vine.lock` outside `.vine/` serializes platform configuration, managed installation and the final state removal, and platform updates read and write `config.json` under that lock. A concurrent `vine add` can no longer lose a configured platform or leave hooks pointing at removed scripts, and uninstall no longer deletes the lock other commands are using.
- **Failed task creation leaves nothing behind.** `vine task new` validates the free-session handoff before it publishes task metadata. A failure restores the journal and removes the new task directory, so a retry no longer leaves extra planning tasks.
- **Context reads only what it can show.** Full context reads unfinished task notes inside its display budget and counts the rest from metadata, and free-session recovery reuses the journal record it already read. A 200-task fixture read 8 notes instead of 200.
- **`vine mem --source` filters a search, not the cache.** A source-filtered search keeps the digests the configured platforms already cached, so startup snippets survive the query.
- **`--json` output stays parseable.** Migration and version-drift notices go to stderr, so `vine platforms --json` and the other machine-readable commands keep a clean stdout.

To upgrade an existing npm installation, run `npm install -g vine-harness@0.5.1`, then `vine update --dry-run` and `vine update` in each project. Pre-existing user `AGENTS.md` / `CLAUDE.md` files are never overwritten; Vine-installed `AGENTS.md` copies refresh when unedited or report a conflict when customized.

### What's new in 0.5.0

- **Faster Git-index code fingerprinting & sharper context.** `code_state()` now uses Git index metadata plus working-tree diffs with per-parent boundary caching (order-of-magnitude faster on larger repos) while keeping nested `.vine/` isolation and symlink/submodule safety. Context excerpts keep short distilled conventions in lightweight recovery, match two-letter technical terms (`pi`, `ui`, `db`, `ci`), strip README badge noise, and score relevance from task titles rather than raw JSON keys.
- **Safer upgrades, locking & rule parsing.** Vine-installed `AGENTS.md` and unedited `CLAUDE.md` now refresh via manifest hashes during `vine update` (edited `AGENTS.md` reports a conflict and stays untouched; pre-existing user entry files are never claimed). Install/update uses single-pass planning, preflights boundaries before taking `.vine/.write.lock`, and protects `config.json` and install/uninstall writes under the project OS lock. `vine-rules` distillation now parses only top-level fenced blocks and ignores outer Markdown fences, blockquotes, and indented examples.
- **Stricter, faster `vine mem` & async Pi CLI.** Explicit foreign `cwd` transcripts no longer leak across lossy encoded directory collisions (e.g. `app/api` vs `app-api`), unchanged foreign transcripts are skipped via `.vine/.mem/ignored.json`, and Codex search deduplicates canonical messages against event mirrors. Pi `/vine` CLI commands now run asynchronously without blocking the event loop, and Pi rejects symlinked `.vine` roots consistently with the Python runtime.

To upgrade an existing npm installation, run `npm install -g vine-harness@0.5.0`, then `vine update --dry-run` and `vine update` in each project. Pre-existing user `AGENTS.md` / `CLAUDE.md` files are never overwritten; Vine-installed `AGENTS.md` copies refresh when unedited or report a conflict when customized.

## Quick start

Install **Python 3.9+** first. The npm launcher also requires **Node 16+**; your coding host may
have its own newer runtime requirements.

```bash
npm install -g vine-harness
cd path/to/your-project
vine init --codex -u alice
vine context
```

Replace `path/to/your-project` with your repository root. Choose the adapters you use:

```bash
vine init --claude --codex --pi -u alice
# Or include every supported host:
vine init --all -u alice
```

`vine init` creates project records and installs the selected skills and adapters. With no host
flags, it detects recognizable existing platform files; when none are found, it installs all four
adapters. An ordinary `init` inside an existing Vine project re-enters that project rather than
resetting its records. Run initialization and forced reinitialization from the intended project root.

`init --force` overwrites edited managed skills, hook scripts and the Pi extension. For routine
refreshes, preview with `vine update --dry-run` and use `vine update -n` to merge custom templates;
keep a copy of edits before forcing replacement. See [upgrades and removal](#upgrades-and-removal).

Open or restart your coding host in the project so it can discover the installed assets. Ask it to
use the `vine` skill for implementation, `grill` for unresolved design decisions or `review` for
inspection. [Host setup](#supported-hosts) explains automatic recovery and Pi's slash commands.

For your first substantial change:

```bash
vine task new "Add retry support" --desc "Retry requests only when repetition is safe."
vine task list
vine task start <task-id>
vine context
```

Replace `<task-id>` with the ID printed by `task new`. A new task is in **planning** and normally
binds this conversation; `task start` moves it to **active**. Write its scope and acceptance criteria
before implementation. Continue an already-bound active task directly.

These examples assume the coding host's shell supplies a conversation identity. In a standalone
terminal, use a stable `vine --session <your-id>` prefix for lifecycle and checkpoint commands;
see [session identity](#session-identity).

## Installation options

### npm

```bash
npm install -g vine-harness
vine --version
```

The npm package includes the Python engine and assets. Its launcher adds the package to
`PYTHONPATH` and forwards arguments to `python -m vine`; an additional pip installation is not
required. It installs both `vine` and the shorter `vn` command, with no npm runtime dependencies.
Python must already be available on your machine.

### Run with npx

```bash
npx vine-harness init --codex -u alice
npx vine-harness context
```

Use this when you prefer running the package without a permanent global npm installation. Continue
using the `npx vine-harness` prefix in place of `vine`; the Python requirement is the same.

### Python from source

```bash
git clone https://github.com/F12tcl/vine.git
cd vine
python -m pip install -e .
vine --version
```

Use `python3` where that is your system's Python command. A virtual environment is suitable for
isolating an editable development installation. The Python entry point is `vine`; the `vn` alias
belongs to the npm launcher. From the source checkout, `python -m vine --help` also works without
installing an entry point.

After installing, change to the project you want to manage and run `vine init` there.

### Pi package

Vine also exposes its skills and extension through Pi's package system:

```bash
pi install npm:vine-harness
```

This registers the packaged extension and skills with an existing Pi installation. Project records
still live in `.vine/`. The separate `vine init --pi` path installs those records and a project-local
extension; see [Pi](#pi) when choosing which extension loading path to enable.

## The everyday workflow

The saved lifecycle in `task.json` is **planning → active → done**. Completion moves the task into
the archive; `task list --all` displays archived records as `archived`. Checkpoints preserve progress
throughout the work, not only at the end.

```mermaid
flowchart LR
    A[Recover context] --> B[Set scope]
    B --> C[Implement]
    C --> D[Simplify task diff]
    D --> E[Verify final code]
    E -->|Review required| F[Review]
    E -->|Otherwise| G[Save checkpoint]
    F --> G
    G --> H[Complete and archive]
    F -->|Blocking finding| C
```

### 1. Recover and select the work

```bash
vine context
vine task list
vine task start <task-id>
vine context
```

At session entry or after compaction, reuse fresh Vine context already injected by the host;
otherwise run `vine context`. An unbound conversation can still see project progress. Select a
clearly matching task, then refresh context. If it is already bound and active, continue it.

Read the full conventions, relevant architecture, task `spec.md` and `notes.md` before editing.
Context excerpts help navigate those records; they do not replace them.

### 2. Settle the scope

Use `grill` when the request contains material uncertainty. The agent investigates code, callers,
tests and configuration first, then asks about decisions the repository cannot answer. It records
agreed scope and observable acceptance in the task spec.

For example, a retry task might specify:

```markdown
## Goal
Retry transient failures only for requests whose contract allows safe repetition.

## Acceptance
- Existing request and error interfaces remain compatible.
- Retry limits and exhausted retries have regression coverage.
- Operations that can duplicate a write keep their current behavior.

## Boundaries
Adding a new idempotency mechanism is a separate change.
```

This is an illustrative application task, not a feature built into Vine. A clear implementation
request can proceed directly; every task does not need a question round or an ADR.

### 3. Implement the smallest complete change

The `vine` skill follows the Ponytail ladder:

1. Omit features, options and flexibility outside the request.
2. Reuse existing code when behavior, validation, errors and state semantics match.
3. Prefer the standard library or native platform.
4. Use an already-installed dependency before adding another package for a small helper.
5. Use one clear line when readable; otherwise write the minimum correct implementation.

Keep logic for the same responsibility together and use established module interfaces. Preserve
trust-boundary validation, required failure recovery, security and accessibility. Test observable
behavior: run existing tests, and add or extend a case only for a regression they would miss. Mark deliberate debt as
`shortcut: <the limit>, <when to upgrade>`.

### 4. Simplify and verify

After implementation, inspect this task's diff against its starting revision. The
[scoped self-check](vine/assets/skills/vine/references/simplify.md#implementation-self-check) checks
compatible reuse, high cohesion, low coupling and clarity while preserving the completed behavior.
Validate at trust boundaries and trust established internal contracts for unchanged values. The
self-check targets redundant guards and error-masking fallbacks; defensive branches need a reachable
failure and an explicit response. Keep required errors, documented defaults and optional inputs,
real failure recovery, and revalidation of mutable/shared state when an earlier check can become stale.
Improvements requiring a broader refactor remain separately scoped work.

```bash
vine context --json
# Run the project's relevant checks against the final change.
vine context --json
```

Keep the actual commands and results. Record the tested fingerprint only if the full code state
is unchanged afterward; otherwise rerun affected checks or label the earlier results historical.
See [verification records](#checkpoints-and-verification) and this repository's
[contributor checks](#contributing).

### 5. Review and save the handoff

Before declaring implementation finished, assess the
[required-review policy](vine/assets/skills/review/SKILL.md#when-review-is-required).
Full review is required for:

- An explicit request for review.
- Security or trust boundaries.
- Persistent writes and their failure recovery.
- Public APIs, CLI behavior, configuration/data formats or compatibility.
- Concurrency and shared state.
- Module dependencies, interfaces or responsibility changes.

When none of those conditions applies, the scoped self-check and relevant verification suffice;
no review note is needed. Documentation that changes a public
contract or agent policy can still require review. For high-risk work, prefer an independent
read-only reviewer when useful host delegation is available.

A blocking verdict keeps the task unfinished. Fix within the authorized scope, repeat the scoped
self-check, rerun affected verification and review the revised change. Reviewers remain read-only.

Prepare the payload described under [checkpoints](#checkpoints-and-verification), then save:

```bash
vine checkpoint --file .vine/handoff.json
```

Record completed work, checks, blockers, next actions and useful reflection. Include the review
result when a review took place. Save after meaningful stages, significant verification or blockers, before switches,
compaction or handoff, and before ending a reply with substantive progress.

### 6. Complete and archive

When asked to finish a named task that is not bound, save any pending work, run `vine task start <id>`,
and check that fresh `vine context --json` points to its notes. Read its spec and notes first.
Once acceptance criteria are met, collect this task's debt markers, reflection and rule-use
feedback in notes. Evaluate any reusable lesson against the full conventions and prepare explicit
rule operations if justified. Save the final checkpoint, then run:

```bash
vine task done
vine task list --all
```

With `auto_distill: true`, completion validates and applies proposed lessons before marking the
task `done` and archiving it under `.vine/archive/<YYYY-MM>/`. A rule conflict leaves the task
unfinished for correction and retry. With `auto_distill: false`, completion archives without
checking or applying rule proposals. `vine task done <task-id>` names the task to archive;
`vine task archive <task-id>` handles older completed tasks that have not yet been archived.

**The CLI does not run tests, invoke a reviewer or prove acceptance.** Those judgments and their
evidence belong to the agent's workflow. Partial work stays active with an executable next step.

## Three skills, one workflow

| Skill | Use it for | Result |
| --- | --- | --- |
| [grill](vine/assets/skills/grill/SKILL.md) | Material uncertainty in requirements or design | Evidence-based decision rounds and agreed scope in the right records |
| [vine](vine/assets/skills/vine/SKILL.md) | Implementation, resumption and task completion | Small complete changes, scoped self-check, verification and cumulative handoff |
| [review](vine/assets/skills/review/SKILL.md) | A diff, branch, PR, component or whole project | Concrete defects, test gaps and unnecessary code, with evidence and minimal fixes |

Use your host's skill picker or ask it to use the named skill. Native invocation syntax depends
on the host; Pi also supplies the [commands below](#pi).

`grill` asks independent decisions whose prerequisites are settled, usually two or three in a
round. It retains previous answers and continues independent investigation while waiting. Vocabulary
belongs in the glossary; only decisions meeting all ADR criteria get an ADR.

`review` traces affected callers and behavior beyond the diff, checks the applicable conventions
and admits findings only with a concrete case. It groups findings as **Must fix**, **Should fix**
and **Nice to have**, and concludes with `Verdict: Ship.` or `Verdict: fix <numbers> first.`
A review-only request does not authorize implementation changes.

Running **`vine review` in a terminal prints the review protocol**. Activate the review skill in
your agent to perform the inspection. The shared
[context](vine/assets/skills/vine/references/context.md),
[checkpoint](vine/assets/skills/vine/references/checkpoint.md),
[simplification](vine/assets/skills/vine/references/simplify.md) and
[completion](vine/assets/skills/vine/references/completion.md) references define the detailed policy.

## Project records

Vine stores its formal project knowledge in plain Markdown and JSON. Each kind of information has
one authoritative location:

| Information | Sole formal source | Updated by |
| --- | --- | --- |
| Project purpose and usage | `README.md` | Product/documentation changes |
| Architecture, modules and boundaries | `.vine/spec/architecture.md` | Agreed architecture changes |
| Engineering rules, reusable lessons and known debt | `.vine/spec/conventions.md` | Explicit rule maintenance, normally through task completion |
| Domain vocabulary | `.vine/spec/glossary.md` | `vine spec term` |
| Qualifying architectural decisions | `.vine/spec/adr/` | `vine spec adr` |
| Lifecycle status | Task `task.json` | Task lifecycle commands |
| Goal, scope and acceptance criteria | Task `spec.md` | Scope decisions |
| Completed work, verification, blockers, next steps and reflection | Task `notes.md` | Agent-authored checkpoints and supporting notes |
| Cross-task navigation and free-session handoffs | `.vine/workspace/journal.md` | Checkpoints and lifecycle updates |

A typical initialized project looks like this; glossary and ADR files appear on first use:

```text
project/
├── README.md
├── AGENTS.md                       # Shared agent entry guidance, when absent
├── CLAUDE.md                       # Claude entry/import, when selected and absent
├── .vine/
│   ├── config.json
│   ├── spec/
│   │   ├── architecture.md
│   │   ├── conventions.md
│   │   ├── glossary.md              # Created on first term
│   │   └── adr/                     # Created on first ADR
│   ├── tasks/<task-id>/
│   │   ├── task.json
│   │   ├── spec.md
│   │   └── notes.md
│   ├── archive/<YYYY-MM>/<task-id>/
│   ├── workspace/journal.md
│   └── hooks/                      # Installed standalone readers and helpers
├── .agents/skills/                 # Shared skill tree
└── <host-specific configuration>   # Selected adapters only
```

When a task has notes, the journal stores a result sentence and a link rather than copying the
execution history. A free session uses the journal checkpoint target returned by context. On task
creation or selection, its detailed handoff moves into task notes and leaves a navigation link.
If the task already has a checkpoint, it stays current: the incoming free-session progress is
kept separately for reconciliation. Handwritten legacy notes also stay current until the task
gets an explicit checkpoint. In the full `vine context` overview a returning free session sees
its own checkpoint first, with the remaining recent-handoff slots filled from the project journal.

The glossary defines vocabulary rather than implementation. An ADR is appropriate only when a
decision is **hard to reverse**, **surprising without context** and **the result of a real trade-off**.
All three are required; other decisions stay in the task spec.

Developer identity, session pointers, locks, package pointers and transcript caches are local state.
Vine adds ignore entries for that state. The root `.vine.lock` stays in place after uninstall so
concurrent commands can keep using the same lock. Choose your repository's policy for sharing formal specs,
tasks and archived notes: commit them or transfer them deliberately if another machine needs them.
This Vine source repository ignores `.vine/` and generated host copies, so a Git clone alone does
not carry its local execution records.

## Context and session recovery

### What context reads

```bash
vine context
vine context --query "locking checkpoint"
vine context --query "vine/assets/hooks/records.py"
vine context --json
```

Context discovers the nearest `.vine/` root and reads that project's formal records. It is
read-only: it does not select a task, migrate a handoff, refresh transcript indexes or call a model.
It rejects record paths escaping the project boundary.

Output has an **18,000-character budget**, prioritizing bound work and conventions. Blockers and
next actions precede completed history. Omission counts and full-source paths help the agent find
what was left out; excerpts are deterministic rather than model-generated summaries.

Without `--query`, convention relevance comes from the bound task's title, spec and next steps.
An explicit topic, keyword or path query changes excerpt selection while retaining core rules and
source navigation. The complete conventions remain authoritative.

The JSON form includes `root`, `session`, `text`, `code_state` and the checkpoint's `target` and
`base_revision`. Use the full form when preparing validation or a save.

### Automatic recovery and explicit verification

Claude Code and Codex startup hooks, and Pi before-agent recovery, use the same installed reader.
Startup shows core conventions and a short list of unfinished tasks. A free session recovers only
its own handoff; a bound session sees its goal, blockers, next steps and latest completed item.
`vine context` shows the wider project overview, recent handoffs and recorded checks. Startup skips
the Git fingerprint, so saved checks are unverified. Explicit verification reads the working files.
Checks recorded with an older fingerprint algorithm require a fresh run. Antigravity runs context actively.

Reuse fresh host-injected context for the run, refresh after task selection, and run full
`vine context --json` before verification and again after the checks. The reader lives in
`.vine/hooks/`, so recovery does not depend on the original package's location.

### Session identity

Task binding is per conversation, not a single project-wide active-task choice. Claude's hooks
bridge its native ID, Codex shell commands use `CODEX_THREAD_ID`, and Pi binds the session manager's
ID. A new conversation selects a task by ID while keeping its own native identity.

If your terminal has no host-provided identity, choose one stable ID for that conversation and
prefix its commands consistently:

```bash
vine --session retry-work task new "Add retry support"
vine --session retry-work task start <task-id>
vine --session retry-work context --json
vine --session retry-work checkpoint --file .vine/handoff.json
```

Use a different ID for a different conversation. Unidentified legacy shells share a pointer for
compatibility, but checkpoint saves require an identity. Separate bindings stay independent;
writes to the same task still detect record conflicts. Prefer exact task IDs, and use a concrete
archive path when old records make a historical ID ambiguous.

## Checkpoints and verification

A checkpoint is a **cumulative handoff**, not a transcript or a claim that tests pass. Save the
work the next session needs: completed changes, actual checks, blockers and any remaining next steps.

1. Run full `vine context --json` and read the latest full record at `checkpoint.target`.
2. Merge the task's current handoff, or, in the shared journal, only the handoff for your `session`.
   With no matching journal handoff, start fresh. The base revision still covers the whole file.
3. Copy the returned target and base revision into a UTF-8 JSON payload.
4. Save it with `vine checkpoint --file <path>`.

This illustrative payload records a stage with no checks yet. Replace the strings with your actual
context and work; the destination may be task notes or a free-session journal target:

```json
{
  "target": "<context.checkpoint.target>",
  "base_revision": "<context.checkpoint.base_revision>",
  "completed": ["Implemented the requested retry behavior"],
  "validation": [],
  "blockers": [],
  "next": ["Run retry regression checks and review the final change"]
}
```

When checks have run, each entry in `validation` has this form:

```json
{
  "command": "<actual verification command>",
  "result": "<observed result and relevant limits>",
  "code_state": "<full code state at verification time>"
}
```

`validation: []` means no checks ran; `blockers: []` means no blockers. Record completed work or a
concrete blocker. Always include `next`: use `[]` only when a free session has finished its work
with no blockers. A bound task or an unresolved blocker requires a next action. Saving a checkpoint
does not complete or archive a task.
The input file is limited to 256 KiB and the serialized payload to 64,000 characters; keep supporting
detail in task notes. The CLI stamps the source session and save time.

Git fingerprints cover tracked and nonignored project files, excluding `.vine/`. They do not cover
ignored artifacts, dependencies or external services; they are `unknown` when a reliable fingerprint
cannot be obtained. Confirm the full state is unchanged across your checks. A changed or unknown
state makes saved validation historical/unverified. Even a matching state remains a reported result,
not independent test attestation.

Checkpoint target and full-record revision are compared inside one short project OS lock, followed
by atomic replacement. Two saves using the same base cannot both succeed. On a conflict, repeat
the read and merge above; do not just replace the revision. Notes remain authoritative if a
process stops before its journal link is updated.

Optional `reflection` preserves lessons and feedback in the same record. Entries are upserted by
stable ID; omission does not erase previously saved reflection. If a free-to-task migration finds
conflicting identities with different content, resolve them before retrying. The
[checkpoint reference](vine/assets/skills/vine/references/checkpoint.md) is the complete schema and
save procedure.

## From experience to project rules

Vine separates experience from effective guidance:

1. **Capture experience.** At a meaningful checkpoint, record a useful user correction, verified
   fix or settled decision as a candidate lesson, with applicability and evidence.
2. **Evaluate it.** Compare evidence and exceptions with the full current conventions. Validate
   reusable candidates, retain uncertain ones or reject unsupported ones.
3. **Propose an operation.** Write an explicit `add`, `revise` or `remove` proposal in notes.
4. **Apply and archive.** `vine task done` applies configured distillation and archives the task.
   `vine spec distill <task-id>` runs distillation manually without completing it.

A quiet stage does not need an invented lesson. Candidate statuses are `candidate`, `validated` and
`rejected`. A validated candidate requires nonempty evidence; storage or validation alone never
turns it into a formal rule.

<details>
<summary><b>Example: optional reflection in a checkpoint</b></summary>

Add a `reflection` object alongside the required checkpoint fields. This illustrates a candidate
that still needs validation; use your actual evidence and exact rule text:

```json
{
  "candidates": [
    {
      "id": "retry-safe-requests",
      "trigger": "decision",
      "lesson": "Retry requests only when their contract permits safe repetition.",
      "applies_when": "Adding retry behavior to a request client.",
      "exceptions": "A separate server-enforced idempotency contract can make a write safe to retry.",
      "evidence": ["The reviewed write endpoint exposes no idempotency key."],
      "status": "candidate"
    }
  ],
  "feedback": [
    {
      "id": "retry-safety-rule",
      "rule": "3. **Safety First**: Never cut validation at trust boundaries or error handling that prevents data loss.",
      "outcome": "helpful",
      "evidence": ["Existing write validation was retained while retry behavior changed."]
    }
  ]
}
```

Candidate triggers are `correction`, `verified_fix` or `decision`. Rule-use feedback records the
exact current or historical rule actually used, an outcome of `helpful`, `ineffective` or `outdated`,
and nonempty evidence. Feedback observes a rule's use; it does not modify the rule.

</details>

### Explicit rule maintenance

Put actual operations in a fenced `vine-rules` JSON array in task notes. This syntax example assumes
the candidate has subsequently been validated and saved in the formal checkpoint:

```vine-rules
[
  {
    "op": "add",
    "candidate": "retry-safe-requests",
    "new": "- Retry requests only when their contract permits safe repetition.",
    "reason": "Retry failure cases were verified and the rule is reusable in this project."
  }
]
```

| Operation | Required fields | Candidate reference |
| --- | --- | --- |
| `add` | `op`, `new`, `reason` | Optional |
| `revise` | `op`, `old`, `new`, `reason` | Optional |
| `remove` | `op`, `old`, `reason` | Not used |

Before first applying a candidate-linked add/revise, the candidate must exist in the formal
checkpoint with status `validated`. Copied JSON or fenced examples do not qualify. Direct proposals
without a candidate remain supported. `old` must match the complete existing rule text, including
its bullet, exactly once. An invalid reference, missing rule or ambiguous match blocks the batch.

The agent judges truth, reuse, semantic duplicates and conflicts; the CLI checks structure,
references and exact text. Provenance receipts make applied operations repeatable on retry.
Rejecting a candidate later does not undo an already-applied rule: retirement requires an explicit
revise/remove operation. Evidence and reasons remain in archived notes.

Legacy `## Post-Task Learnings` bullets and standalone `shortcut: <limit>, <when to upgrade>` entries
remain supported. Do not both hand-write a convention and submit the same proposal for distillation.
See the [completion reference](vine/assets/skills/vine/references/completion.md) for exact matching,
retry and legacy-extraction details.

## Supported hosts

| Host | Installed skills | Context recovery | Conversation identity |
| --- | --- | --- | --- |
| Claude Code | `.claude/skills/` plus the shared skill tree | Startup/resume/compaction hooks use the installed reader | Native session ID bridged into shell commands |
| Codex | `.agents/skills/` | Startup/resume/compaction hooks use the same reader | `CODEX_THREAD_ID` in shell commands |
| Pi | `.agents/skills/` | Extension asynchronously reads lightweight context before agent runs | Pi session manager ID |
| Antigravity | `.agents/skills/` and `AGENTS.md` | Agent actively runs context; no automatic startup injection | Exposed host ID or an explicit stable session ID |

Vine's generated adapters use `.vine/hooks/`. Host permissions, hook support and project-trust
settings determine whether automatic hooks execute. `vine platforms` checks configured installation
markers; it does not prove that a live host ran its hooks.

### Claude Code

```bash
vine init --claude
```

Vine merges only its hook commands into `.claude/settings.json` and installs Claude's native skill
copies. If absent, it creates `AGENTS.md` and a `CLAUDE.md` import. Existing entry files are left
intact. If your own `CLAUDE.md` already exists, incorporate the relevant Vine guidance or add
`@AGENTS.md` after checking the shared entry file.

### Codex

```bash
vine init --codex
```

Vine installs skills in `.agents/skills/` and merges its events into `.codex/hooks.json`. Enable and
trust the project's hook configuration as required by your Codex host. Shell commands must retain
the native conversation ID so binding and checkpoints refer to the same conversation.

### Pi

```bash
vine init --pi
```

The project-local adapter is `.pi/extensions/vine.js`; shared skills live in `.agents/skills/`.
Vine can alternatively be loaded as a [Pi package](#pi-package). When both the packaged and local
extension are configured in the same project, keep one loading path enabled to avoid duplicate
registration.

| Pi command | Behavior |
| --- | --- |
| `/vine` or `/vine status` | Show the current task through the CLI |
| `/vine list` | List tasks |
| `/vine start <task-id>` | Bind and start a task |
| `/vine new <title>` | Dispatch the vine skill to create and scope work |
| `/vine done [task-id]` | Dispatch the vine skill's completion workflow |
| `/vine review [scope]` or `/vine-review [scope]` | Dispatch the read-only review skill |
| `/grill [topic]` | Dispatch the decision workflow |

`/vine` defaults to status. For implementation, invoke the native vine skill, such as `/skill:vine`,
or ask the agent to use it. Skill dispatch retains your arguments. Requests made while Pi is busy
queue as native follow-up messages. Context recovery uses the installed standalone reader;
CLI-backed status/lifecycle commands also need a resolvable Vine package installation.

### Antigravity

```bash
vine init --antigravity
```

This integration supplies shared skills and project entry guidance. The agent must actively run
`vine context` and select the task; Vine does not provide automatic startup injection or an
Antigravity transcript adapter. Use an explicit stable session identity when no native ID reaches
the shell.

On Windows, use native PowerShell for lifecycle commands. WSL has its own Python and shell-session
state; use it only with a configured Vine installation and a stable session bridge.

## Configuration

Edit the existing `.vine/config.json` to change project options, preserving its other fields.
The main defaults for a new project are:

```json
{
  "ponytail_mode": "full",
  "auto_distill": true,
  "mem_inject": false,
  "mem_recent": 3
}
```

| Field | Default | Meaning |
| --- | --- | --- |
| `ponytail_mode` | `"full"` | How strongly the agent challenges unnecessary implementation complexity |
| `auto_distill` | `true` | Apply task lessons/rule proposals during `task done` |
| `mem_inject` | `false` | Opt into cached transcript snippets in context, without automatic indexing |
| `mem_recent` | `3` | Recent cached sessions considered for injection: integers `1..10`; `0` and invalid values disable per-session snippets |
| `platforms` | `[]` before adapter installation | Configured host names, maintained by `init` and `add` |
| `created_at` | Initialization time | Project creation metadata |

### Ponytail levels

| Level | Agent behavior |
| --- | --- |
| `full` | Follow the least-code ladder within the agreed scope |
| `lite` | Build what was asked; name a materially smaller option when available and let the user choose if it changes scope |
| `ultra` | Also question complexity whose need is unsupported, resolving the choice before implementing it |

These levels guide the agent; they are not a runtime restriction on edits. Existing accepted scope
and decisions remain authoritative. Simplification still preserves public success/error contracts,
trust-boundary validation, side effects and required failure recovery.

With `auto_distill: false`, task completion archives without applying lessons automatically. Use
`vine spec distill <task-id>` when you want to apply explicit proposals manually. Initialization
and upgrades preserve explicit existing configuration, conventions and transcript caches.

## Command reference

`vine --help` and `vine <command> --help` show the installed parser. Global options are
`-v`/`--version`, `--help` and `--session <id>`; place `--session` before the subcommand. The npm
launcher also accepts the same commands as `vn`.

Angle brackets below mark required values to replace; square brackets mark optional values.

### Project setup and maintenance

| Command | Purpose | Options / values |
| --- | --- | --- |
| `vine init` | Initialize or re-enter a project | `--claude`, `--codex`, `--pi`, `--antigravity`, `--all`, `-u`/`--user`, `--force` (overwrites edited managed templates), `-y`/`--yes` |
| `vine add <platform>` | Add an adapter to an existing project | `claude`, `codex`, `pi`, `antigravity`, `all` |
| `vine platforms` | Show configured adapters and their entry markers | `--json` |
| `vine update` | Refresh managed files after upgrading the CLI | `--dry-run`, `-f`/`--force`, `-s`/`--skip-all`, `-n`/`--create-new` |
| `vine uninstall` | Remove project integration assets | `--dry-run`, `--keep-state`, `-y`/`--yes` |

### Tasks

| Command | Purpose | Options |
| --- | --- | --- |
| `vine task new "<title>"` | Create a planning task and normally bind the conversation | `--slug <slug>`, `--desc "<description>"`, `--no-activate` |
| `vine task start <id>` | Bind this conversation and move the task to active | Exact ID or matching partial slug |
| `vine task list` | List current tasks | `-a`/`--all` includes archived tasks |
| `vine task status` | Show this conversation's bound task and spec excerpt | — |
| `vine task done [id]` | Complete, optionally distill and archive | Defaults to the bound task |
| `vine task archive <id>` | Archive an already-completed task | For older completed-but-unarchived records |

### Context, handoff and review

| Command | Purpose | Options |
| --- | --- | --- |
| `vine context` | Read formal project context and unfinished work | `--query "<keywords/path>"`, `--json` |
| `vine checkpoint --file <json>` | Save a cumulative handoff with conflict checking | UTF-8 file up to 256 KiB; payload up to 64,000 characters |
| `vine review` | Print the authoritative review protocol | Perform inspection through the agent's review skill |

### Living specifications

| Command | Purpose | Options |
| --- | --- | --- |
| `vine spec show [category]` | Read specification files | `all` (default), `conventions`, `architecture`, `glossary` |
| `vine spec term "<term>" "<definition>"` | Add or update vocabulary | `--context "<context>"` |
| `vine spec adr "<title>"` | Record a qualifying architectural decision | Required: `--context`, `--decision`, `--consequences`, each with text |
| `vine spec distill <id>` | Apply a task's lessons/rule proposals manually | Does not complete or archive the task |

For example, a glossary command supplies both the term and its definition:

```bash
vine spec term "Idempotent request" "Repeating the same request has the same intended effect."
```

An ADR supplies all three required sections. Record one only when the decision meets the criteria
under [project records](#project-records):

```bash
vine spec adr "Persist durable jobs" --context "Jobs must survive process restarts." --decision "Store pending jobs in the existing durable store." --consequences "Recovery becomes reliable; storage migrations become part of the maintenance contract."
```

### Optional transcript investigation

| Command | Purpose | Options |
| --- | --- | --- |
| `vine mem list` | List recent project sessions | `-n`/`--limit` (default 10), `--json` |
| `vine mem search "<query>"` | Search transcript text, case-insensitively | `-n`/`--limit` (default 20), `--source` (repeatable), `-a`/`--all`, `--json` |
| `vine mem show <session>` | Read a session by ID, prefix, list index or transcript path | `-n`/`--limit` (default 40 messages), `--width` (default 400), `--json` |
| `vine mem sources` | Show detected transcript roots and indexing scope | `--json` |
| `vine mem refresh` | Explicitly refresh the transcript index | `--full`, `--json` |

```bash
vine mem list
vine mem search "why retry was disabled" --source codex
vine mem show <session-id>
vine mem sources
vine mem refresh --full
```

Transcripts are investigative evidence, not formal project memory. Supported transcript sources
are Claude Code, Codex and Pi; Antigravity has no transcript adapter. Queries default to this
project; `mem search --all` explicitly searches across projects, and `--source` selects a host.

Ordinary startup, Python/Pi recovery and normal CLI commands never refresh transcript indexes.
Explicit history queries perform discovery and may update the local cache. Parsing is bounded;
`mem list` reports deferred indexing, and `mem refresh --full` processes the remaining history.
A search records unchanged foreign transcripts in `.vine/.mem/ignored.json` so they are not
re-read on every query, and a refresh drops a cached transcript that was rewritten for another
project. Compaction summaries stay searchable even when a transcript also carries canonical
messages. With `mem_inject: true`, context can include existing cached snippets without
refreshing them. Missing caches or inaccessible chat directories do not block formal context
recovery, but an internal indexing failure is reported instead of looking like an empty history.

## Upgrades and removal

Upgrade the installed package, then refresh each project's managed assets:

```bash
npm install -g vine-harness@latest
vine update --dry-run
vine update
```

For a Python source installation, update your checkout and reinstall it as appropriate, then run
`vine update` in the managed project. Updating the package alone does not refresh copied project
skills and hooks.

| Update mode | Managed template behavior |
| --- | --- |
| Default | Refresh unchanged managed files; leave edits intact and report conflicts |
| `-f` / `--force` | Explicitly overwrite edited managed templates |
| `-s` / `--skip-all` | Create missing managed templates and skip existing ones |
| `-n` / `--create-new` | Write a `.new` copy beside conflicts for manual merging |
| `--dry-run` | Preview managed asset changes; legacy local-state migration may run first |

The dry-run preview does not apply managed template replacements or removals. On an older layout,
the CLI may first move `developer` and `active_task` values out of `.vine/config.json` into local
identity/pointer files. This one-time preparation also applies to `uninstall --dry-run`.

Vine tracks managed template hashes and merges only its commands into shared hook settings,
preserving unrelated commands and group metadata. Edited retired files and unknown legacy files
remain in place. An edited existing `.new` copy is kept and reported; merge or move it before retrying.
Vine-installed `AGENTS.md` and unedited `CLAUDE.md` copies refresh safely on `vine update` (an edited
Vine-installed `AGENTS.md` is kept and reported as a conflict), while pre-existing user `AGENTS.md` /
`CLAUDE.md` files are never claimed or overwritten. `init --force` overwrites edited managed templates
(skills, hook scripts, the Pi extension, and Vine-owned `AGENTS.md`). Task records, specs, explicit
configuration and pre-existing user entry files are retained. Use `update -n` to merge template
customizations, or keep a copy before deliberately forcing their replacement.

To remove the project's integration while retaining its task/spec records:

```bash
vine uninstall --dry-run --keep-state
vine uninstall -y --keep-state
```

Omitting `--keep-state` removes `.vine/` and its records, unless edited managed files inside require
the directory to be retained. The command reports what it removes and keeps, and retains edited
managed templates. If `.vine/.template-hashes.json` exists but cannot be read, uninstall stops and
asks you to repair it: without that record Vine cannot tell its own files from yours. `vine update -f`
rewrites that record from the templates, which is the way back from a damaged one. Configuration
changes have the same rule — a damaged `.vine/config.json` must be repaired before `vine add`,
`vine update` or `init --force` writes to it, so recorded choices are never silently reset.
Project uninstallation is separate from removing the global CLI package with
`npm uninstall -g vine-harness`.

## Troubleshooting

| Symptom | What to check / do |
| --- | --- |
| Python runtime not found | Install Python 3.9+ and check PATH. The npm launcher uses `python` on Windows and `python3` elsewhere, or the executable selected by `PYTHON`. |
| `vine` command not found | Check the npm/pip executable directory on PATH, or use `npx vine-harness` / `python -m vine` through your chosen installation. |
| No Vine project found | Change into the intended project, or initialize its root. Discovery uses the nearest ancestor `.vine/`. |
| New window shows no bound task | Run `vine task list`, then `vine task start <id>` using the new conversation's own identity. |
| Checkpoint requires a session | Confirm the host's ID reaches the shell, or consistently use `vine --session <your-id>` in that terminal. |
| Checkpoint revision conflict | Reread context and merge the [applicable handoff](#checkpoints-and-verification) before retrying. |
| Saved verification is historical | Run checks against the final code with full context before and after; keep the original state on older results. |
| Skills or automatic context are missing | Check `vine platforms`, refresh with `vine update`, restart the host and inspect its hook/trust settings and entry-file imports. |
| Update reports edited files | Review the conflicts; use `-n` for a merge copy or `-f` when you intend to replace the managed content. |
| `vine review` only displays text | Use the agent's review skill, or Pi's `/vine review` / `/vine-review`, to execute the inspection. |
| History is missing or incomplete | Check `vine mem sources`; use `vine mem refresh --full` for explicit indexing. Formal records remain the recovery source. |
| Cached snippets disappear | Check `mem_inject: true` and an integer `mem_recent` in `1..10`; `0` and invalid values disable snippet injection. |
| Pi CLI commands cannot locate Vine | Verify the package installation and run `vine update` to refresh the copied adapter's package-location pointer. |

To select a Python executable explicitly:

```bash
# macOS / Linux
export PYTHON=/path/to/python3
```

```powershell
# Windows PowerShell
$env:PYTHON = "C:\Path\To\Python\python.exe"
```

The value is the executable path, not a shell command with additional arguments. For host-specific
issues, include your CLI version, selected adapters, operating system, relevant command output and
a minimal reproduction when opening an [issue](https://github.com/F12tcl/vine/issues).

## How the project is organized

Vine has a Python engine, a small npm launcher and installable host assets. The CLI and startup
adapters share the installed context reader; checkpoint validation and file/session safety use
shared helpers rather than separate implementations for each host.

| Source | Responsibility |
| --- | --- |
| [bin/vine.js](bin/vine.js) | npm `vine` / `vn` launcher and Python process forwarding |
| [vine/cli.py](vine/cli.py) | CLI parser, commands and user-facing output |
| [vine/core.py](vine/core.py) | Project discovery, tasks, specifications and lifecycle operations |
| [vine/hooks.py](vine/hooks.py) | Shared installation, refresh and removal entry points |
| [vine/platforms.py](vine/platforms.py) | Host definitions, native paths and hook-setting merges |
| [vine/managed.py](vine/managed.py) | Managed asset ownership, update conflicts and uninstall behavior |
| [vine/distill.py](vine/distill.py) | Explicit rule proposals, provenance and legacy lesson extraction |
| [vine/mem.py](vine/mem.py) | Optional transcript discovery, parsing, caching and search |
| [vine/assets/hooks/](vine/assets/hooks/) | Standalone context reader, record validation, atomic writes and session/lock helpers |
| [vine/assets/skills/](vine/assets/skills/) | Three skill protocols and shared workflow references |
| [vine/assets/pi-extension.js](vine/assets/pi-extension.js) | Pi context injection, session binding and command dispatch |
| [tests/](tests/) | Python regressions and Pi extension tests |
| [package.json](package.json) / [pyproject.toml](pyproject.toml) | Distribution metadata, entry points and bundled asset declarations |

Installable source templates live in `vine/assets/`. Root `AGENTS.md`, `CLAUDE.md`, `.agents/skills/`
and host configuration are generated local copies in this repository. Edit the source templates
and refresh managed copies, including each skill's relative `references/` files.

## Contributing

Bug reports, focused fixes and documentation improvements are welcome through
[issues](https://github.com/F12tcl/vine/issues) and [pull requests](https://github.com/F12tcl/vine/pulls).
Describe the concrete behavior, expected result and a reproducible case.

For development, use Python 3.9+ and a current Node.js LTS with the built-in test runner.
The npm test script invokes `python`; use an environment where that command selects the intended
interpreter.

```bash
git clone https://github.com/F12tcl/vine.git
cd vine
python -m pip install -e .
npm test
```

`npm test` runs both suites. They can also be run separately:

```bash
python -m unittest discover -s tests -p "test_*.py"
npm run test:pi
```

Run relevant checks for the change; runtime and integration changes should pass the full suite.
Documentation changes should verify links, CLI syntax and runnable examples. Pi tests use a stubbed
host and do not replace live acceptance for changes to the host contract. Skill changes should
verify both source and installed relative links, and package contents:

```bash
npm pack --dry-run
```

Keep changes within the requested scope, preserve trust-boundary validation and required failure
recovery, and include meaningful regressions for changed logic. Follow the project's full architecture and engineering
records when working in a Vine-enabled checkout.

## 中文说明

### Vine 是什么

Vine 是面向 **Claude Code、Codex、Pi 和 Antigravity** 的项目级代理工作框架。它把需求澄清、
任务生命周期、最小实现、代码审查、阶段交接和经验沉淀串成一个可恢复的工作流。

任务不再只存在于聊天记录中：目标、验收、已完成工作、验证结果、阻塞和下一步都保存在项目文件里。
换窗口、压缩上下文或切换代理宿主时，可以从这些记录继续。

**代理负责调查、判断和执行，CLI 负责组装上下文、校验和保存记录。** Python 引擎运行时使用标准库；
Vine 本身不调用模型。模型和工具能力来自你已经使用的编程代理。

适合持续开发、容易中断的任务、多窗口协作，以及希望积累项目规范的个人或团队。只使用一种代理也可以；
小改动可以保存在自由会话 checkpoint 中，不必为了保存进展创建任务。

### 0.6.0 更新

- **恢复更省、更懂缓存**：Pi 扩展复用项目指纹，上下文未变时不重复注入；`vine context --lightweight` 返回精简记录且不计算工作区指纹；交接可用 `vine checkpoint --file -`（标准输入）或带锁合并的增量参数（`--completed`/`--validation`/`--blocker`/`--next`），不再需要临时文件或整篇重写。
- **损坏状态会报错，而不是被覆盖**：无法读取的 `.vine/.template-hashes.json`、`config.json` 或已保存的 checkpoint 区块会让卸载、安装/更新、`vine add` 和增量追加停下，并原样保留你的文件；确实要重来时可用 `vine update -f` 按模板重建归属记录。
- **蒸馏规则可从中断中恢复**：来源回执移到 `.vine/spec/.rule-receipts.json`，先写回执再写规则文本，且只有在效果确实存在时才信任回执。两次写入之间崩溃时，下一次蒸馏会完成对账，而不是丢掉规则或报“旧文本已消失”。
- **共享仓库可用便携 hook**：`--portable` 生成走 PATH 的 python 和可在任意子目录定位 `.vine/hooks` 的 Codex 解析器；更新/卸载仍能识别并移除 Vine 自己的条目，也不会误删形似的用户命令。
- **转录搜索读得更少**：ASCII 预过滤、限定跨项目文件的探测次数、输出具体行命中、把被拒绝的外来转录写入负缓存、驱逐被重新归属到其他项目的缓存，并让压缩摘要即使与规范消息去重后仍可被搜到。
- **规则更短，审查更准**：`AGENTS.md` 与技能文档约缩短 26%，并明确写入简洁代码与精简测试规则；任务解析优先当前活动任务，生成的 slug 上限为 64 字符。

已有 npm 安装可运行 `npm install -g vine-harness@0.6.0`，再在各项目内依次运行 `vine update --dry-run` 和 `vine update`。原有用户自建的 `AGENTS.md` / `CLAUDE.md` 不会被覆盖；由 Vine 安装的 `AGENTS.md` 未修改时自动更新，修改过则报冲突保留。

### 0.5.1 更新

- **验证与磁盘上的文件一致**。`code_state()` 改为读取 Git 已追踪和未忽略工作文件的字节与权限，不再依赖 Git 索引元数据；`assume-unchanged`、`skip-worktree` 以及“内容未变但已暂存”都不会再让旧验证看起来仍然有效。无法读取的文件、符号链接和子模块返回 `unknown`。指纹格式已变化，旧版本保存的检查需要重新运行。
- **一把锁覆盖安装、配置与删除**。位于 `.vine/` 之外的根目录 `.vine.lock` 串行化平台配置、托管安装和最终状态删除，平台更新也在同一把锁内读写 `config.json`。并发的 `vine add` 不会再丢失已配置的平台，也不会留下指向已删除脚本的 hook；卸载不会再删掉其他命令正在使用的锁。
- **创建任务失败不留残留**。`vine task new` 在发布任务元数据之前先校验自由会话交接；失败时恢复日志并删除新建的任务目录，重试不会留下多余的规划任务。
- **上下文只读能展示的部分**。完整上下文在展示预算内读取未完任务的笔记，其余按元数据计数；自由会话恢复复用已读取的日志记录。200 个任务的样本读取 8 份笔记，而不是 200 份。
- **`vine mem --source` 只过滤本次搜索**。按来源过滤的搜索保留已配置平台缓存的摘要，启动片段不会因为一次查询而丢失。
- **`--json` 输出保持可解析**。迁移与版本漂移提示改走 stderr，`vine platforms --json` 等机器可读命令的标准输出保持干净。

已有 npm 安装可运行 `npm install -g vine-harness@0.5.1`，再在各项目内依次运行 `vine update --dry-run` 和 `vine update`。原有用户自建的 `AGENTS.md` / `CLAUDE.md` 不会被覆盖；由 Vine 安装的 `AGENTS.md` 未修改时自动更新，修改过则报冲突保留。

### 0.5.0 更新

- **更快的 Git 索引代码指纹与更干净的上下文恢复**：`code_state()` 改用 Git 索引元数据加工作区 diff，并按父目录缓存边界校验（大仓库显著提速），同时保持嵌套 `.vine/` 隔离与符号链接/子模块安全降级。轻量恢复保留精简规范中的蒸馏经验，关键词检索支持两字母技术词（`pi`、`ui`、`db`、`ci` 等），README 摘要自动剔除徽章噪点，相关性改用任务标题而非原始 `task.json` 键名。
- **更安全的托管升级、并发锁与规则解析**：由 Vine 安装并记录在清单中的 `AGENTS.md` 和未修改的 `CLAUDE.md` 现在可随 `vine update` 安全刷新（用户修改过的 `AGENTS.md` 报冲突并保留，原有用户入口文件永不覆盖或接管）。安装/更新改为单趟预检后执行，先做边界校验再获取 `.vine/.write.lock`，并为 `config.json` 与安装/卸载写入加上项目级 OS 锁。`vine-rules` 蒸馏改为顶层状态机解析，忽略外层代码块、引用块和缩进示例。
- **更严格的 `vine mem` 隔离加速与异步 Pi CLI**：带有明确外部 `cwd` 的转录不再因有损目录编码碰撞（如 `app/api` 与 `app-api`）发生跨项目泄漏；未变动的跨项目转录通过 `.vine/.mem/ignored.json` 负缓存跳过头读；Codex 搜索对规范消息与事件镜像去重。Pi 的 `/vine` CLI 子命令改为异步执行不阻塞事件循环，并统一拒绝符号链接 `.vine` 根目录。

已有 npm 安装可运行 `npm install -g vine-harness@0.5.0`，再在各项目内依次运行 `vine update --dry-run` 和 `vine update`。原有用户自建的 `AGENTS.md` / `CLAUDE.md` 不会被覆盖；由 Vine 安装的 `AGENTS.md` 未修改时自动更新，修改过则报冲突保留。

### 安装与首次使用

需要 **Python 3.9+**；npm 启动器还需要 **Node 16+**。代理宿主自身可能要求更新的运行环境。

```bash
npm install -g vine-harness
cd path/to/your-project
vine init --codex -u alice
vine context
```

把路径替换成目标项目根目录。只启用你需要的平台，或者使用 `--all`：

```bash
vine init --claude --codex --pi -u alice
# 或者启用全部平台：
vine init --all -u alice
```

未提供平台参数时，Vine 根据已有平台入口文件检测；没有检测到时安装四个平台。普通 `init` 会识别最近的
已有 `.vine/` 项目。初始化和 `init --force` 应在你希望管理的项目根目录执行。
`init --force` 会覆盖编辑过的托管技能、hook 脚本和 Pi 扩展。常规刷新先预览 `vine update --dry-run`，
用 `vine update -n` 合并模板定制；明确强制替换前保留修改副本，详见[升级与卸载](#upgrades-and-removal)。

npm 包自带 Python 代码和资源，不需要额外执行 pip 安装，但仍需本机安装 Python。`vine` 与 `vn` 都可以
调用 npm 启动器。也可使用 `npx vine-harness context`；源码安装使用 `python -m pip install -e .`，
随后调用 `vine` 或 `python -m vine`。Pi 包安装命令是 `pi install npm:vine-harness`，加载方式见
[平台支持](#supported-hosts)。

初始化后，在项目中打开或重启代理宿主，让它发现技能和适配器。已有 `AGENTS.md` / `CLAUDE.md` 不会被
覆盖；需要自行合并入口指导，Claude 可在检查内容后用 `@AGENTS.md` 导入。

### 从需求到完成

```bash
vine task new "增加安全重试" --desc "只对允许安全重复的请求重试。"
vine task list
vine task start <task-id>
vine context
```

将 `<task-id>` 替换为创建时打印的 ID。`task new` 创建 **planning** 任务，默认绑定当前会话；
`task start <id>` 才进入 **active**。已绑定的 active 任务直接继续，不重复启动。
完成时 `task.json` 状态写为 **done**，记录移入归档；`task list --all` 将归档记录显示为 `archived`。

1. **恢复与选任务。** 启动或压缩后复用本轮宿主注入的最新 Vine 上下文，否则执行 `vine context`。
   无任务绑定也能看到项目进展；选中任务后刷新上下文，读取完整 conventions、相关架构、spec 和 notes。
2. **明确范围与验收。** 不确定的目标、行为和取舍交给 grill；代码、调用方、测试和配置中的事实由代理先调查。
   已经清楚并授权的实现可以直接开始，已接受的决定不重复询问。
3. **完成最小实现。** 先找已有实现并按契约复用，再考虑标准库、已有依赖和最少必要代码。保留信任边界校验、
   防止数据丢失的错误处理、安全和可访问性。验证行为，不数分支：先跑相关测试，只有现有用例抓不到某个具体错误时才补测。
4. **简化并验证。** 实现后只检查本任务的差异，保持高内聚、低耦合和清晰可读。验证前后运行完整
   `vine context --json`，保存真实命令、结果和对应代码状态；修改后的代码不能沿用旧结果冒充当前验证。
5. **按风险审查并保存。** 命中审查条件时完成 review 并记录结果；其余改动自检并验证即可。
   阻断发现必须修复、重验并复查。准备交接 JSON 后用 `vine checkpoint --file .vine/handoff.json` 保存。
6. **满足验收后完成。** 如果指定的任务不是当前绑定任务，先保存当前待交接的进展，再执行 `vine task start <id>`。
   刷新 `vine context --json`，确认目标是该任务的笔记，并阅读其 spec 和 notes。满足验收后保存最终 checkpoint，
   执行 `vine task done`。默认提炼有效规则并归档到 `.vine/archive/<YYYY-MM>/`。未完成工作保留 active 和下一步。

阶段完成、关键验证或阻塞、切换任务、压缩、交接，以及有实质进展的回复结束前都要保存 checkpoint。
突然关闭只能恢复最近一次落盘的进展。`task done` 的成功输出并不证明测试和审查已经执行。

### 三个技能各自负责什么

| 技能 | 职责 |
| --- | --- |
| [grill](vine/assets/skills/grill/SKILL.md) | 用事实支持需求与设计决策；按独立问题分轮询问，记录已确定范围、术语和必要决策 |
| [vine](vine/assets/skills/vine/SKILL.md) | 实现与恢复工作；最小实现、差异自检、验证、交接和完成闭环 |
| [review](vine/assets/skills/review/SKILL.md) | 只读审查差异、分支、PR、组件或整个项目；追踪调用链，报告有具体案例的缺陷和最小修复 |

通过宿主的技能选择器或直接要求代理使用对应技能。Pi 的 `/vine` 默认显示状态；实现可以使用原生
`/skill:vine`。`/grill`、`/vine review` 和 `/vine-review` 会把相应技能交给代理执行，繁忙时排入原生后续消息。
终端里的 `vine review` 只打印审查协议。

### 高内聚、低耦合与简化自检

- **按契约复用：** 行为、校验、错误和状态语义一致时复用已有实现；契约不同的逻辑不强塞进带模式开关的通用封装。
- **高内聚：** 同一职责的逻辑放在一起；只有无关职责造成具体修改或测试问题时才拆分。
- **低耦合：** 通过既有模块接口和依赖方向协作，避免访问私有状态、循环依赖和不必要的转发包装。
- **适度防御：** 在信任边界校验，内部信任调用方、校验器或不变量已确立的契约，减少未发生变化的值上的重复检查。
  类型标注不能替代外部输入校验；防御分支应有具体可达的失败场景和明确处理方式，避免用默认值或吞异常掩盖契约错误。
  保留公开错误、约定默认值、可选输入和真实失败恢复；可变或共享状态可能变化时，在使用前重新校验。
- **清晰优先：** 减少重复、嵌套和含糊命名，保留有价值的抽象、意图注释、行为和失败恢复。

简化在实现完成后、最终验证前执行，范围限于本任务改动。需要更大范围的重构另行记录范围和验收，
不会为减少行数牺牲已要求的功能。review 使用同一套标准，但审查代理不修改实现。

### review 什么时候必须执行

明确要求 review，或者实际变更涉及以下任一项时，必须在宣告实现完成和 `vine task done` 前审查：
安全/信任边界、持久化写入、公开接口与配置/数据格式、并发、跨模块依赖与职责。

未触发这些条件时，自检并运行相关验证即可，不必解释为什么没做完整审查。
改变公开契约或代理政策的文档仍可能需要审查。高风险变更在可行时优先独立只读审查。
阻断结论保持任务未完成，修复后重新自检、运行相关验证并复查最终版本。CLI 提示政策，不会自动调用
审查模型，也不会验证代理是否遵循政策。详细标准见
[review 协议](vine/assets/skills/review/SKILL.md#when-review-is-required)。

### 正式记录保存在哪里

| 信息 | 唯一正式来源 |
| --- | --- |
| 项目目的与用法 | `README.md` |
| 架构、模块与边界 | `.vine/spec/architecture.md` |
| 工程规则、可复用经验与已知债务 | `.vine/spec/conventions.md` |
| 领域术语 | `.vine/spec/glossary.md` |
| 符合条件的架构决策 | `.vine/spec/adr/` |
| 任务状态 | 任务 `task.json` |
| 目标、范围、验收 | 任务 `spec.md` |
| 完成内容、验证、阻塞、下一步、reflection | 任务 `notes.md` |
| 跨任务导航与自由会话交接 | `.vine/workspace/journal.md` |

有 notes 时，journal 只保存结果句和链接。自由会话创建或选中任务后，详细交接迁入 notes。
如果任务已有 checkpoint，任务原有的阻塞项、下一步和验证结果保持不变，自由会话进展单独保留供核对。
旧格式的手写笔记也继续作为进度来源，直到为该任务显式保存新的 checkpoint。
手动运行 `vine context` 时，自由会话自己的 checkpoint 优先，其余位置展示项目最近的交接。
术语和 ADR 在有实际内容时才创建；ADR 必须同时满足难以逆转、缺乏上下文时令人意外、真实取舍三项条件。

正式记录位于项目中，但是否提交 Git 由仓库策略决定。需要跨机器恢复时，应明确提交或转移 specs、tasks
和归档 notes；开发者身份、会话指针、锁、安装位置指针和缓存保持本地。Vine 自身仓库忽略 `.vine/`
和生成的宿主副本，克隆源码不会自动带上这里的本地任务记录。

### 上下文、身份与交接

```bash
vine context
vine context --query "锁 checkpoint"
vine context --json
```

上下文只读取最近 `.vine/` 项目的正式记录，不绑定任务、不迁移交接、不刷新聊天索引、不调用模型。
摘要总预算为 18,000 字符，优先当前任务和规范，阻塞与下一步先于完成历史。省略提示和源文件路径帮助
定位完整内容；没有指定查询时，按当前任务标题、spec 和下一步选择相关规范。

自动启动只列核心约束和未完任务索引。自由会话仅恢复自己的交接；绑定任务优先展示目标、阻塞、下一步和最近完成项。
项目概览、其他交接和验证明细仍可用 `vine context` 查看。自动启动不计算指纹，旧验证均标为未验证。完整 JSON 提供 `code_state` 和
`checkpoint.target` / `checkpoint.base_revision`；验证前后及准备保存时使用完整读取。
完整验证从工作文件计算指纹，覆盖 Git 已追踪和未忽略的文件，排除 `.vine/` 与 `.vine.lock`。
使用旧指纹算法保存的检查需要重新验证。

各会话保持独立身份和任务绑定，新窗口用自己的身份选择已有任务。普通终端没有宿主身份时，
为该会话选定稳定 ID，并一致添加前缀：

```bash
vine --session retry-work task start <task-id>
vine --session retry-work context --json
vine --session retry-work checkpoint --file .vine/handoff.json
```

未识别身份的旧式 shell 共享兼容指针，checkpoint 要求明确身份。两个会话可以分别绑定任务；
对同一任务的保存则检查记录版本。

准备 checkpoint 时先读最新完整目标记录：任务内合并该任务的当前交接；共享 journal 中只合并 `session`
与当前会话相同的交接，没有就从空白开始。两种情况下，base revision 都对应整个目标文件。JSON 为 UTF-8，文件最大 256 KiB，序列化内容最多
64,000 字符；至少记录完成内容或具体阻塞。`validation: []` 表示没有运行检查。`next` 必填：仅当自由会话
已完成工作且没有阻塞时可写 `[]`。已绑定任务或仍有阻塞时，必须写明下一步。保存 checkpoint 不会完成或归档任务。
示例和字段说明见[交接与验证](#checkpoints-and-verification)。

并发冲突时重新读取并合并两边进展，再重试；不能只替换版本号强行覆盖。突然中断时 notes 是已保存进展的
正式来源，journal 负责导航。

### 经验怎样变成规则

reflection 随 notes 或自由会话 journal 保存，记录纠正、已验证修复或确定决策的候选经验，以及规则使用反馈。
候选状态是 `candidate`、`validated`、`rejected`；validated 必须有证据。反馈包含实际使用的完整原规则文本、
`helpful` / `ineffective` / `outdated` 和证据。

候选与反馈都是经验材料。代理判断真实性、适用范围、例外和语义重复，再在 notes 的 `vine-rules` JSON 数组中
提出 `add`、`revise`、`remove`。add/revise 可选关联候选；首次应用关联提案时，候选必须已经在正式 checkpoint
中保存为 validated。无候选的直接提案仍然有效，复制的示例 JSON 不算正式候选。

CLI 校验结构、候选引用和完整旧文本的唯一精确匹配，通过后记录来源回执并应用规则。已应用操作重试时跳过；
候选后来被拒绝不会撤销已生效规则，撤销仍需显式 revise/remove。完整说明见
[经验与规则维护](#from-experience-to-project-rules)。

默认 `vine task done` 提炼后归档；关闭 `auto_distill` 时只归档，不校验或应用规则提案。需要时可用 `vine spec distill <id>` 手动提炼。
不手工改完 conventions 又提交相同提案，避免重复沉淀。

### 平台、配置与常用命令

| 平台 | 恢复方式与边界 |
| --- | --- |
| Claude Code | `.claude/skills/` 和启动钩子；原生 session ID 桥接到 shell |
| Codex | `.agents/skills/` 和启动钩子；shell 使用 `CODEX_THREAD_ID`，钩子需满足宿主信任设置 |
| Pi | `.agents/skills/` 和扩展；代理运行前异步读上下文，绑定 session manager ID |
| Antigravity | 共享技能和入口规则；代理主动读取，无自动注入和 transcript 适配器 |

`vine platforms` 检查安装入口，不证明真实宿主已执行钩子。Windows 使用原生 PowerShell；
WSL 需要独立配置 Python、Vine 和稳定会话桥接。Pi 的包扩展与项目副本同时存在时，应只启用一种加载路径。

修改已有 `.vine/config.json`，保留其余字段。常用默认值：

| 配置 | 默认值 | 用途 |
| --- | --- | --- |
| `ponytail_mode` | `full` | full 按最小实现阶梯工作；lite 提出更小选项；ultra 也质疑缺乏需求依据的复杂度 |
| `auto_distill` | `true` | 完成时应用经验与规则提案 |
| `mem_inject` | `false` | 是否注入已有聊天缓存摘要，不自动刷新索引 |
| `mem_recent` | `3` | 近期缓存会话数量，有效整数 `1..10`；`0` 及其他无效值关闭逐会话摘要注入 |

lite/ultra 涉及范围调整时先解决选择，不静默删减已经接受的需求。初始化和升级保留显式配置与已有自定规范。

| 目的 | 命令 |
| --- | --- |
| 初始化 / 增加宿主 | `vine init --codex`、`vine add pi`；`init --force` 会覆盖编辑过的托管模板 |
| 检查宿主 | `vine platforms` |
| 创建 / 进入任务 | `vine task new "标题"`、`vine task start <id>` |
| 查看任务 / 状态 | `vine task list`、`vine task status` |
| 完成 / 查看归档 | `vine task done [id]`、`vine task list --all` |
| 归档旧的已完成任务 | `vine task archive <id>` |
| 恢复 / 查询规则 | `vine context`、`vine context --query "关键词或路径"` |
| 保存交接 | `vine checkpoint --file <json>` |
| 查看规范 / 维护术语 | `vine spec show`、`vine spec term "术语" "定义"` |
| 架构决策 / 手动提炼 | `vine spec adr`、`vine spec distill <id>` |
| 打印审查协议 | `vine review` |
| 历史追溯 | `vine mem list/search/show/sources/refresh` |
| 更新 / 卸载项目集成 | `vine update`、`vine uninstall` |

完整参数、必填文本和可执行示例见[命令参考](#command-reference)；`vine spec adr` 必须提供
`--context`、`--decision`、`--consequences`。`--session` 放在主命令与子命令之间。

`vine mem` 是可选历史调查工具，支持 Claude Code、Codex 和 Pi。普通启动和命令不刷新聊天索引；
显式查询会发现并可能更新缓存，`vine mem refresh --full` 可处理剩余历史。缓存缺失不影响正式上下文恢复。

### 升级、排查与参与开发

```bash
npm install -g vine-harness@latest
vine update --dry-run
vine update
```

默认更新未修改的托管模板（含由 Vine 安装的 `AGENTS.md` 与未编辑的 `CLAUDE.md`），已编辑内容报告冲突并保留，
原有用户自建入口文件不会被接管或覆盖；`-n` 生成 `.new` 供手动合并，`-f` 明确覆盖，
`-s` 跳过已有托管模板。更新只合并 Vine 自己的钩子命令，保留其他钩子与设置。

`--dry-run` 预览托管模板替换和移除；旧布局项目可能先将 config 中的 `developer` / `active_task`
迁入本地身份和指针文件，`uninstall --dry-run` 也会执行这项一次性准备。
`init --force` 会覆盖已编辑的托管模板（技能、hook、Pi 扩展及 Vine 托管的 `AGENTS.md`），但保留任务、spec、显式配置及用户自建入口文件。
需要保留模板定制时使用 `update -n` 合并，强制替换前保存修改副本。

保留任务规范和历史再移除项目适配器：

```bash
vine uninstall --dry-run --keep-state
vine uninstall -y --keep-state
```

不带 `--keep-state` 会删除 `.vine/` 记录，除非其中有编辑过的托管文件需要保留，CLI 会报告结果。
卸载项目集成与 `npm uninstall -g vine-harness` 移除全局命令是两步独立操作。

找不到 Python 时检查 PATH 或设置 `PYTHON` 为解释器可执行文件路径。新窗口没有任务先查列表再选择；
没有自动上下文时检查入口指导、宿主信任与钩子配置；版本冲突合并最新记录后重试；旧验证应按最终代码重跑。
具体问题见[排障表](#troubleshooting)。

源码职责见[项目结构](#how-the-project-is-organized)。安装模板应修改 `vine/assets/`，包含技能的相对引用资源，
再刷新生成副本。开发使用 Python 3.9+ 和支持内置测试运行器的当前 Node LTS：

```bash
python -m pip install -e .
npm test
npm pack --dry-run
```

`npm test` 运行 Python 和 Pi 扩展测试；文档改动校验链接、命令和示例。Pi 测试使用模拟宿主，
涉及真实宿主契约的改动仍需实际验收。欢迎提交可复现问题、聚焦修复和文档改进。

## License and acknowledgements

Vine is released under the [MIT License](LICENSE).

Its workflow draws on:

- [Trellis](https://github.com/mindfold-ai/Trellis) for lifecycle and project recovery ideas.
- [grill-with-docs](https://github.com/mattpocock/skills/tree/main/skills/engineering/grill-with-docs)
  for evidence-based decision rounds and living records.
- [Ponytail](https://github.com/DietrichGebert/ponytail) for pragmatic minimal implementation.
- [pi-simplify](https://pi.dev/packages/pi-simplify) for focused simplification, combined with
  Vine's compatible reuse, high-cohesion and low-coupling checks.
