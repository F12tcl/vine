---
name: grill
description: "Resolve material uncertainty in requirements or design through evidence-based decision rounds, and record agreed scope, terms and decisions."
---

# Grill: settle the decisions that matter

Use this for uncertain product intent, scope or design choices. Do not turn a clear implementation request into an interview; reuse earlier answers and authorization.

## Separate facts from decisions

Recover context first (reuse fresh host context or run `vine context`; see [context recovery](../vine/references/context.md) if needed). Read full conventions, relevant specs and task records; inspect code, callers, tests and config before asking. Finding facts is your job—ask only about goals, behavior, boundaries and trade-offs the repository cannot answer. Surface contradictions between docs and code.

Maintain a working decision tree: settled choices, open decisions, and dependencies. Only ask a question once its prerequisites are settled.

## Ask a frontier, then wait

Ask ready, independent decisions—usually 2–3 per round (one real question beats filler). Hold dependent questions for later rounds and continue independent investigation while waiting.

When the host provides a structured question tool (e.g. `ask_user_question`), prefer it for presenting concrete options and recommendations; otherwise present concise numbered items. For each question provide: short title, evidence found, concrete alternatives, and your recommended choice with its trade-off, phrased so "yes" accepts the recommendation.

> Q1 — Retry behavior: The endpoint has no idempotency key. I recommend leaving automatic retries disabled to avoid duplicate writes; the alternative adds idempotency to this task's scope. Keep automatic retries disabled?

Update the decision tree after answers. Partial answers leave the rest open. Never silently decide for the user, treat silence as consent, or reopen settled decisions. Replace any question answerable from code with investigation.

## Actively sharpen the domain model

- Challenge terms that conflict with `.vine/spec/glossary.md` or other requirements.
- Replace overloaded terms with distinct domain concepts (e.g. Customer vs User).
- Probe proposed relationships with boundary cases (partial cancellation, concurrent owners).
- Resolve contradictions between claimed behavior and existing code before recording them.

## Record once, where it belongs

Read existing files before editing; create files only with real content. Follow the record-ownership table in `AGENTS.md`:
- **Domain terms** → `vine spec term "<term>" "<definition>"` (`.vine/spec/glossary.md`; vocabulary only—no code, TODOs or design rationale).
- **Qualifying ADRs** → `vine spec adr "<title>" ...` (`.vine/spec/adr/`) **only when all three hold**: hard to reverse, surprising without context, and a real trade-off. Otherwise keep in task `spec.md` and link without duplicating.
- **Task goal, scope, observable acceptance & open questions** → `.vine/tasks/<id>/spec.md` (create a task only when scope warrants cross-session tracking; otherwise keep the session free).

## Stop at shared understanding

Stop when material decisions are settled and no hidden assumption remains. Summarize agreed scope, observable acceptance criteria and explicit limits. Proceed directly with [vine](../vine/SKILL.md) if implementation is already authorized; end with the agreed spec for planning-only requests (no extra approval ceremony for already-accepted decisions).

Save settled decisions and remaining next steps via `vine checkpoint` (see [checkpoints](../vine/references/checkpoint.md)), referencing formal docs rather than duplicating them in the journal.
