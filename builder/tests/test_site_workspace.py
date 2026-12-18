# //// Neoffice — added file (no upstream equivalent): a turn of the Website tab works on several pages
# //// (builder/site_ai/nora/site_chat.py: SiteWorkspace).
"""`SiteWorkspace` is the page workspace of a conversation about a whole site.

It works on one page at a time, as upstream's does, and `switch_page` moves it to another page of the site.
What upstream keeps for its one page (the lock, the page's state when the turn first opened it, its revert
snapshot) it keeps here for EVERY page the turn opened, so that « go back » restores them all and the cards
under the answer tell what each one became. Its events go to the conversation, never to an editor open on the
page.

Two real pages, the real locks (Redis) and no model."""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import frappe
from frappe.tests import IntegrationTestCase

from builder.ai import llm, locks
from builder.ai.agent.events import TurnEvents
from builder.ai.agent.loop import AgentRunner
from builder.ai.agent.page.workspace import PageWorkspace
from builder.ai.agent.workspace import TurnBlocked
from builder.ai.session import page_home
from builder.ai.test_page_changes import heading, make_page
from builder.site_ai.nora.site_chat import SiteWorkspace, site_home

PROFILE = "ZZ Test site"


class SiteWorkspaceCase(IntegrationTestCase):
	def setUp(self):
		tag = frappe.generate_hash(length=6)
		route = f"zz-test-site-ws-{tag}"
		self.page_a = make_page("ZZ Test site workspace A", f"{route}-a", [heading("wsahead", "A")])
		self.page_b = make_page("ZZ Test site workspace B", f"{route}-b", [heading("wsbhead", "B")])
		self.turn = SimpleNamespace(effort=llm.Effort(None), events=MagicMock(), session_id=None)

	def tearDown(self):
		frappe.db.rollback()

	def workspace(self, page_id: str | None = None) -> SiteWorkspace:
		"""A workspace on page A, closed (its locks freed, its heartbeat stopped) when the test ends."""
		workspace = SiteWorkspace(site_home(PROFILE), profile=PROFILE, page_id=page_id or self.page_a)
		self.addCleanup(workspace.close, self.turn)
		return workspace

	def held_by(self, workspace: SiteWorkspace) -> list[str]:
		return [key for key, _token in workspace.held_locks]

	def lock_page_elsewhere(self, page_id: str) -> str:
		"""Another turn's lock on the page: its token comes back, and the lock goes with the test."""
		token = locks.acquire(locks.page_key(page_id), 120)
		self.assertIsNotNone(token)
		self.addCleanup(locks.release, locks.page_key(page_id), token)
		return token


