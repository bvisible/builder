import { chatsLevel } from "@/components/ai/commands/chats";
import { effortLevel } from "@/components/ai/commands/effort";
import { modelLevel } from "@/components/ai/commands/models";
import { providersLevel } from "@/components/ai/commands/providers";
import { toggleAutoPublish } from "@/components/ai/commands/publishing";
import type { BobContext } from "@/components/ai/commands/shared";
import { slashCommands, type SlashCommand } from "@/components/ai/slashCommands";
//// Neoffice — whether the host lets this user pick the model (see the composer in BuilderAIChatPanel.vue), and the
//// name of the assistant the instance gives (a client sees the menu's words, so they never say "Bob")
import { assistantName, showModelPicker } from "@/utils/neofficeBoot";

/** Bob's built-in "/" commands. Returns the unregister for when the chat panel unmounts. */
export function registerBobCommands(ctx: BobContext): () => void {
	const commands: SlashCommand[] = [
		{
			name: "model",
			description: "Switch model",
			icon: "lucide-cpu",
			submenu: true,
			run: (arg) => modelLevel(ctx, arg),
		},
		{
			name: "effort",
			aliases: ["thinking", "think"],
			//// Neoffice — the assistant's name comes from the instance (assistantName), upstream's "Bob" is the fallback
			description: `How hard ${assistantName("Bob")} thinks`,
			icon: "lucide-brain",
			submenu: true,
			run: () => effortLevel(ctx),
		},
		{
			name: "autopublish",
			aliases: ["publishing"],
			description: "Turn auto-publish on or off",
			icon: "lucide-cloud-upload",
			run: () => toggleAutoPublish(),
		},
		{
			name: "providers",
			submenu: true,
			aliases: ["credits", "connect", "setup"],
			description: "Connect providers, see credits",
			icon: "lucide-server",
			run: () => providersLevel(ctx),
		},
		{
			name: "chats",
			submenu: true,
			aliases: ["history", "resume"],
			description: "Your chats",
			icon: "lucide-history",
			run: () => chatsLevel(ctx),
		},
		{
			name: "plugin",
			aliases: ["tool", "extend"],
			description: "Build a tool for this editor",
			icon: "lucide-plug",
			run: (arg) => {
				const build = (idea: string) => ctx.chat.selectOption(`Build an editor plugin: ${idea.trim()}`);
				if (arg.trim()) return build(arg);
				return {
					title: "New editor plugin",
					note: "Only you get it, until you share it.",
					input: { placeholder: "What should it do? e.g. list images without alt text", submit: build },
				};
			},
		},
		{
			name: "new",
			aliases: ["clear"],
			description: "New chat",
			icon: "lucide-plus",
			run: () => ctx.chat.newSession(),
		},
	];
	//// Neoffice — on a managed instance the model is the host's choice: a client has no "/model" to switch it and no
	//// "/providers" to connect a key of their own (the 1.36 menu moved both out of the composer, where we hid them).
	const hostChoosesTheModel = !showModelPicker();
	const offered = commands.filter((command) => !(hostChoosesTheModel && ["model", "providers"].includes(command.name)));
	const unregisters = offered.map((command) => slashCommands.register(command));
	return () => unregisters.forEach((unregister) => unregister());
}
