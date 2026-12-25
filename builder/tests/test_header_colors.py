# //// Neoffice — added file (no upstream equivalent): the header colours of the site chrome.
import unittest
from types import SimpleNamespace

from builder.builder.doctype.website_header_footer_config.website_header_footer_config import (
	WebsiteHeaderFooterConfig,
	_contrast,
	_luminance,
	_readable_on,
)


class TestHeaderColors(unittest.TestCase):
	def test_luminance_and_contrast(self):
		self.assertAlmostEqual(_luminance("#ffffff"), 1.0, places=3)
		self.assertAlmostEqual(_luminance("#000"), 0.0, places=3)
		self.assertEqual(_luminance("not a colour"), 0.5)
		self.assertGreater(_contrast("#ffffff", "#000000"), 20)
		self.assertAlmostEqual(_contrast("#1b1f24", "#1b1f24"), 1.0, places=3)

	def test_a_cta_in_the_header_colour_falls_back_to_the_secondary(self):
		# a reseller site: a dark site whose primary IS the header background
		config = SimpleNamespace(header_bg_color="#1b1f24", header_text_color="#f5f5f5", primary_color="#1b1f24", secondary_color="#e578d1")
		colours = WebsiteHeaderFooterConfig.get_header_colors(config)
		self.assertEqual(colours["cta_bg"], "#e578d1")
		# a pale button takes a dark label, white would not read on pink
		self.assertEqual(colours["cta_text"], "#1f272e")

	def test_a_cta_that_stands_out_keeps_the_primary(self):
		config = SimpleNamespace(header_bg_color="#ffffff", header_text_color="#1a1a1a", primary_color="#6366f1", secondary_color="#e578d1")
		colours = WebsiteHeaderFooterConfig.get_header_colors(config)
		self.assertEqual(colours["cta_bg"], "#6366f1")
		self.assertEqual(colours["cta_text"], "#ffffff")

	def test_a_link_reads_on_the_page_background(self):
		from builder.hf_utils.header_footer import _link_colour

		# a dark site whose primary IS its background: the links take the secondary, as its token
		self.assertEqual(
			_link_colour({"background_color": "#1b1f24", "primary_color": "#1b1f24", "secondary_color": "#e578d1", "text_color": "#f5f5f5"}),
			"var(--secondary-color)",
		)
		# nothing else stands out: the page's own text colour
		self.assertEqual(
			_link_colour({"background_color": "#1b1f24", "primary_color": "#1b1f24", "secondary_color": "#1b1f24", "text_color": "#f5f5f5"}),
			"#f5f5f5",
		)
		# a primary that reads as text keeps its token
		self.assertEqual(
			_link_colour({"background_color": "#ffffff", "primary_color": "#1c3d52", "secondary_color": "#e578d1", "text_color": "#1a1a1a"}),
			"var(--primary-color)",
		)

	def test_a_link_is_text_and_reads_at_four_and_a_half(self):
		"""A light green primary left the shop's links at 2.9:1 on white (neoffice-maintenance#415):
		a link is deepened until it reads as text, and keeps the brand's hue."""
		from builder.hf_utils.header_footer import LINK_MIN_CONTRAST, _link_colour, _mix

		for primary in ("#37ac50", "#8a9b8c", "#e578d1", "#6366f1"):
			link = _link_colour({"background_color": "#ffffff", "primary_color": primary, "secondary_color": "#f3e9d9", "text_color": "#1f272e"})
			self.assertTrue(link.startswith("#"), f"{primary} -> {link}")
			self.assertGreaterEqual(_contrast(link, "#ffffff"), LINK_MIN_CONTRAST, f"{primary} -> {link}")
		# no darker than it needs: the indigo just under 4.5 takes the first step only
		self.assertEqual(
			_link_colour({"background_color": "#ffffff", "primary_color": "#6366f1", "text_color": "#1a1a1a"}),
			_mix("#6366f1", "#1a1a1a", 0.1),
		)
		# a sage whose site text is a mid grey still reads, and stays a sage
		sage = _link_colour({"background_color": "#ffffff", "primary_color": "#8a9b8c", "secondary_color": "#f3e9d9", "text_color": "#5c6b5e"})
		self.assertGreaterEqual(_contrast(sage, "#ffffff"), LINK_MIN_CONTRAST)
		self.assertNotEqual(sage, "#5c6b5e")

	def test_the_generic_link_rules_never_outrank_a_component(self):
		"""The page's link colours must stay at the weight of a bare `a`.

		Written `a:not(.u-btn):hover`, the exclusion weighed more than a class and beat
		the menu, the footer links and the header CTA, repainting all three on hover
		(2026-09-10). Every narrowing of these rules goes inside :where().
		"""
		import pathlib
		import re

		css = pathlib.Path(__file__).parent.parent.joinpath("templates/includes/header_footer/theme_variables.html").read_text()
		offenders = [
			selector
			for selector in re.findall(r"^\s*(a[^\s{,][^{,\n]*)\s*[,{]", css, re.M)
			if (":not(" in selector or "[" in selector) and ":where(" not in selector
		]
		self.assertEqual(offenders, [])

	def test_without_a_usable_secondary_the_header_text_is_the_button(self):
		config = SimpleNamespace(header_bg_color="#1b1f24", header_text_color="#f5f5f5", primary_color="#1b1f24", secondary_color=None)
		colours = WebsiteHeaderFooterConfig.get_header_colors(config)
		self.assertEqual(colours["cta_bg"], "#f5f5f5")
		self.assertEqual(colours["cta_text"], "#1f272e")
		self.assertEqual(_readable_on("#ffffff", ["#ffffff", None, "#fefefe"]), "#fefefe")


