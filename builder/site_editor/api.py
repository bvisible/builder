# //// Neoffice — added file (no upstream equivalent).
"""The site editor's calls. `boot` gives a host, Builder or the shop, what it needs to mount the editor."""

import hashlib
from pathlib import Path

import frappe
from frappe.translate import get_translations_from_apps, get_user_translations

from builder.site_editor.permissions import only_for_editors
from builder.www._builder import desk_words

BUNDLE_URL = "/assets/builder/site_editor/site-editor.js"


def bundle_path() -> Path:
	return Path(frappe.get_app_path("builder", "public", "site_editor", "site-editor.js"))


def asset_url() -> str | None:
	"""The built editor, addressed by its content: a browser keeps /assets for a year."""
	path = bundle_path()
	if not path.is_file():
		return None
	return f"{BUNDLE_URL}?v={hashlib.md5(path.read_bytes(), usedforsecurity=False).hexdigest()[:10]}"


def editor_messages(lang: str) -> dict:
	"""The editor's strings: Builder's catalog, the desk's words for those it leaves to the desk, then the user's
	own, in the order of /builder's boot."""
	messages = {**desk_words(lang), **get_translations_from_apps(lang, ["builder"])}
	messages.update(get_user_translations(lang) or {})
	return messages


@frappe.whitelist()
def boot() -> dict:
	only_for_editors()
	lang = frappe.local.lang
	return {
		"lang": lang,
		"messages": editor_messages(lang),
		"asset_url": asset_url(),
		# the editor posts its changes itself: it takes the token from here, in either host
		"csrf_token": frappe.sessions.get_csrf_token(),
	}
