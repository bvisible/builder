app_name = "builder"
app_title = "Frappe Builder"
app_publisher = "Frappe Technologies Pvt Ltd"
app_description = "An easier way to build web pages for your needs!"
app_email = "suraj@frappe.io"
app_license = "MIT"

# Includes in <head>
# ------------------
# include js, css files in header of desk.html
# app_include_css = "/assets/builder/css/builder.css"
app_include_js = "/assets/builder/js/builder.js"

export_python_type_annotations = True
require_type_annotated_api_methods = True

# include js, css files in header of web template
# web_include_css = "/assets/builder/css/builder.css"
# web_include_js = "/assets/builder/js/builder.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "builder/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# //// Neoffice — upstream points Web Page at Builder (web_page.js). Ours adds Website Settings,
# //// with the hint that the menu and theme live in Website Header Footer Config.
doctype_js = {
	"Web Page": "public/js/web_page.js",
	"Website Settings": "public/js/website_settings.js",
}
doctype_list_js = {"Web Page": "public/js/web_page_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "/p/home"

# website user home page (by Role)

# Generators
# ----------

# automatically create page for each record of this doctype
website_generators = ["Builder Page"]

# //// Neoffice — what an entry of a site menu can point at (builder/site_menu/link_types.py). An app adds or replaces
# //// kinds with the same hook.
site_menu_link_types = ["builder.site_menu.link_types.builder_kinds"]

# Jinja
# ----------

# add methods and filters to jinja environment
jinja = {
	"methods": [
		# //// Neoffice — the site-chrome and page-header renderers, exposed to Jinja so any web
		# //// template (ours, the blog's, webshop's) can draw the same header/footer.
		"builder.hf_utils.header_footer.render_header",
		"builder.hf_utils.header_footer.render_footer",
		"builder.hf_utils.header_footer.get_header_footer_config",
		"builder.hf_utils.header_footer.render_site_header",
		# //// Neoffice — the block of a sales terms page written by the site editor shows the ERP's record.
		"builder.site_editor.sales_terms.neo_sales_terms_html",
		"builder.hf_utils.header_footer.render_site_footer",
		"builder.page_header.render_page_header",
		# //// Neoffice — the shop's products list, for the links its includes draw (templates/includes/header_footer)
		"builder.shop_routes.get_listing_route",
		"builder.page_header.render_builder_page_header",
		# //// Neoffice — the band after a navigation the page draws itself (templates/generators/webpage.html, #2115)
		"builder.page_header.place_page_band",
		"builder.builder.doctype.builder_component.builder_component.get_component_data",
		# //// Neoffice — the address the map include falls back to, and the point it draws (templates/includes/google_map.html)
		"builder.api.site_map_address",
		"builder.osm_map.geocode_address",
		# //// Neoffice — the privacy policy to link and whether the site shows the cookie notice (templates/includes/data_notice.html)
		"builder.site_legal.site_legal",
		# //// Neoffice — the definition of a Site Form, read at every display by templates/includes/site_form.html
		"builder.site_forms.site_form_definition",
	],
	"filters": [
		"builder.utils.combine",
		"builder.utils.hash",
		"builder.utils.to_safe_json",
	],
}

# Installation
# ------------

# before_install = "builder.install.before_install"
after_install = "builder.install.after_install"
after_migrate = "builder.install.after_migrate"
after_app_install = "builder.install.after_app_install"

# //// Neoffice — added block: update_website_context (the site's own chrome + the blog wearing the
# //// site design), before_request (a disabled plugin serves no route), the content-hashed
# //// web_include_css, and the Builder Shortcode fixtures. None of it exists upstream.
# Website
# -------

# //// Neoffice — points frappe's base.html at the site's own header and footer (builder/overrides/site_chrome.py).
# //// The legacy chrome that sat behind the site_config key builder_legacy_site_chrome is removed (2026-12-23).
update_website_context = [
	"builder.overrides.site_chrome.inject_site_chrome",
	# the blog wears the site's design: our templates, chosen after the app's
	"builder.blog_chrome.apply",
	# //// Neoffice — every page of a site names the same icon, one Google reads (site_icon.py)
	"builder.site_icon.apply",
]
# A disabled plugin does not serve its public routes.
before_request = ["builder.plugins.route_guard"]
# The site's tokens dressing the markup other apps' web views emit (the blog's
# cards, its article page). Scoped to selectors we do not own.
# Cache-busted by content hash, the same trick the logo uses: /assets is served
# with a long max-age, so without this a visitor keeps yesterday's stylesheet
# after a deploy and the site looks half-updated. Computed at import, so a
# restart after deploying picks up the new hash.
def _asset_version(relative_path: str) -> str:
	import hashlib
	import os

	full = os.path.join(os.path.dirname(__file__), "public", relative_path)
	try:
		with open(full, "rb") as handle:
			return hashlib.md5(handle.read()).hexdigest()[:8]
	except OSError:
		return "0"


web_include_css = f"/assets/builder/css/web_pages.css?v={_asset_version('css/web_pages.css')}"

# Fixtures
# --------
# //// Neoffice — the `fixtures` export of the Builder Shortcode registry is gone (2026-10-20). The registry is no longer
# //// a file somebody exports: it is written on each site from `website_components` (components.sync_registry, run by
# //// install and migrate), so an export of it would only create a second definition of what a page can carry.

# Uninstallation
# ------------

before_uninstall = "builder.install.before_uninstall"
# after_uninstall = "builder.uninstall.after_uninstall"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "builder.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# "Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# "Event": "frappe.desk.doctype.event.event.has_permission",
# }

# //// Neoffice — on a managed instance the AI providers (and the host's key they carry) are the host's:
# //// a Website Manager holds write on the doctype, so the doctype alone does not keep a client out.
has_permission = {
	"Builder AI Provider": "builder.site_ai.capabilities.ai_provider_permission",
}

user_invitation = {
	"allowed_roles": {
		"System Manager": ["Website Manager"],
		"Website Manager": ["Website Manager"],
	},
	"after_accept": ["builder.user_invitation.after_accept"],
}

# DocType Class
# ---------------
# Override standard doctype classes

# override_doctype_class = {
# "ToDo": "custom_app.overrides.CustomToDo"
# }

# Document Events
# ---------------
# Hook on document methods and events

# //// Neoffice — upstream's doc_events only covers User Invitation. Ours also keeps the site menu in
# //// sync when Website Settings change (builder.hf_utils.menu_integration).
doc_events = {
	# //// Neoffice — a menu entry holds the name of what it opens as text: a rename of that record is followed
	"*": {"after_rename": "builder.site_menu.link_types.follow_rename"},
	"User Invitation": {
		"after_insert": "builder.user_invitation.capture_user_invited",
	},
	"Website Settings": {
		"on_update": "builder.hf_utils.menu_integration.sync_from_website_settings"
	},
	# //// Neoffice — a token edited in the Design Tokens writes back to the theme fields of the
	# //// site chrome, so the Theme pane and the chrome's fallback never drift from the tokens
	# //// (builder.hf_utils.tokens; the other direction is WebsiteHeaderFooterConfig.sync_tokens).
	"Builder Token": {
		"on_update": "builder.hf_utils.tokens.sync_token_to_chrome",
	},
	# //// Neoffice — a component in use as the site's top page band changes every page: the page
	# //// cache is cleared when it is saved (builder.page_header.clear_band_cache).
	"Builder Component": {
		"on_update": "builder.page_header.clear_band_cache",
	},
	# //// Neoffice — a site record deleted from the desk takes its pages with it (to the trash), its conversations with Nora kept
	# //// (builder.site_ai.nora.site_delete, 2026-11-18): the pages' link refused the deletion, and a site was emptied by hand
	"Website Profile": {
		"on_trash": "builder.site_ai.nora.site_delete.on_profile_trash",
	},
	# //// Neoffice — our editor extension (neoffice/editor) does not turn off: the Neoffice tools of the editor live in it
	# //// (builder.site_ai.editor_extension.keep_on, 2026-12-11; a Website Manager could turn it off in Settings → Plugins).
	"Builder Plugin": {
		"validate": "builder.site_ai.editor_extension.keep_on",
	},
}

# //// Neoffice — added (2026-12-11): our editor extension, a project folder of this module (upstream's app plugins,
# //// builder/plugins/app_plugins.py). CI builds it into public/builder_plugins/neoffice_editor and commits it; a server
# //// never builds it. Plan: Obsidian Neoffice/Builder/Projet-Builder-v15/64-Plan-Nos-Ajouts-De-L-Editeur-En-Extension-Builder-2026-12-11.
builder_plugins = ["neoffice_editor"]

# Scheduled Tasks
# ---------------

# //// Neoffice — added. frappe.clear_cache() (v15.89 here, upstream too) deletes EVERY key of
# //// the site except these patterns. The Nora site build clears the cache mid-turn (site_builder,
# //// the chrome config's on_update), which wiped the turn's Redis locks, its cancel flag and the
# //// live page stream buffer: the panel's watchdog then saw "no turn running" 16 s into a
# //// 20-minute build and cancel answered "not_running" (2026-09-08). Everything builder.ai keeps
# //// in Redis starts with builder_ai_ (locks.py, loop.py cancel_key, artifact.py stream_buffer_key).
persistent_cache_keys = ["builder_ai_*"]

# //// Neoffice ▼▼▼ — the page components this app offers (builder/site_ai/components.py, 2026-09-15).
# //// An app OWNS its components: it knows what they show and what they take. The generator's
# //// prompt, the include validator and (next) the editor's component panel all read this, instead
# //// of the frozen list of seven tag strings they read before — which is how blog_listing.html,
# //// a block that documents its own six parameters and calls itself "reusable by the generator",
# //// went a year without ever being offered to it.
website_components = [
	{
		"path": "builder/templates/includes/contact_form.html",
		"label": "Contact form",
		"shows": "a working contact form, sent to the site's inbox",
		"pages": ["contact", "one_page"],
		"required": True,
		# //// Neoffice — the group the desk registry files it under (builder_shortcode.category)
		"category": "Form",
		# //// Neoffice — what a person reads in the editor's picker (2026-10-19), not the generator's `note`.
		"help": "Pick the form that suits the business. With the window option the form waits behind a button, and any link to #contact opens it, from this page or another.",
		# //// Neoffice — how to choose and wire it (2026-10-19): the generator always wrote "simple".
		"note": (
			"Never write a <form> of your own beside it: this include IS the form. Choose contact_model by what the "
			"business needs: \"questions\" for a business that answers with a quote (trades, installation, B2B, agencies: "
			"the visitor says what the request is about, the budget and the timing first), \"simple\" for a shop, a "
			"restaurant or a showcase that only needs a message, \"steps\" when the form should look light. The form "
			"stands on the Contact page; use contact_dialog (a button opens it, and any link to #contact opens it from any "
			"page) only when the user asks for a window or the site is a single page. Write consent_text only when the "
			"brief gives the business's sentence, never invent one."
		),
		# //// Neoffice — the form can wait in a window, carry the business's consent sentence and ask
		# //// for the phone (2026-09-29, the header of contact_form.html says how).
		"params": [
			# //// Neoffice — one shortcode, three forms (2026-10-17, see the header of contact_form.html).
			{"name": "contact_model", "label": "Form", "choices": [{"value": "simple", "label": "Simple: name, e-mail, message"}, {"value": "steps", "label": "In two steps, one question at a time"}, {"value": "questions", "label": "Quote request: subject, budget and timing first"}], "type": "str", "default": "steps", "about": "which form to draw: \"simple\" (name, e-mail, message), \"steps\" (the same in two, one question at a time) or \"questions\" (what the request is about, the budget and the timing before the message)"},
			{"name": "contact_dialog", "label": "Open in a window", "type": "bool", "default": False, "about": "the form waits in a window its button opens; any link to #contact opens it too, from this page or another (/about#contact)"},
			{"name": "contact_button_text", "label": "Button text", "blank": True, "type": "str", "default": "Contact us", "about": "what the button that opens the window reads, in the site's language; empty draws no button, for a page with its own link to #contact"},
			{"name": "consent_text", "label": "Consent sentence", "type": "str", "default": "", "about": "the business's own consent sentence, a box the visitor must tick before sending"},
			{"name": "phone_required", "label": "Phone number required", "type": "bool", "default": False, "about": "the visitor must give a phone number"},
		],
	},
	# //// Neoffice — the forms of the website (2026-10-20, plan of neoffice-maintenance#1593). A form is a record of the
	# //// theme, kept as data (questions, steps, delivery) and drawn by this include at every display: the editor, the
	# //// assistant, the desk and the generator write the record, never the markup. `app` is the theme, not builder:
	# //// where the theme is not installed (Unpress) the catalogue does not offer it, and the generator is not told of it.
	{
		"path": "builder/templates/includes/site_form.html",
		"app": "neoffice_theme",
		"label": "Form",
		"shows": "a form of this site (contact, quote request, call back...), its answers kept in the site's inbox",
		"pages": ["contact", "one_page"],
		"category": "Form",
		"help": "Pick one of the forms of the site, or create one in this panel. With the window option the form waits behind a button, and any link to #contact opens it.",
		# //// Neoffice — what the assistant reads of it; the generator is not offered this include (it writes contact_form and the build adopts it)
		"note": (
			"A form is a record, not markup: never write a <form> of your own beside it. `site_form` names the form; leave it "
			"out for the contact form of the site."
		),
		"params": [
			{"name": "site_form", "label": "Form", "choices_from": "builder.site_forms.form_choices", "type": "str", "default": "", "about": "the identifier of the form to draw; leave it out for the contact form of the site"},
		],
	},
	{
		"path": "builder/templates/includes/google_map.html",
		"label": "Map of the address",
		"shows": "a map of the business address",
		"pages": ["contact", "one_page"],
		"data_check": "builder.empty_includes.site_has_address",
		"params": [
			# //// Neoffice — label, choices and bounds are what the editor's picker shows (2026-10-19)
			{"name": "height", "label": "Height", "type": "str", "default": "400px", "about": "how tall the map stands"},
			{"name": "zoom", "label": "Zoom", "min": 1, "max": 20, "type": "int", "default": 16, "about": "1 the world, 20 a street corner"},
			# //// Neoffice — no "Map type" any more (2026-10-26): it took Google's own codes (m, k, h, p) and the map is OpenStreetMap's, which has no satellite
			# //// Neoffice — the template reads `address`, not `map_address` (2026-09-16). The old name
			# //// set a variable nobody read, so a chosen address silently fell back to the site's own.
			# //// It passed the "declared parameter exists in the template" test because the string
			# //// map_address does appear there — as the template's own local variable.
			{"name": "address", "label": "Another address", "type": "str", "default": "", "about": "another address than the business's"},
			# //// Neoffice — the point, declared (2026-11-08): osm_map.pin_maps writes lat and lon beside every map of a built page and the
			# //// template reads them, but the catalogue did not know them, so lawful_tag refused every generated map and the editor could
			# //// neither draw nor change one. Empty, the template looks the address up.
			{"name": "lat", "label": "Latitude", "type": "str", "default": "", "about": "the latitude of the point; empty, the address is looked up"},
			{"name": "lon", "label": "Longitude", "type": "str", "default": "", "about": "the longitude of the point; empty, the address is looked up"},
		],
	},
	{
		"path": "builder/templates/includes/team_grid.html",
		"label": "The team",
		"shows": "the team, from About Us Settings, with their photographs",
		"pages": ["about", "team"],
		"data_check": "builder.empty_includes.has_team_members",
	},
	{
		"path": "builder/templates/includes/company_timeline.html",
		"label": "The company's timeline",
		"shows": "the company's milestones, from About Us Settings",
		"pages": ["about"],
		"data_check": "builder.empty_includes.has_company_history",
	},
	{
		# //// never offered to the generator before today, though it says it is meant to be
		"path": "builder/templates/includes/blog_listing.html",
		"label": "Blog posts",
		"shows": "the site's published blog posts, listed, each linking to its article",
		"pages": ["accueil", "blog", "about", "one_page"],
		"data_check": "builder.empty_includes.has_blog_posts",
		"params": [
			# //// Neoffice — label, choices and bounds are what the editor's picker shows (2026-10-19)
			{"name": "blog_title", "label": "Title", "type": "str", "default": "", "about": "the heading over the list"},
			{"name": "blog_limit", "label": "How many posts", "min": 1, "type": "int", "default": 6, "about": "how many posts"},
			{"name": "blog_category", "label": "Only this category", "type": "str", "default": "", "about": "one Blog Category, empty for all"},
			{"name": "blog_sort_by", "label": "Sorted by", "choices": [{"value": "published_on", "label": "Publication date"}, {"value": "creation", "label": "Creation date"}, {"value": "title", "label": "Title"}], "type": "str", "default": "published_on", "about": "published_on, creation or title"},
			{"name": "blog_layout", "label": "Layout", "choices": [{"value": "grid", "label": "Grid"}, {"value": "list", "label": "List"}], "type": "str", "default": "grid", "about": "grid or list"},
			{"name": "view_more_link", "label": "'View more' link", "type": "str", "default": "", "about": "where the 'View more' button goes"},
		],
	},
	{
		"path": "builder/templates/includes/contact_info.html",
		"label": "Contact details",
		"shows": "the business's address, phone and e-mail, as the site publishes them",
		"pages": ["contact", "about", "one_page"],
		"data_check": "builder.empty_includes.site_has_address",
	},
]
# //// Neoffice ▲▲▲

scheduler_events = {
	"cron": {
		"*/10 * * * *": [
			"builder.builder_analytics.ingest_web_page_views_to_duckdb",
			"builder.builder_analytics.ingest_clicks_to_duckdb",
		],
	},
	# //// Neoffice — the hub's blocks offered in the editor's insertion panel follow the hub (site_ai/nora/hub_templates.py, every site,
	# //// no site key since 15.12.2026)
	"daily": ["builder.site_ai.nora.hub_templates.sync_quietly"],
}

# Testing
# -------

# before_tests = "builder.install.before_tests"

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# "frappe.desk.doctype.event.event.get_events": "builder.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# "Task": "builder.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]


# User Data Protection
# --------------------

# user_data_fields = [
# {
# "doctype": "{doctype_1}",
# "filter_by": "{filter_by}",
# "redact_fields": ["{field_1}", "{field_2}"],
# "partial": 1,
# },
# {
# "doctype": "{doctype_2}",
# "filter_by": "{filter_by}",
# "partial": 1,
# },
# {
# "doctype": "{doctype_3}",
# "strict": False,
# },
# {
# "doctype": "{doctype_4}"
# }
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# "builder.auth.validate"
# ]

website_path_resolver = "builder.builder.doctype.builder_page.builder_page.resolve_path"
# //// Neoffice — a list: SiteIconRenderer answers /favicon.ico and /site-icon.png (site_icon.py),
# //// first so the Builder page lookup never runs for them. Upstream: the Builder renderer alone.
page_renderer = [
	"builder.site_icon.SiteIconRenderer",
	"builder.builder.doctype.builder_page.builder_page.BuilderPageRenderer",
]

get_web_pages_with_dynamic_routes = (
	"builder.builder.doctype.builder_page.builder_page.get_web_pages_with_dynamic_routes"
)

get_website_user_home_page = (
	"builder.builder.doctype.builder_settings.builder_settings.get_website_user_home_page"
)

add_to_apps_screen = [
	{
		"name": "builder",
		# //// Neoffice — the apps screen shows the Neoffice Website icon, not the Frappe Builder logo.
		"logo": "/assets/builder/icon-builder-website.jpg",
		"title": "Builder",
		# builder_path is per-site config, a hook value is shared by every site on the bench
		"route": "/api/method/builder.api.open_editor",
		"has_permission": "builder.api.check_app_permission",
	}
]

# Expose method source code through the API discovery endpoints. Safe for open
# source apps and helps API clients understand what a method does.
expose_discovery_source = True
