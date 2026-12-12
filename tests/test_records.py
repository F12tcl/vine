"""Checkpoint upgrades preserve handoffs written before structured records existed."""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from vine import cli
from vine.assets.hooks.context import context_data
from vine.assets.hooks.records import (
    append_checkpoint,
    checkpoint_base,
    handoff,
    save_checkpoint,
)
from vine.core import VineProject


class TestLegacyHandoff(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        identity = patch.dict(os.environ, {"VINE_SESSION_ID": "legacy-owner"})
        identity.start()
        self.addCleanup(identity.stop)
        self.project = VineProject.initialize(self.root)
        self.task = self.project.create_task("Existing legacy work")
        self.notes = self.project.tasks_dir / self.task["id"] / "notes.md"
        self.original = (
            "# Execution Notes\n\n## Progress & Handoff\n"
            "- Completed: parser implemented\n"
            "- Validation: regression-fixture-42.json passed\n"
            "- Blocker: server schema pending\n\n"
            "## Decisions\n- Preserve the raw input\n"
        )
        self.notes.write_text(self.original, encoding="utf-8")

    def save(self):
        save_checkpoint(self.root, {
            **checkpoint_base(self.root), "completed": ["Investigated retry handling"],
            "validation": [], "blockers": [], "next": ["Confirm the server schema"],
        })

    def test_checkpoints_preserve_the_full_legacy_record(self):
        self.save()
        self.save()
        text = self.notes.read_text(encoding="utf-8")
        self.assertIn(self.original, text)
        self.assertEqual(text.count("<!-- vine:checkpoint:start -->"), 1)
        self.assertEqual(handoff(text)["completed"], ["Investigated retry handling"])

    def test_joining_from_a_free_session_preserves_legacy_task_history(self):
        with patch.dict(os.environ, {"VINE_SESSION_ID": "new-free-session"}):
            self.save()
            self.project.start_task(self.task["id"])
            self.assertIn(self.original, self.notes.read_text(encoding="utf-8"))
            text = context_data(self.root, lightweight=True)["text"]
            self.assertIn("Legacy notes:", text)
            self.assertIn("server schema pending", text)
            self.save()
        text = self.notes.read_text(encoding="utf-8")
        self.assertIn(self.original, text)
        self.assertEqual(handoff(text)["session"], "new-free-session")
        journal = (self.project.workspace_dir / "journal.md").read_text(encoding="utf-8")
        self.assertIn(f"../tasks/{self.task['id']}/notes.md", journal)
        self.assertNotIn("```vine-checkpoint", journal)

    def test_existing_untouched_task_promotes_free_progress(self):
        empty = self.project.create_task("Unstarted", auto_activate=False)
        with patch.dict(os.environ, {"VINE_SESSION_ID": "new-free-session"}):
            self.save()
            self.project.start_task(empty["id"])
            text = context_data(self.root, lightweight=True)["text"]
            self.assertIn("Next: Confirm the server schema", text)
            self.assertNotIn("Legacy notes:", text)

    def test_saving_and_importing_only_touch_the_formal_checkpoint(self):
        self.save()
        formal = self.notes.read_text(encoding="utf-8")
        sample = "````markdown\n" + formal + "````\n"
        self.notes.write_text(sample + formal + sample, encoding="utf-8")
        self.save()
        with patch.dict(os.environ, {"VINE_SESSION_ID": "joining"}):
            self.save()
            self.project.start_task(self.task["id"])
        text = self.notes.read_text(encoding="utf-8")
        self.assertTrue(text.startswith(sample))
        self.assertEqual(text.count(sample), 2)
        self.assertEqual(handoff(text)["session"], "legacy-owner")

    def test_incremental_checkpoint_preserves_prior_state_and_supports_stdin(self):
        # 1. Seed a handoff via --file - (stdin) with reflection and a validation check.
        payload = {
            **checkpoint_base(self.root),
            "completed": ["Initial setup"],
            "validation": [{"command": "pytest", "result": "1 passed", "code_state": "unknown"}],
            "blockers": ["Waiting on fixture"],
            "next": ["Finish implementation"],
            "reflection": {
                "candidates": [{
                    "id": "keep-reflection",
                    "trigger": "decision",
                    "lesson": "Preserve reflection across incremental updates",
                    "applies_when": "Using incremental checkpoints",
                    "evidence": [],
                    "status": "candidate",
                }]
            },
        }
        parser = cli.build_parser()
        out = io.StringIO()
        with patch.object(cli, "get_current_project", return_value=self.project), \
             patch.object(sys, "stdin", io.StringIO(json.dumps(payload))), \
             contextlib.redirect_stdout(out):
            cli.cmd_checkpoint(parser.parse_args(["checkpoint", "--file", "-"]))
        saved = json.loads(out.getvalue())
        self.assertEqual(saved["target"], payload["target"])

        # 2. Incremental update via CLI flags merges completed/validation, clears blocker, keeps reflection.
        out = io.StringIO()
        check_json = json.dumps({"command": "npm test", "result": "2 passed", "code_state": "unknown"})
        with patch.object(cli, "get_current_project", return_value=self.project), contextlib.redirect_stdout(out):
            cli.cmd_checkpoint(parser.parse_args([
                "checkpoint",
                "--completed", "Added stdin support",
                "--validation", check_json,
                "--clear-blockers",
                "--next", "Run final review",
                "--base-revision", saved["base_revision"],
            ]))
        latest = handoff(self.notes.read_text(encoding="utf-8"))
        self.assertEqual(latest["completed"], ["Initial setup", "Added stdin support"])
        self.assertEqual(len(latest["validation"]), 2)
        self.assertEqual(latest["blockers"], [])
        self.assertEqual(latest["next"], ["Run final review"])
        self.assertEqual(latest["reflection"]["candidates"][0]["id"], "keep-reflection")

        # 3. Stale base_revision still raises conflict in incremental mode.
        with self.assertRaisesRegex(RuntimeError, "conflict"):
            append_checkpoint(self.root, completed=["Stale write"], base_revision=saved["base_revision"])

        # 3b. Contradictory clear + set flags fail loudly instead of silently dropping values.
        with self.assertRaisesRegex(ValueError, "clear-blockers"):
            append_checkpoint(self.root, clear_blockers=True, blockers=["Still blocked"])
        with self.assertRaisesRegex(ValueError, "clear-next"):
            append_checkpoint(self.root, clear_next=True, next_steps=["Next step"])

        # 4. CLI `vine context --lightweight --json` skips code_state hashing.
        out = io.StringIO()
        with patch.object(cli, "get_current_project", return_value=self.project), \
             patch("vine.assets.hooks.context.code_state", side_effect=AssertionError("must skip code_state")), \
             contextlib.redirect_stdout(out):
            cli.cmd_context(parser.parse_args(["context", "--lightweight", "--json"]))
        data = json.loads(out.getvalue())
        self.assertEqual(data["code_state"], "unknown")
        self.assertIsNotNone(data["checkpoint"])

    def test_incremental_checkpoint_refuses_to_replace_a_damaged_saved_handoff(self):
        save_checkpoint(self.root, {
            **checkpoint_base(self.root), "completed": ["Important existing work"],
            "validation": [], "blockers": ["Do not release yet"], "next": ["Resolve blocker"],
        })
        original = self.notes.read_text(encoding="utf-8")
        broken = original.replace('"Important existing work"\n  ],', '"Important existing work"\n  ]', 1)
        self.assertNotEqual(broken, original)
        self.notes.write_text(broken, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "not valid JSON"):
            append_checkpoint(self.root, completed=["One new observation"])
        self.assertEqual(self.notes.read_text(encoding="utf-8"), broken)


if __name__ == "__main__":
    unittest.main()
