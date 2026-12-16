//// Neoffice — added file (no upstream equivalent). The editor's own `__`: its strings come from its boot call
//// (builder.site_editor.api.boot), so it speaks the same language whether Builder or the shop hosts it.
type Value = string | number | null | undefined;

let messages: Record<string, string> = {};

export function setMessages(next: Record<string, string> | undefined) {
	messages = next || {};
}

export function __(source: string, values: Value[] = [], context?: string): string {
	const translated = (context && messages[`${source}:${context}`]) || messages[source] || source;
	return translated.replace(/\{(\d+)\}/g, (match, index) => String(values[Number(index)] ?? match));
}
