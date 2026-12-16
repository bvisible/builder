# //// Neoffice — added file (no upstream equivalent): /site-editor/… , the one address of the site editor.
"""A link to a part of the site editor works for whoever follows it: it opens in Builder or in the shop."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from werkzeug.test import EnvironBuilder
from werkzeug.wrappers import Request

from builder.builder.doctype.builder_page.builder_page import resolve_path
from builder.site_editor import address
from builder.utils import get_builder_path
from builder.www import site_editor

VISITOR = "essais+site-address-visitor@neoemail.ch"


class TestSiteEditorAddress(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.addCleanup(frappe.set_user, "Administrator")

	def follow(self, rest: str) -> str:
		"""Where a visit of /site-editor/<rest> sends the signed-in person."""
		frappe.local.form_dict = frappe._dict({"app_path": rest})
		frappe.local.flags.redirect_location = None
		with self.assertRaises(frappe.Redirect):
			site_editor.get_context(frappe._dict())
		return frappe.local.flags.redirect_location

	def served(self, path: str) -> str:
		"""What answers a visit of ``path``: the routes are matched against the request."""
		request = Request(EnvironBuilder(path=f"/{path}").get_environ())
		with patch.object(frappe.local, "request", request, create=True):
			return resolve_path(path)

	def test_the_address_is_served(self):
		self.assertEqual(self.served("site-editor"), "site_editor")
		self.assertEqual(self.served("site-editor/pages/abc123"), "site_editor")

	def test_who_builds_pages_is_sent_to_builder(self):
		self.assertEqual(self.follow("pages/abc123"), f"/{get_builder_path()}/dashboard/site/pages/abc123")
		self.assertEqual(self.follow(""), f"/{get_builder_path()}/dashboard/site")

	def test_who_only_runs_the_shop_is_sent_to_the_shop(self):
		with (
			patch.object(address, "builds_pages", return_value=False),
			patch.object(address, "other_hosts", return_value=["/commera/storefront/site"]),
		):
			self.assertEqual(self.follow("menus/main"), "/commera/storefront/site/menus/main")

	def test_a_visitor_logs_in_first_and_comes_back(self):
		frappe.set_user("Guest")

		self.assertEqual(self.follow("footer"), "/login?redirect-to=/site-editor/footer")

	def test_an_account_that_does_not_edit_the_site_is_refused(self):
		if not frappe.db.exists("User", VISITOR):
			frappe.get_doc(
				{"doctype": "User", "email": VISITOR, "first_name": "Essai", "user_type": "Website User"}
			).insert(ignore_permissions=True)
		frappe.set_user(VISITOR)
		frappe.local.form_dict = frappe._dict({"app_path": "menus"})

		with self.assertRaises(frappe.PermissionError):
			site_editor.get_context(frappe._dict())

	def test_nothing_typed_in_the_address_leaves_the_editor(self):
		self.assertEqual(
			self.follow("pages/a b?x=1"), f"/{get_builder_path()}/dashboard/site/pages/a%20b%3Fx%3D1"
		)
