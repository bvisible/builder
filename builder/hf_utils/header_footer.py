# //// Neoffice — added file (no upstream equivalent): renders the site header and footer; THE seat of
# //// the chrome for every consumer. builder/templates/includes/header_footer/** = the Neoffice site
# //// chrome (Website Header Footer Config). First commit 5233329b 2026-02-02.
# Copyright (c) 2025, Frappe Technologies Pvt Ltd and contributors
# For license information, please see license.txt

"""
Header/Footer rendering utilities for Frappe Builder.

This module provides functions to render headers and footers from the
Website Header Footer Config DocType.
"""

import re

import frappe
from frappe import _
from frappe.utils import cstr

# //// Neoffice — the guard the two editor endpoints below carry.
from builder.hf_utils.footer_details import footer_details
from builder.shop_bridge import get_shop_bridge
from builder.site_ai.config import get_powered_by
from builder.site_menu.chrome import with_menus
from builder.translation import has_languages, localize_chrome, page_label
from builder.utils import builder_role_required

# the English strings the newsletter fields once shipped as defaults; blank, footer.html
# translates them in the visitor's language (patch blank_default_newsletter_strings)
NEWSLETTER_DEFAULTS = {"newsletter_title": "Subscribe to our newsletter", "newsletter_placeholder": "Enter your email"}


# //// Neoffice — whitelist REMOVED (was @frappe.whitelist(allow_guest=True)). This is a
# //// Jinja method (hooks.py) / in-process helper: the templates call it directly, so the
# //// decorator only opened an HTTP door. Worse, `config` is a parameter: over HTTP a
# //// caller passed a string where a Document was expected and got a 500 out of the
# //// public site. No caller anywhere in the fork reaches these over HTTP.
# //// Neoffice — a variant is served from the document cache only while the cache is as new as its
# //// row. After a site build rewrote a menu and its footer links, the pages kept the previous
# //// menu, with a footer link to a page the build had deleted and no menu in the header, until
# //// the cached document was dropped by hand (2026-09-14). One indexed read per render.
def _fresh_variant(name: str):
	doc = frappe.get_cached_doc("Website Header Footer Variant", name)
	modified = frappe.db.get_value("Website Header Footer Variant", name, "modified")
	if modified and str(doc.get("modified")) != str(modified):
		frappe.clear_document_cache("Website Header Footer Variant", name)
		doc = frappe.get_cached_doc("Website Header Footer Variant", name)
	return doc


def get_header_footer_config():
	"""Get the header/footer configuration for the current website.

	Returns None if the DocType doesn't exist or is not configured,
	allowing graceful fallback to default header/footer.
	"""
	try:
		# //// Neoffice website switch: an offline site (website_online=0, the fleet
		# //// default) has NO chrome for visitors — the login and every web page
		# //// render bare ("no website = just a login page", directive 2026-07-10).
		# //// This is THE seat of the chrome: the webshop navbar/footer overrides,
		# //// builder's webpage generator and the legacy injector all resolve their
		# //// config here. Staff (System/Website Manager) keeps the chrome so the
		# //// offline-site preview stays faithful. Keyed on the key existing in the
		# //// resolved profile dict, like every other gate.
		# //// One answer for every gate, the server-side render included: builder/website_switch.py.
		from builder.website_switch import hidden_from_visitor

		if hidden_from_visitor():
			return None

		# //// Neoffice multi-site: a resolved Website Profile with its own
		# //// variant gets it; everything else (default site, fleet instances
		# //// without profiles) falls back to the global Single.
		profile = getattr(frappe.local, "website_profile", None)
		if profile and frappe.db.exists("DocType", "Website Header Footer Variant"):
			if frappe.db.exists("Website Header Footer Variant", profile):
				# //// Neoffice — in another language of the site the chrome's texts are their translations (builder/translation.py)
				return with_menus(localize_chrome(_fresh_variant(profile)))

		# Check if the DocType exists first
		if not frappe.db.exists("DocType", "Website Header Footer Config"):
			return None
		# //// Neoffice — the header's and footer's lists come from their menus (Site Menu) where the site has them
		return with_menus(localize_chrome(frappe.get_single("Website Header Footer Config")))
	except Exception:
		# Catch any error (DoesNotExistError, SQL errors, etc.)
		return None


