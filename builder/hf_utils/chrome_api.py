# //// Neoffice — added file (no upstream equivalent): the chrome API behind Settings > Theme; ported
# //// from unpress_core so both editions stay interchangeable.
# //// builder/templates/includes/header_footer/** = the Neoffice site chrome (Website Header Footer
# //// Config). First commit 050b8aa3 2026-07-30.
# Chrome (header/footer/theme) API for the builder Settings > Theme tab.
#
# Ported from Unpress (unpress_core/hf_utils/chrome_api.py) — same public
# fieldnames, same curated field set, so a site's chrome stays interchangeable
# between the two editions.
#
# #//// Neoffice multi-site: unlike the Unpress single-site Studio, the chrome
# #//// here resolves per Website Profile. Reads mirror header_footer.py exactly
# #//// (variant only when it already exists — a GET must never create one and
# #//// silently divert a profile away from the Single); writes bootstrap the
# #//// variant from the Single, like api._get_site_chrome_config.
import json

import frappe

from builder.hf_utils.footer_details import OWN_TO_THE_SITE
from builder.site_menu.chrome import own_menus

CHROME_ROLES = ("System Manager", "Website Manager")

SIMPLE_FIELDS = (
	# header
	"header_layout",
	"header_style",
	"sticky_header",
	"header_scroll",
	"header_height",
	"header_bg_color",
	"header_text_color",
	"logo_type",
	"logo_text",
	"logo_image",
	# //// Neoffice — how tall the logo stands in the header (see header_styles.html)
	"header_logo_height",
	"show_cta",
	"cta_text",
	"cta_url",
	"cta_style",
	# //// Neoffice — who sees the header's button and its cart (website_header_footer_config.get_cta_audience)
	"cta_audience",
	"search_type",
	# //// Neoffice — the colour of the full width search bar (see header_styles.html)
	"search_band_color",
	"show_user",
	"show_wishlist",
	"show_cart",
	"cart_audience",
	# footer
	"footer_template",
	"footer_menu_source",
	# The band: a preset and a fill, plus what the fills need. The single
	# `page_header_style` these replace was still listed here after the doctype
	# had dropped it — so the Theme read a field that no longer existed and
	# showed two empty selects over values that were sitting in the database.
	"page_header_template",
	"page_header_component",
	"page_header_background",
	"page_header_bg_color",
	"page_header_image",
	"page_header_excluded_routes",
	"show_breadcrumbs",
	# //// Neoffice — which side of the title the trail sits on (page_header.BELOW_TITLE)
	"breadcrumb_position",
	"blog_layout",
	"blog_post_layout",
	"blog_allow_comments",
	"blog_show_author",
	"show_footer_html",
	"footer_html",
	"footer_bg_color",
	"footer_text_color",
	"show_footer_logo",
	# //// Neoffice — how tall the mark stands in the footer (see footer_styles.html)
	"footer_logo_height",
	# //// Neoffice — what the site publishes about itself when it is not the company (api.site_identity)
	"business_name",
	"business_address",
	"business_phone",
	"business_email",
	"business_website",
	"footer_description",
	"copyright_text",
	# //// Neoffice — the cookie and privacy notice (data_notice.html), set by the site generator
	"show_data_notice",
	"show_social_links",
	"facebook_url",
	"twitter_url",
	"instagram_url",
	"linkedin_url",
	"youtube_url",
	"pinterest_url",
	"show_newsletter",
	"newsletter_title",
	# //// Neoffice — the newsletter window (footer.html, 2026-09-29)
	"newsletter_popup",
	"newsletter_popup_title",
	"newsletter_popup_text",
	"newsletter_popup_consent",
	"newsletter_popup_success",
	"newsletter_popup_delay",
	# //// Neoffice — the contact window (footer.html, neoffice-maintenance#3336)
	"contact_popup",
	"contact_popup_title",
	"contact_popup_text",
	"contact_popup_success",
	# //// Neoffice — the footer's opening-hours block (webshop provides the block itself)
	"show_opening_hours",
	"opening_hours_display",
	# design system
	"radius_style",
	"shadow_style",
	"button_hover",
	"motion_style",
	# theme
	"primary_color",
	"secondary_color",
	"background_color",
	"text_color",
	"heading_font",
	"body_font",
)

# Select fields whose options the UI needs
OPTION_FIELDS = (
	"opening_hours_display",
	"header_scroll",
	"radius_style",
	"shadow_style",
	"button_hover",
	"motion_style",
	"header_layout",
	"header_style",
	"header_height",
	"logo_type",
	"cta_style",
	"cta_audience",
	"cart_audience",
	"breadcrumb_position",
	"search_type",
	"footer_template",
	"footer_menu_source",
	"page_header_template",
	"page_header_background",
	"blog_layout",
	"blog_post_layout",
	"heading_font",
	"body_font",
)


def _active_profile(profile: str | None = None) -> str | None:
	"""The Website Profile this request edits — explicit wins, else the one
	resolved from the Host by neoffice_theme's before_request hook."""
	return profile or getattr(frappe.local, "website_profile", None)


def _read_doc(profile: str | None = None):
	"""Resolve the chrome doc for reading. Never creates anything."""
	frappe.only_for(CHROME_ROLES)
	profile = _active_profile(profile)
	if profile and frappe.db.exists("DocType", "Website Header Footer Variant"):
		if frappe.db.exists("Website Header Footer Variant", profile):
			return frappe.get_doc("Website Header Footer Variant", profile)
	return frappe.get_single("Website Header Footer Config")


