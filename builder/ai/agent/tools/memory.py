"""Durable agent memory — small facts Bob keeps across every chat on this site.

One Builder AI Memory doc = one self-contained fact (a brand detail, a standing
preference, a correction). The whole registry is injected into the agent's
context each turn (see context.MemoryContext), so remembering is
write-only here: the model never needs a read tool."""

from typing import TYPE_CHECKING

import frappe

from builder.ai.agent.registry import Tool

if TYPE_CHECKING:
	from builder.ai.agent.registry import ToolContext

DOCTYPE = "Builder AI Memory"
MAX_MEMORIES = 50
MAX_FACT_CHARS = 500


# //// Neoffice ▼▼▼ — added (2026-12-25): an instance can serve several sites, each a business of its own, and the registry was one for all
# //// of them: the assistant that built the site of a sports hall was given the facts of a lifestyle brand built three months before. A
# //// fact is kept under the name of the site it was said on, and read on that site only; an older one, kept under no name, is still
# //// read everywhere, with the name of the open site beside it.
OF_A_SITE = "Site '{0}': "


def site_of(page_id: str | None) -> str | None:
	"""The site the page belongs to on an instance that serves several, None where there is one."""
	from builder.site_ai.nora.prompts import page_profile

	try:
		if frappe.db.exists("DocType", "Website Profile") and frappe.db.count("Website Profile") > 1:
			return page_profile(page_id)
	except Exception as e:
		frappe.log_error("Assistant memory: site unread", str(e))
	return None


def _of_another_site(content: str, site: str | None) -> bool:
	if not (content or "").startswith(OF_A_SITE.split("{0}")[0]):
		return False
	return not (site and content.startswith(OF_A_SITE.format(site)))


def memory_context(page_id: str | None = None) -> str:
	"""The saved facts as a context block, one line per memory with its id (the
	handle `remember(forget=...)` takes). Empty string when nothing is saved."""
	site = site_of(page_id)  # //// Neoffice — see OF_A_SITE above
	rows = frappe.get_all(DOCTYPE, fields=["name", "content"], order_by="creation asc", limit=MAX_MEMORIES)
	rows = [r for r in rows if not _of_another_site(r.content, site)]  # //// Neoffice — see OF_A_SITE above
	if not rows:
		return ""
	lines = [f"- [{r.name}] {r.content}" for r in rows]
	if site:  # //// Neoffice — see OF_A_SITE above
		lines.append(
			f"(This instance serves several sites, and the open page belongs to '{site}': a fact above that names another site or another "
			"business is about that one, never use it here.)"
		)
	return (
		"Saved memory — durable facts from past conversations on this site. "
		"Apply them without being asked; update stale ones with the remember tool:\n" + "\n".join(lines)
	)


# //// Neoffice ▲▲▲


def run_remember(ctx: "ToolContext", args: dict) -> str:
	fact = (args.get("fact") or "").strip()
	forget = (args.get("forget") or "").strip()
	if not fact and not forget:
		return "FAILED: pass `fact` (to save) and/or `forget` (a memory id to delete)."
	parts = []
	if forget:
		parts.append(forget_memory(forget))
	if fact:
		# //// Neoffice — kept under the name of its site (OF_A_SITE above)
		site = site_of(getattr(ctx.workspace, "page_id", None))
		parts.append(
			save_fact(
				OF_A_SITE.format(site) + fact
				if site and not fact.startswith(OF_A_SITE.format(site))
				else fact
			)
		)
	return " ".join(parts)


def forget_memory(memory_id: str) -> str:
	if not frappe.db.exists(DOCTYPE, memory_id):
		return f"FAILED: no memory '{memory_id}' — ids are in your Saved memory context."
	frappe.delete_doc(DOCTYPE, memory_id, ignore_permissions=True)
	return f"Forgot [{memory_id}]."


def save_fact(fact: str) -> str:
	if len(fact) > MAX_FACT_CHARS:
		return f"FAILED: keep a fact under {MAX_FACT_CHARS} characters — one self-contained sentence or two."
	if existing := frappe.db.get_value(DOCTYPE, {"content": fact}):
		return f"Already remembered as [{existing}]."
	if frappe.db.count(DOCTYPE) >= MAX_MEMORIES:
		return (
			f"FAILED: memory is full ({MAX_MEMORIES} facts). Forget an outdated one first "
			"(remember with forget=<id>)."
		)
	doc = frappe.get_doc({"doctype": DOCTYPE, "content": fact}).insert(ignore_permissions=True)
	return f"Remembered [{doc.name}]."


remember_tool = Tool(
	name="remember",
	label=("Saving a note for next time", "Saved a note for next time"),
	side="server",
	description=(
		"Save a durable fact to your persistent memory, shared by every future chat on this site — "
		"or delete a stale one. Use it when the user states something that should outlive this "
		"conversation: the brand's name/story/voice, a standing preference ('always use metric', "
		"'never stock photos'), a correction to how you work. ONE short self-contained fact per call. "
		"Do NOT save one-off instructions, page-specific details, or anything the site's pages and "
		"design tokens already record."
	),
	parameters={
		"type": "object",
		"properties": {
			"fact": {
				"type": "string",
				"description": 'The fact to save, phrased to stand alone (e.g. "The owner\'s name is Meera; she prefers Hindi headings with English body text.").',
			},
			"forget": {
				"type": "string",
				"description": "Id of a saved memory to delete (from the Saved memory context). Pass together with `fact` to replace it.",
			},
		},
	},
	handler=run_remember,
)

TOOLS = [remember_tool]
