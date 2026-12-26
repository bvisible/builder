# //// Neoffice — added file (no upstream equivalent): an include with nothing to show on the
# //// site is not drawn, nor the short heading that announces it (builder/empty_includes.py).
import copy
import itertools
import json
import os
import unittest
from unittest.mock import MagicMock, patch

from builder.empty_includes import (
	ANNOUNCEMENT_MAX_CHARS,
	DATA_CHECKS,
	include_has_data,
	prune_empty_includes,
	prune_for_render,
)

HOURS = "{% include 'webshop/templates/includes/opening_hours.html' %}"
MAP = "{% include 'builder/templates/includes/google_map.html' %}"
TEAM = "{% include 'builder/templates/includes/team_grid.html' %}"
TIMELINE = "{% include 'builder/templates/includes/company_timeline.html' %}"
FORM = "{% include 'builder/templates/includes/contact_form.html' %}"

_ids = itertools.count(1)


def text(element, words, **extra):
	return {"blockId": f"t{next(_ids)}", "element": element, "innerHTML": words, "baseStyles": {}, **extra}


def box(*children, **extra):
	return {
		"blockId": f"b{next(_ids)}",
		"element": "div",
		"children": list(children),
		"baseStyles": {},
		**extra,
	}


def include(tag):
	return {"blockId": f"i{next(_ids)}", "element": "div", "innerHTML": tag, "baseStyles": {}}


def photo():
	return text("img", "", attributes={"src": "/files/shop.jpg"})


def nothing(path, tag=""):
	# every include that draws a record finds it empty; any other is not a record include
	return False if path.rsplit("/", 1)[-1] in DATA_CHECKS else None


def texts(blocks):
	out = []

	def walk(block):
		if block.get("innerHTML"):
			out.append(block["innerHTML"])
		for child in block.get("children") or []:
			walk(child)

	for block in blocks:
		walk(block)
	return out


