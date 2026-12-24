# //// Neoffice — added file (no upstream equivalent): the hook `page_header_off` (builder/overrides/site_chrome.py).
"""The page header steps aside on a page whose own app prints its title (24.12.2026). The answer has to be known before the
breadcrumb trail is written into <head>: asked later, the page kept a trail for a band it does not draw. Nothing is written."""

import unittest
from unittest.mock import patch

import frappe

from builder.overrides import site_chrome

TRAIL = '<script type="application/ld+json">{}</script>'


def prints_its_own_title(context):
	return context.get("path") == "own-title"


def says_nothing(context):
	return None


class TestPageHeaderOff(unittest.TestCase):
	def draw(self, path: str, hooks: tuple = ("says_nothing", "prints_its_own_title")) -> frappe._dict:
		"""The context of a page of the site after the hook, with the trail its band would have written."""
		context = frappe._dict(path=path, head_include="", navbar_template="Kept", footer_template="Kept")
		methods = [f"{__name__}.{name}" for name in hooks]
		real = frappe.get_hooks

		def get_hooks(hook=None, *args, **kwargs):
			return methods if hook == "page_header_off" else real(hook, *args, **kwargs)

		def trail(context):
			return "" if context.get("show_page_header") is False else TRAIL

		config = {"header_layout": "Classic"}
		with (
			patch("builder.hf_utils.header_footer.get_header_footer_config", return_value=config),
			patch("builder.page_header.breadcrumb_ld", side_effect=trail),
			patch("builder.page_header.band_draws", return_value={"trail": False, "title": False}),
			patch.object(frappe, "get_hooks", side_effect=get_hooks),
		):
			site_chrome.inject_site_chrome(context)
		return context

	def test_a_page_that_prints_its_own_title_has_no_header_and_no_trail(self):
		context = self.draw("own-title")
		self.assertIs(context.show_page_header, False)
		self.assertEqual(context.head_include, "")

	def test_every_other_page_keeps_its_header(self):
		context = self.draw("contact")
		self.assertIsNone(context.show_page_header)
		self.assertEqual(context.head_include, TRAIL)

	def test_a_site_whose_apps_say_nothing_is_unchanged(self):
		context = self.draw("own-title", hooks=())
		self.assertIsNone(context.show_page_header)
		self.assertEqual(context.head_include, TRAIL)
