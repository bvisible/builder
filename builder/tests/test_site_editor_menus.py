# //// Neoffice — added file (no upstream equivalent): what the site editor's Menus screen asks and does.
"""The menus of a site, read and changed from the editor: who may, what is kept, what is refused."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase, patch_hooks

from builder.site_editor import menus
from builder.site_menu import migrate, tree

CONFIG = "Website Header Footer Config"
PAGE_ROUTE = "essai-editor-menus-about"
EDITOR = "essais+site-editor@neoemail.ch"
VISITOR = "essais+site-visitor@neoemail.ch"
SITE = "Essai shown site"
# what the essay's app says it shows: {menu: where}
PLACED: dict = {}


def places_of_the_essay() -> dict:
	return PLACED


def account(email: str, roles: tuple, user_type: str) -> str:
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": "Essai", "send_welcome_email": 0}
		).insert(ignore_permissions=True)
	user = frappe.get_doc("User", email)
	user.set("roles", [{"role": role} for role in roles])
	user.user_type = user_type
	user.save(ignore_permissions=True)
	return email


def about_page() -> str:
	name = frappe.db.get_value("Builder Page", {"route": PAGE_ROUTE})
	if name:
		return name
	return (
		frappe.get_doc(
			{
				"doctype": "Builder Page",
				"page_title": "Essai editor about",
				"route": PAGE_ROUTE,
				"published": 1,
				"blocks": "[]",
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


class TestSiteEditorMenus(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.page = about_page()
		config = frappe.get_single(CONFIG)
		config.header_menu = config.footer_menu = None
		config.set("menu_items", [])
		config.append("menu_items", {"label": "Home", "url": "/"})
		config.append("menu_items", {"label": "About", "url": f"/{PAGE_ROUTE}"})
		config.save()
		self.editor = account(EDITOR, ("Website Manager",), "System User")
		self.visitor = account(VISITOR, (), "Website User")
		self.addCleanup(frappe.set_user, "Administrator")
		frappe.set_user(self.editor)

	def test_opening_the_editor_shows_the_menus_the_site_already_has(self):
		found = menus.overview()

		self.assertTrue(found["header_menu"])
		self.assertEqual(
			[menu["shown"] for menu in found["menus"] if menu["name"] == found["header_menu"]], ["header"]
		)
		entries = menus.read(found["header_menu"])["entries"]
		self.assertEqual([entry["title"] for entry in entries], ["Home", "About"])
		# what the entry opens, in words a person reads
		self.assertEqual(entries[1]["link_label"], "Essai editor about")
		self.assertEqual(entries[1]["url"], f"/{PAGE_ROUTE}")

	def test_opening_the_editor_writes_nothing(self):
		frappe.db.set_single_value(CONFIG, {"header_menu": None, "footer_menu": None})
		before = frappe.db.count("Site Menu")

		found = menus.overview()

		self.assertEqual(frappe.db.count("Site Menu"), before)
		self.assertFalse(found["header_menu"] or found["footer_menu"])
		self.assertFalse(frappe.get_single(CONFIG).header_menu)

	def test_an_entry_is_added_changed_and_shown(self):
		menu = menus.overview()["header_menu"]

		made = menus.save_entry(menu, menu, {"title": "Visits", "link_type": "url", "link_url": "/visits"})
		menus.save_entry(
			menu, menu, {"title": "Our visits", "link_type": "url", "link_url": "/visits"}, name=made
		)

		self.assertEqual([node.label for node in tree.tree(menu)], ["Home", "About", "Our visits"])

	def test_an_entry_switched_off_stays_in_the_editor_and_leaves_the_site(self):
		menu = menus.overview()["header_menu"]
		home = menus.read(menu)["entries"][0]

		menus.save_entry(menu, menu, {**home, "enabled": 0}, name=home["name"])

		self.assertEqual([entry["title"] for entry in menus.read(menu)["entries"]], ["Home", "About"])
		self.assertEqual([node.label for node in tree.tree(menu)], ["About"])

	def test_a_fourth_level_is_refused(self):
		menu = menus.overview()["header_menu"]
		parent = menu
		for level in (1, 2, 3):
			parent = menus.save_entry(menu, parent, {"title": f"Level {level}"})

		self.assertRaises(frappe.ValidationError, menus.save_entry, menu, parent, {"title": "Level 4"})

	def test_an_entry_cannot_be_put_in_another_menu(self):
		menu = menus.overview()["header_menu"]
		other = menus.create_menu("Essai other menu")

		self.assertRaises(frappe.ValidationError, menus.save_entry, menu, other, {"title": "Stray"})

	def test_an_address_that_would_run_code_is_refused(self):
		menu = menus.overview()["header_menu"]
		for address in ("javascript:alert(1)", " Java\tScript:alert(1)", "data:text/html,x"):
			values = {"title": "Trap", "link_type": "url", "link_url": address}
			self.assertRaises(frappe.ValidationError, menus.save_entry, menu, menu, values)
		for address in ("/contact", "https://example.org", "mailto:essais@neoemail.ch", "tel:+41000000000"):
			menus.save_entry(menu, menu, {"title": "Fine", "link_type": "url", "link_url": address})

	def test_an_entry_is_moved_among_and_under_others(self):
		menu = menus.overview()["header_menu"]
		home, about = [entry["name"] for entry in menus.read(menu)["entries"]]

		menus.move_entry(menu, about, menu, 0)
		self.assertEqual([entry["name"] for entry in menus.read(menu)["entries"]], [about, home])

		menus.move_entry(menu, home, about, 0)
		entries = menus.read(menu)["entries"]
		self.assertEqual([entry["name"] for entry in entries], [about])
		self.assertEqual([entry["name"] for entry in entries[0]["children"]], [home])

	def test_an_entry_that_holds_others_is_still_renamed_hidden_and_moved(self):
		menu = menus.overview()["header_menu"]
		holder = menus.save_entry(menu, menu, {"title": "Holder"})
		menus.save_entry(menu, holder, {"title": "Held"})
		other = menus.save_entry(menu, menu, {"title": "Other"})

		menus.save_entry(menu, menu, {"title": "Renamed", "enabled": 0}, name=holder)
		menus.move_entry(menu, holder, menu, 0)
		menus.move_entry(menu, holder, other, 0)

		moved = next(e for e in menus.read(menu)["entries"] if e["title"] == "Other")["children"][0]
		self.assertEqual((moved["title"], moved["enabled"]), ("Renamed", 0))
		self.assertEqual([child["title"] for child in moved["children"]], ["Held"])

	def test_the_move_of_a_sites_lists_never_links_the_page_of_another_site(self):
		if not frappe.db.has_column("Builder Page", "neo_website_profile"):
			self.skipTest("one site only")
		frappe.db.set_value("Builder Page", self.page, "neo_website_profile", "Essai another site")
		self.addCleanup(frappe.db.set_value, "Builder Page", self.page, "neo_website_profile", None)
		# the menus the setUp made when it saved the lists are made again, now that the page is another site's
		frappe.db.set_single_value(CONFIG, {"header_menu": None, "footer_menu": None})
		migrate.move_chrome(frappe.get_single(CONFIG))

		found = menus.overview()

		about = menus.read(found["header_menu"])["entries"][1]
		self.assertEqual((about["link_type"], about["link_url"]), ("url", f"/{PAGE_ROUTE}"))

	def test_the_editor_opens_on_the_site_shown_at_this_address(self):
		if not frappe.db.exists("DocType", menus.VARIANT):
			self.skipTest("one site only")
		frappe.set_user("Administrator")
		if not frappe.db.exists(menus.VARIANT, SITE):
			frappe.get_doc(
				{
					"doctype": menus.VARIANT,
					"website_profile": SITE,
					"header_layout": "Logo | Menu Right | Icons",
				}
			).insert(ignore_permissions=True, ignore_links=True)
		self.addCleanup(frappe.delete_doc, menus.VARIANT, SITE, force=True, ignore_permissions=True)
		self.addCleanup(
			setattr, frappe.local, "website_profile", getattr(frappe.local, "website_profile", None)
		)
		frappe.local.website_profile = SITE
		frappe.set_user(self.editor)

		self.assertEqual(menus.overview()["site"], SITE)
		self.assertEqual(menus.overview(profile="")["site"], "")

	def test_a_menu_another_part_of_the_site_shows_is_listed_named_and_kept(self):
		# whatever site it was made for: the shop's pages are every site's
		elsewhere = self.loose_menu("Essai shop bottom", website_profile="Essai another site")
		PLACED[elsewhere] = "Bottom of the shop"
		self.addCleanup(PLACED.clear)

		with patch_hooks({"site_menu_places": [f"{__name__}.places_of_the_essay"]}):
			found = {menu["name"]: menu for menu in menus.overview(profile="")["menus"]}

			self.assertEqual(found[elsewhere]["place"], "Bottom of the shop")
			self.assertEqual(found[menus.overview(profile="")["header_menu"]]["place"], "")
			self.assertRaises(frappe.ValidationError, menus.delete_menu, elsewhere)

	def test_the_menus_of_no_site_are_edited_with_the_default_one_where_it_keeps_its_own(self):
		if not frappe.db.exists("DocType", menus.VARIANT):
			self.skipTest("one site only")
		self.own_header(SITE)
		loose = self.loose_menu("Essai loose")

		with patch.object(menus, "default_site", return_value=SITE):
			listed = [menu["name"] for menu in menus.overview(profile=SITE)["menus"]]

		self.assertIn(loose, listed)

	def loose_menu(self, title: str, **fields) -> str:
		menu = frappe.get_doc({"doctype": "Site Menu", "title": title, **fields})
		return menu.insert(ignore_permissions=True, ignore_links=True).name

	def own_header(self, site: str) -> None:
		"""``site`` keeps a header and a footer of its own, until the test ends."""
		frappe.set_user("Administrator")
		if not frappe.db.exists(menus.VARIANT, site):
			frappe.get_doc(
				{
					"doctype": menus.VARIANT,
					"website_profile": site,
					"header_layout": "Logo | Menu Right | Icons",
				}
			).insert(ignore_permissions=True, ignore_links=True)
		self.addCleanup(frappe.delete_doc, menus.VARIANT, site, force=True, ignore_permissions=True)
		frappe.set_user(self.editor)

	def test_removing_an_entry_takes_what_stands_under_it(self):
		menu = menus.overview()["header_menu"]
		heading = menus.save_entry(menu, menu, {"title": "Heading"})
		below = menus.save_entry(menu, heading, {"title": "Below", "link_type": "url", "link_url": "/below"})

		menus.delete_entry(menu, heading)

		self.assertFalse(frappe.db.exists("Site Menu", heading))
		self.assertFalse(frappe.db.exists("Site Menu", below))

	def test_a_menu_the_site_shows_is_not_removed(self):
		found = menus.overview()

		self.assertRaises(frappe.ValidationError, menus.delete_menu, found["header_menu"])

	def test_the_pages_of_the_site_are_offered_by_their_title(self):
		menus.overview()

		offered = {group["kind"]: group["items"] for group in menus.link_choices("editor about")}

		self.assertIn({"value": self.page, "label": "Essai editor about"}, offered["page"])

	def test_an_address_typed_in_the_search_finds_the_page_that_answers_it(self):
		site = frappe.utils.get_url()
		for typed in (
			f"/{PAGE_ROUTE}",
			f"/{PAGE_ROUTE}/",
			f"{site}/{PAGE_ROUTE}",
			f"{site}/{PAGE_ROUTE}?utm=1#top",
		):
			offered = {group["kind"]: group["items"] for group in menus.link_choices(typed)}

			self.assertIn({"value": self.page, "label": "Essai editor about"}, offered["page"], typed)

	def test_an_address_of_another_site_is_searched_as_it_was_typed(self):
		offered = {
			group["kind"]: group["items"]
			for group in menus.link_choices(f"https://elsewhere.example/{PAGE_ROUTE}")
		}

		self.assertEqual(offered["page"], [])

	def test_an_account_of_the_portal_and_a_visitor_are_refused(self):
		menu = menus.overview()["header_menu"]
		for who in (self.visitor, "Guest"):
			frappe.set_user(who)
			for call, arguments in (
				(menus.overview, ()),
				(menus.read, (menu,)),
				(menus.save_entry, (menu, menu, {"title": "Intruder"})),
				(menus.delete_menu, (menu,)),
				(menus.link_choices, ("about",)),
			):
				self.assertRaises(frappe.PermissionError, call, *arguments)
