# //// Neoffice — added file (no upstream equivalent): the header when a shop other than the webshop serves the
# //// site (2026-12-15). The bar is one: the same markup on a Builder page and on the shop's pages, its cart, search
# //// and account leading to the shop that owns them, never to the webshop's API.
import unittest
from contextlib import contextmanager
from unittest.mock import patch

import frappe

from builder.hf_utils.header_footer import get_theme_css
from builder.hf_utils.header_footer import render_header as render_site_chrome
from builder.shop_bridge import get_shop_bridge

SHOP = {
	"name": "commera",
	"cart_url": "/cart",
	"search_url": "/search",
	"login_url": "/account/login",
	"account_url": "/account/dashboard",
	"orders_url": "/account/orders",
	"wishlist_url": "/account/wishlist",
	"head_html": '<script id="shop-sdk"></script>',
}
ICONS = {"search": 1, "user": 1, "wishlist": 1, "cart": 1}

# What the webshop's own components call: none of it may reach a bar the shop serves.
WEBSHOP_CALLS = (
	"webshop.webshop.shopping_cart.cart",
	"webshop.templates.pages.product_search",
	"webshop.webshop.utils.utils.get_user_header_info",
	"webshop.webshop.utils.cart_helpers",
)


def render_header(shop=None, shop_page=False, **icons):
	context = {
		"layout": "B",
		"menu_position": "center",
		"icons": frappe._dict({**ICONS, **icons}),
		"logo": None,
		"cta": None,
		"colors": {},
		"menu_items": [],
		"sticky": 1,
		"header_style": "Frosted",
		"header_scroll": "Hide going down",
		"shop": shop,
		"shop_page": shop_page,
	}
	return frappe.render_template("builder/templates/includes/header_footer/header.html", context)


@contextmanager
def the_webshops_app():
	"""The template global the webshop's app brings: the CI of this app does not install that one. A macro keeps the
	globals of its first drawing, so the templates are read again on the way in and out."""
	jenv = frappe.get_jenv()
	jenv.cache.clear()
	try:
		with patch.dict(jenv.globals, {"get_user_header_info": dict}):
			yield
	finally:
		jenv.cache.clear()


def fake_bridge(shop_page=False):
	return {"name": "fake", "shop_page": shop_page}


def broken_bridge(shop_page=False):
	raise RuntimeError("the shop is down")


