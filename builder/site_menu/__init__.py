# //// Neoffice — added file (no upstream equivalent): what the header, the footer and the site editor know of the
# //// menus (the Site Menu tree).
"""The menus of the site: their rules, and what happens when one changes."""

import re

import frappe

MAX_DEPTH = 3
CONFIG = "Website Header Footer Config"
# a complete tag: `<b>`, `</b>`, `<img src=x onerror=…>`, `<!-- … -->`
TAG = re.compile(r"</?[A-Za-z!][^>]*>")


def plain_text(text: str | None) -> str:
	"""The words of a title: a title is read, never drawn as markup.

	Complete tags go (their text stays), and a lone angle bracket becomes its typographic twin, so that nothing of a
	title can open a tag in a page. Frappe's HTML filter then has nothing to rewrite (it turns an ampersand into
	``&amp;`` as soon as a title holds a bracket); the templates draw a title as it is stored.
	"""
	return TAG.sub("", text or "").replace("<", "\u2039").replace(">", "\u203a").strip()


def changed(menu: str) -> None:
	"""A menu or an entry was saved or removed: the pages are drawn again, and Frappe's own top bar follows."""
	# a menu filled from a flat list is one change, told once by the save of the list
	if frappe.flags.site_menu_filling:
		return
	if not frappe.db.exists("DocType", CONFIG):
		return
	config = frappe.get_single(CONFIG)
	header = config.get("header_menu")
	if header and frappe.db.exists("Site Menu", header):
		config._sync_menu_to_website_settings()
	config.clear_website_cache()