class TestButtonColours(unittest.TestCase):
	"""One action colour for the page (button_colours): the primary when it reads on the page
	background, a deeper shade when it is pale, the secondary when the primary is the
	background itself, the text colour last; the secondary button steps back to an outline
	when the primary button already wears its colour. On a dark reseller site the content's
	primary buttons were dark on dark next to a pink header button (2026-09-13)."""

	def test_a_readable_primary_stays_the_token(self):
		from builder.hf_utils.header_footer import button_colours

		out = button_colours({"background_color": "#ffffff", "primary_color": "#6366f1", "secondary_color": "#e578d1", "text_color": "#1a1a1a"})
		self.assertEqual(out["cta_color"], "var(--primary-color)")
		self.assertEqual(out["cta_source"], "primary")
		self.assertFalse(out["cta_shaded"])
		self.assertEqual(out["cta_text"], "#ffffff")
		self.assertEqual(out["secondary_button"], "var(--secondary-color)")
		self.assertEqual(out["secondary_button_text"], "#1f272e")

	def test_a_client_sage_is_kept_as_it_is(self):
		# about 2.8:1 on an off-white page reads as a button fill: the brand's colour stays
		from builder.hf_utils.header_footer import button_colours

		out = button_colours({"background_color": "#fbfaf7", "primary_color": "#8a9b8c", "secondary_color": "#d9cdb8", "text_color": "#2b2b2b"})
		self.assertEqual(out["cta_color"], "var(--primary-color)")
		self.assertFalse(out["cta_shaded"])

	def test_a_pale_primary_is_deepened_not_replaced(self):
		from builder.hf_utils.header_footer import button_colours

		out = button_colours({"background_color": "#ffffff", "primary_color": "#e8dcc4", "secondary_color": "#2f4f4f", "text_color": "#1a1a1a"})
		self.assertEqual(out["cta_source"], "primary")
		self.assertTrue(out["cta_shaded"])
		self.assertTrue(out["cta_color"].startswith("#"))
		self.assertGreaterEqual(_contrast(out["cta_hex"], "#ffffff"), 1.8)
		self.assertLess(_contrast(out["cta_hex"], "#e8dcc4"), 1.8, "a shade, not another colour")
		self.assertEqual(out["secondary_button"], "var(--secondary-color)")

	def test_a_primary_that_is_the_ground_hands_over_to_the_secondary(self):
		from builder.hf_utils.header_footer import button_colours

		out = button_colours({"background_color": "#1b1f24", "primary_color": "#1b1f24", "secondary_color": "#e578d1", "text_color": "#f5f5f5"})
		self.assertEqual(out["cta_color"], "var(--secondary-color)")
		self.assertEqual(out["cta_hex"], "#e578d1")
		self.assertEqual(out["cta_source"], "secondary")
		self.assertEqual(out["cta_text"], "#1f272e")
		self.assertIsNone(out["secondary_button"], "drawn as an outline, not a second pink fill")

	def test_when_nothing_reads_the_text_colour_acts(self):
		from builder.hf_utils.header_footer import button_colours

		out = button_colours({"background_color": "#1b1f24", "primary_color": "#1b1f24", "secondary_color": "#20252b", "text_color": "#f5f5f5"})
		self.assertEqual(out["cta_color"], "var(--text-color)")
		self.assertEqual(out["cta_source"], "text")
		self.assertEqual(out["cta_text"], "#1f272e")
		self.assertIsNone(out["secondary_button"])

	def test_a_palette_without_hex_colours_falls_back(self):
		from builder.hf_utils.header_footer import button_colours

		out = button_colours({})
		self.assertEqual(out["cta_source"], "text")
		self.assertEqual(out["cta_hex"], "#1f272e")

	def test_the_portal_sidebar_active_entry_reads_the_link_colour(self):
		# frappe paints it in --primary: invisible on a site whose primary is its background
		import pathlib

		css = pathlib.Path(__file__).parent.parent.joinpath("templates/includes/header_footer/theme_variables.html").read_text()
		block = css[css.index(".sidebar-item a.active {"):]
		block = block[: block.index("}")]
		self.assertIn("var(--link-color", block)
		self.assertNotIn("var(--primary)", block)

	def test_the_sheet_reads_the_tokens(self):
		import pathlib

		css = pathlib.Path(__file__).parent.parent.joinpath("templates/includes/header_footer/theme_variables.html").read_text()
		self.assertIn("--btn-primary: {{ cta_color", css)
		self.assertIn("--btn-primary-text:", css)
		self.assertNotIn("--cta-color", css, "the header's --cta-* tokens are its own")
		block = css[css.index(".u-btn--primary {"):]
		block = block[: block.index("}")]
		self.assertIn("var(--btn-primary", block)
		self.assertIn("var(--btn-primary-text", block)
		self.assertIn("not secondary_button", css)


