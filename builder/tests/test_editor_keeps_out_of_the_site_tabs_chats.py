# //// Neoffice — added file (no upstream equivalent): the editor's chat and the Website tab's conversations (13.11).
"""The editor's chat never reopens, lists nor writes into a conversation of the Website tab.

A chat lives at a home (upstream 1.41): the editor's at the page it edits (`page:<id>`), the tab's at the site it
talks about (`site:<profile>`, site_chat.site_home). Chats are global, so a chat is opened by its id from any home:
the editor must not reopen the tab's, list it, nor write into it (13.11).
"""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from builder.ai import api
from builder.ai.session import AISession, page_home
from builder.site_ai.nora.site_chat import editor_session, site_home, site_session_names


class TestTheEditorKeepsOutOfTheSiteTabsChats(IntegrationTestCase):
	def setUp(self):
		self.page = frappe.get_doc(
			{"doctype": "Builder Page", "page_title": "ZZ Test editor and the site's tab"}
		).insert()
		self.editor = self.chat(page_home(self.page.name), "Raccourcis le titre", {})
		self.tab = self.chat(site_home("test-site"), "Change la photo", {"siteChat": "test-site"})
		# the tab's conversation is the user's latest
		frappe.db.set_value(
			AISession.DOCTYPE,
			self.tab,
			"last_interaction_on",
			frappe.utils.add_to_date(frappe.utils.now_datetime(), minutes=5),
		)

	def tearDown(self):
		frappe.db.rollback()

	def chat(self, home: str, text: str, metadata: dict) -> str:
		session = AISession.create({"home": home})
		session.append_message("user", text, message_type="chat", task_type="agent", metadata=metadata)
		return session.name

	def test_the_tabs_conversations_are_told_apart(self):
		self.assertEqual(site_session_names("test-site"), [self.tab])

	def test_the_editor_reopens_its_own_conversation_not_the_tabs_latest(self):
		self.assertEqual(api.get_ai_session(page_home(self.page.name))["session_id"], self.editor)

	def test_asked_for_the_tabs_conversation_the_editor_reopens_its_own(self):
		result = api.get_ai_session(page_home(self.page.name), session_id=self.tab)

		self.assertEqual(result["session_id"], self.editor)

	def test_the_tabs_conversations_are_not_in_the_editors_list(self):
		names = [row["name"] for row in api.list_ai_sessions(limit=50)]
		self.assertIn(self.editor, names)
		self.assertNotIn(self.tab, names)

	def test_a_turn_sent_to_the_tabs_conversation_starts_one_of_its_own(self):
		self.assertIsNone(editor_session(self.tab))
		self.assertEqual(editor_session(self.editor), self.editor)
		self.assertIsNone(editor_session(None))

	def test_a_question_asked_in_the_editor_never_lands_in_the_tabs_conversation(self):
		with (
			patch.object(api.ModelRegistry, "get_default", return_value="test/model"),
			patch.object(api.ModelRegistry, "is_known_model", return_value=True),
			patch.object(api, "resolve_api_key", return_value="key"),
			patch.object(api.frappe, "enqueue") as enqueue,
		):
			result = api.run(
				"Raccourcis le titre", page_home(self.page.name), model="test/model", session_id=self.tab
			)

		started = result["session_id"]
		self.assertNotEqual(started, self.tab)
		self.assertEqual(frappe.db.get_value(AISession.DOCTYPE, started, "home"), page_home(self.page.name))
		self.assertEqual(enqueue.call_args.kwargs["session_id"], started)
		# the tab's conversation keeps its home and its one message
		self.assertEqual(frappe.db.get_value(AISession.DOCTYPE, self.tab, "home"), site_home("test-site"))
		self.assertEqual(len(AISession.get(self.tab).get_messages()), 1)
