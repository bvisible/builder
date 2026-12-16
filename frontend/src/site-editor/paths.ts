//// Neoffice — added file (no upstream equivalent). The addresses of the site editor, the one editor of menus,
//// footer, appearance and information pages that Builder and the shop both open: /…/site/<tab>/<element>.
export const TABS = ["menus", "footer", "appearance", "pages"] as const;

export type Tab = (typeof TABS)[number];
export type Place = { tab: Tab; element: string };

const isTab = (value: string | undefined): value is Tab => (TABS as readonly string[]).includes(value ?? "");

/** The segments after /site/ as a place. An unknown tab opens the menus. */
export function parsePath(segments: readonly string[]): Place {
	const [tab, ...rest] = segments.filter(Boolean);
	if (!isTab(tab)) return { tab: "menus", element: "" };
	return { tab, element: rest.join("/") };
}

/** A place as the segments after /site/, for the host's router. */
export function pathFor(tab: Tab, element = ""): string[] {
	return [tab, ...element.split("/").filter(Boolean)];
}
