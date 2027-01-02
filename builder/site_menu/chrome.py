# //// Neoffice — added file (no upstream equivalent): the header and the footer read their menus (Site Menu).
"""The chrome's flat lists, computed from the menus the configuration names.

Every template that draws the chrome (Builder's pages, the shop's navbar and footer) reads ``menu_items`` and
``footer_links``; they keep reading them, and these are filled from the tree.
"""

import frappe
from frappe import _

from builder.shop_routes import leads_to_no_shop
from builder.site_menu.tree import tree

LISTS = ("menu_items", "footer_links")
MENUS = ("header_menu", "footer_menu")
ENTRY_FIELDS = (
	"title",
	"enabled",
	"display_order",
	"link_type",
	"link_value",
	"link_url",
	"open_in_new_tab",
	"with_branch",
	"icon",
)
ROW_IDENTITY = {
	"name",
	"owner",
	"creation",
	"modified",
	"modified_by",
	"parent",
	"parenttype",
	"parentfield",
	"idx",
	"docstatus",
	"doctype",
}


def own_menus(variant, main) -> None:
	"""Give a new site's configuration its own menus, copied from the main site's, so that editing the menu of one
	site never changes another's: the rows of the flat lists it does not have yet, and a copy of each menu tree."""
	for table in LISTS:
		if variant.get(table):
			continue
		for row in main.get(table) or []:
			values = row.as_dict()
			variant.append(
				table,
				{
					key: value
					for key, value in values.items()
					if key not in ROW_IDENTITY and value is not None
				},
			)
	for fieldname in MENUS:
		menu = main.get(fieldname)
		if menu and frappe.db.exists("Site Menu", menu):
			variant.set(fieldname, copy_menu(menu, variant.website_profile))


def copy_menu(menu: str, website_profile: str, parent: str | None = None) -> str:
	"""A menu and everything under it, as new records; the menu at the top names its site."""
	values = frappe.db.get_value("Site Menu", menu, ENTRY_FIELDS, as_dict=True)
	copy = frappe.get_doc(
		{
			"doctype": "Site Menu",
			**{key: value for key, value in values.items() if value is not None},
			"parent_site_menu": parent,
			"website_profile": None if parent else website_profile,
		}
	).insert(ignore_permissions=True)
	for child in frappe.get_all(
		"Site Menu", filters={"parent_site_menu": menu}, pluck="name", order_by="display_order asc, lft asc"
	):
		copy_menu(child, website_profile, copy.name)
	return copy.name


def footer_rows(nodes: list) -> list:
	"""The first level names the columns, the second holds their links; a first-level link stands without a name."""
	rows = []
	for column in nodes:
		if column.children:
			# a link that was given links under it heads their column and stays in it
			own = [frappe._dict(column, column_name=column.label)] if column.url else []
			rows += own + [frappe._dict(link, column_name=column.label) for link in column.children]
		elif column.url:
			rows.append(frappe._dict(column, column_name=None))
	return rows


def with_menus(config):
	"""The configuration in hand with its lists taken from its menus; a list without a menu stays as written, but for an entry
	that leads to a shop no longer there.

	The document is the request's own copy, never saved afterwards. A menu that cannot be read costs the menu, never
	the header: the flat list stays.
	"""
	if config is None:
		return config
	try:
		if header := config.get("header_menu"):
			config.menu_items = tree(header)
		elif config.get("menu_items"):
			config.menu_items = [row for row in config.menu_items if not leads_to_no_shop(row.url)]
		if footer := config.get("footer_menu"):
			config.footer_links = footer_rows(tree(footer))
		elif config.get("footer_links"):
			config.footer_links = [row for row in config.footer_links if not leads_to_no_shop(row.url)]
	except Exception:
		frappe.log_error("Site menu: the chrome's menus could not be read", frappe.get_traceback())
	return config
