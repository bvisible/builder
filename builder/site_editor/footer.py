# //// Neoffice — added file (no upstream equivalent): what the site editor's Footer screen reads and saves.
"""The footer of a site for the editor: its columns are a menu (see menus.py), the rest are a few fields of the
header and footer configuration. Only the fields named here are written."""

import frappe
from frappe import _
from frappe.utils import validate_email_address, validate_phone_number

from builder.hf_utils.footer_details import HOURS_LIMIT, VAT_LIMIT, public_image
from builder.hf_utils.header_footer import _legal_pages_of_site
from builder.site_editor.menus import site_config
from builder.site_editor.permissions import only_for_editors
from builder.site_menu import migrate, plain_text

TEXTS = ("footer_description", "copyright_text")
# what the footer says besides its links. The contact is the one the site publishes about itself (its site graph, its
# contact window), so the screen writes those same fields and no copy of them
DETAILS = ("business_phone", "business_email", "business_address", "footer_hours_text", "vat_number")
LIMITS = {"footer_hours_text": HOURS_LIMIT, "vat_number": VAT_LIMIT}
SWITCHES = ("show_social_links", "show_opening_hours", "show_footer_contact")
CHOICES = ("footer_template", "footer_menu_source")


@frappe.whitelist(methods=["POST"])
def read(profile: str | None = None) -> dict:
	"""The footer of the site, with a menu to hold its columns: made from the flat links it has, or empty."""
	only_for_editors()
	migrate.move_chrome(site_config(profile))
	config = site_config(profile)
	if not config.get("footer_menu"):
		menu = frappe.get_doc(
			{
				"doctype": "Site Menu",
				"title": "Pied de page",
				"website_profile": None if config.meta.issingle else config.name,
			}
		).insert(ignore_permissions=True)
		config.db_set("footer_menu", menu.name, update_modified=False)

	return {
		"menu": config.get("footer_menu"),
		**{field: config.get(field) or "" for field in TEXTS + CHOICES + DETAILS},
		"footer_payment_image": config.get("footer_payment_image") or "",
		**{field: 1 if config.get(field) else 0 for field in SWITCHES},
		"choices": {field: options(config, field) for field in CHOICES},
		"site_name": config.get("logo_text")
		or frappe.db.get_single_value("Website Settings", "app_name")
		or "",
		"legal": _legal_pages_of_site(None if config.meta.issingle else config.name),
	}


@frappe.whitelist(methods=["POST"])
def save(values: dict | str, profile: str | None = None) -> None:
	only_for_editors()
	values = frappe.parse_json(values)
	config = site_config(profile)
	for field in TEXTS:
		if field in values:
			config.set(field, (values[field] or "").strip())
	for field in DETAILS:
		if field in values:
			config.set(field, detail(field, values[field]))
	if "footer_payment_image" in values:
		address = (values["footer_payment_image"] or "").strip()
		if address and not public_image(address):
			frappe.throw(_("Upload the picture as a public file."))
		config.set("footer_payment_image", address)
	for field in SWITCHES:
		if field in values:
			config.set(field, 1 if frappe.utils.cint(values[field]) else 0)
	for field in CHOICES:
		if field in values:
			if values[field] not in options(config, field):
				frappe.throw(_("This choice does not exist."))
			config.set(field, values[field])
	config.save(ignore_permissions=True)


def detail(field: str, value) -> str:
	"""A detail as the footer prints it: text without markup, within its limit, in the shape its field has."""
	text = plain_text(str(value or ""))
	# the business fields are 140 characters long in the database
	limit = LIMITS.get(field, 140)
	if len(text) > limit:
		frappe.throw(_("This text is too long: {0} characters at most.").format(limit))
	if field == "business_email" and text and not validate_email_address(text):
		frappe.throw(_("This e-mail address is not valid."))
	if field == "business_phone" and text and not validate_phone_number(text):
		frappe.throw(_("This phone number is not valid."))
	return text


def options(config, field: str) -> list:
	return [option for option in (config.meta.get_field(field).options or "").split("\n") if option]
