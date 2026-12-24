# //// Neoffice — added file (no upstream equivalent): the `update_website_context` hook that points
# //// frappe's base.html at the site's own header and footer on every page Builder does not render.
# //// 2026-12-23: the legacy site chrome that used to live here (the navbar and footer components of a site
# //// migrated from another CMS, plus its CSS stack, behind the site_config key `builder_legacy_site_chrome`)
# //// is removed. The key was set on a single site and switched off on 2026-11-08, and the helper it asked
# //// of the webshop app (`get_builder_page_content`) leaves with that app. A site whose key is still set
# //// now gets what every other site gets.
"""The site's own chrome on pages Builder does not render."""

import frappe


def inject_site_chrome(context):
	"""``update_website_context`` hook: point frappe's base.html at the site's own header and footer."""
	_inject_config_chrome(context)


# ---------------------------------------------------------------------------
# The config-driven chrome on pages Builder does not render
# ---------------------------------------------------------------------------
#
# A Builder page calls render_site_header/render_site_footer from its own
# template. Every other web page — the blog, a portal page, login — goes
# through frappe's base.html, which renders `navbar_template` / `footer_template`
# and knows nothing about us. Without this, installing the blog plugin gives a
# /blog that looks like a different website: no menu, no logo, no footer.
#
# Two Web Templates carry the call (see setup.ensure_web_chrome_templates); the
# hook just points base.html at them.

NAVBAR_TEMPLATE = "Site Header"
FOOTER_TEMPLATE = "Site Footer"


def _inject_config_chrome(context):
	"""Point frappe's base.html at the site's own header and footer."""
	# A site that never configured the chrome keeps frappe's default navbar —
	# this must not redecorate benches that do not use the subsystem.
	try:
		from builder.hf_utils.header_footer import get_header_footer_config

		config = get_header_footer_config()
	except Exception:
		return
	if not config or not config.get("header_layout"):
		return

	# The page header renders inside a Web Template, which has its own scope and
	# cannot see this dict. Stash it where render_page_header can find it.
	frappe.local.page_header_context = context
	# //// Neoffice — added hook `page_header_off` (24.12.2026): an app whose page prints its own title says so here. Its own
	# //// update_website_context runs after this one when the app is installed after the Builder, too late for the trail below.
	if any(frappe.get_attr(method)(context) for method in frappe.get_hooks("page_header_off")):
		context["show_page_header"] = False
	# its breadcrumb trail goes into <head>: inside the Site Header web template the JSON-LD
	# <script> is hoisted without its type (page_header.render_page_header). A Builder page
	# draws its own band, trail included, from webpage.html.
	if getattr(context.get("doc"), "doctype", None) != "Builder Page":
		try:
			from builder.page_header import breadcrumb_ld

			trail = breadcrumb_ld(context)
		except Exception:
			trail = ""
		if trail:
			context["head_include"] = (context.get("head_include") or "") + trail
		# //// Neoffice — one trail per page (2026-09-14): when the band draws the breadcrumb, the page's
		# //// own (the shop's templates/includes/breadcrumbs.html, frappe's) stays out of the markup. The
		# //// shop only hid it under the band, and its microdata doubled the band's trail for the search
		# //// engines. Both includes already honour no_breadcrumbs.
		# //// ...and when it prints the page's title, band_prints_title tells the page's own template,
		# //// which may then write its heading as something other than a second h1 (the shop's product
		# //// page hid its h1 under the band, and kept it in the markup).
		try:
			from builder.page_header import band_draws

			drawn = band_draws(context)
			if drawn["trail"]:
				context["no_breadcrumbs"] = 1
			if drawn["title"]:
				context["band_prints_title"] = 1
		except Exception:
			pass

	# An explicit choice by the page wins: the Builder's own generator template
	# renders the chrome itself, and portal pages may set their own.
	if not context.get("navbar_template") and frappe.db.exists("Web Template", NAVBAR_TEMPLATE):
		context["navbar_template"] = NAVBAR_TEMPLATE
	if not context.get("footer_template") and frappe.db.exists("Web Template", FOOTER_TEMPLATE):
		context["footer_template"] = FOOTER_TEMPLATE
