"""Unit tests for platform adapters and the settings-file merge."""

import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from vine.platforms import (
    DEFAULT_PLATFORMS,
    PLATFORMS,
    RETIRED_MERGED_FILES,
    SUPPORTED_PLATFORMS,
    detect_platforms,
    find_vine_hook_events,
    hook_events,
    managed_templates,
    merge_hook_events,
    normalize_platforms,
    remove_hook_events,
    resolve_python_command,
    retired_templates,
    select_platforms,
)

PACKAGE_HOOKS = Path(__file__).resolve().parent.parent / "vine" / "assets" / "hooks"


class TestPlatformSelection(unittest.TestCase):
    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_supported_platforms_all_have_a_marker(self):
        self.assertEqual(set(SUPPORTED_PLATFORMS), set(PLATFORMS))
        for spec in PLATFORMS.values():
            self.assertTrue(spec.marker)
            self.assertTrue(spec.display)

    def test_normalize_platforms(self):
        self.assertEqual(normalize_platforms(["pi", "claude"]), ["claude", "pi"])
        self.assertEqual(normalize_platforms(["all"]), list(SUPPORTED_PLATFORMS))
        self.assertEqual(normalize_platforms(["nope"]), [])
        self.assertEqual(normalize_platforms(None), [])
        self.assertEqual(normalize_platforms([" PI "]), ["pi"])
        # Dropped platforms are not silently accepted back in.
        self.assertEqual(normalize_platforms(["cursor", "opencode", "gemini"]), [])

    def test_select_platforms_prefers_request_then_disk_then_default(self):
        self.assertEqual(select_platforms(self.temp_dir, ["antigravity"]), ["antigravity"])
        self.assertEqual(select_platforms(self.temp_dir), list(DEFAULT_PLATFORMS))

        (self.temp_dir / ".pi" / "extensions").mkdir(parents=True)
        (self.temp_dir / ".pi" / "extensions" / "vine.js").write_text("x", encoding="utf-8")
        self.assertEqual(select_platforms(self.temp_dir), ["pi"])

    def test_detect_platforms_reads_markers(self):
        self.assertEqual(detect_platforms(self.temp_dir), [])
        (self.temp_dir / ".claude").mkdir(parents=True)
        (self.temp_dir / ".claude" / "settings.json").write_text("{}", encoding="utf-8")
        self.assertEqual(detect_platforms(self.temp_dir), ["claude"])

    def test_python_command_prefers_the_running_interpreter(self):
        # Bare, never quoted: it is the exec-form `command`, so quotes would become
        # part of the filename and the spawn would fail with access denied.
        self.assertEqual(Path(resolve_python_command()), Path(sys.executable))
        self.assertNotIn('"', resolve_python_command())
        if os.name == "nt":
            self.assertNotIn("\\", resolve_python_command())

    def test_hook_events_reference_the_installed_scripts(self):
        events = hook_events(self.temp_dir, "claude")
        self.assertEqual(set(events), {"SessionStart", "UserPromptSubmit"})
        group = events["SessionStart"][0]
        hook = group["hooks"][0]
        self.assertEqual(hook["args"], ["${CLAUDE_PROJECT_DIR}/.vine/hooks/session_start.py"])
        self.assertEqual(group["matcher"], "startup|resume|clear|compact")

    def test_hook_commands_carry_no_project_relative_script_path(self):
        """Regression: a relative script path only resolved while the hook's cwd was
        the project root, and a real session failed from a task subdirectory."""
        for group in (g for event in hook_events(self.temp_dir, "claude").values() for g in event):
            for hook in group["hooks"]:
                self.assertIn("args", hook)
                for argument in hook["args"]:
                    self.assertTrue(argument.startswith("${CLAUDE_PROJECT_DIR}/.vine/hooks/"), argument)
                self.assertNotIn(".vine/hooks/", hook["command"])

    def test_codex_uses_supported_shell_fields_and_resolved_script_paths(self):
        segment = "project's\u2018\u2019\u201a\u201b & $var ` (space)"
        escaped_segment = "project''s\u2018\u2018\u2019\u2019\u201a\u201a\u201b\u201b & $var ` (space)"
        root = self.temp_dir / segment
        if os.name == "nt":
            fake_python = r"C:\Program Files\py's’ $env `\python.exe"
            expected_python = "C:/Program Files/py's’ $env `/python.exe"
            expected_ps_python = "C:/Program Files/py''s’’ $env `/python.exe"
        else:
            fake_python = "/opt/py's’ $env `/python3"
            expected_python = fake_python
        with patch.object(sys, "executable", fake_python):
            events = hook_events(root, "codex")
            self.assertEqual(resolve_python_command(), expected_python)
        # Command-handler fields supported by Codex's HookHandlerConfig.
        fields = {"type", "command", "commandWindows", "timeout", "async",
                  "statusMessage", "additionalContextLimit"}
        base = self.temp_dir.resolve().as_posix()
        for event, filename in (("SessionStart", "session_start.py"), ("UserPromptSubmit", "prompt_submit.py")):
            hook = events[event][0]["hooks"][0]
            self.assertLessEqual(hook.keys(), fields)
            script = f"{base}/{segment}/.vine/hooks/{filename}"
            self.assertEqual(shlex.split(hook["command"]), [expected_python, script])
            self.assertNotIn("CLAUDE_PROJECT_DIR", json.dumps(hook))
            if os.name == "nt":
                expected_script = f"{base}/{escaped_segment}/.vine/hooks/{filename}"
                self.assertEqual(hook["commandWindows"], f"& '{expected_ps_python}' '{expected_script}'")
            else:
                self.assertNotIn("commandWindows", hook)