# //// Neoffice — whitelist REMOVED (was @frappe.whitelist(allow_guest=True)). This is a
# //// Jinja method (hooks.py) / in-process helper: the templates call it directly, so the
# //// decorator only opened an HTTP door. Worse, `config` is a parameter: over HTTP a
# //// caller passed a string where a Document was expected and got a 500 out of the
# //// public site. No caller anywhere in the fork reaches these over HTTP.
def render_header(config=None, shop_page=False) -> str:
	"""
	Render the header HTML from configuration.

	Args:
		config: WebsiteHeaderFooterConfig document or None to fetch it
		shop_page: the shop app that serves the site renders this page itself (see builder/shop_bridge.py)

	Returns:
		HTML string for the header
	"""
	if config is None:
		config = get_header_footer_config()

	if not config:
		return ""

	layout = config.get_layout_type()
	menu_position = config.get_menu_position()
	icons = config.get_visible_icons()
	# //// Neoffice — the selector's place in the icons, when the site has an additional language (builder/translation.py)
	if has_languages():
		icons = {**icons, "languages": True}
	logo = config.get_logo_data()
	cta = config.get_cta_data()
	colors = config.get_header_colors()

	# Build theme variables + header HTML
	# Theme variables are included here so ALL pages that render the header
	# (Builder pages + Webshop pages) get consistent fonts and colors
	theme_css = get_theme_css(config, shop_page=shop_page)
	# //// Neoffice — a shop app that serves the site owns the cart, the search and the account (builder/shop_bridge.py)
	shop = get_shop_bridge(shop_page=shop_page)
	header_html = frappe.render_template(
		"builder/templates/includes/header_footer/header.html",
		{
			"config": config,
			"layout": layout,
			"menu_position": menu_position,
			"icons": icons,
			"shop": shop,
			"shop_page": shop_page,
			"logo": logo,
			"cta": cta,
			"colors": colors,
			"menu_items": config.menu_items or [],
			"sticky": config.sticky_header,
			"header_style": config.get("header_style") or "Classic",
			"header_scroll": config.get("header_scroll") or "Hide going down",
			# //// Neoffice — how tall the logo stands in the header (2026-09-29): the footer's mark had a
			# //// size of its own since 2026-09-15 and the header's did not, so a client asking for a
			# //// bigger logo could only be answered in CSS. Medium is the 36px every site had.
			"logo_height": config.get("header_logo_height") or "Medium",
		}
	)
	return theme_css + header_html


# //// Neoffice — whitelist REMOVED (was @frappe.whitelist(allow_guest=True)). This is a
# //// Jinja method (hooks.py) / in-process helper: the templates call it directly, so the
# //// decorator only opened an HTTP door. Worse, `config` is a parameter: over HTTP a
# //// caller passed a string where a Document was expected and got a 500 out of the
# //// public site. No caller anywhere in the fork reaches these over HTTP.
# //// Neoffice ▼▼▼ — added (2026-09-15): the legal links of the footer's bottom bar.
# //// A site that HAS a privacy policy must let a visitor reach it from every page — that is
# //// the law, not a shop's nicety — and an e-commerce site without its terms in the footer
# //// is refused by every payment provider and every ad network. So the footer finds them
# //// itself, from the routes the pages already use, and shows them beside the copyright:
# //// nothing to configure for the common case, and a client who wants them elsewhere puts
# //// them in a footer column, where they are found already placed and not repeated below.
LEGAL_FOOTER_ROUTES = (
	# terms
	"terms", "terms-conditions", "terms-and-conditions", "cgv", "cgu",
	"conditions-generales", "conditions-generales-de-vente", "agb",
	# privacy
	"privacy", "privacy-policy", "politique-de-confidentialite", "confidentialite", "datenschutz",
	# the legal notice
	"legal", "legal-notice", "mentions-legales", "impressum",
	# a shop's shipping and returns, when the site has such a page
	"shipping", "livraison", "returns", "retours", "widerrufsrecht",
)


