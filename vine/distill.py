"""Experience and Spec distillation module for Vine.

Extracts shortcuts, architectural trade-offs, and lessons from completed tasks
and crystallizes them into the project spec.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from vine.assets.hooks.records import (
    handoff,
    markdown_lines,
    read_record,
    validate_reflection,
)
from vine.assets.hooks.runtime import (
    local_path,
    project_lock,
    revision,
    write_text_atomic,
)
from vine.core import VineProject

SHORTCUT_LINE = re.compile(r"(?:[-*+]\s+|(?://|#)\s*)?shortcut:\s*(.*)$", re.IGNORECASE)
LEGACY_RECEIPT_LINE = re.compile(r"(?m)^(<!-- vine:rule:.*?-->)$")
RECEIPTS_FILE = ".rule-receipts.json"


def _load_receipts(receipts_path: Path, conventions_text: str) -> set[str]:
    """Read provenance receipts from sidecar JSON plus any legacy inline HTML comments."""
    receipts: set[str] = set(LEGACY_RECEIPT_LINE.findall(conventions_text))
    raw = read_record(receipts_path)
    if raw:
        try:
            data = json.loads(raw)
        except ValueError as exc:
            raise RuntimeError(f"Corrupt rule receipts file {receipts_path}; repair before distilling.") from exc
        items = data.get("receipts") if isinstance(data, dict) else None
        if not isinstance(items, list) or any(not isinstance(item, str) for item in items):
            raise RuntimeError(f"Invalid rule receipts schema in {receipts_path}; repair before distilling.")
        receipts.update(items)
    return receipts


def _save_receipts(receipts_path: Path, receipts: set[str]) -> None:
    payload = {"__version": 1, "receipts": sorted(receipts)}
    write_text_atomic(receipts_path, json.dumps(payload, indent=2, ensure_ascii=False) + "\n")


def _write_conventions_and_receipts(
    conv_file: Path,
    updated: str,
    receipts_file: Path,
    receipts: set[str],
    write_receipts: bool,
) -> None:
    """Record provenance before the text it describes.

    Receipts first means an interrupted run leaves at most receipts whose effect is
    missing. `_apply_rules` verifies the effect before honouring a receipt, so the
    next run re-applies the operation instead of failing on a vanished old text.
    """
    if write_receipts:
        _save_receipts(receipts_file, receipts)
    write_text_atomic(conv_file, updated)


def _has_rule_line(text: str, line: str) -> bool:
    return bool(line) and re.search(r"(?m)^" + re.escape(line) + r"$", text) is not None


def _retired(receipts: set[str], line: str) -> bool:
    """True when an explicit removal already retired this rule text."""
    return bool(line) and f"<!-- vine:rule:{revision(_item_key(line))} op=legacy-retired -->" in receipts


def _rule_applied(text: str, action: str, old: str, new: str) -> bool:
    """Whether conventions already show the outcome this operation describes."""
    if action == "add":
        return _has_rule_line(text, new)
    if action == "revise":
        return _has_rule_line(text, new) and not _has_rule_line(text, old)
    return not _has_rule_line(text, old)


def _rule_blocks(notes: str) -> list[str]:
    """Extract top-level ```vine-rules blocks, ignoring outer fences, quotes and indented examples."""
    blocks: list[str] = []
    outer_fence = ""
    rule_fence = ""
    current: list[str] = []
    for line in notes.splitlines():
        marker = re.match(r" {0,3}(`{3,}|~{3,})(.*)$", line)
        if rule_fence:
            if (marker and marker.group(1)[0] == rule_fence[0]
                    and len(marker.group(1)) >= len(rule_fence) and not marker.group(2).strip()):
                blocks.append("\n".join(current))
                rule_fence = ""
                current = []
            else:
                current.append(line)
        elif outer_fence:
            if (marker and marker.group(1)[0] == outer_fence[0]
                    and len(marker.group(1)) >= len(outer_fence) and not marker.group(2).strip()):
                outer_fence = ""
        elif marker:
            info = marker.group(2).strip()
            if re.match(r"vine-rules\b", info):
                if info != "vine-rules" or marker.group(1) != "```":
                    raise ValueError("Malformed vine-rules block; use a fenced JSON array.")
                rule_fence = marker.group(1)
                current = []
            else:
                outer_fence = marker.group(1)
    if rule_fence:
        raise ValueError("Malformed vine-rules block; use a fenced JSON array.")
    return blocks


