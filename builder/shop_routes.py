# //// Neoffice — added file (no upstream equivalent): where the shop of this site lists its products.
"""The address the menus, the buttons and the pages Nora writes send a visitor to for "the shop": the webshop's
`/all-products`, or the `catalogue_url` the shop app that serves the site gives the header bridge (shop_bridge.py)."""

import frappe

from builder.shop_bridge import get_shop_bridge

WEBSHOP_LISTING = "/all-products"


def get_listing_route() -> str:
	"""The shop's products list, as a path with its slash; the webshop's when no shop app says otherwise."""
	bridge = get_shop_bridge(shop_page=True) or {}
	return bridge.get("catalogue_url") or WEBSHOP_LISTING


def leads_to_no_shop(url: str | None) -> bool:
	"""Whether an address of the site is the shop's products list while no shop serves the site, and no page of its own has
	that address: what leads there would open a page that does not exist."""
	path = (url or "").split("?")[0].split("#")[0].strip("/")
	if path != WEBSHOP_LISTING.strip("/") or has_shop():
		return False
	return not frappe.db.exists("Builder Page", {"route": path, "published": 1})


def has_shop() -> bool:
	"""Whether a shop serves this site: the webshop is installed, or a shop app answers for the header."""
	try:
		if "webshop" in frappe.get_installed_apps():
			return True
	except Exception:
		pass
	return bool(get_shop_bridge(shop_page=True))