class TestPruneEmptyIncludes(unittest.TestCase):
	def test_the_label_over_empty_hours_goes_with_them(self):
		# a contact section: the details, a photo, then "Hours" over the hours include
		details = box(text("p", "Address"), text("p", "Main Street 1, 1000 Town"))
		shop = photo()
		hours = box(text("p", "Hours"), include(HOURS))
		section = box(details, shop, hours)
		self.assertEqual(prune_empty_includes([box(section)], nothing), 1)
		# the group they sat in went with them; the rest of the section stays
		self.assertEqual(section["children"], [details, shop])

	def test_an_intro_with_a_photo_stays_when_the_team_goes(self):
		intro = box(text("h2", "The team"), text("p", "Six people who ride."), photo())
		section = box(intro, include(TEAM), element="section")
		prune_empty_includes([box(section)], nothing)
		self.assertEqual(section["children"], [intro])

	def test_a_section_that_only_announced_the_timeline_goes(self):
		before = box(text("h2", "Our story"), text("p", "x" * 300), element="section")
		heading = box(
			text("p", "04"), text("h2", "Milestones"), text("p", "A few dates that tell our story.")
		)
		root = box(before, box(heading, include(TIMELINE), element="section"))
		prune_empty_includes([root], nothing)
		self.assertEqual(root["children"], [before])

	def test_a_longer_text_says_something_of_its_own(self):
		lede = text("p", "We are a small team of riders. " * 6)
		self.assertGreater(len(lede["innerHTML"].strip()), ANNOUNCEMENT_MAX_CHARS)
		section = box(lede, include(TEAM))
		prune_empty_includes([box(section)], nothing)
		self.assertEqual(section["children"], [lede])

	def test_a_heading_over_more_than_the_include_stays(self):
		heading, after = text("h2", "Visit us"), text("p", "Or call us on weekdays.")
		group = box(heading, include(MAP), after)
		prune_empty_includes([box(group)], nothing)
		self.assertEqual(group["children"], [heading, after])

	def test_a_photo_after_the_include_does_not_keep_its_heading(self):
		heading = box(text("h2", "Milestones"), text("p", "Dates that tell our story."))
		picture = box(photo())
		section = box(heading, include(TIMELINE), picture)
		prune_empty_includes([box(section)], nothing)
		self.assertEqual(section["children"], [picture])

	def test_figures_bound_after_the_include_keep_its_heading(self):
		# a reseller site's "a few landmarks" heading sat over the timeline include, then over
		# key figures the page's data fills (2026-09-13)
		heading = box(text("h2", "A few landmarks"), text("p", "Figures and dates from our story."))
		figure = text("span", "", dynamicValues=[{"key": "value", "property": "innerHTML", "type": "key"}])
		figures = box(figure, photo())
		section = box(heading, include(TIMELINE), figures)
		prune_empty_includes([box(section)], nothing)
		self.assertEqual(section["children"], [heading, figures])

	def test_the_grey_frame_of_a_map_goes_with_it(self):
		words = box(text("h2", "Find us"), text("p", "y" * 200))
		frame = box(include(MAP), baseStyles={"backgroundColor": "#f0f0f0", "minHeight": "400px"})
		row = box(words, frame)
		prune_empty_includes([box(row)], nothing)
		self.assertEqual(row["children"], [words])

	def test_a_block_with_a_background_photo_stays(self):
		section = box(
			text("p", "Hours"), include(HOURS), baseStyles={"backgroundImage": "url('/files/x.jpg')"}
		)
		root = box(section)
		prune_empty_includes([root], nothing)
		self.assertEqual(root["children"], [section])
		self.assertEqual(section["children"], [])

	def test_the_announcement_budget_is_shared(self):
		far = text("p", "z" * 120)
		group = box(far, text("p", "Hours"), text("p", "Come and see us."), include(HOURS))
		prune_empty_includes([box(group, text("p", "after"))], nothing)
		self.assertEqual(group["children"], [far])

	def test_a_link_is_not_an_announcement(self):
		link = text("a", "Opening times", attributes={"href": "/hours"})
		group = box(link, include(HOURS))
		prune_empty_includes([box(group, text("p", "other"))], nothing)
		self.assertEqual(group["children"], [link])

	def test_a_decorative_icon_does_not_make_a_heading_content(self):
		# a reseller site's heading carried an aria-hidden icon beside its title (2026-09-13)
		icon = text(
			"div", "<svg viewBox='0 0 24 32'><path d='M0 0h24'/></svg>", attributes={"aria-hidden": "true"}
		)
		heading = box(box(icon, text("h2", "Milestones"), text("p", "Dates that tell our story.")))
		picture = box(photo())
		section = box(heading, include(TIMELINE), picture)
		prune_empty_includes([box(section)], nothing)
		self.assertEqual(section["children"], [picture])

	def test_an_inline_icon_marked_hidden_is_an_ornament(self):
		label = text("p", '<svg aria-hidden="true" viewBox="0 0 8 8"><circle r="4"/></svg> Hours')
		other = text("p", "other")
		root = box(box(label, include(HOURS)), other)
		prune_empty_includes([box(root)], nothing)
		self.assertEqual(root["children"], [other])

	def test_key_figures_bound_to_the_page_data_are_content(self):
		# a "milestones and key figures" heading over figures the page's data fills stays
		figure = text("span", "", dynamicValues=[{"key": "value", "property": "innerHTML", "type": "key"}])
		heading = box(text("h2", "Milestones and key figures"), box(figure))
		section = box(heading, include(TIMELINE))
		prune_empty_includes([box(section)], nothing)
		self.assertEqual(section["children"], [heading])

	def test_an_include_with_its_record_or_unknown_stays(self):
		page = [box(box(text("p", "Hours"), include(HOURS)), box(text("p", "Write to us"), include(FORM)))]
		before = copy.deepcopy(page)
		self.assertEqual(
			prune_empty_includes(page, lambda path, tag: True if "opening_hours" in path else None), 0
		)
		self.assertEqual(page, before)

	# //// Neoffice — the rule changed on 2026-09-15: the parameters an include is configured with
	# //// are a composition choice, but what it has to SHOW is not. The generator always offers the
	# //// shop's carousels with a title and a limit set, so the old rule left every empty one in
	# //// place and a home kept "Our products" over an empty strip.
	def test_an_include_written_with_parameters_goes_when_it_has_nothing_to_show(self):
		page = [box(box(text("p", "Hours"), include('{%- set display = "compact" -%}' + HOURS)))]
		self.assertEqual(prune_empty_includes(page, nothing), 1)

	def test_an_include_inside_a_sentence_is_the_authors_own_and_stays(self):
		page = [box(box(text("p", "Hours"), include("Our latest " + HOURS)))]
		before = copy.deepcopy(page)
		self.assertEqual(prune_empty_includes(page, nothing), 0)
		self.assertEqual(page, before)

	def test_a_top_level_block_is_never_removed(self):
		page = [box(text("p", "Hours"), include(HOURS))]
		prune_empty_includes(page, nothing)
		self.assertEqual(len(page), 1)
		self.assertEqual(page[0]["children"], [])


