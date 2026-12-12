"""The managed-file manifest: what Vine installed, so it can be refreshed or removed.

`.vine/.template-hashes.json` records the SHA256 of every file Vine wrote, keyed by
POSIX path relative to the project root. Only files Vine actually wrote are ever
recorded — there is no directory scan — so the manifest can never claim ownership of
user data, and `vine uninstall` can never delete a file it did not create.

A file whose current hash differs from the recorded hash has been edited by the user.
It is reported as a conflict and never overwritten or deleted.

A recorded file that is no longer in the shipped templates (a layer dropped in a later
version) is deleted by `sync` when the user has not edited it, and reported as
`obsolete_kept` when they have. Those paths must be named explicitly in `retired`: the
shipped set is conditional — `AGENTS.md` and `CLAUDE.md` are only included when absent
or owned by the manifest — so "absent from templates" can never be read as "no longer
shipped".

Paths in the manifest are treated as untrusted: entries that do not resolve inside the
project root are ignored, so a committed manifest can never reach outside the repo.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from vine.assets.hooks.runtime import (
    WRITE_LOCK,
    find_root,
    local_path,
    write_text_atomic,
)

HASHES_FILE = ".vine/.template-hashes.json"
SCHEMA_VERSION = 1

# sync() modes
MODE_SAFE = "safe"          # update missing/outdated files, report conflicts
MODE_FORCE = "force"        # overwrite everything, including user edits
MODE_SKIP_ALL = "skip-all"  # only create missing files
MODE_CREATE_NEW = "create-new"  # write <file>.new next to every conflict


def hash_text(text: str) -> str:
    """SHA256 of content, LF-normalized so CRLF and LF checkouts hash the same."""
    normalized = text.replace("\r\n", "\n")
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def local_hash(target: Path) -> str | None:
    """Hash of a file's current text, or None when it cannot be read."""
    try:
        return hash_text(target.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return None


def hashes_path(root: Path) -> Path:
    return project_path(root, HASHES_FILE)


def project_path(root: Path, relpath: str) -> Path:
    """Validate an installation target before reading, writing or deleting it.

    Native platform files use the same boundary as records. The small pre-init
    case also supports sync/preview on an empty project without creating .vine/.
    """
    root = root.resolve()
    target = root / relpath
    if (not relpath or "\\" in relpath or ":" in relpath
            or Path(relpath).is_absolute() or root not in target.parents
            or Path(relpath).parts[0].casefold() == WRITE_LOCK):
        raise RuntimeError(f"Not a project-local installation path: {target}")
    if (root / ".vine").exists():
        return local_path(root, target)
    if target.resolve() != target or find_root(target.parent) is not None:
        raise RuntimeError(f"Not a project-local installation path: {target}")
    return target


def _inside_project(root: Path, relpath: str) -> bool:
    """True when a manifest key stays inside the project root.

    The manifest is a committed file, so its keys are untrusted input: without this
    check a crafted entry such as `../victim` would let `vine update` or
    `vine uninstall` read or delete files outside the repository. Only relative
    POSIX paths that resolve strictly inside the root are accepted, which also
    rejects symlinks pointing out of the tree.
    """
    try:
        project_path(root, relpath)
    except (OSError, ValueError, RuntimeError):
        return False
    return True


def manifest_status(root: Path) -> str:
    """`absent`, `valid`, or `invalid` for the ownership record.

    Read paths stay tolerant: a broken manifest means unknown ownership, which
    safely downgrades every file to a reported conflict. Destructive paths must
    check this first, because an unreadable record is not evidence that Vine owns
    nothing — acting on that assumption deletes the user's edited files.
    """
    path = hashes_path(root)
    if not path.exists():
        return "absent"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "invalid"
    if not isinstance(data, dict) or data.get("__version") != SCHEMA_VERSION:
        return "invalid"
    return "valid" if isinstance(data.get("hashes"), dict) else "invalid"


def load_manifest(root: Path) -> dict[str, str]:
    """Recorded relpath -> hash. Empty when absent, broken, or an older schema.

    Entries that do not resolve inside the project are dropped here, so every
    consumer of the manifest is safe by construction.
    """
    path = hashes_path(root)
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict) or data.get("__version") != SCHEMA_VERSION:
        return {}
    hashes = data.get("hashes")
    if not isinstance(hashes, dict):
        return {}
    return {
        str(key): str(value)
        for key, value in hashes.items()
        if _inside_project(root, str(key))
    }


