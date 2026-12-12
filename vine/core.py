"""Core data structures and lifecycle manager for Vine Harness."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path
from typing import Any

from vine.assets.hooks.records import migrate_free_handoff, read_record
from vine.assets.hooks.runtime import (
    WRITE_LOCK,
    active_task_id,
    find_root,
    local_path,
    project_lock,
    task_pointer,
    write_text_atomic,
)
from vine.managed import project_path

VINE_DIR = ".vine"
CONFIG_FILE = "config.json"
TASKS_DIR = "tasks"
ARCHIVE_DIR = "archive"
SPEC_DIR = "spec"
WORKSPACE_DIR = "workspace"
HOOKS_DIR = "hooks"
VERSION_FILE = ".version"
DEVELOPER_FILE = ".developer"
CURRENT_TASK_FILE = ".current-task"
# Optional CLI location for copied Pi lifecycle commands. Context never needs this pointer.
PACKAGE_PATH_FILE = ".package-path"

# Per-machine state is gitignored: two developers must never fight over one file.
GITIGNORE_BEGIN = "# >>> vine local state (per machine, never commit) >>>"
GITIGNORE_END = "# <<< vine local state <<<"
GITIGNORE_LINES = (
    f"/{WRITE_LOCK}",
    ".vine/.developer",
    ".vine/.current-task",
    ".vine/.sessions/",
    ".vine/.package-path",
    ".vine/.mem/",
    ".vine/.write.lock",
)


def find_project_root(start_path: Path | None = None) -> Path | None:
    return find_root(start_path)


def _initial_task_notes(title: str) -> str:
    return (
        f"# Execution Notes: {title}\n\n"
        "## Progress & Handoff\n"
        "- Completed: none yet.\n"
        "- Validation: not run.\n"
        "- Blockers: none recorded.\n"
        "- Next: settle scope and acceptance criteria.\n\n"
        "## Intentional Shortcuts (`shortcut:`)\n"
        "- None.\n\n"
        "## Post-Task Learnings\n"
        "- (To be distilled into spec upon completion)\n"
    )


def _locked(method):
    @wraps(method)
    def run(self, *args, **kwargs):
        with project_lock(self.vine_dir):
            return method(self, *args, **kwargs)
    return run


def slugify(text: str, max_length: int = 64) -> str:
    """Generate a clean URL/filename friendly slug bounded for cross-platform path limits."""
    # Convert non-alphanumeric (except hyphens and underscores) to hyphens
    s = re.sub(r"[^\w\s-]", "", text.strip().lower())
    s = re.sub(r"[\s_]+", "-", s)
    s = re.sub(r"-+", "-", s).strip("-")
    if max_length > 0 and len(s) > max_length:
        s = s[:max_length].rstrip("-")
    return s or "task"


def _read_json_object(path: Path) -> dict[str, Any]:
    """Parse a JSON object; {} when it is missing, unreadable, or not an object."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _read_json_object_strict(path: Path) -> dict[str, Any]:
    """Parse a JSON object, refusing to treat a damaged file as empty state.

    Mutating callers use this so an unreadable config cannot be replaced by a
    fresh one, which would silently reset every recorded choice.
    """
    if not path.exists():
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as exc:
        raise RuntimeError(f"Cannot read {path}: {exc}. Repair it before changing this project.") from exc
    if not isinstance(data, dict):
        raise RuntimeError(f"Cannot read {path}: expected a JSON object. Repair it before changing this project.")
    return data


def _write_json_object(path: Path, data: dict[str, Any]) -> None:
    """Write a JSON object, failing loudly: silent state loss is worse than a crash."""
    try:
        write_text_atomic(path, json.dumps(data, indent=2, ensure_ascii=False))
    except OSError as exc:
        raise RuntimeError(f"Cannot write {path}: {exc}") from exc


def _read_text_file(path: Path) -> str | None:
    """Whole-file text, or None when the file is missing or unreadable."""
    if not path.is_file():
        return None
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _retire_spec_status(root: Path, task_dir: Path) -> None:
    """Legacy specs defer lifecycle state to task.json rather than duplicating it."""
    path = local_path(root, task_dir / "spec.md")
    text = _read_text_file(path)
    if text is not None:
        updated = re.sub(r"(?m)^> \*\*Status\*\*: `[^`]*`[^\n]*\n", "", text)
        if updated != text:
            write_text_atomic(path, updated)


