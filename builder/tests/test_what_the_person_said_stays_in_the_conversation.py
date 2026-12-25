# //// Neoffice — added file (no upstream equivalent): what the person said stays in the conversation, however long it gets.
"""The model is given the last ten messages of a conversation. A guided interview is a question and an answer each time: the prices, the hours
and the address given at the start were gone by the time the person asked for the same site again "with the same information", and the site was
started on two empty sentences (2026-12-25). What is pinned here: the person's older messages come first, in their words and in order; the
assistant's do not; a short conversation is given as it is; a very long one keeps its first message and the newest. No model, no database."""

import unittest
from unittest.mock import patch

import frappe

from builder.ai.session import AISession

FACTS = "Adults: 49 CHF a head, one hour, four to ten players. Closed on Mondays."


def conversation(*turns):
	"""The rows of a conversation, oldest first: ("user" | "assistant", text[, status])."""
	return [
		frappe._dict(name=f"m{i}", role=turn[0], content=turn[1], message_type="text", status=(turn[2] if len(turn) > 2 else None), metadata_json=None)
		for i, turn in enumerate(turns)
	]


def given_to_the_model(rows):
	"""What build_context_messages answers for these rows, the last one being the message that is sent now."""

	def get_all(_doctype, filters=None, fields=None, order_by="", limit_page_length=0, **_kw):
		found = [r for r in rows if r.name not in (filters.get("name") or [None, []])[1] and filters.get("role") in (None, r.role)]
		found = found[::-1] if "desc" in order_by else found
		return found[:limit_page_length] if limit_page_length else found

	session = AISession(frappe._dict(name="a-session"))
	with patch.object(frappe.db, "get_all", side_effect=get_all):
		return session.build_context_messages()


def interview(first="I want a site for my hall.", questions=8):
	turns = [("user", first), ("assistant", "One page, or several?"), ("user", FACTS)]
	for i in range(questions):
		turns += [("assistant", f"Question {i}?"), ("user", f"Answer {i}.")]
	return conversation(*turns)


class TestWhatThePersonSaidStays(unittest.TestCase):
	def test_the_facts_given_at_the_start_reach_the_model(self):
		given = given_to_the_model(interview())
		self.assertIn(FACTS, "".join(m["content"] for m in given))
		self.assertEqual("user", given[0]["role"])
		self.assertLess(given[0]["content"].index("I want a site"), given[0]["content"].index(FACTS), "oldest first")

	def test_only_the_persons_words_come_back_and_once(self):
		given = given_to_the_model(interview())
		self.assertNotIn("One page, or several?", given[0]["content"])
		self.assertEqual(1, "".join(m["content"] for m in given).count("Answer 5."))
		self.assertNotIn("Answer 7.", "".join(m["content"] for m in given), "the message sent now is not its own past")

	def test_the_roles_still_take_turns(self):
		for questions in range(4, 10):
			roles = [m["role"] for m in given_to_the_model(interview(questions=questions))]
			self.assertTrue(all(a != b for a, b in zip(roles, roles[1:])), roles)

	def test_a_short_conversation_is_given_as_it_is(self):
		rows = conversation(("user", "Hello"), ("assistant", "Hello."), ("user", "A site, please."))
		self.assertEqual([{"role": "user", "content": "Hello"}, {"role": "assistant", "content": "Hello."}], given_to_the_model(rows))

	def test_a_message_that_was_stopped_is_not_brought_back(self):
		rows = conversation(("user", "Make it all pink", "cancelled"), ("assistant", "Ok."), *[(r.role, r.content) for r in interview()])
		self.assertNotIn("pink", "".join(m["content"] for m in given_to_the_model(rows)))

	def test_a_very_long_past_keeps_its_first_message_and_the_newest(self):
		long = [turn for i in range(20) for turn in (("user", f"Page {i}. " + "x" * 2000), ("assistant", "Done."))]
		given = given_to_the_model(conversation(("user", FACTS), ("assistant", "Noted."), *long, ("user", "And now?")))
		self.assertIn(FACTS, given[0]["content"])
		self.assertIn("Page 14. ", given[0]["content"])
		self.assertNotIn("Page 2. ", given[0]["content"])
		self.assertLess(len(given[0]["content"]), AISession.EARLIER_WORDS_CHARS + 500)


if __name__ == "__main__":
	unittest.main()
