"""The read-only context assembler, shared by CLI, copied hooks and Pi."""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import subprocess
import sys
from collections import Counter
from pathlib import Path

sys.dont_write_bytecode = True

if __package__:
    from .records import (
        checkpoint_target,
        handoff,
        journal_spans,
        markdown_lines,
        read_record,
        validate_reflection,
    )
    from .runtime import (
        WRITE_LOCK,
        active_task_id,
        find_root,
        local_path,
        read_json,
        read_text,
        revision,
        session_id,
    )
else:
    from records import (
        checkpoint_target,
        handoff,
        journal_spans,
        markdown_lines,
        read_record,
        validate_reflection,
    )
    from runtime import (
        WRITE_LOCK,
        active_task_id,
        find_root,
        local_path,
        read_json,
        read_text,
        revision,
        session_id,
    )

CONTEXT_BUDGET = 18000  # Characters, including paths and omission notices.
BRIEF_CONVENTIONS_LIMIT = 2800
_STOP_TERMS = {
    "the", "and", "for", "with", "from", "this", "that", "task", "spec", "notes",
    "when", "should", "must", "in", "on", "to", "of", "is", "be", "as", "at",
    "by", "or", "an", "it", "if", "no", "so", "up", "do", "we", "my",
}


def _parent_boundary(parent: Path, resolved_root: Path, cache: dict[Path, str]) -> str:
    """Validate and memoize the entire ancestor chain up to resolved_root."""
    state = cache.get(parent)
    if state is not None:
        return state
    chain: list[Path] = []
    curr = parent
    while curr not in cache:
        if not curr.is_relative_to(resolved_root) or curr.resolve() != curr:
            state = "unsafe"
            break
        if (curr / ".vine").exists():
            state = "nested" if curr != resolved_root else "ok"
            break
        chain.append(curr)
        if curr == resolved_root or curr.parent == curr:
            state = "ok" if curr == resolved_root else "unsafe"
            break
        curr = curr.parent
    else:
        state = cache[curr]
    for node in chain:
        cache[node] = state
    cache[parent] = state
    return state


def code_state(root: Path) -> str:
    """Content fingerprint of Git-tracked and nonignored files inside this project.

    Git enumerates paths. The working tree supplies the bytes and permissions
    even when Git's index flags or stat cache hide changes from git diff.
    """
    env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}
    try:
        staged_out = subprocess.run(
            ["git", "ls-files", "-z", "--stage", "--", "."],
            cwd=root, env=env, capture_output=True, timeout=5, check=True,
        ).stdout
        others_out = subprocess.run(
            ["git", "ls-files", "-z", "--others", "--exclude-standard", "--", "."],
            cwd=root, env=env, capture_output=True, timeout=5, check=True,
        ).stdout
        resolved_root = root.resolve()
        paths = set(others_out.split(b"\0")) - {b""}
        submodules: set[bytes] = set()
        symlinks: set[bytes] = set()
        for line in staged_out.split(b"\0"):
            if not line:
                continue
            meta, sep, name = line.partition(b"\t")
            if not sep or not name:
                return "unknown"
            paths.add(name)
            if meta.startswith(b"160000 "):
                submodules.add(name)
            elif meta.startswith(b"120000 "):
                symlinks.add(name)
        parent_state: dict[Path, str] = {resolved_root: "ok"}
        digest = hashlib.sha256()
        for name in sorted(paths):
            relative = Path(os.fsdecode(name))
            if relative.parts[0] in (".vine", WRITE_LOCK):
                continue
            path = resolved_root / relative
            state = _parent_boundary(path.parent, resolved_root, parent_state)
            if state == "nested":
                continue
            if state == "unsafe" or name in submodules:
                return "unknown"
            try:
                metadata = path.lstat()
            except (FileNotFoundError, NotADirectoryError):
                # An absent path contributes nothing, including after staging its deletion.
                continue
            if stat.S_ISLNK(metadata.st_mode):
                if name not in symlinks:
                    return "unknown"
                raw_target = os.readlink(path)
                target_path = (path.parent / raw_target).resolve()
                if (
                    not target_path.is_relative_to(resolved_root)
                    or _parent_boundary(target_path.parent, resolved_root, parent_state) != "ok"
                    or (target_path != resolved_root and (target_path / ".vine").exists())
                ):
                    return "unknown"
                # Hash the in-repo symlink target string itself without dereferencing its bytes.
                target_bytes = os.fsencode(raw_target)
                digest.update(b"symlink\0" + name + b"\0" + target_bytes + b"\0")
                continue
            if not stat.S_ISREG(metadata.st_mode):
                return "unknown"
            contents = hashlib.sha256()
            with path.open("rb") as handle:
                for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                    contents.update(chunk)
            digest.update(name + b"\0" + str(metadata.st_mode).encode() + b"\0" + contents.digest())
        return "sha256:" + digest.hexdigest()
    except (OSError, RuntimeError, subprocess.SubprocessError):
        return "unknown"