def _legal_pages_of_site(profile: str | None) -> list[dict]:
	"""The site's published legal pages, as {label, url}, in the order the routes are listed."""
	found: dict[str, str] = {}
	extra: dict[str, str] = {}
	# a Builder Page belongs to one site of the instance; a Web Page is instance-wide, so on a
	# multi-site instance the host's own terms would otherwise be linked at the foot of every
	# client site — a different company's document under their name
	sources = [("Builder Page", "page_title")] if profile else [("Builder Page", "page_title"), ("Web Page", "title")]
	for doctype, title_field in sources:
		if not frappe.db.exists("DocType", doctype):
			continue
		filters = {"published": 1}
		if profile and doctype == "Builder Page":
			filters["neo_website_profile"] = profile
		# //// Neoffice — the pages the site editor writes as legal ones are linked too, whatever their address
		fields = ["name", "route", title_field]
		if doctype == "Builder Page" and frappe.db.has_column(doctype, "page_nature"):
			fields.append("page_nature")
			if not profile and frappe.db.has_column(doctype, "neo_website_profile"):
				fields.append("neo_website_profile")
		try:
			rows = frappe.get_all(doctype, filters=filters, fields=fields)
		except Exception:
			continue
		for row in rows:
			route = str(row.get("route") or "").strip("/").lower()
			if route in LEGAL_FOOTER_ROUTES:
				if route not in found:
					# //// Neoffice — the legal pages' titles in the language of the request (builder/translation.py)
					found[route] = page_label(doctype, row.get("name"), row.get(title_field)) or route
			# //// Neoffice — read on the main site, another site's legal page stays on that site
			elif route and row.get("page_nature") == "Legal" and not row.get("neo_website_profile"):
				extra[route] = page_label(doctype, row.get("name"), row.get(title_field)) or route
	listed = [{"label": found[route], "url": f"/{route}"} for route in LEGAL_FOOTER_ROUTES if route in found]
	others = sorted(extra.items(), key=lambda item: item[1])
	return listed + [{"label": label, "url": f"/{route}"} for route, label in others]


def _legal_links(config, footer_columns: dict) -> list[dict]:
	"""The legal links to add under the footer, minus the ones the client already placed."""
	profile = config.get("website_profile") or getattr(frappe.local, "website_profile", None)
	placed = set()
	for links in (footer_columns or {}).values():
		for link in links or []:
			url = link.get("url") if isinstance(link, dict) else getattr(link, "url", "")
			placed.add(str(url or "").strip("/").lower())
	return [row for row in _legal_pages_of_site(profile) if row["url"].strip("/") not in placed]


def render_footer(config=None) -> str:
	"""
	Render the footer HTML from configuration.

	Args:
		config: WebsiteHeaderFooterConfig document or None to fetch it

	Returns:
		HTML string for the footer
	"""
	if config is None:
		config = get_header_footer_config()

	if not config:
		return ""

	hours_block = _opening_hours_for_footer(config) or {}  # //// Neoffice — the hours and the block that draws them
	logo = config.get_footer_logo_data() if config.show_footer_logo else None
	social_links = config.get_social_links()
	copyright_text = config.get_copyright_text()

	# Where the footer menu comes from. A site with four links does not want to
	# retype them; a site whose footer should carry legal pages the header does
	# not show needs its own set. Both are legitimate, so it is a choice.
	source = config.get("footer_menu_source") or "Custom links"
	footer_columns = {}
	if source == "Same as header":
		footer_columns[_("Menu")] = list(config.menu_items or [])
	elif source == "Custom links":
		for link in (config.footer_links or []):
			column = link.column_name or _("Links")
			if column not in footer_columns:
				footer_columns[column] = []
			footer_columns[column].append(link)

	# //// Neoffice — the runtime of the contact window (footer.html, neoffice-maintenance#3336). builder_page.py loads
	# //// it on the pages that carry a form, and the chrome is on pages that carry none, and on pages it does not render at
	# //// all (the shop's): the window brings its runtime with it, at the version its content hashes to.
	contact_form_script = None
	if config.get("contact_popup"):
		from builder.hooks import _asset_version

		contact_form_script = f"/assets/builder/js/neo_contact_form.js?v={_asset_version('js/neo_contact_form.js')}"

	return frappe.render_template(
		"builder/templates/includes/header_footer/footer.html",
		{
			"config": config,
			# //// Neoffice — contact, free hours, payment methods and VAT number (hf_utils/footer_details.py)
			"details": footer_details(config),
			"contact_form_script": contact_form_script,
			"template": config.footer_template,
			"logo": logo,
			"description": config.footer_description,
			"copyright_text": copyright_text,
			"social_links": social_links,
			"show_newsletter": config.show_newsletter,
			# //// Neoffice — the shop's opening hours in the footer. Builder only drops
			# //// the marker; the block, its styles and its data are webshop's, so a site
			# //// without webshop renders an empty div and nothing else.
			"show_opening_hours": config.get("show_opening_hours"),
			"opening_hours_display": config.get("opening_hours_display") or "Compact",
			# //// Neoffice — the hours themselves, so the footer renders without webshop's
			# //// script (which a Builder page does not load). See _opening_hours_for_footer.
			"opening_hours": hours_block.get("hours"),
			"opening_hours_template": hours_block.get("template"),
			"newsletter_title": config.newsletter_title,
			"newsletter_placeholder": config.newsletter_placeholder,
			# the product credited under the copyright line: the edition's, never a name
			# hard-coded in a template (see config.get_powered_by)
			"powered_by": get_powered_by(),
			"footer_columns": footer_columns,
			# //// Neoffice — see _legal_links above: the terms and the privacy policy, beside
			# //// the copyright, on every footer template.
			"legal_links": _legal_links(config, footer_columns),
			# //// Neoffice — how tall the mark stands in the footer (2026-09-15): a centred
			# //// footer opens on it, and it inherited the header's 36px, lost above the text.
			"logo_height": config.get("footer_logo_height") or "Medium",
			# an embed the client already has — a newsletter form, a booking
			# widget. Rendered as-is: it is their code, not ours to sanitise
			# into uselessness.
			"footer_html": config.get("footer_html") if config.get("show_footer_html") else None,
		}
	)


