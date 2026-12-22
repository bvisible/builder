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
