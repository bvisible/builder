# //// Neoffice — added file (no upstream equivalent): a component another app takes over keeps its stored pages.
"""A shop moved to another app keeps the pages that include the old app's components: the new one declares
`replaces`, and the renderer, the editor's catalogue and the "anything to show?" check follow it."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from builder import empty_includes, missing_includes
from builder.site_ai import components

OLD = "webshop/templates/includes/product_carousel.html"
NEW = "builder/templates/includes/contact_form.html"
CHECKS = "builder.tests.test_replaced_includes"


def shows_something(profile=None):
	return True


def not_yet():
	return False


def replacement(check="shows_something", replaces=OLD, path=NEW, when=""):
	return components.Component(
		path=path,
		label="Products carousel",
		shows="a test component",
		app="builder",
		data_check=f"{CHECKS}.{check}",
		replaces=replaces,
		replaces_when=f"{CHECKS}.{when}" if when else "",
	)


def declaring(*declared):
	return patch.object(components, "_from_hooks", return_value=list(declared))


def with_webshop_installed():
	return patch("frappe.get_installed_apps", return_value=["frappe", "builder", "webshop"])


class TestReplacedIncludes(FrappeTestCase):
	def test_the_old_include_is_drawn_by_its_replacement(self):
		content = "{%- set carousel_limit = 4 %}{% include '" + OLD + "' %} {% include \"" + NEW + '" %}'

		with declaring(replacement()):
			drawn = missing_includes.alias_includes(content)

		self.assertEqual(
			drawn,
			"{%- set carousel_limit = 4 %}{% include '" + NEW + "' %} {% include \"" + NEW + '" %}',
		)

	def test_with_no_replacement_the_page_is_left_as_written(self):
		content = '{% include "' + OLD + '" %}'

		with declaring():
			self.assertEqual(missing_includes.alias_includes(content), content)

	def test_the_old_include_is_judged_by_the_replacements_check(self):
		with (
			declaring(replacement()),
			patch.object(empty_includes, "has_pictured_products", return_value=False),
		):
			self.assertIs(empty_includes.include_has_data(OLD), True)

	def test_a_replacements_check_answers_before_the_file_name_table(self):
		mine = "builder/templates/includes/product_carousel.html"

		with (
			declaring(replacement(path=mine)),
			patch.object(empty_includes, "has_pictured_products", return_value=False),
		):
			self.assertIs(empty_includes.include_has_data(mine), True)

	def test_the_catalogue_offers_the_replacement_alone(self):
		with with_webshop_installed(), declaring(replacement()):
			paths = [component.path for component in components.catalogue()]

		self.assertIn(NEW, paths)
		self.assertNotIn(OLD, paths)

	def test_a_replacement_whose_time_has_not_come_changes_nothing(self):
		content = '{% include "' + OLD + '" %}'

		with with_webshop_installed(), declaring(replacement(when="not_yet")):
			paths = [component.path for component in components.catalogue()]
			drawn = missing_includes.alias_includes(content)

		self.assertEqual(drawn, content)
		self.assertIn(OLD, paths)
		self.assertNotIn(NEW, paths)

	def test_a_page_keeps_the_block_of_a_gone_include_that_was_taken_over(self):
		gone = "retired_app/templates/includes/room_bar.html"
		tag = "{% include '" + gone + "' %}"
		blocks = [{"element": "div", "children": [{"element": "div", "innerHTML": tag}]}]

		with declaring(replacement(replaces=gone)):
			drawn = empty_includes.prune_for_render(blocks, page="test-replaced")

		self.assertIn(gone, str(drawn))

	def test_the_editor_reads_a_stored_tag_of_the_old_include(self):
		with declaring(replacement()):
			component = components.component_of('{% include "' + OLD + '" %}')

		self.assertEqual(component.path, NEW)


class TestTheSwitchOfATakenOverBlock(FrappeTestCase):
	"""The site's switch (`enabled`) belongs to the site: it follows the block to the app that takes its place."""

	def setUp(self):
		self.addCleanup(frappe.db.rollback)
		frappe.db.delete(components.REGISTRY)

	def make_old_row(self, enabled, name="Products carousel (webshop)"):
		frappe.get_doc(
			{
				"doctype": components.REGISTRY,
				"shortcode_name": name,
				"category": "Other",
				"source_app": "webshop",
				"template_path": OLD,
				"enabled": enabled,
			}
		).insert(ignore_permissions=True)

	def sync(self):
		# The site's own apps stay installed: a row is inserted, and its hooks name the theme and ERPNext.
		installed = list(dict.fromkeys([*frappe.get_installed_apps(), "webshop"]))
		with patch("frappe.get_installed_apps", return_value=installed), declaring(replacement()):
			return components.sync_registry()

	def test_a_block_the_site_turned_off_stays_off_under_the_new_app(self):
		self.make_old_row(enabled=0)

		self.sync()

		self.assertEqual(frappe.db.get_value(components.REGISTRY, {"template_path": NEW}, "enabled"), 0)
		self.assertFalse(frappe.db.exists(components.REGISTRY, {"template_path": OLD}))

	def test_a_block_taken_over_under_the_same_name_keeps_its_row(self):
		"""The usual case (opening hours, carousels): both apps call the block the same."""
		for enabled in (0, 1):
			with self.subTest(enabled=enabled):
				frappe.db.delete(components.REGISTRY)
				self.make_old_row(enabled=enabled, name="Products carousel")

				done = self.sync()

				self.assertEqual(done["failed"], 0)
				row = frappe.db.get_value(
					components.REGISTRY, "Products carousel", ["template_path", "enabled"], as_dict=True
				)
				self.assertEqual(row, {"template_path": NEW, "enabled": enabled})

	def test_a_block_left_on_stays_on(self):
		self.make_old_row(enabled=1)

		self.sync()

		self.assertEqual(frappe.db.get_value(components.REGISTRY, {"template_path": NEW}, "enabled"), 1)

	def test_a_block_with_no_old_row_is_born_on(self):
		self.sync()

		self.assertEqual(frappe.db.get_value(components.REGISTRY, {"template_path": NEW}, "enabled"), 1)
