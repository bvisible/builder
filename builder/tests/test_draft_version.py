# //// Neoffice — added file (no upstream equivalent): the agent writes a page's draft only over
# //// the draft it read (neoffice-maintenance#395). Since upstream 1.41 the save and the mirror to the canvas
# //// are the page workspace's (PageWorkspace.save_draft, publish, edit, rebase), not the runner's.
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import frappe
from frappe.tests import IntegrationTestCase

from builder.ai import page_writer
from builder.ai.agent.page.workspace import PAGE_CHANGED_ELSEWHERE, PageWorkspace
from builder.ai.agent.tree import WorkingTree
from builder.ai.session import page_home

MINE = {"blockId": "root", "originalElement": "body", "children": [{"blockId": "mine", "children": []}]}
THEIRS = '[{"blockId": "root", "originalElement": "body", "children": [{"blockId": "theirs", "children": []}]}]'


class TestSaveDraftBlocksOverWhatItRead(unittest.TestCase):
	"""After a site build, the agent's next edit landed on the page as it was before the build
	and was saved over the build's draft without a word."""

	def setUp(self):
		frappe.db.savepoint("draft_version_test")
		self.page = frappe.get_doc({"doctype": "Builder Page", "page_title": "Draft version test", "published": 0}).insert(ignore_permissions=True)

	def tearDown(self):
		frappe.db.rollback(save_point="draft_version_test")
		if frappe.db.exists("Builder Page", self.page.name):
			frappe.delete_doc("Builder Page", self.page.name, ignore_permissions=True, force=True)

	def test_a_write_over_the_draft_it_read_passes(self):
		_, base = page_writer.load_page_draft(self.page.name)
		written = page_writer.save_draft_blocks(self.page.name, MINE, expected=base)
		self.assertIsNotNone(written)
		self.assertEqual(frappe.db.get_value("Builder Page", self.page.name, "draft_blocks"), written)

	def test_blocks_written_elsewhere_are_not_overwritten(self):
		_, base = page_writer.load_page_draft(self.page.name)
		frappe.db.set_value("Builder Page", self.page.name, "draft_blocks", THEIRS)
		self.assertIsNone(page_writer.save_draft_blocks(self.page.name, MINE, expected=base))
		self.assertEqual(frappe.db.get_value("Builder Page", self.page.name, "draft_blocks"), THEIRS)

	def test_a_settings_change_is_no_conflict(self):
		_, base = page_writer.load_page_draft(self.page.name)
		# a settings tool moves `modified`, not the blocks
		frappe.db.set_value("Builder Page", self.page.name, "page_title", "Draft version test, renamed")
		self.assertIsNotNone(page_writer.save_draft_blocks(self.page.name, MINE, expected=base))

	def test_the_comparison_counts_case(self):
		frappe.db.set_value("Builder Page", self.page.name, "draft_blocks", '[{"color": "#FFFFFF"}]')
		self.assertIsNone(page_writer.save_draft_blocks(self.page.name, MINE, expected='[{"color": "#ffffff"}]'))


NEW_ROOT = {"blockId": "root", "children": [{"blockId": "theirs", "children": []}]}
OPS = [{"tool_name": "update_block", "args": {"block_id": "b1"}}]
VERSION = "2026-09-13 11:00:00.000001"


class WorkspaceCase(IntegrationTestCase):
	"""A page workspace on a page not in the database: page_writer is patched, the workspace holds its id."""

	def setUp(self):
		self.workspace = PageWorkspace(page_home("page-1"))
		self.workspace.tree = WorkingTree(MINE, base="what the tree read")
		self.turn = SimpleNamespace(events=MagicMock())
		for name in ("savepoint", "rollback"):
			patcher = patch.object(frappe.db, name)
			setattr(self, name, patcher.start())
			self.addCleanup(patcher.stop)


class TestSaveDraft(WorkspaceCase):
	def test_a_saved_round_moves_the_base(self):
		with patch("builder.ai.page_writer.save_draft_blocks", return_value="what the round wrote") as save:
			self.assertTrue(self.workspace.save_draft(self.turn))
		save.assert_called_once_with("page-1", MINE, expected="what the tree read")
		self.savepoint.assert_called_once_with("save_draft")
		self.assertEqual(self.workspace.tree.base, "what the round wrote")
		self.turn.events.emit.assert_not_called()

	def test_a_page_changed_elsewhere_reloads_and_refetches(self):
		with (
			patch("builder.ai.page_writer.save_draft_blocks", return_value=None),
			patch("builder.ai.page_writer.load_page_draft", return_value=(NEW_ROOT, THEIRS)),
		):
			self.assertFalse(self.workspace.save_draft(self.turn))
		self.assertEqual(self.workspace.tree.root, NEW_ROOT)
		self.assertEqual(self.workspace.tree.base, THEIRS)
		self.turn.events.emit.assert_called_once_with("refetch", resources=["page", "page_data", "canvas"])
		self.assertIn("NOT SAVED", PAGE_CHANGED_ELSEWHERE)

	def test_without_a_turn_the_tree_is_reloaded_and_nothing_is_said(self):
		with (
			patch("builder.ai.page_writer.save_draft_blocks", return_value=None),
			patch("builder.ai.page_writer.load_page_draft", return_value=(NEW_ROOT, THEIRS)),
		):
			self.assertFalse(self.workspace.save_draft())
		self.assertEqual((self.workspace.tree.root, self.workspace.tree.base), (NEW_ROOT, THEIRS))

	def test_a_save_that_fails_puts_the_tree_back_as_last_saved_and_raises(self):
		with (
			patch("builder.ai.page_writer.save_draft_blocks", side_effect=RuntimeError("database gone")),
			patch("builder.ai.page_writer.load_page_draft", return_value=(NEW_ROOT, THEIRS)),
			self.assertRaises(RuntimeError),
		):
			self.workspace.save_draft(self.turn)
		self.rollback.assert_called_once_with(save_point="save_draft")
		self.assertEqual((self.workspace.tree.root, self.workspace.tree.base), (NEW_ROOT, THEIRS))

	def test_a_workspace_with_no_tree_has_nothing_to_save(self):
		self.workspace.tree = None
		with patch("builder.ai.page_writer.save_draft_blocks") as save:
			self.assertTrue(self.workspace.save_draft(self.turn))
		save.assert_not_called()


