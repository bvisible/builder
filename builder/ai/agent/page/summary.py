"""A turn's page changes in words, for a round or reply the model left without any."""

from collections import Counter

import frappe  # //// Neoffice — frappe._ below: the summary is words the person reads

# Built the page in one go: a summary of its ops would only count blocks.
GENERATED = "Created the page. Ask me to refine it — adjust styles, add sections, or change the layout."

BLOCK_OPS = (
	("add_block", "added"),
	("update_block", "updated"),
	("remove_block", "removed"),
	("move_block", "moved"),
)
PAGE_OPS = (
	("set_page_blocks", "updated the page"),
	("set_page_script", "added a script"),
	("update_script", "updated a script"),
	("detach_page_script", "removed a script"),
)


def describe_changes(operations: list[dict]) -> str:
	# //// Neoffice — upstream wrote these in English (« Applied 40 changes to the page »), the last words of a turn
	# //// the person reads; translatable now, said in the person's language (run_agent_job sets it). One phrase per
	# //// number (frappe has no plural forms); its {0} lets a language put the number where it goes.
	_ = frappe._

	def count(n: int, one: str, many: str) -> str:
		return (one if n == 1 else many).format(n)

	counts = Counter(op.get("tool_name") for op in operations)
	if counts.get("generate_page"):
		return _(GENERATED)  # //// Neoffice — said in the person's language (see above)
	# //// Neoffice — one translatable phrase per number (see above)
	block_phrases = {
		"add_block": (_("added {0} block"), _("added {0} blocks")),
		"update_block": (_("updated {0} block"), _("updated {0} blocks")),
		"remove_block": (_("removed {0} block"), _("removed {0} blocks")),
		"move_block": (_("moved {0} block"), _("moved {0} blocks")),
	}
	page_phrases = {
		"set_page_blocks": _("updated the page"),
		"set_page_script": _("added a script"),
		"update_script": _("updated a script"),
		"detach_page_script": _("removed a script"),
	}
	parts = [count(n, *block_phrases[name]) for name, _verb in BLOCK_OPS if (n := counts.get(name))]
	parts += [page_phrases[name] for name, _words in PAGE_OPS if counts.get(name)]
	# //// Neoffice — translatable, whole sentences (see above)
	if not parts:
		return count(len(operations), _("Applied {0} change to the page"), _("Applied {0} changes to the page"))
	sentence = parts[0] if len(parts) == 1 else _("{0} and {1}").format(", ".join(parts[:-1]), parts[-1])
	# no trailing period: these render as timeline rows, which carry none
	return sentence[0].upper() + sentence[1:]
