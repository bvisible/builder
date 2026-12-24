# //// Neoffice — added file (no upstream equivalent): the site chrome Single: header, footer, menu,
# //// theme tokens. Neoffice DocType, no upstream counterpart. First commit 5233329b 2026-02-02.
# Copyright (c) 2025, Frappe Technologies Pvt Ltd and contributors
# For license information, please see license.txt

from typing import ClassVar

import frappe
from frappe import _
from frappe.model.document import Document

from builder.site_menu.migrate import follow_flat_lists, move_chrome
from builder.site_menu.tree import tree


# //// Neoffice — colour arithmetic for get_header_colors (see there).
def _luminance(hex_colour: str) -> float:
	"""Relative luminance of a #rgb or #rrggbb colour, 0 (black) to 1 (white); 0.5 when unreadable."""
	value = (hex_colour or "").strip().lstrip("#")
	if len(value) == 3:
		value = "".join(c * 2 for c in value)
	if len(value) != 6:
		return 0.5
	try:
		channels = [int(value[i : i + 2], 16) / 255 for i in (0, 2, 4)]
	except ValueError:
		return 0.5
	linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
	return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast(a: str, b: str) -> float:
	la, lb = _luminance(a), _luminance(b)
	return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def _readable_on(background: str, candidates: list) -> str:
	"""The first candidate that stands out from the background (contrast 1.8 or more), else the last one."""
	usable = [c for c in candidates if c]
	for colour in usable:
		if _contrast(colour, background) >= 1.8:
			return colour
	return usable[-1]


# //// Neoffice — the audience choices of the header's button and cart, as data-audience values
# //// (get_cta_audience); "Automatic" is decided per site.
AUDIENCES = {"Everyone": "everyone", "Visitors only": "visitors", "Signed-in users only": "signed-in"}


