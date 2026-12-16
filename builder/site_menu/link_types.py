# //// Neoffice — added file (no upstream equivalent): what an entry of a menu can point at. Each app declares its own
# //// through the site_menu_link_types hook: the shop brings categories and products, without the site editor knowing it.
"""The kinds of link of a menu entry, and the addresses they lead to."""

import frappe
from frappe import _

HOOK = "site_menu_link_types"
# the one kind whose value is the address itself, kept in its own field
URL = "url"


def kinds() -> dict:
	"""``{kind: {"label", "resolve", "search"?}}``; a later app replaces the kind of an earlier one.

	``resolve(values)`` gives ``{value: address}`` for the values that still lead somewhere.
	"""
	found = {}
	for path in frappe.get_hooks(HOOK):
		found.update(frappe.get_attr(path)())
	return found


def builder_kinds() -> dict:
	found = {
		"page": {"label": _("Page"), "resolve": page_addresses},
		URL: {"label": _("External address"), "resolve": lambda values: {value: value for value in values}},
	}
	if frappe.db.exists("DocType", "Blog Post"):
		found["article"] = {"label": _("Article"), "resolve": article_addresses}
	return found


def page_addresses(values: list) -> dict:
	pages = frappe.get_all(
		"Builder Page", filters={"name": ("in", values), "published": 1}, fields=["name", "route"]
	)
	return {page.name: "/" + (page.route or "").lstrip("/") for page in pages}


def article_addresses(values: list) -> dict:
	posts = frappe.get_all(
		"Blog Post", filters={"name": ("in", values), "published": 1}, fields=["name", "route"]
	)
	return {post.name: "/" + (post.route or "").lstrip("/") for post in posts}


def value_of(row) -> str | None:
	return row.link_url if row.link_type == URL else row.link_value


def addresses(rows: list) -> dict:
	"""``{entry name: address}`` for the entries that have a link leading somewhere; one query per kind."""
	wanted: dict = {}
	for row in rows:
		if row.link_type and value_of(row):
			wanted.setdefault(row.link_type, []).append(row)
	if not wanted:
		return {}

	known = kinds()
	found = {}
	for kind, group in wanted.items():
		if kind not in known:
			continue
		by_value = known[kind]["resolve"]([value_of(row) for row in group])
		for row in group:
			if address := by_value.get(value_of(row)):
				found[row.name] = address
	return found
