# //// Neoffice — added file (no upstream equivalent): the shop's three blocks are the webshop's until Commera answers.
"""The product carousel, the brand carousel and the opening hours are offered by the Builder itself (BRIDGE in
components.py) because the webshop declares none. Where Commera answers for them, the catalogue, the page generator and
the "anything to show?" check follow it. Where it does not (the shop sleeps, or its key is off), nothing changes."""

from unittest.mock import patch

from frappe.tests.utils import FrappeTestCase

from builder import empty_includes
from builder.site_ai import components
from builder.site_ai.generators.page_generator import PageGenerator

CHECKS = "builder.tests.test_shop_blocks_follow_commera"
WEBSHOP = {
	"product_carousel": "webshop/templates/includes/product_carousel.html",
	"brand_carousel": "webshop/templates/includes/brand_carousel.html",
	"opening_hours": "webshop/templates/includes/opening_hours.html",
}
SHOP_APPS = ["frappe", "builder", "webshop", "commera"]


def pictures(profile=None):
	return True


def when_it_answers():
	return True


def when_it_does_not():
	return False


def commera_declares(when="when_it_answers", apps=None):
	"""What Commera (and the theme, for the hours) declare, as `_from_hooks` reads them."""
	return [
		components.Component(
			path=path.replace("webshop/", "commera/", 1),
			label=name,
			shows="a test component",
			app="commera",
			data_check=f"{CHECKS}.pictures",
			replaces=path,
			replaces_when=f"{CHECKS}.{when}",
		)
		for name, path in WEBSHOP.items()
	]


def installed(*apps):
	return patch("frappe.get_installed_apps", return_value=list(apps))


def declaring(*declared):
	return patch.object(components, "_from_hooks", return_value=list(declared))


def paths_offered():
	return {component.path for component in components.catalogue()}


class TestShopBlocksFollowCommera(FrappeTestCase):
	def test_a_site_without_commera_keeps_the_webshops_three_blocks(self):
		with installed("frappe", "builder", "webshop"), declaring():
			offered = paths_offered()

		self.assertTrue(set(WEBSHOP.values()) <= offered)

	def test_a_site_whose_commera_sleeps_keeps_them_too(self):
		"""A sleeping Commera hides its hooks, so `_from_hooks` has nothing of it: the same answer as no Commera."""
		with installed(*SHOP_APPS), declaring():
			offered = paths_offered()

		self.assertTrue(set(WEBSHOP.values()) <= offered)
		self.assertFalse({path for path in offered if path.startswith("commera/")})

	def test_a_site_whose_commera_has_not_taken_them_over_keeps_them(self):
		with installed(*SHOP_APPS), declaring(*commera_declares("when_it_does_not")):
			offered = paths_offered()

		self.assertTrue(set(WEBSHOP.values()) <= offered)
		self.assertFalse({path for path in offered if path.startswith("commera/")})

	def test_where_commera_answers_the_editor_is_offered_its_blocks_and_not_the_webshops(self):
		with installed(*SHOP_APPS), declaring(*commera_declares()):
			offered = paths_offered()

		self.assertFalse(set(WEBSHOP.values()) & offered)
		self.assertTrue({path.replace("webshop/", "commera/", 1) for path in WEBSHOP.values()} <= offered)

	def test_a_page_of_a_site_without_the_webshop_is_still_offered_the_blocks_it_drew(self):
		"""The generator's allow-list names the webshop's paths; the app that took them over keeps them valid."""
		with installed("frappe", "builder", "commera"), declaring(*commera_declares()):
			allowed = PageGenerator.__new__(PageGenerator)._available_includes()

		self.assertTrue(set(WEBSHOP.values()) <= allowed)

	def test_the_generator_still_drops_a_path_whose_app_is_gone_and_nobody_took_over(self):
		with installed("frappe", "builder", "commera"), declaring():
			allowed = PageGenerator.__new__(PageGenerator)._available_includes()

		self.assertFalse(set(WEBSHOP.values()) & allowed)

	def test_the_hours_are_judged_without_the_webshop_once_another_app_answers_for_them(self):
		hours = WEBSHOP["opening_hours"]
		with (
			installed("frappe", "builder", "commera"),
			declaring(*commera_declares()),
			patch.object(
				empty_includes, "opening_hours_configured", side_effect=ModuleNotFoundError("webshop")
			),
		):
			self.assertIs(empty_includes.include_has_data(hours), True)

	def test_without_the_webshop_nor_an_answer_the_hours_count_as_nothing_to_show(self):
		hours = WEBSHOP["opening_hours"]
		with installed("frappe", "builder"), declaring():
			self.assertIs(empty_includes.include_has_data(hours), False)
