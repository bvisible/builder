//// Neoffice — added file (no upstream equivalent). The build of our editor extension. CI runs it
//// (.github/workflows/build-frontend.yml) and commits the output, as for the editor itself: a server
//// never runs Vite (4 GB, OOM). The output folder is the one upstream's app plugins are read from
//// (builder/plugins/app_plugins.py: <module>/public/builder_plugins/<folder>).
import builderPlugin from "frappe-builder-plugin-sdk/vite";
import { defineConfig } from "vite";

export default defineConfig({
	// the origin of a dev server's editor; the build does not use it
	plugins: [builderPlugin({ builderUrl: "http://localhost:8000" })],
	build: { outDir: "../public/builder_plugins/neoffice_editor", emptyOutDir: true },
});
