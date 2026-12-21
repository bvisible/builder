# //// Neoffice — added file (no upstream equivalent): what the site editor's Information pages screen reads and saves.
"""Information and legal pages: a Builder page whose body is one block of text, written here without the canvas. A page
drawn in the Builder (its nature is Designed) is never read nor written from here."""

import json
import re
import unicodedata

import frappe
from frappe import _

from builder.site_editor import rich_text
from builder.site_editor.menus import default_site, site_config, sites
from builder.site_editor.permissions import only_for_editors
from builder.site_editor.sales_terms import SALES_TERMS_CALL, sales_terms, shop_terms, terms_text

NATURES = ("Information", "Legal")
TERMS_TYPE = "Terms of sale"
LEGAL_TYPES = ("Legal notice", "Privacy policy", TERMS_TYPE, "Returns and refunds", "Delivery")
# marks the one block of a page this screen writes
TEXT_ATTRIBUTE = "data-neo-text"
ROUTE = re.compile(r"[a-z0-9]+(?:[-/][a-z0-9]+)*")
RESERVED = (
	"api",
	"app",
	"assets",
	"builder",
	"builder_assets",
	"commera",
	"desk",
	"files",
	"login",
	"me",
	"private",
	"site-editor",
)


def new_blocks(html: str) -> list:
	"""The body of a new page: one column of reading that holds the text. The site's own band draws its title."""

	def block(element, name, styles, children=None, **more):
		return {
			"blockId": frappe.generate_hash(length=8),
			"element": element,
			"blockName": name,
			"attributes": {},
			"baseStyles": styles,
			"children": children or [],
			**more,
		}

	text = block("div", "text", {"width": "100%"}, classes=["neo-text"], innerHTML=html)
	text["attributes"] = {TEXT_ATTRIBUTE: "body"}
	column = block("div", "reading", {"width": "100%", "maxWidth": "48rem"}, [text])
	section = block(
		"section",
		"information",
		{
			"width": "100%",
			"display": "flex",
			"flexDirection": "column",
			"alignItems": "center",
			"padding": "3rem 1.5rem 5rem",
		},
		[column],
	)
	root = block(
		"div", "body", {"display": "flex", "flexDirection": "column", "alignItems": "center"}, [section]
	)
	root.update(blockId="root", originalElement="body")
	return [root]


def text_block(blocks: list) -> dict | None:
	for block in blocks or []:
		if not isinstance(block, dict):
			continue
		if (block.get("attributes") or {}).get(TEXT_ATTRIBUTE) == "body":
			return block
		if found := text_block(block.get("children")):
			return found
	return None


@frappe.whitelist(methods=["POST"])
def overview(profile: str | None = None) -> dict:
	only_for_editors()
	config = site_config(profile)
	site = None if config.meta.issingle else config.name
	filters = {"page_nature": ("in", NATURES), "is_template": 0}
	fields = ["name", "page_title", "route", "page_nature", "legal_type", "published"]
	found = frappe.get_all("Builder Page", filters={**filters, **of_site(site)}, fields=fields)
	# where the main site is seen nowhere (sites()), the pages of no site, which every site shows, are the default
	# site's to edit: a shop's information pages, moved in, are of no site
	if site and site == default_site() and of_site(None):
		found += frappe.get_all("Builder Page", filters={**filters, **of_site(None)}, fields=fields)
	found.sort(key=lambda page: (page.page_title or "").lower())
	terms = sales_terms()
	listed = [
		{
			"name": page.name,
			"title": page.page_title,
			"route": page.route,
			"nature": page.page_nature,
			"legal_type": page.legal_type or "",
			"published": page.published,
			"shown_in": shown_in(config, page, terms),
		}
		for page in found
	]
	published_terms = any(page.published and page.legal_type == TERMS_TYPE for page in found)
	return {
		"sites": sites(),
		"site": site or "",
		"pages": listed,
		"legal_types": list(LEGAL_TYPES),
		"sales_terms": terms,
		"terms_missing": terms["shop"] and not (terms["address"] and terms["name"]) and not published_terms,
	}


@frappe.whitelist(methods=["POST"])
def read(page: str) -> dict:
	only_for_editors()
	doc = own_page(page)
	blocks = json.loads(doc.draft_blocks or doc.blocks or "[]")
	block = text_block(blocks)
	terms = sales_terms()
	source = "terms" if block and block.get("innerHTML") == SALES_TERMS_CALL else "page"
	page_html = "" if source == "terms" else (block or {}).get("innerHTML") or ""
	record = erp_text(terms["name"]) if doc.legal_type == TERMS_TYPE and terms["name"] else None
	shown = record if source == "terms" and record else {"html": page_html, "editable": block is not None}
	config = site_config(doc.get("neo_website_profile"))
	return {
		"name": doc.name,
		"title": doc.page_title,
		"route": doc.route,
		"nature": doc.page_nature,
		"legal_type": doc.legal_type or "",
		"published": doc.published,
		"has_draft": bool(doc.published and doc.draft_blocks and doc.draft_blocks != doc.blocks),
		"source": source,
		"terms_name": terms["name"],
		# what the editor shows, then both texts, for a change of source
		"html": shown["html"],
		"editable": shown["editable"],
		"page_html": page_html,
		"terms": record,
		"shown_in": shown_in(config, doc, terms),
		"can_design": bool(frappe.has_permission("Builder Page", "write")),
	}


