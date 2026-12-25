# //// Neoffice — added file (no upstream equivalent): what a page the look refused needs to come back whole.
"""A page the visual check refuses is not published: it stays out of the menu, and the links to it go to the home, or they would be
dead (site_builder, 2026-09-17). The person then publishes it as it is, or finishes it in the editor. Nothing put those two things
back: the page went live, out of the menu, and the home's own card for it led to the home (2026-12-25).

`close` notes on the held page what it did. `reopen` undoes it the first time the page goes live, whatever button did it
(BuilderPage.on_update)."""

import json
import re

import frappe
from frappe import _

HOME = "/"
NOTE = "held_by_build"


def bare(url) -> str:
	"""The key a route is compared by; the home answers to three spellings."""
	path = re.sub(r"[?#].*$", "", str(url or "")).strip("/").lower()
	return "" if path in ("home", "index") else path


def close(held: list[dict], created: list[dict], shown: list[dict], write) -> dict[str, int]:
	"""Send to the home the links the `shown` pages have to the `held` ones, and note on each held page which links they were and which
	pages come before it. `write(page, blocks, script)` stores a page. Returns the links moved, by page title."""
	from builder.site_ai.logging import ai_log
	from builder.site_ai.nora.buttons import repoint_links
	from builder.site_ai.nora.site_builder import stored_page

	links: dict[str, list] = {h["name"]: [] for h in held}
	moved: dict[str, int] = {}
	for page in shown:
		try:
			blocks, script = stored_page(page["name"])
			for h in held:
				taken: list[dict] = []
				if repoint_links(blocks, [h["route"]], HOME, taken):
					links[h["name"]] += [{"page": page["name"], **link} for link in taken]
					moved[page["title"]] = moved.get(page["title"], 0) + len(taken)
			if page["title"] in moved:
				write(page, blocks, script)
		except Exception as e:
			ai_log("warning", "Links to a held page not repointed", page=page["title"], error=str(e)[:160])
	order = [p["name"] for p in created]
	for h in held:
		try:
			earlier = read(frappe.db.get_value("Builder Page", h["name"], NOTE))
			before = [bare(p["route"]) for p in created[: order.index(h["name"])]] if h["name"] in order else []
			note = {"before": before, "links": earlier.get("links", []) + links[h["name"]]}
			frappe.db.set_value("Builder Page", h["name"], NOTE, json.dumps(note), update_modified=False)
		except Exception as e:
			ai_log("warning", "Held page not noted", page=h["title"], error=str(e)[:160])
	return moved


def read(value) -> dict:
	try:
		note = json.loads(value or "{}")
	except ValueError:
		return {}
	return note if isinstance(note, dict) else {}


def reopen(page) -> bool:
	"""The page goes live: its links are its own again, and it takes its place in the menu and the footer. A failure is logged and never
	stops the publication. Returns whether something was put back."""
	note = read(page.get(NOTE))
	# first, so that nothing below comes back here
	page.db_set(NOTE, None, update_modified=False)
	if not note:
		return False
	try:
		links = give_links_back(note.get("links") or [], page.route)
		listed = enter_the_chrome(page, set(note.get("before") or []))
	except Exception:
		frappe.log_error("A page held by the site build did not take its place", frappe.get_traceback())
		return False
	if links or listed:
		from frappe.website.utils import clear_cache

		clear_cache()
	return bool(links or listed)


def give_links_back(links: list[dict], route: str) -> int:
	from builder.api import _blocks_fingerprint
	from builder.utils import compact_json

	by_page: dict[str, dict] = {}
	for link in links:
		by_page.setdefault(link["page"], {})[link["block"]] = link["href"]
	given = 0
	for name, wanted in by_page.items():
		row = frappe.db.get_value("Builder Page", name, ["blocks", "draft_blocks", "ai_blocks_hash"], as_dict=True)
		if not row:
			continue
		values = {}
		for field in ("blocks", "draft_blocks"):
			blocks = json.loads(row.get(field) or "[]")
			count = put_back(blocks if isinstance(blocks, list) else [blocks], wanted, route)
			if count:
				values[field] = compact_json(blocks)
				given += count
		if not values:
			continue
		# a page nobody touched since the build still reads as untouched (classify_existing_pages)
		if row.ai_blocks_hash and row.ai_blocks_hash == _blocks_fingerprint(row.draft_blocks or row.blocks):
			after = {**row, **values}
			values["ai_blocks_hash"] = _blocks_fingerprint(after["draft_blocks"] or after["blocks"])
		frappe.db.set_value("Builder Page", name, values)
	return given


def put_back(blocks: list, wanted: dict, route: str) -> int:
	"""Each block of `wanted` that still leads to the home leads to `route` again, with the fragment it had. A link the person has
	changed since is left alone."""
	count = 0
	for node in blocks:
		if not isinstance(node, dict):
			continue
		attrs = node.get("attributes")
		if node.get("blockId") in wanted and isinstance(attrs, dict) and attrs.get("href") == HOME:
			attrs["href"] = "/" + str(route or "").strip("/") + re.sub(r"^[^?#]*", "", wanted[node["blockId"]])
			count += 1
		count += put_back(node.get("children") or [], wanted, route)
	return count


def enter_the_chrome(page, before: set[str]) -> bool:
	from builder.api import _get_site_chrome_config
	from builder.site_ai.nora.site_builder import _is_legal_route, menu_pages

	url = "/" + str(page.route or "").strip("/")
	if _is_legal_route(url):
		return False
	config = _get_site_chrome_config(page.get("neo_website_profile"))
	row = {"label": page.page_title, "url": url, "is_external": False, "open_in_new_tab": False}
	listed = False
	if menu_pages([{"title": page.page_title, "route": url}], config.get("cta_url") or ""):
		listed = insert(config, "menu_items", dict(row), before)
	column = next((r.column_name for r in config.get("footer_links") or [] if r.column_name), None)
	listed = insert(config, "footer_links", {"column_name": column or _("Navigation", lang=page.get("language")), **row}, before) or listed
	if listed:
		config.save(ignore_permissions=True)
	return listed


def insert(config, table: str, row: dict, before: set[str]) -> bool:
	"""`row` after the last entry that comes before it; at the end of a menu that has none of them any more."""
	rows = config.get(table) or []
	if any(bare(r.url) == bare(row["url"]) for r in rows):
		return False
	place = max((i for i, r in enumerate(rows, 1) if bare(r.url) in before), default=len(rows) if before - {""} else 0)
	config.append(table, row)
	rows = config.get(table)
	rows.insert(place, rows.pop())
	for i, r in enumerate(rows, 1):
		r.idx = i
	return True
