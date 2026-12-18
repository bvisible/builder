# //// Neoffice — added file (no upstream equivalent): the words of a turn that changed the page, said in the
# //// person's language (builder/ai/agent/page/summary.py).
"""`describe_changes` is the last line of a turn the model left without a reply, and the person reads it.

Upstream wrote it in English ("Applied 40 changes to the page"). Ours is translatable: one phrase per
number (frappe has no plural forms), each with its `{0}` so a language puts the number where it goes, and a
`{0} and {1}` that joins the parts."""

import unittest
from unittest.mock import patch

import frappe

from builder.ai.agent.page.summary import GENERATED, describe_changes


def ops(**counts: int) -> list[dict]:
	"""`ops(add_block=2, move_block=1)`: the operations of a turn, by tool name."""
	return [{"tool_name": name} for name, count in counts.items() for _ in range(count)]


FRENCH = {
	"added {0} block": "{0} bloc ajouté",
	"added {0} blocks": "{0} blocs ajoutés",
	"updated {0} block": "{0} bloc modifié",
	"updated {0} blocks": "{0} blocs modifiés",
	"{0} and {1}": "{0} et {1}",
	"Applied {0} change to the page": "{0} modification appliquée à la page",
	"Applied {0} changes to the page": "{0} modifications appliquées à la page",
}


def speaking_french():
	return patch.object(frappe, "_", side_effect=lambda text: FRENCH.get(text, text))


class TestWhatEachNumberSays(unittest.TestCase):
	def test_one_block_and_many_blocks_are_not_the_same_phrase(self):
		self.assertEqual(describe_changes(ops(add_block=1)), "Added 1 block")
		self.assertEqual(describe_changes(ops(add_block=4)), "Added 4 blocks")
		self.assertEqual(describe_changes(ops(update_block=1)), "Updated 1 block")
		self.assertEqual(describe_changes(ops(update_block=3)), "Updated 3 blocks")
		self.assertEqual(describe_changes(ops(remove_block=1)), "Removed 1 block")
		self.assertEqual(describe_changes(ops(remove_block=2)), "Removed 2 blocks")
		self.assertEqual(describe_changes(ops(move_block=1)), "Moved 1 block")
		self.assertEqual(describe_changes(ops(move_block=5)), "Moved 5 blocks")

	def test_the_parts_are_joined_in_a_fixed_order_with_and_before_the_last(self):
		# the order of the kinds, not the order of the operations
		self.assertEqual(
			describe_changes(ops(move_block=1, update_block=2, add_block=1)),
			"Added 1 block, updated 2 blocks and moved 1 block",
		)
		self.assertEqual(
			describe_changes(ops(add_block=2, remove_block=1)), "Added 2 blocks and removed 1 block"
		)

	def test_the_page_and_its_scripts_have_their_own_words(self):
		self.assertEqual(describe_changes(ops(set_page_blocks=1)), "Updated the page")
		self.assertEqual(describe_changes(ops(set_page_script=1)), "Added a script")
		self.assertEqual(describe_changes(ops(update_script=2)), "Updated a script")
		self.assertEqual(describe_changes(ops(detach_page_script=1)), "Removed a script")
		self.assertEqual(
			describe_changes(ops(add_block=1, set_page_script=1)), "Added 1 block and added a script"
		)

	def test_a_generated_page_is_not_counted_in_blocks(self):
		self.assertEqual(describe_changes(ops(generate_page=1, add_block=3)), GENERATED)

	def test_operations_it_has_no_word_for_are_counted_as_changes(self):
		self.assertEqual(describe_changes(ops(set_page_settings=1)), "Applied 1 change to the page")
		self.assertEqual(
			describe_changes(ops(set_page_settings=2, publish_page=1)), "Applied 3 changes to the page"
		)
		self.assertEqual(describe_changes([]), "Applied 0 changes to the page")

	def test_no_period_ends_the_line(self):
		# these render as timeline rows, which carry none
		for operations in (ops(add_block=2), ops(set_page_script=1), ops(publish_page=2)):
			self.assertFalse(describe_changes(operations).endswith("."))


class TestTheWordsAreTheTranslators(unittest.TestCase):
	"""A phrase the person reads goes through `frappe._`, singular and plural apart."""

	def test_every_phrase_of_a_line_is_asked_of_the_translator(self):
		asked = []

		def spy(text):
			asked.append(text)
			return text

		with patch.object(frappe, "_", side_effect=spy):
			describe_changes(ops(add_block=1, update_block=2))
		phrases = ("added {0} block", "added {0} blocks", "updated {0} block", "updated {0} blocks")
		for phrase in (*phrases, "{0} and {1}"):
			self.assertIn(phrase, asked)

	def test_the_phrases_of_a_change_it_has_no_word_for_are_asked_too(self):
		asked = []

		def spy(text):
			asked.append(text)
			return text

		with patch.object(frappe, "_", side_effect=spy):
			describe_changes(ops(publish_page=2))
		self.assertIn("Applied {0} change to the page", asked)
		self.assertIn("Applied {0} changes to the page", asked)

	def test_a_language_puts_the_number_where_it_goes(self):
		with speaking_french():
			self.assertEqual(describe_changes(ops(add_block=1)), "1 bloc ajouté")
			self.assertEqual(describe_changes(ops(add_block=3)), "3 blocs ajoutés")
			self.assertEqual(
				describe_changes(ops(add_block=1, update_block=2)), "1 bloc ajouté et 2 blocs modifiés"
			)
			self.assertEqual(describe_changes(ops(publish_page=1)), "1 modification appliquée à la page")
			self.assertEqual(describe_changes(ops(publish_page=3)), "3 modifications appliquées à la page")

	def test_the_generated_page_line_is_translated_as_a_whole(self):
		with patch.object(frappe, "_", side_effect=lambda text: f"<{text}>"):
			self.assertEqual(describe_changes(ops(generate_page=1)), f"<{GENERATED}>")
