# //// Neoffice — added file (no upstream equivalent): the information and legal pages the site editor writes.
"""A page of text a manager of the site edits without the Builder's canvas: what it keeps of the text, when it goes
live, where it appears, and the sales terms, which are the ERP's own record."""

import json
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from builder.site_editor import menus, pages

CONFIG = "Website Header Footer Config"
VISITOR = "essais+site-pages-visitor@neoemail.ch"
SITE = "Essai site des pages"
TERMS = "_Test Site Editor Terms"
# where the function that says which terms are the site's is read from: its own module, and the pages' screen
SALES_TERMS = ("builder.site_editor.sales_terms.sales_terms", "builder.site_editor.pages.sales_terms")


def body_of(name: str, live: bool = False) -> str:
	"""The rich text of a page, as the draft (or the live page) holds it."""
	doc = frappe.get_doc("Builder Page", name)
	blocks = json.loads(doc.blocks if live else doc.draft_blocks or doc.blocks)
	return pages.text_block(blocks)["innerHTML"]


class TestSiteEditorPages(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")

	def information(self, title: str = "Essai questions", **values) -> str:
		name = pages.create("Information", title, **values)
		self.addCleanup(frappe.delete_doc, "Builder Page", name, force=True, ignore_permissions=True)
		return name

	def declare(self, name: str | None, shop: bool = True):
		for target in SALES_TERMS:
			declared = patch(target, return_value={"shop": shop, "name": name, "address": None})
			declared.start()
			self.addCleanup(declared.stop)

	def sales_terms(self, text: str = "<p>Essai: payable within 10 days.</p>", shop: bool = True):
		"""The record a buyer accepts, declared the way a shop declares it; without a shop, the ERP's default."""
		if not frappe.db.exists("DocType", "Terms and Conditions"):
			self.skipTest("no Terms and Conditions without ERPNext")
		if not frappe.db.exists("Terms and Conditions", TERMS):
			frappe.get_doc(
				{"doctype": "Terms and Conditions", "title": TERMS, "terms": text, "selling": 1}
			).insert(ignore_permissions=True)
		frappe.db.set_value("Terms and Conditions", TERMS, "terms", text)
		self.declare(TERMS, shop)

	def test_a_new_page_is_a_draft_with_one_text_at_an_address_made_from_its_title(self):
		name = self.information("Essai : livraison à domicile")

		found = pages.read(name)

		self.assertEqual((found["nature"], found["published"], found["editable"]), ("Information", 0, True))
		self.assertEqual(found["route"], "essai-livraison-a-domicile")
		self.assertEqual(found["html"], "")

	def test_a_second_page_of_the_same_name_gets_its_own_address(self):
		first, second = self.information("Essai double"), self.information("Essai double")

		self.assertNotEqual(pages.read(first)["route"], pages.read(second)["route"])

	def test_the_text_keeps_its_headings_lists_and_links_and_nothing_that_runs(self):
		name = self.information()

		pages.save(
			name,
			{
				"html": '<h1 style="color:red">Titre</h1><div onclick="x()">Un <strong>mot</strong></div>'
				'<ul><li><a href="https://example.com">ici</a></li><li><a href="javascript:x()">là</a></li></ul>'
				"<script>alert(1)</script><iframe src='//x'></iframe>"
			},
		)

		text = body_of(name)
		self.assertEqual(
			text,
			"<h2>Titre</h2><p>Un <strong>mot</strong></p>"
			'<ul><li><a href="https://example.com" rel="noopener">ici</a></li><li>là</li></ul>',
		)

	def test_no_text_and_no_title_can_hold_template_code(self):
		# the blocks of a page are rendered by Jinja: a manager of the site writes words, never code
		name = self.information()
		for html in (
			"<p>{{ frappe.session.user }}</p>",
			"<p>{% set a = 1 %}</p>",
			"<p>&#123;&#123; 7*7 }}</p>",
			"<p>{<span></span>{ 7*7 }}</p>",
			'<p><a href="https://x/{{ 1 }}">x</a></p>',
		):
			with self.subTest(html=html):
				self.assertRaises(frappe.ValidationError, pages.save, name, {"html": html})
		self.assertRaises(frappe.ValidationError, pages.save, name, {"title": "{{ 7*7 }}"})

	def test_a_designed_page_is_left_to_the_builder(self):
		page = frappe.get_doc(
			{"doctype": "Builder Page", "page_title": "Essai designed", "blocks": "[]"}
		).insert(ignore_permissions=True)
		self.addCleanup(frappe.delete_doc, "Builder Page", page.name, force=True, ignore_permissions=True)

		self.assertRaises(frappe.PermissionError, pages.read, page.name)
		self.assertRaises(frappe.PermissionError, pages.save, page.name, {"title": "Essai changed"})
		self.assertRaises(frappe.PermissionError, pages.publish, page.name)
		self.assertNotIn(page.name, [row["name"] for row in pages.overview()["pages"]])

	def test_a_published_page_keeps_its_text_until_the_next_publication(self):
		name = self.information()
		pages.save(name, {"html": "<p>Premier</p>"})
		pages.publish(name)

		pages.save(name, {"html": "<p>Second</p>"})

		self.assertEqual((body_of(name, live=True), body_of(name)), ("<p>Premier</p>", "<p>Second</p>"))
		self.assertTrue(pages.read(name)["has_draft"])
		pages.publish(name)
		self.assertEqual(body_of(name, live=True), "<p>Second</p>")
		pages.unpublish(name)
		self.assertEqual(pages.read(name)["published"], 0)

	def test_an_address_that_cannot_be_used_is_refused(self):
		first, second = self.information("Essai adresse"), self.information("Essai autre")
		for route in (
			"",
			"Essai Espace",
			"app/essai",
			"api",
			"essai?x=1",
			"../essai",
			pages.read(first)["route"],
		):
			with self.subTest(route=route):
				self.assertRaises(frappe.ValidationError, pages.save, second, {"route": route})

	def test_a_page_of_one_site_cannot_take_the_address_of_a_page_every_site_shows(self):
		shared = pages.read(self.information("Essai partagee"))["route"]

		self.assertRaises(frappe.ValidationError, pages.checked_route, shared, "Essai autre site")

	def test_the_pages_every_site_shows_are_listed_with_the_default_site_where_it_keeps_its_own_header(self):
		# the pages are told apart by the site only where the theme adds the field (as in the menus' tests)
		if not frappe.db.exists("DocType", menus.VARIANT) or not frappe.db.has_column(
			"Builder Page", "neo_website_profile"
		):
			self.skipTest("one site only")
		shared = self.information("Essai partagee liste")
		frappe.get_doc(
			{"doctype": menus.VARIANT, "website_profile": SITE, "header_layout": "Logo | Menu Right | Icons"}
		).insert(ignore_permissions=True, ignore_links=True)
		self.addCleanup(frappe.delete_doc, menus.VARIANT, SITE, force=True, ignore_permissions=True)

		asked = [page["name"] for page in pages.overview(profile=SITE)["pages"]]
		with patch.object(pages, "default_site", return_value=SITE):
			listed = [page["name"] for page in pages.overview(profile=SITE)["pages"]]
			main = [page["name"] for page in pages.overview(profile="")["pages"]]

		self.assertNotIn(shared, asked)
		self.assertIn(shared, listed)
		self.assertIn(shared, main)

	def test_a_published_page_that_moves_leaves_a_redirect(self):
		name = self.information("Essai ancienne adresse")
		pages.publish(name)
		frappe.get_website_settings("route_redirects")  # //// Neoffice — the settings are in memory, as after any visit

		pages.save(name, {"route": "essai-nouvelle-adresse"})

		target = frappe.db.get_value(
			"Website Route Redirect", {"source": "/essai-ancienne-adresse"}, "target"
		)
		self.assertEqual(target, "/essai-nouvelle-adresse")
		served = [rule.source for rule in frappe.get_website_settings("route_redirects")]
		self.assertIn("/essai-ancienne-adresse", served)

	def move_in(self, route: str = "essai-moved-in", **values) -> str:
		values = {
			"nature": "Information",
			"html": "<h2>Who</h2><p>We ship <strong>fast</strong>.</p>",
			"published": 1,
			**values,
		}
		name = pages.move_in("Essai moved in", route, **values)
		self.addCleanup(frappe.delete_doc, "Builder Page", name, force=True, ignore_permissions=True)
		return name

	def test_a_page_written_elsewhere_becomes_a_published_page_of_the_site(self):
		name = self.move_in(description="What it says", noindex=1)

		doc = frappe.get_doc("Builder Page", name)

		self.assertEqual(
			(doc.route, doc.page_title, doc.page_nature), ("essai-moved-in", "Essai moved in", "Information")
		)
		self.assertEqual((doc.published, doc.meta_description, doc.disable_indexing), (1, "What it says", 1))
		self.assertEqual(body_of(name, live=True), "<h2>Who</h2><p>We ship <strong>fast</strong>.</p>")
		self.assertTrue(pages.read(name)["editable"])

	def test_a_page_written_elsewhere_keeps_no_code_it_carried(self):
		name = self.move_in(html="<p>Hello</p><script>alert(1)</script><p>{{ frappe.db.sql('x') }}</p>")

		text = body_of(name, live=True)

		self.assertNotIn("script", text)
		self.assertNotIn("{{", text)

	def test_a_page_written_elsewhere_that_was_not_published_stays_a_draft(self):
		name = self.move_in("essai-moved-draft", published=0)

		doc = frappe.get_doc("Builder Page", name)

		self.assertEqual(doc.published, 0)
		self.assertIn("Who", body_of(name))

	def test_a_page_written_elsewhere_is_made_once(self):
		first = self.move_in("essai-moved-once")

		again = pages.move_in("Essai moved in", "essai-moved-once", html="<p>Other</p>")

		self.assertEqual(again, first)
		self.assertIn("Who", body_of(first, live=True))

	def test_a_page_written_elsewhere_at_an_address_the_editor_refuses_takes_a_free_one(self):
		name = self.move_in("Not A Valid Address!")

		self.assertEqual(frappe.db.get_value("Builder Page", name, "route"), "essai-moved-in")

	def test_a_legal_page_written_elsewhere_keeps_its_kind(self):
		name = self.move_in("essai-moved-legal", nature="Legal", legal_type="Privacy policy")

		found = pages.read(name)

		self.assertEqual((found["nature"], found["legal_type"]), ("Legal", "Privacy policy"))

	def test_the_sales_terms_page_shows_the_record_the_buyer_accepts(self):
		self.sales_terms()

		name = pages.create("Legal", "Essai conditions", legal_type="Terms of sale")
		self.addCleanup(frappe.delete_doc, "Builder Page", name, force=True, ignore_permissions=True)
		found = pages.read(name)

		self.assertEqual((found["source"], found["terms_name"]), ("terms", TERMS))
		self.assertIn("payable within 10 days", found["html"])
		self.assertIn("payable within 10 days", frappe.render_template(body_of(name), {}))

	def test_without_a_shop_the_terms_page_starts_with_its_own_text(self):
		"""The ERP's default terms are often the closing sentence of a quote: offered, never chosen for the person."""
		self.sales_terms("<p>Essai: kind regards.</p>", shop=False)

		name = pages.create("Legal", "Essai conditions sans boutique", legal_type="Terms of sale")
		self.addCleanup(frappe.delete_doc, "Builder Page", name, force=True, ignore_permissions=True)
		found = pages.read(name)

		self.assertEqual((found["source"], found["html"]), ("page", ""))
		self.assertIn("kind regards", found["terms"]["html"])

	def test_editing_the_sales_terms_edits_the_record(self):
		self.sales_terms()
		name = pages.create("Legal", "Essai conditions modifiables", legal_type="Terms of sale")
		self.addCleanup(frappe.delete_doc, "Builder Page", name, force=True, ignore_permissions=True)

		pages.save(name, {"source": "terms", "html": "<p>Essai: payable within 30 days.</p>"})

		self.assertIn("30 days", frappe.db.get_value("Terms and Conditions", TERMS, "terms"))
		self.assertEqual(body_of(name), pages.SALES_TERMS_CALL)

	def test_terms_the_editor_would_damage_are_edited_in_the_erp(self):
		self.sales_terms("<table><tbody><tr><td>Essai</td></tr></tbody></table>")
		name = pages.create("Legal", "Essai conditions en tableau", legal_type="Terms of sale")
		self.addCleanup(frappe.delete_doc, "Builder Page", name, force=True, ignore_permissions=True)

		self.assertFalse(pages.read(name)["editable"])
		self.assertRaises(
			frappe.ValidationError, pages.save, name, {"source": "terms", "html": "<p>Essai</p>"}
		)
		self.assertIn("<table>", frappe.db.get_value("Terms and Conditions", TERMS, "terms"))

	def test_the_footer_links_a_published_legal_page_by_itself(self):
		name = pages.create("Legal", "Essai mention particuliere", legal_type="Delivery")
		self.addCleanup(frappe.delete_doc, "Builder Page", name, force=True, ignore_permissions=True)
		from builder.hf_utils.header_footer import render_footer

		self.assertNotIn("/essai-mention-particuliere", render_footer(frappe.get_single(CONFIG)))
		pages.publish(name)

		self.assertIn("/essai-mention-particuliere", render_footer(frappe.get_single(CONFIG)))
		self.assertIn("footer", pages.read(name)["shown_in"])

	def test_a_shop_without_published_terms_is_told(self):
		self.declare(None)
		frappe.db.set_value("Builder Page", {"legal_type": "Terms of sale"}, "published", 0)

		self.assertTrue(pages.overview()["terms_missing"])

	def test_a_visitor_and_a_portal_account_are_refused(self):
		name = self.information()
		if not frappe.db.exists("User", VISITOR):
			frappe.get_doc(
				{"doctype": "User", "email": VISITOR, "first_name": "Essai", "send_welcome_email": 0}
			).insert(ignore_permissions=True)
		self.addCleanup(frappe.set_user, "Administrator")
		for who in (VISITOR, "Guest"):
			frappe.set_user(who)
			self.assertRaises(frappe.PermissionError, pages.overview)
			self.assertRaises(frappe.PermissionError, pages.read, name)
			self.assertRaises(frappe.PermissionError, pages.save, name, {"html": "<p>x</p>"})
			self.assertRaises(frappe.PermissionError, pages.create, "Information", "Essai")
			self.assertRaises(frappe.PermissionError, pages.publish, name)
