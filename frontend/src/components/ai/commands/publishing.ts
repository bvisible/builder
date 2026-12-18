import useBuilderStore from "@/stores/builderStore";
import { getErrorMessage } from "@/utils/helpers";
import { toast } from "frappe-ui";
//// Neoffice — the assistant is named by the instance, not "Bob" (a client sees these words)
import { assistantName } from "@/utils/neofficeBoot";

/** Flip whether Bob's finished edits publish themselves: the user's own choice, kept on the server. */
export async function toggleAutoPublish(): Promise<void> {
	const builderStore = useBuilderStore();
	const on = !builderStore.aiAutoPublish;
	try {
		await builderStore.setAIAutoPublish(on);
	} catch (error) {
		toast.error(getErrorMessage(error, "Couldn't change auto-publish"));
		return;
	}
	//// Neoffice — the assistant's name comes from the instance (assistantName), upstream's "Bob" is the fallback
	const name = assistantName("Bob");
	toast.success(on ? `${name}'s edits now go live by themselves` : `${name}'s edits now wait for you to publish`);
}
