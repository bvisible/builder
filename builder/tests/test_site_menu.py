# //// Neoffice — added file (no upstream equivalent): the menus of the site as a tree (Site Menu), the one data the
# //// header, the footer and the site editor read.
"""A menu is a tree, its links follow what they point at, and moving the old flat lists into it changes nothing."""

import json
from pathlib import Path
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from builder.hf_utils.header_footer import get_header_footer_config, render_footer, render_header
from builder.site_editor import menus as editor
from builder.site_menu import chrome, link_types, migrate, tree

CONFIG = "Website Header Footer Config"
PAGE_ROUTE = "essai-site-menu-about"


def shown(nodes: list) -> list:
	"""What a visitor reads of a menu: its words and addresses, level by level, whatever the records are named."""
	return [(node.label, node.url, shown(node.children)) for node in nodes]


def menu(title: str, entries: tuple = (), parent: str | None = None) -> str:
	"""A menu, or an entry under ``parent``; ``entries`` are ``(fields, children)`` pairs."""
	doc = frappe.get_doc({"doctype": "Site Menu", "title": title, "parent_site_menu": parent}).insert()
	for order, (fields, children) in enumerate(entries, 1):
		entry = frappe.get_doc(
			{"doctype": "Site Menu", "parent_site_menu": doc.name, "display_order": order, **fields}
		).insert()
		for below_order, (below, deeper) in enumerate(children, 1):
			child = frappe.get_doc(
				{
					"doctype": "Site Menu",
					"parent_site_menu": entry.name,
					"display_order": below_order,
					**below,
				}
			).insert()
			for fields_below, _none in deeper:
				frappe.get_doc(
					{"doctype": "Site Menu", "parent_site_menu": child.name, **fields_below}
				).insert()
	return doc.name


def link(title: str, url: str, **more) -> dict:
	return {"title": title, "link_type": "url", "link_url": url, **more}


def page(published: int = 1) -> str:
	for name in frappe.get_all("Builder Page", filters={"route": PAGE_ROUTE}, pluck="name"):
		frappe.delete_doc("Builder Page", name, force=True)
	return (
		frappe.get_doc(
			{
				"doctype": "Builder Page",
				"page_title": "Site menu test",
				"route": PAGE_ROUTE,
				"published": published,
				"blocks": json.dumps(
					[{"blockId": "root", "element": "div", "children": [], "originalElement": "body"}]
				),
			}
		)
		.insert()
		.name
	)


def labels(nodes) -> list:
	return [(node.label, labels(node.children)) if node.children else node.label for node in nodes]