@frappe.whitelist(methods=["POST"])
def create(nature: str, title: str, legal_type: str = "", profile: str | None = None) -> str:
	only_for_editors()
	if nature not in NATURES or (nature == "Legal" and legal_type not in LEGAL_TYPES):
		frappe.throw(_("This kind of page does not exist."))
	title = clean_title(title)
	config = site_config(profile)
	site = None if config.meta.issingle else config.name
	legal_type = legal_type if nature == "Legal" else ""
	from_erp = legal_type == TERMS_TYPE and shop_terms()
	doc = frappe.new_doc("Builder Page")
	doc.page_title = title
	doc.route = free_route(title, site)
	doc.page_nature = nature
	doc.legal_type = legal_type
	doc.draft_blocks = json.dumps(new_blocks(SALES_TERMS_CALL if from_erp else ""))
	if site:
		doc.neo_website_profile = site
	doc.insert(ignore_permissions=True)
	return doc.name


def move_in(
	title: str,
	route: str | None,
	html: str | None,
	nature: str = "Information",
	legal_type: str = "",
	published: int = 0,
	description: str = "",
	image: str = "",
	noindex: int = 0,
	profile: str | None = None,
) -> str:
	"""Make a page of this site from one written elsewhere (a shop's information page), at the address it answered at
	when that is free, else at one made from its title. Played again, it returns the page already there instead of
	making a second: an information or legal page at that address is the page moved."""
	config = site_config(profile)
	site = None if config.meta.issingle else config.name
	title = clean_title(title)
	route = (route or "").strip().strip("/").lower()
	valid = bool(ROUTE.fullmatch(route)) and route.split("/")[0] not in RESERVED
	if valid:
		held = frappe.db.get_value(
			"Builder Page",
			{"route": route, "is_template": 0, **of_site(site)},
			["name", "page_nature"],
			as_dict=True,
		)
		if held and held.page_nature in NATURES:
			return held.name
	route = free_route(route if valid else title, site)
	if nature not in NATURES or (nature == "Legal" and legal_type not in LEGAL_TYPES):
		nature, legal_type = "Information", ""
	doc = frappe.new_doc("Builder Page")
	doc.page_title = title
	doc.route = route
	doc.page_nature = nature
	doc.legal_type = legal_type if nature == "Legal" else ""
	doc.draft_blocks = json.dumps(new_blocks(rich_text.imported(html)))
	doc.meta_description = (description or "")[:300]
	doc.meta_image = image or ""
	doc.disable_indexing = 1 if frappe.utils.cint(noindex) else 0
	if site:
		doc.neo_website_profile = site
	doc.insert(ignore_permissions=True)
	if frappe.utils.cint(published):
		doc.flags.ignore_permissions = True
		doc.publish()
	return doc.name


@frappe.whitelist(methods=["POST"])
def save(page: str, values: dict | str) -> None:
	"""Keep what was written as the page's draft; `publish` puts it online. The sales terms are the exception: they are
	the ERP's record, changed everywhere at once."""
	only_for_editors()
	doc = own_page(page)
	values = frappe.parse_json(values)
	blocks = json.loads(doc.draft_blocks or doc.blocks or "[]")
	block = text_block(blocks)
	if block is None:
		frappe.throw(_("This page is laid out in the Builder."))
	was_terms = block.get("innerHTML") == SALES_TERMS_CALL
	source = values.get("source") or ("terms" if was_terms else "page")
	if source == "terms":
		if doc.legal_type != TERMS_TYPE or not sales_terms()["name"]:
			frappe.throw(_("There are no sales terms to show on this page."))
		if "html" in values:
			save_terms(values["html"])
		block["innerHTML"] = SALES_TERMS_CALL
	elif "html" in values:
		block["innerHTML"] = rich_text.clean(values["html"])
	elif was_terms:
		block["innerHTML"] = ""

	old_route = doc.route
	if "title" in values:
		doc.page_title = clean_title(values["title"])
	if "route" in values:
		doc.route = checked_route(values["route"], doc.get("neo_website_profile"), doc.name)
	doc.draft_blocks = json.dumps(blocks)
	doc.save(ignore_permissions=True)
	if doc.published and old_route != doc.route:
		redirect(old_route, doc.route)


