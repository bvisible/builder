# //// Neoffice — added file (no upstream equivalent): the pages written before the site grid go on it.
# A page generated before the grid carries its container as a literal width inside a section that carries
# the side padding, so its text starts left of the header's (builder/site_ai/nora/adopt.py, align_pages_to_grid).
# The container takes the site's grid handles and its gutters, its section gives up the side padding.
# Idempotent; a site without grid tokens is left alone.
import frappe


def execute():
	from builder.site_ai.nora.adopt import align_everywhere

	if not frappe.db.exists("DocType", "Website Header Footer Config"):
		return
	try:
		reports = align_everywhere()
	except Exception:
		frappe.log_error("Aligning the pages on the site grid failed", frappe.get_traceback())
		return
	summary = "; ".join(
		f"{r.get('profile') or 'main site'}: "
		+ (
			r.get("skipped")
			or f"{r.get('pages_changed')}/{r.get('pages')} pages, {r.get('containers')} containers"
		)
		for r in reports
	)
	frappe.logger().info("pages aligned on the site grid — " + summary)
