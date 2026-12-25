# //// Neoffice — added file (no upstream equivalent): a page that sells one thing takes the booking of that thing.
"""A site made of landing pages, one per kind of booking (birthdays, courses, groups), could not be written (2026-12-25): the booking
component was not offered to a page whose title the generator does not know, its categories were never named to the generator, and a
page made to book received a contact form beside the booking. No model is called."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from builder.site_ai import components
from builder.site_ai.nora import page_form
from builder.site_ai.nora.site_builder import _bare, normalise_pages, page_sections, repair_includes
from builder.site_ai.nora.site_plan import SECTION_KINDS, plan_prompt

PATH = "demo/templates/includes/booking.html"
ROWS = [
	{"value": "Birthdays", "label": "Anniversaires"},
	{"value": "Food & Drinks", "label": "Food & Drinks"},
]
HANDLES = {
	"primary": "var(--t-primary)",
	"secondary": "var(--t-secondary)",
	"background": "var(--t-background)",
	"text": "var(--t-text)",
	"font-heading": "var(--t-font-heading)",
	"font-body": "var(--t-font-body)",
}
PALETTE = {"t-primary": "#7a2e1d", "t-secondary": "#d9b26f", "t-background": "#faf5ee", "t-text": "#2b1810"}


def booking(**more):
	return components.Component(
		**{
			"path": PATH,
			"label": "Booking",
			"shows": "the booking itself",
			"pages": ("generic", "contact"),
			"app": "demo",
			"books": True,
			"params": [
				{
					"name": "group",
					"type": "str",
					"default": "",
					"about": "one category",
					"choices_from": "demo.rows",
				},
				{
					"name": "theme",
					"type": "str",
					"default": "light",
					"about": "light or dark",
					"choices": ["light", "dark"],
				},
			],
			**more,
		}
	)


def body(*tags):
	sections = [
		{
			"blockId": f"s{i}",
			"element": "section",
			"blockName": f"s{i}",
			"children": [{"element": "div", "innerHTML": tag, "children": []}],
		}
		for i, tag in enumerate(tags)
	]
	return [{"blockId": "root", "element": "div", "blockName": "body", "children": sections}]


class BookingCase(unittest.TestCase):
	def setUp(self):
		for mock in (
			patch.object(components, "catalogue", return_value=[booking()]),
			patch.object(components, "replaced_includes", return_value={}),
			patch.object(components, "disabled_paths", return_value=set()),
			patch("frappe.get_attr", return_value=lambda: ROWS),
		):
			mock.start()
			self.addCleanup(mock.stop)


class TestTheRowsOfTheSiteAreNamed(BookingCase):
	def test_the_writer_and_the_plan_read_the_names_of_the_categories(self):
		for said in (booking().describes(), booking().offer()):
			self.assertIn('"Birthdays" (Anniversaires)', said)
			self.assertIn('"Food & Drinks"', said)
		# a list the declaration already words is not said twice
		self.assertNotIn('"dark"', booking().describes())

	def test_a_long_list_is_cut_and_says_so(self):
		many = [{"value": f"Service {i}", "label": f"Service {i}"} for i in range(60)]
		with patch("frappe.get_attr", return_value=lambda: many):
			self.assertIn("and 20 more", booking().describes())
			self.assertIn("and 40 more", booking().offer())

	def test_a_list_that_cannot_be_read_stops_nothing(self):
		with patch("frappe.get_attr", side_effect=ImportError):
			self.assertIn("one category", booking().describes())
			self.assertEqual(booking().offer(), f"{PATH} — the booking itself")


class TestAValueNamesARowOfTheSite(BookingCase):
	def tag(self, value):
		return f'{{%- set group = "{value}" -%}}{{% include "{PATH}" %}}'

	def test_the_name_of_a_row_is_left_as_written(self):
		for value in ("Birthdays", "Food & Drinks", "Food &amp; Drinks", ""):
			self.assertEqual(components.clean_tag(self.tag(value)), self.tag(value))

	def test_its_label_or_another_case_becomes_its_name(self):
		for value in ("Anniversaires", "anniversaires", "birthdays"):
			self.assertEqual(components.clean_tag(self.tag(value)), self.tag("Birthdays"))

	def test_a_name_the_site_does_not_have_goes(self):
		self.assertEqual(components.clean_tag(self.tag("Weddings")), f'{{% include "{PATH}" %}}')

	def test_a_page_keeps_its_booking_through_the_repair(self):
		blocks = body(self.tag("anniversaires"))
		self.assertEqual(repair_includes(blocks, [booking()]), (1, 0))
		self.assertEqual(blocks[0]["children"][0]["children"][0]["innerHTML"], self.tag("Birthdays"))


class TestAPageMadeToBookHasOneWayToBook(BookingCase):
	def added(self, title, *tags):
		blocks = body("<p>Bonjour</p>", *tags)
		return page_form.ensure_form(
			blocks, {"type": "contact", "title": title}, _bare(title), HANDLES, PALETTE
		)

	def test_no_contact_form_beside_the_booking(self):
		for title in ("Réserver", "Réservation", "Prendre rendez-vous", "Book a table", "Terminvereinbarung"):
			self.assertFalse(self.added(title, f'{{% include "{PATH}" %}}'), title)

	def test_without_the_booking_the_form_is_still_given(self):
		self.assertTrue(self.added("Réserver"))

	def test_a_contact_page_and_a_quote_keep_their_form(self):
		for title in ("Contact", "Demande de devis"):
			self.assertTrue(self.added(title, f'{{% include "{PATH}" %}}'), title)

	def test_a_component_that_does_not_book_is_no_booking(self):
		with patch.object(components, "catalogue", return_value=[booking(books=False)]):
			self.assertTrue(self.added("Réserver", f'{{% include "{PATH}" %}}'))


class TestThePlans(BookingCase):
	def test_a_page_about_one_thing_is_offered_the_booking(self):
		pages = normalise_pages([{"title": "Anniversaires"}, {"title": "Réserver"}], "vitrine")
		self.assertEqual(
			{p["title"]: p["type"] for p in pages}, {"Anniversaires": "generic", "Réserver": "contact"}
		)
		for page in pages:
			self.assertEqual([c.path for c in components.for_page(page["type"])], [PATH], page["title"])

	def test_the_static_sections(self):
		def said(title, kind, books):
			return page_sections({"title": title, "route": "x", "type": kind}, False, books=books)

		self.assertTrue(any("the booking itself" in s for s in said("Anniversaires", "generic", True)))
		self.assertFalse(any("the booking itself" in s for s in said("Anniversaires", "generic", False)))
		booked = said("Réserver", "contact", True)
		self.assertTrue(any("the booking itself" in s for s in booked))
		self.assertFalse(any(s.startswith("a contact form") for s in booked))
		self.assertTrue(any(s.startswith("a contact form") for s in said("Contact", "contact", True)))
		self.assertTrue(any(s.startswith("a contact form") for s in said("Réserver", "contact", False)))

	def test_the_plan_is_told_only_where_a_page_can_book(self):
		def prompt(books):
			site = {"site_name": "Arena", "activity": "a sports hall", "site_type": "vitrine", "books": books}
			page = {"route": "anniversaires", "title": "Anniversaires", "type": "generic"}
			return plan_prompt(
				site, SimpleNamespace(), [page], {"anniversaires": [booking().offer()]}, [], "French"
			)

		self.assertIn("BOOKING IN THE PAGE", prompt(True))
		self.assertIn('"Birthdays" (Anniversaires)', prompt(True))
		self.assertNotIn("BOOKING IN THE PAGE", prompt(False))
		self.assertIn("booking", SECTION_KINDS)


if __name__ == "__main__":
	unittest.main()
