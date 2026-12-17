# //// Neoffice — added file (no upstream equivalent): the blocks a shop's own footer had and the site footer did not.
"""Contact, free opening hours, payment methods and VAT number, as the footer draws them.

A shop's footer showed each of these when it was filled; the Builder's showed none of them, so a shop could not move to
the Builder's footer without losing them. Here each block is drawn when it has something to say (the contact only when it
is also switched on, because the business details are on file on most sites and a footer must not change by itself).
What a person types is text: the template escapes it, the editor strips markup from it, and a picture is drawn only when
it is a public file of the site."""

import re

#: what belongs to one site's business: a site made from another site's settings starts without them, because another
#: business's VAT number, hours or payment methods on a site are worse than an empty field
OWN_TO_THE_SITE = ("show_footer_contact", "footer_hours_text", "footer_payment_image", "vat_number")

HOURS_LIMIT = 500
VAT_LIMIT = 40

NOT_DIALLED = re.compile(r"[^0-9]")
# a public file of the site: no quote, bracket or control character that could leave the attribute it is printed in
PUBLIC_FILE = re.compile(r"/files/[^\"'<>\\\x00-\x1f]+")


def phone_href(phone: str | None) -> str:
	"""The `tel:` address of a phone number as it is written ("+41 79 123 45 67"), or nothing when it has no digit."""
	text = (phone or "").strip()
	digits = NOT_DIALLED.sub("", text)
	if not digits:
		return ""
	return f"tel:{'+' if text.startswith('+') else ''}{digits}"


def public_image(address: str | None) -> str:
	"""The address when it is a public file of the site, else nothing: a private file cannot be read by a visitor, and
	any other address (a script, an inline image, another site) is not ours to print into the page."""
	address = (address or "").strip()
	if PUBLIC_FILE.fullmatch(address) and ".." not in address.split("/"):
		return address
	return ""


def footer_details(config) -> dict:
	"""What the footer says besides its links, ready for footer.html: nothing in a block means the block is not drawn."""
	contact = {}
	if config.get("show_footer_contact"):
		phone = _text(config.get("business_phone"))
		contact = {
			"phone": phone,
			"phone_href": phone_href(phone),
			"email": _text(config.get("business_email")),
			"address": _text(config.get("business_address")),
		}
		if not (contact["phone"] or contact["email"] or contact["address"]):
			contact = {}
	lines = [line.strip() for line in str(config.get("footer_hours_text") or "").splitlines() if line.strip()]
	return {
		"contact": contact,
		"hours_lines": lines,
		"payment_image": public_image(config.get("footer_payment_image")),
		"vat_number": _text(config.get("vat_number")),
	}


def _text(value) -> str:
	return str(value or "").strip()