def _apply_rules(existing: str, notes: str, task_id: str, receipts: set[str]) -> tuple[str, int, set[str]]:
    """Apply explicit exact-text operations in memory; a conflict writes nothing."""
    blocks = _rule_blocks(notes)
    count = 0
    added_receipts: set[str] = set()
    for block in blocks:
        operations = json.loads(block)
        if not isinstance(operations, list):
            raise ValueError("vine-rules must contain a JSON array.")
        for operation in operations:
            if not isinstance(operation, dict):
                raise ValueError("Rule operations must be objects.")
            action = operation.get("op")
            required = {"op", "reason", "new"} if action == "add" else {"op", "reason", "old"}
            if action == "revise":
                required.add("new")
            optional = {"candidate"} if action in ("add", "revise") else set()
            if action not in ("add", "revise", "remove") or not required <= operation.keys() or set(operation) - required - optional:
                raise ValueError("Rule operation requires op, reason, new for add/revise, and exact old for revise/remove; add/revise may reference a candidate.")
            if any(not isinstance(value, str) or not value.strip() for value in operation.values()):
                raise ValueError("Rule fields must be non-empty strings; reason must cite evidence.")
            if any("<!-- vine:rule:" in operation.get(key, "") for key in ("old", "new")):
                raise ValueError("Rule operations cannot modify provenance receipts.")
            key = revision(task_id + json.dumps(operation, sort_keys=True, ensure_ascii=False))
            receipt = f"<!-- vine:rule:{key} task={task_id} op={action} -->"
            old = operation.get("old", "").strip("\n")
            new = operation.get("new", "").strip("\n")
            recorded_before = receipt in receipts or receipt in added_receipts
            # An effect can be missing because the change was interrupted, or because a
            # later explicit removal retired it. Only the first case is re-applied.
            if recorded_before and (
                _rule_applied(existing, action, old, new) or _retired(receipts | added_receipts, new or old)
            ):
                continue
            if "candidate" in operation:
                reflection = validate_reflection(handoff(notes).get("reflection", {}))
                candidate = next((item for item in reflection.get("candidates", [])
                                  if item["id"] == operation["candidate"]), None)
                if not candidate or candidate["status"] != "validated":
                    raise ValueError(f"Rule candidate '{operation['candidate']}' must exist and be validated with evidence.")
            if action == "add":
                if not _has_rule_line(existing, new):
                    existing = existing.rstrip() + "\n\n" + new + "\n"
            else:
                pattern = re.compile(r"(?m)^" + re.escape(old) + r"$")
                matches = list(pattern.finditer(existing))
                # Zero matches is only "already applied" for a revision whose new text
                # is present; otherwise it is a conflict, including a mistyped removal.
                if len(matches) > 1 or not (matches or (action == "revise" and _has_rule_line(existing, new))):
                    raise RuntimeError(f"Rule conflict ({action}): expected exactly one old-text match, found {len(matches)}. Re-read conventions, merge and retry; task stays unfinished.")
                if matches:
                    match = matches[0]
                    existing = existing[: match.start()] + new + existing[match.end() :]                # Pre-upgrade tasks have no add receipt. Retire their old items too;
                # an explicit add can still restore a rule under a new decision.
                for retired in sorted(_already_recorded(old)):
                    added_receipts.add(f"<!-- vine:rule:{revision(retired)} op=legacy-retired -->")
            added_receipts.add(receipt)
            count += 1
    return existing, count, added_receipts


def extract_shortcuts_from_text(text: str) -> list[str]:
    """Read explicit `shortcut:` lines, list entries and standalone code comments."""
    results = []
    for line in text.splitlines():
        line = line.strip()
        m = SHORTCUT_LINE.match(line)
        if m:
            val = m.group(1).strip()
            # Ignore empty, placeholders or table/header markers
            if val and val.lower() not in ("none.", "none", "<the limit>, <when to upgrade>"):
                results.append(val)
    return results


def _extract_learnings(lines: list[tuple[int, str]]) -> list[str]:
    """Join soft-wrapped legacy bullets without crossing skipped Markdown blocks."""
    paragraphs: list[list[str]] = []
    in_learnings = False
    next_line = 0
    for number, line in lines:
        heading = re.match(r"(#{1,6})\s+(.*?)(?:\s+#+)?$", line)
        if heading:
            if len(heading.group(1)) <= 2:
                in_learnings = heading.group(1) == "##" and heading.group(2) == "Post-Task Learnings"
            continue
        if not in_learnings or line in ("", "-", "*", "+"):
            continue
        if (re.match(r"\d+[.)](?:\s|$)|<!--", line)
                or re.fullmatch(r"(?:-\s*){3,}|(?:\*\s*){3,}|(?:_\s*){3,}", line)):
            continue
        shortcut = SHORTCUT_LINE.match(line)
        bullet = re.match(r"[-*+]\s+(.+)", line)
        if bullet:
            paragraphs.append([bullet.group(1)])
        elif number == next_line and not shortcut:
            paragraphs[-1].append(line)
        else:
            continue
        next_line = 0 if shortcut else number + 1

    items = (" ".join(parts) for parts in paragraphs)
    return [item for item in items if not item.startswith("(To be distilled")
            and item.lower().rstrip(".") not in ("none", "n/a", "not applicable")]


def _item_key(text: str) -> str:
    """Comparison key for a distilled item, ignoring bullets and the `shortcut:` prefix."""
    cleaned = " ".join(text.split()).lower().lstrip("-* ").strip()
    if cleaned.startswith("shortcut:"):
        cleaned = cleaned[len("shortcut:") :].strip()
    return cleaned


