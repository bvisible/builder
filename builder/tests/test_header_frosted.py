# //// Neoffice — added file (no upstream equivalent): the "Frosted" header preset, the bar of the shop
# //// (2026-12-15). It is solid at the top of the page and, once scrolled, a veil of the page colour that
# //// blurs what slides under it, with a hairline below; the shop name is set in capitals.
import json
import os
import re
import unittest

import frappe

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def render_header(**context):
	base = {
		"layout": "B",
		"menu_position": "center",
		"icons": frappe._dict(),
		"logo": None,
		"cta": None,
		"colors": {},
		"menu_items": [],
		"sticky": 1,
		"header_style": "Frosted",
		"header_scroll": "Hide going down",
	}
	base.update(context)
	return frappe.render_template("builder/templates/includes/header_footer/header.html", base)


def render_styles():
	return frappe.render_template(
		"builder/templates/includes/header_footer/header_styles.html",
		{"colors": {"bg": "#ffffff", "text": "#141414"}, "hf_config": {}},
	)


def rule(css, selector):
	"""The declarations of the rule written exactly as `selector { ... }`."""
	found = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", css)
	return found.group(1) if found else ""


class TestFrostedHeader(unittest.TestCase):
	def test_both_chrome_doctypes_offer_the_preset(self):
		for folder in ("website_header_footer_config", "website_header_footer_variant"):
			path = os.path.join(HERE, "builder", "doctype", folder, f"{folder}.json")
			with open(path, encoding="utf-8") as f:
				field = next(x for x in json.load(f)["fields"] if x["fieldname"] == "header_style")
			self.assertIn("Frosted", field["options"].split("\n"), folder)
			self.assertEqual("Classic", field["default"], folder)

	def test_the_header_carries_the_preset_class(self):
		# the class attribute, not the script, which names the class too
		self.assertIn('class="site-header site-header--frosted', render_header())
		self.assertNotIn('class="site-header site-header--frosted', render_header(header_style="Classic"))

	def test_scrolled_the_bar_is_a_blurred_veil_with_a_hairline(self):
		block = rule(render_styles(), ".site-header--frosted.is-solid")

		self.assertIn("backdrop-filter: blur(", block)
		self.assertIn("-webkit-backdrop-filter: blur(", block)
		self.assertIn("border-bottom-color: var(--header-border)", block)
		self.assertIn("color-mix(", block)

	def test_at_the_top_the_bar_is_solid_with_a_hairline_that_cannot_be_seen_yet(self):
		block = rule(render_styles(), ".site-header--frosted")

		self.assertIn("border-bottom: 1px solid transparent", block)
		self.assertNotIn("backdrop-filter:", block)

	def test_the_shop_name_is_set_in_capitals_with_wide_tracking(self):
		block = rule(render_styles(), ".site-header--frosted .site-logo__text")

		self.assertIn("text-transform: uppercase", block)
		self.assertIn("letter-spacing: 0.1em", block)

	def test_on_a_phone_the_burger_leads_and_the_name_stays_centred(self):
		"""Layout B keeps its logo in the centre section, which the phone rules hid: the bar had no name at all."""
		css = render_styles()

		self.assertIn("display: flex", rule(css, '.site-header[data-layout="B"] .site-header__center'))
		container = rule(css, '.site-header--frosted[data-layout="B"] .site-header__container')
		self.assertIn("grid-template-columns: 1fr auto 1fr", container)
		self.assertIn(
			"grid-column: 1", rule(css, '.site-header--frosted[data-layout="B"] .site-header__burger')
		)
		self.assertIn(
			"grid-column: 2", rule(css, '.site-header--frosted[data-layout="B"] .site-header__center')
		)
		self.assertIn(
			"grid-column: 3", rule(css, '.site-header--frosted[data-layout="B"] .site-header__right')
		)

	def test_the_same_holds_when_a_long_menu_hands_the_bar_to_the_burger(self):
		css = render_styles()
		scope = '.site-header--frosted[data-layout="B"].is-collapsed'

		self.assertIn("grid-template-columns: 1fr auto 1fr", rule(css, scope + " .site-header__container"))
		self.assertIn("grid-column: 1", rule(css, scope + " .site-header__burger"))
		self.assertIn("display: none", rule(css, scope + " .site-header__left"))

	def test_the_bar_stays_in_the_flow_so_no_spacer_is_needed(self):
		# Floating and Transparent give their height back to the page; this one must not
		block = rule(render_styles(), ".site-header--frosted")

		self.assertIn("border-bottom", block)
		self.assertNotIn("margin-bottom", block)

	def test_the_script_veils_the_bar_from_eight_pixels_and_never_hides_it(self):
		script = render_header().split("<script>")[-1]

		self.assertIn('classList.contains("site-header--frosted")', script)
		self.assertIn("y > (frosted ? 8 : 24)", script)
		self.assertIn('if (frosted) mode = "Always visible";', script)
		self.assertIn("!transparent && !frosted && mode", script)

	def test_the_script_follows_a_body_that_scrolls_in_place_of_the_window(self):
		"""A generated page puts overflow-x: hidden on html and body, which makes the BODY the scroller: window.scrollY
		stays 0 and a scroll event does not bubble to window. The bar then never reacted (2026-12-15)."""
		script = render_header().split("<script>")[-1]

		self.assertIn("document.body.scrollTop", script)
		self.assertIn(
			'document.addEventListener("scroll", onScroll, { passive: true, capture: true })', script
		)
		self.assertNotIn('window.addEventListener("scroll"', script)
