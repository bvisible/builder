# //// Neoffice — added file (no upstream equivalent): an include with nothing to show on the
# //// site is not drawn, nor the short heading that announces it (2026-09-13).
"""Includes that draw the site's own records, and what a page does when the record is empty.

Four includes the site generator offers show the site's data: the map shows the business
address, the opening hours come from the shop's settings, the team and the milestones from
About Us Settings. With the record empty, the include draws nothing (or, for a signed-in
user, an editor's hint) and the page keeps what was written around it: a "Hours" label over
an empty space, a grey frame where the map would be, a "Key figures" heading over nothing
(the contact and about pages of a reseller site, 2026-09-13).

The generator no longer offers such an include (site_builder.available_includes asks
include_has_data), but a page written earlier, or by hand, still carries it, and a record can
be emptied after the page is written. So the renderer drops it as well (prune_for_render, in
BuilderPage.get_context): each bare include whose record is empty, the short text-only
blocks right before it that announce it, and every block the removal leaves with nothing to
show. An include written with parameters is read the same way (its {% set %} lines are skipped).

Which includes are asked is decided in two places. The eight files of DATA_CHECKS, by file name.
Any other component, by the `data_check` its own app declares in the catalogue (hooks.py
`website_components`), matched on its whole path (SP1, G8). And an include whose template
cannot be found at all, because its app was removed, counts as having nothing to show: see
builder/missing_includes.py (SP1, G4).
"""

import copy
import html
import json
import re

import frappe

from builder.missing_includes import report_missing_include, template_is_missing

# a block whose whole text is one include tag, optionally preceded by the {% set %} parameters
# that configure it. The parameters are a composition choice — a title, a limit — but what the
# include has to SHOW is not, and a block that is nothing but an include has nothing else to say.
# //// Neoffice — the {% set %} prefix was added 2026-09-15: the generator offers the shop's
# //// carousels with their title and their limit set, so the old bare-only rule left every one of
# //// them in place, and a home kept "Our products" over an empty strip.
BARE_INCLUDE = re.compile(
	r"^\s*(?:\{%-?\s*set\s+[^%]*?-?%\}\s*)*\{%-?\s*include\s+['\"]([^'\"]+)['\"]\s*-?%\}\s*$"
)

# a heading group announces what follows it: a kicker, a title, a one-line lede. A longer
# text says something of its own and stays when the include under it goes.
ANNOUNCEMENT_MAX_CHARS = 140

MEDIA_ELEMENTS = {"img", "picture", "video", "audio", "iframe", "svg", "canvas", "object", "embed"}
ACTIVE_ELEMENTS = {"a", "button", "form", "input", "select", "textarea"}
ACTIVE_MARKUP = re.compile(
	r"<\s*(img|picture|video|audio|iframe|svg|canvas|object|embed|a|button|form|input|select|textarea)\b",
	re.I,
)
STYLE_FIELDS = ("baseStyles", "mobileStyles", "tabletStyles", "rawStyles")
# an inline icon hidden from assistive technology is an ornament, not content
DECORATIVE_SVG = re.compile(r"<svg\b[^>]*\baria-hidden\s*=\s*['\"]?true['\"]?[^>]*>.*?</svg>", re.I | re.S)


def site_has_address(profile: str | None = None) -> bool:
	"""Whether the site's business has an address for the map to show."""
	from builder.api import get_site_contact_context

	return bool(get_site_contact_context(profile).get("address"))


def opening_hours_configured() -> bool:
	"""Whether the shop has opening hours typed."""
	from webshop.webshop.utils.store_hours import webshop_opening_hours

	return bool(webshop_opening_hours())


def about_us_rows(field: str) -> bool:
	"""Whether About Us Settings has rows in `field` (team_members, company_history): the test
	the team and timeline includes make before drawing anything."""
	if not frappe.db.exists("About Us Settings", "About Us Settings"):
		return False
	return bool(frappe.get_cached_doc("About Us Settings").get(field))


# what a carousel fetches, and how many of them must carry a picture for it to be worth drawing
CAROUSEL_FETCH = 8
CAROUSEL_MIN_PICTURED = 3


