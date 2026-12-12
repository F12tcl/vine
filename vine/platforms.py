"""Platform adapters: what each AI coding agent needs, and how to write it safely.

Two kinds of file:

* **Managed files** — Vine owns the whole file (hook scripts, skills, the Pi extension).
  They are recorded in the manifest, so `vine update` can refresh them and
  `vine uninstall` can delete them.
* **Merged files** — shared JSON settings the user also owns (`.claude/settings.json`,
  `.codex/hooks.json`). Vine only ever adds or removes its own hook entries, identified
  by a direct Python invocation of a registered hook script. Everything else is left exactly
  as it was.

`AGENTS.md` is written when absent and refreshed by `vine update` when owned by the
manifest (unedited copies update cleanly, edited copies report a conflict); a pre-existing
user file is reported and left untouched rather than clobbered. It is also all Antigravity
needs besides skills, since Antigravity reads `.agents/skills/` natively (see `SKILL_ROOTS`).
"""

from __future__ import annotations

import json
import os
import re
import shlex
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath

from .assets import (
    HOOK_SCRIPT_NAMES,
    agents_md,
    hook_script,
    read_asset,
    skill_resources,
    skill_texts,
)
from .assets.hooks.runtime import write_text_atomic
from .managed import load_manifest, local_hash, project_path

_HOOKS = (
    ("SessionStart", ".vine/hooks/session_start.py", 10),
    ("UserPromptSubmit", ".vine/hooks/prompt_submit.py", 5),
)
_HOOK_PATHS = tuple(script for _, script, _ in _HOOKS)
AGENTS_FILE = "AGENTS.md"
# Claude Code reads CLAUDE.md and only falls back to AGENTS.md when there is no CLAUDE.md in
# the working directory or in any directory above it (v2.1.277+, `claude-md-or-agents-md`).
# In a repo that already has a CLAUDE.md, every rule Vine ships in AGENTS.md is invisible, so
# Vine leaves a one-line import behind - and never touches a CLAUDE.md that already exists.
CLAUDE_FILE = "CLAUDE.md"
CLAUDE_IMPORT = "@AGENTS.md"
# The one neutral layer: a copy every agent can read (agentskills.io layout). Vine
# deliberately does not also write a bare top-level `skills/` directory — none of the
# supported platforms reads it, so it would only add another copy to every project.
# Read natively by Codex CLI, Pi Agent and Antigravity; see `PLATFORMS` below for the
# per-platform citations. `managed.sync` removes the retired copies.
SKILL_ROOTS = (".agents/skills",)


@dataclass(frozen=True)
class Platform:
    """Where one platform's files live."""

    name: str
    display: str
    marker: str
    merged_files: tuple[str, ...] = ()
    # An *extra* skills directory for platforms that do not read the neutral layer. Empty
    # for every platform that reads `SKILL_ROOTS` itself: a second copy is not merely
    # wasteful, it can shadow the neutral layer (Pi keeps the first skill it finds).
    skill_dir: str = ""
    # False when the marker is a shared file (AGENTS.md): its presence proves
    # nothing, so detection must rely on .vine/config.json instead.
    detectable: bool = True
    # Text that must appear in `marker` for it to count as installed by Vine.
    marker_content: str = ""


