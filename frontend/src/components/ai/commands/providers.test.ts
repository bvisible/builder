//// Neoffice — added file (no upstream equivalent): upstream's provider screen of the command menu read `included`, a
//// name nothing defined, so opening a provider threw a ReferenceError. The site's own provider is told by its row.
import { describe, expect, it, vi } from "vitest";

vi.mock("frappe-ui", () => ({ call: vi.fn(), toast: { success: vi.fn(), error: vi.fn() } }));
vi.mock("@/components/ai/commands/addModel", () => ({ catalogLevel: vi.fn() }));
vi.mock("@/components/ai/commands/connect", () => ({
	chatGPTLevel: vi.fn(),
	connectLevel: vi.fn(),
	keyLevel: vi.fn(),
}));
vi.mock("@/components/ai/commands/shared", () => ({
	api: vi.fn(),
	confirmLevel: vi.fn(),
	creditsLabel: vi.fn(),
	withCredits: vi.fn(),
}));

const registry = vi.hoisted(() => ({
	providers: [] as any[],
	models: [] as any[],
}));
vi.mock("@/data/aiModels", () => ({
	aiProviders: { get data() { return registry.providers; } },
	aiModels: { get data() { return registry.models; } },
	reloadAIRegistry: vi.fn(async () => {}),
}));

import { providerLevel } from "@/components/ai/commands/providers";

const keysOf = async (name: string) => {
	const level = providerLevel({} as any, name);
	const items = await (level.items as () => Promise<{ key: string }[]>)();
	return items.map((item) => item.key);
};

describe("the provider screen of the command menu", () => {
	it("opens, and offers to add a model to a provider someone connected", async () => {
		registry.providers = [{ name: "own-gateway", provider_name: "Own gateway", enabled: 1, from_site_config: 0 }];
		registry.models = [];
		expect(await keysOf("own-gateway")).toEqual(
			expect.arrayContaining(["add", "refresh", "enabled", "key", "delete"]),
		);
	});

	it("offers no model to add on the site's own provider: its host already lists every model it serves", async () => {
		registry.providers = [{ name: "site", provider_name: "Site", enabled: 1, from_site_config: 1 }];
		registry.models = [];
		const keys = await keysOf("site");
		expect(keys).not.toContain("add");
		expect(keys).toEqual(expect.arrayContaining(["refresh", "enabled", "key", "delete"]));
	});
});
