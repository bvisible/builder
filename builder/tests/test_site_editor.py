# //// Neoffice — added file (no upstream equivalent): the first call of the site editor, the one editor of menus,
# //// footer, appearance and information pages that Builder and the shop both open.
"""Who receives the editor, in which language, and which build of it."""

import hashlib
import tempfile
from pathlib import Path
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from builder.site_editor import api, permissions

MANAGER = "essais+site-editor-manager@neoemail.ch"
PORTAL = "essais+site-editor-portal@neoemail.ch"
OTHER_APP = "essais+site-editor-other-app@neoemail.ch"


def account(email: str, roles: tuple = ()) -> str:
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": "Site editor test", "send_welcome_email": 0}
		).insert()
	frappe.get_doc("User", email).add_roles(*roles)
	return email


class TestSiteEditorBoot(FrappeTestCase):
	def setUp(self):
		account(MANAGER, ("Website Manager",))
		account(PORTAL)
		account(OTHER_APP, ("Report Manager",))
		self.lang = frappe.local.lang
		self.addCleanup(setattr, frappe.local, "lang", self.lang)
		self.addCleanup(frappe.set_user, "Administrator")

	def test_a_visitor_is_refused(self):
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			api.boot()

	def test_a_portal_account_is_refused(self):
		frappe.set_user(PORTAL)
		with self.assertRaises(frappe.PermissionError):
			api.boot()

	def test_a_website_manager_receives_their_language_and_its_strings(self):
		frappe.set_user(MANAGER)
		frappe.local.lang = "fr"

		boot = api.boot()

		self.assertEqual(boot["lang"], "fr")
		self.assertGreater(len(boot["messages"]), 100)
		self.assertIn("asset_url", boot)

	def test_an_app_opens_the_editor_to_a_role_of_its_own(self):
		frappe.set_user(OTHER_APP)
		with self.assertRaises(frappe.PermissionError):
			api.boot()

		hooks = frappe.get_hooks

		def with_the_app(hook=None, *args, **kwargs):
			return ["Report Manager"] if hook == permissions.ROLES_HOOK else hooks(hook, *args, **kwargs)

		with patch.object(permissions.frappe, "get_hooks", with_the_app):
			self.assertIn("messages", api.boot())

	def test_the_editor_is_addressed_by_its_content(self):
		with tempfile.TemporaryDirectory() as folder:
			bundle = Path(folder) / "site-editor.js"
			with patch.object(api, "bundle_path", lambda: bundle):
				self.assertIsNone(api.asset_url())

				bundle.write_bytes(b"window.NeoSiteEditor = {}")
				content = hashlib.md5(bundle.read_bytes()).hexdigest()[:10]

				self.assertEqual(api.asset_url(), f"/assets/builder/site_editor/site-editor.js?v={content}")