class TestHeaderShopBridge(unittest.TestCase):
	def test_without_a_shop_the_bar_is_the_webshops(self):
		with the_webshops_app():
			html = render_header()

		for call in WEBSHOP_CALLS[:3]:
			self.assertIn(call, html)
		self.assertNotIn("data-shop-action", html)

	def test_with_a_shop_no_call_goes_to_the_webshop(self):
		html = render_header(shop=SHOP)

		for call in WEBSHOP_CALLS:
			self.assertNotIn(call, html)

	def test_the_icons_name_what_they_do_for_the_shop(self):
		html = render_header(shop=SHOP)

		for action in ("search", "cart", "wishlist"):
			self.assertIn(f'data-shop-action="{action}"', html)
		self.assertIn('href="/account/wishlist"', html)
		# the sign-in is the account button of a guest: the page is cached for every visitor, the browser settles who
		self.assertIn("setAttribute('data-shop-action', 'login')", html)

	def test_the_script_opens_the_shops_own_windows_or_goes_to_its_pages(self):
		script = render_header(shop=SHOP).split("<script>")[-1]

		for event in ("open-cart", "open-search", "open-auth"):
			self.assertIn(event, script)
		for url in ("/cart", "/search", "/account/login"):
			self.assertIn(url, script)
		self.assertIn("commera:cart-updated", script)

	def test_an_inline_search_bar_becomes_the_icon(self):
		html = render_header(shop=SHOP, search=0, search_bar=1, search_bar_full=1)

		self.assertNotIn("builder-search-bar", html)
		self.assertNotIn("site-header--with-search-bar", html)
		self.assertIn('data-shop-action="search"', html)

	def test_the_account_menu_leads_to_the_shops_pages(self):
		html = render_header(shop=SHOP)

		self.assertIn('href="/account/dashboard"', html)
		self.assertIn('href="/account/orders"', html)
		self.assertNotIn('href="/me"', html)
		self.assertNotIn('href="/orders"', html)

	def test_a_guest_signs_in_where_the_shop_asks(self):
		"""The account of a visitor reads the cookies Frappe leaves, as the cached page cannot know who it is for."""
		html = render_header(shop=SHOP)

		self.assertIn("full_name", html)
		self.assertNotIn("frappe.showLoginDialog", html)

	def test_the_shops_pages_do_not_load_its_sdk_twice(self):
		self.assertIn('id="shop-sdk"', render_header(shop=SHOP, shop_page=False))
		self.assertNotIn('id="shop-sdk"', render_header(shop=SHOP, shop_page=True))

	def test_on_the_shops_pages_its_windows_open_over_the_bar(self):
		# the shop's cart, search and sign-in windows sit at z-50: the bar (z-index 1000) must not stay above their veil
		on_the_shop = render_header(shop=SHOP, shop_page=True)
		elsewhere = render_header(shop=SHOP, shop_page=False)

		self.assertIn(".site-header{z-index:40}", on_the_shop)
		self.assertNotIn(".site-header{z-index:40}", elsewhere)

	def test_the_bar_leaves_its_height_to_the_builders_own_token(self):
		script = render_header(shop=SHOP).split("<script>")[-1]

		# The bar's height is the token the Builder already puts on :root (--header-height: Slim, Standard or Tall), which the
		# shop's sticky parts read. A script that wrote it back from the measured bar fed the bar's own height rule
		# (height: var(--header-height)) and made it grow by a pixel a turn.
		self.assertNotIn("--header-height", script)
		self.assertNotIn("ResizeObserver", script)

	def test_the_cart_is_not_asked_for_where_the_shop_refuses_it(self):
		asks = 'addEventListener("load", readCart)'
		self.assertIn(asks, render_header(shop=SHOP))
		self.assertNotIn(asks, render_header(shop={**SHOP, "cart_closed": True}))

	def test_the_bridge_is_the_one_a_shop_app_registers(self):
		with patch("frappe.get_hooks", return_value=["builder.tests.test_header_shop_bridge.fake_bridge"]):
			self.assertEqual(get_shop_bridge(shop_page=True), {"name": "fake", "shop_page": True})

	def test_no_shop_app_means_no_bridge(self):
		with patch("frappe.get_hooks", return_value=[]):
			self.assertIsNone(get_shop_bridge())

	def test_a_shop_that_fails_leaves_the_webshops_bar_not_a_broken_page(self):
		with patch("frappe.get_hooks", return_value=["builder.tests.test_header_shop_bridge.broken_bridge"]):
			with patch("frappe.log_error") as log:
				self.assertIsNone(get_shop_bridge())

		self.assertEqual(log.call_args[0][0], "Shop chrome bridge failed")

	def test_the_site_chrome_asks_the_shop_and_tells_it_whether_it_renders_the_page(self):
		config = frappe.new_doc("Website Header Footer Config")
		config.update({"header_layout": "Logo | Menu Center | Icons", "show_cart": 1, "show_user": 1})

		# the bench of this test has no webshop: the icons come from the shop too
		with patch("builder.shop_bridge.get_shop_bridge", return_value=SHOP):
			with patch("builder.hf_utils.header_footer.get_shop_bridge", return_value=SHOP) as bridge:
				html = render_site_chrome(config, shop_page=True)

		bridge.assert_called_once_with(shop_page=True)
		self.assertIn('data-shop-action="cart"', html)
		self.assertNotIn('id="shop-sdk"', html)

	def test_a_shop_makes_the_shop_icons_available_without_the_webshop(self):
		config = frappe.new_doc("Website Header Footer Config")
		config.update({"show_cart": 1, "show_user": 1, "show_wishlist": 1})

		with patch("frappe.get_installed_apps", return_value=["frappe", "builder"]):
			with patch("builder.shop_bridge.get_shop_bridge", return_value=SHOP):
				icons = config.get_visible_icons()
			# no shop registered: a bench that has one in its hooks must not decide this
			with patch("builder.shop_bridge.get_shop_bridge", return_value=None):
				bare = config.get_visible_icons()

		self.assertTrue(icons["cart"] and icons["user"] and icons["wishlist"])
		self.assertFalse(bare["cart"] or bare["wishlist"])
		self.assertTrue(bare["user"], "a customer signs in to their documents on a site with no shop too")


