//// Neoffice — added file (no upstream equivalent). Where an entry of a menu may be dropped, and how the tree is drawn.
import { describe, expect, it } from "vitest";
import { branchOffered, dropTarget, flatten, type Entry } from "./model";

const entry = (name: string, children: Entry[] = []): Entry => ({
	name,
	title: name,
	enabled: 1,
	link_type: "",
	link_value: null,
	link_url: null,
	open_in_new_tab: 0,
	kind_label: "",
	link_label: "",
	url: "",
	children,
});

const menu = () => [
	entry("home"),
	entry("products", [entry("new"), entry("drinks", [entry("hot")])]),
	entry("contact"),
];

describe("flatten", () => {
	it("lists the entries in reading order with their level and place", () => {
		const rows = flatten(menu(), "menu", new Set());

		expect(rows.map((row) => [row.entry.name, row.level, row.parent, row.index])).toEqual([
			["home", 1, "menu", 0],
			["products", 1, "menu", 1],
			["new", 2, "products", 0],
			["drinks", 2, "products", 1],
			["hot", 3, "drinks", 0],
			["contact", 1, "menu", 2],
		]);
	});

	it("keeps what stands under a folded entry out of sight", () => {
		const rows = flatten(menu(), "menu", new Set(["products"]));

		expect(rows.map((row) => row.entry.name)).toEqual(["home", "products", "contact"]);
	});
});

describe("dropTarget", () => {
	const rows = () => flatten(menu(), "menu", new Set());

	it("puts an entry before or after another, among its siblings", () => {
		expect(dropTarget(rows(), "contact", "home", "before", 3)).toEqual({ parent: "menu", index: 0 });
		expect(dropTarget(rows(), "home", "contact", "after", 3)).toEqual({ parent: "menu", index: 2 });
		expect(dropTarget(rows(), "new", "drinks", "after", 3)).toEqual({ parent: "products", index: 1 });
	});

	it("puts an entry under another, at the end", () => {
		expect(dropTarget(rows(), "contact", "products", "inside", 3)).toEqual({ parent: "products", index: 2 });
	});

	it("refuses to put an entry into itself or into what stands under it", () => {
		expect(dropTarget(rows(), "products", "products", "inside", 3)).toBeNull();
		expect(dropTarget(rows(), "products", "hot", "after", 3)).toBeNull();
	});

	it("refuses a drop that would make a fourth level", () => {
		expect(dropTarget(rows(), "contact", "hot", "inside", 3)).toBeNull();
		// drinks holds one level: under `new` (level 2) it would reach a fourth
		expect(dropTarget(rows(), "drinks", "new", "inside", 3)).toBeNull();
		expect(dropTarget(rows(), "drinks", "home", "inside", 3)).toEqual({ parent: "home", index: 0 });
	});
});

describe("branchOffered", () => {
	const groups = [
		{ kind: "category", label: "Category", branch_label: "Show its subcategories", items: [] },
		{ kind: "page", label: "Page", items: [] },
	];

	it("offers to show what it contains only for a kind that holds others", () => {
		expect(branchOffered(groups, "category")).toBe("Show its subcategories");
		expect(branchOffered(groups, "page")).toBe("");
		expect(branchOffered(groups, "")).toBe("");
	});
});
