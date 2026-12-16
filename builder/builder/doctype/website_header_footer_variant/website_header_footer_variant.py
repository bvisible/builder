# //// Neoffice — added file (no upstream equivalent): per-Website-Profile chrome (Neoffice multi-site);
# //// subclasses the Single. Neoffice DocType, no upstream counterpart. First commit d9429d0e
# //// 2026-07-08.
# Copyright (c) 2026, bVisible and contributors
# For license information, please see license.txt

"""Per-website-profile header/footer configuration (Neoffice multi-site).

One document per secondary Website Profile. Shares every field and rendering
helper with the global "Website Header Footer Config" Single (subclass), so
templates can consume either transparently. The default site keeps using the
Single — resolution happens in builder.hf_utils.header_footer.
"""

from builder.builder.doctype.website_header_footer_config.website_header_footer_config import (
	WebsiteHeaderFooterConfig,
)


class WebsiteHeaderFooterVariant(WebsiteHeaderFooterConfig):
	def on_update(self):
		# Unlike the Single, a variant never syncs menu_items into Website
		# Settings top_bar_items (that belongs to the default site) — it only
		# invalidates the rendered-page caches so its site refreshes, and keeps
		# its site's tokens in step with the theme fields.
		# //// Neoffice — what a save writes in the flat lists becomes this site's menus
		self.follow_flat_lists()
		if not self.flags.skip_token_sync:
			self.sync_tokens()
		self.clear_website_cache()
