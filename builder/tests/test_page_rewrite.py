# //// Neoffice — added file (no upstream equivalent): the agent's working tree after a server
# //// tool rewrote the page open in the editor. Since upstream 1.41 the workspace holds the tree
# //// and follows the rewrite (PageWorkspace.after_tool), where the runner's follow_page_rewrite did.
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from builder.ai.agent.page.workspace import PageWorkspace
from builder.ai.agent.tree import WorkingTree
from builder.ai.session import page_home

OLD = {
	"blockId": "root",
	"originalElement": "body",
	"children": [{"blockId": "old", "blockName": "five-panel-drop", "children": []}],
}
NEW = {
	"blockId": "root",
	"originalElement": "body",
	"children": [
		{"blockId": name, "blockName": name, "children": []}
		for name in ("hero", "categories", "statement", "closing")
	],
}


class TestFollowPageRewrite(IntegrationTestCase):
	def setUp(self):
		self.workspace = PageWorkspace(page_home("page-1"))
		self.workspace.tree = WorkingTree(OLD, base="the old draft")
		self.workspace.pre_turn_state = "before the turn"
		self.turn = SimpleNamespace()

	def test_the_tree_follows_a_site_build(self):
		"""After a site build refilled the open page, the agent's next edits matched the old
		page's blocks and its draft was saved back over the new one."""
		with (
			patch("builder.ai.page_writer.load_page_draft", return_value=(NEW, "the new draft")),
			patch.object(frappe.db, "exists", return_value=True),
			patch("builder.ai.agent.page.workspace.get_page_state", return_value="after the build"),
		):
			self.workspace.after_tool(self.turn, "generate_site", "Site built.")
		self.assertEqual(
			[c["blockName"] for c in self.workspace.tree.root["children"]],
			["hero", "categories", "statement", "closing"],
		)
		# the next write must find the build's draft in place
		self.assertEqual(self.workspace.tree.base, "the new draft")
		# "Revert" now undoes what came after the build, not the build
		self.assertEqual(self.workspace.pre_turn_state, "after the build")

	def test_a_revert_snapshot_the_turn_already_took_is_kept(self):
		"""The state before the turn is retaken only while the turn has not used it: a snapshot is there."""
		self.workspace.revert_snapshot = "snapshot-1"
		with (
			patch("builder.ai.page_writer.load_page_draft", return_value=(NEW, "the new draft")),
			patch.object(frappe.db, "exists", return_value=True),
			patch("builder.ai.agent.page.workspace.get_page_state", return_value="after the build") as state,
		):
			self.workspace.after_tool(self.turn, "generate_site", "Site built.")
		state.assert_not_called()
		self.assertEqual(self.workspace.pre_turn_state, "before the turn")
		self.assertEqual(self.workspace.tree.base, "the new draft")

	def test_a_page_the_build_removed_leaves_an_empty_tree(self):
		with patch.object(frappe.db, "exists", return_value=False):
			self.workspace.after_tool(self.turn, "generate_site", "Site built.")
		self.assertIsNone(self.workspace.tree.root)
		self.assertEqual(self.workspace.pre_turn_state, "before the turn")

	def test_other_tools_and_failures_leave_the_tree(self):
		with patch("builder.ai.page_writer.load_page_draft", return_value=(NEW, "the new draft")) as load:
			self.workspace.after_tool(self.turn, "update_block", "Applied to block old.")
			self.workspace.after_tool(self.turn, "generate_site", "FAILED: the build stopped.")
			load.assert_not_called()
		self.assertEqual(self.workspace.tree.root["children"][0]["blockName"], "five-panel-drop")
		self.assertEqual(self.workspace.tree.base, "the old draft")

	def test_a_turn_with_no_working_page_has_nothing_to_follow(self):
		self.workspace.page_id = None
		with patch("builder.ai.page_writer.load_page_draft") as load:
			self.workspace.after_tool(self.turn, "generate_site", "Site built.")
			load.assert_not_called()
		self.assertEqual(self.workspace.tree.root["children"][0]["blockName"], "five-panel-drop")


if __name__ == "__main__":
	unittest.main()
