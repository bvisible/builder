//// Neoffice — added file (no upstream equivalent). The build of the site editor (src/site-editor): one IIFE file with
//// its own Vue, so Builder (Vue 3.5.15) and the shop mount the same bytes. CI runs it (build-frontend.yml) and commits
//// the output; a server never runs Vite.
import vue from "@vitejs/plugin-vue";
import path from "path";
import { defineConfig } from "vite";

export default defineConfig({
	plugins: [vue()],
	publicDir: false,
	// the editor's stylesheet is plain CSS for its shadow root: Builder's Tailwind has nothing to do with it
	css: { postcss: {} },
	define: {
		"process.env.NODE_ENV": JSON.stringify("production"),
		__VUE_OPTIONS_API__: false,
		__VUE_PROD_DEVTOOLS__: false,
		__VUE_PROD_HYDRATION_MISMATCH_DETAILS__: false,
	},
	build: {
		outDir: path.resolve(import.meta.dirname, "../builder/public/site_editor"),
		emptyOutDir: true,
		target: "es2018",
		lib: {
			entry: path.resolve(import.meta.dirname, "src/site-editor/index.ts"),
			name: "NeoSiteEditorBundle",
			formats: ["iife"],
			fileName: () => "site-editor.js",
		},
	},
});
