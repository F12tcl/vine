"""Install, refresh and remove the files Vine adds to a project.

`install_hooks` is the single write path behind `vine init`, `vine add` and
`vine update`, so all three behave the same way and none of them can overwrite a
file the user has edited. Existing settings files are merged into, never replaced.
"""

from __future__ import annotations

import contextlib
import shutil
from collections.abc import Sequence
from pathlib import Path
from typing import Literal

from vine.assets import agents_md, read_asset
from vine.assets.hooks.runtime import project_lock, write_text_atomic
from vine.core import (
    CONFIG_FILE,
    PACKAGE_PATH_FILE,
    VERSION_FILE,
    VINE_DIR,
    VineProject,
)
from vine.managed import (
    HASHES_FILE,
    MODE_CREATE_NEW,
    MODE_FORCE,
    MODE_SAFE,
    MODE_SKIP_ALL,
    apply_sync,
    apply_uninstall,
    hash_text,
    load_manifest,
    plan_sync,
    plan_uninstall,
    project_path,
)
from vine.platforms import (
    AGENTS_FILE,
    CLAUDE_FILE,
    CLAUDE_IMPORT,
    PLATFORMS,
    RETIRED_MERGED_FILES,
    SUPPORTED_PLATFORMS,
    apply_merged_plan,
    apply_retired_merged_plan,
    detect_platforms,
    managed_templates,
    marker_present,
    merged_surfaces_with_vine_hooks,
    plan_merged_surfaces,
    plan_retired_merged_surfaces,
    remove_merged_surfaces,
    retired_templates,
    select_platforms,
)

__all__ = [
    "SUPPORTED_PLATFORMS",
    "install_hooks",
    "uninstall_hooks",
    "platform_report",
    "write_package_path",
]

MODES = (MODE_SAFE, MODE_FORCE, MODE_SKIP_ALL, MODE_CREATE_NEW)


def _read_text(path: Path) -> str | None:
    """File text, or None when it is missing or not decodable as UTF-8."""
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def write_package_path(project_root: Path) -> None:
    """Locate the CLI for copied Pi lifecycle commands; context works without this pointer."""
    package_root = Path(__file__).resolve().parents[1]
    path = project_path(project_root, f"{VINE_DIR}/{PACKAGE_PATH_FILE}")
    with contextlib.suppress(OSError):
        write_text_atomic(path, str(package_root))


def _preflight_install_paths(
    project_root: Path,
    selected: Sequence[str],
    retired: Sequence[str],
) -> dict[str, str]:
    """Validate installation boundaries before creating a lock file or mutating state."""
    base_templates = managed_templates(project_root, selected, manifest={})
    merged_paths = [
        relpath for name in selected for relpath in PLATFORMS[name].merged_files
    ]
    for relpath in (
        AGENTS_FILE,
        CLAUDE_FILE,
        HASHES_FILE,
        f"{VINE_DIR}/{PACKAGE_PATH_FILE}",
        *base_templates,
        *retired,
        *merged_paths,
        *RETIRED_MERGED_FILES,
    ):
        project_path(project_root, relpath)
    return base_templates


