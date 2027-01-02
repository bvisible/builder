# //// Neoffice — added file (no upstream equivalent): the entry an app puts in the site's menu by itself.
"""A page an app opens is led to by the menu visitors see, and no longer once it closes."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from builder.site_editor import menus as editor
from builder.site_menu import app_entries, tree

CONFIG = "Website Header Footer Config"
PAGE = "/our-lessons"


class TestTheEntryOfAnApp(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.set_default(app_entries.GIVEN, "[]")
		self.menu = self.entry("Main menu", None)
		self.entry("Services", self.menu, "/services", 1)
		self.contact = self.entry("Contact", self.menu, "/contact", 2)
		# the main header is the one visitors see, whatever sites this instance keeps
		main_site = patch("builder.site_editor.menus.default_site", return_value=None)
		main_site.start()
		self.addCleanup(main_site.stop)
		before = frappe.db.get_single_value(CONFIG, "header_menu")
		self.addCleanup(frappe.db.set_single_value, CONFIG, "header_menu", before)
		frappe.db.set_single_value(CONFIG, "header_menu", self.menu)
		frappe.clear_document_cache(CONFIG, CONFIG)

	def entry(self, title, parent, url=None, order=0, **more):
		link = {"link_type": "url", "link_url": url} if url else {}
		doc = {"doctype": "Site Menu", "title": title, "parent_site_menu": parent, "display_order": order}
		return frappe.get_doc({**doc, **link, **more}).insert().name

	def shown(self):
		return [(node.label, node.url) for node in tree.tree(self.menu)]

	def follow(self, shown=True, **more):
		return app_entries.follow(PAGE, "Our lessons", shown, **more)

	def test_the_menu_visitors_see_leads_to_the_page_while_it_is_open(self):
		self.assertTrue(self.follow())
		self.assertEqual(self.shown()[-1], ("Our lessons", PAGE))
		self.assertEqual(len(self.shown()), 3)
		# the copy Frappe's own pages read says the same
		self.assertIn(PAGE, [row.url for row in frappe.get_doc("Website Settings").top_bar_items])

		self.follow()
		self.assertEqual(len(self.shown()), 3, "asked again every day, it is put once")

		self.follow(False)
		self.assertEqual([label for label, _url in self.shown()], ["Services", "Contact"])

	def test_what_a_person_made_of_it_stays(self):
		self.follow()
		name = next(node.name for node in tree.tree(self.menu) if node.url == PAGE)
		frappe.get_doc("Site Menu", name).update({"title": "Learn", "parent_site_menu": self.contact}).save()

		self.follow()

		self.assertEqual(self.shown(), [("Services", "/services"), ("Contact", "/contact")])
		self.assertEqual([node.label for node in tree.tree(self.menu)[1].children], ["Learn"])

		frappe.get_doc("Site Menu", name).update({"enabled": 0}).save()
		self.follow()
		self.assertEqual(len(tree.entries(self.menu)), 3, "switched off is not missing")

	def test_removed_by_the_owner_it_is_not_put_back_until_the_page_opens_again(self):
		self.follow()
		editor.delete_entry(self.menu, next(n.name for n in tree.tree(self.menu) if n.url == PAGE))

		self.follow()
		self.assertNotIn(PAGE, [url for _label, url in self.shown()])

		self.follow(False)
		self.follow()
		self.assertIn(PAGE, [url for _label, url in self.shown()])

	def test_an_update_or_the_daily_run_adds_nothing_to_the_menu_of_a_site(self):
		before = self.shown()
		with patch.object(app_entries, "by_itself", return_value=True):
			self.follow()
		self.follow()  # somebody saves the settings of an app whose page was open already
		self.assertEqual(self.shown(), before)

	def test_it_knows_an_update_and_the_scheduler_from_a_person(self):
		self.assertFalse(app_entries.by_itself())
		with patch.dict(frappe.flags, {"in_migrate": True}):
			self.assertTrue(app_entries.by_itself())
		for method, alone in (
			("frappe.core.doctype.scheduled_job_type.scheduled_job_type.run_scheduled_job", True),
			("lms.lms.neoffice_commerce.sync_courses_menu", False),
		):
			frappe.local.job = frappe._dict(method=method)
			try:
				self.assertEqual(app_entries.by_itself(), alone, method)
			finally:
				del frappe.local.job

	def test_what_the_owner_wrote_to_a_page_that_never_opened_is_theirs(self):
		self.entry("Mine", self.menu, PAGE, 3)
		self.follow(False)
		self.assertEqual(self.shown()[-1], ("Mine", PAGE))

	def test_the_copy_of_the_menu_forgets_a_closed_page_it_held_alone(self):
		frappe.db.set_default(app_entries.GIVEN, f'["{PAGE}"]')
		settings = frappe.get_doc("Website Settings")
		settings.append("top_bar_items", {"label": "Our lessons", "url": PAGE})
		settings.save()

		self.follow(False)

		self.assertNotIn(PAGE, [row.url for row in frappe.get_doc("Website Settings").top_bar_items])

	def test_closed_with_entries_under_it_it_stays_as_their_heading(self):
		self.follow()
		name = next(node.name for node in tree.tree(self.menu) if node.url == PAGE)
		self.entry("Wood", name, "/wood")

		self.follow(False)

		heading = tree.tree(self.menu)[-1]
		self.assertEqual((heading.label, heading.url), ("Our lessons", ""))
		self.assertEqual([node.url for node in heading.children], ["/wood"])

	def test_an_entry_to_the_former_address_is_moved_with_its_words_and_its_place(self):
		self.entry("Lessons", self.menu, "/old-lessons/", 0)

		self.follow(replaces="/old-lessons")

		self.assertEqual(self.shown()[0], ("Lessons", PAGE))
		self.assertEqual(len(self.shown()), 3)

	def test_an_entry_that_opens_a_page_of_the_owner_is_left_alone(self):
		self.entry("Mine", self.menu, None, 3, link_type="page", link_value="a-page")
		with patch(
			"builder.site_menu.link_types.page_addresses", lambda values: {value: PAGE for value in values}
		):
			self.follow()
			self.assertEqual([label for label, url in self.shown() if url == PAGE], ["Mine"])
			self.follow(False)
			self.assertEqual([label for label, url in self.shown() if url == PAGE], ["Mine"])

	def test_a_site_without_a_menu_says_so(self):
		frappe.db.set_single_value(CONFIG, "header_menu", None)
		frappe.clear_document_cache(CONFIG, CONFIG)

		self.assertFalse(self.follow())
