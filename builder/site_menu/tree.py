# //// Neoffice — added file (no upstream equivalent): a Site Menu as the header and the footer draw it.
"""One menu read once: its entries in order, their addresses, their words in the language of the request."""

import frappe

from builder.shop_routes import leads_to_no_shop
from builder.site_menu import MAX_DEPTH, link_types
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
	"with_branch",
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

	An entry switched off takes its entries with it, and so does one whose record is switched off; an entry whose link
	leads nowhere any more goes, unless it still has entries of its own (it stays as their heading). An entry that
	shows what its record holds has those first, read now, then its own entries.
	"""
	rows = entries(menu)
	gone = link_types.hidden(rows)
	rows = [row for row in rows if row.name not in gone]
	# The entry to a shop that no longer serves the site leads nowhere: not drawn, and back with the shop.
	found = {name: url for name, url in link_types.addresses(rows).items() if not leads_to_no_shop(url)}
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

	for name, records in link_types.branches([row for row in rows if row.name in nodes]).items():
		nodes[name].children = held_nodes(nodes[name], records) + nodes[name].children

	return pruned(clipped(top, MAX_DEPTH))


def held_nodes(entry, records: list) -> list:
	"""What a record holds, drawn as entries of the one that opens it."""
	return [
		frappe._dict(
			name=f"{entry.name}:{record['value']}",
			label=record["label"],
			url=record["url"],
			link_type=entry.link_type,
			is_external=0,
			open_in_new_tab=entry.open_in_new_tab,
			icon=None,
			children=held_nodes(entry, record.get("children") or []),
		)
		for record in records
	]


def clipped(nodes: list, levels: int) -> list:
	"""No deeper than the levels a menu has, however deep the records go."""
	for node in nodes:
		node.children = clipped(node.children, levels - 1) if levels > 1 else []
	return nodes


def pruned(nodes: list) -> list:
	kept = []
	for node in nodes:
		node.children = pruned(node.children)
		if node.url or node.children or not node.link_type:
			kept.append(node)
	return kept
