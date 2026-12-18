# //// Neoffice — added file (no upstream equivalent): the patch that gives the Website tab's old
# //// conversations their own home (builder/builder/patches/move_site_chats_to_site_homes.py).
"""Upstream's `move_ai_sessions_to_homes` gave every chat the home `page:<its page>`, the Website tab's
too: they were anchored on the site's home page. A conversation of the tab is told by the `siteChat` mark
of its messages (the site); the patch moves it to `site:<profile>`, so the editor's lists stop at its own
chats and the tab's list is the chats at the site's home.

Real sessions and messages (the patch reads the database), named `ZZ Test`; the patch runs on every marked
conversation of the site, the test reads only its own."""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from builder.ai.session import AISession, page_home
from builder.builder.patches import move_site_chats_to_site_homes
from builder.site_ai.nora.site_chat import site_home

EDITOR_HOME = page_home("zz-test-page-the-chat-was-anchored-on")


class TestMoveSiteChatsToSiteHomes(IntegrationTestCase):
	def tearDown(self):
		frappe.db.rollback()

	def chat(self, *messages: dict, home: str = EDITOR_HOME) -> str:
		"""A conversation anchored on a page, as upstream's patch left it, with a user message per `messages`
		entry (its metadata), the oldest first."""
		session = AISession.create({"home": home})
		for age, metadata in enumerate(reversed(messages), start=1):
			name = session.append_message(
				"user", "ZZ Test message", message_type="chat", task_type="agent", metadata=metadata
			)
			# one message after the other, whatever the clock's resolution
			frappe.db.set_value(
				AISession.MESSAGE_DOCTYPE,
				name,
				"creation",
				frappe.utils.add_to_date(frappe.utils.now_datetime(), minutes=-age),
				update_modified=False,
			)
		return session.name

	def home_of(self, session_id: str) -> str:
		return frappe.db.get_value(AISession.DOCTYPE, session_id, "home")

	def test_a_conversation_of_the_tab_moves_to_its_sites_home(self):
		tab = self.chat({"siteChat": "ZZ Test site"})

		move_site_chats_to_site_homes.execute()

		self.assertEqual(self.home_of(tab), site_home("ZZ Test site"))
		self.assertEqual(self.home_of(tab), "site:ZZ Test site")

	def test_a_conversation_of_the_editor_stays_where_it_is(self):
		editor = self.chat({}, {"displayText": "Shorten the title"})

		move_site_chats_to_site_homes.execute()

		self.assertEqual(self.home_of(editor), EDITOR_HOME)

	def test_the_instances_only_site_has_the_home_with_no_name(self):
		tab = self.chat({"siteChat": ""})

		move_site_chats_to_site_homes.execute()

		self.assertEqual(self.home_of(tab), "site:")

	def test_the_latest_marked_message_says_the_site(self):
		tab = self.chat({"siteChat": "ZZ Test first site"}, {}, {"siteChat": "ZZ Test second site"})

		move_site_chats_to_site_homes.execute()

		self.assertEqual(self.home_of(tab), "site:ZZ Test second site")

	def test_only_the_marked_conversations_move_when_both_kinds_share_a_page(self):
		tab = self.chat({"siteChat": "ZZ Test site"})
		editor = self.chat({})
		other_tab = self.chat({"siteChat": "ZZ Test other site"})

		move_site_chats_to_site_homes.execute()

		self.assertEqual(self.home_of(tab), "site:ZZ Test site")
		self.assertEqual(self.home_of(other_tab), "site:ZZ Test other site")
		self.assertEqual(self.home_of(editor), EDITOR_HOME)

	def test_a_second_run_changes_nothing(self):
		tab = self.chat({"siteChat": "ZZ Test site"})
		editor = self.chat({})
		move_site_chats_to_site_homes.execute()

		with patch.object(frappe.db, "set_value", wraps=frappe.db.set_value) as written:
			move_site_chats_to_site_homes.execute()

		self.assertEqual(self.home_of(tab), "site:ZZ Test site")
		self.assertEqual(self.home_of(editor), EDITOR_HOME)
		# a conversation already at its home is not written again
		calls = [call.args for call in written.call_args_list]
		sessions_written = [args[1] for args in calls if args[0] == AISession.DOCTYPE]
		self.assertNotIn(tab, sessions_written)
		self.assertNotIn(editor, sessions_written)

	def test_a_move_does_not_touch_the_conversations_modified_stamp(self):
		tab = self.chat({"siteChat": "ZZ Test site"})
		long_ago = "2020-01-01 10:00:00"
		frappe.db.set_value(AISession.DOCTYPE, tab, "modified", long_ago, update_modified=False)

		move_site_chats_to_site_homes.execute()

		# the list of conversations is ordered by it: a patch must not push the old ones to the top
		modified = frappe.db.get_value(AISession.DOCTYPE, tab, "modified")
		self.assertEqual(modified, frappe.utils.get_datetime(long_ago))

	def test_a_message_of_the_assistant_never_names_a_site(self):
		session = AISession.create({"home": EDITOR_HOME})
		session.append_message(
			"assistant",
			"ZZ Test reply",
			message_type="chat",
			task_type="agent",
			metadata={"siteChat": "ZZ Test site"},
		)

		move_site_chats_to_site_homes.execute()

		self.assertEqual(self.home_of(session.name), EDITOR_HOME)

	def test_a_database_with_no_home_column_is_left_alone(self):
		tab = self.chat({"siteChat": "ZZ Test site"})

		with patch.object(frappe.db, "has_column", return_value=False):
			move_site_chats_to_site_homes.execute()

		self.assertEqual(self.home_of(tab), EDITOR_HOME)