def shop_has_pictured(doctype: str, image_field: str, filters: dict | None = None, among: int = 0) -> bool:
	"""Whether the shop has enough pictured records of `doctype` for a carousel to show something.

	//// Neoffice — added 2026-09-15: the carousels are offered with hide_without_image, so a shop
	whose articles have no photograph draws an empty strip under its heading. Before that switch it
	drew grey squares with the initials of each name ("VW", "VS", "VD") across a home.

	//// Neoffice — `among` added the same day: asking "does ANY article have a picture?" was the
	wrong question. A catalogue of 380 articles had 9 pictured, none of them among the eight newest
	— which is exactly the set the carousel fetches (sort_by creation desc, carousel_limit) — so the
	check passed and the home still drew "Our products" over an empty strip. Asked of the same set
	the carousel will fetch, and of at least CAROUSEL_MIN_PICTURED of them, the answer matches what
	a visitor will see."""
	if not frappe.db.exists("DocType", doctype):
		return False
	conditions = dict(filters or {})
	if not among:
		conditions[image_field] = ("is", "set")
		return bool(frappe.db.count(doctype, conditions))
	rows = frappe.get_all(doctype, filters=conditions, fields=[image_field], order_by="creation desc", limit=among)
	return sum(1 for row in rows if row.get(image_field)) >= min(CAROUSEL_MIN_PICTURED, among)


# //// Neoffice ▼▼▼ — named checks, so the component catalogue can point at them by name
# //// (site_ai/components.py, data_check). Each takes the profile and ignores it when the record
# //// it reads is instance-wide.
def has_pictured_products(profile=None) -> bool:
	"""Whether the products a carousel fetches carry photographs (see shop_has_pictured)."""
	return shop_has_pictured("Website Item", "website_image", {"published": 1}, among=CAROUSEL_FETCH)


def has_pictured_brands(profile=None) -> bool:
	"""Whether the brand carousel has a logo to show on the site of `profile`.

	//// Neoffice — asked of the brands THIS site shows (2026-09-29). It answered "yes" as soon as
	//// one brand of the instance had an image, whatever the site: with two sites on one instance,
	//// a site whose brands show nothing kept the carousel's heading over an empty strip. The rule
	//// is webshop's (brand_pages.offered_brands, the carousel's own since webshop #35: a brand is
	//// offered only when the site shows something of it). Before that webshop, the old
	//// instance-wide question stands."""
	offered = _offered_brands(profile)
	if offered is None:
		return shop_has_pictured("Brand", "image")
	if not offered:
		return False
	# a logo filed as private is a broken picture for a visitor: webshop's include leaves it out
	return bool(
		frappe.db.count(
			"Brand",
			[["name", "in", sorted(offered)], ["image", "is", "set"], ["image", "not like", "%/private/%"]],
		)
	)


def _offered_brands(profile=None):
	"""{brand: count} of what the site of `profile` shows, or None when nothing can say.

	//// Neoffice — the shop that serves the site answers first (2026-12-23). A shop app registers, in its
	//// hooks.py:
	////
	////     offered_brands_provider = ["<app>.<module>.<function>"]
	////
	//// The function takes the name of a Website Profile (empty: the request's own) and returns
	//// {brand: how many products the site shows of it}, or None while the shop does not serve the site.
	//// Before this, only webshop's rule could answer, and a site served by another shop app came out as
	//// "no brand", the brand carousel hidden over brands its visitors can browse. A provider that fails
	//// is logged and leaves the question to webshop's rule, as a header that cannot be drawn is not
	//// worth a page that cannot be built.

	Without a provider's answer, webshop's rule (brand_pages.offered_brands) answers when the installed
	webshop has it. The profile is the site being built or browsed: set for the call, the request's own
	restored after."""
	for path in frappe.get_hooks("offered_brands_provider") or []:
		try:
			brands = frappe.get_attr(path)(profile)
		except Exception:
			frappe.log_error("Offered brands provider failed", frappe.get_traceback())
			continue
		if brands is not None:
			return brands
	try:
		from webshop.webshop.product_data_engine.brand_pages import offered_brands
	except ImportError:
		return None
	if not profile or getattr(frappe.local, "website_profile", None) == profile:
		return offered_brands()
	previous = getattr(frappe.local, "website_profile", None)
	frappe.local.website_profile = profile
	try:
		return offered_brands()
	finally:
		frappe.local.website_profile = previous


def has_team_members(profile=None) -> bool:
	return about_us_rows("team_members")


def has_company_history(profile=None) -> bool:
	return about_us_rows("company_history")


# //// Neoffice — a listing with ONE card is a hole (2026-09-17): a home showed "Actualités de
# //// l'agence" over a single news card and a huge empty area, and the judge refused it. A
# //// listing is offered when there is enough to list.
LISTING_MIN_POSTS = 3


