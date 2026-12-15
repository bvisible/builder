# //// Neoffice — added file (no upstream equivalent). A parameter of a component can name the function that lists its
# //// choices (`choices_from`, like the shop's categories for the products carousel, the forms of the site for the
# //// form include). The assistant reads that list (`_with_listed_choices`); the editor's panel is the other reader:
# //// it is given `builder.api.get_site_components`, and a box with no `choices` is drawn as a free text. This holds
# //// that the panel is given the list, for a person who holds only the Website Manager role (the shop's categories of the
# //// products carousel are one case of it: the form include is the other, and is always there).
import uuid

import frappe
from frappe.tests.roles import as_role
from frappe.tests.utils import FrappeTestCase

from builder import api
from builder.site_ai import components


def staff_account():
	"""An account with the role that opens the editor, and no more (never System Manager)."""
	email = f"essais+builder-choices-{uuid.uuid4().hex[:8]}@neoemail.ch"
	user = frappe.get_doc(
		{
			"doctype": "User",
			"email": email,
			"first_name": "Choices",
			"send_welcome_email": 0,
			"user_type": "System User",
		}
	)
	user.append("roles", {"role": "Website Manager"})
	user.insert(ignore_permissions=True)
	return user.name


def declared_with_a_source():
	return [(c.path, p["name"]) for c in components.catalogue() for p in c.params if p.get("choices_from")]


class TestTheEditorPanelIsGivenTheListedChoices(FrappeTestCase):
	def setUp(self):
		self.user = staff_account()
		self.addCleanup(frappe.delete_doc, "User", self.user, force=True, ignore_permissions=True)

	def listing(self):
		with as_role(self.user):
			return api.get_site_components()

	def test_a_box_that_names_a_source_comes_with_its_choices(self):
		wanted = declared_with_a_source()
		if not wanted:
			self.skipTest("no installed app declares a parameter with a source of choices")
		seen = {(c["path"], p["name"]): p for c in self.listing() for p in c["params"]}
		for key in wanted:
			param = seen[key]
			self.assertIn("choices", param, f"{key}: the panel would draw a free text")
			for choice in param["choices"]:
				self.assertEqual(set(choice), {"value", "label"}, key)