class TestTwoPagesInOneTurn(SiteWorkspaceCase):
	def test_every_page_the_turn_opens_keeps_its_lock_and_its_first_state(self):
		workspace = self.workspace()
		first_draft = frappe.db.get_value("Builder Page", self.page_a, "draft_blocks")

		workspace.open_working_page(self.turn)
		# what ensure_revert_snapshot does when the turn first changes the page
		workspace.revert_snapshot = "snapshot-of-a"
		self.assertEqual(workspace.switch_page(self.turn, self.page_b), "")

		self.assertEqual(workspace.page_id, self.page_b)
		self.assertEqual(workspace.tree.root["children"][0]["blockId"], "wsbhead")
		# both pages are locked for the whole turn, not only the one it works on now
		both = [locks.page_key(self.page_a), locks.page_key(self.page_b)]
		self.assertEqual(self.held_by(workspace), both)
		self.assertTrue(locks.held(locks.page_key(self.page_a)))
		self.assertTrue(locks.held(locks.page_key(self.page_b)))
		# the first page's state and snapshot are kept for « go back »; the second has none yet
		self.assertEqual(set(workspace.site_before), {self.page_a, self.page_b})
		self.assertEqual(workspace.site_before[self.page_a], first_draft)
		self.assertEqual(workspace.site_snapshots, {self.page_a: "snapshot-of-a"})
		self.assertIsNone(workspace.revert_snapshot)
		self.assertIsNotNone(workspace.pre_turn_state)

	def test_a_page_opened_again_keeps_its_lock_its_first_state_and_its_first_snapshot(self):
		workspace = self.workspace()
		workspace.open_working_page(self.turn)
		first_draft = workspace.site_before[self.page_a]
		workspace.revert_snapshot = "snapshot-of-a"
		workspace.switch_page(self.turn, self.page_b)
		tokens = list(workspace.held_locks)
		# the page changed while the turn was on the other one
		root = {"blockId": "root", "element": "div", "children": [heading("wsahead", "A, edited")]}
		frappe.db.set_value("Builder Page", self.page_a, "draft_blocks", json.dumps([root]))

		self.assertEqual(workspace.switch_page(self.turn, self.page_a), "")

		# its own lock is not asked for again: that would find the page « busy » with itself
		self.assertEqual(workspace.held_locks, tokens)
		self.assertEqual(workspace.page_id, self.page_a)
		self.assertEqual(workspace.tree.root["children"][0]["innerHTML"], "A, edited")
		# « before » is the state the turn FOUND, and the snapshot the first: a second would stop « go back »
		self.assertEqual(workspace.site_before[self.page_a], first_draft)
		self.assertNotEqual(first_draft, frappe.db.get_value("Builder Page", self.page_a, "draft_blocks"))
		self.assertEqual(workspace.revert_snapshot, "snapshot-of-a")
		self.assertIsNone(workspace.pre_turn_state)
		self.assertEqual(workspace.site_snapshots, {self.page_a: "snapshot-of-a"})

	def test_the_page_the_turn_is_on_is_not_reopened(self):
		workspace = self.workspace()
		workspace.open_working_page(self.turn)
		tree = workspace.tree

		self.assertEqual(workspace.switch_page(self.turn, self.page_a), "")

		self.assertIs(workspace.tree, tree)
		self.assertEqual(len(workspace.held_locks), 1)

	def test_close_frees_every_lock_of_the_turn(self):
		workspace = self.workspace()
		workspace.open_working_page(self.turn)
		workspace.switch_page(self.turn, self.page_b)
		self.assertEqual(len(workspace.held_locks), 2)

		workspace.close(self.turn)

		self.assertEqual(workspace.held_locks, [])
		self.assertFalse(locks.held(locks.page_key(self.page_a)))
		self.assertFalse(locks.held(locks.page_key(self.page_b)))


class TestAPageAnotherTurnIsEditing(SiteWorkspaceCase):
	def test_the_turn_does_not_start_on_a_page_that_is_locked(self):
		self.lock_page_elsewhere(self.page_a)
		workspace = self.workspace()

		with self.assertRaises(TurnBlocked):
			workspace.open_working_page(self.turn)
		self.assertEqual(workspace.held_locks, [])

	def test_switching_to_a_locked_page_fails_and_leaves_the_open_page_as_it_was(self):
		workspace = self.workspace()
		workspace.open_working_page(self.turn)
		workspace.revert_snapshot = "snapshot-of-a"
		self.lock_page_elsewhere(self.page_b)
		tree, state = workspace.tree, workspace.pre_turn_state

		result = workspace.switch_page(self.turn, self.page_b)

		self.assertTrue(result.startswith("FAILED"), result)
		self.assertIn(self.page_b, result)
		self.assertIn("another AI task", result)
		# the page the turn works on is still the first, with its tree, state and snapshot
		self.assertEqual(workspace.page_id, self.page_a)
		self.assertIs(workspace.tree, tree)
		self.assertEqual(workspace.pre_turn_state, state)
		self.assertEqual(workspace.revert_snapshot, "snapshot-of-a")
		# nothing of the refused page was kept
		self.assertEqual(self.held_by(workspace), [locks.page_key(self.page_a)])
		self.assertNotIn(self.page_b, workspace.site_before)

	def test_the_lock_of_the_other_turn_is_not_ours_to_free(self):
		workspace = self.workspace()
		workspace.open_working_page(self.turn)
		self.lock_page_elsewhere(self.page_b)
		workspace.switch_page(self.turn, self.page_b)

		workspace.close(self.turn)

		self.assertFalse(locks.held(locks.page_key(self.page_a)))
		self.assertTrue(locks.held(locks.page_key(self.page_b)))

	def test_a_refusal_is_not_final(self):
		workspace = self.workspace()
		workspace.open_working_page(self.turn)
		token = self.lock_page_elsewhere(self.page_b)
		self.assertTrue(workspace.switch_page(self.turn, self.page_b).startswith("FAILED"))

		# the other turn is done: the page opens, and the refused attempt left no half-opened page in the way
		locks.release(locks.page_key(self.page_b), token)
		self.assertEqual(workspace.switch_page(self.turn, self.page_b), "")
		self.assertEqual(workspace.page_id, self.page_b)
		self.assertEqual(self.held_by(workspace), [locks.page_key(self.page_a), locks.page_key(self.page_b)])