def has_blog_posts(profile=None) -> bool:
	"""Whether the site has enough published blog posts for a listing to look like one."""
	if not frappe.db.exists("DocType", "Blog Post"):
		return False
	try:
		return int(frappe.db.count("Blog Post", {"published": 1}) or 0) >= LISTING_MIN_POSTS
	except Exception:
		return False
# //// Neoffice ▲▲▲


# include file name -> whether it has something to show on the site of `profile`
DATA_CHECKS = {
	# //// Neoffice — the same named checks the component catalogue points at, so a component
	# //// and the renderer's pruning can never disagree about what "nothing to show" means
	# //// Neoffice — the checks are called through a lambda, not bound here: naming the function
	# //// object in the dict freezes the one that existed at import, so a later override — or a
	# //// test that patches the module — silently does not apply.
	"google_map.html": lambda profile: site_has_address(profile),
	"opening_hours.html": lambda profile: opening_hours_configured(),
	"team_grid.html": lambda profile: has_team_members(profile),
	"company_timeline.html": lambda profile: has_company_history(profile),
	"product_carousel.html": lambda profile: has_pictured_products(profile),
	"brand_carousel.html": lambda profile: has_pictured_brands(profile),
	"blog_listing.html": lambda profile: has_blog_posts(profile),
	"contact_info.html": lambda profile: site_has_address(profile),
}


def include_has_data(path: str, profile: str | None = None, tag: str = "") -> bool | None:
	"""Whether the include at `path` has something to show on this site: True or False for an
	include listed in DATA_CHECKS, or for a component the catalogue holds at exactly this path
	with a `data_check`; None for any other. A check that fails counts as nothing to show: the
	app it reads is absent or broken, and the include would fail the same way.

	//// Neoffice — the table comes first and is not touched (SP1, G8, 2026-11-27): it is keyed by
	//// FILE NAME, and the eight files in it keep the decision they always had. Only a file the table
	//// does not know goes on to the catalogue, so the component of any other app (a hotel's rooms, a
	//// salon's services) is judged by the check its own app declared in hooks.py, the one the editor
	//// and the generator already read.

	//// Neoffice — `tag` is the include as the page writes it, with its parameters (2026-12-26): a check that takes
	them judges what THIS block shows. A row of one category left the page because the newest products of the
	whole shop had no picture."""
	# //// Neoffice — a replaced include is judged as its replacement, and a replacement answers with its own
	# //// check, not the file-name table's: that one reads the data of the app it replaces.
	replaced = _replaced_includes()
	path = replaced.get(path, path)
	check = DATA_CHECKS.get(str(path or "").rsplit("/", 1)[-1])
	if not check or path in replaced.values():
		return _catalogue_has_data(path, profile, tag)
	try:
		return bool(check(profile))
	except Exception:
		return False


def _replaced_includes() -> dict[str, str]:
	try:
		from builder.site_ai import components

		return components.replaced_includes()
	except Exception:
		return {}


def _catalogue_has_data(path: str, profile: str | None = None, tag: str = "") -> bool | None:
	"""The answer of the `data_check` the catalogue declares for the component at `path`, matched by the
	WHOLE path (two apps may ship a file of the same name); None when it holds none for it."""
	try:
		from builder.site_ai import components

		entry = next((c for c in components.catalogue() if c.path == path), None)
		if entry is None or not entry.data_check:
			return None
		parsed = components.parse_tag(tag)
		return components.has_data(entry, profile, parsed[1] if parsed else None)
	except Exception:
		# the catalogue could not be read: the include is drawn as it was before it was consulted
		return None


def prune_for_render(blocks, profile: str | None = None, page: str | None = None):
	"""The blocks a page renders, without the includes that have nothing to show on this site
	(prune_empty_includes) and the ones whose template cannot be found (missing_includes: the
	app that owns it is gone, and Jinja would take the whole page down). `blocks` as stored (JSON
	text) or parsed; returned untouched when nothing goes, and on any error: this runs on every
	page view and must never be the reason a page fails. `page` names the page in the Error Log."""
	if not blocks or (isinstance(blocks, str) and "include" not in blocks):
		return blocks
	try:
		data = frappe.parse_json(blocks) if isinstance(blocks, str) else copy.deepcopy(blocks)
		checked = {}

		replaced = _replaced_includes()  # //// Neoffice

		def has_data(path, tag):
			if tag not in checked:
				# //// Neoffice — an include another app took over is not missing when its first app is gone.
				if template_is_missing(replaced.get(path, path)):
					report_missing_include(path, page)
					checked[tag] = False
				else:
					checked[tag] = include_has_data(path, profile, tag)
			return checked[tag]

		return data if prune_empty_includes(data, has_data) else blocks
	except Exception:
		frappe.log_error("Empty includes: page rendered without pruning", frappe.get_traceback())
		return blocks