def _opening_hours_for_footer(config):
	"""The opening hours ready to render, {"hours", "template"}, or None.

	//// Neoffice — an app that keeps the hours itself answers first (hook `opening_hours_provider`, one function per
	//// app returning that dict or None); the webshop's hours stand otherwise.

	//// Neoffice — read on the SERVER rather than left to webshop's script. A
	//// Builder-rendered page does not carry an app's `web_include_js`, so on a
	//// Builder site `window.webshop` never exists and a marker div alone stayed
	//// empty for ever — measured on osiris: 19 webshop bundles on /store-hours,
	//// none on the home page. Rendering here makes the footer work on every page;
	//// where the script IS present (a webshop page) `data-autoload` still refreshes
	//// it every minute, so nothing is lost.

	Guarded on purpose: a bench without webshop, or a shop with no hours typed,
	must render nothing rather than break the footer of every page.
	"""
	if not config.get("show_opening_hours"):
		return None
	try:
		# //// Neoffice — the provider first
		for method in frappe.get_hooks("opening_hours_provider"):
			block = frappe.get_attr(method)()
			if block:
				return block
		if "webshop" not in frappe.get_installed_apps():
			return None
		from webshop.webshop.utils.store_hours import opening_hours

		hours = opening_hours()
		if not (hours and hours.get("configured")):
			return None
		return {"hours": hours, "template": "webshop/templates/includes/opening_hours.html"}  # //// Neoffice
	except Exception:
		frappe.log_error(
			"Footer opening hours unavailable",
			frappe.get_traceback(),
		)
		return None


def get_header_css(config=None) -> str:
	"""Get the CSS for the header component."""
	if config is None:
		config = get_header_footer_config()

	colors = config.get_header_colors() if config else {"bg": "#1a1a1a", "text": "#ffffff"}

	# //// Neoffice — the stylesheet reads the configured header height from hf_config;
	# //// without it a Builder page (webpage.html passes it) stood 76px tall while the
	# //// shop and the login stood 64px, logo and menu 6px lower on one than on the
	# //// other (a reseller site, 2026-09-10).
	return frappe.render_template(
		"builder/templates/includes/header_footer/header_styles.html",
		{"colors": colors, "hf_config": config}
	)


def get_footer_css(config=None) -> str:
	"""Get the CSS for the footer component."""
	if config is None:
		config = get_header_footer_config()

	footer_colors = config.get_footer_colors() if config else {"bg": "#ffffff", "text": "#1a1a1a"}

	return frappe.render_template(
		"builder/templates/includes/header_footer/footer_styles.html",
		{"footer_colors": footer_colors}
	)