class TestTheSecondTextColour(unittest.TestCase):
	"""The team, the timeline, the contact details and the blog ask for `--muted-color`, which nothing declared: on a dark site each of
	them wrote in the grey it was drawn with for white paper, 2.4:1, and the page was refused for a grey its writer cannot change
	(2026-12-25)."""

	def css(self, background, text):
		from builder.hf_utils.header_footer import get_theme_css

		theme = {"background_color": background, "text_color": text, "primary_color": "#ffbf00", "secondary_color": "#333333", "heading_font": "Inter", "body_font": "Inter"}
		return get_theme_css(SimpleNamespace(get_theme_data=lambda: theme))

	def test_a_dark_site_says_its_own_and_it_reads(self):
		from builder.hf_utils.header_footer import _mix

		css = self.css("#0b0b0d", "#f5f5f5")
		self.assertIn("--muted-color: color-mix(in srgb, var(--text-color) 72%, var(--background-color));", css)
		self.assertGreater(_contrast(_mix("#f5f5f5", "#0b0b0d", 0.28), "#141414"), 4.5)

	def test_frappes_own_white_cards_keep_the_grey_of_white_paper(self):
		css = self.css("#0b0b0d", "#f5f5f5")
		card = css.split(":where(.frappe-card, .page-card, .card) {")[1].split("}")[0]
		self.assertIn("--muted-color: #6b7280;", card)

	def test_a_light_site_keeps_the_greys_the_components_were_drawn_with(self):
		self.assertNotIn("--muted-color:", self.css("#ffffff", "#1a1a1a"))


