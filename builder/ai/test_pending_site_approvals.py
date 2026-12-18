# //// Neoffice — added file (no upstream equivalent): the cards of our tools that need the person's
# //// approval. They sit in their own file so that ai/test_pending.py stays upstream's, byte for byte.
"""A card is keyed by the name of the tool that asked (upstream's approval model): the loop raises it with
`request_confirmation`, and `apply_pending_action` finds the tool by that name and runs its handler once, with
the args the card saved.

Ours: `delete_site`, `create_site_form` and `update_site_form`. The confirm endpoint also reads the kind, to
hold a deleted site to the right to delete it instead of the Builder's settings: the kind is the tool's name,
and a tool renamed would silently get the settings' gate."""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import frappe
from frappe.tests import IntegrationTestCase

from builder import site_forms
from builder.ai.agent import loop, pending
from builder.ai.agent.loop import AgentRunner
from builder.ai.agent.pending import PendingAction
from builder.ai.agent.registry import build_default_registry
from builder.ai.session import AISession
from builder.site_ai.nora import site_delete

OURS = ("delete_site", "create_site_form", "update_site_form")
MADE = {"name": "zz-form", "title": "ZZ Test form"}


class FormsKept(IntegrationTestCase):
	"""The registry of a site that keeps forms, whatever this test site's theme is."""

	def setUp(self):
		patcher = patch.object(site_forms, "available", return_value=True)
		patcher.start()
		self.addCleanup(patcher.stop)


class TestTheLoopRaisesTheCardOfOurTools(FormsKept):
	def turn(self):
		registry = build_default_registry()
		turn = SimpleNamespace(tools=registry, workspace=None, skill_missing=lambda tool: None)
		turn.tool_context = turn
		return turn

	def test_the_card_is_raised_under_the_tools_name_and_nothing_is_written(self):
		for name in OURS:
			with self.subTest(tool=name):
				turn = self.turn()
				proposal = PendingAction("ZZ Test: do it?", {"what": name})
				with (
					patch.object(turn.tools.get(name), "needs_approval", return_value=proposal),
					patch.object(loop, "request_confirmation") as request,
					patch.object(turn.tools.get(name), "handler") as write,
				):
					ended = AgentRunner.handle_terminal(turn, {"tool_name": name, "args": {"what": name}})

				self.assertIsNone(ended)
				request.assert_called_once_with(turn, name, "ZZ Test: do it?", {"what": name})
				write.assert_not_called()

	def test_a_proposal_that_declines_is_told_to_the_model_and_raises_no_card(self):
		for name in OURS:
			with self.subTest(tool=name):
				turn = self.turn()
				with (
					patch.object(turn.tools.get(name), "needs_approval", return_value="DECLINED: ZZ Test."),
					patch.object(loop, "request_confirmation") as request,
					patch.object(turn.tools.get(name), "handler") as write,
				):
					told = AgentRunner.handle_terminal(turn, {"tool_name": name, "args": {}})

				self.assertEqual(told, "DECLINED: ZZ Test.")
				request.assert_not_called()
				write.assert_not_called()


class TestTheCardIsStoredUnderItsKind(IntegrationTestCase):
	def test_the_card_keeps_the_tools_name_as_its_kind(self):
		session = AISession.create({"home": "dashboard"})
		events = MagicMock(timeline=[])
		ctx = SimpleNamespace(session_id=session.name, events=events, trace=[], loop_model="m")
		payload = {"site": "ZZ Test site", "only": False, "page": "", "channel": "", "question": "Delete?"}

		pending.request_confirmation(ctx, "delete_site", "Delete?", payload)

		card = frappe.get_all(
			"Builder AI Message",
			filters={"session": session.name},
			fields=["status", "metadata_json"],
		)[0]
		meta = json.loads(card.metadata_json)
		self.assertEqual(card.status, "pending_action")
		self.assertEqual((meta["kind"], meta["payload"]), ("delete_site", payload))
		sent = events.emit.call_args
		self.assertEqual(sent.args[0], "clarify")
		self.assertEqual(sent.kwargs["pending_action"], {"kind": "delete_site", "payload": payload})


class TestApplyRunsTheHandlerOfOurTools(FormsKept):
	def test_a_deleted_site_goes_through_the_deletion_of_the_site(self):
		payload = {"site": "ZZ Test site", "page": "", "channel": ""}
		with patch.object(site_delete, "apply_delete_site", return_value="ZZ Test gone") as delete:
			result = pending.apply_pending_action("delete_site", payload)

		self.assertEqual(result, "ZZ Test gone")
		delete.assert_called_once_with(payload)

	def test_a_new_form_is_made_then_given_its_questions(self):
		questions = [{"label": "ZZ Test phone", "type": "Data"}]
		payload = {
			"preset": "steps",
			"title": "ZZ Test form",
			"website_profile": "ZZ Test site",
			"questions": questions,
		}
		with (
			patch.object(site_forms, "create_form", return_value=MADE) as make,
			patch.object(site_forms, "change_form", return_value=MADE) as change,
		):
			result = pending.apply_pending_action("create_site_form", payload)

		make.assert_called_once_with("steps", "ZZ Test form", "ZZ Test site")
		change.assert_called_once_with("zz-form", {"add_questions": questions})
		self.assertIn("ZZ Test form", result)
		self.assertIn("zz-form", result)

	def test_a_new_form_with_no_question_of_its_own_is_made_as_the_preset_says(self):
		with (
			patch.object(site_forms, "create_form", return_value=MADE) as make,
			patch.object(site_forms, "change_form") as change,
		):
			pending.apply_pending_action("create_site_form", {})

		# no preset: the one with steps; no title and no site: the theme names them
		make.assert_called_once_with("steps", None, None)
		change.assert_not_called()

	def test_a_form_is_changed_with_its_settings_questions_to_add_and_to_remove(self):
		question = {"label": "ZZ Test budget", "type": "Select"}
		saved = {"title": "ZZ Test form", "fields": [1, 2, 3]}
		with patch.object(site_forms, "change_form", return_value=saved) as change:
			result = pending.apply_pending_action(
				"update_site_form",
				{
					"form": "zz-form",
					"settings": {"title": "ZZ Test renamed"},
					"add_questions": [question],
					"remove_questions": ["phone"],
				},
			)

		change.assert_called_once_with(
			"zz-form",
			{"title": "ZZ Test renamed", "add_questions": [question], "remove_questions": ["phone"]},
		)
		self.assertIn("ZZ Test form", result)
		self.assertIn("3", result)


class TestACardOfAFormWhereTheSiteKeepsNone(IntegrationTestCase):
	def test_it_is_refused_and_nothing_is_written(self):
		# the registry leaves the tools out there, so a card of theirs has nothing to run
		with (
			patch.object(site_forms, "available", return_value=False),
			patch.object(site_forms, "create_form", side_effect=AssertionError("must not run")),
			patch.object(site_forms, "change_form", side_effect=AssertionError("must not run")),
		):
			for kind in ("create_site_form", "update_site_form"):
				with self.subTest(kind=kind), self.assertRaises(frappe.ValidationError):
					pending.apply_pending_action(kind, {"form": "zz-form", "preset": "simple"})
