# //// Neoffice — added file (no upstream equivalent): what an entry of a menu can point at. Each app declares its own
# //// through the site_menu_link_types hook: the shop brings categories and products, without the site editor knowing it.
"""The kinds of link of a menu entry, and the addresses they lead to."""

from urllib.parse import urlsplit

import frappe
from frappe import _

HOOK = "site_menu_link_types"
# the one kind whose value is the address itself, kept in its own field
URL = "url"
# what a link may open: a page of the site, or a web, mail or phone address
SCHEMES = ("", "http", "https", "mailto", "tel")


def safe_address(address: str | None) -> bool:
	"""Whether an address may be written in a link: never one that runs code (``javascript:``, ``data:``)."""
	# a browser ignores the blanks inside a scheme, so they are ignored here too
	cleaned = "".join(character for character in address or "" if character > " ")
	try:
		return urlsplit(cleaned).scheme.lower() in SCHEMES
	except ValueError:
		return False


def route_text(text: str | None) -> str:
	"""What was typed in the link search, with an address of this site reduced to the route it names: ``/about``,
	``about/`` and ``https://this-site.ch/about?x=1`` all look for what answers at ``about``."""
	text = (text or "").strip()
	try:
		parts = urlsplit(text)
	except ValueError:
		return text
	own = urlsplit(frappe.utils.get_url()).netloc
	of_this_site = parts.scheme in ("http", "https") and parts.netloc == own
	if of_this_site or (text.startswith("/") and not text.startswith("//")):
		return parts.path.strip("/")
	return text


def kinds() -> dict:
	"""``{kind: {"label", "resolve", "names"?, "search"?}}``; a later app replaces the kind of an earlier one.

	``resolve(values)`` gives ``{value: address}`` for the values that still lead somewhere, ``names(values)``
	``{value: what a person calls it}``, ``search(text, website_profile)`` the records to offer in the editor.

	Two more for records that can be switched off or hold others, as a shop's categories: ``hidden(values)``
	gives ``{value: True}`` for those whose entry leaves the menu with what is under it, ``branch(values)``
	``{value: [{"value", "label", "url", "children"}]}``, in the records' own order, offered in the editor under
	``branch_label``.

	``doctype`` says what a value names, so that the entry follows a rename of that record (``follow_rename``), and
	``separator`` what stands between them when one value holds several.
	"""
	found = {}
	for path in frappe.get_hooks(HOOK):
		found.update(frappe.get_attr(path)())
	return found


def builder_kinds() -> dict:
	found = {
		"page": {
			"label": _("Page"),
			"resolve": page_addresses,
			"names": page_names,
			"search": search_pages,
			"doctype": "Builder Page",
		},
		URL: {"label": _("External address"), "resolve": same, "names": same},
	}
	if frappe.db.exists("DocType", "Blog Post"):
		found["article"] = {
			"label": _("Article"),
			"resolve": article_addresses,
			"names": article_names,
			"search": search_articles,
			"doctype": "Blog Post",
		}
	return found


def follow_rename(doc, method=None, old=None, new=None, merge=False):
	"""A record an entry opens keeps its entry when it is renamed, or merged into another: the entry holds its name
	as text, which a rename does not rewrite as it does a link field."""
	if not frappe.db.exists("DocType", "Site Menu"):
		return
	for kind, spec in kinds().items():
		if spec.get("doctype") != doc.doctype:
			continue
		separator = spec.get("separator")
		filters = {"link_type": kind, "link_value": ("is", "set")}
		for row in frappe.get_all("Site Menu", filters=filters, fields=["name", "link_value"]):
			held = row.link_value.split(separator) if separator else [row.link_value]
			if old not in held:
				continue
			entry = frappe.get_doc("Site Menu", row.name)
			# two records merged into one are named once
			entry.link_value = (separator or "").join(
				dict.fromkeys(new if name == old else name for name in held)
			)
			entry.save(ignore_permissions=True)


def same(values: list) -> dict:
	return {value: value for value in values}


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


def page_names(values: list) -> dict:
	pages = frappe.get_all(
		"Builder Page", filters={"name": ("in", values)}, fields=["name", "page_title", "route"]
	)
	return {page.name: page.page_title or page.route for page in pages}


def article_names(values: list) -> dict:
	posts = frappe.get_all("Blog Post", filters={"name": ("in", values)}, fields=["name", "title"])
	return {post.name: post.title for post in posts}


def search_pages(text: str, website_profile: str | None = None) -> list:
	"""The published pages matching ``text``; for another site than the main one, its own and the shared ones."""
	fields = ["name", "page_title", "route"]
	by_site = website_profile and frappe.db.has_column("Builder Page", "neo_website_profile")
	if by_site:
		fields.append("neo_website_profile")
	like = f"%{text}%"
	pages = frappe.get_all(
		"Builder Page",
		filters={"published": 1},
		or_filters={"page_title": ("like", like), "route": ("like", like)},
		fields=fields,
		order_by="page_title",
		limit=200,
	)
	if by_site:
		pages = [page for page in pages if page.neo_website_profile in (None, "", website_profile)]
	return [{"value": page.name, "label": page.page_title or page.route} for page in pages[:8]]


def search_articles(text: str, website_profile: str | None = None) -> list:
	posts = frappe.get_all(
		"Blog Post",
		filters={"published": 1, "title": ("like", f"%{text}%")},
		fields=["name", "title"],
		order_by="published_on desc",
		limit=8,
	)
	return [{"value": post.name, "label": post.title} for post in posts]


def value_of(row) -> str | None:
	return row.link_url if row.link_type == URL else row.link_value


def addresses(rows: list) -> dict:
	"""``{entry name: address}`` for the entries that have a link leading somewhere; one query per kind."""
	return asked(rows, "resolve")


def names(rows: list) -> dict:
	"""``{entry name: what it opens, in words}``: the page's title, the product's name, the address itself."""
	return asked(rows, "names")


def hidden(rows: list) -> set:
	"""The entries whose record is switched off."""
	return set(asked(rows, "hidden"))


def branches(rows: list) -> dict:
	"""``{entry name: what its record holds}`` for the entries that show it."""
	return asked([row for row in rows if row.get("with_branch")], "branch")


def asked(rows: list, question: str) -> dict:
	wanted: dict = {}
	for row in rows:
		if row.link_type and value_of(row):
			wanted.setdefault(row.link_type, []).append(row)
	if not wanted:
		return {}

	known = kinds()
	found = {}
	for kind, group in wanted.items():
		answer = known.get(kind, {}).get(question)
		if not answer:
			continue
		by_value = answer([value_of(row) for row in group])
		for row in group:
			if told := by_value.get(value_of(row)):
				found[row.name] = told
	return found
