//// Neoffice — added file (no upstream equivalent). The editor's calls to the server: it brings its own, so that the
//// same bundle works in Builder and in the shop.
export type Call = <T = unknown>(method: string, args?: Record<string, unknown>) => Promise<T>;

/** What the server said went wrong, in the words it chose for the person. */
export function serverMessage(body: { _server_messages?: string; exception?: string } | null): string {
	try {
		const [first] = JSON.parse(body?._server_messages || "[]") as string[];
		if (first) return String(JSON.parse(first).message || "").replace(/<[^>]*>/g, "");
	} catch {
		// not a list of messages: the generic sentence is said instead
	}
	return "";
}

export function caller(csrfToken: string | undefined, failed: string): Call {
	return async <T>(method: string, args: Record<string, unknown> = {}) => {
		const response = await fetch(`/api/method/${method}`, {
			method: "POST",
			headers: {
				"Content-Type": "application/json",
				Accept: "application/json",
				...(csrfToken ? { "X-Frappe-CSRF-Token": csrfToken } : {}),
			},
			body: JSON.stringify(args),
		});
		const body = await response.json().catch(() => null);
		if (!response.ok) throw new Error(serverMessage(body) || failed);
		return body?.message as T;
	};
}