def save_manifest(root: Path, hashes: dict[str, str]) -> None:
    path = hashes_path(root)
    payload = {"__version": SCHEMA_VERSION, "hashes": dict(sorted(hashes.items()))}
    write_text_atomic(path, json.dumps(payload, indent=2) + "\n")


def _classify_target(target: Path, manifest: Mapping[str, str], relpath: str, content: str) -> str:
    """Classify an already-validated installation target."""
    if not target.exists():
        return "new"
    try:
        local = target.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return "modified"
    if local == content:
        return "identical"
    recorded = manifest.get(relpath)
    if recorded and hash_text(local) == recorded:
        return "outdated"
    return "modified"


def classify(root: Path, manifest: Mapping[str, str], relpath: str, content: str) -> str:
    """One of: new, identical, outdated, modified."""
    return _classify_target(project_path(root, relpath), manifest, relpath, content)


@dataclass
class SyncPlan:
    """Pre-validated file writes and retirements for a single managed sync pass."""

    result: dict[str, list[str]]
    manifest: dict[str, str]
    writes: list[tuple[Path, str]]
    removals: list[tuple[str, Path]]


def _require_readable_manifest(root: Path) -> None:
    """Refuse ownership-dependent writes when the record exists but cannot be read."""
    if manifest_status(root) != "invalid":
        return
    raise RuntimeError(
        f"{HASHES_FILE} is unreadable or invalid. Restore it, for example from version "
        "control, before uninstalling: without it Vine cannot tell its own files from yours."
    )


def plan_sync(
    root: Path,
    templates: dict[str, str],
    mode: str = MODE_SAFE,
    retired: Sequence[str] = (),
    manifest: Mapping[str, str] | None = None,
) -> SyncPlan:
    """Validate and classify all managed and retired paths without writing to disk."""
    if mode != MODE_FORCE:
        _require_readable_manifest(root)
    next_manifest = dict(load_manifest(root) if manifest is None else manifest)
    # Validate the whole batch before any write can occur, including retirements and
    # conflict sidecars. A late invalid destination must not leave a partial update.
    targets = {relpath: project_path(root, relpath) for relpath in sorted(templates)}
    retired_paths = {relpath: project_path(root, relpath) for relpath in sorted(set(retired))}
    result: dict[str, list[str]] = {
        "created": [],
        "updated": [],
        "conflicts": [],
        "new_copies": [],
        "identical": [],
        "removed": [],
        "obsolete_kept": [],
    }
    writes: list[tuple[Path, str]] = []
    removals: list[tuple[str, Path]] = []

    for relpath, target in targets.items():
        content = templates[relpath]
        status = _classify_target(target, next_manifest, relpath, content)

        if status == "identical":
            result["identical"].append(relpath)
            next_manifest[relpath] = hash_text(content)
            continue

        write = status == "new" or mode == MODE_FORCE
        if status == "outdated":
            write = mode in (MODE_SAFE, MODE_FORCE)

        if write:
            writes.append((target, content))
            next_manifest[relpath] = hash_text(content)
            result["created" if status == "new" else "updated"].append(relpath)
        elif mode == MODE_CREATE_NEW:
            new_relpath = f"{relpath}.new"
            new_target = project_path(root, new_relpath)
            new_status = _classify_target(new_target, next_manifest, new_relpath, content)
            if new_status == "modified":
                result["conflicts"].append(new_relpath)
                continue
            if new_status == "identical":
                result["identical"].append(new_relpath)
                continue
            writes.append((new_target, content))
            # Recorded like any other file Vine wrote, so `vine uninstall` deletes
            # it (or reports it) instead of leaving the .new copy behind forever.
            next_manifest[new_relpath] = hash_text(content)
            result["new_copies"].append(new_relpath)
        else:
            result["conflicts"].append(relpath)

    # Retired templates: paths Vine shipped in an earlier version and no longer writes.
    # An unedited one is Vine's to delete; an edited one has become the user's file and
    # is kept even under --force, so a removal can never destroy user content.
    #
    # A legacy filename alone is not ownership evidence. Keep unknown copies and
    # retain the original hash of edited copies so repeated updates stay safe.
    if retired_paths and mode != MODE_SKIP_ALL:
        for relpath, target in retired_paths.items():
            recorded = next_manifest.get(relpath)
            if not target.exists():
                next_manifest.pop(relpath, None)
                continue
            if recorded is None or local_hash(target) != recorded:
                result["obsolete_kept"].append(relpath)
                continue
            removals.append((relpath, target))
            result["removed"].append(relpath)

    return SyncPlan(result=result, manifest=next_manifest, writes=writes, removals=removals)


