//// Neoffice — added file (no upstream equivalent): what Neoffice adds to the editor, registered in one place. Our editor
//// extension (builder/neoffice_editor) calls registerNeofficeItems() where the key builder_neoffice_plugin hands it our
//// items; the editor calls it where the extension did not run (utils/neofficeExtensionGuard.ts, after the plugins
//// install), so an extension that failed to load or to install never takes the Neoffice tools away (Jérémy, 12.12).
import siteComponentSection from "@/components/BlockPropertySections/SiteComponentSection";
import standardPropsInputSection from "@/components/BlockPropertySections/StandardPropsInputSection";
import { propertySections } from "@/components/BlockPropertySections";
import { dashboardItems } from "@/components/DashboardItems";
import { leftPanelTabs } from "@/components/LeftPanelTabs";
import {
	articlesView,
	isChat,
	mediaView,
	neofficeChatTab,
	siteBlocksTab,
	siteEditorView,
	websiteOnlineItem,
} from "@/components/neofficeEditorItems";
import { settingsItems } from "@/components/Settings";
import { addNeofficePanes } from "@/components/Settings/neoffice";
import { toolbarItems } from "@/components/ToolbarItems";

/** Each item where the editor placed it while it registered them itself (key off): same name, same slot. Registering a
 * name twice replaces the first, so a partial install followed by this leaves one copy of each. */
export function registerNeofficeItems() {
	// L1: the Theme, Social and Site plugins panes, and the managed-instance rules of the AI and Users panes
	addNeofficePanes(settingsItems);
	// L2: the whole-site on/off switch, left of Publish
	toolbarItems.register(websiteOnlineItem);
	// L3: the site's live blocks and forms, before Chat as the editor placed them, and the options of a block that
	// carries a component's tag, first of the block's properties (the canvas still draws it: BuilderBlock)
	leftPanelTabs.register({ ...siteBlocksTab, before: "Chat" });
	propertySections.register({ ...siteComponentSection, before: standardPropsInputSection.name });
	// L4: Nora's conversation in upstream's Chat tab, same name and slot (upstream's Bob panel where nora is not)
	const chat = leftPanelTabs.all.value.find(isChat);
	if (chat) leftPanelTabs.register(neofficeChatTab(chat));
	// Media and Articles, views of the dashboard beside All Pages (11.12, they were dialogs)
	dashboardItems.register(mediaView);
	dashboardItems.register(articlesView);
	// the site editor, reached by its address (/dashboard/site/<tab>)
	dashboardItems.register(siteEditorView);
}
