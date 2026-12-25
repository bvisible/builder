# //// Neoffice — added file (no upstream equivalent): how the site speaks to its visitor, and what is said to the writer only.
"""A person asked for a site that says « tu ». The assistant passed it on inside the positioning text, and every page said « vous »
(2026-12-25). On the same site a section's purpose, said to the writer, was printed for the visitor: « the booking is made directly,
without going through a contact form ». No model is called."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from builder.site_ai.nora import tools
from builder.site_ai.nora.site_builder import page_brief_text, page_sections
from builder.site_ai.nora.site_plan import PlannedPage, PlannedSection, plan_prompt, section_lines

ROLES = ("primary", "secondary", "background", "text", "font-heading", "font-body")
PAGE = {"title": "Enfants", "route": "enfants", "type": "generic"}


def site(address=None, lang="fr"):
	return {
		"site_name": "Atelier Test",
		"activity": "a sports hall",
		"site_type": "vitrine",
		"profile": None,
		"page_types": ["accueil", "generic"],
		"lang": lang,
		"visitor_address": address,
	}


def brief(given):
	handles = {role: f"var(--t-{role})" for role in ROLES}
	with patch("builder.site_ai.nora.site_builder.available_includes", return_value=[]):
		return page_brief_text(
			given,
			SimpleNamespace(),
			PAGE,
			handles,
			"",
			"classic-centered",
			"French",
			[],
			("Contact", "/contact"),
		)


class TestTheSiteSpeaksAsAsked(unittest.TestCase):
	def test_the_plan_and_every_page_are_told_to_say_tu(self):
		for text in (
			brief(site("informal")),
			plan_prompt(site("informal"), SimpleNamespace(), [PAGE], {}, [], "French"),
		):
			self.assertIn("« tu », never « vous »", text)

	def test_each_language_has_its_words_and_one_without_two_ways_is_told_plainly(self):
		self.assertIn("« du », never « Sie »", brief(site("informal", "de")))
		english = brief(site("informal", "en"))
		self.assertIn("speak to its visitor informally, in every title", english)

	def test_nothing_is_said_where_nobody_asked(self):
		for given in (None, "", "formal"):
			self.assertNotIn("VISITOR:", brief(site(given)))

	def test_the_assistant_can_say_it_and_a_call_that_drops_it_is_turned_back(self):
		self.assertIn("visitor_address", tools.CARRIED)


class TestWhatIsSaidToTheWriterOnly(unittest.TestCase):
	def test_a_section_s_purpose_is_marked_as_never_written_on_the_page(self):
		page = PlannedPage(
			title="Enfants",
			route="enfants",
			sections=[
				PlannedSection(kind="booking", purpose="book a session", copy="Réserve ta session"),
				PlannedSection(kind="faq"),
			],
		)
		booking, faq = section_lines(page)
		self.assertIn("never written on the page) book a session", booking)
		self.assertIn("copy: Réserve ta session", booking)
		self.assertEqual(faq, "[faq]")

	def test_the_booking_section_is_described_by_what_it_brings(self):
		booking = [s for s in page_sections(PAGE, False, books=True) if "the visitor books through" in s]
		self.assertEqual(len(booking), 1)
		self.assertNotIn("never a form", booking[0])


if __name__ == "__main__":
	unittest.main()