class TestTheSitesStyleOnAShopsPages(unittest.TestCase):
	"""The Builder's theme styles whole pages (body, headings, links, buttons, cards): sheets that are not in a
	cascade layer, so they beat the shop's own (layered) styles and recolour its links and buttons."""

	def theme(self, **kwargs):
		config = frappe.new_doc("Website Header Footer Config")
		return get_theme_css(config, **kwargs)

	def test_on_a_builder_page_the_theme_styles_the_page(self):
		css = self.theme()

		self.assertIn("a:where(:not(.u-btn))", css)
		self.assertIn("--radius-lg:", css)

	def test_on_a_shops_page_the_bar_keeps_its_variables_and_nothing_that_styles_the_page(self):
		css = self.theme(shop_page=True)

		for token in ("--primary-color:", "--body-font:", "--heading-font:", "--text-color:"):
			self.assertIn(token, css)
		self.assertNotIn("a:where(:not(.u-btn))", css)
		self.assertNotIn(".u-btn--primary {", css)
		self.assertNotIn("h1, h2, h3", css)
		# the shop sets its own radius scale under this name
		self.assertNotIn("--radius-lg:", css)

	def test_the_bar_of_a_shops_page_carries_no_page_style(self):
		config = frappe.new_doc("Website Header Footer Config")
		config.update({"header_layout": "Logo | Menu Center | Icons", "show_cart": 1})

		with patch("builder.shop_bridge.get_shop_bridge", return_value=SHOP):
			with patch("builder.hf_utils.header_footer.get_shop_bridge", return_value=SHOP):
				on_the_shop = render_site_chrome(config, shop_page=True)
				elsewhere = render_site_chrome(config, shop_page=False)

		self.assertNotIn("a:where(:not(.u-btn))", on_the_shop)
		self.assertIn("a:where(:not(.u-btn))", elsewhere)


class TestTheAccountButtonIsReachableByKeyboard(unittest.TestCase):
	"""The account trigger was a div: Tab went from the search to the cart and skipped it, so a visitor on a keyboard
	could not sign in from the bar. Each of its two views (visitor, signed-in) is a button now."""

	def tag(self, html, element_id):
		start = html.index(f'id="{element_id}"')
		return html[html.rindex("<", 0, start) : html.index(">", start) + 1]

	def test_each_view_of_the_account_is_a_focusable_button(self):
		for shop in (None, SHOP):
			html = render_header(shop=shop)
			for element_id in ("builder-user-login-view", "builder-user-logged-view"):
				with self.subTest(shop=bool(shop), view=element_id):
					tag = self.tag(html, element_id)
					self.assertIn('role="button"', tag)
					self.assertIn('tabindex="0"', tag)

	def test_enter_and_space_press_it(self):
		for shop in (None, SHOP):
			html = render_header(shop=shop)
			with self.subTest(shop=bool(shop)):
				self.assertIn("'keydown'", html)
				self.assertIn("e.key === 'Enter'", html)
				self.assertIn("e.key === ' '", html)

	def test_the_signed_in_view_says_it_opens_a_menu_and_whether_it_is_open(self):
		html = render_header(shop=SHOP)

		self.assertIn('aria-haspopup="true"', self.tag(html, "builder-user-logged-view"))
		self.assertIn("aria-expanded", html)

	def test_the_mobile_menus_close_button_is_translatable(self):
		html = render_header(shop=SHOP)

		self.assertIn(
			'aria-label="Close menu"', html
		)  # no catalogue on this bench: the source text, through _()
		source = open(
			frappe.get_app_path("builder", "templates", "includes", "header_footer", "header.html")
		).read()
		self.assertIn("aria-label=\"{{ _('Close menu') }}\"", source)
