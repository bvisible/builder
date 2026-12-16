//// Neoffice — added file (no upstream equivalent). The site editor as one self-contained bundle
//// (builder/public/site_editor/site-editor.js, built by frontend/vite.site-editor.config.mjs): Builder and the shop
//// each mount it with a few lines, so there is one editor of menus, footer, appearance and information pages.
import { createApp, reactive } from "vue";
import { caller, uploader } from "./api";
import App from "./App.vue";
import styles from "./styles.css?inline";
import { __, setMessages } from "./translate";

export type Boot = {
	lang: string;
	messages: Record<string, string>;
	asset_url?: string | null;
	csrf_token?: string;
};

export type Options = {
	/** the address segments after /site/ */
	path: string[];
	/** asks the host's router for another address; replace keeps the history as it is */
	navigate: (path: string[], options?: { replace?: boolean }) => void;
	boot: Boot;
};

export function mount(element: HTMLElement, options: Options) {
	setMessages(options.boot.messages);
	const root = element.shadowRoot || element.attachShadow({ mode: "open" });
	root.replaceChildren();
	const style = document.createElement("style");
	style.textContent = styles;
	const host = document.createElement("div");
	host.className = "nse";
	host.lang = options.boot.lang;
	root.append(style, host);

	const state = reactive({ path: [...options.path] });
	const failed = __("This did not work. Try again.");
	const call = caller(options.boot.csrf_token, failed);
	const upload = uploader(options.boot.csrf_token, failed);
	const app = createApp(App, { state, navigate: options.navigate, call, upload });
	app.mount(host);

	return {
		update(path: string[]) {
			state.path = [...path];
		},
		unmount() {
			app.unmount();
			root.replaceChildren();
		},
	};
}

declare global {
	interface Window {
		NeoSiteEditor?: { mount: typeof mount };
	}
}

window.NeoSiteEditor = { mount };