def _already_recorded(conventions_text: str) -> set[str]:
    """Keys of the items conventions.md already lists, so appending stays idempotent."""
    return {
        key
        for key in (
            _item_key(line)
            for line in conventions_text.splitlines()
            if line.strip().startswith("-")
        )
        if key
    }


def distill_task_experience(
    project: VineProject,
    task_id: str,
    append_to_conventions: bool = True,
) -> dict[str, Any]:
    with project_lock(project.vine_dir):
        return _distill_task_experience(project, task_id, append_to_conventions)


def _distill_task_experience(project: VineProject, task_id: str, append_to_conventions: bool) -> dict[str, Any]:
    """Extract learnings and shortcuts from a task and update project spec."""
    task = project.get_task(task_id)
    if not task:
        return {"error": f"Task '{task_id}' not found"}
    task_id = task["id"]

    task_dir = Path(task["_dir"])
    notes_file = local_path(project.root_dir, task_dir / "notes.md")
    spec_file = local_path(project.root_dir, task_dir / "spec.md")

    notes_text = notes_file.read_text(encoding="utf-8") if notes_file.exists() else ""
    spec_text = spec_file.read_text(encoding="utf-8") if spec_file.exists() else ""

    # Filter each document separately: an unclosed example cannot consume the other.
    # Keep raw notes for structured-rule validation below.
    notes_lines = list(markdown_lines(notes_text))
    spec_lines = list(markdown_lines(spec_text))
    # Task-level `shortcut:` markers may be written in either file.
    shortcuts = extract_shortcuts_from_text("\n".join(line for _, line in notes_lines + spec_lines))
    learnings = _extract_learnings(notes_lines)

    if not append_to_conventions:
        return {
            "task_id": task_id,
            "title": task.get("title", ""),
            "shortcuts": [],
            "learnings": [],
            "skipped_duplicates": 0,
        }

    conv_file = local_path(project.root_dir, project.spec_dir / "conventions.md")
    receipts_file = local_path(project.root_dir, project.spec_dir / RECEIPTS_FILE)
    original = read_record(conv_file)
    known_receipts = _load_receipts(receipts_file, original)
    existing, operations, new_receipts = _apply_rules(original, notes_text, task_id, known_receipts)
    all_receipts = known_receipts | new_receipts
    recorded = _already_recorded(existing)
    new_shortcuts: list[str] = []
    new_learnings: list[str] = []
    for kind, items, output in (("shortcut", shortcuts, new_shortcuts), ("learning", learnings, new_learnings)):
        for item in items:
            key = _item_key(item)
            receipt = f"<!-- vine:rule:{revision(task_id + kind + key)} task={task_id} op=legacy-add -->"
            retired = f"<!-- vine:rule:{revision(key)} op=legacy-retired -->" in all_receipts
            # A receipt only counts once its line is in conventions: a crash between the two
            # writes must not drop the item from every later run.
            applied = retired or (receipt in all_receipts and key in recorded)
            if key not in recorded and not applied:
                output.append(item)
                recorded.add(key)
            if not applied:
                new_receipts.add(receipt)
                all_receipts.add(receipt)

    summary: dict[str, Any] = {
        "task_id": task_id,
        "title": task.get("title", ""),
        "rule_operations": operations,
        "shortcuts": new_shortcuts,
        "learnings": new_learnings,
        "skipped_duplicates": (len(shortcuts) - len(new_shortcuts))
        + (len(learnings) - len(new_learnings)),
    }

    # Nothing new to say: never append the same lesson twice. Re-running `task done`
    # or `vine spec distill` must not turn one shortcut into three copies.
    if not new_shortcuts and not new_learnings:
        if existing != original:
            _write_conventions_and_receipts(
                conv_file, existing, receipts_file, all_receipts, bool(new_receipts)
            )
            summary["updated_spec"] = True
        elif new_receipts:
            _save_receipts(receipts_file, all_receipts)
        return summary

    if not existing:
        existing = "# Engineering Conventions & Patterns\n\n"

    section_header = "## Distilled Learnings & Technical Debt\n"
    if section_header not in existing:
        existing += f"\n{section_header}\n"

    addition_lines = [f"\n### From Task: `{task_id}` ({task.get('title')})\n"]
    if new_learnings:
        addition_lines.append("**Key Learnings**:\n")
        for item in new_learnings:
            addition_lines.append(f"- {item}\n")
    if new_shortcuts:
        addition_lines.append("**Known Shortcuts / Debt**:\n")
        for item in new_shortcuts:
            addition_lines.append(f"- shortcut: {item}\n")

    existing += "".join(addition_lines)
    _write_conventions_and_receipts(
        conv_file, existing, receipts_file, all_receipts, bool(new_receipts)
    )
    summary["updated_spec"] = True

    return summary
