# //// Neoffice — added file (no upstream equivalent): our tools in the agent's registry, and which of them
# //// need the person's approval (delete_site, create_site_form, update_site_form).
"""Upstream's agent keeps one registry of tools. A tool the person approves first is `side="terminal"` with
`needs_approval`: the loop calls only that function, the card it returns ends the turn, and the tool's handler
runs once on Apply (`pending.apply_pending_action`). Ours that write something the person must agree to:

* `delete_site`: the site, its pages and its header and footer go;
* `create_site_form` and `update_site_form`: a form of the website is made or changed.

`list_site_forms` only reads. The form tools are offered only where the site keeps forms (the theme is
installed and migrated): a tool the model is offered and that can only refuse is a tool it keeps trying. Each
of ours says its step in the person's words, instead of the tool's name."""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from builder import site_forms
from builder.ai.agent import pending
from builder.ai.agent.registry import Tool, build_default_registry
from builder.ai.agent.tools import images
from builder.site_ai.nora.site_chat import OPEN_PAGE

SITE_FORM_TOOLS = ("list_site_forms", "create_site_form", "update_site_form")
APPROVED_FIRST = {
	"delete_site": pending.apply_delete_site,
	"create_site_form": pending.apply_create_site_form,
	"update_site_form": pending.apply_update_site_form,
}
STEPS = {
	"delete_site": ("Deleting the site", "Deleted the site"),
	"list_site_forms": ("Looking at the site's forms", "Looked at the site's forms"),
	"create_site_form": ("Preparing a new form", "Prepared a new form"),
	"update_site_form": ("Preparing a change to a form", "Prepared a change to a form"),
}


def registry_where_forms(are_kept: bool):
	with patch.object(site_forms, "available", return_value=are_kept):
		return build_default_registry()


class TestTheToolsThatNeedTheApproval(IntegrationTestCase):
	def setUp(self):
		self.registry = registry_where_forms(True)

	def test_each_is_a_terminal_tool_with_its_proposal_and_its_write(self):
		for name, handler in APPROVED_FIRST.items():
			with self.subTest(tool=name):
				tool = self.registry.get(name)
				self.assertIsNotNone(tool, f"{name} is not in the registry")
				self.assertEqual(tool.side, "terminal")
				self.assertTrue(callable(tool.needs_approval))
				# the write runs only on Apply, as the handler of the same tool
				self.assertIs(tool.handler, handler)
				self.assertFalse(tool.reads_only)

	def test_every_tool_that_needs_the_approval_is_terminal_and_has_its_write(self):
		with_approval = {name for name in self.registry.names() if self.registry.get(name).needs_approval}

		# upstream's own (create_doctype, seed_sample_data, connect_form, the settings...) and ours
		self.assertTrue(set(APPROVED_FIRST) <= with_approval)
		for name in with_approval:
			with self.subTest(tool=name):
				tool = self.registry.get(name)
				self.assertEqual(tool.side, "terminal")
				self.assertTrue(callable(tool.handler))

	def test_listing_the_forms_only_reads(self):
		tool = self.registry.get("list_site_forms")

		self.assertEqual(tool.side, "server")
		self.assertTrue(tool.reads_only)
		self.assertIsNone(tool.needs_approval)

	def test_a_server_tool_cannot_ask_for_the_approval(self):
		with self.assertRaises(ValueError):
			Tool(
				name="zz_test_server_deletion",
				side="server",
				description="",
				parameters={},
				handler=lambda ctx, args: "",
				needs_approval=lambda ctx, args: None,
			)

	def test_every_card_of_ours_is_one_the_confirm_endpoint_can_apply(self):
		# the card's kind is the tool's name, and apply_pending_action finds the tool by it
		for name in APPROVED_FIRST:
			with self.subTest(tool=name):
				self.assertEqual(self.registry.get(name).name, name)
		# a tool that only reads has no card to apply
		with patch.object(site_forms, "available", return_value=True):
			with self.assertRaises(frappe.ValidationError):
				pending.apply_pending_action("list_site_forms", {})


class TestTheFormToolsAreOfferedWhereTheSiteKeepsForms(IntegrationTestCase):
	def test_a_site_with_forms_has_the_three(self):
		registry = registry_where_forms(True)

		for name in SITE_FORM_TOOLS:
			self.assertIsNotNone(registry.get(name), name)

	def test_a_site_without_forms_has_none_of_them_and_still_deletes_a_site(self):
		registry = registry_where_forms(False)

		for name in SITE_FORM_TOOLS:
			self.assertIsNone(registry.get(name), name)
		self.assertIsNotNone(registry.get("delete_site"))

	def test_the_schemas_the_model_reads_leave_them_out_too(self):
		registry = registry_where_forms(False)

		offered = {schema["function"]["name"] for schema in registry.schemas()}

		self.assertFalse(offered & set(SITE_FORM_TOOLS))
		self.assertIn("delete_site", offered)


class TestEachOfOursSaysItsStep(IntegrationTestCase):
	def test_the_step_is_in_the_persons_words_not_the_tools_name(self):
		registry = registry_where_forms(True)

		for name, (running, done) in STEPS.items():
			with self.subTest(tool=name):
				tool = registry.get(name)
				self.assertEqual(tool.label, (running, done))
				self.assertEqual(tool.step_labels(None, {}), (running, done))

	def test_the_picture_and_the_page_of_the_site_do_too(self):
		for tool, (running, done) in (
			(images.generate_image, ("Drawing a picture", "Drew a picture")),
			(OPEN_PAGE, ("Opening a page of the site", "Opened a page of the site")),
		):
			with self.subTest(tool=tool.name):
				self.assertEqual(tool.step_labels(None, {}), (running, done))
