//// Neoffice — added file (no upstream equivalent). The site chosen in the editor, one for all its screens: null until
//// one is known (the server then answers with the site shown at this address), "" for the main one.
import { ref } from "vue";
import type { Call } from "./api";

export const chosenSite = ref<string | null>(null);

/** The chosen site, asked to the server when none was chosen yet. */
export async function resolveSite(call: Call): Promise<string> {
	if (chosenSite.value === null) {
		const found = await call<{ site: string }>("builder.site_editor.menus.overview", { profile: null });
		chosenSite.value ??= found.site;
	}
	return chosenSite.value;
}
