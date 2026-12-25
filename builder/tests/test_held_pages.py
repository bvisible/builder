# //// Neoffice — added file (no upstream equivalent): tests of site_ai/nora/held_pages.py.
"""A page the look refused, then published by the person, is found: in the menu, at its place, and by the links that lead to it.

No browser, no model, nothing written: the stored pages and the site's chrome are stand-ins."""

import json
import pathlib
import re
import unittest
from unittest.mock import patch

import frappe

from builder.site_ai.nora import held_pages

CREATED = [
	{"name": "home", "title": "Home", "route": "/home"},
	{"name": "adults", "title": "Adults", "route": "/adults"},
	{"name": "children", "title": "Children", "route": "/children"},
	{"name": "parties", "title": "Parties", "route": "/parties"},
]


def link(block, href):
	return {"element": "a", "blockId": block, "attributes": {"href": href}}


def home_blocks():
	return [{"element": "div", "blockId": "root", "children": [link("a", "/adults"), link("c", "/children#book"), link("logo", "/"), link("p", "/parties")]}]


def hrefs(blocks):
	return [c["attributes"]["href"] for c in blocks[0]["children"]]


class Chrome(frappe._dict):
	def append(self, table, row):
		self.setdefault(table, []).append(frappe._dict(row))

	def save(self, **kwargs):
		self.saved = True


def chrome(*urls, footer=None):
	rows = [frappe._dict(label=u, url=u, idx=i, column_name="Navigation") for i, u in enumerate(urls, 1)]
	feet = [frappe._dict(label=u, url=u, idx=i, column_name="Navigation") for i, u in enumerate(footer or urls, 1)]
	return Chrome(menu_items=rows, footer_links=feet, cta_url="/contact")


class TestAPageIsHeld(unittest.TestCase):
	def close(self):
		self.written, self.notes = {}, {}
		with (
			patch("builder.site_ai.nora.site_builder.stored_page", side_effect=lambda name: (home_blocks() if name == "home" else [], "")),
			patch.object(frappe.db, "get_value", return_value=None),
			patch.object(frappe.db, "set_value", side_effect=lambda dt, name, field, value, **kw: self.notes.update({name: json.loads(value)})),
		):
			shown = [p for p in CREATED if p["name"] != "children"]
			return held_pages.close([CREATED[2]], CREATED, shown, lambda page, blocks, script: self.written.update({page["name"]: blocks}))

	def test_its_links_go_to_the_home_and_only_the_page_that_has_one_is_written(self):
		self.assertEqual(self.close(), {"Home": 1})
		self.assertEqual(list(self.written), ["home"])
		self.assertEqual(hrefs(self.written["home"]), ["/adults", "/", "/", "/parties"])

	def test_the_page_remembers_its_links_and_what_comes_before_it(self):
		self.close()
		self.assertEqual(self.notes, {"children": {"before": ["", "adults"], "links": [{"page": "home", "block": "c", "href": "/children#book"}]}})


class TestItGoesLive(unittest.TestCase):
	def test_only_the_links_that_were_taken_come_back_with_their_fragment(self):
		blocks = home_blocks()
		blocks[0]["children"][1]["attributes"]["href"] = "/"
		self.assertEqual(held_pages.put_back(blocks, {"c": "/children#book"}, "children"), 1)
		self.assertEqual(hrefs(blocks), ["/adults", "/children#book", "/", "/parties"])

	def test_a_link_the_person_changed_since_is_left_alone(self):
		blocks = home_blocks()
		blocks[0]["children"][1]["attributes"]["href"] = "/adults"
		self.assertEqual(held_pages.put_back(blocks, {"c": "/children"}, "children"), 0)

	def test_a_page_whose_address_changed_is_reached_at_its_new_one(self):
		blocks = [link("c", "/")]
		held_pages.put_back(blocks, {"c": "/children?day=1"}, "juniors")
		self.assertEqual(blocks[0]["attributes"]["href"], "/juniors?day=1")

	def enter(self, config, before=("", "adults"), route="children", title="Children"):
		page = frappe._dict(route=route, page_title=title, neo_website_profile="A site", language="en")
		with patch("builder.api._get_site_chrome_config", return_value=config):
			return held_pages.enter_the_chrome(page, set(before))

	def test_it_takes_its_place_in_the_menu_and_in_the_footer(self):
		config = chrome("/adults", "/parties", footer=("/", "/adults", "/parties", "/contact"))
		self.assertTrue(self.enter(config))
		self.assertEqual([r.url for r in config.menu_items], ["/adults", "/children", "/parties"])
		self.assertEqual([r.idx for r in config.menu_items], [1, 2, 3])
		self.assertEqual([r.url for r in config.footer_links], ["/", "/adults", "/children", "/parties", "/contact"])
		self.assertEqual(config.footer_links[2].column_name, "Navigation")
		self.assertTrue(config.saved)

	def test_the_first_page_after_the_home_opens_the_menu(self):
		config = chrome("/parties", "/prices")
		self.enter(config, before=("",))
		self.assertEqual(config.menu_items[0].url, "/children")

	def test_a_menu_the_person_rebuilt_takes_it_at_its_end(self):
		config = chrome("/prices", "/hours")
		self.enter(config)
		self.assertEqual(config.menu_items[-1].url, "/children")

	def test_a_page_the_menu_already_names_is_not_named_twice(self):
		config = chrome("/adults", "/children")
		self.assertFalse(self.enter(config))
		self.assertFalse(config.saved)

	def test_the_page_of_the_header_button_enters_the_footer_only(self):
		config = chrome("/adults")
		self.enter(config, route="contact", title="Contact")
		self.assertEqual([r.url for r in config.menu_items], ["/adults"])
		self.assertEqual([r.url for r in config.footer_links], ["/adults", "/contact"])

	def test_a_legal_page_enters_neither(self):
		config = chrome("/adults")
		self.assertFalse(self.enter(config, route="privacy-policy", title="Privacy"))

	def test_a_failure_never_stops_the_publication_and_is_logged(self):
		class Page(frappe._dict):
			def db_set(self, *a, **kw):
				self.cleared = True

		page = Page(route="children", held_by_build=json.dumps({"before": [], "links": []}))
		with patch.object(held_pages, "enter_the_chrome", side_effect=ValueError("x")), patch.object(frappe, "log_error") as logged:
			self.assertFalse(held_pages.reopen(page))
		self.assertTrue(page.cleared)
		logged.assert_called_once()


class TestThePageKeepsItsHeight(unittest.TestCase):
	def test_the_page_never_shrinks_in_the_column_of_the_screen_nor_scrolls_by_itself(self):
		sheet = (pathlib.Path(__file__).parent.parent / "templates/generators/webpage.html").read_text(encoding="utf-8")
		self.assertRegex(re.sub(r"\s+", " ", sheet), r"body > \.builder-page-content \{ flex-shrink: 0; overflow-x: clip; \}")
