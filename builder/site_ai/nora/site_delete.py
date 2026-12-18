# //// Neoffice — added file (no upstream equivalent): a site deleted by the person who runs it, from the desk or on Nora's card (2026-11-18).
"""Deleting a site, from the desk or from Nora.

A site could only be emptied by hand: its record refused to go while its pages linked to it, and a person who wanted to start
again had someone delete the pages one by one; the conversation that built the site went with its home page, the texts the
person had pasted into it included. Now:

* deleting the site record deletes its pages first (to the trash, where an administrator can restore them) and its header and
  footer; the conversations with Nora are kept, archived. The theme's own guard still refuses the only site of an instance;
* Nora proposes to delete a site (`delete_site`), and the person's click deletes it: the tool raises a confirm card
  (builder.ai.agent.pending) whose question the code writes, and the deletion runs when the person applies it
  (`apply_delete_site`, from confirm_pending_settings), with their own rights. The only site of an instance is emptied
  instead (its pages go, the site stays, ready to be built again).

The first version let the model confirm: it asked, then had to call the tool again after the person's yes. In the
Website space's Nora tab the model answered « the site has been deleted » without calling it (18.11): nothing was
deleted. A deletion is no longer a word of the model."""

import frappe
from frappe import _

from builder.ai.agent import pending
from builder.ai.agent.pending import PendingAction
from builder.ai.agent.registry import Tool

VARIANT = "Website Header Footer Variant"
KIND = "delete_site"


def pages_of(site: str) -> list[dict]:
	return frappe.get_all(
		"Builder Page",
		filters={"neo_website_profile": site, "is_template": 0},
		fields=["name", "page_title", "route"],
		order_by="creation asc",
	)


def keep_the_conversations(site: str, page_names: list[str]) -> int:
	"""The conversations with Nora about this site and on its pages, detached and archived instead of deleted with them
	(Builder Page.on_trash deletes the chats at a page's home, upstream's). Detached: the home of a chat with no place, the
	dashboard, as upstream's own patch gives it."""
	from builder.ai.session import page_home
	from builder.site_ai.nora.site_chat import site_home

	homes = [site_home(site) if site else "", *(page_home(name) for name in page_names)]
	homes = [home for home in homes if home]
	if not homes:
		return 0
	sessions = frappe.get_all("Builder AI Session", filters={"home": ("in", homes)}, pluck="name")
	for name in sessions:
		frappe.db.set_value(
			"Builder AI Session", name, {"home": "dashboard", "status": "Archived"}, update_modified=False
		)
	return len(sessions)


def let_go_of_the_pages(site: str, page_names: list[str]) -> list[str]:
	"""The site record's own links to these pages (its home page) emptied, so that the pages can go: frappe refuses to delete a page a
	record still links, and a site's record links its home (2026-11-18: 74 of 87 test sites refused to go, their pages untouched)."""
	if not page_names or not frappe.db.exists("Website Profile", site):
		return []
	cleared = []
	for field in frappe.get_meta("Website Profile").get(
		"fields", {"fieldtype": "Link", "options": "Builder Page"}
	):
		if frappe.db.get_value("Website Profile", site, field.fieldname) in page_names:
			frappe.db.set_value("Website Profile", site, field.fieldname, None, update_modified=False)
			cleared.append(field.fieldname)
	return cleared


def remove_pages(site: str) -> dict:
	"""Every page of the site to the trash, its conversations kept. The caller checked the person may do it."""
	pages = pages_of(site)
	kept = keep_the_conversations(site, [page.name for page in pages])
	let_go_of_the_pages(site, [page.name for page in pages])
	for page in pages:
		frappe.delete_doc("Builder Page", page.name, ignore_permissions=True, ignore_missing=True)
	return {"pages": len(pages), "conversations_kept": kept}


FORM = "Site Form"


