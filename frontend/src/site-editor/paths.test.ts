//// Neoffice — added file (no upstream equivalent). The direct links of the site editor: the same address
//// segments are read in Builder (/builder/dashboard/site/…) and in the shop (/commera/storefront/site/…).
import { describe, expect, test } from "vitest";
import { parsePath, pathFor } from "./paths";

describe("the site editor's direct links", () => {
	test("a bare address opens the menus", () => {
		expect(parsePath([])).toEqual({ tab: "menus", element: "" });
	});

	test("a tab and an element are read from the address", () => {
		expect(parsePath(["pages", "page-0001"])).toEqual({ tab: "pages", element: "page-0001" });
	});

	test("an unknown tab opens the menus and forgets the element", () => {
		expect(parsePath(["unknown", "page-0001"])).toEqual({ tab: "menus", element: "" });
	});

	test("an element written with a slash stays one element", () => {
		expect(parsePath(["pages", "legal", "privacy"])).toEqual({ tab: "pages", element: "legal/privacy" });
	});

	test("an address is written back from a tab and an element", () => {
		expect(pathFor("footer")).toEqual(["footer"]);
		expect(pathFor("pages", "legal/privacy")).toEqual(["pages", "legal", "privacy"]);
	});
});
