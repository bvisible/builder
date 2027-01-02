# //// Neoffice — added file (no upstream equivalent): the entry an app puts in the site's menu by itself.
"""An app that opens a page of its own (its courses, its bookings) has the entry that leads there put in the site's menu, and
taken back when the page closes.

Apps wrote that entry in the top bar of Website Settings. Since a site has its menu (Site Menu), the top bar is only a copy
of it: the entry went to the copy, and no visitor saw it.
"""

import json

import frappe

from builder.site_menu import changed, link_types, tree

# the addresses that are open and whose entry the menu was given: it is the owner's from then on
GIVEN = "site_menu_given_by_apps"


def follow(address: str, label: str, shown: bool, replaces: str | None = None) -> bool:
	"""Make the menu lead to ``address`` when it opens, and no longer once it closes. False: this site has no such menu.

	``label`` is written as it is: it comes in the language of the site. ``replaces`` is a former address of the page: an
	entry that leads there is moved, with its words and its place.

	The menu changes when the page opens or closes, never in between: an entry the owner renamed, moved, switched off or
	removed stays as they left it, however often the app asks again. A page that was open before anybody asked, which an
	update or the daily run finds out, is taken as it is: an update adds nothing to the menu of a site.
	"""
	menu = main_menu()
	if not menu:
		return False

	rows = tree.entries(menu)
	ours, former, given = typed(rows, address), typed(rows, replaces), given_entries()
	if not shown:
		if route(address) in given:
			for row in ours + former:
				leave(row, rows)
			keep_given(given - {route(address)})
			changed(menu)  # its copy may have held the entry alone
		return True

	for row in former:
		if ours:
			leave(row, rows)
		else:
			frappe.get_doc("Site Menu", row.name).update({"link_url": address}).save(ignore_permissions=True)
			ours = [row]
	if route(address) not in given:
		led_to = {route(url) for url in link_types.addresses(rows).values()}
		if not ours and route(address) not in led_to and not by_itself():
			add(menu, rows, label, address)
		keep_given(given | {route(address)})
	return True


def main_menu() -> str | None:
	"""The header menu the visitors of the main address see."""
	from builder.site_editor.menus import default_site, site_config

	menu = site_config(default_site()).get("header_menu")
	return menu if menu and frappe.db.exists("Site Menu", menu) else None


def by_itself() -> bool:
	"""An update or the scheduler is asking: nobody has just opened the page."""
	job = getattr(frappe.local, "job", None) or {}
	return bool(frappe.flags.in_migrate) or str(job.get("method")).endswith("run_scheduled_job")


def route(address: str | None) -> str:
	return "/" + (address or "").strip().strip("/")


def typed(rows: list, address: str | None) -> list:
	"""The entries that hold this address itself; one that opens a page of the owner's is never ours."""
	if not address:
		return []
	return [row for row in rows if row.link_type == link_types.URL and route(row.link_url) == route(address)]


def add(menu: str, rows: list, label: str, address: str) -> None:
	last = max((row.display_order or 0 for row in rows if row.parent_site_menu == menu), default=0)
	frappe.get_doc(
		{
			"doctype": "Site Menu",
			"title": label,
			"parent_site_menu": menu,
			"display_order": last + 1,
			"link_type": link_types.URL,
			"link_url": address,
		}
	).insert(ignore_permissions=True)


def leave(row, rows: list) -> None:
	"""The entry goes; with entries of its own it stays as their heading, and opens nothing."""
	if any(other.parent_site_menu == row.name for other in rows):
		entry = frappe.get_doc("Site Menu", row.name)
		entry.update({"link_type": None, "link_url": None}).save(ignore_permissions=True)
	else:
		frappe.delete_doc("Site Menu", row.name, ignore_permissions=True)


def given_entries() -> set:
	return set(json.loads(frappe.db.get_default(GIVEN) or "[]"))


def keep_given(addresses: set) -> None:
	frappe.db.set_default(GIVEN, json.dumps(sorted(addresses)))