# Display order is also the `vine init --all` order.
#
# `skill_dir` is set only when a platform does NOT read the neutral layer, because a
# duplicate is not harmless: Pi scans both `.pi/skills/` and `.agents/skills/`, and on a
# name collision it keeps the first it found and warns, so the neutral copy was silently
# skipped.
#   Claude Code  `.claude/skills/` only; native `.agents/skills` support is still an open
#                feature request, so it is the one platform that needs its own copy.
#   Codex CLI    scans `.agents/skills` from the working directory up to the repository
#                root, plus `~/.agents/skills`; `.codex/skills` is not a documented path.
#   Pi Agent     reads `.pi/skills/` and `.agents/skills/`.
#   Antigravity  `.agents/skills/` is its default workspace skills path.
PLATFORMS: dict[str, Platform] = {
    "claude": Platform(
        "claude", "Claude Code", ".claude/settings.json", (".claude/settings.json",), ".claude/skills"
    ),
    "codex": Platform("codex", "Codex CLI", ".codex/hooks.json", (".codex/hooks.json",)),
    "pi": Platform("pi", "Pi Agent", ".pi/extensions/vine.js"),
    "antigravity": Platform(
        "antigravity",
        "Antigravity",
        AGENTS_FILE,
        # AGENTS.md is shared with Codex and the user, so its existence proves nothing.
        detectable=False,
        marker_content="AI Agent Guidelines (Vine Harness)",
    ),
}

SUPPORTED_PLATFORMS: tuple[str, ...] = tuple(PLATFORMS)

# Written by default when a project has no platform directories yet: with no signal from
# the repository, wiring every supported agent is the only guess that cannot be wrong,
# and `vine uninstall` removes all of it again.
DEFAULT_PLATFORMS: tuple[str, ...] = tuple(PLATFORMS)


def resolve_python_command(*, portable: bool = False) -> str:
    """Interpreter used in generated hook commands.

    By default, prefer the interpreter running the CLI because it is guaranteed to
    exist. When `portable=True`, emit a bare `python3`/`python` name so shared
    hook settings stay portable across machines and virtual environments.

    Returned bare, never quoted: it is the exec-form `command`, so it is spawned
    directly and quoting would make the quotes part of the filename. An absolute
    path containing spaces is one valid executable there. Forward slashes keep it
    working in Git Bash too, where backslashes are escapes.
    """
    if portable:
        return "python" if os.name == "nt" else "python3"
    exe = sys.executable or ("python" if os.name == "nt" else "python3")
    if os.name == "nt":
        exe = exe.replace("\\", "/")
    return exe


_PS_SINGLE_QUOTES = str.maketrans({quote: quote * 2 for quote in "'\u2018\u2019\u201a\u201b"})


def _ps_quote(value: str) -> str:
    """Quote a literal argument for PowerShell (ASCII and Unicode single quotes doubled)."""
    return "'" + value.translate(_PS_SINGLE_QUOTES) + "'"


def hook_events(project_root: Path, platform: str, *, portable: bool = False) -> dict[str, list[dict]]:
    """Claude accepts exec arguments; Codex requires a complete shell command.

    Codex has no CLAUDE_PROJECT_DIR substitution. By default its scripts are resolved
    at install time so a hook runs from any subdirectory. `portable=True` keeps the
    committed settings machine-independent instead: PATH python plus a resolver that
    finds `.vine/hooks/` by walking up from the working directory.
    """
    python = resolve_python_command(portable=portable)
    events = {}
    for event, script, timeout in _HOOKS:
        hook = {"type": "command", "timeout": timeout}
        if platform == "codex":
            if portable:
                code = _inline_hook_command(script)
                hook["command"] = shlex.join(["python3", "-c", code])
                hook["commandWindows"] = f"& {_ps_quote('python')} {_ps_quote('-c')} {_ps_quote(code)}"
            else:
                script_path = (project_root.resolve() / script).as_posix()
                hook["command"] = shlex.join([python, script_path])
                if os.name == "nt":
                    # Codex runs Windows hook commands via PowerShell (-NoProfile -Command),
                    # where quoted executables need `&` and single quotes block `$`/backtick expansion.
                    # Pre-PowerShell Codex builds and cmd.exe /C fallbacks are not supported by this syntax.
                    hook["commandWindows"] = f"& {_ps_quote(python)} {_ps_quote(script_path)}"
        else:
            hook.update(command=python, args=[f"${{CLAUDE_PROJECT_DIR}}/{script}"])
        group: dict[str, object] = {"hooks": [hook]}
        if event == "SessionStart":
            group["matcher"] = "startup|resume|clear|compact"
        events[event] = [group]
    return events


