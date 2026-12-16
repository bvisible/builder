# //// Neoffice — added file (no upstream equivalent): what the site editor's Appearance screen reads and saves.
"""The brand of a site: its logo, colours, fonts, corners and social addresses, and nothing else."""

import frappe
from frappe.tests.utils import FrappeTestCase

from builder.site_editor import appearance

CONFIG = "Website Header Footer Config"
VISITOR = "essais+site-look-visitor@neoemail.ch"


class TestSiteEditorAppearance(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")

	def test_the_screen_gets_the_brand_of_the_site_and_what_can_be_chosen(self):
		found = appearance.read()

		for field in ("primary_color", "background_color", "heading_font", "body_font", "radius_style"):
			self.assertIn(field, found)
		self.assertIn("Rounded", found["choices"]["radius_style"])
		self.assertIn("logo", found)

	def test_colours_fonts_and_corners_are_saved(self):
		font = appearance.read()["choices"]["heading_font"][1]

		appearance.save(
			{
				"primary_color": "#2f4a3a",
				"header_bg_color": "#fbf8f1",
				"heading_font": font,
				"radius_style": "Rounded",
			}
		)

		config = frappe.get_single(CONFIG)
		self.assertEqual((config.primary_color, config.header_bg_color), ("#2f4a3a", "#fbf8f1"))
		self.assertEqual((config.heading_font, config.radius_style), (font, "Rounded"))

	def test_an_invented_font_gets_no_stylesheet(self):
		self.assertRaises(frappe.ValidationError, appearance.fonts, "Invented", "Inter")

	def test_only_a_colour_is_written_as_a_colour(self):
		# the colours are printed inside the page's <style> block
		for value in ("red;} body{display:none", "</style><script>alert(1)</script>", "#12"):
			self.assertRaises(frappe.ValidationError, appearance.save, {"primary_color": value})

	def test_a_font_or_a_corner_that_does_not_exist_is_refused(self):
		for field in ("heading_font", "body_font", "radius_style"):
			self.assertRaises(frappe.ValidationError, appearance.save, {field: "Invented"})

	def test_a_social_address_is_a_web_address(self):
		appearance.save({"instagram_url": "https://instagram.com/essai"})
		self.assertEqual(frappe.get_single(CONFIG).instagram_url, "https://instagram.com/essai")

		for value in ("javascript:alert(1)", "instagram.com/essai"):
			self.assertRaises(frappe.ValidationError, appearance.save, {"instagram_url": value})

	def test_an_address_already_there_does_not_block_the_rest_of_the_screen(self):
		# what a site generator leaves in a network it has no address for
		frappe.db.set_single_value("Website Header Footer Config", "facebook_url", "#")

		appearance.save({"facebook_url": "#", "primary_color": "#2f4a3a"})

		self.assertEqual(frappe.get_single("Website Header Footer Config").primary_color, "#2f4a3a")
		self.assertRaises(frappe.ValidationError, appearance.save, {"instagram_url": "#"})

	def test_nothing_else_of_the_configuration_can_be_written(self):
		before = frappe.get_single(CONFIG)

		appearance.save({"footer_html": "<script>alert(1)</script>", "header_layout": "Invented"})

		config = frappe.get_single(CONFIG)
		self.assertEqual(
			(config.footer_html, config.header_layout), (before.footer_html, before.header_layout)
		)

	def test_a_private_file_is_never_published_as_the_logo(self):
		self.assertRaises(frappe.ValidationError, appearance.set_logo, "/private/files/essai-payroll.pdf")

	def test_a_visitor_and_a_portal_account_are_refused(self):
		if not frappe.db.exists("User", VISITOR):
			frappe.get_doc(
				{"doctype": "User", "email": VISITOR, "first_name": "Essai", "send_welcome_email": 0}
			).insert(ignore_permissions=True)
		self.addCleanup(frappe.set_user, "Administrator")
		for who in (VISITOR, "Guest"):
			frappe.set_user(who)
			self.assertRaises(frappe.PermissionError, appearance.read)
			self.assertRaises(frappe.PermissionError, appearance.save, {"primary_color": "#000000"})
			self.assertRaises(frappe.PermissionError, appearance.set_logo, "/files/essai.png")
