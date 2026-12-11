# //// Neoffice — added file (no upstream equivalent): our editor extension, its key and its lock.
"""Our editor extension (`builder/neoffice_editor`, manifest name `neoffice/editor`).

Upstream 1.40 lets an app ship editor plugins through the `builder_plugins` hook; an
app plugin's row is created turned off. What Neoffice adds to the editor moves into
this extension one group at a time (Obsidian:
Neoffice/Builder/Projet-Builder-v15/64-Plan-Nos-Ajouts-De-L-Editeur-En-Extension-Builder-2026-12-11).

- `turn_on()`: the patch `turn_on_the_neoffice_editor_extension` enables the row at migrate.
- `keep_on`: a System Manager or a Website Manager could turn it off in Settings → Plugins, and
  the Neoffice tools would leave the editor with it (Jérémy, 2026-12-11: it does not turn off).
- `is_on()`: the site key `builder_neoffice_plugin`, off by default. Off, the editor registers our
  items itself, as before; on, the editor steps aside and the extension registers them. A plugin
  that fails to load is skipped without a word, so the key goes on where the extension was seen
  working, and the editor's own path goes once it is on everywhere.
"""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import cint

PLUGIN = "neoffice/editor"
FOLDER = "neoffice_editor"
KEY = "builder_neoffice_plugin"


def is_on() -> bool:
	"""Whether the extension, not the editor, registers our items on this site."""
	return bool(cint(frappe.conf.get(KEY)))


def turn_on() -> str | None:
	"""Sync the app plugins and enable ours. Returns the row's name, or None when the hook names no such plugin."""
	from builder.plugins.access import INSTALLATION_DOCTYPE, find_installation
	from builder.plugins.app_plugins import sync_app_plugins

	sync_app_plugins()
	name = find_installation(PLUGIN)
	if name:
		frappe.db.set_value(INSTALLATION_DOCTYPE, name, "enabled", 1)
	return name


def keep_on(doc, method=None):
	"""`validate` of Builder Plugin: our row may be created off (the sync does that), never turned off."""
	if doc.get("plugin") != PLUGIN or doc.is_new() or cint(doc.get("enabled")):
		return
	# the sync turns off a dev server's row that it takes over (AppPlugin.sync), and the update turns it back on
	if doc.get("source") != "App" or doc.has_value_changed("source"):
		return
	if not doc.has_value_changed("enabled"):
		return
	frappe.throw(_("The Neoffice extension stays on: the editor needs it."))
