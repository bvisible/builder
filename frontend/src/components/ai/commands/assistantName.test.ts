//// Neoffice — added file (no upstream equivalent): the words the command menu and its toasts show a client name the
//// assistant the instance gives (here "Nora"), never upstream's own "Bob".
import { afterEach, describe, expect, it, vi } from "vitest";

const toast = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn(), warning: vi.fn() }));
vi.mock("frappe-ui", () => ({ call: vi.fn(), toast }));
const store = vi.hoisted(() => ({ aiAutoPublish: false, setAIAutoPublish: vi.fn(async () => {}) }));
vi.mock("@/stores/builderStore", () => ({ default: () => store }));
vi.mock("@/utils/helpers", () => ({ getErrorMessage: (_: unknown, fallback: string) => fallback }));
vi.mock("@/components/ai/commands/chats", () => ({ chatsLevel: vi.fn() }));
vi.mock("@/components/ai/commands/effort", () => ({ effortLevel: vi.fn() }));
vi.mock("@/components/ai/commands/models", () => ({ modelLevel: vi.fn() }));
vi.mock("@/components/ai/commands/providers", () => ({ providersLevel: vi.fn() }));
vi.mock("@/components/ai/commands/shared", () => ({ api: vi.fn() }));

import { registerBobCommands } from "@/components/ai/bobCommands";
import { catalogLevel } from "@/components/ai/commands/addModel";
import { toggleAutoPublish } from "@/components/ai/commands/publishing";
import { slashCommands } from "@/components/ai/slashCommands";

const boot = () => {
	(globalThis as any).window = { assistant_name: "Nora", capabilities: { ai: { assistant_name: "Nora" } } };
};

describe("the words shown to a client name the assistant the instance gives", () => {
	afterEach(() => {
		delete (globalThis as any).window;
		toast.success.mockClear();
		store.aiAutoPublish = false;
	});

	it("the auto-publish toast", async () => {
		boot();
		await toggleAutoPublish();
		expect(toast.success).toHaveBeenCalledWith("Nora's edits now go live by themselves");
		store.aiAutoPublish = true;
		await toggleAutoPublish();
		expect(toast.success).toHaveBeenLastCalledWith("Nora's edits now wait for you to publish");
	});

	it("the effort command's description", () => {
		boot();
		const unregister = registerBobCommands({} as any);
		const effort = slashCommands.all.value.find((command) => command.name === "effort");
		expect(effort?.description).toBe("How hard Nora thinks");
		unregister();
	});

	it("the empty catalogue of a provider", () => {
		boot();
		expect(catalogLevel({} as any, "OpenRouter").empty).toBe("Nothing else on OpenRouter can drive Nora.");
	});

	it("keeps upstream's own name where the instance gives none", async () => {
		(globalThis as any).window = { capabilities: { ai: {} } };
		await toggleAutoPublish();
		expect(toast.success).toHaveBeenCalledWith("Bob's edits now go live by themselves");
	});
});
