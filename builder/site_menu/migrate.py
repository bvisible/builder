# //// Neoffice — added file (no upstream equivalent): the flat menu and footer lists of a site, moved into menus.
"""Move a configuration's ``menu_items`` and ``footer_links`` into Site Menu trees.

Replayable: a configuration that already names a menu keeps it. Nothing is deleted: the flat lists stay as they were.
"""

import frappe

from builder.site_menu import link_types, tree

CONFIGS = ("Website Header Footer Config", "Website Header Footer Variant")
# the menu a configuration names, the flat list it mirrors, the field of the list that names a heading
LISTS = (("header_menu", "menu_items", None), ("footer_menu", "footer_links", "column_name"))


def move_all() -> None:
	for doctype in CONFIGS:
		if not frappe.db.exists("DocType", doctype):
			continue
		names = [doctype] if frappe.get_meta(doctype).issingle else frappe.get_all(doctype, pluck="name")
		for name in names:
			move_chrome(frappe.get_doc(doctype, name))


def move_chrome(config) -> None:
	"""Give this configuration its menus, taken from what it shows today."""
	profile = None if config.meta.issingle else config.name
	moved = {}
	if not config.get("header_menu") and config.get("menu_items"):
		rows = [(None, row) for row in config.menu_items]
		moved["header_menu"] = new_menu("Menu principal", profile, config, "menu_items", rows)
	if not config.get("footer_menu") and config.get("footer_links"):
		rows = [(row.column_name, row) for row in config.footer_links]
		moved["footer_menu"] = new_menu("Pied de page", profile, config, "footer_links", rows)
	if not moved:
		return

	for fieldname, menu in moved.items():
		config.db_set(fieldname, menu, update_modified=False)
	frappe.logger("site_menu").info(f"{config.doctype} {config.name}: {moved}")
	frappe.get_single("Website Header Footer Config").clear_website_cache()


def new_menu(title: str, profile: str | None, config, listed: str, rows: list) -> str:
	"""A menu holding ``rows`` (column name, flat row) in their order; a column becomes a first-level heading."""
	menu = frappe.get_doc({"doctype": "Site Menu", "title": title, "website_profile": profile})
	# a site's header and footer can outlive its profile: their menus still move, and stay that site's
	menu.insert(ignore_permissions=True, ignore_links=True)
	fill(menu.name, config, listed, rows)
	return menu.name


def follow_flat_lists(config, before) -> None:
	"""Make each menu what the flat list beside it now says, when a save changed that list.

	The site generator, the chat and the theme window still write ``menu_items`` and ``footer_links``. A save that
	leaves a list alone leaves its menu alone, whatever the editor has since made of it. A site that has a list and
	no menu is given one.
	"""
	for fieldname, listed, column in LISTS:
		menu = config.get(fieldname)
		if not menu or written(config, listed) == written(before, listed):
			continue
		if not frappe.db.exists("Site Menu", menu):
			continue
		rows = [(row.get(column) if column else None, row) for row in config.get(listed) or []]
		fill(menu, config, listed, rows)
	# a site that has lists and no menu yet (a new one, or one the generator just wrote) gets its menus now, so that
	# opening the editor never has to write them
	move_chrome(config)


def written(config, listed: str) -> list:
	fields = ("column_name", "label", "url", "is_external", "open_in_new_tab")
	return [tuple(row.get(field) or "" for field in fields) for row in config.get(listed) or []]


def fill(menu: str, config, listed: str, rows: list) -> None:
	"""Give ``menu`` the entries of the flat ``rows``. An entry that says and opens the same thing under the same
	heading keeps its record, and with it its translations; the others are made or removed."""
	before = tree.entries(menu)
	spare: dict = {}
	for row in before:
		spare.setdefault(signature(row.parent_site_menu, row), []).append(row.name)

	def place(parent: str, order: int, fields: dict) -> tuple[str, bool]:
		same = spare.get(signature(parent, fields))
		if not same:
			return entry(parent, order, fields), True
		name = same.pop(0)
		values = {"display_order": order, "open_in_new_tab": fields.get("open_in_new_tab", 0), "enabled": 1}
		frappe.db.set_value("Site Menu", name, values, update_modified=False)
		return name, False

	headings: dict = {}
	pages = page_by_address(None if config.meta.issingle else config.name)
	frappe.flags.site_menu_filling = True
	try:
		for order, (column, row) in enumerate(rows, 1):
			parent = menu
			if column:
				if column not in headings:
					headings[column], new = place(menu, order, {"title": column})
					if new:
						carry_translations(config, row.name, f"{listed}.column_name", headings[column])
				parent = headings[column]
			fields = {
				"title": row.label,
				"open_in_new_tab": 1 if (row.open_in_new_tab or row.is_external) else 0,
			}
			if page := pages.get(row.url):
				fields |= {"link_type": "page", "link_value": page}
			elif row.url and link_types.safe_address(row.url):
				fields |= {"link_type": "url", "link_url": row.url}
			name, new = place(parent, order, fields)
			if new:
				carry_translations(config, row.name, f"{listed}.label", name)

		# deepest first: a tree refuses to lose an entry that still has entries of its own
		unused = {name for names in spare.values() for name in names}
		for row in sorted(before, key=lambda row: row.lft, reverse=True):
			if row.name in unused:
				frappe.delete_doc("Site Menu", row.name, ignore_permissions=True)
	finally:
		frappe.flags.site_menu_filling = False


def signature(parent: str, entry_fields) -> tuple:
	return (
		parent,
		*(entry_fields.get(field) or "" for field in ("title", "link_type", "link_value", "link_url")),
	)


def carry_translations(config, row_name: str, unit: str, entry_name: str) -> None:
	"""The translations of a flat row's text (the theme's Content Translation) become those of its entry's label."""
	if not frappe.db.exists("DocType", "Content Translation"):
		return
	found = frappe.get_all(
		"Content Translation",
		filters={
			"ref_doctype": config.doctype,
			"ref_name": config.name,
			"row_name": row_name,
			"fieldname": unit,
		},
		pluck="name",
	)
	for name in found:
		translation = frappe.copy_doc(frappe.get_doc("Content Translation", name))
		translation.update(
			{"ref_doctype": "Site Menu", "ref_name": entry_name, "row_name": "", "fieldname": "title"}
		)
		translation.insert(ignore_permissions=True)


def entry(parent: str, order: int, fields: dict) -> str:
	doc = {"doctype": "Site Menu", "parent_site_menu": parent, "display_order": order, **fields}
	return frappe.get_doc(doc).insert(ignore_permissions=True).name


def page_by_address(site: str | None = None) -> dict:
	"""``{"/route": page}`` for the published pages this site shows (its own, then those every site shows): a flat link
	to one of them follows it from now on. Another site may have a page at the same address."""
	fields = ["name", "route"]
	if frappe.db.has_column("Builder Page", "neo_website_profile"):
		fields.append("neo_website_profile")
	pages = frappe.get_all("Builder Page", filters={"published": 1}, fields=fields)
	shown = [page for page in pages if (page.get("neo_website_profile") or None) in (None, site)]
	shown.sort(key=lambda page: bool(page.get("neo_website_profile")))
	return {"/" + (page.route or "").lstrip("/"): page.name for page in shown}