def forms_of(site: str) -> list[str]:
	"""The site's own forms (the theme's Site Form: its contact form, made by the build), where the instance keeps them."""
	if not frappe.db.exists("DocType", FORM) or not frappe.get_meta(FORM).has_field("profile"):
		return []
	return frappe.get_all(FORM, filters={"profile": site}, pluck="name")


def remove_forms(site: str) -> int:
	"""The site's forms to the trash. A form held the site's record (18.11, osiris: a site built with its contact page refused
	to go, LinkExistsError); the messages it received are kept, they name the form in plain text (Website Message)."""
	names = forms_of(site)
	for name in names:
		frappe.delete_doc(FORM, name, ignore_permissions=True, ignore_missing=True)
	return len(names)


def on_profile_trash(doc, method=None):
	"""doc_events: a site record that goes takes its pages, its header and footer and its forms with it. Run after the theme's
	guard (the record's own on_trash), which refuses the only site; frappe checks the links after on_trash, so the pages and the
	forms no longer hold it."""
	removed = remove_pages(doc.name)
	forms = remove_forms(doc.name)
	if frappe.db.exists("DocType", VARIANT) and frappe.db.exists(VARIANT, doc.name):
		frappe.delete_doc(VARIANT, doc.name, ignore_permissions=True, ignore_missing=True)
	frappe.logger("builder").info(
		f"site {doc.name} deleted with {removed['pages']} pages and {forms} forms, {removed['conversations_kept']} conversations kept"
	)


def _only_site(site: str) -> bool:
	return not frappe.db.exists("Website Profile", {"name": ["!=", site]})


def may_delete(site: str, only: bool | None = None) -> bool:
	"""The right to delete the site, or, for the only site of an instance (emptied, never deleted), its pages."""
	only = _only_site(site) if only is None else only
	if frappe.has_permission("Website Profile", "delete", doc=site):
		return True
	return bool(only and frappe.has_permission("Builder Page", "delete"))


def _site_of(ctx, args: dict) -> str | None:
	site = (args.get("website_profile") or "").strip()
	page_id = getattr(getattr(ctx, "workspace", ctx), "page_id", None)
	if not site and page_id:
		site = frappe.db.get_value("Builder Page", page_id, "neo_website_profile") or ""
	return site or None


def question(site: str, pages: list, only: bool) -> str:
	"""The card's question, in the person's language, written by the code: the site and its pages as they are."""
	titles = ", ".join(p.page_title or p.route or p.name for p in pages[:6]) + (
		" …" if len(pages) > 6 else ""
	)
	if only:
		return _(
			"Empty the site « {0} »? It is the only site of this instance: its {1} page(s) ({2}) go to the trash, where an "
			"administrator can restore them, and the site stays, ready to be built again."
		).format(site, len(pages), titles or "-")
	asked = _(
		"Delete the site « {0} »? Its {1} page(s) ({2}) go to the trash, where an administrator can restore them, and its "
		"header and footer are removed. Your conversations with Nora are kept."
	).format(site, len(pages), titles or "-")
	# //// Neoffice — its forms go with it (remove_forms, 18.11), and the card says so
	forms = len(forms_of(site))
	if forms:
		asked += " " + _("Its {0} form(s) go to the trash too; the messages already received are kept.").format(forms)
	return asked


def request_delete_site(ctx, args: dict) -> str | PendingAction:
	"""Check the proposal and raise the confirm card; nothing is deleted until the person applies it."""
	if not frappe.db.exists("DocType", "Website Profile"):
		return (
			"DECLINED: this instance keeps no site records: its pages are deleted one by one in the Builder."
		)
	site = _site_of(ctx, args or {})
	if not site or not frappe.db.exists("Website Profile", site):
		return "DECLINED: name the site to delete (website_profile): the open page belongs to none."
	only = _only_site(site)
	if not may_delete(site, only):
		return "DECLINED: this person may not delete this site: the site's administrator (or a website manager) can, from the desk or here."
	pages = pages_of(site)
	asked = question(site, pages, only)
	return PendingAction(
		asked,
		{
			"site": site,
			"only": only,
			"page": getattr(ctx.workspace, "page_id", None) or "",
			# the realtime channel of this conversation: the editor's page, or the conversation in the Nora tab
			"channel": ctx.events.channel or "",
			"question": asked,
		},
	)


