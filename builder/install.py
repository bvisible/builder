import frappe
from frappe.core.api.file import create_new_folder

# //// Neoffice — the subsystems upstream does not have: the plugin registry, the chrome Web
# //// Templates and the managed AI provider row.
from builder.plugins import sync_plugins
from builder.site_ai.managed import sync_managed_ai_provider, sync_nora_providers
from builder.web_chrome import ensure_web_chrome_templates
from builder.ai.presets import sync_site_provider
from builder.export_import_standard_page import sync_standard_builder_pages
from builder.utils import (
	add_composite_index_to_web_page_view,
	sync_block_templates,
	sync_builder_tokens,
	sync_page_templates,
	# //// Neoffice — the delivery path of the shortcode registry, which reached no site before
	# //// (see sync_shortcodes in utils.py).
	sync_shortcodes,
)

WEBSITE_SIDEBAR_ITEM = {
	"type": "Link",
	"label": "Builder",
	"link_type": "URL",
	"url": "/api/method/builder.api.open_editor",
	"icon": "layout-template",
}


def after_install():
	create_new_folder("Builder Uploads", "Home")
	create_new_folder("Fonts", "Home/Builder Uploads")
	sync_page_templates()
	sync_block_templates()
	sync_builder_tokens()
	# //// Neoffice — the shortcode registry, which reached no site before (see sync_shortcodes).
	sync_shortcodes()
	add_composite_index_to_web_page_view()
	sync_standard_builder_pages()
	# //// Neoffice — the chrome templates on a fresh site.
	ensure_web_chrome_templates()
	sync_site_provider()
	add_builder_to_website_sidebar()


def after_migrate():
	sync_page_templates()
	sync_block_templates()
	sync_builder_tokens()
	# //// Neoffice — the shortcode registry, which reached no site before (see sync_shortcodes).
	sync_shortcodes()
	sync_standard_builder_pages()
	# //// Neoffice — same on every migrate, plus a plugin-registry resync (an app added or
	# //// removed on the bench must show up in Settings > Plugins).
	ensure_web_chrome_templates()
	sync_plugins()
	# //// Neoffice — a managed instance runs the upstream agent on the host's models: the provider
	# //// row follows site_config on every migrate (key rotation included), see site_ai/managed.py.
	sync_managed_ai_provider()
	# //// Neoffice — the host's own model providers on an instance that is not managed too (2026-10-21): the local model is
	# //// reachable from every client, and a route that does not exist cannot be named by `nora_site_model` (see managed.sync_nora_providers).
	sync_nora_providers()
	# //// Neoffice — the hub's blocks offered in the editor's insertion panel (off unless `builder_hub_templates` is set; never raises)
	from builder.site_ai.nora import hub_templates

	hub_templates.sync_quietly()
	sync_site_provider()
	add_builder_to_website_sidebar()


def after_app_install(app_name=None):
	sync_standard_builder_pages(app_name)
	# //// Neoffice — see sync_plugins in after_migrate above.
	# installing the blog app is what makes the blog plugin appear
	sync_plugins(app_name)


def before_uninstall():
	remove_builder_from_website_sidebar()


def has_sidebar_layers() -> bool:
	return bool(frappe.db.exists("DocType", "Custom Sidebar"))


def add_builder_to_website_sidebar():
	if not has_sidebar_layers():
		return

	from frappe.desk.doctype.custom_sidebar.custom_sidebar import add_site_sidebar_item

	add_site_sidebar_item("Website", WEBSITE_SIDEBAR_ITEM)


def remove_builder_from_website_sidebar():
	if not has_sidebar_layers():
		return

	from frappe.desk.doctype.custom_sidebar.custom_sidebar import get_customization

	layer = get_customization("Website", None)
	if not layer:
		return

	layer = frappe.get_doc("Custom Sidebar", layer.name)
	layer.set("sidebar_items", [row for row in layer.sidebar_items if row.url != WEBSITE_SIDEBAR_ITEM["url"]])
	layer.save(ignore_permissions=True)