class TestIncludeHasData(unittest.TestCase):
	def test_an_include_that_draws_no_record_is_not_judged(self):
		self.assertIsNone(include_has_data("builder/templates/includes/contact_form.html"))

	def test_each_record_include_asks_its_record(self):
		with (
			patch("builder.empty_includes.site_has_address", return_value=False),
			patch("builder.empty_includes.opening_hours_configured", return_value=True),
			patch("builder.empty_includes.about_us_rows", side_effect=lambda field: field == "team_members"),
		):
			self.assertFalse(include_has_data("builder/templates/includes/google_map.html"))
			self.assertTrue(include_has_data("webshop/templates/includes/opening_hours.html"))
			self.assertTrue(include_has_data("builder/templates/includes/team_grid.html"))
			self.assertFalse(include_has_data("builder/templates/includes/company_timeline.html"))

	def test_a_failing_check_counts_as_nothing_to_show(self):
		with patch("builder.empty_includes.opening_hours_configured", side_effect=ImportError("no shop app")):
			self.assertFalse(include_has_data("webshop/templates/includes/opening_hours.html"))


class TestPruneForRender(unittest.TestCase):
	def test_a_page_without_includes_is_returned_as_is(self):
		blocks = json.dumps([box(text("p", "Hello"))])
		self.assertIs(prune_for_render(blocks), blocks)

	def test_a_page_is_untouched_when_nothing_goes(self):
		blocks = json.dumps([box(text("p", "Write to us"), include(FORM))])
		self.assertIs(prune_for_render(blocks), blocks)

	def test_the_stored_page_is_pruned_as_its_records_say(self):
		blocks = json.dumps([box(box(text("p", "Hours"), include(HOURS)), text("p", "Write to us"))])
		# The records decide here, not the app: the opening hours' template belongs to webshop, which the CI's site does not
		# have, and since a28d6cb0 a template that cannot be found is pruned first (missing_includes).
		with patch("builder.empty_includes.template_is_missing", return_value=False):
			with patch("builder.empty_includes.opening_hours_configured", return_value=False):
				self.assertEqual(texts(prune_for_render(blocks)), ["Write to us"])
			with patch("builder.empty_includes.opening_hours_configured", return_value=True):
				self.assertIs(prune_for_render(blocks), blocks)

	def test_a_failure_leaves_the_page_as_it_was(self):
		blocks = json.dumps([box(text("p", "Hours"), include(HOURS))])
		with (
			patch("builder.empty_includes.prune_empty_includes", side_effect=RuntimeError("boom")),
			patch("frappe.log_error") as log,
		):
			self.assertIs(prune_for_render(blocks), blocks)
		log.assert_called_once()


