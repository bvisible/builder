# //// Neoffice — added file (no upstream equivalent)
"""The footer draws the opening hours of whoever keeps them: an app that declares the hook `opening_hours_provider`
answers first, the webshop's hours stand otherwise."""

import unittest
from unittest.mock import patch

import frappe

from builder.hf_utils import header_footer

STUB = "builder/tests/templates/opening_hours_stub.html"
PROVIDER = "builder.tests.test_footer_opening_hours.provide"
NOTHING = "builder.tests.test_footer_opening_hours.provide_nothing"


def provide():
	return {"hours": frappe._dict(configured=True, title="Provided hours"), "template": STUB}


def provide_nothing():
	return None


def hooks_with(*providers):
	real = frappe.get_hooks

	def get_hooks(hook=None, *args, **kwargs):
		if hook == "opening_hours_provider":
			return list(providers)
		return real(hook, *args, **kwargs)

	return patch.object(header_footer.frappe, "get_hooks", side_effect=get_hooks)


class TestFooterOpeningHours(unittest.TestCase):
	def test_an_app_that_keeps_the_hours_answers_first(self):
		with hooks_with(PROVIDER):
			block = header_footer._opening_hours_for_footer({"show_opening_hours": 1})
		self.assertEqual((block["hours"].title, block["template"]), ("Provided hours", STUB))

	def test_a_provider_with_nothing_leaves_it_to_the_webshop(self):
		apps = ["frappe", "builder"]
		with hooks_with(NOTHING), patch.object(header_footer.frappe, "get_installed_apps", return_value=apps):
			self.assertIsNone(header_footer._opening_hours_for_footer({"show_opening_hours": 1}))

	def test_a_footer_that_shows_no_hours_asks_nobody(self):
		with hooks_with(PROVIDER):
			self.assertIsNone(header_footer._opening_hours_for_footer({}))

	def test_the_footer_draws_the_providers_block(self):
		config = frappe.new_doc("Website Header Footer Config")
		config.show_opening_hours = 1
		config.opening_hours_display = "Full week"
		with hooks_with(PROVIDER):
			html = header_footer.render_footer(config)
		self.assertIn('<p class="stub-hours">Provided hours full</p>', html)
