# //// Neoffice — added file (no upstream equivalent): the room a layout-B header leaves its menu (2026-12-17).
# On a site whose header is layout B (menu, logo, icons), the menu and the logo zone each took half of what the icons left:
# seven entries showed two, then "more", while the logo zone sat mostly empty. The menu now takes what the logo and the
# icons leave. A phone and a bar the burger has taken keep the equal split (the logo stays centred there).
import re
import unittest
from pathlib import Path

STYLES = (
	Path(__file__).resolve().parents[1] / "templates" / "includes" / "header_footer" / "header_styles.html"
)
LAYOUT_B = '.site-header[data-layout="B"]:not(.is-collapsed)'


def media_blocks(css):
	"""Every `@media` block of the sheet: (prelude, start, end), found by matching its own braces."""
	blocks = []
	for match in re.finditer(r"@media[^{]*\{", css):
		depth, index = 1, match.end()
		while depth and index < len(css):
			depth += {"{": 1, "}": -1}.get(css[index], 0)
			index += 1
		blocks.append((match.group(0)[:-1].strip(), match.end(), index))
	return blocks


def open_media(css, position):
	"""The `@media` preludes whose block holds this position of the sheet."""
	return " ".join(prelude for prelude, start, end in media_blocks(css) if start <= position < end)


def bodies(css, selector):
	"""Every rule body written for exactly this selector, with the `@media` preludes it sits in."""
	return [
		(open_media(css, match.start()), match.group(1))
		for match in re.finditer(re.escape(selector) + r"\s*\{([^}]*)\}", css)
	]


class TestTheMenuOfALayoutBHeaderHasRoom(unittest.TestCase):
	def setUp(self):
		self.css = STYLES.read_text(encoding="utf-8")

	def test_the_logo_zone_keeps_its_own_width_beside_a_menu(self):
		rules = bodies(self.css, f"{LAYOUT_B} .site-header__center")
		self.assertTrue(rules, "no rule for the logo zone of a layout-B bar that shows its menu")
		media, body = rules[0]
		self.assertIn("min-width: 769px", media)
		self.assertIn("flex: 0 0 auto;", body)

	def test_the_icons_zone_asks_for_its_own_content_and_no_more(self):
		rules = bodies(self.css, f"{LAYOUT_B} .site-header__right")
		self.assertTrue(rules, "no rule for the icons zone of a layout-B bar that shows its menu")
		media, body = rules[0]
		self.assertIn("min-width: 769px", media)
		self.assertIn("flex: 1 1 0;", body)
		self.assertIn("min-width: max-content;", body)
		self.assertIn("justify-content: flex-end;", body)

	def test_the_menu_zone_takes_the_rest(self):
		self.assertIn(
			'.site-header[data-layout="B"] .site-header__left {\n\tflex: 1 1 0;\n\tmin-width: 0;', self.css
		)

	def test_a_phone_and_a_bar_the_burger_has_taken_keep_the_equal_split(self):
		"""The generic rule stays: the rules above apply to a wide bar that still shows its menu only."""
		self.assertIn(".site-header__center {\n\tflex: 1;\n\tjustify-content: center;", self.css)
		for media, _ in bodies(self.css, f"{LAYOUT_B} .site-header__center"):
			self.assertIn("min-width: 769px", media)
