# //// Neoffice — added file (no upstream equivalent): the shop that serves the site, as the header sees it
# //// (2026-12-15). The header's cart, search and account were written for the webshop; a shop app that
# //// replaces it registers one function under the `shop_chrome_bridge` hook and the header leads to that
# //// shop's own windows and pages instead. First commit 2026-12-15.
"""The bridge between the site header and the shop app that serves the site.

A shop app registers, in its hooks.py:

    shop_chrome_bridge = "<app>.<module>.get_bridge"

The function takes `shop_page` (True when the shop renders the page itself, so its scripts are already
loaded) and returns None while the shop does not serve the site, or a dict:

    name           the shop, for the script
    cart_url       where a visitor off the shop's pages goes for the cart
    search_url     the same for the search
    login_url      the same for the sign-in; `?redirect-to=` carries the page to come back to
    account_url    "My account" in the menu of a signed-in visitor
    orders_url     "My orders"
    wishlist_url   the wishlist, a guest being asked to sign in first
    head_html      what a page that is not the shop's must load so its cart can be read (the shop's SDK)
    cart_closed    true when the shop refuses its cart to this reader (a shop for businesses, a visitor)

On the shop's own pages the script opens the shop's windows (events `open-cart`, `open-search`, `open-auth`);
elsewhere it goes to the URLs above.
"""

import frappe

HOOK = "shop_chrome_bridge"


def get_shop_bridge(shop_page=False) -> dict | None:
	"""The bridge of the shop app that serves the site, None when there is none or it cannot answer."""
	for path in frappe.get_hooks(HOOK) or []:
		try:
			bridge = frappe.get_attr(path)(shop_page=shop_page)
		except Exception:
			# A shop that cannot answer leaves the header as it was: a broken bar takes every page with it.
			frappe.log_error("Shop chrome bridge failed", frappe.get_traceback())
			return None
		if bridge:
			return bridge
	return None