class TestRenderedPage(unittest.TestCase):
	"""The renderer and Jinja as a page view runs them, with the record patched."""

	def test_the_team_and_its_heading_are_not_drawn_without_members(self):
		from frappe.utils.jinja import render_template

		from builder.builder.doctype.builder_page.builder_page import get_block_html

		page = [
			box(
				box(text("h2", "Our team"), include(TEAM), element="section"),
				box(text("p", "Write to us"), element="section"),
			)
		]

		def render():
			return render_template(get_block_html(prune_for_render(json.dumps(page)))[0], {})

		with patch("builder.empty_includes.about_us_rows", return_value=False):
			empty = render()
		with patch("builder.empty_includes.about_us_rows", return_value=True):
			full = render()
		self.assertNotIn("Our team", empty)
		self.assertNotIn("builder-team-grid", empty)
		self.assertIn("Write to us", empty)
		self.assertIn("Our team", full)
		self.assertIn("builder-team-grid", full)

	def test_a_page_view_prunes(self):
		import frappe

		page = frappe.new_doc("Builder Page")
		page.route = "empty-includes-test"
		page.page_title = "Empty includes"
		page.blocks = json.dumps([box(box(text("p", "Hours"), include(HOURS)), text("p", "Write to us"))])
		context = frappe._dict(favicon=None)
		with patch("builder.empty_includes.opening_hours_configured", return_value=False):
			page.get_context(context)
		self.assertIn("Write to us", context["__content"])
		self.assertNotIn("Hours", context["__content"])


class TestMapTemplate(unittest.TestCase):
	"""google_map.html, rendered alone. It keeps its old name and draws OpenStreetMap (2026-10-26): shown at once, no gate, no cookie, no Google.
	An instance whose cached hooks predate the Jinja methods must draw no map (or the address and a link) rather than fail the page (a contact
	page answered 417, 2026-09-13)."""

	def render(self, **context):
		from jinja2 import DebugUndefined
		from jinja2.sandbox import SandboxedEnvironment

		import builder

		path = os.path.join(os.path.dirname(builder.__file__), "templates", "includes", "google_map.html")
		with open(path) as template:
			source = template.read()
		env = SandboxedEnvironment(undefined=DebugUndefined)
		env.globals["_"] = lambda words: words
		return env.from_string(source).render(**context)

	def test_without_the_method_no_map_and_no_error(self):
		self.assertNotIn("<iframe", self.render())

	def test_the_method_gives_the_address(self):
		page = self.render(site_map_address=lambda: "Main Street 1")
		self.assertIn("Main Street 1", page)
		self.assertIn("query=Main%20Street%201", page)

	def test_an_address_passed_wins(self):
		page = self.render(address="Elm Road", site_map_address=lambda: "Main Street 1")
		self.assertIn("query=Elm%20Road", page)
		self.assertNotIn("Main Street", page)

	def test_a_point_draws_the_openstreetmap_embed_at_once_with_its_marker(self):
		page = self.render(address="Elm Road", lat="45.985196", lon="7.117674")
		self.assertIn("https://www.openstreetmap.org/export/embed.html?bbox=", page)
		self.assertIn("marker=45.985196%2C7.117674", page)
		self.assertIn("<iframe", page)
		self.assertIn("layer=mapnik", page)

	def test_no_third_party_but_openstreetmap_is_ever_asked(self):
		page = self.render(address="Elm Road", lat="45.985196", lon="7.117674")
		for other in ("google", "gstatic", "maps.googleapis"):
			self.assertNotIn(other, page.lower())
		self.assertNotIn("data-map-src", page, "no gate: the map is not waiting for a click")
		self.assertNotIn("<script", page)

	def test_the_box_follows_the_zoom(self):
		import re

		def width(zoom):
			bbox = re.search(r"bbox=([-\d.]+)%2C([-\d.]+)%2C([-\d.]+)%2C", self.render(address="x", lat="45.0", lon="7.0", zoom=zoom))
			return float(bbox.group(3)) - float(bbox.group(1))

		self.assertAlmostEqual(1080 / 2**16, width(16), places=4)
		self.assertGreater(width(12), 10 * width(16))

	def test_the_method_that_looks_the_point_up_is_used_when_the_page_has_none(self):
		asked = []

		def geocode(address):
			asked.append(address)
			return [46.0, 7.0]

		page = self.render(address="Elm Road", geocode_address=geocode)
		self.assertEqual(["Elm Road"], asked)
		self.assertIn("marker=46.000000%2C7.000000", page)

	def test_a_point_of_the_page_is_not_looked_up_again(self):
		asked = []
		self.render(address="Elm Road", lat="45.0", lon="7.0", geocode_address=lambda a: asked.append(a) or [1, 2])
		self.assertEqual([], asked)

	def test_an_address_nobody_can_place_shows_the_address_and_a_link_never_an_empty_frame(self):
		page = self.render(address="Nowhere", geocode_address=lambda a: None)
		self.assertNotIn("<iframe", page)
		self.assertIn("https://www.openstreetmap.org/search?query=Nowhere", page)


