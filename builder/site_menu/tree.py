# //// Neoffice — added file (no upstream equivalent): a Site Menu as the header and the footer draw it.
"""One menu read once: its entries in order, their addresses, their words in the language of the request."""

import frappe

from builder.site_menu import link_types
from builder.translation import menu_label

FIELDS = [
	"name",
	"title",
	"parent_site_menu",
	"enabled",
	"display_order",
	"icon",
	"link_type",
	"link_value",
	"link_url",
	"open_in_new_tab",
	"lft",
]


def entries(menu: str) -> list:
	bounds = frappe.db.get_value("Site Menu", menu, ["lft", "rgt"])
	if not bounds:
		return []
	return frappe.get_all(
		"Site Menu",
		filters={"lft": (">", bounds[0]), "rgt": ("<", bounds[1])},
		fields=FIELDS,
		order_by="display_order asc, lft asc",
	)


def tree(menu: str) -> list:
	"""The entries a visitor sees: ``label``, ``url``, ``open_in_new_tab``, ``children``…

	An entry switched off takes its entries with it; an entry whose link leads nowhere any more goes, unless it still
	has entries of its own (it stays as their heading).
	"""
	rows = entries(menu)
	found = link_types.addresses(rows)
	nodes = {
		row.name: frappe._dict(
			name=row.name,
			label=menu_label(row.name, row.title),
			url=found.get(row.name, ""),
			link_type=row.link_type or "",
			is_external=0,
			open_in_new_tab=row.open_in_new_tab,
			icon=row.icon,
			children=[],
		)
		for row in rows
		if row.enabled
	}

	top = []
	for row in rows:
		node = nodes.get(row.name)
		if not node:
			continue
		if row.parent_site_menu == menu:
			top.append(node)
		elif parent := nodes.get(row.parent_site_menu):
			parent.children.append(node)

	return pruned(top)


def pruned(nodes: list) -> list:
	kept = []
	for node in nodes:
		node.children = pruned(node.children)
		if node.url or node.children or not node.link_type:
			kept.append(node)
	return kept
