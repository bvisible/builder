# //// Neoffice — added file (no upstream equivalent): "the shop" is wherever the shop app serving the site lists it.
"""Menus, buttons, the page of a wrong address and what Nora writes send a visitor to the shop's products list: the
webshop's `/all-products` unless the shop app that serves the site says otherwise through its header bridge."""

import importlib
from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from builder import page_header, shop_routes
from builder.hf_utils.menu_integration import get_site_type_menu_defaults
from builder.site_ai.nora import site_builder
from builder.site_ai.prompts.system_prompts import get_page_generation_prompt
from builder.site_menu.chrome import with_menus
from builder.site_menu.tree import tree

BRIDGE = "builder.shop_routes.get_shop_bridge"
SHOP = {"name": "another-shop", "catalogue_url": "/products"}


def serving(bridge):
	return patch(BRIDGE, return_value=bridge)


class TestWhereTheShopListsItsProducts(FrappeTestCase):
	def test_without_a_shop_app_the_webshops_address_stands(self):
		with serving(None):
			self.assertEqual(shop_routes.get_listing_route(), "/all-products")

	def test_a_shop_app_says_its_own(self):
		with serving(SHOP):
			self.assertEqual(shop_routes.get_listing_route(), "/products")

	def test_a_bridge_that_does_not_say_leaves_the_webshops_address(self):
		with serving({"name": "another-shop"}):
			self.assertEqual(shop_routes.get_listing_route(), "/all-products")

	def test_a_shop_is_there_when_the_webshop_is_installed_or_a_shop_app_answers(self):
		with patch("frappe.get_installed_apps", return_value=["frappe", "builder"]):
			with serving(None):
				self.assertFalse(shop_routes.has_shop())
			with serving(SHOP):
				self.assertTrue(shop_routes.has_shop())
		with patch("frappe.get_installed_apps", return_value=["frappe", "webshop"]), serving(None):
			self.assertTrue(shop_routes.has_shop())


class TestWhatLeadsThere(FrappeTestCase):
	def test_the_menu_a_shop_site_starts_with_leads_to_the_products_list(self):
		with serving(SHOP):
			urls = [entry["url"] for entry in get_site_type_menu_defaults("ecommerce")]
		self.assertIn("/products", urls)
		self.assertNotIn("/all-products", urls)

		with serving(None):
			urls = [entry["url"] for entry in get_site_type_menu_defaults("ecommerce")]
		self.assertIn("/all-products", urls)

	def test_the_shop_crumb_leads_to_it_and_the_list_is_no_parent(self):
		context = frappe._dict(parents=[{"label": "Catalogue", "route": "products"}])

		with serving(SHOP):
			crumbs = page_header._shop_trail(context, "Oak table")

		self.assertEqual(crumbs[1], {"label": "Shop", "url": "/products"})
		self.assertEqual([crumb["label"] for crumb in crumbs], ["Home", "Shop", "Oak table"])

	def test_what_nora_writes_for_a_shop_names_the_products_list(self):
		with serving(SHOP):
			prompts = [
				get_page_generation_prompt("a shop", "Shop", kind)
				for kind in ("accueil_ecommerce", "collection")
			]

		for prompt in prompts:
			self.assertIn("Full shop link: /products", prompt)
			self.assertNotIn("/all-products", prompt)

	def test_nora_counts_another_shop_app_as_a_shop(self):
		with patch("frappe.get_installed_apps", return_value=["frappe", "builder"]), serving(SHOP):
			self.assertTrue(site_builder._webshop_installed())
		with patch("frappe.get_installed_apps", return_value=["frappe", "builder"]), serving(None):
			self.assertFalse(site_builder._webshop_installed())


class TestTheMenuWithoutAShop(FrappeTestCase):
	"""Every instance is born with « Boutique » in its menu: where no shop serves the site, the entry would open a page that
	does not exist. It is not drawn, and it is not deleted: a shop that opens finds it in its place."""

	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("menu_without_a_shop")
		self.addCleanup(frappe.db.rollback, save_point="menu_without_a_shop")
		self.menu = self.entry("Menu principal")
		self.entry("Accueil", "/")
		self.shop = self.entry("Boutique", "/all-products")

	def entry(self, title, url=None, parent=None):
		values = {"doctype": "Site Menu", "title": title}
		if url:
			values.update(link_type="url", link_url=url, parent_site_menu=parent or self.menu)
		return frappe.get_doc(values).insert().name

	def drawn(self, shop=False):
		with patch("builder.shop_routes.has_shop", return_value=shop):
			return [(node.label, node.url) for node in tree(self.menu)]

	def test_the_entry_to_the_shop_is_drawn_while_one_serves_the_site(self):
		self.assertEqual(self.drawn(shop=True), [("Accueil", "/"), ("Boutique", "/all-products")])

	def test_it_is_not_drawn_where_none_does_and_stays_in_the_menu(self):
		self.assertEqual(self.drawn(), [("Accueil", "/")])
		self.assertTrue(frappe.db.exists("Site Menu", self.shop))

	def test_an_entry_with_others_under_it_stays_as_their_heading(self):
		self.entry("Nos marques", "/nos-marques", parent=self.shop)
		self.assertEqual(self.drawn(), [("Accueil", "/"), ("Boutique", "")])

	def test_a_page_of_the_site_at_that_address_keeps_its_entry(self):
		frappe.get_doc(
			{"doctype": "Builder Page", "page_title": "Nos produits", "route": "all-products", "published": 1}
		).insert()
		self.assertEqual(self.drawn(), [("Accueil", "/"), ("Boutique", "/all-products")])

	def test_a_site_whose_lists_are_still_flat_does_the_same(self):
		rows = [frappe._dict(label="Accueil", url="/"), frappe._dict(label="Boutique", url="/all-products")]
		for shop, urls in ((True, ["/", "/all-products"]), (False, ["/"])):
			with patch("builder.shop_routes.has_shop", return_value=shop):
				config = with_menus(frappe._dict(menu_items=list(rows), footer_links=list(rows)))
			self.assertEqual([row.url for row in config.menu_items], urls)
			self.assertEqual([row.url for row in config.footer_links], urls)


class TestThePageOfAWrongAddress(FrappeTestCase):
	def setUp(self):
		self.page = importlib.import_module("builder.www.404")
		self.addCleanup(setattr, frappe.local, "request", getattr(frappe.local, "request", None))

	def context_for(self, path):
		frappe.local.request = SimpleNamespace(path=path)
		context = frappe._dict()
		self.page.get_context(context)
		return context

	def test_a_route_of_the_webshop_is_coming_soon_where_no_shop_serves_the_site(self):
		with patch("frappe.get_installed_apps", return_value=["frappe", "builder"]), serving(None):
			self.assertTrue(self.context_for("/orders").is_reserved)

	def test_it_is_a_wrong_address_where_another_shop_app_serves_the_site(self):
		with patch("frappe.get_installed_apps", return_value=["frappe", "builder"]), serving(SHOP):
			self.assertFalse(self.context_for("/orders").is_reserved)
