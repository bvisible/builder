/** The rows of Bob's page card: what it proposes for each page and, once answered,
 * how each came out (payload shapes in builder/ai/agent/page_changes.py). */
//// Neoffice — the card's sentences go through __(), whole ones, for both panels (the Chat tab's nora.chat.Core and
//// upstream's AIPageCard): upstream 1.39 builds them in English from pieces (« Create 2 pages and change 1 other? »)
import { __ } from "@/translation";

export type PageResultStatus = "created" | "changed" | "skipped" | "failed";

export interface PageCardRow {
	/** Same as the server's card_key: the page, or "new:/route" for one not created yet. */
	key: string;
	pageId?: string;
	title: string;
	route: string;
	isNew: boolean;
	/** The changes to an existing page; a new page has none to show. */
	lines: string[];
	count: number;
	result?: PageCardResult;
	/** A created page is empty until Bob builds it, a turn later: unset until then. */
	built?: boolean;
}

/** `published` is where auto-publish put a changed page, `publishFailed` why it couldn't. */
export type PageCardResult = {
	status: PageResultStatus;
	detail?: string;
	published?: "live" | "staging";
	publishFailed?: string;
};

interface CardPayload {
	pages?: Array<{ page_id: string; title: string; route: string; changes?: string[]; change_count?: number }>;
	new_pages?: Array<{ title: string; route: string }>;
}

interface PageResult {
	action: "create" | "edit";
	page_id?: string;
	route: string;
	status: PageResultStatus;
	detail?: string;
	published?: "live" | "staging";
	publish_failed?: string;
}

export interface BuildPage {
	page_id: string;
	title: string;
	route: string;
	built?: boolean;
}

const withSlash = (route: string) => "/" + (route || "").replace(/^\//, "");

/** How each page Bob built off-screen came out, by page id. Its build turn's reply
 * records it, so a page still being built has no entry. */
export function pageBuilds(messages: { metadata?: Record<string, any> }[]): Record<string, boolean> {
	const builds: Record<string, boolean> = {};
	for (const message of messages) {
		const page: BuildPage | undefined = message.metadata?.buildPage;
		if (page && page.built !== undefined) builds[page.page_id] = page.built;
	}
	return builds;
}

export function cardRows(
	meta: { payload?: CardPayload; results?: PageResult[] } = {},
	builds: Record<string, boolean> = {},
): PageCardRow[] {
	const payload = meta.payload || {};
	const rows: PageCardRow[] = [
		...(payload.new_pages || []).map((p) => ({
			key: `new:${withSlash(p.route)}`,
			title: p.title,
			route: withSlash(p.route),
			isNew: true,
			lines: [],
			count: 0,
		})),
		...(payload.pages || []).map((p) => ({
			key: p.page_id,
			pageId: p.page_id,
			title: p.title,
			route: withSlash(p.route),
			isNew: false,
			lines: p.changes || [],
			count: p.change_count || p.changes?.length || 0,
		})),
	];
	// a created page's result carries the id it got
	for (const result of meta.results || []) {
		const key = result.action === "create" ? `new:${withSlash(result.route)}` : result.page_id;
		const row = rows.find((r) => r.key === key);
		if (!row) continue;
		row.result = {
			status: result.status,
			detail: result.detail,
			published: result.published,
			publishFailed: result.publish_failed,
		};
		row.pageId = row.pageId || result.page_id;
		if (result.status === "created" && row.pageId) row.built = builds[row.pageId];
	}
	return rows;
}

//// Neoffice — whole sentences per count (see the import above): upstream's count() glued an English plural on
/** The card asks what it does to which pages, by name when there is one. */
export function cardQuestion(rows: PageCardRow[]): string {
	const created = rows.filter((r) => r.isNew);
	const edited = rows.filter((r) => !r.isNew);
	//// Neoffice — see above: whole sentences per count. Upstream now asks nothing of a lone page (its own row says
	//// it), but the Chat tab's card (noraEditorChat.ts) still asks for one, so the one-page sentences stay.
	const [c, e] = [created.length, edited.length];
	if (c && e) {
		if (c === 1 && e === 1) return __("Create 1 page and change 1 other?");
		if (c === 1) return __("Create 1 page and change {0} others?", [e]);
		if (e === 1) return __("Create {0} pages and change 1 other?", [c]);
		return __("Create {0} pages and change {1} others?", [c, e]);
	}
	if (c === 1) return __("Create the {0} page?", [created[0].title]);
	if (c) return __("Create these {0} pages?", [c]);
	if (e === 1) return __("Apply these changes to {0}?", [edited[0].title]);
	return __("Change these {0} pages?", [e]);
}

//// Neoffice — through __() (see the import above)
/** The apply button names what it does to the pages still ticked. */
export function applyLabel(rows: PageCardRow[]): string {
	const created = rows.filter((r) => r.isNew).length;
	const edited = rows.length - created;
	//// Neoffice — see above: through __()
	if (!rows.length) return __("Apply");
	if (!edited) return created === 1 ? __("Create page") : __("Create {0} pages", [created]);
	if (!created && edited === 1) return __("Apply changes", [], "Page card");
	return __("Apply to {0} pages", [rows.length]);
}

//// Neoffice — one phrase per outcome, joined by « · » (see the import above): upstream glued English pieces with commas
/** An answered card says how it went in one line. */
export function cardOutcome(rows: PageCardRow[], skippedAll: boolean): string {
	//// Neoffice — see above: one phrase per outcome
	if (skippedAll) return __("Skipped, nothing changed");
	const said = (status: PageResultStatus) => rows.filter((r) => r.result?.status === status);
	//// Neoffice — see above: one phrase per outcome
	const [created, changed, failed, skipped] = ["created", "changed", "failed", "skipped"].map((status) =>
		said(status as PageResultStatus),
	);
	// auto-publish put every changed page out
	const published = changed.length > 0 && changed.every((r) => r.result?.published);
	//// Neoffice — see above: one phrase per outcome ("and published" is upstream's auto-publish wording, as whole sentences)
	const parts = [
		created.length === 1 && __("Created the {0} page", [created[0].title]),
		created.length > 1 && __("Created {0} pages", [created.length]),
		changed.length === 1 &&
			(published
				? __("Changed and published the {0} page", [changed[0].title])
				: __("Changed the {0} page", [changed[0].title])),
		changed.length > 1 &&
			(published
				? __("Changed and published {0} pages", [changed.length])
				: __("Changed {0} pages", [changed.length])),
		failed.length && __("{0} failed", [failed.length], "Page card"),
		skipped.length && __("{0} left out", [skipped.length], "Page card"),
	].filter(Boolean) as string[];
	return parts.join(" · ") || __("Applied"); //// Neoffice — see above: one phrase per outcome
}

export const RESULT_ICONS: Record<PageResultStatus, string> = {
	created: "lucide-check text-ink-gray-6",
	changed: "lucide-check text-ink-gray-6",
	skipped: "lucide-minus text-ink-gray-4",
	failed: "lucide-circle-alert text-ink-red-5",
};