class TestShopPagesKeepTheChromeInk(unittest.TestCase):
	"""The chrome never writes light-ground text over the shop's pages.

	The shop draws on the chrome's ground with the chrome's ink (its tokens read
	--background-color and --text-color), so a rule giving `body.product-page` the dark
	light-surface text made the product title, the filter heading and the icons vanish on
	a dark site (2026-09-12). The white-card rule stays for frappe's own cards, and names
	none of the shop's.
	"""

	def _css(self):
		"""The template's rules, its comments stripped: the history above the block names
		the very selector this test forbids."""
		import pathlib
		import re

		css = pathlib.Path(__file__).parent.parent.joinpath("templates/includes/header_footer/theme_variables.html").read_text()
		return re.sub(r"/\*.*?\*/", "", css, flags=re.S)

	def test_no_rule_targets_the_shop_pages(self):
		self.assertNotIn("body.product-page", self._css())

	def test_the_white_card_rule_names_no_shop_card(self):
		import re

		rule = re.search(r":where\(([^)]*)\)\s*\{\s*--text-color: #1f272e", self._css())
		self.assertIsNotNone(rule, "the white-card rule is gone")
		for shop_class in (".product-card", ".item-card", ".cart-items"):
			self.assertNotIn(shop_class, rule.group(1))


class TestOverImageRule(unittest.TestCase):
	def test_a_block_that_places_itself_keeps_its_position(self):
		"""A tile's photograph laid across it (position: absolute) was turned back into a flex
		item by the design system's full-weight `.u-over-image > *` and shrank to a strip beside
		its title, on the published page only."""
		import os

		import builder

		path = os.path.join(os.path.dirname(builder.__file__), "templates", "includes", "header_footer", "theme_variables.html")
		with open(path) as f:
			css = f.read()
		self.assertIn(":where(.u-over-image > *)", css)
		self.assertNotRegex(css, r"(?m)^\.u-over-image > \*")
		# the scrim comes after the children, so a photograph laid in the section sits under it
		self.assertIn(".u-over-image::after", css)
		self.assertNotIn(".u-over-image::before", css)


class TestTheSearchBand(unittest.TestCase):
	"""The band of the full width search bar is black unless the site gives it a colour, and its field stays readable on that colour."""

	def colours(self, **fields):
		config = SimpleNamespace(header_bg_color="#ffffff", header_text_color="#1a1a1a", primary_color="#171717", secondary_color=None, **fields)
		return WebsiteHeaderFooterConfig.get_header_colors(config)

	def styles(self, band):
		from pathlib import Path

		from jinja2 import Environment

		import builder

		text = (Path(builder.__file__).parent / "templates/includes/header_footer/header_styles.html").read_text(encoding="utf-8")
		start = text.index("{%- if colors and colors.search_band %}")
		end = text.index("{%- endif %}", start) + len("{%- endif %}")
		return Environment().from_string(text[start:end]).render(colors={"search_band": band})

	def test_a_site_that_set_nothing_keeps_its_band_as_it_is(self):
		self.assertEqual("", self.colours()["search_band"])
		self.assertEqual("", self.colours(search_band_color=None)["search_band"])
		self.assertEqual("", self.styles("").strip())

	def test_the_colour_reaches_the_band(self):
		self.assertEqual("#d26e4b", self.colours(search_band_color="#d26e4b")["search_band"])
		self.assertIn("background: #d26e4b;", self.styles("#d26e4b"))

	def test_on_a_colour_the_field_is_white_with_dark_text(self):
		css = self.styles("#d26e4b")
		self.assertIn("background: #ffffff !important;", css)
		self.assertIn("color: #1a1a1a !important;", css)