def apply_sync(root: Path, plan: SyncPlan) -> dict[str, list[str]]:
    """Execute a pre-validated sync plan and persist the updated manifest."""
    for target, content in plan.writes:
        write_text_atomic(target, content)
    for relpath, target in plan.removals:
        try:
            target.unlink()
        except OSError:
            plan.result["removed"].remove(relpath)
            continue
        _prune_empty_parents(root, target.parent)
        plan.manifest.pop(relpath, None)
    save_manifest(root, plan.manifest)
    return plan.result


def sync(
    root: Path,
    templates: dict[str, str],
    mode: str = MODE_SAFE,
    dry_run: bool = False,
    retired: Sequence[str] = (),
) -> dict[str, list[str]]:
    """Bring managed files in line with `templates`.

    Always returns the same shape so callers can report honestly: created / updated /
    conflicts (untouched user edits) / new_copies / identical, plus removed and
    obsolete_kept for paths named in `retired` that Vine used to ship.
    """
    plan = plan_sync(root, templates, mode=mode, retired=retired)
    if dry_run:
        return plan.result
    return apply_sync(root, plan)


def plan_uninstall(root: Path) -> dict[str, list[str]]:
    """Split recorded files into safe-to-delete and user-modified (never delete)."""
    _require_readable_manifest(root)
    manifest = load_manifest(root)
    plan: dict[str, list[str]] = {"managed": [], "modified": []}

    for relpath, recorded in sorted(manifest.items()):
        target = project_path(root, relpath)
        if not target.exists():
            continue
        if local_hash(target) == recorded:
            plan["managed"].append(relpath)
        else:
            plan["modified"].append(relpath)

    return plan


def apply_uninstall(root: Path) -> tuple[list[str], list[str]]:
    """Delete unmodified managed files. Returns (deleted, kept-because-modified)."""
    plan = plan_uninstall(root)
    deleted: list[str] = []
    for relpath in plan["managed"]:
        target = project_path(root, relpath)
        try:
            target.unlink()
        except OSError:
            continue
        deleted.append(relpath)
        _prune_empty_parents(root, target.parent)
    return deleted, plan["modified"]


def _prune_empty_parents(root: Path, directory: Path) -> None:
    """Remove directories this uninstall emptied, stopping at the project root."""
    root = root.resolve()
    while directory != root and (root / ".vine") != directory:
        # Never touch .vine itself or anything above the project root.
        if root not in directory.parents or directory.name in (".git", ""):
            return
        try:
            project_path(root, directory.relative_to(root).as_posix())
            directory.rmdir()
        except (OSError, RuntimeError):
            return
        directory = directory.parent