def install_hooks(
    project_root: Path,
    platforms: Sequence[str] | None = None,
    mode: str = MODE_SAFE,
    dry_run: bool = False,
    *,
    operation: Literal["configure", "update"] | None = None,
    portable: bool | None = None,
) -> dict:
    """Bring a project's platform files in line with the shipped assets.

    CLI operations also persist the version and, when configuring, the platform union.
    Returns: platforms, merged, pending_merged, skipped_merged, plus the results of
    the managed-file sync (created / updated / conflicts / new_copies / identical).
    """
    if mode not in MODES:
        raise ValueError(f"Unknown mode {mode!r}; expected one of {MODES}")

    project = VineProject(project_root)
    project_root = project.root_dir
    if operation:
        # A configuration write must never be based on a config it could not read:
        # replacing a damaged file silently resets the user's recorded choices.
        project.read_config()

    def selection() -> list[str]:
        requested = project.get_config().get("platforms") if operation == "update" else platforms
        return select_platforms(project_root, requested)

    selected = selection()
    retired = retired_templates()
    templates = _preflight_install_paths(project_root, selected, retired)
    if operation:
        for relpath in (f"{VINE_DIR}/{CONFIG_FILE}", f"{VINE_DIR}/{VERSION_FILE}", ".gitignore"):
            project_path(project_root, relpath)

    lock = contextlib.nullcontext() if dry_run else project_lock(
        project.vine_dir, require_state=bool(operation) or project.vine_dir.is_dir(),
    )
    with lock:
        if not dry_run:
            current = selection()
            if current != selected:
                selected = current
                templates = _preflight_install_paths(project_root, selected, retired)
        result: dict = {
            "platforms": selected,
            "merged": [],
            "retired_merged": [],
            "pending_merged": [],
            "skipped_merged": [],
            "notices": [],
        }

        manifest = load_manifest(project_root)

        agents_md_path = project_path(project_root, AGENTS_FILE)
        if AGENTS_FILE in manifest or not agents_md_path.exists():
            templates[AGENTS_FILE] = agents_md()
        elif agents_md_path.is_file() and not marker_present(
            project_root, PLATFORMS["antigravity"]
        ):
            result["notices"].append(
                f"{AGENTS_FILE} already exists, so Vine's guidelines were not installed. "
                f"Append them yourself from vine/assets/{AGENTS_FILE} if you want them."
            )

        # A CLAUDE.md that does not import AGENTS.md hides every rule Vine ships from Claude Code.
        # Vine will not edit a file the user owns, so it reports the problem instead.
        claude_md_path = project_path(project_root, CLAUDE_FILE)
        existing_claude_md = _read_text(claude_md_path) if claude_md_path.is_file() else None
        if "claude" in selected:
            if existing_claude_md is not None and CLAUDE_IMPORT not in existing_claude_md:
                result["notices"].append(
                    f"{CLAUDE_FILE} exists and does not import {AGENTS_FILE}, so Claude Code ignores "
                    f"Vine's guidelines. Add a line reading '{CLAUDE_IMPORT}' to it."
                )
            if CLAUDE_FILE not in templates and (
                not claude_md_path.exists()
                or (
                    CLAUDE_FILE in manifest
                    and existing_claude_md is not None
                    and hash_text(existing_claude_md) == manifest[CLAUDE_FILE]
                )
            ):
                templates[CLAUDE_FILE] = read_asset(CLAUDE_FILE)

        # Preflight every destination before writing any of them. In particular, a
        # linked skill directory must not be discovered after settings were changed.
        use_portable = bool(project.get_config().get("portable_hooks", False)) if portable is None else portable
        sync_plan = plan_sync(project_root, templates, mode=mode, retired=retired, manifest=manifest)
        pending, result["skipped_merged"], merged_writes = plan_merged_surfaces(
            project_root, selected, portable=use_portable
        )
        result["retired_merged"], retired_updates = plan_retired_merged_surfaces(project_root)
        result.update(sync_plan.result)
        if dry_run:
            result["pending_merged"] = pending
            return result

        apply_merged_plan(merged_writes)
        result["merged"] = pending
        apply_retired_merged_plan(retired_updates)
        result.update(apply_sync(project_root, sync_plan))
        write_package_path(project_root)
        if operation == "configure":
            cfg = project.get_config()
            updates: dict = {"platforms": sorted(set(cfg.get("platforms", [])) | set(selected))}
            if portable is not None:
                updates["portable_hooks"] = portable
            project.update_config(updates)
        elif operation == "update" and portable is not None:
            project.update_config({"portable_hooks": portable})
        if operation:
            project.ensure_gitignore()
            project.write_version()
        return result


def _uninstall_plan(project_root: Path, keep_state: bool) -> dict:
    state = project_path(project_root, VINE_DIR)
    plan = plan_uninstall(project_root)
    merged = merged_surfaces_with_vine_hooks(project_root)

    result = {
        "deleted": plan["managed"],
        "merged": merged,
        "modified": plan["modified"],
        "state_removed": False,
        "state_preserved": any(path.startswith(f"{VINE_DIR}/") for path in plan["modified"]),
        "state_dir": ".vine",
    }
    remove_state = not keep_state and not result["state_preserved"] and state.exists()
    result["state_removed"] = remove_state
    if remove_state:
        # Validate before rmtree can recurse into links or a nested project, and
        # before removing any managed files outside state.
        pending = [state]
        while pending:
            for path in pending.pop().iterdir():
                project_path(project_root, path.relative_to(project_root).as_posix())
                if path.is_dir():
                    pending.append(path)

    return result


def uninstall_hooks(
    project_root: Path,
    keep_state: bool = False,
    dry_run: bool = False,
) -> dict:
    """Remove unedited managed files; retain state containing protected edits."""
    project_root = project_root.resolve()
    result = _uninstall_plan(project_root, keep_state)
    if dry_run:
        return result

    with project_lock(project_root / VINE_DIR, require_state=False):
        result = _uninstall_plan(project_root, keep_state)
        remove_state = result["state_removed"]
        result["state_removed"] = False
        result["deleted"], result["modified"] = apply_uninstall(project_root)
        remove_merged_surfaces(project_root)

        # Recheck the protected set returned by apply_uninstall as well as the preview.
        result["state_preserved"] = any(path.startswith(f"{VINE_DIR}/") for path in result["modified"])

        if remove_state and not result["state_preserved"]:
            try:
                shutil.rmtree(project_path(project_root, VINE_DIR))
            except OSError:
                # Already gone, or not removable on this platform: report the truth.
                pass
            else:
                result["state_removed"] = True

    return result


def platform_report(project_root: Path, configured: Sequence[str] | None = None) -> list[dict]:
    """One row per *configured* platform: what it owns, and whether that exists yet."""
    configured_names = set(configured or [])
    present = set(detect_platforms(project_root))
    rows = []
    for name, spec in PLATFORMS.items():
        # A shared marker file (AGENTS.md) must never claim a platform is set up.
        is_configured = (
            name in configured_names or (name in present and spec.detectable)
        )
        if not is_configured:
            continue
        rows.append(
            {
                "id": name,
                "name": spec.display,
                "configured": True,
                "files_present": marker_present(project_root, spec),
                "marker": spec.marker,
                "merged_files": list(spec.merged_files),
            }
        )
    return rows
