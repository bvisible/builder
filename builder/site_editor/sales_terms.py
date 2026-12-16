# //// Neoffice — added file (no upstream equivalent): the sales terms a buyer accepts, shown on a page of the site.
"""The terms are the ERP's own record (`Terms and Conditions`), the one the checkout makes a buyer accept: a page of
the site shows it, and never a copy that could say something else."""

import frappe
from frappe.utils.html_utils import sanitize_html
from markupsafe import Markup

HOOK = "site_sales_terms"
# what the block of a sales terms page holds: the text is read from the record at every visit
SALES_TERMS_CALL = "{{ neo_sales_terms_html() }}"


def sales_terms() -> dict:
	"""``{"shop", "name", "address"}``. A shop declares its own with the hook ``site_sales_terms`` (the last installed
	wins), with the address of its own page when it has one; else the company's default selling terms."""
	for method in reversed(frappe.get_hooks(HOOK)):
		if found := frappe.get_attr(method)():
			return {"shop": True, "name": None, "address": None, **found}
	name = None
	if frappe.db.exists("DocType", "Terms and Conditions") and frappe.db.exists("DocType", "Company"):
		company = frappe.defaults.get_global_default("company")
		name = company and frappe.db.get_value("Company", company, "default_selling_terms")
	return {"shop": False, "name": name, "address": None}


def shop_terms() -> str | None:
	"""The record a shop's checkout makes a buyer accept. Without a shop the ERP only has its default selling terms,
	which are often the closing sentence of a quote: they are offered as a source, never chosen for the person."""
	terms = sales_terms()
	return terms["name"] if terms["shop"] else None


def terms_text(name: str | None = None) -> str:
	name = name or sales_terms()["name"]
	return (name and frappe.db.get_value("Terms and Conditions", name, "terms")) or ""


def neo_sales_terms_html() -> Markup:
	"""Jinja, in the block of a sales terms page: the text of the record."""
	return Markup(sanitize_html(terms_text(), always_sanitize=True))
