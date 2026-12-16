# //// Neoffice — added file (no upstream equivalent).
"""The site editor's calls. `boot` gives a host, Builder or the shop, what it needs to mount the editor."""

import hashlib
from pathlib import Path

import frappe
from frappe.translate import get_translations_from_apps, get_user_translations

from builder.site_editor.permissions import only_for_editors
from builder.www._builder import cockpit_catalogs, desk_words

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
	"""The editor's strings, as /builder's boot builds them: the desk's words for what Builder leaves to the desk,
	the catalogs /builder carries (frappe, the theme, Builder), then the user's own."""
	# the same catalogs as /builder: with Builder's alone, a word frappe or the theme translates (« See the site »,
	# « Online ») was in neither half, since `desk_words` leaves those to these catalogs
	messages = {**desk_words(lang), **get_translations_from_apps(lang, cockpit_catalogs())}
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