def _write_doc(profile: str | None = None):
	"""Resolve the chrome doc for writing, bootstrapping the profile's variant
	from the Single on first edit (same contract as api._get_site_chrome_config,
	inlined to keep hf_utils free of an import back into builder.api)."""
	frappe.only_for(CHROME_ROLES)
	profile = _active_profile(profile)
	if profile and frappe.db.exists("DocType", "Website Header Footer Variant"):
		if not frappe.db.exists("Website Header Footer Variant", profile):
			single = frappe.get_single("Website Header Footer Config")
			variant = frappe.new_doc("Website Header Footer Variant")
			for f in variant.meta.fields:
				if f.fieldtype in (
					"Section Break",
					"Column Break",
					"Tab Break",
					"HTML",
					"Table",
					"Table MultiSelect",
				):
					continue
				if f.fieldname == "website_profile":
					continue
				# //// Neoffice — another business's VAT number, hours and payment methods on a new site are worse than none
				if f.fieldname in OWN_TO_THE_SITE:
					continue
				try:
					variant.set(f.fieldname, single.get(f.fieldname))
				except Exception:
					pass
			variant.website_profile = profile
			# //// Neoffice — the tables are skipped above: without this the new site started with no menu at all
			own_menus(variant, single)
			variant.insert(ignore_permissions=True)
			frappe.db.commit()
		return frappe.get_doc("Website Header Footer Variant", profile)
	return frappe.get_single("Website Header Footer Config")


@frappe.whitelist()
def get_chrome_settings(profile: str | None = None) -> dict:
	doc = _read_doc(profile)
	meta = frappe.get_meta(doc.doctype)

	settings = {field: doc.get(field) for field in SIMPLE_FIELDS}
	settings["footer_links"] = [
		{
			"column_name": row.column_name,
			"label": row.label,
			"url": row.url,
			"is_external": row.is_external,
			"open_in_new_tab": row.open_in_new_tab,
		}
		for row in (doc.footer_links or [])
	]
	settings["menu_items"] = [
		{"label": row.label, "url": row.url, "open_in_new_tab": row.open_in_new_tab}
		for row in (doc.menu_items or [])
	]

	options = {}
	for field in OPTION_FIELDS:
		df = meta.get_field(field)
		options[field] = [opt for opt in (df.options or "").split("\n") if opt] if df else []
	settings["_options"] = options
	# echo the resolved profile back so the UI writes to the same doc it read
	settings["_profile"] = _active_profile(profile)
	return settings


@frappe.whitelist()
def update_chrome_settings(settings: str | dict, profile: str | None = None) -> dict:
	if isinstance(settings, str):
		settings = json.loads(settings)

	doc = _write_doc(profile)
	for field in SIMPLE_FIELDS:
		if field in settings:
			doc.set(field, settings[field])

	if "footer_links" in settings:
		doc.set("footer_links", [])
		for row in settings["footer_links"] or []:
			label = (row.get("label") or "").strip()
			url = (row.get("url") or "").strip()
			if label and url:
				doc.append(
					"footer_links",
					{
						"column_name": (row.get("column_name") or "").strip(),
						"label": label,
						"url": url,
						# derived, not asked: nobody wants to tick "external"
						# after pasting an https:// address
						"is_external": 1 if url.startswith(("http://", "https://")) else 0,
						"open_in_new_tab": 1 if row.get("open_in_new_tab") else 0,
					},
				)

	if "menu_items" in settings:
		doc.set("menu_items", [])
		for item in settings["menu_items"] or []:
			label = (item.get("label") or "").strip()
			url = (item.get("url") or "").strip()
			if label and url:
				doc.append(
					"menu_items",
					{
						"label": label,
						"url": url,
						"open_in_new_tab": 1 if item.get("open_in_new_tab") else 0,
					},
				)

	# on_update clears the website cache (and, on the Single only, syncs the
	# menu into Website Settings)
	doc.save()
	return {"ok": True}


# //// Neoffice — the top page designed in the Builder (page_header.render_component_band, 2026-09-14): the
# //// components a site can take as its band, and one to start from, opened in the canvas by the Theme screen.
@frappe.whitelist()
def list_page_header_components() -> list[dict]:
	"""The components a site can take as its top page (not tied to one page), newest first."""
	frappe.has_permission("Builder Component", "read", throw=True)
	return frappe.get_all(
		"Builder Component",
		fields=["name", "component_name"],
		filters={"for_web_page": ["is", "not set"]},
		order_by="modified desc",
		limit=100,
	)


@frappe.whitelist()
def create_page_header_component(profile: str | None = None) -> dict:
	"""A top page to start from: the page's trail, title and subtitle bound to the band's data, in the
	site's tokens. It becomes the site's band (template "Builder") and is returned for the editor."""
	frappe.has_permission("Builder Component", "create", throw=True)
	from builder.page_header import default_band_block

	doc = _write_doc(profile)
	block = default_band_block((doc.get("token_prefix") or "").strip())
	label = frappe._("Top page")
	if doc.doctype == "Website Header Footer Variant":
		label = f"{label} · {doc.name}"
	component = frappe.get_doc(
		{
			"doctype": "Builder Component",
			"component_id": f"top-page-{frappe.generate_hash(length=8)}",
			"component_name": label,
			"block": json.dumps(block),
		}
	).insert()
	doc.page_header_template = "Builder"
	doc.page_header_component = component.name
	doc.save()
	return {"component": component.name, "component_name": component.component_name}

