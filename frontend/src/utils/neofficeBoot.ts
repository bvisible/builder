//// Neoffice — added file (no upstream equivalent). Typed access to what the Studio boot carries
//// beyond translations: the assistant's name and what this instance allows (builder/www/_builder.py,
//// get_boot). Registry conditions read these at module load, so they must be synchronous: the
//// values are inlined by _builder.html before the app script runs. The vite dev server has no boot,
//// hence the permissive defaults.
import { editorDemo } from "@/utils/editorDemo";

export type AICapabilities = {
	assistant_name: string;
	managed: boolean;
	disabled_tools: string[];
	users_tab: boolean;
	model_picker?: boolean;
	/** providers the host runs for itself (routes of its one model): not ones to connect or disconnect */
	host_providers?: string[];
};

export type Capabilities = Record<string, boolean | AICapabilities | undefined> & { ai?: AICapabilities };

declare global {
	interface Window {
		assistant_name?: string;
		capabilities?: Capabilities;
	}
}

const defaultAI: AICapabilities = { assistant_name: "", managed: false, disabled_tools: [], users_tab: true };

export const capabilities = (): Capabilities => window.capabilities || {};

export const aiCapabilities = (): AICapabilities => capabilities().ai || defaultAI;

/** the name the assistant is called everywhere it is named; the fallback is upstream's own label */
export const assistantName = (fallback: string): string =>
	window.assistant_name || aiCapabilities().assistant_name || fallback;

/** the host runs the models: no provider setup, a read-only AI pane */
export const isManagedAI = (): boolean => aiCapabilities().managed === true;

/** invitations create users outside a licence quota; a managed instance hides the tab */
export const showUsersTab = (): boolean => aiCapabilities().users_tab !== false;

/** the model behind the assistant is the host's choice on a managed instance: a client sees
 * the assistant's name where the host's Administrator sees the picker */
export const showModelPicker = (): boolean => aiCapabilities().model_picker !== false;

/** the providers the host runs for itself: /providers does not list them */
export const hostProviders = (): string[] => aiCapabilities().host_providers || [];

/** the manifest name of our editor extension (builder/neoffice_editor), which does not turn off */
export const EDITOR_EXTENSION = "neoffice/editor";

/** the editor loads no plugin in its demo, nor in a browser where its person turned plugins off (data/plugins.ts,
 * `builderPluginsDisabled`): there the editor registers our items itself, or they would be gone */
const pluginsLoadHere = (): boolean => {
	if (editorDemo) return false;
	try {
		return window.localStorage.getItem("builderPluginsDisabled") !== "true";
	} catch {
		return true;
	}
};

/** our editor extension (builder/neoffice_editor), not the editor, registers what Neoffice adds to it: the site key
 * `builder_neoffice_plugin`, off by default (builder/site_ai/editor_extension.py), where plugins load. Read by both
 * sides of each moved item, so exactly one of them registers it. */
export const editorExtensionOn = (): boolean => capabilities().editor_extension === true && pluginsLoadHere();
