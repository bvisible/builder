//// Neoffice — added file (no upstream equivalent). The editor speaks the language its boot call returns, never
//// the one of the app that hosts it: the shop's own dictionary does not carry the Builder's strings.
import { describe, expect, test } from "vitest";
import { __, setMessages } from "./translate";

describe("the site editor's translator", () => {
	test("a string is translated, with its numbered values", () => {
		setMessages({ "{0} entries": "{0} entrées" });
		expect(__("{0} entries", [3])).toBe("3 entrées");
	});

	test("a string without a translation stays in English", () => {
		setMessages({});
		expect(__("Footer")).toBe("Footer");
	});

	test("a string with a context takes the translation of that context", () => {
		setMessages({ "Page:Website": "Page du site", Page: "Page" });
		expect(__("Page", [], "Website")).toBe("Page du site");
	});
});
