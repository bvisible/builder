//// Neoffice — added file (no upstream equivalent). A menu as the editor handles it: the entries the server gives
//// (builder.site_editor.menus.read), laid flat to be drawn, and the places an entry may be dropped.
export type Entry = {
	name: string;
	title: string;
	enabled: number;
	link_type: string;
	link_value: string | null;
	link_url: string | null;
	open_in_new_tab: number;
	/** shows what the record it opens contains (a category's subcategories), read at each display */
	with_branch?: number;
	/** what it opens is switched off: the site leaves it out */
	hidden?: boolean;
	/** what the menu says of such an entry, empty otherwise */
	branch_label?: string;
	kind_label: string;
	link_label: string;
	url: string;
	children: Entry[];
};

export type Row = {
	entry: Entry;
	/** 1 for the entries of the menu itself */
	level: number;
	parent: string;
	/** place among the entries of the same parent */
	index: number;
};

export type Side = "before" | "after" | "inside";

/** A kind of link as the server offers it, with the records that match the search. */
export type Group = {
	kind: string;
	label: string;
	/** how to say "show what it contains", for a kind whose records hold others */
	branch_label?: string;
	items: { value: string; label: string }[];
};

export function branchOffered(groups: Group[], kind: string): string {
	return groups.find((group) => group.kind === kind)?.branch_label || "";
}

export function flatten(entries: Entry[], parent: string, folded: Set<string>, level = 1): Row[] {
	return entries.flatMap((entry, index) => [
		{ entry, level, parent, index },
		...(folded.has(entry.name) ? [] : flatten(entry.children, entry.name, folded, level + 1)),
	]);
}

/** How many levels an entry takes with what stands under it. */
export function height(entry: Entry): number {
	return 1 + Math.max(0, ...entry.children.map(height));
}

function holds(entry: Entry, name: string): boolean {
	return entry.name === name || entry.children.some((child) => holds(child, name));
}

/** Where `dragged` lands when dropped `side` of `over`; null when the menu cannot take it there. */
export function dropTarget(
	rows: Row[],
	dragged: string,
	over: string,
	side: Side,
	levels: number,
): { parent: string; index: number } | null {
	const moving = rows.find((row) => row.entry.name === dragged);
	const target = rows.find((row) => row.entry.name === over);
	if (!moving || !target || holds(moving.entry, over)) return null;

	const level = side === "inside" ? target.level + 1 : target.level;
	if (level + height(moving.entry) - 1 > levels) return null;

	if (side === "inside") {
		const already = target.entry.children.filter((child) => child.name !== dragged).length;
		return { parent: target.entry.name, index: already };
	}
	// the dragged entry leaves its place first: an earlier sibling shifts the others up by one
	const shift = moving.parent === target.parent && moving.index < target.index ? 1 : 0;
	return { parent: target.parent, index: target.index - shift + (side === "after" ? 1 : 0) };
}

/** The blocks of the footer besides its columns, each with an address of its own: /site-editor/footer/<block>. */
export const FOOTER_BLOCKS = ["contact", "hours", "payment", "vat", "social"] as const;

export type FooterBlock = (typeof FOOTER_BLOCKS)[number];

/** The block an address names, or none: an address that names nothing opens the footer as it is. */
export function footerBlock(element: string): FooterBlock | "" {
	return (FOOTER_BLOCKS as readonly string[]).includes(element) ? (element as FooterBlock) : "";
}

export type Column = { name: string; title: string; links: Entry[] };

/** The footer as the site draws it (builder.site_menu.chrome.footer_rows): an entry with links under it heads a column,
 *  and stays in it when it opens something itself; the links without a column are gathered under `loose`. */
export function footerColumns(entries: Entry[], loose: string): Column[] {
	const drawn = (list: Entry[]) => list.filter((entry) => entry.enabled && !entry.hidden);
	const columns: Column[] = [];
	const alone: Column = { name: "", title: loose, links: [] };
	for (const entry of drawn(entries)) {
		const under = drawn(entry.children);
		if (under.length) {
			columns.push({ name: entry.name, title: entry.title, links: entry.url ? [entry, ...under] : under });
		} else if (entry.url) {
			if (!alone.links.length) columns.push(alone);
			alone.links.push(entry);
		}
	}
	return columns;
}
