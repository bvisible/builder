# //// Neoffice — added file (no upstream equivalent): the title of a menu entry is plain text.
"""A title is read, never drawn as markup: no tag of it reaches a page, and an ampersand stays as typed."""

import frappe
from frappe.tests.utils import FrappeTestCase

from builder.site_menu import plain_text
from builder.site_menu.tree import tree


def menu_with(title: str) -> tuple[str, str]:
	"""A menu holding one entry titled ``title``; answers (menu, entry)."""
	root = frappe.get_doc({"doctype": "Site Menu", "title": f"Essai titles {frappe.generate_hash(length=6)}"})
	root.insert()
	entry = frappe.get_doc(
		{
			"doctype": "Site Menu",
			"title": title,
			"parent_site_menu": root.name,
			"link_type": "url",
			"link_url": "https://example.org/essai-titles",
		}
	)
	entry.insert()
	return root.name, entry.name


class TestSiteMenuTitles(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("site_menu_titles")
		self.addCleanup(frappe.db.rollback, save_point="site_menu_titles")

	def stored(self, title: str) -> str:
		_menu, entry = menu_with(title)
		return frappe.db.get_value("Site Menu", entry, "title")

	def test_an_ampersand_stays_as_typed(self):
		self.assertEqual(self.stored("Tom & Jerry"), "Tom & Jerry")

	def test_markup_goes_and_the_words_stay_with_the_ampersand_as_typed(self):
		self.assertEqual(self.stored("Tom & Jerry <b>gras</b>"), "Tom & Jerry gras")

	def test_a_tag_that_runs_code_never_reaches_the_page(self):
		menu, _entry = menu_with("<img src=x onerror=alert(1)>Offres")

		self.assertEqual([node.label for node in tree(menu)], ["Offres"])

	def test_a_lone_angle_bracket_cannot_open_a_tag(self):
		menu, _entry = menu_with("5 < 6 > 4")

		label = tree(menu)[0].label
		self.assertEqual((label, "<" in label, ">" in label), ("5 ‹ 6 › 4", False, False))

	def test_a_title_that_is_only_markup_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			menu_with("<img src=x>")

	def test_the_helper_reads_the_same(self):
		self.assertEqual(
			(plain_text("  <i>Hi</i> & bye "), plain_text(None), plain_text("<!-- x -->Y")),
			("Hi & bye", "", "Y"),
		)