class TestSiteMenu(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")

	def test_a_tree_comes_out_in_its_order_without_the_entries_switched_off(self):
		name = menu(
			"Essai order",
			(
				(link("Shop", "/shop"), ((link("Wine", "/wine"), ((link("Red", "/red"), ()),)),)),
				(link("Hidden", "/hidden", enabled=0), ((link("Under hidden", "/under"), ()),)),
				(link("Contact", "/contact"), ()),
			),
		)

		self.assertEqual(labels(tree.tree(name)), [("Shop", [("Wine", ["Red"])]), "Contact"])

	def test_a_fourth_level_is_refused(self):
		name = menu(
			"Essai depth", ((link("One", "/1"), ((link("Two", "/2"), ((link("Three", "/3"), ()),)),)),)
		)
		third = frappe.db.get_value(
			"Site Menu", {"title": "Three", "lft": (">", frappe.db.get_value("Site Menu", name, "lft"))}
		)

		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc({"doctype": "Site Menu", "title": "Four", "parent_site_menu": third}).insert()

	def test_a_page_link_follows_the_page_and_goes_once_it_is_not_published(self):
		target = page()
		name = menu("Essai page", (({"title": "About", "link_type": "page", "link_value": target}, ()),))
		self.assertEqual([node.url for node in tree.tree(name)], [f"/{PAGE_ROUTE}"])

		frappe.db.set_value("Builder Page", target, "published", 0)

		self.assertEqual(tree.tree(name), [])

	def test_a_heading_keeps_its_entries(self):
		name = menu("Essai heading", (({"title": "More"}, ((link("Legal", "/legal"), ()),)),))

		self.assertEqual(labels(tree.tree(name)), [("More", ["Legal"])])

	def test_an_app_replaces_a_link_type_and_adds_its_own(self):
		def shop_types():
			return {
				"page": {
					"label": "Shop page",
					"resolve": lambda values: {value: "/shop-page" for value in values},
				},
				"collection": {
					"label": "Collection",
					"resolve": lambda values: {value: f"/c/{value}" for value in values},
				},
			}

		original = frappe.get_hooks
		original_get_attr = frappe.get_attr
		with (
			patch.object(
				link_types.frappe,
				"get_hooks",
				lambda hook=None, *a, **kw: (
					[*original(hook, *a, **kw), "shop.types"]
					if hook == link_types.HOOK
					else original(hook, *a, **kw)
				),
			),
			patch.object(
				link_types.frappe,
				"get_attr",
				lambda path: shop_types if path == "shop.types" else original_get_attr(path),
			),
		):
			name = menu(
				"Essai hook",
				(
					({"title": "About", "link_type": "page", "link_value": "whatever"}, ()),
					({"title": "Summer", "link_type": "collection", "link_value": "summer"}, ()),
				),
			)

			self.assertEqual([node.url for node in tree.tree(name)], ["/shop-page", "/c/summer"])


class TestSiteMenuInTheChrome(FrappeTestCase):
	"""The flat lists of the main site, moved into menus: the header and the footer are what they were."""

	def setUp(self):
		frappe.set_user("Administrator")
		page()
		config = frappe.get_single(CONFIG)
		config.header_menu = config.footer_menu = None
		config.footer_menu_source = "Custom links"
		config.set("menu_items", [])
		for label, url, blank in (
			("Home", "/", 0),
			("About", f"/{PAGE_ROUTE}", 0),
			("Elsewhere", "https://example.org", 1),
		):
			config.append("menu_items", {"label": label, "url": url, "open_in_new_tab": blank})
		config.set("footer_links", [])
		for column, label, url in (
			("Company", "About", f"/{PAGE_ROUTE}"),
			(None, "Contact", "/contact"),
			("Help", "FAQ", "/faq"),
			("Company", "Jobs", "/jobs"),
		):
			config.append("footer_links", {"column_name": column, "label": label, "url": url})
		config.save()
		# //// Neoffice — a save now gives a site its menus; these tests move the lists themselves, from a site that has none
		frappe.db.set_single_value(CONFIG, {"header_menu": None, "footer_menu": None})

	def chrome(self) -> tuple:
		return render_header(get_header_footer_config()), render_footer(get_header_footer_config())

	def test_moving_the_flat_lists_changes_neither_header_nor_footer(self):
		before = self.chrome()

		migrate.move_chrome(frappe.get_single(CONFIG))

		moved = frappe.get_single(CONFIG)
		self.assertTrue(moved.header_menu and moved.footer_menu)
		self.assertEqual(self.chrome(), before)

	def test_a_save_gives_a_site_that_has_lists_and_no_menu_its_menus(self):
		self.assertFalse(frappe.get_single(CONFIG).header_menu)

		frappe.get_single(CONFIG).save()

		moved = frappe.get_single(CONFIG)
		self.assertTrue(moved.header_menu and moved.footer_menu)
		self.assertEqual(
			[node.label for node in tree.tree(moved.header_menu)], ["Home", "About", "Elsewhere"]
		)

	def test_a_site_made_with_flat_lists_and_no_menu_gets_its_menus_when_it_is_made(self):
		config = frappe.get_single(CONFIG)
		self.assertFalse(config.header_menu)

		# a document just inserted has no state before its save
		with patch.object(type(config), "get_doc_before_save", return_value=None):
			config.follow_flat_lists()

		moved = frappe.get_single(CONFIG)
		self.assertTrue(moved.header_menu and moved.footer_menu)

	def test_the_update_patch_gives_every_site_its_menus(self):
		from builder.builder.patches import move_flat_menus_into_site_menus

		before = self.chrome()
		move_flat_menus_into_site_menus.execute()

		moved = frappe.get_single(CONFIG)
		self.assertTrue(moved.header_menu and moved.footer_menu)
		self.assertEqual(self.chrome(), before)

	def test_the_patch_is_listed_with_its_module(self):
		listed = Path(frappe.get_app_path("builder", "patches.txt")).read_text()

		self.assertIn("builder.builder.patches.move_flat_menus_into_site_menus", listed)

	def test_a_link_to_a_page_of_the_site_is_moved_as_a_page(self):
		migrate.move_chrome(frappe.get_single(CONFIG))

		kinds = [node.link_type for node in tree.tree(frappe.get_single(CONFIG).header_menu)]
		self.assertEqual(kinds, ["url", "page", "url"])

	def test_a_new_site_starts_with_its_own_copy_of_the_menus(self):
		"""Editing the menu of one site never changes another's: a new site gets copies, not the main site's records."""
		profile = (
			frappe.db.get_value("Website Profile", {})
			if frappe.db.exists("DocType", "Website Profile")
			else None
		)
		if not profile:
			self.skipTest("no website profile on this instance")
		migrate.move_chrome(frappe.get_single(CONFIG))
		main = frappe.get_single(CONFIG)
		own = frappe.new_doc("Website Header Footer Variant")
		own.website_profile = profile

		chrome.own_menus(own, main)

		for fieldname in ("header_menu", "footer_menu"):
			self.assertTrue(own.get(fieldname))
			self.assertNotEqual(own.get(fieldname), main.get(fieldname))
			self.assertEqual(shown(tree.tree(own.get(fieldname))), shown(tree.tree(main.get(fieldname))))
		self.assertEqual([row.label for row in own.menu_items], ["Home", "About", "Elsewhere"])

	def test_what_is_written_in_the_flat_list_is_the_menu_of_the_site(self):
		"""The site generator, the chat and the theme window still write the flat lists."""
		migrate.move_chrome(frappe.get_single(CONFIG))
		config = frappe.get_single(CONFIG)
		kept = tree.tree(config.header_menu)[0].name
		config.set("menu_items", [])
		for label, url in (("Home", "/"), ("Visits", "/visits")):
			config.append("menu_items", {"label": label, "url": url})

		config.save()

		nodes = tree.tree(frappe.get_single(CONFIG).header_menu)
		self.assertEqual([(node.label, node.url) for node in nodes], [("Home", "/"), ("Visits", "/visits")])
		# an entry that did not change keeps its record, and with it its translations
		self.assertEqual(nodes[0].name, kept)

	def test_saving_something_else_leaves_the_menu_as_the_editor_made_it(self):
		migrate.move_chrome(frappe.get_single(CONFIG))
		config = frappe.get_single(CONFIG)
		added = frappe.get_doc(
			{
				"doctype": "Site Menu",
				"title": "Added in the editor",
				"parent_site_menu": config.header_menu,
				"display_order": 9,
				"link_type": "url",
				"link_url": "/editor",
			}
		).insert()

		config.header_bg_color = "#ffffff"
		config.save()

		self.assertIn(added.name, [node.name for node in tree.tree(config.header_menu)])

	def test_the_top_bar_of_website_settings_no_longer_writes_the_menu(self):
		"""Once a site has a menu the copy goes one way: from the menu to Frappe's top bar."""
		migrate.move_chrome(frappe.get_single(CONFIG))
		settings = frappe.get_single("Website Settings")
		settings.set("top_bar_items", [])
		settings.append("top_bar_items", {"label": "Typed in Website Settings", "url": "/typed"})

		settings.save()

		rows = [row.label for row in frappe.get_single(CONFIG).menu_items]
		self.assertEqual(rows, ["Home", "About", "Elsewhere"])

	def test_moving_twice_makes_one_menu_each(self):
		migrate.move_chrome(frappe.get_single(CONFIG))
		first = frappe.get_single(CONFIG)
		count = frappe.db.count("Site Menu")

		migrate.move_chrome(first)

		again = frappe.get_single(CONFIG)
		self.assertEqual((again.header_menu, again.footer_menu), (first.header_menu, first.footer_menu))
		self.assertEqual(frappe.db.count("Site Menu"), count)

	def test_the_translations_of_the_labels_follow_them(self):
		if not frappe.db.exists("DocType", "Content Translation"):
			self.skipTest("the theme, which keeps the translations, is not installed")
		row = frappe.get_single(CONFIG).menu_items[1]
		frappe.get_doc(
			{
				"doctype": "Content Translation",
				"ref_doctype": CONFIG,
				"ref_name": CONFIG,
				"row_name": row.name,
				"fieldname": "menu_items.label",
				"language": "de",
				"text": "Über uns",
				"status": "Edited",
				"origin": "Human",
			}
		).insert(ignore_permissions=True)

		migrate.move_chrome(frappe.get_single(CONFIG))

		about = tree.entries(frappe.get_single(CONFIG).header_menu)[1]
		self.assertEqual(
			frappe.db.get_value(
				"Content Translation",
				{"ref_doctype": "Site Menu", "ref_name": about.name, "fieldname": "title", "language": "de"},
				"text",
			),
			"Über uns",
		)

	def test_a_site_whose_profile_is_gone_still_moves_its_menus(self):
		"""A site's header and footer can outlive its profile: opening its menus must not fail."""
		if not frappe.db.exists("DocType", "Website Header Footer Variant"):
			self.skipTest("no site variants on this instance")
		own = frappe.new_doc("Website Header Footer Variant")
		own.name = own.website_profile = "Essai gone site"
		own.append("menu_items", {"label": "Home", "url": "/"})

		migrate.move_chrome(own)

		self.assertEqual(frappe.db.get_value("Site Menu", own.header_menu, "website_profile"), own.name)
		self.assertEqual(labels(tree.tree(own.header_menu)), ["Home"])

	def test_a_change_in_the_menu_is_what_the_header_shows(self):
		migrate.move_chrome(frappe.get_single(CONFIG))
		header = frappe.get_single(CONFIG).header_menu
		menu_title = "Added later"
		frappe.get_doc(
			{
				"doctype": "Site Menu",
				"parent_site_menu": header,
				"display_order": 9,
				**link(menu_title, "/later"),
			}
		).insert()

		self.assertIn(menu_title, render_header(get_header_footer_config()))
		self.assertIn(menu_title, [row.label for row in frappe.get_single("Website Settings").top_bar_items])


# //// Neoffice — a kind whose records can be switched off and can hold others, as a shop's categories do.
def held(value: str, label: str, *children) -> dict:
	return {"value": value, "label": label, "url": f"/shelf/{value}", "children": list(children)}


SHELVES = {"chairs": [held("stools", "Stools", held("bar-stools", "Bar stools")), held("benches", "Benches")]}


def shelf_kinds(off: tuple = ()) -> dict:
	return link_types.builder_kinds() | {
		"shelf": {
			"label": "Shelf",
			"resolve": lambda values: {value: f"/shelf/{value}" for value in values if value not in off},
			"hidden": lambda values: {value: True for value in values if value in off},
			"branch": lambda values: {value: SHELVES[value] for value in values if value in SHELVES},
			"branch_label": "Show what it holds",
		}
	}


def shelf(title: str, value: str, **more) -> dict:
	return {"title": title, "link_type": "shelf", "link_value": value, **more}


class TestSiteMenuKindsThatHold(FrappeTestCase):
	def test_an_entry_whose_record_is_switched_off_leaves_with_what_is_under_it(self):
		name = menu(
			"Shelves",
			((shelf("Off", "old"), ((link("Kept elsewhere", "/kept"), ()),)), (shelf("On", "tables"), ())),
		)

		with patch.object(link_types, "kinds", lambda: shelf_kinds(off=("old",))):
			self.assertEqual(shown(tree.tree(name)), [("On", "/shelf/tables", [])])

	def test_an_entry_can_show_what_its_record_holds_before_its_own_entries(self):
		name = menu("Shelves", ((shelf("Chairs", "chairs", with_branch=1), ((link("Sale", "/sale"), ()),)),))

		with patch.object(link_types, "kinds", shelf_kinds):
			chairs = tree.tree(name)[0]

		self.assertEqual(
			shown(chairs.children),
			[
				("Stools", "/shelf/stools", [("Bar stools", "/shelf/bar-stools", [])]),
				("Benches", "/shelf/benches", []),
				("Sale", "/sale", []),
			],
		)

	def test_what_a_record_holds_stops_at_the_levels_of_a_menu(self):
		# the entry stands at the second level: one more level is all a menu has
		name = menu("Shelves", (({"title": "Rooms"}, ((shelf("Chairs", "chairs", with_branch=1), ()),)),))

		with patch.object(link_types, "kinds", shelf_kinds):
			chairs = tree.tree(name)[0].children[0]

		self.assertEqual(
			shown(chairs.children), [("Stools", "/shelf/stools", []), ("Benches", "/shelf/benches", [])]
		)

	def test_the_editor_keeps_it_only_for_a_kind_that_holds_others(self):
		name = menu("Shelves")

		with patch.object(link_types, "kinds", shelf_kinds):
			chairs = editor.save_entry(name, name, shelf("Chairs", "chairs", with_branch=1))
			elsewhere = editor.save_entry(name, name, link("Elsewhere", "/x", with_branch=1))
			entries = {entry["name"]: entry for entry in editor.read(name)["entries"]}
			offered = {group["kind"]: group.get("branch_label") for group in editor.link_choices()}

		self.assertEqual((entries[chairs]["with_branch"], entries[elsewhere]["with_branch"]), (1, 0))
		self.assertEqual(offered["shelf"], "Show what it holds")
		self.assertFalse(offered["url"])

	def test_the_editor_says_which_entry_is_switched_off(self):
		name = menu("Shelves", ((shelf("Off", "old"), ()), (shelf("On", "tables"), ())))

		with patch.object(link_types, "kinds", lambda: shelf_kinds(off=("old",))):
			entries = editor.read(name)["entries"]

		self.assertEqual(
			[(entry["title"], entry["hidden"]) for entry in entries], [("Off", True), ("On", False)]
		)


# //// Neoffice — an entry holds the name of what it opens as text: a rename does not rewrite it by itself
class TestSiteMenuFollowsRenames(FrappeTestCase):
	def entry(self, link_type: str, value: str) -> str:
		top = menu(f"Renames {frappe.generate_hash(length=6)}")
		fields = {"title": "Entry", "link_type": link_type, "link_value": value}
		return frappe.get_doc({"doctype": "Site Menu", "parent_site_menu": top, **fields}).insert().name

	def test_a_renamed_page_keeps_its_entry(self):
		target = page()
		entry = self.entry("page", target)

		frappe.rename_doc("Builder Page", target, f"{target}-renamed", force=True)

		self.assertEqual(frappe.db.get_value("Site Menu", entry, "link_value"), f"{target}-renamed")

	def test_a_kind_holding_several_records_follows_the_one_renamed(self):
		target = page()
		kind = {"label": "Pages", "resolve": link_types.same, "doctype": "Builder Page", "separator": "|"}
		with patch.object(link_types, "kinds", return_value={"pages": kind}):
			entry = self.entry("pages", f"another|{target}")

			frappe.rename_doc("Builder Page", target, f"{target}-renamed", force=True)

		self.assertEqual(frappe.db.get_value("Site Menu", entry, "link_value"), f"another|{target}-renamed")
