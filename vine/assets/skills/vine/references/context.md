# Recover project and task context

Reference for session recovery, convention queries, candidate experience and multi-host session identity.

1. Reuse fresh host-injected Vine context for this run; otherwise run `vine context` (add `--lightweight` to skip `code_state` hashing when only reading navigation). Stay within the nearest `.vine/` root—never read another project's records. Context is strictly read-only: it never binds tasks or indexes chats.
2. Match the request to the bound task or unfinished tasks and read its full `spec.md` and `notes.md`. Continue an already-bound active task without restarting it; run `vine task start <id>` only to bind or move `planning` → `active`, then refresh context. Keep single-session work free; create a task (`vine task new "<title>"`) only when cross-session handoff or separately tracked acceptance is needed.
3. Read `.vine/spec/conventions.md` in full plus relevant `architecture.md` / `README.md`. Excerpts are navigation, not replacements.
4. Historical checks are unverified reports. Use `vine mem search/show` only for specific historical investigations; transcripts never replace formal records.

## Retrieve relevant conventions

`vine context --query "<keywords/path>"` prioritizes conventions matching a topic, path or keyword while keeping core rules, omission counts and source paths. Without `--query`, relevance derives from the bound task's title, spec and next steps.

## Recover candidate experience

Reflection candidates and rule-use feedback recovered from notes or journal are **evidence, not formal rules**. `candidate` entries need validation, `rejected` entries are retired, and even `validated` entries only become project rules after explicit `vine-rules` distillation writes them to `.vine/spec/conventions.md`. Keep following current conventions when candidates differ.

## Session identity and host differences

| Host | Skills & identity |
| --- | --- |
| Claude Code | `.claude/skills/`; hooks bridge the native session ID into shell commands. |
| Codex | `.agents/skills/`; hooks inject context, shell commands inherit `CODEX_THREAD_ID`. |
| Pi | `.agents/skills/`; extension binds the session manager ID for commands and shell tools. |
| Antigravity | `.agents/skills/` and `AGENTS.md`; actively run `vine context` (no auto-injection). |

In an unidentified shell, choose one stable conversation ID once and prefix lifecycle/checkpoint commands with `vine --session <id>`. Never copy another conversation's ID or hand-edit pointer files. On Windows use native PowerShell unless WSL has its own configured Vine install and stable session ID.
