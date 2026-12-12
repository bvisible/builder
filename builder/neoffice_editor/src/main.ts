//// Neoffice — added file (no upstream equivalent). The entry of our editor extension (manifest name
//// neoffice/editor), declared by `builder_plugins` in builder/hooks.py and turned on by the patch
//// turn_on_the_neoffice_editor_extension.
////
//// What the editor gains from Neoffice moves here one group at a time (Obsidian:
//// Neoffice/Builder/Projet-Builder-v15/64-…). During the move the site key `builder_neoffice_plugin`
//// chooses the path, read from the editor's boot: off (the default), the editor registers our items
//// itself, as before; on, the editor steps aside and this extension registers them. The items still
//// live in frontend/src and are reached through the editor's own modules (`builder/internal/...`), so
//// there is one copy of each; they come into this folder once the key is on everywhere. The key is turned on by the
//// update (patch the_neoffice_extension_registers_the_editor_items, 12.12).
import { registerNeofficeItems } from "builder/internal/components/neofficeEditorRegistration";
import { editorExtensionOn } from "builder/internal/utils/neofficeBoot";

export default {
	install() {
		if (!editorExtensionOn()) return;
		// L1 to L4, Media and Articles: the one list of our items, which the editor also registers where this
		// extension did not run (components/neofficeEditorRegistration.ts)
		registerNeofficeItems();
	},
};