def _glossary_cell(text: str, limit: int = 400) -> str:
    """One glossary table cell: single line, no pipes, and not an implementation dump."""
    collapsed = " ".join(text.split()).replace("|", "/")
    if len(collapsed) <= limit:
        return collapsed
    return collapsed[: limit - 1].rstrip() + "\u2026"


class VineProject:
    """Manages a Vine-enabled project root and its subcomponents."""

    def __init__(self, root_dir: Path):
        self.root_dir = root_dir.resolve()
        self.vine_dir = self.root_dir / VINE_DIR
        self.tasks_dir = self.vine_dir / TASKS_DIR
        self.archive_dir = self.vine_dir / ARCHIVE_DIR
        self.spec_dir = self.vine_dir / SPEC_DIR
        self.workspace_dir = self.vine_dir / WORKSPACE_DIR
        self.hooks_dir = self.vine_dir / HOOKS_DIR
        self.config_path = self.vine_dir / CONFIG_FILE
        self.version_file = self.vine_dir / VERSION_FILE
        self.developer_file = self.vine_dir / DEVELOPER_FILE

    @property
    def current_task_file(self) -> Path:
        return task_pointer(self.vine_dir)

    @classmethod
    def discover(cls, start_path: Path | None = None) -> VineProject | None:
        """Discover existing Vine project from start_path."""
        root = find_project_root(start_path)
        return cls(root) if root else None

    @classmethod
    def initialize(
        cls,
        root_dir: Path,
        developer: str | None = None,
        force: bool = False,
    ) -> VineProject:
        """Create a new .vine project skeleton; existing user files are never replaced."""
        project = cls(root_dir)
        project.root_dir.mkdir(parents=True, exist_ok=True)
        with project_lock(project.vine_dir, require_state=False):
            project._initialize(developer, force)
        return project

    def _initialize(self, developer: str | None, force: bool) -> None:
        if self.vine_dir.resolve() != self.vine_dir:
            raise RuntimeError(f"Not a project-local record: {self.vine_dir}")
        if self.vine_dir.exists() and not force:
            return

        self.vine_dir.mkdir(parents=True, exist_ok=True)
        # Validate the whole skeleton before following any existing directory or file.
        for path in (self.tasks_dir, self.archive_dir, self.spec_dir,
                     self.workspace_dir, self.hooks_dir, self.config_path,
                     self.version_file, self.developer_file, self.root_dir / ".gitignore",
                     self.spec_dir / "architecture.md", self.spec_dir / "conventions.md",
                     self.workspace_dir / "journal.md"):
            local_path(self.root_dir, path)

        # Create directories. `spec/adr/` and `spec/glossary.md` are created lazily, on
        # the first ADR or the first resolved term: a new project should not open with
        # half-empty files nobody has anything to put in yet.
        for d in [
            self.vine_dir,
            self.tasks_dir,
            self.archive_dir,
            self.spec_dir,
            self.workspace_dir,
            self.hooks_dir,
        ]:
            d.mkdir(parents=True, exist_ok=True)

        # Shared project configuration. Per-machine state (developer, active task)
        # lives in its own gitignored file, never here. A re-initialize writes the
        # defaults *under* whatever is already there: `--force` refreshes generated
        # files, it must not silently reset a choice the user made (`ponytail_mode`,
        # `mem_inject`, `mem_recent`, `auto_distill`).
        default_config: dict[str, Any] = {
            "created_at": datetime.now(timezone.utc).isoformat(),
            "ponytail_mode": "full",  # lite | full | ultra
            "auto_distill": True,
            "mem_inject": False,  # optional cached discussion; never auto-refresh
            "mem_recent": 3,  # how many past sessions to summarise
            "platforms": [],
        }
        _write_json_object(self.config_path, {**default_config, **self.read_config()})

        self.write_version()
        if developer:
            self.set_developer(developer)
        self.ensure_gitignore()

        # Initialize default specs if missing
        self._init_default_specs()
        # Initialize default workspace journal
        self._init_workspace()

    def _init_default_specs(self) -> None:
        """Create baseline specification files."""
        arch_file = self.spec_dir / "architecture.md"
        if not arch_file.exists():
            arch_file.write_text(
                "# Architecture & System Overview\n\n"
                "## Tech Stack\n- Define core languages, frameworks, and runtimes.\n\n"
                "## System Invariants & Boundaries\n- Critical invariants that must never be broken.\n"
                "- Trust boundaries and validation requirements.\n",
                encoding="utf-8",
            )

        conv_file = self.spec_dir / "conventions.md"
        if not conv_file.exists():
            conv_file.write_text(
                "# Engineering Conventions & Patterns\n\n"
                "## Ponytail Pragmatism\n"
                "1. **The Ladder**: Search existing implementations, callers and tests -> Reuse compatible behavior, validation and error contracts -> Standard library -> Installed deps -> Minimum clear implementation.\n"
                "2. **No Unrequested Bloat**: Avoid unnecessary wrappers, speculative abstractions, and unused configs.\n"
                "3. **Safety First**: Never cut validation at trust boundaries or error handling that prevents data loss.\n"
                "4. **Verified Code**: Test observable behavior. Reuse existing tests; add or extend a case only for a concrete regression they would miss.\n"
                "5. **Intentional Debt**: Mark deliberate shortcuts with `shortcut: <the limit>, <when to upgrade>`.\n\n"
                "## Code Style & Patterns\n"
                "- **High Cohesion**: Keep related responsibilities together; split unrelated logic when it causes a concrete change or testing problem.\n"
                "- **Low Coupling**: Use established module interfaces and dependency direction; avoid private-state dependencies and cycles.\n"
                "- **Trusted Internals**: Validate at trust boundaries; trust established internal contracts for unchanged values. "
                "Defensive branches need a reachable failure and an explicit response; do not mask contract violations. "
                "Preserve required defaults/recovery and revalidate state that may change before use.\n"
                "- **Clear Simplification**: Preserve public behavior, interfaces, trust-boundary validation and required failure recovery; prefer readability over fewer lines and retain useful abstractions and rationale comments.\n",
                encoding="utf-8",
            )

    def _init_workspace(self) -> None:
        """Create initial workspace journal."""
        journal_file = self.workspace_dir / "journal.md"
        if not journal_file.exists():
            journal_file.write_text(
                "# Project Journal\n\n"
                f"Project initialized on {datetime.now().strftime('%Y-%m-%d %H:%M')}.\n\n"
                "## Sessions\n",
                encoding="utf-8",
            )

    def get_config(self) -> dict[str, Any]:
        """Read current project configuration (tolerant, for read-only reporting)."""
        return _read_json_object(local_path(self.root_dir, self.config_path))

    def read_config(self) -> dict[str, Any]:
        """Read configuration for a mutation, failing loudly when it is damaged."""
        return _read_json_object_strict(local_path(self.root_dir, self.config_path))

    @_locked
    def update_config(self, updates: dict[str, Any]) -> None:
        """Update and persist project configuration."""
        cfg = self.read_config()
        cfg.update(updates)
        self.set_config(cfg)

    @_locked
    def set_config(self, cfg: dict[str, Any]) -> None:
        """Replace the project configuration (used when keys must be removed)."""
        _write_json_object(local_path(self.root_dir, self.config_path), cfg)

    # -------------------------------------------------------------------------
    # Per-machine state: version, developer identity, active task pointer
    # -------------------------------------------------------------------------

    @_locked
    def write_version(self, version: str | None = None) -> None:
        """Record the Vine version this project was last synced with."""
        if version is None:
            from vine import __version__

            version = __version__
        write_text_atomic(local_path(self.root_dir, self.version_file), f"{version}\n")

    def read_version(self) -> str | None:
        """Vine version recorded at the last init/update, if any."""
        value = _read_text_file(local_path(self.root_dir, self.version_file))
        return value.strip() or None if value else None

    def get_developer(self) -> str | None:
        """This machine's developer name (legacy config.json value as fallback)."""
        value = _read_text_file(local_path(self.root_dir, self.developer_file))
        if value and value.strip():
            return value.strip()
        legacy = self.get_config().get("developer")
        return str(legacy) if legacy else None

    @_locked
    def set_developer(self, name: str) -> None:
        """Record this machine's developer name in a gitignored file."""
        write_text_atomic(local_path(self.root_dir, self.developer_file), f"{name.strip()}\n")

    def get_active_task_id(self) -> str | None:
        """This session's task; identified windows never inherit the shared pointer."""
        return active_task_id(self.vine_dir)

    @_locked
    def set_active_task_id(self, task_id: str | None) -> None:
        """Point this machine at a task, or clear the pointer."""
        pointer = local_path(self.root_dir, self.current_task_file)
        if task_id:
            write_text_atomic(pointer, f"{task_id}\n")
        else:
            pointer.unlink(missing_ok=True)

    @_locked
    def migrate_layout(self) -> bool:
        """Move per-machine keys out of the shared config.json. Idempotent."""
        cfg = self.get_config()
        if "active_task" not in cfg and "developer" not in cfg:
            return False

        legacy_task = cfg.pop("active_task", None)
        legacy_developer = cfg.pop("developer", None)

        legacy_pointer = local_path(self.root_dir, self.vine_dir / CURRENT_TASK_FILE)
        if legacy_task and not legacy_pointer.exists():
            write_text_atomic(legacy_pointer, f"{legacy_task}\n")
        if legacy_developer and not self.developer_file.exists():
            self.set_developer(str(legacy_developer))
        self.set_config(cfg)
        return True

    def ensure_gitignore(self) -> bool:
        """Keep per-machine state out of git. Only touches real repositories."""
        gitignore = self.root_dir / ".gitignore"
        if not gitignore.exists() and not (self.root_dir / ".git").exists():
            return False

        project_path(self.root_dir, ".gitignore")
        existing = gitignore.read_text(encoding="utf-8") if gitignore.exists() else ""
        block = "\n".join([GITIGNORE_BEGIN, *GITIGNORE_LINES, GITIGNORE_END])
        if GITIGNORE_BEGIN in existing and GITIGNORE_END in existing:
            start = existing.index(GITIGNORE_BEGIN)
            end = existing.index(GITIGNORE_END, start) + len(GITIGNORE_END)
            updated = existing[:start] + block + existing[end:]
            if updated == existing:
                return False
            write_text_atomic(gitignore, updated)
            return True
        separator = "\n" if existing.endswith("\n") or not existing else "\n\n"
        write_text_atomic(gitignore, f"{existing}{separator}{block}\n")
        return True

    # -------------------------------------------------------------------------
    # Task Management
    # -------------------------------------------------------------------------

    @_locked
    def create_task(
        self,
        title: str,
        slug: str | None = None,
        description: str = "",
        auto_activate: bool = True,
    ) -> dict[str, Any]:
        """Create a new task under tasks/<date>-<slug>/."""
        now = datetime.now()
        date_str = now.strftime("%Y-%m-%d")
        slug_str = slugify(slug or title)
        task_id = f"{date_str}-{slug_str}"

        if auto_activate:
            local_path(self.root_dir, self.current_task_file)

        # Avoid duplicate folder names by appending suffix if needed
        counter = 1
        base_id = task_id
        while True:
            task_path = local_path(self.root_dir, self.tasks_dir / task_id)
            if not any(self.archive_dir.glob(f"*/{task_id}")):
                try:
                    task_path.mkdir(parents=True)
                    break
                except FileExistsError:
                    pass  # Another session may have claimed the same title.
            task_id = f"{base_id}-{counter}"
            counter += 1

        task_data = {
            "id": task_id,
            "title": title,
            "slug": slug_str,
            "status": "planning",  # planning -> active -> done -> archived
            "created_at": datetime.now(timezone.utc).isoformat(),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }

        # Create unified spec.md (merging PRD, Design, Acceptance)
        spec_content = (
            f"# Task Spec: {title}\n\n"
            f"> **Task ID**: `{task_id}`  \n"
            f"> **Created**: {date_str}  \n\n"
            "## 1. Goal & Product Intent\n"
            f"{description or title}\n\n"
            "## 2. Scope & Boundaries\n"
            "- **In Scope**:\n"
            "- **Out of Scope**:\n\n"
            "## 3. Technical Strategy (The Ponytail Ladder)\n"
            "1. **Reuse**: Existing components, utils, or services in codebase.\n"
            "2. **Platform/Stdlib**: Native features or existing dependencies.\n"
            "3. **Minimal Diff**: Write only what is necessary; no unrequested abstractions.\n\n"
            "## 4. Key Decisions & Open Questions\n"
            "- [ ] Socratic Frontier: Address unresolved questions before implementation.\n\n"
            "## 5. Acceptance Criteria & Test Plan\n"
            "- [ ] Observable outcome 1\n"
            "- [ ] How to verify that outcome (reuse existing checks where sufficient)\n"
        )
        notes_content = _initial_task_notes(title)
        spec_path = task_path / "spec.md"
        notes_path = task_path / "notes.md"
        metadata = task_path / "task.json"

        previous_journal = None
        try:
            write_text_atomic(spec_path, spec_content)
            write_text_atomic(notes_path, notes_content)
            if auto_activate:
                previous_journal = migrate_free_handoff(self.root_dir, task_path, notes_content)
            _write_json_object(metadata, task_data)
            if auto_activate:
                self.set_active_task_id(task_id)
        except (OSError, RuntimeError, ValueError):
            # Restore the original handoff before removing its migrated copy.
            if previous_journal is not None:
                write_text_atomic(*previous_journal)
            for path in (metadata, notes_path, spec_path):
                path.unlink(missing_ok=True)
            task_path.rmdir()
            raise

        return task_data

    def get_task(self, identifier: str) -> dict[str, Any] | None:
        """Get task metadata by ID or partial match."""
        task_dir = self._resolve_task_dir(identifier)
        if not task_dir or not (task_dir / "task.json").exists():
            return None
        data = _read_json_object(local_path(self.root_dir, task_dir / "task.json"))
        if not data:
            return None
        data["_dir"] = str(task_dir)
        return data

    def matching_tasks(self, identifier: str, *, include_archived: bool = False) -> list[Path]:
        """Return matching task directories, prioritizing active tasks over archived ones."""
        if not identifier.strip() or identifier in (".", "..") or any(char in identifier for char in "/\\:"):
            return []
        local_path(self.root_dir, self.tasks_dir)
        active_root = self.tasks_dir.resolve()
        active_candidates = [
            path for path in self.tasks_dir.glob("*")
            if (path / "task.json").is_file()
            and path.resolve() == path.absolute()
            and path.resolve().parent == active_root
        ]
        active_exact = [path for path in active_candidates if path.name == identifier]
        if active_exact:
            return active_exact
        active_partial = [path for path in active_candidates if identifier in path.name]
        if not include_archived:
            return active_partial
        local_path(self.root_dir, self.archive_dir)
        archive_root = self.archive_dir.resolve()
        archived_candidates = [
            path for path in self.archive_dir.glob("*/*")
            if (path / "task.json").is_file()
            and path.resolve() == path.absolute()
            and path.resolve().parent.parent == archive_root
        ]
        # Legacy IDs can appear in several archives, including collision-safe folders.
        archived_exact = [
            path for path in archived_candidates
            if path.name == identifier
            or _read_json_object(local_path(self.root_dir, path / "task.json")).get("id") == identifier
        ]
        if archived_exact:
            return archived_exact
        if active_partial:
            return active_partial
        return [path for path in archived_candidates if identifier in path.name]

    def _resolve_task_dir(self, identifier: str, *, include_archived: bool = True) -> Path | None:
        """Resolve exact IDs before partial matches, within task/archive boundaries."""
        if not identifier.strip():
            return None
        local_path(self.root_dir, self.tasks_dir)
        local_path(self.root_dir, self.archive_dir)
        requested = Path(identifier)
        if requested.is_absolute():
            if requested.parent != self.tasks_dir and (not include_archived or requested.parent.parent != self.archive_dir):
                return None
            try:
                metadata = local_path(self.root_dir, requested / "task.json")
            except RuntimeError:
                return None
            return requested if metadata.is_file() else None
        if identifier in (".", "..") or any(char in identifier for char in "/\\:"):
            return None
        # The common case must not enumerate unrelated archived tasks.
        direct = self.tasks_dir / identifier
        try:
            metadata = local_path(self.root_dir, direct / "task.json")
        except RuntimeError:
            return None
        if metadata.is_file():
            return direct
        matches = self.matching_tasks(identifier, include_archived=include_archived)
        return matches[0] if len(matches) == 1 else None

    @_locked
    def start_task(self, identifier: str) -> dict[str, Any] | None:
        """Set task status to active and make it the active task."""
        task_dir = self._resolve_task_dir(identifier, include_archived=False)
        if not task_dir or task_dir.parent != self.tasks_dir:
            return None

        task_json_file = local_path(self.root_dir, task_dir / "task.json")
        local_path(self.root_dir, task_dir / "spec.md")
        task = _read_json_object(task_json_file)
        if not task:
            return None

        migrate_free_handoff(self.root_dir, task_dir, _initial_task_notes(task.get("title", "")))
        task["status"] = "active"
        task["updated_at"] = datetime.now(timezone.utc).isoformat()
        _write_json_object(task_json_file, task)
        _retire_spec_status(self.root_dir, task_dir)

        self.set_active_task_id(task["id"])
        task["_dir"] = str(task_dir)
        return task

    def get_active_task(self) -> dict[str, Any] | None:
        """Retrieve currently active task."""
        active_id = self.get_active_task_id()
        if not active_id:
            return None
        return self.get_task(active_id)

    @_locked
    def complete_task(self, identifier: str | None = None, *, archive: bool = False) -> dict[str, Any] | None:
        """Finish a task; failed archival preserves its status and active pointer."""
        if not identifier:
            active = self.get_active_task()
            if not active:
                return None
            identifier = str(active["id"])

        task_dir = self._resolve_task_dir(identifier)
        if not task_dir:
            return None

        task_json_file = local_path(self.root_dir, task_dir / "task.json")
        task = _read_json_object(task_json_file)
        if not task:
            return None

        previous = dict(task)
        original_dir = task_dir
        task["status"] = "done"
        task["completed_at"] = datetime.now(timezone.utc).isoformat()
        task["updated_at"] = datetime.now(timezone.utc).isoformat()
        _write_json_object(task_json_file, task)
        try:
            _retire_spec_status(self.root_dir, task_dir)
            if archive and task_dir.parent == self.tasks_dir:
                destination = self.archive_task(task["id"], clear_active=False)
                if destination is None:
                    raise RuntimeError(f"Could not archive '{task['id']}'; task remains active. Retry after fixing the destination.")
                task_dir = destination
            self.log_session(
                title=f"Completed Task: {task['title']}",
                summary=f"Finished `{task['id']}`. [Execution record](../{(task_dir / 'notes.md').relative_to(self.vine_dir).as_posix()})",
                task_id=str(task_dir) if original_dir.parent == self.tasks_dir else None,
            )
        except (OSError, RuntimeError):
            if task_dir != original_dir:
                task_dir.rename(original_dir)
                task_dir = original_dir
            _write_json_object(task_json_file, previous)
            raise

        if original_dir.parent == self.tasks_dir:
            self.clear_task_pointers(task["id"])

        task["_dir"] = str(task_dir)
        return task

    @_locked
    def archive_task(self, identifier: str, *, clear_active: bool = True) -> Path | None:
        """Move a completed task to archive/<YYYY-MM>/."""
        task_dir = self._resolve_task_dir(identifier, include_archived=False)
        if not task_dir or not task_dir.is_relative_to(self.tasks_dir):
            return None

        task = self.get_task(str(task_dir))
        if not task or task.get("status") != "done":
            # Refuse to shelve unfinished work: it would vanish from the task list.
            return None

        month_str = datetime.now().strftime("%Y-%m")
        dest_month_dir = local_path(self.root_dir, self.archive_dir / month_str)
        dest_month_dir.mkdir(parents=True, exist_ok=True)

        dest_path = dest_month_dir / task_dir.name
        if dest_path.exists():
            previous = _read_json_object(local_path(self.root_dir, dest_path / "task.json"))
            if previous.get("id") != task["id"] or previous.get("status") != "done":
                return None
            counter = 1
            while dest_path.exists():
                dest_path = dest_month_dir / f"{task_dir.name}-archive-{counter}"
                counter += 1
        try:
            task_dir.rename(dest_path)
        except OSError:
            return None

        if clear_active:
            self.clear_task_pointers(task_dir.name)

        return dest_path

    @_locked
    def clear_task_pointers(self, task_id: str) -> None:
        """An archived task must disappear from every session that explicitly selected it."""
        pointers = [self.vine_dir / CURRENT_TASK_FILE, *(self.vine_dir / ".sessions").glob("*.task")]
        for pointer in pointers:
            if (_read_text_file(pointer) or "").strip() == task_id:
                pointer.unlink(missing_ok=True)

    def list_tasks(self, include_archived: bool = False) -> list[dict[str, Any]]:
        """List all tasks sorted by creation date."""
        tasks: list[dict[str, Any]] = []

        if self.tasks_dir.exists():
            for task_dir in sorted(self.tasks_dir.iterdir()):
                if not task_dir.is_dir():
                    continue
                task = _read_json_object(task_dir / "task.json")
                if task:
                    task["_dir"] = str(task_dir)
                    tasks.append(task)

        if include_archived and self.archive_dir.exists():
            for ym_dir in sorted(self.archive_dir.iterdir()):
                if not ym_dir.is_dir():
                    continue
                for task_dir in sorted(ym_dir.iterdir()):
                    task = _read_json_object(task_dir / "task.json")
                    if task:
                        task["status"] = "archived"
                        task["_dir"] = str(task_dir)
                        tasks.append(task)

        tasks.sort(key=lambda x: x.get("created_at", ""), reverse=True)
        return tasks

    # -------------------------------------------------------------------------
    # Spec & Knowledge Management
    # -------------------------------------------------------------------------

    @_locked
    def add_glossary_term(self, term: str, definition: str, context: str = "") -> None:
        """Add or update a term in spec/glossary.md, creating the file on first use.

        A glossary is the project's vocabulary and nothing else — not a spec, not a
        scratch pad for implementation decisions. Each cell is therefore flattened to
        one line and cut to a sane length, so a paragraph of design detail cannot be
        smuggled in (or break the table).
        """
        term_clean = _glossary_cell(term, limit=80)
        if not term_clean:
            raise ValueError("A glossary term cannot be empty.")

        entry_line = (
            f"| **{term_clean}** | {_glossary_cell(definition)} | {_glossary_cell(context)} |\n"
        )
        glossary_file = local_path(self.root_dir, self.spec_dir / "glossary.md")
        content = read_record(glossary_file)
        if not content:
            content = (
                "# Domain Glossary\n\n"
                "| Term | Definition | Context / Rules |\n"
                "| :--- | :--- | :--- |\n"
            )

        marker = f"| **{term_clean}** |"
        plain_marker = f"| {term_clean} |"
        if marker in content or plain_marker in content:
            # Replace the existing row, keeping everything else byte for byte.
            new_lines = []
            for line in content.splitlines(keepends=True):
                if marker in line or plain_marker in line:
                    new_lines.append(entry_line)
                else:
                    new_lines.append(line)
            content = "".join(new_lines)
        else:
            if not content.endswith("\n"):
                content += "\n"
            content += entry_line
        write_text_atomic(glossary_file, content)

    @_locked
    def create_adr(self, title: str, context: str, decision: str, consequences: str) -> Path:
        """Create a new Architecture Decision Record in spec/adr/."""
        adr_dir = local_path(self.root_dir, self.spec_dir / "adr")
        adr_dir.mkdir(parents=True, exist_ok=True)

        index = max((int(match[1]) for path in adr_dir.glob("*.md")
                     if (match := re.match(r"^(\d+)-", path.name))), default=0) + 1
        slug_title = slugify(title)
        filename = f"{index:04d}-{slug_title}.md"
        adr_file = local_path(self.root_dir, adr_dir / filename)

        adr_content = (
            f"# {index:04d}. {title}\n\n"
            f"> Date: {datetime.now().strftime('%Y-%m-%d')}  \n"
            f"> Status: Accepted  \n\n"
            "## Context & Problem Statement\n"
            f"{context}\n\n"
            "## Decision Outcome\n"
            f"{decision}\n\n"
            "## Consequences & Trade-offs\n"
            f"{consequences}\n"
        )
        with adr_file.open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(adr_content)
        return adr_file

    # -------------------------------------------------------------------------
    # Workspace & Journal
    # -------------------------------------------------------------------------

    @_locked
    def log_session(self, title: str, summary: str, task_id: str | None = None) -> None:
        """Append journal navigation; an explicit task path disambiguates legacy IDs."""
        journal_file = local_path(self.root_dir, self.workspace_dir / "journal.md")
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        entry = (
            f"\n### [{now_str}] {title}\n"
            f"{summary}\n"
        )
        # The same short lock as checkpoints protects navigation updates.
        text = read_record(journal_file)
        if task_id:
            # Existing checkpoint navigation follows the task when it is archived.
            task = self.get_task(task_id)
            if task:
                location = (Path(task["_dir"]) / "notes.md").relative_to(self.vine_dir).as_posix()
                text = text.replace(f"../tasks/{task['id']}/notes.md", f"../{location}")
        write_text_atomic(journal_file, text + entry)
