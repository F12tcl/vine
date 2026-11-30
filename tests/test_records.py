"""Checkpoint upgrades preserve handoffs written before structured records existed."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from vine.assets.hooks.context import context_data
from vine.assets.hooks.records import checkpoint_base, handoff, save_checkpoint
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


if __name__ == "__main__":
    unittest.main()
