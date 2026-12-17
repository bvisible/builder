# //// Neoffice — added file (no upstream equivalent): the five blocks a shop's own footer had and the Builder's did not.
"""A shop's footer showed its contact, its payment methods, its VAT number, its Pinterest page and free opening hours;
the Builder's showed none of them, so a shop could not move to the Builder's footer without losing them. Each block is
drawn only when it is filled (the contact when it is also switched on), as in the shop; what a person types is text, never
markup; and a second site never inherits the first one's contact and legal details."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from builder.hf_utils.header_footer import get_header_footer_config, render_footer
from builder.site_editor import appearance, footer
from builder.tests.test_site_chrome_variant import _Doc

CONFIG = "Website Header Footer Config"
TEMPLATES = ("Minimal", "Standard", "Centered", "Extended")
NOT_PUBLIC = (
	"javascript:alert(1)",
	"/private/files/essai.png",
	"data:image/png;base64,AAAA",
	"https://elsewhere.example/essai.png",
	'/files/essai.png" onerror="alert(1)',
	"/files/../private/files/essai.png",
)


def footer_of(template="Standard", **values):
	"""The footer a site with these settings draws (nothing is written)."""
	config = frappe.new_doc(CONFIG)
	config.footer_template = template
	for field, value in values.items():
		config.set(field, value)
	return render_footer(config)


class TestTheBlocksAreDrawnWhenFilled(FrappeTestCase):
	def test_a_footer_with_none_of_the_blocks_draws_none_of_them(self):
		# the contact of the business is on file on most sites: it stays out of the footer until it is switched on
		html = footer_of(
			business_phone="079 123 45 67", business_email="info@essai.ch", business_address="Rue Essai 1"
		)

		for marker in ("site-footer__details", "site-footer__facts", 'href="tel:', 'href="mailto:'):
			self.assertNotIn(marker, html)

	def test_the_contact_block_shows_what_the_site_publishes_when_it_is_switched_on(self):
		html = footer_of(
			show_footer_contact=1,
			business_phone="+41 79 123 45 67",
			business_email="info@essai.ch",
			business_address="Rue Essai 1, 1000 Lausanne",
		)

		self.assertIn('class="site-footer__contact"', html)
		self.assertIn('href="tel:+41791234567"', html)
		self.assertIn("+41 79 123 45 67", html)
		self.assertIn('href="mailto:info@essai.ch"', html)
		self.assertIn("Rue Essai 1, 1000 Lausanne", html)

	def test_a_contact_block_with_nothing_to_show_is_not_drawn(self):
		self.assertNotIn("site-footer__contact", footer_of(show_footer_contact=1))

	def test_the_free_hours_keep_their_lines(self):
		html = footer_of(footer_hours_text="Lu - Ve : 8 h - 17 h\nSa : 9 h - 12 h")

		self.assertLess(html.index("Lu - Ve : 8 h - 17 h"), html.index("Sa : 9 h - 12 h"))
		self.assertEqual(html.count('class="site-footer__hours-line"'), 2)

	def test_the_payment_methods_image_is_drawn_when_it_is_a_public_file(self):
		html = footer_of(footer_payment_image="/files/essai-payments.png")

		self.assertIn('class="site-footer__payments"', html)
		self.assertIn('src="/files/essai-payments.png"', html)

	def test_an_image_that_is_not_a_public_file_is_not_drawn(self):
		for address in NOT_PUBLIC:
			self.assertNotIn("site-footer__payments", footer_of(footer_payment_image=address), address)

	def test_the_vat_number_is_drawn(self):
		html = footer_of(vat_number="CHE-123.456.789 TVA")

		self.assertIn('class="site-footer__vat"', html)
		self.assertIn("CHE-123.456.789 TVA", html)

	def test_every_footer_layout_carries_the_blocks(self):
		for template in TEMPLATES:
			html = footer_of(
				template,
				show_footer_contact=1,
				business_email="info@essai.ch",
				footer_hours_text="Lu - Ve : 8 h - 17 h",
				footer_payment_image="/files/essai-payments.png",
				vat_number="CHE-123.456.789 TVA",
			)
			for text in (
				'href="mailto:info@essai.ch"',
				"Lu - Ve : 8 h - 17 h",
				'src="/files/essai-payments.png"',
				"CHE-123.456.789 TVA",
			):
				self.assertIn(text, html, template)

	def test_what_is_typed_is_text_never_markup(self):
		html = footer_of(
			show_footer_contact=1,
			business_address="<script>alert(1)</script>Rue 1",
			business_phone="079 <b>1</b>",
			footer_hours_text="<img src=x onerror=alert(1)>",
			vat_number="<i>CHE</i>",
		)

		for markup in ("<script>alert(1)", "<b>1", "<img src=x", "<i>CHE"):
			self.assertNotIn(markup, html)
		# the person who typed it sees it as typed
		self.assertIn("&lt;script&gt;", html)


class TestPinterest(FrappeTestCase):
	def test_pinterest_is_a_social_link_like_the_others(self):
		config = frappe.new_doc(CONFIG)
		config.show_social_links = 1
		config.instagram_url = "https://www.instagram.com/essai/"
		config.pinterest_url = "https://www.pinterest.com/essai/"

		self.assertEqual([link["platform"] for link in config.get_social_links()], ["instagram", "pinterest"])

	def test_the_footer_draws_it_with_its_icon(self):
		html = footer_of(show_social_links=1, pinterest_url="https://www.pinterest.com/essai/")

		self.assertIn('href="https://www.pinterest.com/essai/"', html)
		self.assertRegex(html, r"(?s)social-link--pinterest.*?<svg")

	def test_the_networks_switched_off_leave_it_out(self):
		html = footer_of(show_social_links=0, pinterest_url="https://www.pinterest.com/essai/")

		self.assertNotIn("social-link--pinterest", html)

	def test_the_site_says_the_page_is_its_own(self):
		from builder.site_graph import site_graph

		config = frappe.new_doc(CONFIG)
		config.logo_text = "Essai"
		config.pinterest_url = "https://www.pinterest.com/essai/"

		# the shop's app may type the node an OnlineStore: it is found by its identity, not by its type
		organization = next(
			node for node in site_graph(config)["@graph"] if node["@id"].endswith("/#organization")
		)

		self.assertIn("https://www.pinterest.com/essai/", organization["sameAs"])

	def test_a_generated_site_drops_a_placeholder_it_inherited(self):
		from builder.site_ai.nora.site_builder import drop_inherited_social_links
		from builder.tests.test_social_links import Config

		config = Config(pinterest_url="#")

		self.assertEqual(drop_inherited_social_links(config, {}), ["pinterest_url"])

	def test_the_appearance_screen_reads_and_saves_it(self):
		frappe.set_user("Administrator")
		self.assertIn("pinterest_url", appearance.read())

		appearance.save({"pinterest_url": "https://www.pinterest.com/essai/"})

		self.assertEqual(frappe.get_single(CONFIG).pinterest_url, "https://www.pinterest.com/essai/")
		self.assertRaises(frappe.ValidationError, appearance.save, {"pinterest_url": "javascript:alert(1)"})


class TestTheFooterScreen(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")

	def test_the_screen_reads_the_blocks(self):
		found = footer.read()

		for field in (
			"show_footer_contact",
			"business_phone",
			"business_email",
			"business_address",
			"footer_hours_text",
			"footer_payment_image",
			"vat_number",
		):
			self.assertIn(field, found)

	def test_the_screen_saves_the_blocks_and_the_site_shows_them(self):
		footer.read()

		footer.save(
			{
				"show_footer_contact": 1,
				"business_phone": "+41 79 123 45 67",
				"business_email": "info@essai.ch",
				"business_address": "Rue Essai 1, 1000 Lausanne",
				"footer_hours_text": "Lu - Ve : 8 h - 17 h",
				"footer_payment_image": "/files/essai-payments.png",
				"vat_number": "CHE-123.456.789 TVA",
			}
		)

		config = frappe.get_single(CONFIG)
		self.assertEqual(config.show_footer_contact, 1)
		self.assertEqual(config.business_email, "info@essai.ch")
		self.assertEqual(config.vat_number, "CHE-123.456.789 TVA")
		html = render_footer(get_header_footer_config())
		for text in (
			'href="tel:+41791234567"',
			"Lu - Ve : 8 h - 17 h",
			"/files/essai-payments.png",
			"CHE-123.456.789",
		):
			self.assertIn(text, html)

	def test_the_payment_image_can_be_taken_away(self):
		footer.read()
		footer.save({"footer_payment_image": "/files/essai-payments.png"})

		footer.save({"footer_payment_image": ""})

		self.assertFalse(frappe.get_single(CONFIG).footer_payment_image)

	def test_a_value_the_footer_could_not_show_is_refused(self):
		footer.read()

		for values in (
			{"business_email": "not an email"},
			{"business_phone": "call me maybe"},
			{"vat_number": "x" * 41},
			{"footer_hours_text": "x" * 501},
			*({"footer_payment_image": address} for address in NOT_PUBLIC),
		):
			self.assertRaises(frappe.ValidationError, footer.save, values)

	def test_markup_is_taken_out_when_the_hours_are_saved(self):
		footer.read()

		footer.save({"footer_hours_text": "<b>Lu</b> - Ve\n<script>x</script>", "vat_number": "<i>CHE</i> 1"})

		config = frappe.get_single(CONFIG)
		self.assertNotIn("<", config.footer_hours_text)
		self.assertIn("Lu - Ve", config.footer_hours_text)
		self.assertNotIn("<", config.vat_number)


FIELDS = [
	SimpleNamespace(fieldname="primary_color", fieldtype="Color"),
	SimpleNamespace(fieldname="show_footer_contact", fieldtype="Check"),
	SimpleNamespace(fieldname="footer_hours_text", fieldtype="Small Text"),
	SimpleNamespace(fieldname="footer_payment_image", fieldtype="Attach Image"),
	SimpleNamespace(fieldname="vat_number", fieldtype="Data"),
	SimpleNamespace(fieldname="website_profile", fieldtype="Link"),
]
OF_THE_FIRST_SITE = {
	"primary_color": "#E85D2B",
	"show_footer_contact": 1,
	"footer_hours_text": "Lu - Ve : 8 h - 17 h",
	"footer_payment_image": "/files/essai-payments.png",
	"vat_number": "CHE-123.456.789 TVA",
}


class TestANewSiteDoesNotInheritThem(unittest.TestCase):
	"""A site made from the main site's settings must not publish the main site's VAT number, hours or payment methods:
	another business's legal details on a site is worse than an empty field."""

	def bootstrap(self, make):
		single = _Doc(FIELDS, OF_THE_FIRST_SITE)
		created = _Doc(FIELDS)

		def exists(doctype, name=None):
			return doctype == "DocType"

		with (
			patch.object(frappe.db, "exists", side_effect=exists),
			patch.object(frappe, "get_single", return_value=single),
			patch.object(frappe, "new_doc", return_value=created),
			patch.object(frappe.db, "commit"),
			patch.object(frappe, "get_doc", return_value=created),
			patch.object(frappe, "only_for"),
			patch.object(frappe, "log_error"),
		):
			make("A Storefront")
		return created

	def test_the_generator_starts_a_site_without_them(self):
		from builder import api

		created = self.bootstrap(api._get_site_chrome_config)

		for field in ("show_footer_contact", "footer_hours_text", "footer_payment_image", "vat_number"):
			self.assertFalse(created.get(field), field)
		self.assertEqual(created.get("primary_color"), "#E85D2B")

	def test_the_editor_starts_a_site_without_them(self):
		from builder.hf_utils import chrome_api

		created = self.bootstrap(chrome_api._write_doc)

		for field in ("show_footer_contact", "footer_hours_text", "footer_payment_image", "vat_number"):
			self.assertFalse(created.get(field), field)
		self.assertEqual(created.get("primary_color"), "#E85D2B")


class TestTheHelpers(unittest.TestCase):
	def test_a_phone_number_is_dialled_without_its_spaces(self):
		from builder.hf_utils.footer_details import phone_href

		self.assertEqual(phone_href("+41 79 123 45 67"), "tel:+41791234567")
		self.assertEqual(phone_href("079 123 45 67"), "tel:0791234567")
		self.assertEqual(phone_href("no number"), "")

	def test_only_a_public_file_is_an_image(self):
		from builder.hf_utils.footer_details import public_image

		self.assertEqual(public_image("/files/a b.png"), "/files/a b.png")
		self.assertEqual(public_image(""), "")
		for address in NOT_PUBLIC:
			self.assertEqual(public_image(address), "", address)