def apply_delete_site(payload: dict) -> str:
	"""The person applied the card: the site goes (or is emptied, when it is the only one), with their own rights."""
	site = (payload or {}).get("site") or ""
	if not site or not frappe.db.exists("Website Profile", site):
		frappe.throw(_("This site no longer exists."))
	only = _only_site(site)
	if not may_delete(site, only):
		frappe.throw(_("You may not delete this site."), frappe.PermissionError)
	if only:
		removed = remove_pages(site)
		return _(
			"The {0} page(s) of « {1} » are in the trash, where an administrator can restore them; the site stays, empty, "
			"ready to be built again."
		).format(removed["pages"], site)
	pages = len(pages_of(site))
	# //// Neoffice — a record that still uses the site (its orders, its articles, an invitation) refuses the deletion: said plainly,
	# //// nothing removed, instead of an error the card swallowed (18.11, osiris: the person clicked twice and saw nothing)
	frappe.db.savepoint("delete_site")
	try:
		frappe.delete_doc("Website Profile", site)
	except frappe.LinkExistsError as e:
		frappe.db.rollback(save_point="delete_site")
		frappe.clear_messages()
		return _("The site « {0} » is not deleted, and nothing was removed: {1}").format(
			site, frappe.utils.strip_html(str(e) or "").strip() or _("another record still uses it.")
		)
	return _(
		"The site « {0} » is deleted: its {1} page(s) are in the trash, where an administrator can restore them, its "
		"header and footer are removed, and your conversations with Nora are kept."
	).format(site, pages)


def page_gone(payload: dict) -> dict | None:
	"""After the card was applied: whether the page the conversation was on went with the site, and the site that stays
	emptied (where a new one starts). The screen that applied the card reads it in confirm_pending_settings' answer: the
	editor opens its window (« Build a new site »), the Website space's Nora tab puts its button under the answer."""
	page = (payload or {}).get("page")
	if not page or frappe.db.exists("Builder Page", page):
		return None
	site = (payload or {}).get("site")
	return {"site": site if site and frappe.db.exists("Website Profile", site) else None}


def tell_the_screens(payload: dict, session: str | None = None) -> dict | None:
	"""page_gone, also said on the conversation's channel after the commit: another screen open on that page or that
	conversation (a second tab) hears that its page went, as the screen that applied the card reads it in its answer."""
	gone = page_gone(payload)
	channel = (payload or {}).get("channel")
	if gone is not None and channel:
		frappe.publish_realtime(
			f"ai_chat_refetch_{channel}",
			{"resources": ["page_gone"], "site": gone["site"], "session_id": session},
			user=frappe.session.user,
			after_commit=True,
		)
	return gone


delete_site = Tool(
	name="delete_site",
	side="terminal",
	label=("Deleting the site", "Deleted the site"),
	# upstream's approval model: the loop calls needs_approval and ends the turn on the card; Apply runs the handler
	needs_approval=request_delete_site,
	handler=pending.apply_delete_site,
	description=(
		"Delete a whole website when the person asks for it (« supprime mon site », « je veux repartir de zéro »): its pages to the "
		"trash, its header and footer, and the site itself; the only site of an instance is emptied instead, ready to be built again. "
		"It shows the person a card that names what goes and ends your turn: the site is deleted only when they click its button. "
		"Never say it is deleted before that."
	),
	parameters={
		"type": "object",
		"properties": {
			"website_profile": {
				"type": "string",
				"description": "The site to delete; leave it out for the site of the open page.",
			},
		},
	},
)

TOOLS = [delete_site]