def get_theme_css(config=None, shop_page=False) -> str:
	"""Get the CSS for theme variables injection.

	Returns CSS with :root variables compatible with WebShop. `shop_page`: a shop app renders the page (see
	builder/shop_bridge.py), so only what the bar reads is sent, not the styles of a whole Builder page.
	"""
	if config is None:
		config = get_header_footer_config()

	theme = config.get_theme_data() if config else {
		"primary_color": "#6c5ce7",
		"secondary_color": "#00b894",
		"background_color": "#ffffff",
		"text_color": "#1a1a1a",
		"heading_font": "Inter",
		"body_font": "Inter",
		"radius_style": "Subtle",
		"shadow_style": "Soft",
		"button_hover": "Darken",
		"motion_style": "Calm",
	}

	# //// Neoffice — what reads on the chrome's surface, from its luminance: a dark site's
	# //// light text was unreadable on the login card and the account form (a reseller site,
	# //// 2026-09-09), and the surface itself may be dark or light.
	surface = str((theme or {}).get("background_color") or "#ffffff").strip()
	surface_is_light = _is_light(surface)
	surface_text = "#1f272e" if surface_is_light else "#f5f5f5"
	# //// Neoffice — the chrome's two fonts from the site's own copy (SEO / GEO plan, D-10): the
	# //// template linked fonts.googleapis.com, which handed every visitor's IP address to Google.
	from builder.hosted_fonts import chrome_stylesheets

	# //// Neoffice — see the block marker above: surface_is_light passed to the template
	return frappe.render_template(
		"builder/templates/includes/header_footer/theme_variables.html",
		{
			"theme": theme,
			"shop_page": shop_page,
			# //// Neoffice — a page rendered for a preview image or a PDF links no rendered route
			# //// (neoffice-maintenance#1890): see the token stylesheet in theme_variables.html.
			"for_preview": bool(getattr(getattr(frappe.local, "request", None), "for_preview", None)),
			"font_stylesheets": chrome_stylesheets(theme),
			"surface_text": surface_text,
			"surface_is_light": surface_is_light,
			# //// Neoffice — the label colour of the primary and secondary buttons, dark or
			# //// white by contrast: white on a pale accent reads poorly (2026-09-10)
			"primary_text": _label_on((theme or {}).get("primary_color")),
			"secondary_text": _label_on((theme or {}).get("secondary_color")),
			# //// Neoffice — a link in the page's content reads on the page background:
			# //// the primary colour is the background itself on some palettes, and every
			# //// link in the copy was invisible (2026-09-10)
			"link_color": _link_colour(theme or {}),
			# //// Neoffice — the colours of the page's buttons (2026-09-13), see button_colours():
			# //// the content's primary buttons kept the raw primary and were dark on dark on a
			# //// site whose primary is its background, while the header's button had already
			# //// switched to the secondary. --btn-primary is the token frappe's own .btn-primary
			# //// reads, so the shop follows without a rule of its own.
			**button_colours(theme or {}),
		}
	)


# //// Neoffice — a link is text: it reads at 4.5:1 on the page (WCAG AA), not at the 1.8 of a
# //// button. Taken as soon as it stood out, a light green primary left every link of a shop at
# //// 2.9:1 on white ("Tout effacer" on /all-products, neoffice-maintenance#415, 2026-09-13).
LINK_MIN_CONTRAST = 4.5
LINK_SHADE_STEPS = (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9)


def _link_colour(theme: dict) -> str:
	"""The colour a link wears in the page's content: the primary when it reads on the page
	background as text (the token, so a retheme still reaches it), else the primary deepened
	towards the text colour until it does (the brand's hue kept), else the secondary likewise,
	else the text colour."""
	background = str(theme.get("background_color") or "#ffffff").strip()
	text = str(theme.get("text_color") or "").strip()
	if not _is_hex(text):
		text = "#1f272e" if _is_light(background) else "#f5f5f5"
	for colour, token in ((theme.get("primary_color"), "--primary-color"), (theme.get("secondary_color"), "--secondary-color")):
		readable = _readable_shade(colour, background, text, token, minimum=LINK_MIN_CONTRAST, steps=LINK_SHADE_STEPS)
		if readable:
			return readable[1]
	return _expand_hex(text)


def _label_on(colour: str | None) -> str:
	"""Dark or white, whichever contrasts more with the colour (white when unknown)."""
	from builder.builder.doctype.website_header_footer_config.website_header_footer_config import _contrast

	value = str(colour or "").strip()
	if not value.startswith("#"):
		return "#ffffff"
	return "#1f272e" if _contrast("#1f272e", value) >= _contrast("#ffffff", value) else "#ffffff"


# //// Neoffice — added helpers (2026-09-13): the colours of the page's buttons. One rule for
# //// the content's .u-btn--primary, the shop's buttons (through --btn-primary, the token
# //// frappe's .btn-primary reads) and, once aligned, the header's button and the generator's
# //// repair pass: the primary when it reads on the page background, a deeper shade of it when
# //// it is merely pale (a client's sage or sand stays the brand's colour on its buttons), the
# //// secondary when the primary IS the background (a dark reseller site paints its ground with
# //// it), the text colour last. The secondary button then steps back to an outline, so a hero
# //// never shows two identical filled buttons side by side.
BUTTON_MIN_CONTRAST = 1.8  # the threshold _readable_on already applies to links
GROUND_MAX_CONTRAST = 1.25  # below this a colour is the background itself, not a pale accent
SHADE_STEPS = (0.1, 0.2, 0.3, 0.4, 0.5, 0.6)