class TestTheTurnsEventsGoToTheConversation(SiteWorkspaceCase):
	def test_the_channel_is_the_conversation_never_the_page(self):
		workspace = self.workspace()

		self.assertEqual(workspace.event_channel("a-chat"), "a-chat")
		# a turn with no conversation falls back on the home, never on an editor's page
		self.assertEqual(workspace.event_channel(None), site_home(PROFILE))
		self.assertFalse(workspace.off_screen)

	def test_the_editors_workspace_listens_on_its_home_and_the_tabs_does_not(self):
		editor = PageWorkspace(page_home(self.page_a))

		self.assertEqual(editor.event_channel("a-chat"), page_home(self.page_a))

	def test_a_canvas_event_names_the_page_and_no_channel_of_its_own(self):
		workspace = self.workspace()

		workspace.emit_to_canvas(self.turn, "tool_batch", operations=[{"tool_name": "add_block"}])

		self.turn.events.emit.assert_called_once_with(
			"tool_batch", page_id=self.page_a, operations=[{"tool_name": "add_block"}]
		)

	def test_a_canvas_event_reaches_the_conversation_and_not_an_editor_open_on_the_page(self):
		workspace = self.workspace()
		events = TurnEvents("Administrator", "a-chat", workspace.event_channel("a-chat"))

		with patch("frappe.publish_realtime") as published:
			workspace.emit_to_canvas(SimpleNamespace(events=events), "tool_batch", operations=[])

		published.assert_called_once()
		self.assertEqual(published.call_args.args[0], "ai_chat_tool_batch_a-chat")
		self.assertEqual(published.call_args.args[1]["page_id"], self.page_a)

	def test_the_editors_canvas_event_reaches_the_editor_of_the_page(self):
		editor = PageWorkspace(page_home(self.page_a))
		events = TurnEvents("Administrator", "a-chat", editor.event_channel("a-chat"))

		with patch("frappe.publish_realtime") as published:
			editor.emit_to_canvas(SimpleNamespace(events=events), "tool_batch", operations=[])

		self.assertEqual(published.call_args.args[0], f"ai_chat_tool_batch_{page_home(self.page_a)}")


class TestThePageToolsRunInASiteTurn(SiteWorkspaceCase):
	"""Upstream's page tools wait for an open workspace (`require_workspace`, `is_open`) and are refused with "this turn
	has no working page yet" until it is. The site workspace opens its pages in its own `open_working_page`, so it
	has to say so: without it Nora could read a site's pages and write none of them."""

	def test_the_workspace_is_open_once_it_works_on_a_page_and_not_after_close(self):
		workspace = self.workspace()
		self.assertFalse(workspace.is_open)

		workspace.open_working_page(self.turn)
		self.assertTrue(workspace.is_open)

		workspace.close(self.turn)
		self.assertFalse(workspace.is_open)

	def test_moving_to_another_page_keeps_it_open(self):
		workspace = self.workspace()
		workspace.open_working_page(self.turn)

		self.assertEqual(workspace.switch_page(self.turn, self.page_b), "")
		self.assertTrue(workspace.is_open)

	def test_a_conversation_with_no_page_yet_opens_when_it_takes_one(self):
		workspace = SiteWorkspace(site_home(PROFILE), profile=PROFILE, page_id=None)
		self.addCleanup(workspace.close, self.turn)
		workspace.open_working_page(self.turn)
		self.assertFalse(workspace.is_open)

		self.assertEqual(workspace.switch_page(self.turn, self.page_a), "")
		self.assertTrue(workspace.is_open)

	def test_the_page_tools_are_not_refused_as_having_no_working_page(self):
		workspace = self.workspace()
		runner = AgentRunner("hi", model="m", api_key="k", workspace=workspace)
		workspace.open(runner)

		for name in ("edit_page", "generate_page", "set_page_script"):
			with self.subTest(name):
				try:
					out = str(runner.run_op({"tool_name": name, "args": {}}))
				except Exception as error:  # the tool ran, and empty arguments are no use to it: it was not refused
					out = repr(error)
				self.assertNotIn("has no working page yet", out)

