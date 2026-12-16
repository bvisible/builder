# //// Neoffice — added file (no upstream equivalent): who the site editor answers.
"""Every method the site editor offers over the web refuses a portal account and a visitor, whatever it is called
with. The methods are found, not listed: a new one is checked the day it is written."""

import importlib
import inspect
import pkgutil

import frappe
from frappe.tests.utils import FrappeTestCase

import builder.site_editor

PORTAL = "essais+site-rights-portal@neoemail.ch"
# something of the type a method asks for, so that the refusal comes from the right check and not from its arguments
SAMPLES = {str: "x", int: 1, float: 1.0, bool: True, dict: {}, list: []}


def methods():
	for found in pkgutil.iter_modules(builder.site_editor.__path__):
		module = importlib.import_module(f"builder.site_editor.{found.name}")
		for name, method in inspect.getmembers(module, inspect.isfunction):
			if method.__module__ == module.__name__ and method in frappe.whitelisted:
				yield f"{module.__name__}.{name}", method


def arguments(method) -> dict:
	required = {}
	for name, parameter in inspect.signature(method).parameters.items():
		if parameter.default is parameter.empty:
			kind = getattr(parameter.annotation, "__origin__", parameter.annotation)
			required[name] = SAMPLES.get(kind, "x")
	return required


class TestSiteEditorRights(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.addCleanup(frappe.set_user, "Administrator")
		if not frappe.db.exists("User", PORTAL):
			frappe.get_doc(
				{"doctype": "User", "email": PORTAL, "first_name": "Essai", "user_type": "Website User"}
			).insert(ignore_permissions=True)

	def test_the_editor_offers_its_methods(self):
		self.assertGreater(len(list(methods())), 10)

	def test_a_portal_account_and_a_visitor_are_refused_everywhere(self):
		for user in (PORTAL, "Guest"):
			frappe.set_user(user)
			for path, method in methods():
				with self.subTest(user=user, method=path), self.assertRaises(frappe.PermissionError):
					method(**arguments(method))

	def test_no_method_of_the_editor_is_open_to_visitors(self):
		self.assertEqual([path for path, method in methods() if method in frappe.guest_methods], [])