class TestTimelineTemplate(unittest.TestCase):
	"""company_timeline.html, rendered alone, on the two fields a row of Company History has. It read `title` and `description`, which no row has,
	so every timeline showed its years and nothing else (found on 2026-11-01, drawing the block of the hub that carries it)."""

	def render(self, rows):
		from types import SimpleNamespace

		from jinja2 import DebugUndefined
		from jinja2.sandbox import SandboxedEnvironment

		import builder

		path = os.path.join(os.path.dirname(builder.__file__), "templates", "includes", "company_timeline.html")
		with open(path) as template:
			source = template.read()
		env = SandboxedEnvironment(undefined=DebugUndefined)
		env.globals["_"] = lambda words: words
		frappe_stub = SimpleNamespace(
			db=SimpleNamespace(exists=lambda *a: True),
			get_doc=lambda *a: SimpleNamespace(company_history=rows),
			session=SimpleNamespace(user="Guest"),
		)
		return env.from_string(source).render(frappe=frappe_stub)

	def test_a_milestone_shows_its_year_and_its_words_escaped(self):
		from types import SimpleNamespace

		page = self.render([SimpleNamespace(year="2015", highlight="The workshop & its <b>first</b> order")])
		self.assertIn('<span class="timeline-year">2015</span>', page)
		self.assertIn("The workshop &amp; its &lt;b&gt;first&lt;/b&gt; order", page)

	def test_a_year_with_no_words_draws_no_empty_paragraph(self):
		from types import SimpleNamespace

		page = self.render([SimpleNamespace(year="2017", highlight="")])
		self.assertIn("2017", page)
		self.assertNotIn('<p class="timeline-description">', page)


class TestAccountMenuTemplate(unittest.TestCase):
	"""user_header.html, rendered alone: a signed-in visitor of a showcase site is offered neither orders nor a wishlist (2026-10-26)."""

	def render(self, **context):
		from jinja2 import DebugUndefined, DictLoader
		from jinja2.sandbox import SandboxedEnvironment

		import builder

		path = os.path.join(os.path.dirname(builder.__file__), "templates", "includes", "header_footer", "components", "user_header.html")
		with open(path) as template:
			source = template.read()
		env = SandboxedEnvironment(undefined=DebugUndefined, loader=DictLoader({"builder/templates/includes/header_footer/icons/user.html": ""}))
		env.globals["_"] = lambda words: words
		env.filters["to_safe_json"] = lambda value: str(value)  # frappe's filter, for the strings the script is given
		return env.from_string(source).render(**context)

	def test_a_shop_keeps_its_orders_and_its_wishlist(self):
		page = self.render(site_legal=lambda: {"sells": True}, get_user_header_info=dict)
		self.assertIn('href="/orders"', page)
		self.assertIn('href="/wishlist"', page)

	def test_a_site_whose_shop_is_not_the_webshop_asks_nothing_of_it(self):
		# //// Neoffice — added (24.12.2026): without that app its API and its wishlist page answer nothing.
		page = self.render(site_legal=lambda: {"sells": True})
		self.assertIn('href="/orders"', page)
		self.assertNotIn('href="/wishlist"', page)
		self.assertNotIn("get_user_header_info", page)
		self.assertIn("readCookie('user_id')", page)
		self.assertIn("get_user_header_info", self.render(get_user_header_info=dict))

	def test_a_showcase_site_has_neither(self):
		page = self.render(site_legal=lambda: {"sells": False, "privacy_url": "/privacy-policy"})
		self.assertNotIn('href="/orders"', page)
		self.assertNotIn('href="/wishlist"', page)
		self.assertIn('href="/me"', page)
		self.assertIn("builder-user-logout", page)

	def test_an_instance_whose_hooks_predate_the_method_keeps_the_menu_as_it_was(self):
		page = self.render()
		self.assertIn('href="/orders"', page)

	def test_an_answer_without_the_key_keeps_the_menu(self):
		self.assertIn('href="/orders"', self.render(site_legal=lambda: {"privacy_url": ""}))


