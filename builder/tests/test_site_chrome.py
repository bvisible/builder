# //// Neoffice — added file (no upstream equivalent): the chrome the site's pages get from builder/overrides/site_chrome.py,
# //// and the footer's legal row.
import unittest
from unittest.mock import patch

import frappe

from builder.overrides import site_chrome


class TestTheLegacyChromeIsGone(unittest.TestCase):
	"""The legacy site chrome (a site_config key, the webshop's page helper, a CSS stack) is removed: the hook does what
	it does for every site, key or no key."""

	def test_the_module_keeps_no_legacy_part(self):
		for name in ("get_builder_component_html", "LEGACY_FIXES_CSS"):
			self.assertFalse(hasattr(site_chrome, name), name)

	def test_the_key_changes_nothing(self):
		context = frappe._dict()
		for conf in ({}, {"builder_legacy_site_chrome": 1}):
			with (
				patch.dict(frappe.conf, conf),
				patch.object(site_chrome, "_inject_config_chrome") as config,
				patch.object(frappe, "call", side_effect=AssertionError("no helper of another app is asked")),
			):
				site_chrome.inject_site_chrome(context)
			config.assert_called_once_with(context)

	def test_the_patch_that_installed_its_templates_is_gone(self):
		import importlib.util

		self.assertIsNone(importlib.util.find_spec("builder.builder.patches.add_llm_chrome_web_templates"))
		with open(frappe.get_app_path("builder", "patches.txt"), encoding="utf-8") as patches:
			self.assertNotIn("add_llm_chrome_web_templates", patches.read())


# //// Neoffice — added tests (2026-09-15): the footer's legal row. A site that HAS a privacy
# //// policy must let a visitor reach it from every page, and a shop without its terms in the
# //// footer is refused by the payment providers.
class TestFooterLegalRow(unittest.TestCase):
	def _links(self, rows, columns=None, profile="A Storefront"):
		from builder.hf_utils import header_footer

		config = frappe._dict({"website_profile": profile})
		with (
			patch.object(header_footer.frappe.db, "exists", side_effect=lambda dt, name=None: dt == "DocType" and name == "Builder Page"),
			patch.object(header_footer.frappe, "get_all", return_value=rows),
		):
			return header_footer._legal_links(config, columns or {})

	def test_the_legal_pages_are_found_by_route_and_ordered(self):
		rows = [
			{"route": "privacy-policy", "page_title": "Politique de confidentialité"},
			{"route": "home", "page_title": "Accueil"},
			{"route": "terms-conditions", "page_title": "Conditions générales"},
		]
		self.assertEqual(
			[("/terms-conditions", "Conditions générales"), ("/privacy-policy", "Politique de confidentialité")],
			[(row["url"], row["label"]) for row in self._links(rows)],
		)

	def test_a_page_the_client_already_placed_is_not_repeated(self):
		rows = [{"route": "terms-conditions", "page_title": "CGV"}, {"route": "privacy-policy", "page_title": "Confidentialité"}]
		columns = {"Legal": [frappe._dict({"url": "/terms-conditions", "label": "CGV"})]}
		self.assertEqual(["/privacy-policy"], [row["url"] for row in self._links(rows, columns)])

	def test_a_site_without_legal_pages_gets_no_row(self):
		self.assertEqual([], self._links([{"route": "home", "page_title": "Accueil"}]))

	def test_a_client_site_never_links_the_hosts_own_web_pages(self):
		"""Web Page is instance-wide: on a multi-site instance the host's terms would end up at
		the foot of every client site, under their name."""
		from builder.hf_utils import header_footer

		seen = []

		def get_all(doctype, **kwargs):
			seen.append(doctype)
			return [{"route": "terms-conditions", "page_title": "CGV", "title": "CGV"}]

		with (
			patch.object(header_footer.frappe.db, "exists", return_value=True),
			patch.object(header_footer.frappe, "get_all", side_effect=get_all),
		):
			header_footer._legal_links(frappe._dict({"website_profile": "A Storefront"}), {})
			self.assertEqual(["Builder Page"], seen)
			seen.clear()
			header_footer._legal_links(frappe._dict({}), {})
			self.assertEqual(["Builder Page", "Web Page"], seen)