def _inline_hook_command(script: str) -> str:
    """A PATH-python command that locates `script` from any project subdirectory.

    Codex runs a hook command in the session's working directory, so a bare
    repo-relative path breaks inside a subdirectory. This resolver walks up to the
    project instead, which keeps the committed settings machine-independent.
    """
    hooks = script.rpartition("/")[0]
    name = script.rpartition("/")[2]
    return (
        "import runpy,sys;from pathlib import Path;"
        f"d=next((p for p in (Path.cwd(),*Path.cwd().parents) if (p/'{hooks}/{name}').is_file()),None);"
        f"d or sys.exit('vine: no {script} above '+str(Path.cwd()));"
        f"sys.path.insert(0,str(d/'{hooks}'));"
        f"runpy.run_path(str(d/'{script}'),run_name='__main__')"
    )


def _inline_hook(argv: Sequence[str]) -> str | None:
    """The hook script a `python -c` resolver targets, when this is one."""
    if len(argv) != 3 or argv[1] != "-c" or "runpy.run_path(" not in argv[2]:
        return None
    return next((script for script in _HOOK_PATHS if script in argv[2]), None)


def _inline_runs_hook(argv: Sequence[str]) -> bool:
    script = _inline_hook(argv)
    return script is not None and _runs_hook(argv[0], script)


def _runs_hook(executable: object, script: object) -> bool:
    if not isinstance(executable, str) or not isinstance(script, str):
        return False
    exe = PureWindowsPath(executable)
    if executable != resolve_python_command() and not (
        (exe.root or executable == exe.name)
        and re.fullmatch(r"python(?:\d+(?:\.\d+)*)?(?:\.exe)?", exe.name, re.IGNORECASE)
    ):
        return False
    path = script.replace("\\", "/")
    if PureWindowsPath(path).root:
        return any(path.endswith("/" + rel) for rel in _HOOK_PATHS)
    return path.removeprefix("${CLAUDE_PROJECT_DIR}/") in _HOOK_PATHS


def _shell_runs_hook(text: object, *, windows: bool = False) -> bool:
    if not isinstance(text, str):
        return False
    if windows and text.startswith("& "):
        # The PowerShell emitter doubles literal single quotes (including smart quotes).
        words = re.findall(r"'((?:[^']|'')*)'", text)
        if not words:
            return False
        unescaped = [re.sub(r"(['\u2018-\u201b])\1", r"\1", word) for word in words]
        if text != "& " + " ".join(_ps_quote(word) for word in unescaped):
            return False
        return _runs_hook(*unescaped) if len(unescaped) == 2 else _inline_runs_hook(unescaped)

    # Early releases used native interpreter paths and a relative script. Codex also
    # shipped a Windows override with double-quoted paths. Backslashes are literal here.
    if windows or text.rpartition(" ")[2] in _HOOK_PATHS:
        word = r'(?:"([^"]+)"|([^\s"&|;<>`$()]+))'
        pair = re.fullmatch(f"{word} {word}", text)
        if not pair:
            return False
        exe, bare_exe, script, bare_script = pair.groups()
        return _runs_hook(exe or bare_exe, script or bare_script)

    # POSIX Codex uses shlex.join. Round-trip so shell operators attached to a
    # path cannot disguise a compound user command as two literal arguments.
    try:
        argv = shlex.split(text)
    except ValueError:  # Malformed user command: leave it alone.
        return False
    if len(argv) != 2 and not _inline_hook(argv):
        return False
    return shlex.join(argv) == text and (_runs_hook(*argv) if len(argv) == 2 else _inline_runs_hook(argv))