def button_colours(theme: dict) -> dict:
	"""The context of theme_variables.html for the page's buttons.

	cta_color / cta_hex / cta_text: what the primary button paints (a token when the colour is
	used as it is, so a retheme through the Design Tokens still reaches it; a hex when it had
	to be deepened), the same as a hex, and the label that reads on it. cta_source is
	"primary", "secondary" or "text"; cta_shaded says the primary was deepened.
	secondary_button / secondary_button_text: the secondary button's fill and label, or None
	when it must be an outline — the primary button already wears the secondary colour, or the
	secondary does not read on the page.
	"""
	background = str(theme.get("background_color") or "#ffffff").strip()
	text = str(theme.get("text_color") or "").strip()
	if not _is_hex(text):
		text = "#1f272e" if _is_light(background) else "#f5f5f5"
	primary = _readable_shade(theme.get("primary_color"), background, text, "--primary-color")
	secondary = _readable_shade(theme.get("secondary_color"), background, text, "--secondary-color")
	if primary:
		cta, source = primary, "primary"
	elif secondary:
		cta, source, secondary = secondary, "secondary", None
	else:
		cta, source = (_expand_hex(text), "var(--text-color)", False), "text"
	hex_value, css, shaded = cta
	return {
		"cta_color": css,
		"cta_hex": hex_value,
		"cta_text": _label_on(hex_value),
		"cta_source": source,
		"cta_shaded": shaded,
		"secondary_button": secondary[1] if secondary else None,
		"secondary_button_text": _label_on(secondary[0]) if secondary else None,
	}


def _readable_shade(colour, background: str, text: str, token: str, minimum: float = BUTTON_MIN_CONTRAST, steps=SHADE_STEPS):
	"""(hex, css, shaded) for a colour that reads on the background (`minimum`: a button's 1.8 by
	default, a link's LINK_MIN_CONTRAST): as it is — the css is then the token — or mixed step by
	step with the text colour until it does; None when it is the background itself, or cannot be
	made to read."""
	from builder.builder.doctype.website_header_footer_config.website_header_footer_config import _contrast

	value = str(colour or "").strip().lower()
	if not _is_hex(value):
		return None
	value = _expand_hex(value)
	ratio = _contrast(value, background)
	if ratio >= minimum:
		return (value, f"var({token})", False)
	if ratio < GROUND_MAX_CONTRAST:
		return None
	for weight in steps:
		mixed = _mix(value, text, weight)
		if _contrast(mixed, background) >= minimum:
			return (mixed, mixed, True)
	return None


def _is_hex(value) -> bool:
	return bool(re.fullmatch(r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})", str(value or "").strip()))


def _expand_hex(value: str) -> str:
	value = value.strip().lower()
	if len(value) == 4:
		value = "#" + "".join(ch * 2 for ch in value[1:])
	return value


def _mix(colour: str, other: str, weight: float) -> str:
	"""`colour` with `weight` (0..1) of `other`, mixed in sRGB like CSS color-mix, as #rrggbb."""
	a, b = _expand_hex(colour), _expand_hex(other)
	channels = ((int(a[i : i + 2], 16), int(b[i : i + 2], 16)) for i in (1, 3, 5))
	return "#" + "".join(f"{round(x * (1 - weight) + y * weight):02x}" for x, y in channels)


# //// Neoffice — added helper (40dc4a09 "fix(contrast): a data-bound heading is text, and
# //// frappe's cards read on a dark site"): relative luminance decides whether the chrome's
# //// surface is light or dark, so the login card and account form get a text colour that
# //// reads on it (a reseller site, 2026-09-09).
def _is_light(hex_colour: str) -> bool:
	"""Relative luminance above 0.5; a colour that is not a flat hex counts as light."""
	value = hex_colour.lstrip("#")
	if len(value) == 3:
		value = "".join(ch * 2 for ch in value)
	try:
		r, g, b = (int(value[i : i + 2], 16) / 255 for i in (0, 2, 4))
	except (ValueError, IndexError):
		return True
	return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.5


