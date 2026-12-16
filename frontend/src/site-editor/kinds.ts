//// Neoffice — added file (no upstream equivalent). The icon of each kind of link; a kind another app declares and
//// the editor does not know gets the tag.
import type { IconName } from "./Icon.vue";

const ICONS: Record<string, IconName> = {
	page: "page",
	url: "globe",
	article: "page",
	category: "folder",
	collection: "folder",
	product: "box",
	brand: "tag",
};

export const iconOf = (kind: string): IconName => (kind ? ICONS[kind] || "tag" : "title");
