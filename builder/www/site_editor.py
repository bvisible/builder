# //// Neoffice — added file (no upstream equivalent): /site-editor/… , see builder/site_editor/address.py.
import frappe

from builder.site_editor.address import ADDRESS, editor_address, with_place
from builder.site_editor.permissions import only_for_editors

no_cache = 1


def get_context(context):
	place = frappe.form_dict.get("app_path") or ""
	if frappe.session.user == "Guest":
		target = f"/login?redirect-to={with_place(ADDRESS, place)}"
	else:
		only_for_editors()
		target = editor_address(place)
	frappe.local.flags.redirect_location = target
	raise frappe.Redirect
