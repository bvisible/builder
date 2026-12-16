# //// Neoffice — added file (no upstream equivalent).
"""Who may use the site editor: the managers of the site, and the roles other apps name in the hook
`site_editor_roles` (the shop adds its administrator)."""

import frappe
from frappe import _

ROLES_HOOK = "site_editor_roles"
BUILDER_ROLES = ("System Manager", "Website Manager")


def editor_roles() -> set[str]:
	return set(BUILDER_ROLES) | set(frappe.get_hooks(ROLES_HOOK))


def only_for_editors() -> None:
	if not editor_roles() & set(frappe.get_roles()):
		frappe.throw(_("You are not allowed to edit the site."), frappe.PermissionError)