def _is_vine_command(command: object) -> bool:
    """Match a direct registered invocation, not another handler using its path as data."""
    if not isinstance(command, dict) or command.get("type", "command") != "command":
        return False
    if "args" in command:
        args = command["args"]
        return ("commandWindows" not in command and isinstance(args, list) and len(args) == 1
                and _runs_hook(command.get("command"), args[0]))
    if "commandWindows" in command:
        # Removing this handler removes both variants, including a user's override.
        if not _shell_runs_hook(command["commandWindows"], windows=True):
            return False
        if "command" not in command:
            return True
    return _shell_runs_hook(command.get("command"))


def is_vine_hook_entry(entry: object) -> bool:
    """Whether a group contains any Vine command (not ownership of the group)."""
    return (isinstance(entry, dict) and isinstance(entry.get("hooks"), list)
            and any(_is_vine_command(command) for command in entry["hooks"]))


def _without_vine_commands(entries: list) -> list:
    kept = []
    for entry in entries:
        if not is_vine_hook_entry(entry):
            kept.append(entry)
            continue
        commands = [command for command in entry["hooks"] if not _is_vine_command(command)]
        if commands:
            kept.append({**entry, "hooks": commands})
    return kept


def _read_json_object(path: Path) -> dict | None:
    """Parse a JSON object, or None when the file is missing, broken, or not an object."""
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _write_json(path: Path, data: dict) -> None:
    write_text_atomic(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def _merge_hook_data(data: dict, events: dict[str, list[dict]]) -> list[str]:
    changed: list[str] = []
    hooks = data.get("hooks")
    if not isinstance(hooks, dict):
        hooks = {}
        data["hooks"] = hooks

    for event, entries in events.items():
        current = hooks.get(event)
        current = current if isinstance(current, list) else []
        merged = _without_vine_commands(current) + entries
        if merged != current:
            hooks[event] = merged
            changed.append(event)
    return changed


def _remove_hook_data(data: dict) -> list[str]:
    removed: list[str] = []
    hooks = data.get("hooks")
    if isinstance(hooks, dict):
        for event in list(hooks):
            current = hooks[event]
            if not isinstance(current, list):
                continue
            kept = _without_vine_commands(current)
            if kept == current:
                continue
            removed.append(event)
            if kept:
                hooks[event] = kept
            else:
                del hooks[event]
        if not hooks:
            data.pop("hooks", None)
    return removed


def merge_hook_events(path: Path, events: dict[str, list[dict]], dry_run: bool = False) -> list[str]:
    """Add Vine's hook groups to a settings file, keeping every other entry.

    Returns the event names that changed. A file Vine cannot parse is left alone.
    With `dry_run`, the changes are computed but nothing is written, so a preview
    can report the same files the real run would touch.
    """
    data = _read_json_object(path)
    if data is None:
        return []

    changed = _merge_hook_data(data, events)
    if changed and not dry_run:
        _write_json(path, data)
    return changed


def remove_hook_events(path: Path, dry_run: bool = False) -> list[str]:
    """Remove only Vine commands. Delete the file when nothing else is left."""
    data = _read_json_object(path)
    if data is None or not data:
        return []

    removed = _remove_hook_data(data)
    if not removed or dry_run:
        return removed
    if data:
        _write_json(path, data)
    else:
        path.unlink()
    return removed


def marker_present(root: Path, spec: Platform) -> bool:
    """Is this platform's entry file there *and* ours? Shared files can pre-date Vine."""
    target = project_path(root, spec.marker)
    if not target.is_file():
        return False
    if not spec.marker_content:
        return True
    try:
        return spec.marker_content in target.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False


def detect_platforms(root: Path) -> list[str]:
    """Platforms whose own marker file exists on disk, in display order."""
    return [
        name
        for name, spec in PLATFORMS.items()
        if spec.detectable and project_path(root, spec.marker).exists()
    ]


def normalize_platforms(names: Sequence[str] | None) -> list[str]:
    """Filter a user-supplied platform list to known names, in display order."""
    if not names:
        return []
    requested = {str(name).strip().lower() for name in names}
    if "all" in requested:
        return list(SUPPORTED_PLATFORMS)
    return [name for name in PLATFORMS if name in requested]


def select_platforms(root: Path, requested: Sequence[str] | None = None) -> list[str]:
    """Requested platforms, else what is already on disk, else the default set."""
    return normalize_platforms(requested) or detect_platforms(root) or list(DEFAULT_PLATFORMS)


def managed_templates(
    root: Path,
    platforms: Sequence[str],
    manifest: Mapping[str, str] | None = None,
) -> dict[str, str]:
    """Every managed file Vine would write, as POSIX relpath -> exact content."""
    files: dict[str, str] = {
        f".vine/hooks/{name}.py": hook_script(name) for name in HOOK_SCRIPT_NAMES
    }

    skills = skill_resources()
    skill_roots: set[str] = set(SKILL_ROOTS)
    for name in platforms:
        skill_dir = PLATFORMS[name].skill_dir if name in PLATFORMS else ""
        if skill_dir:
            skill_roots.add(skill_dir)
    for skill_root in sorted(skill_roots):
        for relpath, content in skills.items():
            files[f"{skill_root}/{relpath}"] = content

    recorded = load_manifest(root) if manifest is None else manifest

    # Refresh Vine-owned AGENTS.md via normal conflict tracking; never claim a pre-existing user file.
    agents_path = project_path(root, AGENTS_FILE)
    if not agents_path.exists() or AGENTS_FILE in recorded:
        files[AGENTS_FILE] = agents_md()

    # Refresh unedited Vine-owned CLAUDE.md; leave user-customized CLAUDE.md out of conflict reporting.
    if "claude" in platforms:
        claude_path = project_path(root, CLAUDE_FILE)
        if not claude_path.exists() or (
            CLAUDE_FILE in recorded and local_hash(claude_path) == recorded[CLAUDE_FILE]
        ):
            files[CLAUDE_FILE] = read_asset(CLAUDE_FILE)

    if "pi" in platforms:
        files[".pi/extensions/vine.js"] = read_asset("pi-extension.js")

    return files


# Settings files belonging to platforms Vine dropped. They are *merged* files, so they
# cannot go in `retired_templates` — deleting `.opencode/hooks.json` would take the
# user's own hooks with it. Vine's entries are stripped out of them instead.
RETIRED_MERGED_FILES: tuple[str, ...] = (".opencode/hooks.json",)


# Platform skill directories Vine used to mirror every skill into. Those hosts read
# `.agents/skills` natively, so the mirrors were redundant — and on Pi they shadowed the
# neutral layer instead of helping.
RETIRED_SKILL_ROOTS: tuple[str, ...] = (".codex/skills", ".pi/skills")


def retired_templates() -> tuple[str, ...]:
    """Paths Vine shipped in an earlier version and no longer writes.

    Retiring a path has to be declared here explicitly. The shipped template set is
    conditional (`AGENTS.md` is only in it while the file does not exist yet), so
    `managed.sync` must never infer a removal from "not in templates".

    Only wholly-owned files belong here. Emptied parent directories
    (`.cursor/rules/`) are left behind, which is harmless and not worth a recursive
    delete.
    """
    return (
        *(".cursor/rules/vine.mdc",),
        *(
            f"{root}/{name}/SKILL.md"
            for root in RETIRED_SKILL_ROOTS
            for name in skill_texts()
        ),
        *(f"skills/{name}/SKILL.md" for name in skill_texts()),
    )


def plan_merged_surfaces(
    root: Path, platforms: Sequence[str], *, portable: bool = False
) -> tuple[list[str], list[tuple[str, str]], list[tuple[Path, dict]]]:
    """Validate and compute hook merges for each platform's settings file in one read."""
    touched: list[str] = []
    skipped: list[tuple[str, str]] = []
    writes: list[tuple[Path, dict]] = []
    paths = {relpath: project_path(root, relpath)
             for name in platforms for relpath in PLATFORMS[name].merged_files}
    loaded: dict[str, dict | None] = {}

    for name in platforms:
        for relpath in PLATFORMS[name].merged_files:
            path = paths[relpath]
            if relpath not in loaded:
                loaded[relpath] = _read_json_object(path)
            data = loaded[relpath]
            if data is None:
                skipped.append((relpath, "not a JSON object - left untouched"))
                continue
            if _merge_hook_data(data, hook_events(root, name, portable=portable)) and relpath not in touched:
                touched.append(relpath)
                writes.append((path, data))

    return touched, skipped, writes


def apply_merged_plan(writes: Sequence[tuple[Path, dict]]) -> None:
    """Persist pre-planned merged settings writes."""
    for path, data in writes:
        _write_json(path, data)


def apply_merged_surfaces(
    root: Path, platforms: Sequence[str], dry_run: bool = False
) -> tuple[list[str], list[tuple[str, str]]]:
    """Merge Vine's hooks into each platform's settings file.

    Returns (touched relpaths, [(relpath, reason)] for files deliberately left alone).
    With `dry_run`, reports the files a real run would touch and writes nothing.
    """
    touched, skipped, writes = plan_merged_surfaces(root, platforms)
    if not dry_run:
        apply_merged_plan(writes)
    return touched, skipped


def merged_surfaces_with_vine_hooks(root: Path) -> list[str]:
    """Settings files that currently hold Vine hook entries (read-only)."""
    found: list[str] = []
    for relpath in _all_merged_relpaths():
        if find_vine_hook_events(project_path(root, relpath)):
            found.append(relpath)
    return found


def _all_merged_relpaths() -> list[str]:
    """Every settings file Vine knows about, live platforms first, then retired ones."""
    live = [relpath for spec in PLATFORMS.values() for relpath in spec.merged_files]
    return [*live, *RETIRED_MERGED_FILES]


def find_vine_hook_events(path: Path) -> list[str]:
    """Event names in this settings file that hold Vine hook entries."""
    data = _read_json_object(path)
    if not data:
        return []
    hooks = data.get("hooks")
    if not isinstance(hooks, dict):
        return []
    return [
        event
        for event, entries in hooks.items()
        if isinstance(entries, list) and any(is_vine_hook_entry(entry) for entry in entries)
    ]


def remove_merged_surfaces(root: Path) -> list[str]:
    """Strip Vine's hook entries from every known settings file. Ignores platforms."""
    touched: list[str] = []
    paths = {relpath: project_path(root, relpath) for relpath in _all_merged_relpaths()}
    for relpath, path in paths.items():
        if remove_hook_events(path):
            touched.append(relpath)
    return touched


def plan_retired_merged_surfaces(root: Path) -> tuple[list[str], list[tuple[Path, dict | None]]]:
    """Validate and compute Vine hook removals from retired platform settings files."""
    touched: list[str] = []
    updates: list[tuple[Path, dict | None]] = []
    paths = {relpath: project_path(root, relpath) for relpath in RETIRED_MERGED_FILES}
    for relpath, path in paths.items():
        data = _read_json_object(path)
        if data is None or not data:
            continue
        if _remove_hook_data(data):
            touched.append(relpath)
            updates.append((path, data or None))
    return touched, updates


def apply_retired_merged_plan(updates: Sequence[tuple[Path, dict | None]]) -> None:
    """Persist pre-planned removals from retired settings files."""
    for path, data in updates:
        if data:
            _write_json(path, data)
        else:
            path.unlink()


def remove_retired_merged_surfaces(root: Path, dry_run: bool = False) -> list[str]:
    """Strip Vine's entries from settings files of platforms it no longer supports.

    Only Vine's own entries go: a user's hooks in the same file are kept, and the file
    is deleted only once nothing else is left in it.
    """
    touched, updates = plan_retired_merged_surfaces(root)
    if not dry_run:
        apply_retired_merged_plan(updates)
    return touched