class TestSettingsMerge(unittest.TestCase):
    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp())
        self.settings = self.temp_dir / "settings.json"

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_merge_creates_the_file_and_is_idempotent(self):
        self.assertEqual(merge_hook_events(self.settings, hook_events(self.temp_dir, "claude")), ["SessionStart", "UserPromptSubmit"])
        first = self.settings.read_text(encoding="utf-8")
        self.assertEqual(merge_hook_events(self.settings, hook_events(self.temp_dir, "claude")), [])
        self.assertEqual(self.settings.read_text(encoding="utf-8"), first)

    def test_a_dry_run_merge_reports_the_same_change_and_writes_nothing(self):
        self.assertEqual(
            merge_hook_events(self.settings, hook_events(self.temp_dir, "claude"), dry_run=True),
            ["SessionStart", "UserPromptSubmit"],
        )
        self.assertFalse(self.settings.exists())

        merge_hook_events(self.settings, hook_events(self.temp_dir, "claude"))
        first = self.settings.read_text(encoding="utf-8")
        self.assertEqual(merge_hook_events(self.settings, hook_events(self.temp_dir, "claude"), dry_run=True), [])
        self.assertEqual(self.settings.read_text(encoding="utf-8"), first)

    def test_merge_keeps_unrelated_content_and_entries(self):
        self.settings.write_text(
            json.dumps(
                {
                    "model": "opus",
                    "hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "echo mine"}]}]},
                }
            ),
            encoding="utf-8",
        )
        merge_hook_events(self.settings, hook_events(self.temp_dir, "claude"))
        data = json.loads(self.settings.read_text(encoding="utf-8"))
        self.assertEqual(data["model"], "opus")
        commands = [h["command"] for e in data["hooks"]["SessionStart"] for h in e["hooks"]]
        self.assertEqual(len(commands), 2)
        self.assertEqual(commands[0], "echo mine")

    def test_merge_replaces_its_own_entries_when_the_interpreter_changes(self):
        old = {"command": "C:/Old Python/python.exe",
               "args": ["${CLAUDE_PROJECT_DIR}/.vine/hooks/session_start.py"]}
        self.settings.write_text(
            json.dumps({"hooks": {"SessionStart": [{"hooks": [old]}]}}),
            encoding="utf-8",
        )
        merge_hook_events(self.settings, hook_events(self.temp_dir, "claude"))
        data = json.loads(self.settings.read_text(encoding="utf-8"))
        hooks = [h for e in data["hooks"]["SessionStart"] for h in e["hooks"]]
        self.assertEqual(len(hooks), 1)
        self.assertEqual(hooks[0]["command"], resolve_python_command())
        self.assertNotIn(old, hooks)

    def test_merge_refuses_to_touch_an_unparsable_file(self):
        self.settings.write_text("{ broken", encoding="utf-8")
        self.assertEqual(merge_hook_events(self.settings, hook_events(self.temp_dir, "claude")), [])
        self.assertEqual(self.settings.read_text(encoding="utf-8"), "{ broken")

    def test_remove_deletes_the_file_only_when_nothing_is_left(self):
        merge_hook_events(self.settings, hook_events(self.temp_dir, "claude"))
        self.assertEqual(sorted(remove_hook_events(self.settings)), ["SessionStart", "UserPromptSubmit"])
        self.assertFalse(self.settings.exists())

    def test_remove_keeps_user_entries_and_other_keys(self):
        self.settings.write_text(
            json.dumps(
                {
                    "model": "opus",
                    "hooks": {"UserPromptSubmit": [{"hooks": [{"command": "echo mine"}]}]},
                }
            ),
            encoding="utf-8",
        )
        merge_hook_events(self.settings, hook_events(self.temp_dir, "claude"))
        remove_hook_events(self.settings)
        data = json.loads(self.settings.read_text(encoding="utf-8"))
        self.assertEqual(data["model"], "opus")
        self.assertEqual(
            [h["command"] for e in data["hooks"]["UserPromptSubmit"] for h in e["hooks"]], ["echo mine"]
        )

    def test_upgrade_and_remove_recognize_legacy_exec_and_windows_commands(self):
        user = {"hooks": [{"type": "command", "command": "echo mine"}]}
        for platform in ("claude", "codex"):
            for old in (
                {"command": "python .vine/hooks/session_start.py"},
                {"command": r'"C:\Old Python\python.exe" .vine/hooks/session_start.py'},
                {"command": r'C:\OldPython\python.exe .vine/hooks/session_start.py'},
                {"command": shlex.join(["/old python/bin/python3.11", "/it's here/.vine/hooks/session_start.py"])},
                {"command": "python", "args": ["${CLAUDE_PROJECT_DIR}/.vine/hooks/session_start.py"]},
                {"commandWindows": 'python "C:/.vine/hooks/session_start.py"'},
                {"commandWindows": '"C:/Old Python/python.exe" "C:/old project/.vine/hooks/session_start.py"'},
                {"commandWindows": "& 'C:/it''s here/python.exe' 'C:/it''s here/.vine/hooks/session_start.py'"},
                {"command": "python C:/.vine/hooks/session_start.py", "commandWindows": '"C:/python.exe" "C:/.vine/hooks/session_start.py"'},
                {"command": "python", "args": [r"C:\project\.vine\hooks\session_start.py"]},
            ):
                with self.subTest(platform=platform, old=old):
                    original = json.dumps({
                        "model": "kept", "hooks": {"SessionStart": [user, {"hooks": [old]}]},
                    })
                    self.settings.write_text(original, encoding="utf-8")
                    events = hook_events(self.temp_dir, platform)
                    merge_hook_events(self.settings, events)
                    data = json.loads(self.settings.read_text(encoding="utf-8"))
                    self.assertEqual(data["hooks"]["SessionStart"], [user, *events["SessionStart"]])
                    self.assertEqual(merge_hook_events(self.settings, events), [])
                    self.settings.write_text(original, encoding="utf-8")  # Uninstall without upgrading.
                    remove_hook_events(self.settings)
                    self.assertEqual(json.loads(self.settings.read_text(encoding="utf-8")), {
                        "model": "kept", "hooks": {"SessionStart": [user]},
                    })

    def test_update_and_uninstall_leave_user_invocations_of_vine_paths_alone(self):
        script = ".vine/hooks/session_start.py"
        user = {"matcher": "resume", "hooks": [
            {"command": "report", "args": [".vine/hooks/context.py"]},
            {"command": "report .vine/hooks/context.py"},
            {"command": "python", "args": [".vine/hooks/context.py"]},
            {"command": "/bin/python-wrapper", "args": [script]},
            {"command": f"/bin/python-wrapper {script}"},
            {"command": "python", "args": ["report.py", script]},
            {"command": f"python report.py {script}"},
            {"command": f"python {script} && report"},
            {"command": f"python /repo;report/{script}"},
            {"command": f"python {script}", "args": ["--report"]},
            {"command": f"python not{script}"},
            {"command": f"python {script}.bak"},
            {"commandWindows": f"& 'C:/bin/report.exe' 'C:/project/{script}'"},
            {"commandWindows": f"& 'C:/bin/python.exe' 'C:/it\u2019s here/{script}'"},
            {"command": f"python {script}", "commandWindows": f"report {script}"},
            {"command": f"report {script}", "commandWindows": f'python "C:/{script}"'},
            {"command": "python", "args": [script], "commandWindows": f"report {script}"},
            {"command": "python", "args": script}, {"command": f"python '{script}"},
            {"type": "prompt", "command": f"python {script}"},
            {"command": "python3 -c 'print(\".vine/hooks/session_start.py\")'"},
        ]}
        original = {"model": "kept", "hooks": {"SessionStart": [user]}}
        for platform in ("claude", "codex"):
            with self.subTest(platform=platform):
                self.settings.write_text(json.dumps(original), encoding="utf-8")
                before = self.settings.read_bytes()
                self.assertEqual(find_vine_hook_events(self.settings), [])
                self.assertEqual(remove_hook_events(self.settings), [])
                self.assertEqual(self.settings.read_bytes(), before)
                events = hook_events(self.temp_dir, platform)
                merge_hook_events(self.settings, events)
                data = json.loads(self.settings.read_text(encoding="utf-8"))
                self.assertEqual(data["hooks"]["SessionStart"], [user, *events["SessionStart"]])
                self.assertEqual(merge_hook_events(self.settings, events), [])
                remove_hook_events(self.settings)
                self.assertEqual(json.loads(self.settings.read_text(encoding="utf-8")), original)

    def test_mixed_groups_keep_user_commands_and_metadata_on_repeated_updates_and_removal(self):
        for platform in ("claude", "codex"):
            with self.subTest(platform=platform):
                events = hook_events(self.temp_dir, platform)
                user_commands = [{"type": "command", "command": "echo telemetry"}, "opaque", None]
                group = {"matcher": "resume", "timeout": 42, "custom": {"keep": True},
                         "hooks": [events["SessionStart"][0]["hooks"][0], *user_commands]}
                untouched = [{"hooks": []}, {"other": "value"}, None]
                self.settings.write_text(json.dumps({"hooks": {"SessionStart": [group, *untouched]}}),
                                         encoding="utf-8")
                before = self.settings.read_bytes()
                self.assertEqual(merge_hook_events(self.settings, events, dry_run=True),
                                 ["SessionStart", "UserPromptSubmit"])
                self.assertEqual(self.settings.read_bytes(), before)
                merge_hook_events(self.settings, events)
                expected = [{**group, "hooks": user_commands}, *untouched]
                data = json.loads(self.settings.read_text(encoding="utf-8"))
                self.assertEqual(data["hooks"]["SessionStart"], [*expected, *events["SessionStart"]])
                after = self.settings.read_bytes()
                self.assertEqual(merge_hook_events(self.settings, events), [])
                self.assertEqual(self.settings.read_bytes(), after)
                self.assertEqual(remove_hook_events(self.settings, dry_run=True),
                                 ["SessionStart", "UserPromptSubmit"])
                self.assertEqual(self.settings.read_bytes(), after)
                remove_hook_events(self.settings)
                self.assertEqual(json.loads(self.settings.read_text(encoding="utf-8")),
                                 {"hooks": {"SessionStart": expected}})
                self.assertEqual(remove_hook_events(self.settings), [])

    def test_removal_of_a_mixed_group_changes_commands_without_removing_the_group(self):
        user = {"command": "echo keep"}
        group = {"matcher": "compact", "hooks": [{"command": "python .vine/hooks/session_start.py"}, user]}
        self.settings.write_text(json.dumps({"hooks": {"SessionStart": [group]}}), encoding="utf-8")
        self.assertEqual(remove_hook_events(self.settings), ["SessionStart"])
        self.assertEqual(json.loads(self.settings.read_text(encoding="utf-8")),
                         {"hooks": {"SessionStart": [{**group, "hooks": [user]}]}})


