# //// Neoffice — added file (no upstream equivalent): what the text of an information page may hold.
"""The text a manager of the site writes without the Builder's canvas. A page's blocks are rendered by Jinja and served
to visitors, so only the tags of a plain document are kept, and no template code at all."""

import re
from html import escape

import frappe
from bs4 import BeautifulSoup
from bs4.element import CData, Comment, Declaration, Doctype, ProcessingInstruction
from frappe import _

from builder.site_menu.link_types import safe_address

KEPT = ("h2", "h3", "p", "ul", "ol", "li", "strong", "b", "em", "i", "u", "a", "br")
# gone with what they hold
DROPPED = (
	"script",
	"style",
	"iframe",
	"object",
	"embed",
	"form",
	"input",
	"button",
	"select",
	"textarea",
	"svg",
	"math",
	"template",
	"noscript",
	"meta",
	"link",
	"base",
	"title",
)
BLOCKS = ("h1", "h2", "h3", "p", "ul", "ol", "div", "table")
CODE = re.compile(r"\{[{%#]")


def clean(html: str | None) -> str:
	soup = BeautifulSoup(html or "", "html.parser")
	for tag in soup.find_all(DROPPED):
		tag.decompose()
	hidden = (CData, Comment, Declaration, Doctype, ProcessingInstruction)
	for node in soup.find_all(string=lambda text: isinstance(text, hidden)):
		node.extract()
	for tag in soup.find_all(True):
		if tag.name == "h1":
			tag.name = "h2"
		# a browser writes a new line of an editable area as a <div>
		elif tag.name == "div" and not tag.find(BLOCKS):
			tag.name = "p"
		href = (tag.get("href") or "").strip() if tag.name == "a" else ""
		tag.attrs = {}
		if tag.name not in KEPT or (tag.name == "a" and not (href and safe_address(href))):
			tag.unwrap()
		elif tag.name == "a":
			tag["href"] = href
			if href.startswith(("http://", "https://")):
				tag["rel"] = "noopener"
	text = str(soup)
	refuse_code(text)
	return text


def imported(html: str | None) -> str:
	"""A text written elsewhere, kept as faithfully as it can be: what runs is dropped, what looks like template code is
	broken apart, and a text the simple editor would lose a part of (a table) is kept as it is, cleaned of anything
	unsafe, to be changed in the Builder."""
	soup = BeautifulSoup(CODE.sub(lambda found: "{\u200b" + found.group()[1], html or ""), "html.parser")
	for tag in soup.find_all(DROPPED):
		tag.decompose()
	text = str(soup)
	return clean(text) if fits(text) else frappe.utils.sanitize_html(text, always_sanitize=True)


def refuse_code(text: str | None) -> None:
	if CODE.search(text or ""):
		frappe.throw(
			_("A text cannot hold two curly brackets in a row, nor a curly bracket followed by % or #.")
		)


def fits(html: str | None) -> bool:
	"""Whether the simple editor keeps all of a text written elsewhere: a table or a styled word would be lost."""
	soup = BeautifulSoup(html or "", "html.parser")
	for tag in soup.find_all(True):
		if tag.name not in (*KEPT, "h1", "div", "span") or (tag.name == "span" and tag.get("style")):
			return False
	return not CODE.search(str(soup))


def words(text: str) -> str:
	"""Plain words as HTML, for a page written by the server: what looks like template code is broken apart."""
	return CODE.sub(lambda found: "{\u200b" + found.group()[1], escape(str(text), quote=False))
