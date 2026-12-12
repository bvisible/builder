# //// Neoffice — added file (no upstream equivalent): our editor extension, not the editor, registers what Neoffice adds to it.
"""Turn on the site key `builder_neoffice_plugin` on every site that has this app (Jérémy, 2026-12-12: everywhere, at the
clients as on the test instance, by the update).

Off, the editor registers what Neoffice adds to it (the marked line of each registry); on, our editor extension
(`builder/neoffice_editor`, turned on by turn_on_the_neoffice_editor_extension) registers it. Where the extension does
not run although the key is on (it failed to load or to install, its row was not ready), the editor registers the same
items itself (frontend/src/utils/neofficeExtensionGuard.ts): the key never takes a Neoffice tool away.

A site that already says something about the key keeps it: an explicit 0 is a decision, and the way back.
"""

import frappe
from frappe.installer import update_site_config

from builder.site_ai.editor_extension import KEY


def execute():
	if frappe.conf.get(KEY) is not None:
		return
	update_site_config(KEY, 1)