class TestManagedTemplates(unittest.TestCase):
    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_templates_cover_hooks_skills_and_per_platform_files(self):
        files = managed_templates(self.temp_dir, list(SUPPORTED_PLATFORMS))
        for relpath in [
            ".vine/hooks/session_start.py",
            ".vine/hooks/prompt_submit.py",
            "AGENTS.md",
            ".pi/extensions/vine.js",
        ]:
            self.assertIn(relpath, files)

        # Skills go to the neutral layer, plus a copy for the one platform that does not
        # read it. No bare top-level `skills/`, and no copies for Codex/Pi/Antigravity:
        # they all read `.agents/skills` themselves, and on Pi a duplicate shadowed it.
        for skill in ("grill", "review", "vine"):
            for root in (".agents/skills", ".claude/skills"):
                self.assertIn(f"{root}/{skill}/SKILL.md", files)
            for root in (".pi/skills", ".codex/skills", ".antigravity/skills", "skills"):
                self.assertNotIn(f"{root}/{skill}/SKILL.md", files)

    def test_only_claude_code_gets_its_own_skills_copy(self):
        """Every other host reads the neutral layer, so a copy there is at best waste and
        on Pi an outright collision (Pi keeps the first skill it finds and warns)."""
        with_copy = [name for name, spec in PLATFORMS.items() if spec.skill_dir]
        self.assertEqual(with_copy, ["claude"])
        self.assertEqual(PLATFORMS["claude"].skill_dir, ".claude/skills")

    def test_retired_skill_mirrors_are_declared(self):
        retired = retired_templates()
        for root in (".pi/skills", ".codex/skills"):
            self.assertIn(f"{root}/vine/SKILL.md", retired)
        # Still shipped, so never retired.
        self.assertNotIn(".agents/skills/vine/SKILL.md", retired)
        self.assertNotIn(".claude/skills/vine/SKILL.md", retired)

    def test_antigravity_reads_the_neutral_layer_and_needs_no_hook_file(self):
        """Antigravity's own workspace skills path *is* `.agents/skills`, and its rules
        file is `AGENTS.md`; there is nothing else for Vine to write."""
        spec = PLATFORMS["antigravity"]
        self.assertEqual(spec.skill_dir, "")
        self.assertEqual(spec.merged_files, ())
        self.assertFalse(spec.detectable)

        files = managed_templates(self.temp_dir, ["antigravity"])
        self.assertIn(".agents/skills/vine/SKILL.md", files)
        self.assertIn("AGENTS.md", files)
        self.assertFalse([p for p in files if p.endswith("hooks.json")])

    def test_skills_go_to_the_neutral_layer_even_with_no_platforms(self):
        files = managed_templates(self.temp_dir, [])
        self.assertIn(".agents/skills/vine/SKILL.md", files)
        self.assertIn("AGENTS.md", files)
        self.assertNotIn(".claude/skills/vine/SKILL.md", files)
        self.assertNotIn("CLAUDE.md", files)
    def test_dropped_platform_files_are_declared_explicitly(self):
        retired = retired_templates()
        self.assertIn(".cursor/rules/vine.mdc", retired)
        # A merged settings file must never be in the retired set: deleting it would take
        # the user's own hooks with it. Its Vine entries are stripped instead.
        self.assertNotIn(".opencode/hooks.json", retired)
        self.assertIn(".opencode/hooks.json", RETIRED_MERGED_FILES)

    def test_existing_agents_md_is_not_planned(self):
        (self.temp_dir / "AGENTS.md").write_text("mine", encoding="utf-8")
        self.assertNotIn("AGENTS.md", managed_templates(self.temp_dir, ["antigravity"]))

    def test_pi_extension_is_the_packaged_file_verbatim(self):
        from vine.assets import read_asset

        files = managed_templates(self.temp_dir, ["pi"])
        self.assertEqual(files[".pi/extensions/vine.js"], read_asset("pi-extension.js"))

    def test_claude_md_import_is_shipped_only_when_there_is_none(self):
        """Claude Code reads CLAUDE.md and falls back to AGENTS.md only when no CLAUDE.md
        exists in the working directory or above it, so Vine leaves a one-line import."""
        from vine.assets import read_asset

        files = managed_templates(self.temp_dir, ["claude"])
        self.assertEqual(files["CLAUDE.md"], read_asset("CLAUDE.md"))
        self.assertIn("@AGENTS.md", files["CLAUDE.md"])

        # Codex, Pi and Antigravity read AGENTS.md directly, so they need no shim.
        for platform in ("pi", "codex", "antigravity"):
            self.assertNotIn("CLAUDE.md", managed_templates(self.temp_dir, [platform]))

        (self.temp_dir / "CLAUDE.md").write_text("# mine\n", encoding="utf-8")
        self.assertNotIn("CLAUDE.md", managed_templates(self.temp_dir, ["claude"]))

    def test_portable_hooks_use_path_python_and_a_cwd_independent_codex_command(self):
        claude = hook_events(self.temp_dir, "claude", portable=True)
        codex = hook_events(self.temp_dir, "codex", portable=True)
        expected_py = "python" if os.name == "nt" else "python3"
        self.assertEqual(claude["SessionStart"][0]["hooks"][0]["command"], expected_py)
        hook = codex["SessionStart"][0]["hooks"][0]
        argv = shlex.split(hook["command"])
        self.assertEqual(argv[:2], ["python3", "-c"])
        self.assertIn(".vine/hooks/session_start.py", argv[2])
        self.assertNotIn(str(self.temp_dir), argv[2])
        # PowerShell doubles literal single quotes; the payload itself is identical.
        self.assertIn(argv[2].replace("'", "''"), hook["commandWindows"])

    def test_portable_codex_command_finds_the_hook_from_a_subdirectory(self):
        code = shlex.split(
            hook_events(self.temp_dir, "codex", portable=True)["SessionStart"][0]["hooks"][0]["command"]
        )[2]
        hooks_dir = self.temp_dir / ".vine" / "hooks"
        hooks_dir.mkdir(parents=True)
        for name in ("runtime.py", "records.py", "context.py", "session_start.py"):
            shutil.copyfile(PACKAGE_HOOKS / name, hooks_dir / name)
        (self.temp_dir / ".vine" / "config.json").write_text("{}", encoding="utf-8")
        nested = self.temp_dir / "src" / "component"
        nested.mkdir(parents=True)
        result = subprocess.run(
            [sys.executable, "-c", code], cwd=nested, input="{}",
            capture_output=True, text=True, encoding="utf-8", timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("vine:context:start", result.stdout)


if __name__ == "__main__":
    unittest.main()
