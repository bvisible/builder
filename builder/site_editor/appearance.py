# //// Neoffice — added file (no upstream equivalent): what the site editor's Appearance screen reads and saves.
"""The brand of a site: logo, colours, fonts, corners, social addresses. These are fields of the header and footer
configuration, which pages and shop both read; only the ones named here are written."""

import re

import frappe
from frappe import _

from builder import branding
from builder.hosted_fonts import chrome_stylesheets
from builder.site_editor.footer import options
from builder.site_editor.menus import site_config
from builder.site_editor.permissions import only_for_editors
from builder.site_menu.link_types import safe_address

COLOURS = (
	"primary_color",
	"secondary_color",
	"background_color",
	"text_color",
	"header_bg_color",
	"header_text_color",
	"footer_bg_color",
	"footer_text_color",
)
CHOICES = ("heading_font", "body_font", "radius_style")
SOCIALS = ("facebook_url", "instagram_url", "linkedin_url", "youtube_url", "twitter_url", "pinterest_url")
# a colour is printed inside a page's <style> block: nothing but a colour may be kept
COLOUR = re.compile(r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})")


@frappe.whitelist(methods=["POST"])
def read(profile: str | None = None) -> dict:
	only_for_editors()
	config = site_config(profile)
	return {
		**{field: config.get(field) or "" for field in COLOURS + CHOICES + SOCIALS},
		"choices": {field: options(config, field) for field in CHOICES},
		"logo": logo(config),
		"font_stylesheets": chrome_stylesheets(config),
		"site_name": config.get("logo_text")
		or frappe.db.get_single_value("Website Settings", "app_name")
		or "",
	}


@frappe.whitelist(methods=["POST"])
def save(values: dict | str, profile: str | None = None) -> None:
	only_for_editors()
	values = frappe.parse_json(values)
	config = site_config(profile)
	for field in COLOURS + CHOICES + SOCIALS:
		if field not in values:
			continue
		value = (values[field] or "").strip()
		if field in COLOURS and value and not COLOUR.fullmatch(value):
			frappe.throw(_("A colour is written like #2f4a3a."))
		if field in CHOICES and value not in options(config, field):
			frappe.throw(_("This choice does not exist."))
		if (
			field in SOCIALS
			and value
			# the screen sends every field back: an address left as it was is not judged again
			and value != (config.get(field) or "").strip()
			and not (value.startswith(("https://", "http://")) and safe_address(value))
		):
			frappe.throw(_("A social network address starts with https://."))
		config.set(field, value)
	config.save(ignore_permissions=True)


@frappe.whitelist(methods=["POST"])
def set_logo(file_url: str, profile: str | None = None) -> dict:
	"""Give a site the uploaded picture as its logo."""
	only_for_editors()
	# the logo is public: a private file is never copied there, whoever asks
	if not (file_url or "").startswith("/files/"):
		frappe.throw(_("Upload the logo as a public file."))
	branding.apply_logo(file_url, profile)
	return logo(site_config(profile))


@frappe.whitelist(methods=["POST"])
def fonts(heading_font: str, body_font: str) -> list:
	"""The stylesheets of two fonts not saved yet, from the site's own copy, for the preview."""
	only_for_editors()
	config = frappe.get_single("Website Header Footer Config")
	if heading_font not in options(config, "heading_font") or body_font not in options(config, "body_font"):
		frappe.throw(_("This choice does not exist."))
	return chrome_stylesheets({"heading_font": heading_font, "body_font": body_font})


def logo(config) -> dict:
	"""The logo the site shows: its address, or nothing when it has none."""
	data = config.get_logo_data()
	return {"url": data.get("image") if data.get("type") == "Image" else "", "text": data.get("text") or ""}
