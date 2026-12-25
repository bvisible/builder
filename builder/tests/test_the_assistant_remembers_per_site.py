# //// Neoffice — added file (no upstream equivalent): the facts the assistant keeps are those of the site they were said on.
"""An instance can serve several sites, each a business of its own. The assistant that built the site of a sports hall was given the facts
it had kept about a lifestyle brand three months before (2026-12-25). No model is called."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from builder.ai.agent.tools import memory

FACTS = [
	SimpleNamespace(name="old", content="The owner prefers short headings."),
	SimpleNamespace(name="mine", content="Site 'Arena': the owner is Camille."),
	SimpleNamespace(name="other", content="Site 'Five Burrows': an English lifestyle collective."),
]


class TestTheAssistantRemembersPerSite(unittest.TestCase):
	def read(self, site):
		with (
			patch.object(memory, "site_of", return_value=site),
			patch("frappe.get_all", return_value=list(FACTS)),
		):
			return memory.memory_context("page-1")

	def test_a_site_reads_its_facts_and_never_those_of_another(self):
		said = self.read("Arena")
		self.assertIn("the owner is Camille", said)
		self.assertNotIn("Five Burrows", said)

	def test_a_fact_kept_under_no_name_is_read_with_the_name_of_the_open_site(self):
		said = self.read("Arena")
		self.assertIn("short headings", said)
		self.assertIn("the open page belongs to 'Arena'", said)

	def test_where_there_is_one_site_nothing_is_added(self):
		said = self.read(None)
		self.assertIn("short headings", said)
		self.assertNotIn("several sites", said)

	def test_a_fact_is_kept_under_the_name_of_its_site(self):
		ctx = SimpleNamespace(workspace=SimpleNamespace(page_id="page-1"))
		for site, kept in (
			("Arena", "Site 'Arena': the hall opens at ten."),
			(None, "the hall opens at ten."),
		):
			with (
				patch.object(memory, "site_of", return_value=site),
				patch.object(memory, "save_fact") as save,
			):
				save.return_value = "Remembered."
				memory.run_remember(ctx, {"fact": "the hall opens at ten."})
				save.assert_called_once_with(kept)


if __name__ == "__main__":
	unittest.main()