def _read(root: Path, path: Path) -> str:
    try:
        return read_text(local_path(root, path)) or ""
    except RuntimeError:
        return ""


def _clip(text: str, budget: int, source: Path) -> str:
    if len(text) <= budget:
        return text
    suffix = f"\n[Omitted {{count}} characters. Read full source: {source}]"
    keep = max(0, budget - len(suffix) - 12)
    return text[:keep] + suffix.format(count=len(text) - keep)


def _terms(text: str) -> set[str]:
    """Small deterministic keyword/path matcher, including 2-letter tokens and Chinese fragments."""
    terms = set(re.findall(r"[a-z][a-z0-9_]+", text.casefold()))
    for phrase in re.findall(r"[\u4e00-\u9fff]{2,}", text):
        terms.update(phrase[i:i + 2] for i in range(len(phrase) - 1))
    return terms - _STOP_TERMS


def _core_prefix(visible: str) -> tuple[str, bool]:
    """Return the core conventions prefix and whether later sections were split off."""
    prefix, separator, _ = visible.partition("## Distilled Learnings & Technical Debt")
    if separator:
        return prefix, True
    # Projects using only explicit vine-rules may never create the legacy heading;
    # keep the core opening section(s) within budget and cut on a clean line boundary.
    if len(visible) <= BRIEF_CONVENTIONS_LIMIT:
        return visible, False
    cut = visible.rfind("\n\n", 0, 1400)
    if cut <= 0:
        cut = visible.rfind("\n", 0, 1400)
    return (visible[:cut] if cut > 0 else visible[:1400]), True


def _conventions_view(raw: str, query: str, source: Path, *, brief: bool = False) -> str:
    visible = re.sub(r"(?m)^<!-- vine:rule:.*?-->\n?", "", raw)
    prefix, has_tail = _core_prefix(visible)
    too_long = len(visible) > (BRIEF_CONVENTIONS_LIMIT if brief else 3500)
    omitted_chars = max(0, len(visible) - len(prefix.rstrip()))
    core_view = (
        prefix.rstrip()
        + f"\n[Omitted {omitted_chars} characters of additional rules. Read full source: {source}]"
        if brief and has_tail and too_long
        else visible
    )
    terms = _terms(query)
    if not terms or not too_long:
        return core_view
    entries = []
    heading = ""
    current = None
    previous = 0
    for number, line in markdown_lines(raw):
        if number != previous + 1:
            current = None
        previous = number
        if line.startswith("<!-- vine:rule:"):
            continue
        if re.match(r"^#{1,6}\s", line):
            heading = line.lstrip("# ")
            current = None
        elif re.match(r"^\s*(?:[-*+]|\d+[.)])\s+", line):
            current = {"line": number, "heading": heading, "text": line.strip()}
            entries.append(current)
        elif current and line.strip():
            current["text"] += "\n" + line
        else:
            current = None
    indexed = [(item, _terms(item["heading"] + " " + item["text"])) for item in entries]
    frequency = Counter(word for _, words in indexed for word in words)
    # Repeated template wording should not outrank a specific module or topic.
    ranked = sorted(((sum(1 / frequency[word] for word in terms & words), item) for item, words in indexed),
                    key=lambda pair: (-pair[0], pair[1]["line"]))
    # Preserve the core prefix; use the remaining budget for relevant later rules.
    core = _clip(prefix, 1400, source)
    matches, used = [], 0
    for score, item in ranked:
        if not score or item["text"] in core:
            continue
        excerpt = _clip(f"L{item['line']} ({item['heading']}):\n{item['text']}", 700, source)
        if used + len(excerpt) > 1700:
            continue
        matches.append(excerpt)
        used += len(excerpt) + 2
    if not matches:
        return core_view
    return (core + "\n\nRelevant conventions (keyword matches):\n" + "\n\n".join(matches)
            + f"\n[Selected excerpts; other rules omitted. Read full source: {source}]")


