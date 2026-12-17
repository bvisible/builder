//// Neoffice — added file (no upstream equivalent). The editor is drawn with the host's theme variables: a name the
//// hosts no longer define falls back to a light value, and the dark theme then writes light text on a light card.
import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, test } from "vitest";

const css = readFileSync(path.join(__dirname, "styles.css"), "utf-8");

describe("the site editor's colours follow the host's theme", () => {
	test("a surface or a text never asks a name frappe-ui 1 dropped without the new one first", () => {
		expect(css.match(/(?<!var\(--surface-base, )var\(--surface-white/g)).toBeNull();
		expect(css.match(/var\(--ink-white/g)).toBeNull();
	});

	test("a coloured text takes a step of its scale that can be read", () => {
		expect(css.match(/color:\s*var\(--ink-(green|red|amber)-[1-5]\b/g)).toBeNull();
	});

	test("no background is a fixed light colour, apart from the knob of a switch", () => {
		expect(css.match(/background(-color)?:\s*#[0-9a-f]{3,8}/gi)).toEqual(["background: #fff"]);
		expect(css.match(/var\(--signal-50\b/g)).toBeNull();
	});

	test("the main button is ink, in both themes", () => {
		const rule = /\.nse-button-ink\s*\{[^}]*\}/.exec(css)?.[0] ?? "";
		expect(rule).toContain("background: var(--ink-gray-9");
		expect(rule).toContain("color: var(--ink-base");
	});
});

describe("the drawer of an entry", () => {
	const rule = (name: string) => new RegExp(`\\.${name}\\s*\\{[^}]*\\}`).exec(css)?.[0] ?? "";

	test("its fields column may shrink below its longest word, so a long title never sends the side card under it", () => {
		expect(rule("nse-drawer-main")).toContain("min-width: 0");
	});

	test("a title made of one long word wraps", () => {
		expect(rule("nse-drawer-title")).toContain("overflow-wrap: anywhere");
	});
});