# //// Neoffice — added tests (2026-09-15): a carousel shows pictures, so a shop whose articles
# //// carry none has nothing to show and is not offered the include.
class TestCarouselsNeedPictures(unittest.TestCase):
	def setUp(self):
		# //// Neoffice — the rule judged here is the webshop's: an app that takes its carousels over answers with its own.
		takeover = patch("builder.site_ai.components.replaced_includes", return_value={})
		takeover.start()
		self.addCleanup(takeover.stop)

	def newest(self, pictured, total=8):
		return [{"website_image": "/files/p.jpg" if i < pictured else None} for i in range(total)]

	def test_a_shop_whose_newest_articles_are_pictured_has_something_to_show(self):
		from builder.empty_includes import include_has_data

		with patch("frappe.db.exists", return_value=True), patch("frappe.get_all", return_value=self.newest(5)) as get_all:
			self.assertIs(True, include_has_data("webshop/templates/includes/product_carousel.html"))
		self.assertEqual({"published": 1}, get_all.call_args.kwargs["filters"])
		self.assertEqual(8, get_all.call_args.kwargs["limit"])

	# //// Neoffice — the question the check asks is the question the carousel asks (2026-09-15): a
	# //// catalogue of 380 articles had 9 pictured, none among the eight the carousel fetches, and
	# //// the home drew "Our products" over an empty strip.
	def test_pictures_outside_what_the_carousel_fetches_do_not_count(self):
		from builder.empty_includes import include_has_data

		with patch("frappe.db.exists", return_value=True), patch("frappe.get_all", return_value=self.newest(0)):
			self.assertIs(False, include_has_data("webshop/templates/includes/product_carousel.html"))
		# two pictured of eight is a strip of two: not worth a heading
		with patch("frappe.db.exists", return_value=True), patch("frappe.get_all", return_value=self.newest(2)):
			self.assertIs(False, include_has_data("webshop/templates/includes/product_carousel.html"))
		with patch("frappe.db.exists", return_value=True), patch("frappe.get_all", return_value=self.newest(3)):
			self.assertIs(True, include_has_data("webshop/templates/includes/product_carousel.html"))

	# //// Neoffice — added test (2026-09-15): the render prunes a carousel written with its
	# //// parameters, not only a bare include. The generator always offers them with a title.
	def test_a_configured_include_with_nothing_to_show_is_pruned_at_render(self):
		from builder.empty_includes import BARE_INCLUDE

		configured = (
			'{%- set carousel_title = "Our products" -%}{%- set carousel_limit = 8 -%}'
			'{%- set hide_without_image = true -%}{% include "webshop/templates/includes/product_carousel.html" %}'
		)
		self.assertEqual("webshop/templates/includes/product_carousel.html", BARE_INCLUDE.match(configured).group(1))
		# a tag inside a sentence is the author's own composition and stays
		self.assertIsNone(BARE_INCLUDE.match('Nos nouveautés {% include "webshop/templates/includes/product_carousel.html" %}'))
		self.assertIsNone(BARE_INCLUDE.match('{% include "a/b.html" %} and more'))

	def test_a_shop_whose_brands_have_no_logo_has_nothing_to_show(self):
		from builder.empty_includes import include_has_data

		with patch("frappe.db.exists", return_value=True), patch("frappe.db.count", return_value=0):
			self.assertIs(False, include_has_data("webshop/templates/includes/brand_carousel.html"))

	# //// Neoffice — added tests (2026-09-29): the brand check asks which brands THIS site shows.
	# //// It answered "yes" as soon as one brand of the instance had a logo, whatever the site.
	def test_a_site_that_shows_no_brand_has_no_brand_carousel(self):
		from builder.empty_includes import include_has_data

		with patch("builder.empty_includes._offered_brands", return_value={}), patch(
			"builder.empty_includes.shop_has_pictured", return_value=True
		):
			self.assertIs(False, include_has_data("webshop/templates/includes/brand_carousel.html"))

	def test_only_the_public_logos_of_the_brands_the_site_shows_count(self):
		from builder.empty_includes import include_has_data

		with patch("builder.empty_includes._offered_brands", return_value={"Brand One": 3, "Brand Two": 1}), patch(
			"frappe.db.count", return_value=1
		) as count:
			self.assertIs(True, include_has_data("webshop/templates/includes/brand_carousel.html", "Shop B"))
		doctype, filters = count.call_args.args
		self.assertEqual("Brand", doctype)
		self.assertIn(["name", "in", ["Brand One", "Brand Two"]], filters)
		self.assertIn(["image", "is", "set"], filters)
		# a private file is a broken picture for a visitor
		self.assertIn(["image", "not like", "%/private/%"], filters)
		with patch("builder.empty_includes._offered_brands", return_value={"Brand One": 3}), patch("frappe.db.count", return_value=0):
			self.assertIs(False, include_has_data("webshop/templates/includes/brand_carousel.html", "Shop B"))

	def test_before_the_webshop_rule_the_old_question_stands(self):
		from builder.empty_includes import include_has_data

		with patch("builder.empty_includes._offered_brands", return_value=None), patch(
			"builder.empty_includes.shop_has_pictured", return_value=True
		) as pictured:
			self.assertIs(True, include_has_data("webshop/templates/includes/brand_carousel.html"))
		pictured.assert_called_once_with("Brand", "image")

	def test_the_site_asked_about_is_set_for_the_call_and_restored(self):
		try:
			from webshop.webshop.product_data_engine import brand_pages  # noqa: F401
			assert hasattr(brand_pages, "offered_brands")
		except (ImportError, AssertionError):
			self.skipTest("this webshop has no offered_brands yet")
		import frappe

		from builder.empty_includes import _offered_brands

		seen = []
		previous = getattr(frappe.local, "website_profile", None)
		frappe.local.website_profile = "Site A"
		try:
			# //// Neoffice — no shop app answers here: this is webshop's rule, whatever the site runs.
			with patch("frappe.get_hooks", return_value=[]), patch(
				"webshop.webshop.product_data_engine.brand_pages.offered_brands",
				side_effect=lambda: seen.append(frappe.local.website_profile) or {"Brand One": 1},
			):
				self.assertEqual({"Brand One": 1}, _offered_brands("Site B"))
			self.assertEqual(["Site B"], seen)
			self.assertEqual("Site A", frappe.local.website_profile)
		finally:
			frappe.local.website_profile = previous

	def test_without_the_shop_app_there_is_nothing_to_show(self):
		from builder.empty_includes import include_has_data

		with patch("frappe.db.exists", return_value=False):
			self.assertIs(False, include_has_data("webshop/templates/includes/product_carousel.html"))

	# //// Neoffice — the frozen list became the catalogue (site_ai/components.py, 2026-09-15)
	def test_the_box_of_the_carousels_says_what_an_untouched_tag_does(self):
		# //// Neoffice — an untouched box writes nothing, and the includes read a missing option as off (2026-11-01): the box was declared ticked
		from builder.site_ai import components

		for component in components.BRIDGE:
			if "carousel" not in component.path:
				continue
			switch = next((p for p in component.params if p["name"] == "hide_without_image"), None)
			self.assertIsNotNone(switch, component.path)
			self.assertFalse(switch["default"], component.path)


