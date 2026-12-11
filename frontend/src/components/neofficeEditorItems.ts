//// Neoffice — added file (no upstream equivalent): what Neoffice adds to the editor's registries, one copy of
//// each item. While the key builder_neoffice_plugin is off the editor registers them itself (the marked lines of
//// each registry's index.ts); when it is on our editor extension does (builder/neoffice_editor). Both sides read
//// editorExtensionOn() (utils/neofficeBoot.ts), so exactly one of them registers an item.
import type { LeftPanelTab } from "@/components/LeftPanelTabs";
import SiteBlocksPanel from "@/components/SiteBlocksPanel.vue";
import type { ToolbarItem } from "@/components/ToolbarItems";
import WebsiteOnlineToggle from "@/components/WebsiteOnlineToggle.vue";
import { __ } from "@/translation";

/**
 * The whole-site on/off switch (b4400516), left of Publish. Upstream publishes page by page and has no notion of a
 * site being offline; the component hides itself on a bench without neoffice_theme.
 */
export const websiteOnlineItem: ToolbarItem = {
	name: "website-online",
	region: "right",
	component: WebsiteOnlineToggle,
	before: "publish",
};

/**
 * The site's live blocks (builder/site_ai/components.py, 2026-09-15), and from them the site's forms
 * (SiteFormDialog). NOT upstream's Components, which holds blocks a user designed: these are provided by the apps
 * and draw the site's own data — its products, its brands, its hours, its posts.
 */
export const siteBlocksTab: LeftPanelTab = {
	name: "SiteBlocks",
	label: __("Site blocks"),
	icon: "lucide-layout-template",
	component: SiteBlocksPanel,
	shortcut: { key: "b", ctrl: true, shift: true },
	lazy: true,
};
