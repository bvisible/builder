//// Neoffice — added file (no upstream equivalent): the Chat tab's page card (upstream 1.39 and 1.40) as Nora's
//// conversation draws it (noraEditorChat.ts). Without it the card read « Confirm this change? », with no page named and
//// no page to leave out, and « Go back » on a turn made on another page restored that page's snapshot here.
import { beforeEach, describe, expect, it, vi } from "vitest";

// the attachments' module brings frappe-ui (its toast), which needs no testing here
vi.mock("@/components/ai/attachments", () => ({ sentAttachmentChips: () => [] }));

import {
	assistantText,
	changeCards,
	visibleMessages,
	type PaintContext,
} from "@/components/ai/noraEditorChat";
import type { ChatMessage } from "@/components/ai/types";

const ctx = (over: Partial<PaintContext> = {}): PaintContext => ({
	assistant: "Nora",
	working: false,
	cancelling: false,
	editingPage: true,
	pageHasDraft: false,
	blockExists: () => true,
	blockLabel: () => "",
	inspect: false,
	pageId: "page-home",
	...over,
});

const message = (id: string, metadata: Record<string, any>, content = ""): ChatMessage =>
	({ id, role: "assistant", content, metadata }) as unknown as ChatMessage;

const payload = {
	new_pages: [{ title: "Careers", route: "careers", brief: "Open positions and how to apply" }],
	pages: [
		{ page_id: "page-home", title: "Home", route: "/", changes: ["Rename Acme to Acme SA"], change_count: 1 },
		{
			page_id: "page-about",
			title: "About",
			route: "about",
			changes: ["Rename Acme", "Rename the team", "New photo", "Shorter intro"],
			change_count: 4,
		},
	],
};

const card = (status: string, extra: Record<string, any> = {}) =>
	message("card", { status, kind: "page_changes", payload, ...extra });

beforeEach(() => {
	(globalThis as any).window = { translated_messages: {} };
});

describe("page card in the Chat tab", () => {
	it("asks what it does to which pages, one card per page", () => {
		const pending = card("pending_action");
		expect(assistantText(pending)).toBe("Create 1 page and change 2 others?");
		const drawn = changeCards(pending, true, ctx())!;
		expect(drawn.cards.map((c) => [c.icon, c.title, c.meta])).toEqual([
			["new", "Careers", "/careers"],
			["page", "Home", "/"],
			["page", "About", "/about"],
		]);
		expect(drawn.cards[0].pill?.label).toBe("New page");
		expect(drawn.cards[2].pill?.label).toBe("4 changes");
		// three change lines, then how many more
		expect(drawn.cards[2].lines).toEqual(["Rename Acme", "Rename the team", "New photo", "And 1 more"]);
		expect(drawn.footer.map((b) => [b.value, b.label])).toEqual([
			["apply", "Apply to 3 pages"],
			["skip", "Skip"],
		]);
		expect(drawn.note).toBe("New pages are built one at a time after you apply.");
	});

	it("leaves a page out, and Apply says what is left", () => {
		const drawn = changeCards(card("pending_action"), true, ctx(), {}, new Set(["new:/careers"]))!;
		expect(drawn.cards[0].pill?.label).toBe("Left out");
		expect(drawn.cards[0].buttons?.map((b) => [b.label, b.value])).toEqual([["Include", "pagerow:new:/careers"]]);
		expect(drawn.cards[1].buttons?.map((b) => b.label)).toEqual(["Leave out"]);
		expect(drawn.footer[0].label).toBe("Apply to 2 pages");
		const none = changeCards(
			card("pending_action"),
			true,
			ctx(),
			{},
			new Set(["new:/careers", "page-home", "page-about"]),
		)!;
		expect(none.footer[0].disabled).toBe(true);
	});

	it("an older card waits no more: no buttons, « Not applied »", () => {
		const drawn = changeCards(card("pending_action"), false, ctx())!;
		expect(drawn.footer).toEqual([]);
		expect(drawn.note).toBe("Not applied");
		expect(drawn.cards.every((c) => !c.buttons?.length)).toBe(true);
	});

	it("says how each page came out, built pages included, and opens the others", () => {
		const applied = card("action_applied", {
			results: [
				{ action: "create", route: "/careers", page_id: "page-careers", status: "created" },
				{ action: "edit", page_id: "page-home", route: "/", status: "changed" },
				{ action: "edit", page_id: "page-about", route: "/about", status: "failed", detail: "the page was deleted" },
			],
		});
		expect(assistantText(applied)).toBe("Created the Careers page · Changed the Home page · 1 failed");
		const building = changeCards(applied, false, ctx())!;
		expect(building.cards.map((c) => c.pill?.label)).toEqual(["Created", "Changed", "Failed"]);
		expect(building.cards[2].lines).toEqual(["the page was deleted"]);
		// the open page has nothing to open, the failed one neither
		expect(building.cards.map((c) => c.buttons?.map((b) => b.value))).toEqual([["page:page-careers"], [], []]);
		const built = changeCards(applied, false, ctx(), { "page-careers": true })!;
		expect(built.cards[0].pill).toEqual({ tone: "success", label: "Built" });
		expect(changeCards(applied, false, ctx(), { "page-careers": false })!.cards[0].pill?.tone).toBe("danger");
	});

	it("a skipped card says so, and its status line is not a second message", () => {
		expect(assistantText(card("action_skipped"))).toBe("Skipped, nothing changed");
		const status = { id: "s", role: "assistant", content: "Skipped. Nothing was changed.", metadata: { card: "card" } };
		expect(visibleMessages([card("action_skipped"), status as unknown as ChatMessage]).map((m) => m.id)).toEqual([
			"card",
		]);
	});

	it("a build turn is its page, building then built", () => {
		const page = { page_id: "page-careers", title: "Careers", route: "careers" };
		const running = message("b", { status: "running", buildPage: page });
		expect(changeCards(running, true, ctx({ working: true }))!.cards[0]).toMatchObject({
			icon: "new",
			title: "Careers",
			meta: "/careers",
			pill: { label: "Building…" },
			buttons: [],
		});
		const done = message("b", { status: "complete", buildPage: { ...page, built: true } });
		expect(changeCards(done, true, ctx())!.cards[0].buttons?.map((b) => b.value)).toEqual(["page:page-careers"]);
	});
});

describe("a turn made on another page", () => {
	const turn = (pageId: string) =>
		message("t", {
			status: "complete",
			revertSnapshot: "snap-1",
			pageId,
			affectedBlocks: [{ block_id: "b1", blockName: "Hero", element: "section", changedProps: ["text"] }],
		});

	it("keeps « Go back » on its own page", () => {
		expect(changeCards(turn("page-home"), true, ctx())!.footer.map((b) => b.value)).toEqual(["revert"]);
	});

	it("offers no « Go back » elsewhere: the snapshot is another page's", () => {
		const drawn = changeCards(turn("page-about"), true, ctx())!;
		expect(drawn.footer).toEqual([]);
		expect(drawn.cards[0].pill?.label).toBe("On another page");
		expect(drawn.cards[0].buttons).toEqual([]);
	});
});