class WebsiteHeaderFooterConfig(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		from builder.builder.doctype.website_footer_link.website_footer_link import WebsiteFooterLink
		from builder.builder.doctype.website_menu_item.website_menu_item import WebsiteMenuItem

		cart_audience: DF.Literal["Automatic", "Everyone", "Signed-in users only"]
		copyright_text: DF.Data | None
		cta_audience: DF.Literal["Automatic", "Everyone", "Visitors only", "Signed-in users only"]
		cta_shape: DF.Literal["Rounded", "Pill", "Square"]
		cta_size: DF.Literal["Medium", "Small"]
		cta_style: DF.Literal["Primary", "Secondary", "Outline"]
		cta_text: DF.Data | None
		cta_url: DF.Data | None
		facebook_url: DF.Data | None
		header_border: DF.Literal["None", "Subtle"]
		header_height: DF.Literal["Standard", "Slim", "Tall"]
		header_bg_color: DF.Color | None
		header_text_color: DF.Color | None
		footer_description: DF.SmallText | None
		footer_hours_text: DF.SmallText | None
		footer_links: DF.Table[WebsiteFooterLink]
		footer_logo_image: DF.AttachImage | None
		footer_logo_text: DF.Data | None
		footer_logo_type: DF.Literal["Text", "Image", "Same as Header"]
		footer_payment_image: DF.AttachImage | None
		footer_template: DF.Literal["Minimal", "Standard", "Extended"]
		header_layout: DF.Literal[
			"Logo | Menu Center | Icons", "Logo | Menu Right | Icons", "Menu Left | Logo Center | Icons"
		]
		instagram_url: DF.Data | None
		linkedin_url: DF.Data | None
		logo_image: DF.AttachImage | None
		logo_text: DF.Data | None
		logo_type: DF.Literal["Text", "Image"]
		menu_items: DF.Table[WebsiteMenuItem]
		newsletter_placeholder: DF.Data | None
		newsletter_title: DF.Data | None
		pinterest_url: DF.Data | None
		search_band_color: DF.Color | None
		search_type: DF.Literal[
			"None", "Icon (overlay)", "Search Bar (inline)", "Search Bar (full width bottom)"
		]
		show_cart: DF.Check
		show_cta: DF.Check
		show_footer_contact: DF.Check
		show_footer_logo: DF.Check
		show_newsletter: DF.Check
		show_social_links: DF.Check
		show_user: DF.Check
		show_wishlist: DF.Check
		sticky_header: DF.Check
		twitter_url: DF.Data | None
		vat_number: DF.Data | None
		youtube_url: DF.Data | None
	# end: auto-generated types

	def validate(self):
		pass

	def on_update(self):
		"""Clear website cache when header/footer config changes."""
		# //// Neoffice — what a save writes in the flat lists becomes the site's menus, before the top bar is copied
		self.follow_flat_lists()
		if not getattr(self, "_syncing", False):
			self._sync_menu_to_website_settings()
		if not self.flags.skip_token_sync:
			self.sync_tokens()
		self.clear_website_cache()

	# //// Neoffice — the site's menus (Site Menu) follow the flat lists the generator and the chat still write
	def follow_flat_lists(self):
		if before := self.get_doc_before_save():
			follow_flat_lists(self, before)
		else:
			# a site made now, with flat lists and no menu: it gets its menus here, not when the editor opens
			move_chrome(self)

	def _sync_menu_to_website_settings(self):
		"""Sync menu_items to Website Settings top_bar_items for client editing."""
		try:
			ws = frappe.get_doc("Website Settings")
			ws.flags._syncing = True
			ws.top_bar_items = []
			# //// Neoffice — the site's header menu (Site Menu) when it has one, else the flat list
			items = tree(self.header_menu) if self.get("header_menu") else (self.menu_items or [])
			for item in items:
				ws.append(
					"top_bar_items",
					{
						"label": item.label,
						"url": item.url,
						"open_in_new_tab": item.get("open_in_new_tab", 0),
					},
				)
			ws.save(ignore_permissions=True)
		except Exception:
			# Non-critical: don't break config save if sync fails
			frappe.log_error("Menu sync to Website Settings failed", frappe.get_traceback())

	def clear_website_cache(self):
		"""Clear all website-related cache to reflect header/footer changes."""
		# Clear full website cache
		frappe.clear_cache()

		# Clear Redis cache for website pages
		frappe.cache().delete_keys("website_page")
		frappe.cache().delete_keys("page_context")
		frappe.cache().delete_keys("website_route_rules")
		frappe.cache().delete_keys("builder_page")

		# Clear Jinja template cache
		if hasattr(frappe.local, "jenv") and frappe.local.jenv:
			frappe.local.jenv.cache.clear()

		# Clear website generator cache
		frappe.cache().delete_value("website_generator_routes")
		frappe.cache().delete_value("website_pages")

		frappe.msgprint(_("Website cache cleared. Refresh your pages to see changes."), alert=True)

	def get_layout_type(self) -> str:
		"""Get the layout type (A or B) based on header_layout.

		- Layout A: Logo on left (center or right menu)
		- Layout B: Logo in center (menu on left)
		"""
		if self.header_layout == "Menu Left | Logo Center | Icons":
			return "B"
		return "A"

	def get_menu_position(self) -> str:
		"""Get menu position based on header_layout."""
		if self.header_layout == "Menu Left | Logo Center | Icons":
			return "left"
		if self.header_layout == "Logo | Menu Right | Icons":
			return "right"
		return "center"

	def get_search_config(self) -> dict:
		"""Get search configuration based on search_type."""
		search_type = self.search_type or "None"

		return {
			"enabled": search_type != "None",
			"icon": search_type == "Icon (overlay)",
			"bar": search_type == "Search Bar (inline)",
			"bar_full": search_type == "Search Bar (full width bottom)",
		}

	# Header icons whose component calls into the shop. Rendered on a bench
	# without it, they raise at render time and take the whole page with them —
	# the same failure as a Jinja include from an app that is not there.
	# //// Neoffice — "user" left this list (24.12.2026): a customer signs in to their orders and invoices on a site with no
	# //// shop too, and user_header.html reads the visitor from Frappe's own cookies there.
	SHOP_ICONS = ("wishlist", "cart", "search_bar", "search_bar_full")

	def get_visible_icons(self) -> dict:
		"""Which icons the header shows — minus the ones this bench cannot serve.

		The choice is the owner's; whether it is possible is the server's. A
		site generated as e-commerce asks for a cart even on a bench with no
		shop, and the honest answer is to leave it out rather than to break
		every page that renders a header.
		"""
		search_config = self.get_search_config()

		icons = {
			"search": search_config["icon"],
			"search_bar": search_config["bar"],
			"search_bar_full": search_config["bar_full"],
			"user": self.show_user,
			"wishlist": self.show_wishlist,
			"cart": self.show_cart,
			# //// Neoffice — who sees the cart: "everyone" or "signed-in" (get_cart_audience)
			"cart_audience": self.get_cart_audience(),
		}

		try:
			shop_available = "webshop" in set(frappe.get_installed_apps())
		except Exception:
			shop_available = True
		# //// Neoffice — a shop app that serves the site answers for the shop icons in the webshop's place
		# //// (builder/shop_bridge.py); asked as a shop's own page, which skips what only a visitor off it needs.
		if not shop_available:
			from builder.shop_bridge import get_shop_bridge

			shop_available = bool(get_shop_bridge(shop_page=True))

		if not shop_available:
			for key in self.SHOP_ICONS:
				icons[key] = 0
			# the plain search icon opens an overlay that also searches products
			icons["search"] = 0

		return icons

	def get_header_colors(self) -> dict:
		"""Get header color configuration.

		//// Neoffice — the CTA wears the primary colour, and the primary of a dark site
		//// is often the header background itself: the button melted into the bar and
		//// its hover, a ghost in the primary colour, vanished (a reseller site, 2026-09-10).
		//// A CTA colour that does not stand out from the header falls back to the
		//// secondary colour, then to the header text; the label takes the colour that
		//// reads on the button, not always white (a pale primary made it unreadable).
		"""
		bg = self.header_bg_color or "#1a1a1a"
		text = self.header_text_color or "#ffffff"
		cta_bg = _readable_on(
			bg,
			[getattr(self, "primary_color", None) or "#6366f1", getattr(self, "secondary_color", None), text],
		)
		return {
			"bg": bg,
			"text": text,
			# //// Neoffice — the band of the full width search bar, when the site gives it a colour (header_styles.html)
			"search_band": getattr(self, "search_band_color", None) or "",
			"cta_bg": cta_bg,
			# the label colour that reads best on the button: dark on pink or on a pale
			# header text, white on indigo
			"cta_text": "#1f272e"
			if _contrast("#1f272e", cta_bg) >= _contrast("#ffffff", cta_bg)
			else "#ffffff",
		}

	def get_footer_colors(self) -> dict:
		"""Get footer color configuration. Defaults to header colors."""
		return {
			"bg": getattr(self, "footer_bg_color", None) or self.header_bg_color or "#ffffff",
			"text": getattr(self, "footer_text_color", None) or self.header_text_color or "#1a1a1a",
		}

	def get_logo_data(self) -> dict:
		"""Get logo configuration. Uses default logo if none attached."""
		# Neoffice ships its own identity in neoffice_theme — the same place the
		# published-page favicon already comes from. A client site with no logo
		# of its own must not fall back to the framework's.
		DEFAULT_LOGO = "/assets/neoffice_theme/images/neoffice_logo.svg"
		return {
			"type": self.logo_type,
			"text": self.logo_text or "My Site",
			# //// Neoffice — the client's own logo (the stable path provisioning fills, builder.branding) comes
			# //// before Neoffice's: a site whose chrome had no logo picked wore Neoffice's mark in its header
			# //// while the business's logo sat in the ERP (2026-11-17).
			"image": _versioned(self.logo_image) or _client_logo() or DEFAULT_LOGO,
		}

	def get_footer_logo_data(self) -> dict:
		"""Get footer logo configuration. Uses default logo if none attached."""
		# Neoffice ships its own identity in neoffice_theme — the same place the
		# published-page favicon already comes from. A client site with no logo
		# of its own must not fall back to the framework's.
		DEFAULT_LOGO = "/assets/neoffice_theme/images/neoffice_logo.svg"
		if self.footer_logo_type == "Same as Header":
			return self.get_logo_data()
		return {
			"type": self.footer_logo_type,
			"text": self.footer_logo_text or "My Site",
			# //// Neoffice — same order as the header's: see get_logo_data.
			"image": _versioned(self.footer_logo_image) or _client_logo() or DEFAULT_LOGO,
		}

	def get_cta_data(self) -> dict | None:
		"""Get CTA button configuration."""
		if not self.show_cta:
			return None
		return {
			"text": self.cta_text,
			"url": self.cta_url,
			"style": self.cta_style,
			# //// Neoffice — who sees it: "everyone", "visitors" or "signed-in" (get_cta_audience)
			"audience": self.get_cta_audience(),
		}

	# //// Neoffice ▼▼▼ — who sees the header's button and its cart (2026-09-14): a signed-in reseller
	# //// still had "request an account" in the bar, and no cart on a B2B site whose cart is theirs.
	# //// A page is cached for every visitor alike, so the header carries the audience as
	# //// data-audience (macros.html) and the browser applies it (the is-signed-in class, header.html).
	ACCOUNT_PATHS = ("/login", "/signup", "/sign-up", "/register")

	def get_cta_audience(self) -> str:
		"""everyone, visitors or signed-in. Automatic keeps a button that leads to signing in, signing
		up or requesting an account for visitors: once they are signed in it has nothing to offer."""
		choice = self.get("cta_audience") or "Automatic"
		if choice in AUDIENCES:
			return AUDIENCES[choice]
		return "visitors" if self.leads_to_an_account(self.cta_url) else "everyone"

	def leads_to_an_account(self, url: str | None) -> bool:
		"""Whether a link opens the sign-in, the sign-up or the professional account request."""
		from urllib.parse import urlparse

		parsed = urlparse((url or "").strip())
		if parsed.netloc:
			return False
		paths = set(self.ACCOUNT_PATHS)
		try:
			from builder.site_ai.nora.site_builder import ACCOUNT_REQUEST_ROUTE

			paths.add(ACCOUNT_REQUEST_ROUTE)
		except Exception:
			pass
		path = (parsed.path or "").rstrip("/").lower()
		return path in paths or parsed.fragment.lower() in ("signup", "sign-up", "register")

	def get_cart_audience(self) -> str:
		"""everyone or signed-in. Automatic keeps the cart for signed-in visitors on a B2B site, where
		a visitor browses the catalogue and signs in to order."""
		choice = self.get("cart_audience") or "Automatic"
		if choice in AUDIENCES:
			return AUDIENCES[choice]
		return "signed-in" if self.is_b2b_site() else "everyone"

	def is_b2b_site(self) -> bool:
		"""Whether the site this chrome dresses is business-to-business: its kind, or its sign-in gate."""
		profile = self.get("website_profile") or getattr(frappe.local, "website_profile", None)
		if not profile:
			return False
		try:
			kind, gated = frappe.db.get_value("Website Profile", profile, ["site_kind", "b2b_only"]) or (
				None,
				0,
			)
		except Exception:
			return False
		return kind == "B2B" or bool(gated)

	# //// Neoffice ▲▲▲

	def get_social_links(self) -> list[dict]:
		"""Get social media links."""
		if not self.show_social_links:
			return []

		links = []
		social_platforms = [
			("facebook", self.facebook_url, "Facebook"),
			("twitter", self.twitter_url, "Twitter"),
			("instagram", self.instagram_url, "Instagram"),
			("linkedin", self.linkedin_url, "LinkedIn"),
			("youtube", self.youtube_url, "YouTube"),
			# //// Neoffice — the shop's footer showed a Pinterest page; the site footer has to as well
			("pinterest", self.pinterest_url, "Pinterest"),
		]

		for platform, url, label in social_platforms:
			if url:
				links.append(
					{
						"platform": platform,
						"url": url,
						"label": label,
					}
				)

		return links

	#: what the doctype seeds the field with — recognising it lets us translate
	#: a line nobody actually chose, without touching one someone rewrote
	DEFAULT_COPYRIGHT = "© {year} {site_name}. All rights reserved."

	def get_copyright_text(self) -> str:
		"""The copyright line, with the site's own name in it.

		It used to read `frappe.local.site`, which is the bench identifier — a
		generated club site announced "© 2026 unpress16.localhost". The brand
		the owner set in the chrome is the right answer; the bench host is only
		a last resort.
		"""
		import datetime

		text = (self.copyright_text or "").strip()
		if not text or text == self.DEFAULT_COPYRIGHT:
			text = _("© {year} {site_name}. All rights reserved.")

		site_name = (
			(self.get("footer_logo_text") or "").strip()
			or (self.get("logo_text") or "").strip()
			or (frappe.db.get_single_value("Website Settings", "app_name") or "").strip()
			or frappe.local.site
			or "Website"
		)
		# //// Neoffice — the line is typed by the site's owner: str.format would fail on any other brace, and the whole
		# //// site with it. Only the two words the line offers are replaced.
		return text.replace("{year}", str(datetime.datetime.now().year)).replace("{site_name}", site_name)

	# theme field -> token key: the six values the AI site build mints as Builder Tokens
	TOKEN_FIELDS: ClassVar[dict[str, str]] = {
		"primary_color": "primary",
		"secondary_color": "secondary",
		"background_color": "background",
		"text_color": "text",
		"heading_font": "font-heading",
		"body_font": "font-body",
	}

	def sync_tokens(self) -> int:
		"""Push the theme's colours and fonts into the site's Builder Tokens when the
		site has them (token_prefix set by the AI build). The chrome and the pages
		read the tokens (theme_variables.html aliases them), so the Theme pane keeps
		being the place a site owner edits colours while the tokens stay the source
		at render time. Returns the number of tokens updated."""
		prefix = getattr(self, "token_prefix", None)
		if not prefix or not frappe.db.exists("DocType", "Builder Token"):
			return 0
		# only the fields this save changed: a token edited in the Design Tokens must not
		# be overwritten by a save that touched something else (the hook in
		# builder.hf_utils.tokens keeps the fields equal to the tokens, but the pane may
		# hold values read before that edit)
		before = self.get_doc_before_save() if not self.is_new() else None
		updated = 0
		for field, key in self.TOKEN_FIELDS.items():
			value = (getattr(self, field, None) or "").strip()
			name = f"{prefix}-{key}"
			if not value or value.startswith("var(") or not frappe.db.exists("Builder Token", name):
				continue
			if before is not None and (before.get(field) or "").strip() == value:
				continue
			if frappe.db.get_value("Builder Token", name, "value") == value:
				continue
			token = frappe.get_doc("Builder Token", name)
			token.value = value
			token.save(ignore_permissions=True)  # a full save so the rendered-CSS cache is busted
			updated += 1
		return updated

	def get_theme_data(self) -> dict:
		"""Get theme configuration for CSS variables injection.

		Returns a dict with all theme values compatible with WebShop CSS variables.
		"""
		return {
			"primary_color": getattr(self, "primary_color", None) or "#6c5ce7",
			"secondary_color": getattr(self, "secondary_color", None) or "#00b894",
			"background_color": getattr(self, "background_color", None) or "#ffffff",
			"text_color": getattr(self, "text_color", None) or "#1a1a1a",
			"heading_font": getattr(self, "heading_font", None) or "Inter",
			"body_font": getattr(self, "body_font", None) or "Inter",
			# design system — one source for corners, elevation, motion and
			# hover, read by the chrome and by every generated block
			"radius_style": getattr(self, "radius_style", None) or "Subtle",
			"shadow_style": getattr(self, "shadow_style", None) or "Soft",
			"button_hover": getattr(self, "button_hover", None) or "Darken",
			"motion_style": getattr(self, "motion_style", None) or "Calm",
			# when the AI site build minted Builder Tokens for this site, the chrome's
			# variables alias them (var(--<prefix>-primary, <hex>)) so editing a token
			# rethemes the chrome too; the hex stays as the fallback
			"token_prefix": getattr(self, "token_prefix", None) or "",
		}


def get_header_footer_config() -> "WebsiteHeaderFooterConfig":
	"""Get the Website Header Footer Config singleton."""
	return frappe.get_single("Website Header Footer Config")


def _client_logo() -> str | None:
	"""The logo of the business itself: the file at the stable logo path (builder.branding), which provisioning fills
	for each client, or None when there is no such file (or an empty one). Only this path: what the framework or the
	ERP keeps elsewhere is not necessarily the business's, nor a file a public page may show."""
	import os

	from builder.branding import LOGO_PATH, logo_disk_path

	try:
		if os.path.getsize(logo_disk_path()) <= 0:
			return None
	except Exception:
		# a header must never fail to render over a logo lookup (no site folder, an unreadable file): Neoffice's mark
		return None
	return _versioned(LOGO_PATH)


def _versioned(url: str | None) -> str | None:
	"""Append the content version to the stable logo path.

	The path never changes so a fleet can reference it everywhere; without a
	token every visitor would keep the previous logo out of their cache.
	"""
	from builder.branding import is_site_logo, logo_version

	# //// Neoffice — a second site's logo file changes under its own name too (builder.branding.site_logo_path)
	if not is_site_logo(url):
		return url
	version = logo_version(url)
	return f"{url}?v={version}" if version else url
