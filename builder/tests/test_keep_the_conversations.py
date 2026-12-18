# //// Neoffice — added file (no upstream equivalent): the conversations kept when a site or its pages go
# //// (builder/site_ai/nora/site_delete.py: keep_the_conversations).
"""Deleting a site's pages must not delete the conversations about it.

Upstream's `Builder Page.on_trash` deletes the chats at a page's home (`page:<id>`). A site's conversations
live at two kinds of home: the page they were opened on and, for the Website tab's, the site
(`site:<profile>`). Before the pages go, `keep_the_conversations` detaches those of the site and of its pages
(home `dashboard`, as upstream's own patch gives a chat with no place) and archives them, so the person finds
what they asked Nora, the texts they pasted into the site included.

Real sessions, named `ZZ Test`; no page is deleted here."""

import frappe
from frappe.tests import IntegrationTestCase

from builder.ai.session import AISession, page_home
from builder.site_ai.nora.site_chat import site_home
from builder.site_ai.nora.site_delete import keep_the_conversations

SITE = "ZZ Test site"
LONG_AGO = "2020-01-01 10:00:00"


class TestKeepTheConversations(IntegrationTestCase):
	def setUp(self):
		self.site_chat = self.chat(site_home(SITE))
		self.page_one_chat = self.chat(page_home("zz-test-page-one"))
		self.page_two_chat = self.chat(page_home("zz-test-page-two"))
		self.other_site_chat = self.chat(site_home("ZZ Test other site"))
		self.other_page_chat = self.chat(page_home("zz-test-another-page"))
		# the instance's only site has the home with no name
		self.only_site_chat = self.chat(site_home(None))

	def tearDown(self):
		frappe.db.rollback()

	def chat(self, home: str) -> str:
		session = AISession.create({"home": home})
		# an old conversation: the list of chats is ordered by when they were last written
		frappe.db.set_value(AISession.DOCTYPE, session.name, "modified", LONG_AGO, update_modified=False)
		return session.name

	def state(self, session_id: str) -> tuple[str, str]:
		return tuple(frappe.db.get_value(AISession.DOCTYPE, session_id, ["home", "status"]))

	def test_the_sites_own_and_its_pages_conversations_are_detached_and_archived(self):
		kept = keep_the_conversations(SITE, ["zz-test-page-one", "zz-test-page-two"])

		self.assertEqual(kept, 3)
		for session_id in (self.site_chat, self.page_one_chat, self.page_two_chat):
			self.assertEqual(self.state(session_id), ("dashboard", "Archived"))

	def test_the_conversations_of_anything_else_stay_where_they_are(self):
		keep_the_conversations(SITE, ["zz-test-page-one", "zz-test-page-two"])

		self.assertEqual(self.state(self.other_site_chat), ("site:ZZ Test other site", "Active"))
		self.assertEqual(self.state(self.other_page_chat), ("page:zz-test-another-page", "Active"))
		self.assertEqual(self.state(self.only_site_chat), ("site:", "Active"))

	def test_the_site_that_is_not_named_leaves_the_tabs_conversations_alone(self):
		# a rebuild replaces pages while the tab's conversation is running it: that one must not be archived
		kept = keep_the_conversations("", ["zz-test-page-one"])

		self.assertEqual(kept, 1)
		self.assertEqual(self.state(self.page_one_chat), ("dashboard", "Archived"))
		self.assertEqual(self.state(self.site_chat), (site_home(SITE), "Active"))
		self.assertEqual(self.state(self.only_site_chat), ("site:", "Active"))

	def test_a_site_with_no_page_keeps_its_own_conversations(self):
		self.assertEqual(keep_the_conversations(SITE, []), 1)
		self.assertEqual(self.state(self.site_chat), ("dashboard", "Archived"))
		self.assertEqual(self.state(self.page_one_chat), ("page:zz-test-page-one", "Active"))

	def test_nothing_to_keep_is_nothing_done(self):
		self.assertEqual(keep_the_conversations("", []), 0)

		for session_id in (self.site_chat, self.page_one_chat, self.other_site_chat):
			self.assertEqual(self.state(session_id)[1], "Active")

	def test_the_chats_keep_their_modified_stamp_and_their_messages(self):
		AISession.get(self.site_chat).append_message("user", "ZZ Test pasted text", message_type="chat")
		frappe.db.set_value(AISession.DOCTYPE, self.site_chat, "modified", LONG_AGO, update_modified=False)

		keep_the_conversations(SITE, [])

		modified = frappe.db.get_value(AISession.DOCTYPE, self.site_chat, "modified")
		self.assertEqual(modified, frappe.utils.get_datetime(LONG_AGO))
		self.assertEqual(frappe.db.count(AISession.MESSAGE_DOCTYPE, {"session": self.site_chat}), 1)

	def test_a_second_call_finds_nothing_left_to_keep(self):
		keep_the_conversations(SITE, ["zz-test-page-one"])

		self.assertEqual(keep_the_conversations(SITE, ["zz-test-page-one"]), 0)