# //// Neoffice — whitelist REMOVED (was @frappe.whitelist(allow_guest=True)). This is a
# //// Jinja method (hooks.py) / in-process helper: the templates call it directly, so the
# //// decorator only opened an HTTP door. Worse, `config` is a parameter: over HTTP a
# //// caller passed a string where a Document was expected and got a 500 out of the
# //// public site. No caller anywhere in the fork reaches these over HTTP.
def render_theme_variables(config=None) -> str:
	"""Render theme CSS variables for injection into pages.

	Args:
		config: WebsiteHeaderFooterConfig document or None to fetch it

	Returns:
		HTML string with <style> tag containing CSS variables
	"""
	return get_theme_css(config)


# SVG Icons for header/footer
ICONS = {
	"search": '''<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/></svg>''',

	"user": '''<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>''',

	"wishlist": '''<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7Z"/></svg>''',

	"cart": '''<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="8" cy="21" r="1"/><circle cx="19" cy="21" r="1"/><path d="M2.05 2.05h2l2.66 12.42a2 2 0 0 0 2 1.58h9.78a2 2 0 0 0 1.95-1.57l1.65-7.43H5.12"/></svg>''',

	"menu": '''<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="4" x2="20" y1="12" y2="12"/><line x1="4" x2="20" y1="6" y2="6"/><line x1="4" x2="20" y1="18" y2="18"/></svg>''',

	"close": '''<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M18 6 6 18"/><path d="m6 6 12 12"/></svg>''',

	"facebook": '''<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M18 2h-3a5 5 0 0 0-5 5v3H7v4h3v8h4v-8h3l1-4h-4V7a1 1 0 0 1 1-1h3z"/></svg>''',

	"twitter": '''<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 4s-.7 2.1-2 3.4c1.6 10-9.4 17.3-18 11.6 2.2.1 4.4-.6 6-2C3 15.5.5 9.6 3 5c2.2 2.6 5.6 4.1 9 4-.9-4.2 4-6.6 7-3.8 1.1 0 3-1.2 3-1.2z"/></svg>''',

	"instagram": '''<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect width="20" height="20" x="2" y="2" rx="5" ry="5"/><path d="M16 11.37A4 4 0 1 1 12.63 8 4 4 0 0 1 16 11.37z"/><line x1="17.5" x2="17.51" y1="6.5" y2="6.5"/></svg>''',

	"linkedin": '''<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M16 8a6 6 0 0 1 6 6v7h-4v-7a2 2 0 0 0-2-2 2 2 0 0 0-2 2v7h-4v-7a6 6 0 0 1 6-6z"/><rect width="4" height="12" x="2" y="9"/><circle cx="4" cy="4" r="2"/></svg>''',

	"youtube": '''<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M2.5 17a24.12 24.12 0 0 1 0-10 2 2 0 0 1 1.4-1.4 49.56 49.56 0 0 1 16.2 0A2 2 0 0 1 21.5 7a24.12 24.12 0 0 1 0 10 2 2 0 0 1-1.4 1.4 49.55 49.55 0 0 1-16.2 0A2 2 0 0 1 2.5 17"/><path d="m10 15 5-3-5-3z"/></svg>''',
}


def get_icon(name: str) -> str:
	"""Get SVG icon by name."""
	return ICONS.get(name, "")


# //// Neoffice — the chrome a page previews in the editor. The canvas passes the
# //// page's Website Profile: a multi-site page previews ITS chrome (the profile's
# //// Variant), not the one resolved from the editor's host, which is the main
# //// site's for every profile page (neoffice-maintenance #284). No profile, or a
# //// profile without a Variant, keeps the host resolution.
def _editor_chrome_config(website_profile=None):
	if website_profile and frappe.db.exists("DocType", "Website Header Footer Variant"):
		if frappe.db.exists("Website Header Footer Variant", website_profile):
			return with_menus(_fresh_variant(website_profile))
	return get_header_footer_config()


# //// Neoffice — the editor writes the css of its previews into a <style> element of its own. The template's
# //// <style> tags, left in, were read as the selector of the first rule, and that rule was dropped: the :root
# //// colours of the header, so the editor drew every header without its own colours (2026-11-08).
def style_text(css: str) -> str:
	"""The CSS inside the <style> elements of a rendered template, for a caller that writes it into its own <style>."""
	blocks = re.findall(r"<style\b[^>]*>(.*?)</style\s*>", css or "", flags=re.S | re.I)
	return "\n".join(blocks) if blocks else (css or "")