# //// Neoffice — added tests (2026-12-23): the shop that serves the site says which brands it shows
# //// (hook `offered_brands_provider`); webshop's rule answers only when no shop does.
class TestOfferedBrandsAreAskedOfTheShop(unittest.TestCase):
	PROVIDER = "some_shop.brands.of_site"

	def webshop_rule(self, answer):
		"""A webshop that answers with `answer` (a mock the test reads), whatever is installed here."""
		import sys
		import types

		rule = MagicMock(return_value=answer)
		modules = {}
		for name in (
			"webshop",
			"webshop.webshop",
			"webshop.webshop.product_data_engine",
			"webshop.webshop.product_data_engine.brand_pages",
		):
			modules[name] = types.ModuleType(name)
		modules["webshop.webshop.product_data_engine.brand_pages"].offered_brands = rule
		patcher = patch.dict(sys.modules, modules)
		patcher.start()
		self.addCleanup(patcher.stop)
		return rule

	def no_webshop(self):
		import sys

		patcher = patch.dict(
			sys.modules,
			{
				"webshop": None,
				"webshop.webshop": None,
				"webshop.webshop.product_data_engine": None,
				"webshop.webshop.product_data_engine.brand_pages": None,
			},
		)
		patcher.start()
		self.addCleanup(patcher.stop)

	def provider(self, function):
		hooks = patch("frappe.get_hooks", return_value=[self.PROVIDER])
		attr = patch("frappe.get_attr", return_value=function)
		hooks.start()
		attr.start()
		self.addCleanup(hooks.stop)
		self.addCleanup(attr.stop)

	def test_the_shop_that_serves_the_site_answers_for_the_site_asked_about(self):
		from builder.empty_includes import _offered_brands

		old_rule = self.webshop_rule({"Webshop Brand": 9})
		asked = MagicMock(return_value={"Brand One": 3})
		self.provider(asked)

		self.assertEqual({"Brand One": 3}, _offered_brands("Site B"))
		asked.assert_called_once_with("Site B")
		old_rule.assert_not_called()

	def test_a_shop_with_no_brand_says_so_and_webshop_is_not_asked(self):
		from builder.empty_includes import _offered_brands

		old_rule = self.webshop_rule({"Webshop Brand": 9})
		self.provider(lambda profile: {})

		self.assertEqual({}, _offered_brands("Site B"))
		old_rule.assert_not_called()

	def test_a_shop_that_does_not_serve_the_site_leaves_the_question_to_webshop(self):
		from builder.empty_includes import _offered_brands

		old_rule = self.webshop_rule({"Webshop Brand": 9})
		self.provider(lambda profile: None)

		self.assertEqual({"Webshop Brand": 9}, _offered_brands("Site B"))
		old_rule.assert_called_once_with()

	def test_a_shop_that_fails_is_logged_and_webshop_answers(self):
		from builder.empty_includes import _offered_brands

		old_rule = self.webshop_rule({"Webshop Brand": 9})
		self.provider(MagicMock(side_effect=ValueError("no such table")))

		with patch("frappe.log_error") as log:
			self.assertEqual({"Webshop Brand": 9}, _offered_brands("Site B"))

		# the title first, the traceback second (it would be cut to 140 signs as a title)
		self.assertEqual("Offered brands provider failed", log.call_args.args[0])
		self.assertIn("no such table", log.call_args.args[1])
		old_rule.assert_called_once_with()

	def test_no_shop_and_no_webshop_leave_the_instance_wide_question(self):
		from builder.empty_includes import _offered_brands

		self.no_webshop()
		with patch("frappe.get_hooks", return_value=[]):
			self.assertIsNone(_offered_brands("Site B"))

	def test_the_check_of_the_carousel_follows_the_shop(self):
		from builder.empty_includes import has_pictured_brands

		self.no_webshop()
		self.provider(lambda profile: {"Brand One": 3, "Brand Two": 1})
		with patch("frappe.db.count", return_value=1) as count:
			self.assertIs(True, has_pictured_brands("Site B"))
		self.assertIn(["name", "in", ["Brand One", "Brand Two"]], count.call_args.args[1])

		self.provider(lambda profile: {})
		with patch("frappe.db.count") as count:
			self.assertIs(False, has_pictured_brands("Site B"))
		count.assert_not_called()
