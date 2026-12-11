//// Neoffice — added file (no upstream equivalent). The entry of our editor extension (manifest name
//// neoffice/editor), declared by `builder_plugins` in builder/hooks.py and turned on by the patch
//// turn_on_the_neoffice_editor_extension.
////
//// What the editor gains from Neoffice moves here one group at a time (Obsidian:
//// Neoffice/Builder/Projet-Builder-v15/64-…). During the move the site key `builder_neoffice_plugin`
//// chooses the path, read from the editor's boot: off (the default), the editor registers our items
//// itself, as before; on, the editor steps aside and this extension registers them. The items still
//// live in frontend/src and are reached through the editor's own modules (`builder/internal/...`), so
//// there is one copy of each; they come into this folder once the key is on everywhere.
import { dashboardItems, leftPanelTabs, propertySections, settingsItems, toolbarItems } from "builder";
import siteComponentSection from "builder/internal/components/BlockPropertySections/SiteComponentSection";
import standardPropsInputSection from "builder/internal/components/BlockPropertySections/StandardPropsInputSection";
import {
	articlesView,
	isChat,
	mediaView,
	neofficeChatTab,
	siteBlocksTab,
	websiteOnlineItem,
} from "builder/internal/components/neofficeEditorItems";
import { addNeofficePanes } from "builder/internal/components/Settings/neoffice";
import { editorExtensionOn } from "builder/internal/utils/neofficeBoot";

export default {
	install() {
		if (!editorExtensionOn()) return;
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
	},
};