def _handoff_text(record: dict, state: str) -> str:
    lines = [f"Updated: {record.get('updated_at', '?')}; source session: {record.get('session', '?')}"]
    for key, label in (("blockers", "Blockers"), ("next", "Next")):
        values = record.get(key)
        lines.append(f"{label}: " + "; ".join(str(v) for v in values) if isinstance(values, list) else f"{label}: not recorded")
    if "reflection" in record:
        try:
            reflection = validate_reflection(record["reflection"])
            candidates = [entry for entry in reflection.get("candidates", []) if entry["status"] != "rejected"]
            feedback = reflection.get("feedback", [])
            if candidates:
                lines.append("Candidate lessons (agent-reported; not project rules):")
                for item in candidates[:2]:
                    lines.append(f"- {item['id']} [{item['status']}]: {item['lesson'][:200]}; applies when: {item['applies_when'][:120]}")
            if feedback:
                lines.append("Rule-use feedback (agent-reported):")
                for item in feedback[-2:]:
                    lines.append(f"- {item['id']} [{item['outcome']}]: {item['rule'][:160]}; evidence: {'; '.join(item['evidence'])[:120]}")
            if candidates or feedback:
                lines.append("[Reflection excerpts; read full record for all entries, evidence and exceptions.]")
        except ValueError:
            lines.append("[Invalid reflection record; inspect source before using its lessons.]")
    completed = record.get("completed")
    lines.append("Completed: " + "; ".join(str(v) for v in completed) if isinstance(completed, list) else "Completed: not recorded")
    checks = record.get("validation", [])
    lines.append("Validation (agent-reported results; verify commands and scope before relying on them):")
    if not checks:
        lines.append("- Not run.")
    for check in checks if isinstance(checks, list) else []:
        if not isinstance(check, dict):
            continue
        tested = check.get("code_state", "unknown")
        status = "matching recorded code state" if state != "unknown" and tested == state else "HISTORICAL / UNVERIFIED for current code"
        lines.append(f"- [{status}] {check.get('command')}: {check.get('result')} (code_state: {tested})")
    return "\n".join(lines)


def _resume_text(record: dict, source: Path) -> str:
    lines = []
    for key, label in (("blockers", "Blockers"), ("next", "Next"), ("completed", "Completed")):
        items = record.get(key)
        if isinstance(items, list) and items:
            values = items[-1:] if key == "completed" else items
            lines.append(f"{label}: " + _clip("; ".join(map(str, values)), 360, source))
    return "\n".join(lines)