class TestRebase(WorkspaceCase):
	"""A tool that wrote the draft itself (the page generator, a component sync) hands the tree its blocks."""

	def test_the_tree_is_based_on_the_draft_the_database_holds_now(self):
		with patch.object(frappe.db, "get_value", return_value=THEIRS) as read:
			self.workspace.rebase()
		read.assert_called_once_with("Builder Page", "page-1", "draft_blocks")
		self.assertEqual(self.workspace.tree.base, THEIRS)

	def test_a_page_without_a_draft_is_based_on_the_empty_text(self):
		with patch.object(frappe.db, "get_value", return_value=None):
			self.workspace.rebase()
		self.assertEqual(self.workspace.tree.base, "")

	def test_a_workspace_with_no_tree_or_no_page_is_left_alone(self):
		self.workspace.tree = None
		with patch.object(frappe.db, "get_value") as read:
			self.workspace.rebase()
			self.workspace.tree = WorkingTree(MINE, base="kept")
			self.workspace.page_id = None
			self.workspace.rebase()
		read.assert_not_called()
		self.assertEqual(self.workspace.tree.base, "kept")


class TestMirroredBatches(WorkspaceCase):
	"""The editor saved the agent's changes again with the version it had loaded, older than the
	one the agent's own write had just set: "This page was changed elsewhere" after every change."""

	def workspace_that_saves(self, saved=True):
		for name, patcher in (
			("save_draft", patch.object(PageWorkspace, "save_draft", return_value=saved)),
			("ensure_revert_snapshot", patch.object(PageWorkspace, "ensure_revert_snapshot")),
			("page_version", patch.object(PageWorkspace, "page_version", return_value=VERSION)),
		):
			setattr(self, name, patcher.start())
			self.addCleanup(patcher.stop)
		return self.workspace

	def edit_script(self):
		patcher = patch("builder.ai.agent.page.workspace.EditScript")
		script = patcher.start()
		self.addCleanup(patcher.stop)
		script.return_value.run.return_value = ("Applied to block b1.", OPS)
		return script

	def test_a_saved_round_is_mirrored_to_the_canvas_of_its_page_with_the_page_version(self):
		workspace = self.workspace_that_saves()
		self.assertTrue(workspace.publish(self.turn, OPS))
		self.turn.events.emit.assert_called_once_with(
			"tool_batch",
			channel=page_home("page-1"),
			page_id="page-1",
			operations=OPS,
			after_commit=True,
			page_modified=VERSION,
		)
		self.assertEqual(workspace.applied_operations, OPS)

	def test_a_round_on_a_page_changed_elsewhere_is_not_mirrored(self):
		workspace = self.workspace_that_saves(saved=False)
		self.assertFalse(workspace.publish(self.turn, OPS))
		self.turn.events.emit.assert_not_called()
		self.assertEqual(workspace.applied_operations, [])

	def test_an_edit_on_a_page_changed_elsewhere_tells_the_model_it_was_not_saved(self):
		workspace = self.workspace_that_saves(saved=False)
		self.edit_script()
		self.assertEqual(workspace.edit(self.turn, "@b1 {color: red}"), PAGE_CHANGED_ELSEWHERE)
		self.turn.events.emit.assert_not_called()
		self.assertEqual(workspace.applied_operations, [])

	def test_an_edit_that_is_saved_gives_the_scripts_own_answer_and_is_mirrored(self):
		workspace = self.workspace_that_saves()
		self.edit_script()
		self.assertEqual(workspace.edit(self.turn, "@b1 {color: red}"), "Applied to block b1.")
		self.assertEqual(self.turn.events.emit.call_args.args, ("tool_batch",))
		self.assertEqual(workspace.applied_operations, OPS)

	def test_nothing_applied_is_nothing_to_save_or_mirror(self):
		workspace = self.workspace_that_saves()
		self.assertTrue(workspace.publish(self.turn, []))
		self.save_draft.assert_not_called()
		self.turn.events.emit.assert_not_called()


if __name__ == "__main__":
	unittest.main()
