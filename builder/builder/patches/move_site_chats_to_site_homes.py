# //// Neoffice — added file (no upstream equivalent): the Website tab's conversations live at a home of their own.
# Upstream's move_ai_sessions_to_homes gave every chat the home "page:<its page>": the tab's conversations too, which were
# anchored on the site's home page. A conversation of the tab is told by the `siteChat` mark of its messages (the site);
# its home becomes "site:<profile>" (builder.site_ai.nora.site_chat.site_home), so the editor's lists stop at its own
# chats and the tab's list is the chats at the site's home. Idempotent.
import frappe

SESSION = "Builder AI Session"
MESSAGE = "Builder AI Message"
MARK = "siteChat"


def execute():
	from builder.ai.session import AISession
	from builder.site_ai.nora.site_chat import site_home

	if not frappe.db.has_column(SESSION, "home"):
		return
	messages = frappe.get_all(
		MESSAGE,
		filters={"role": "user", "metadata_json": ["like", f'%"{MARK}":%']},
		fields=["session", "metadata_json"],
		order_by="creation asc",
		limit_page_length=0,
	)
	# the latest marked message of a conversation says its site
	sites = {message.session: AISession.load_metadata(message.metadata_json).get(MARK) or None for message in messages}
	for session, profile in sites.items():
		home = site_home(profile)
		if frappe.db.get_value(SESSION, session, "home") != home:
			frappe.db.set_value(SESSION, session, "home", home, update_modified=False)
