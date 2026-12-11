//// Neoffice — added file (no upstream equivalent): what Neoffice adds to the editor's registries, one copy of
//// each item. While the key builder_neoffice_plugin is off the editor registers them itself (the marked lines of
//// each registry's index.ts); when it is on our editor extension does (builder/neoffice_editor). Both sides read
//// editorExtensionOn() (utils/neofficeBoot.ts), so exactly one of them registers an item.
import NoraOrb from "@/components/Icons/NoraOrb.vue";
import type { LeftPanelTab } from "@/components/LeftPanelTabs";
import SiteBlocksPanel from "@/components/SiteBlocksPanel.vue";
import type { ToolbarItem } from "@/components/ToolbarItems";
import WebsiteOnlineToggle from "@/components/WebsiteOnlineToggle.vue";
import { __ } from "@/translation";
import { assistantName } from "@/utils/neofficeBoot";
import { hasNoraChat } from "@/utils/noraChatHost";
import { defineAsyncComponent } from "vue";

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

export const isChat = (tab: LeftPanelTab) => tab.name === "Chat";

/**
 * Upstream's Chat tab (Bob), as Neoffice shows it, under the same name so it keeps its slot:
 * - the assistant is named by the instance (boot), upstream's label is the fallback;
 * - where nora is installed, the tab is Nora's one conversation (NoraEditorChat.vue, 13.11): her orb, and upstream's
 *   panel only where nora is not (or its files do not load);
 * - 420 wide at least, not 300 (neoffice-maintenance#2614): a person who writes their site's text, reads Nora's cards
 *   and answers them needs room for long lines; the person can still resize it (the panel's own maximum is 500).
 */
export const neofficeChatTab = (upstream: LeftPanelTab): LeftPanelTab => ({
	...upstream,
	label: assistantName(upstream.label),
	icon: hasNoraChat() ? NoraOrb : upstream.icon,
	component: defineAsyncComponent(() =>
		hasNoraChat() ? import("@/components/NoraEditorChat.vue") : import("@/components/BuilderAIChatPanel.vue"),
	),
	minWidth: 420,
});