@frappe.whitelist(methods=["POST"])
def publish(page: str) -> None:
	only_for_editors()
	doc = own_page(page)
	doc.flags.ignore_permissions = True
	doc.publish()


@frappe.whitelist(methods=["POST"])
def unpublish(page: str) -> None:
	only_for_editors()
	doc = own_page(page)
	doc.flags.ignore_permissions = True
	doc.unpublish()


def erp_text(name: str) -> dict:
	"""The sales terms as the editor shows them: read-only when it would lose a part of them."""
	html = terms_text(name)
	editable = rich_text.fits(html)
	return {
		"html": rich_text.clean(html) if editable else frappe.utils.sanitize_html(html, always_sanitize=True),
		"editable": editable,
	}


def own_page(page: str):
	doc = frappe.get_doc("Builder Page", page)
	if doc.page_nature not in NATURES or doc.is_template:
		frappe.throw(_("This page is laid out in the Builder."), frappe.PermissionError)
	return doc


def of_site(site: str | None) -> dict:
	"""The filter for the pages of one site; without multi-site there is nothing to filter."""
	if not frappe.db.has_column("Builder Page", "neo_website_profile"):
		return {}
	return {"neo_website_profile": site or ("is", "not set")}


def shown_in(config, page, terms: dict) -> list[str]:
	"""Where visitors find the page. The footer links a published legal page by itself (header_footer._legal_links)."""
	route = (page.route or "").strip("/")
	places = []
	linked = any(
		(row.url or "").strip("/") == route
		for row in [*(config.footer_links or []), *(config.menu_items or [])]
	)
	if linked or (page.published and page.page_nature == "Legal"):
		places.append("footer")
	if page.legal_type == TERMS_TYPE and terms["shop"]:
		places.append("checkout")
	return places


def clean_title(title: str | None) -> str:
	title = " ".join((title or "").split())
	if not title:
		frappe.throw(_("Give this page a title."))
	rich_text.refuse_code(title)
	return title[:140]


def checked_route(route: str | None, site: str | None, page: str | None = None) -> str:
	route = (route or "").strip().strip("/").lower()
	if not ROUTE.fullmatch(route) or route.split("/")[0] in RESERVED:
		frappe.throw(
			_("An address holds letters without accents, numbers and hyphens, like delivery-and-returns.")
		)
	if taken(route, site, page):
		frappe.throw(_("Another page already answers at this address."))
	return route


def taken(route: str, site: str | None, page: str | None = None) -> bool:
	filters = {"route": route}
	if page:
		filters["name"] = ("!=", page)
	# a site's address is taken by its own pages and by those every site shows
	scopes = [of_site(site), of_site(None)] if site else [of_site(None)]
	return any(frappe.db.exists("Builder Page", {**filters, **scope}) for scope in scopes)


def free_route(title: str, site: str | None) -> str:
	plain = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode().lower()
	slug = re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:80] or "page"
	if slug in RESERVED:
		slug = f"{slug}-page"
	route, number = slug, 1
	while taken(route, site):
		number += 1
		route = f"{slug}-{number}"
	return route


def save_terms(html: str) -> None:
	doc = frappe.get_doc("Terms and Conditions", sales_terms()["name"])
	current = doc.terms or ""
	if not rich_text.fits(current):
		frappe.throw(
			_("These conditions are edited in the ERP: the simple editor would lose a part of them.")
		)
	cleaned = rich_text.clean(html)
	if cleaned != rich_text.clean(current):
		doc.terms = cleaned
		doc.save(ignore_permissions=True)


def redirect(old: str, new: str) -> None:
	"""Send the old address of a published page to its new one, unless another page still answers there."""
	if frappe.db.exists("Builder Page", {"route": old}):
		return
	for source in (f"/{old}", f"/{new}"):
		frappe.db.delete("Website Route Redirect", {"source": source, "parent": "Website Settings"})
	frappe.get_doc(
		{
			"doctype": "Website Route Redirect",
			"parenttype": "Website Settings",
			"parent": "Website Settings",
			"parentfield": "route_redirects",
			"idx": frappe.db.count("Website Route Redirect", {"parent": "Website Settings"}) + 1,
			"source": f"/{old}",
			"target": f"/{new}",
			"redirect_http_status": "301",
		}
	).insert(ignore_permissions=True)
	frappe.cache.delete_value("website_redirects")
	# //// Neoffice — Frappe 16 reads the rules from the settings it keeps in memory; a rule written beside them was not seen until
	# //// something else emptied that memory, and the old address of a page stayed a 404.
	frappe.clear_document_cache("Website Settings", "Website Settings")
