//// Neoffice — added file (no upstream equivalent): the editor's guard over our editor extension (builder/neoffice_editor).
//// Light on purpose: main.ts imports it before pinia exists, so the registries load only where they are needed.
import { runningPlugins } from "@/plugins/loader";
import { EDITOR_EXTENSION, editorExtensionOn } from "@/utils/neofficeBoot";

/** The key builder_neoffice_plugin handed our items to the extension, and the extension is not running: it failed to load
 * or to install, or its row was not ready. The editor registers them (components/neofficeEditorRegistration.ts) and says
 * so in the console; the registries are reactive, so the items show as soon as they are registered. */
export function registerWhereTheExtensionDidNotRun(): boolean {
	if (!editorExtensionOn() || runningPlugins.has(EDITOR_EXTENSION)) return false;
	console.error(`[builder] the plugin "${EDITOR_EXTENSION}" did not run: the editor registers the Neoffice items itself`);
	void import("@/components/neofficeEditorRegistration").then(({ registerNeofficeItems }) => registerNeofficeItems());
	return true;
}
