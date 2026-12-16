//// Neoffice — Media and Articles, the views Neoffice adds beside All Pages (see the end of the file).
import { articlesView, mediaView, siteEditorView } from "@/components/neofficeEditorItems";
import { createRegistry, type RegistryItem } from "@/utils/createRegistry";
import { editorExtensionOn } from "@/utils/neofficeBoot";
import type { Component } from "vue";

/**
 * A view of the dashboard, beside All Pages. It opens at /dashboard/<name> and fills the area right of the sidebar.
 * Its component gets `DashboardItemProps`, so the URL after /dashboard/<name>/ can keep where the user is.
 */
export type DashboardItem = RegistryItem & {
	label: string;
	/** a lucide class name, or a component, such as a plugin's `lucideIcon()` */
	icon: string | Component;
	component: Component;
	props?: () => Record<string, unknown>;
	//// Neoffice — a view a link opens but the sidebar does not list by itself: the site editor, whose tabs the
	//// sidebar will lead to one by one.
	listed?: boolean;
};

export type DashboardItemProps = {
	/** the URL segments after /dashboard/<name>/ */
	path: string[];
	/** goes to /dashboard/<name>/<path>. Replace keeps the browser history as it is */
	navigate: (path: string[], options?: { replace?: boolean }) => void;
};

export const dashboardItems = createRegistry<DashboardItem>();

//// Neoffice — Media and Articles (components/neofficeEditorItems.ts) were dialogs our sidebar opened; they are views
//// of the dashboard since 11.12. The editor registers them while the key builder_neoffice_plugin is off, our editor
//// extension (builder/neoffice_editor) when it is on. To remove once the key is on everywhere.
if (!editorExtensionOn())
	[mediaView, articlesView, siteEditorView].forEach((item) => dashboardItems.register(item));
