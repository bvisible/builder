//// Neoffice — added file (no upstream equivalent): what an answered card reads back (cardAnswers.ts). The bubble under an
//// answered card is hidden, so what the card cuts is lost to the person who wrote it.
import { describe, expect, it } from "vitest";

import { cardAnswers } from "@/components/ai/cardAnswers";

const pages = [
	{ kind: "choices", label: "Pages", multi: true, options: [{ label: "Home" }, { label: "Contact: reach us" }] },
	{ kind: "actions", buttons: [{ label: "Continue" }] },
];

describe("an answered card with one question", () => {
	it("reads back whole what the person typed instead of tapping", () => {
		const typed = "I need six pages: Home, Adults, Children.\nPRICES: 49 per person.";
		expect(cardAnswers(pages, typed)).toEqual([{ question: "Pages", answer: typed }]);
	});

	it("reads back the option that was tapped, without its description", () => {
		expect(cardAnswers(pages, "Home: the showcase")).toEqual([{ question: "Pages", answer: "Home" }]);
		expect(cardAnswers(pages, "Home")).toEqual([{ question: "Pages", answer: "Home" }]);
	});

	it("keeps an option whose own label holds a colon", () => {
		expect(cardAnswers(pages, "Contact: reach us: the form")).toEqual([
			{ question: "Pages", answer: "Contact: reach us" },
		]);
	});

	it("still pairs the labelled lines of a card that was submitted", () => {
		expect(cardAnswers(pages, "Continue\nPages: Home, Contact")).toEqual([
			{ question: "Pages", answer: "Home, Contact" },
		]);
	});
});