def prune_empty_includes(blocks, has_data) -> int:
	"""Removes, in place, each bare include block for which has_data(path, its tag) is False, the short
	text-only blocks right before it that announce it (ANNOUNCEMENT_MAX_CHARS together, and
	only when nothing with content follows it in the same parent: a heading over more than
	the include, such as key figures the page's data fills, stays), and every block the
	removal leaves with nothing to show. `blocks` is a block or a list of blocks; a top-level
	block is never removed. Returns how many includes went."""
	removed = 0

	def empty_include(block: dict) -> bool:
		text = block.get("innerHTML")
		if block.get("children") or not isinstance(text, str):
			return False
		match = BARE_INCLUDE.match(text)
		return bool(match) and has_data(match.group(1), text) is False

	def prune(block: dict) -> bool:
		# prunes the block's children; True when that left the block with nothing to show
		nonlocal removed
		children = block.get("children")
		if not isinstance(children, list) or not children:
			return False
		kept, dropped = [], False
		for index, child in enumerate(children):
			if not isinstance(child, dict):
				kept.append(child)
				continue
			if empty_include(child):
				removed += 1
			elif not prune(child):
				kept.append(child)
				continue
			# the child goes (an empty include, or a block its own pruning emptied), and so
			# does what announced it, unless that also heads the content after it
			dropped = True
			if not any(_carries_content(c) for c in children[index + 1 :] if isinstance(c, dict)):
				_drop_announcement(kept)
		if not dropped:
			return False
		block["children"] = kept
		return not kept and not _shows_something(block)

	for root in blocks if isinstance(blocks, list) else [blocks]:
		if isinstance(root, dict):
			prune(root)
	return removed


def _drop_announcement(kept: list) -> None:
	# the short text-only blocks right before a removed block announced it
	budget = ANNOUNCEMENT_MAX_CHARS
	while kept and isinstance(kept[-1], dict):
		size = _text_only_size(kept[-1])
		if size is None or size > budget:
			return
		budget -= size
		kept.pop()


def _text_only_size(block: dict) -> int | None:
	"""The length of the text a block and its children show, or None when one of them shows
	more than text: media, a link or a control, a background image, an include, a binding
	(key figures bound to the page's data are content). An ornament hidden from assistive
	technology (an icon marked aria-hidden) is not content and does not count."""
	size = 0
	for node in _content_nodes(block):
		element = str(node.get("element") or "").lower()
		if element in MEDIA_ELEMENTS or element in ACTIVE_ELEMENTS or node.get("dynamicValues"):
			return None
		if any(key in (node.get("attributes") or {}) for key in ("href", "src", "srcset")):
			return None
		if _has_background_image(node):
			return None
		text = DECORATIVE_SVG.sub("", node.get("innerHTML") if isinstance(node.get("innerHTML"), str) else "")
		if "{%" in text or "{{" in text or ACTIVE_MARKUP.search(text):
			return None
		size += len(_plain(text))
	return size


def _carries_content(block: dict) -> bool:
	# text, or values the page's data fills (bound key figures), anywhere in the block; a
	# photo alone does not need the heading above the include
	for node in _content_nodes(block):
		text = node.get("innerHTML") if isinstance(node.get("innerHTML"), str) else ""
		if node.get("dynamicValues") or "{%" in text or "{{" in text or _plain(DECORATIVE_SVG.sub("", text)):
			return True
	return False


def _shows_something(block: dict) -> bool:
	# a block whose children all went may still show its own text, media or background image
	text = block.get("innerHTML") if isinstance(block.get("innerHTML"), str) else ""
	element = str(block.get("element") or "").lower()
	return bool(text.strip()) or element in MEDIA_ELEMENTS or _has_background_image(block)


def _has_background_image(block: dict) -> bool:
	return any("url(" in json.dumps(block.get(field) or {}) for field in STYLE_FIELDS)


def _plain(text) -> str:
	return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text if isinstance(text, str) else "")).split())


def _decorative(block: dict) -> bool:
	# hidden from assistive technology: an ornament (an icon, a rule), not content
	attributes = block.get("attributes")
	return isinstance(attributes, dict) and str(attributes.get("aria-hidden", "")).lower() == "true"


def _content_nodes(block: dict):
	# the block and its children, ornaments left out
	if _decorative(block):
		return
	yield block
	for child in block.get("children") or []:
		if isinstance(child, dict):
			yield from _content_nodes(child)
