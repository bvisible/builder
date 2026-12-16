# //// Neoffice — added file (no upstream equivalent): what the site editor's Footer screen reads and saves.
"""The footer's columns are a menu; its words and switches are the site's settings."""

import frappe
from frappe.tests.utils import FrappeTestCase

from builder.hf_utils.header_footer import get_header_footer_config, render_footer
from builder.site_editor import footer, menus

CONFIG = "Website Header Footer Config"
VISITOR = "essais+site-footer-visitor@neoemail.ch"


class TestSiteEditorFooter(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		config = frappe.get_single(CONFIG)
		config.header_menu = config.footer_menu = None
		config.footer_menu_source = "Custom links"
		config.copyright_text = None
		config.set("menu_items", [])
		config.set("footer_links", [])
		config.save()

	def test_a_site_without_footer_links_gets_an_empty_menu_to_fill(self):
		found = footer.read()

		self.assertTrue(found["menu"])
		self.assertEqual(menus.read(found["menu"])["entries"], [])
		self.assertEqual(frappe.get_single(CONFIG).footer_menu, found["menu"])

	def test_a_column_and_its_link_show_in_the_footer_of_the_site(self):
		menu = footer.read()["menu"]

		column = menus.save_entry(menu, menu, {"title": "Essai column"})
		menus.save_entry(menu, column, {"title": "Essai link", "link_type": "url", "link_url": "/essai-link"})

		html = render_footer(get_header_footer_config())
		self.assertIn("Essai column", html)
		self.assertIn("/essai-link", html)

	def test_a_link_that_gets_links_under_it_stays_in_the_footer(self):
		menu = footer.read()["menu"]
		home = menus.save_entry(
			menu, menu, {"title": "Essai home", "link_type": "url", "link_url": "/essai-home"}
		)

		menus.save_entry(menu, home, {"title": "Essai under", "link_type": "url", "link_url": "/essai-under"})

		html = render_footer(get_header_footer_config())
		self.assertIn('href="/essai-home"', html)
		self.assertIn('href="/essai-under"', html)

	def test_the_words_and_switches_are_saved(self):
		footer.read()

		footer.save(
			{"footer_description": "Made by hand", "copyright_text": "© {year} Essai", "show_social_links": 1}
		)

		config = frappe.get_single(CONFIG)
		self.assertEqual(config.footer_description, "Made by hand")
		self.assertEqual(config.copyright_text, "© {year} Essai")
		self.assertEqual(config.show_social_links, 1)

	def test_a_brace_typed_in_the_copyright_line_stays_on_the_page(self):
		footer.read()

		footer.save({"copyright_text": "© {annee} Essai {year} {site_name} { seule"})

		html = render_footer(get_header_footer_config())
		self.assertIn("{annee}", html)
		self.assertIn("{ seule", html)
		self.assertNotIn("{year}", html)
		self.assertNotIn("{site_name}", html)

	def test_nothing_else_of_the_configuration_can_be_written(self):
		footer.read()
		before = frappe.get_single(CONFIG).footer_html

		footer.save({"footer_html": "<script>alert(1)</script>", "show_footer_html": 1})

		config = frappe.get_single(CONFIG)
		self.assertEqual(config.footer_html, before)
		self.assertFalse(config.show_footer_html)

	def test_an_unknown_layout_is_refused(self):
		footer.read()

		self.assertRaises(frappe.ValidationError, footer.save, {"footer_template": "Invented"})

	def test_a_visitor_and_a_portal_account_are_refused(self):
		if not frappe.db.exists("User", VISITOR):
			frappe.get_doc(
				{"doctype": "User", "email": VISITOR, "first_name": "Essai", "send_welcome_email": 0}
			).insert(ignore_permissions=True)
		self.addCleanup(frappe.set_user, "Administrator")
		for who in (VISITOR, "Guest"):
			frappe.set_user(who)
			self.assertRaises(frappe.PermissionError, footer.read)
			self.assertRaises(frappe.PermissionError, footer.save, {"footer_description": "x"})