def context_data(root: Path, *, lightweight: bool = False, query: str = "") -> dict:
    root = root.resolve()
    if find_root(root) != root:
        raise RuntimeError("No safe Vine project at this directory.")
    vine = root / ".vine"
    state = "unknown" if lightweight else code_state(root)
    identity = session_id()
    data: dict[str, object] = {"root": str(root), "session": identity, "code_state": state}
    checkpoint_path = checkpoint_text = None
    try:
        checkpoint_path = checkpoint_target(root)
        checkpoint_text = read_record(checkpoint_path)
        data["checkpoint"] = {
            "target": checkpoint_path.relative_to(root).as_posix(),
            "base_revision": revision(checkpoint_text),
        }
        checkpoint = json.dumps(data["checkpoint"], ensure_ascii=False)
    except (OSError, RuntimeError, UnicodeError) as exc:
        data["checkpoint"] = None
        checkpoint = str(exc)
    base_line = "" if lightweight else f"Checkpoint base: {checkpoint}\n"
    header = (f"# Vine Project Context\nProject root: {root}\nSession: {identity or 'unidentified; use vine --session <stable-id>'}\n"
              f"Code state: {state}\n{base_line}"
              "Read full conventions and relevant task spec/notes before coding. Checkpoints are saved reports, not proof of current test success.\n"
              "Use task start to select a clearly matching task; do not copy another conversation's identity.")
    parts = [header]
    if lightweight:
        parts.append("Lightweight recovery: saved checks are HISTORICAL / UNVERIFIED for current code. "
                     "Use vine context for the project overview; run vine context --json before verification or checkpointing.")
    developer = _read(root, vine / ".developer").strip()
    if developer:
        parts.append(f"Developer: {developer}")

    def add(title: str, body: str, source: Path, limit: int):
        parts.append(f"## {title}\nSource: {source}\n" + _clip(body or "Not recorded.", limit, source))

    if not lightweight:
        readme = next((p for p in (root / "README.md", root / "README", root / "README.rst") if p.is_file()), root / "README.md")
        purpose = re.sub(r"<[^>]+>", "", _read(root, readme))
        purpose = re.sub(r"\[!\[[^\]]*\]\([^)]*\)\]\([^)]*\)|!\[[^\]]*\]\([^)]*\)", "", purpose)
        purpose = re.sub(r"\n{3,}", "\n\n", purpose)
        add("Project purpose / use", purpose.strip(), readme, 1000)
        architecture = vine / "spec/architecture.md"
        add("Architecture", _read(root, architecture), architecture, 1000)
    active_id = active_task_id(vine)
    active_dir: Path | None = None
    metadata, task_title, spec, notes, record = "", "", "", "", {}
    if active_id:
        active_dir = vine / "tasks" / active_id
        metadata = _read(root, active_dir / "task.json")
        try:
            parsed_meta = json.loads(metadata or "{}")
            task_title = str(parsed_meta.get("title", "")) if isinstance(parsed_meta, dict) else ""
        except ValueError:
            task_title = ""
        spec = _read(root, active_dir / "spec.md")
        notes_path = active_dir / "notes.md"
        notes = (checkpoint_text if checkpoint_path == notes_path and checkpoint_text is not None
                 else _read(root, notes_path))
        record = handoff(notes)
    relevance = query or "\n".join((task_title, spec, str(record.get("next", ""))))
    conventions = vine / "spec/conventions.md"
    rules = _conventions_view(_read(root, conventions), relevance, conventions, brief=lightweight)
    add("Required engineering conventions", rules, conventions, 3500)
    config = read_json(local_path(root, vine / "config.json"))
    mode = config.get("ponytail_mode", "full")
    if mode in ("lite", "ultra"):
        parts.append(f"Ponytail level: `{mode}` — " + {"lite": "build what was asked, and name the smaller option in one line instead of taking it", "ultra": "also question the request itself: push back on any part the need does not justify"}[mode])

    if active_id and active_dir is not None:
        task_text = metadata + "\n" + spec
        if lightweight:
            goal = re.search(r"(?ims)^##[ \t]+(?:\d+[.)][ \t]*)?(?:goal\b|目标)[^\n]*\n(.*?)(?=^#{1,2}[ \t]|\Z)", spec)
            task_text = goal[1].strip() if goal else spec or metadata
        add(f"Bound task: {active_id}", task_text, active_dir / "spec.md", 600 if lightweight else 1800)
        source = active_dir / "notes.md"
        if "completed" in record:
            body = _resume_text(record, source) if lightweight else _handoff_text(record, state)
        else:
            body = "Legacy notes: validation is historical unless checked against current code.\n" + notes
        add("Latest task handoff", body, source, 1300 if lightweight else 3600)
    else:
        parts.append("## No bound task\nFree session; unfinished project work is listed below.")

    shown, used, omitted = [], 0, 0
    for directory in sorted((vine / "tasks").glob("*")):
        if directory.name == active_id:
            continue
        try:
            task = json.loads(_read(root, directory / "task.json") or "{}")
        except ValueError:
            continue
        if not isinstance(task, dict) or not task or task.get("status") in ("done", "archived"):
            continue
        row = f"- {task.get('title', directory.name)} [{task.get('status', '?')}] ID: {directory.name}"
        if omitted or used + len(row) > 2000:
            omitted += 1
            continue
        if not lightweight:
            notes = _read(root, directory / "notes.md")
            record = handoff(notes)
            next_steps = record.get("next", [])
            next_text = "; ".join(str(v) for v in next_steps) if isinstance(next_steps, list) else ""
            if not next_text:
                match = re.search(r"(?im)^-?\s*Next:\s*(.*)", notes)
                next_text = match[1] if match else "Read task notes to determine next action."
            row += f"\n  Next: {next_text[:250]}\n  Records: {directory} (task.json, spec.md, notes.md)"
        if used + len(row) > 2000:
            omitted += 1
            continue
        shown.append(row)
        used += len(row) + 1
    if omitted:
        shown.append(f"[Omitted {omitted} unfinished tasks. Full sources: {vine / 'tasks'}; vine task list]")
    add("Other unfinished tasks", "\n".join(shown) or "None.", vine / "tasks", 2300)

    journal = vine / "workspace/journal.md"
    raw = ""
    entries: list[tuple[str | None, slice]] = []
    if not lightweight or (identity and not active_id):
        raw = (checkpoint_text if checkpoint_path == journal and checkpoint_text is not None
               else _read(root, journal))
        entries = list(journal_spans(raw))
        if identity and not active_id:
            own = revision(identity)
            for i in range(len(entries) - 1, -1, -1):
                key, span = entries[i]
                if key == own:
                    record = handoff(raw[span])
                    if record:
                        if lightweight:
                            add("Your last handoff", _resume_text(record, journal), journal, 1300)
                        else:
                            entries.append(entries.pop(i))  # Reserve one of the three slots.
                    break
    if not lightweight:
        recent = []
        for _, span in entries[-3:][::-1]:
            entry = raw[span]
            record = handoff(entry)
            text = _handoff_text(record, state) if record else re.sub(r"<!--.*?-->", "", entry, flags=re.S).strip()
            recent.append(_clip(text, 650, journal))
        if len(entries) > 3:
            recent.append(f"[Omitted {len(entries) - 3} other handoffs. Full source: {journal}]")
        add("Recent project handoffs", "\n\n".join(recent), journal, 2200)

    # Existing explicit opt-ins still work, without discovery or refreshing a cache.
    if config.get("mem_inject") is True:
        cache = _read(root, vine / ".mem/sessions.json")
        try:
            sessions = json.loads(cache).get("sessions", {}) if cache else {}
        except (ValueError, AttributeError):
            sessions = {}
        if isinstance(sessions, dict):
            values = sorted((s for s in sessions.values() if isinstance(s, dict)), key=lambda s: str(s.get("ended") or s.get("started") or ""))
            count = config.get("mem_recent", 3)
            count = count if type(count) is int and 0 < count <= 10 else 0
            snippets = "\n".join("\n".join(f"{label}: {s[key]}" for key, label in (("last_user", "last request"), ("summary", "summary"), ("last_assistant", "last outcome")) if s.get(key)) for s in values[-count:][::-1]) if count else ""
            if snippets:
                add("Optional cached discussion (unverified; explicit mem_inject opt-in)", snippets, vine / ".mem/sessions.json", 700)
    data["text"] = _clip("\n\n".join(parts), CONTEXT_BUDGET, vine)
    return data


def main() -> None:
    import argparse
    import sys
    parser = argparse.ArgumentParser(description="Read project context without changing any state")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--lightweight", action="store_true", help="Skip the code fingerprint; validation remains unverified")
    parser.add_argument("--query", default="", help="Prioritize convention keywords, topics or paths")
    args = parser.parse_args()
    root = find_root()
    if not root:
        parser.error("No Vine project found.")
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if callable(reconfigure):
        reconfigure(encoding="utf-8")
    data = context_data(root, lightweight=args.lightweight, query=args.query)
    print(json.dumps(data, ensure_ascii=False) if args.json else data["text"])


if __name__ == "__main__":
    main()
