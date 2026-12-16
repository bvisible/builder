# //// Neoffice — added file (no upstream equivalent).
"""The one address of the site editor, /site-editor/<tab>/<element>: the desk, Nora or an e-mail link to it, and each
person is sent to the editor they can open, in Builder or in an app that hosts it too (hook `site_editor_address`)."""

from urllib.parse import quote

import frappe

from builder.utils import get_builder_path

ADDRESS = "/site-editor"
HOSTS_HOOK = "site_editor_address"


def builds_pages() -> bool:
	return bool(frappe.has_permission("Builder Page", "write"))


def other_hosts() -> list[str]:
	return frappe.get_hooks(HOSTS_HOOK)


def with_place(base: str, place: str) -> str:
	place = quote(place.strip("/"), safe="/")
	return f"{base}/{place}" if place else base


def editor_address(place: str) -> str:
	"""Builder for who builds pages; else the last app that hosts the editor."""
	if not builds_pages() and (hosts := other_hosts()):
		return with_place(hosts[-1], place)
	return with_place(f"/{get_builder_path()}/dashboard/site", place)
