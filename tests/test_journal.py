"""Journal reads and writes agree on Markdown record boundaries."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from vine import core
from vine.assets.hooks import context, records
from vine.assets.hooks.runtime import revision
from vine.core import VineProject
from vine.hooks import install_hooks


class TestJournal(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.project = VineProject.initialize(self.root)
        self.journal = self.project.workspace_dir / "journal.md"
        env = patch.dict(os.environ, {"VINE_SESSION_ID": "", "CLAUDE_CODE_SESSION_ID": "", "CODEX_THREAD_ID": "owner"})
        env.start()
        self.addCleanup(env.stop)

    def save(self, detail, **extra):
        records.save_checkpoint(self.root, {**records.checkpoint_base(self.root), "completed": [detail],
                                "next": ["continue"], "blockers": [], "validation": [], **extra})

    def recent(self):
        return context.context_data(self.root)["text"].split("## Recent project handoffs\n")[1]

    def test_examples_survive_free_save_migration_and_bound_save(self):
        self.journal.write_text("", encoding="utf-8")
        feedback = {"id": "owner-note", "rule": "Preserve examples", "outcome": "helpful", "evidence": ["real observation"]}
        self.save("real progress", reflection={"feedback": [feedback]})
        formal = self.journal.read_text(encoding="utf-8")
        example = formal.replace("real progress", "example progress").replace("real observation", "sample observation")
        before = "````markdown\n### Example only\n" + example + "````\n"
        after = "~~~~\n" + example + "### Example only\n~~~~\nTrailing prose  "
        self.journal.write_text(before + formal + after, encoding="utf-8")
        self.assertIn("Completed: real progress", self.recent())
        self.assertNotIn("Example only", self.recent())
        self.assertNotIn("example progress", self.recent())

        self.save("updated progress")  # A client omitting reflection must retain the real one.
        raw = self.journal.read_text(encoding="utf-8")
        self.assertTrue(raw.startswith(before + after + "\n"))
        [(owner, span)] = records.journal_spans(raw)
        self.assertEqual(owner, revision("owner"))
        self.assertEqual(records.handoff(raw[span])["reflection"]["feedback"], [feedback])

        # Put the real entry back between the two examples for the migration read/write.
        self.journal.write_text(before + raw[span] + after, encoding="utf-8")
        task = self.project.create_task("Promoted")
        notes = (self.project.tasks_dir / task["id"] / "notes.md").read_text(encoding="utf-8")
        self.assertEqual(records.handoff(notes)["completed"], ["updated progress"])
        self.assertEqual(records.handoff(notes)["reflection"]["feedback"], [feedback])
        self.assertTrue(self.journal.read_text(encoding="utf-8").startswith(before + after + "\n"))
        self.save("bound update")
        raw = self.journal.read_text(encoding="utf-8")
        self.assertTrue(raw.startswith(before + after + "\n"))
        [(_, span)] = records.journal_spans(raw)
        self.assertIn("bound update", raw[span])
        self.assertNotIn("example progress", self.recent())

    def test_open_example_cannot_hide_a_saved_checkpoint(self):
        self.save("still current")
        with self.journal.open("a", encoding="utf-8") as journal:
            journal.write("\n~~~~markdown\nUnfinished example\n")
        before = self.journal.read_bytes()
        with self.assertRaisesRegex(ValueError, "close the fence"):
            self.save("replacement")
        self.assertEqual(self.journal.read_bytes(), before)
        self.assertIn("Completed: still current", self.recent())
        with self.journal.open("a", encoding="utf-8") as journal:
            journal.write("~~~~\n")
        self.save("replacement")
        self.assertIn("Completed: replacement", self.recent())

    def test_task_creation_can_retry_after_a_failed_handoff_migration(self):
        self.save("free session progress")
        with self.journal.open("a", encoding="utf-8") as journal:
            journal.write("\n~~~~markdown\nUnfinished example\n")
        before = self.journal.read_bytes()
        for _ in range(2):
            with self.assertRaisesRegex(ValueError, "close the fence"):
                self.project.create_task("Retry migration")
            self.assertEqual(list(self.project.tasks_dir.iterdir()), [])
            self.assertEqual(self.journal.read_bytes(), before)
            self.assertIsNone(self.project.get_active_task_id())

        with self.journal.open("a", encoding="utf-8") as journal:
            journal.write("~~~~\n")
        task = self.project.create_task("Retry migration")
        self.assertTrue(task["id"].endswith("-retry-migration"))
        self.assertEqual(self.project.get_active_task_id(), task["id"])
        notes = self.project.tasks_dir / task["id"] / "notes.md"
        self.assertEqual(records.handoff(records.read_record(notes))["completed"], ["free session progress"])

    def test_failed_binding_restores_the_original_journal_and_task(self):
        self.save("free session progress")
        previous = self.project.create_task("Previous task", auto_activate=False)
        self.project.set_active_task_id(previous["id"])
        original = self.journal.read_bytes().replace(b"\n", b"\r\n")
        self.journal.write_bytes(original)
        write = core.write_text_atomic

        def fail_pointer(path, text):
            if path == self.project.current_task_file:
                self.assertIn("[task notes]", records.read_record(self.journal))
                raise OSError("session pointer unavailable")
            write(path, text)

        with patch.object(core, "write_text_atomic", fail_pointer):
            with self.assertRaisesRegex(OSError, "session pointer unavailable"):
                self.project.create_task("Failed binding")

        self.assertEqual(self.journal.read_bytes(), original)
        self.assertEqual(self.project.get_active_task_id(), previous["id"])
        self.assertEqual([path.name for path in self.project.tasks_dir.iterdir()], [previous["id"]])

    def test_mixed_history_own_priority_and_recency_in_standalone_reader(self):
        self.save("oldest own")
        for key in ("middle", "newer"):
            with patch.dict(os.environ, {"CODEX_THREAD_ID": key}):
                self.save(key)
        self.project.log_session("newest legacy", "legacy body")
        install_hooks(self.root, ["codex"])
        result = subprocess.run([sys.executable, "-B", str(self.project.hooks_dir / "context.py"), "--json"],
                                cwd=self.root, env={**os.environ, "PYTHONPATH": ""}, check=True,
                                capture_output=True, text=True, encoding="utf-8", timeout=15)
        recent = json.loads(result.stdout)["text"].split("## Recent project handoffs\n")[1]
        self.assertLess(recent.index("Completed: oldest own"), recent.index("newest legacy"))
        self.assertLess(recent.index("newest legacy"), recent.index("Completed: newer"))
        self.assertNotIn("Completed: middle", recent)
        self.assertIn("Omitted 1 other handoffs", recent)

        self.save("owner now newest")
        with patch.dict(os.environ, {"CODEX_THREAD_ID": "fresh"}):
            recent = self.recent()
        self.assertLess(recent.index("Completed: owner now newest"), recent.index("newest legacy"))
        self.assertNotIn("oldest own", recent)
        self.assertIn("Omitted 1 other handoffs", recent)

    def test_spans_keep_legacy_bodies_and_require_matching_top_level_markers(self):
        key = revision("window")
        start, end = (f"<!-- vine:session:{key}:{kind} -->\r\n" for kind in ("start", "end"))
        prefix = "> ### Quoted\r\n    ### Indented\r\n"
        legacy = "### Legacy\r\n```md\r\n### Example\r\n```\r\n" + start + end.replace(key, revision("other"))
        another = "### After incomplete pair\r\n<!-- vine:session:example:start -->\r\n"
        formal = start + "### Navigation\r\n" + end
        final = "### Last legacy"
        text = prefix + legacy + another + formal + final
        self.assertEqual([(owner, text[span]) for owner, span in records.journal_spans(text)],
                         [(None, legacy), (None, another), (key, formal), (None, final)])

    def test_long_history_recovery_only_parses_selected_handoffs(self):
        self.save("old own")
        with self.journal.open("a", encoding="utf-8") as journal:
            for i in range(2000):
                journal.write(f"### Legacy {i}\n")
        with patch.object(context, "handoff", wraps=records.handoff) as reads:
            recent = self.recent()
        self.assertLessEqual(reads.call_count, 4)  # One own check and three rendered slots, not every record.
        self.assertIn("Completed: old own", recent)
        self.assertIn("Omitted 1998 other handoffs", recent)

        expected = records.checkpoint_base(self.root)
        reads = []
        original_open = Path.open

        def count_journal(path, *args, **kwargs):
            if path == self.journal:
                reads.append(path)
            return original_open(path, *args, **kwargs)

        with patch.object(Path, "open", count_journal):
            startup = context.context_data(self.root, lightweight=True)
        self.assertEqual(reads, [self.journal])
        self.assertEqual(startup["checkpoint"], expected)
        self.assertIn("Completed: old own", startup["text"])


if __name__ == "__main__":
    unittest.main()