@frappe.whitelist()
# //// Neoffice — allow_guest dropped + builder role required. BuilderCanvas.vue calls
# //// this from the editor, so the door stays; nobody outside the editor needs it.
@builder_role_required()
def get_editor_header_html(website_profile=None):
	"""Get header HTML with styles for the Builder editor preview.

	Returns a dict with:
	- html: The header HTML
	- css: The header CSS styles
	- configured: Whether the config is set up
	"""
	config = _editor_chrome_config(website_profile)
	if not config or not config.header_layout:
		return {"configured": False, "html": "", "css": ""}

	html = render_header(config)
	css = style_text(get_header_css(config))  # //// Neoffice — bare CSS, see style_text

	return {
		"configured": True,
		"html": html,
		"css": css,
	}


@frappe.whitelist()
# //// Neoffice — allow_guest dropped + builder role required (see above).
@builder_role_required()
def get_editor_footer_html(website_profile=None):
	"""Get footer HTML with styles for the Builder editor preview.

	Returns a dict with:
	- html: The footer HTML
	- css: The footer CSS styles
	- configured: Whether the config is set up
	"""
	config = _editor_chrome_config(website_profile)
	if not config or not config.footer_template:
		return {"configured": False, "html": "", "css": ""}

	html = render_footer(config)
	# //// Neoffice — bare CSS (see style_text), and the colours of the site being edited: without the config the
	# //// footer took the colours of the site the editor was opened on, the main site for a secondary one
	css = style_text(get_footer_css(config))

	return {
		"configured": True,
		"html": html,
		"css": css,
	}


# //// Neoffice — added: the top-of-page band of the open page for the editor, drawn between the header
# //// and footer previews so the page is designed with the band a visitor will see above it (2026-09-14,
# //// "le top page doit être très visible dans le builder").
@frappe.whitelist()
@builder_role_required()
def get_editor_page_header_html(page=None, website_profile=None):
	"""The band a visitor sees above `page`, for the editor. It is drawn whatever the page's first
	section is: the editor hides it itself while the live page opens on its own h1. The breadcrumb's
	JSON-LD and the floating header's spacer are left out: neither is seen in a preview."""
	import re

	from builder.page_header import render_builder_page_header

	if not page or not frappe.db.exists("Builder Page", page):
		return {"configured": False, "html": ""}
	doc = frappe.get_doc("Builder Page", page)
	profile = website_profile or doc.get("neo_website_profile")
	view = frappe._dict(
		route=doc.route,
		page_title=doc.page_title,
		meta_description=doc.meta_description,
		page_header_subtitle=doc.get("page_header_subtitle"),
		blocks=doc.draft_blocks or doc.blocks,
	)
	# the band reads the chrome of the page's own site, not of the editor's host (see #284)
	previous = (getattr(frappe.local, "website_profile", None), getattr(frappe.local, "website_profile_doc", None))
	try:
		if profile and frappe.db.exists("Website Profile", profile):
			frappe.local.website_profile = profile
			frappe.local.website_profile_doc = frappe.get_cached_doc("Website Profile", profile)
		html = render_builder_page_header(view, own_top=False) or ""
	finally:
		frappe.local.website_profile, frappe.local.website_profile_doc = previous
	html = re.sub(r'<script type="application/ld\+json">.*?</script>', "", html, flags=re.S)
	html = re.sub(r'<style>\.site-header__spacer.*?</style>\s*<div class="site-header__spacer[^"]*"[^>]*></div>', "", html, flags=re.S)
	return {"configured": bool(html.strip()), "html": html}


# The whole-page chrome, as Jinja methods. api.py exposes the same thing as
# whitelisted endpoints; these are what a template calls — the Builder page
# generator, and the Web Templates frappe's base.html renders on every other
# web page.

def render_site_header(is_template_page=False, standalone=False, shop_page=False) -> str:
	"""The site header.

	`standalone` is for pages Builder does not render — the blog, a portal
	page. Two of the header presets deliberately pull the page up underneath
	themselves, because a generated page opens on a hero built to sit under
	the bar. A frappe web page has no hero, so its first line would land
	behind the header; these pages get a spacer instead.

	`shop_page` is for the shop app's own pages (its theme renders them): the bar then leaves the shop's
	scripts alone, they are on the page already.
	"""
	if is_template_page:
		return ""
	config = get_header_footer_config()
	if not config or not config.header_layout:
		return ""

	html = get_header_css(config) + render_header(config, shop_page=shop_page)
	if standalone and (config.get("header_style") or "Classic") in ("Floating", "Transparent"):
		html += '<div class="site-header__spacer" aria-hidden="true"></div>'
	return html


def render_site_footer(is_template_page=False) -> str:
	if is_template_page:
		return ""
	config = get_header_footer_config()
	if not config or not config.footer_template:
		return ""
	return get_footer_css(config) + render_footer(config)
