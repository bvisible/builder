# //// Neoffice — added file (no upstream equivalent): the footer's newsletter form on a page of the shop. Those pages
# //// draw the site's footer without Frappe's script: `frappe` does not exist there, and the button stayed on
# //// « Subscribing... » without a request. The script of the real footer is played in Node, with and without it.
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

import frappe

from builder.tests.test_newsletter_popup import render_footer

FORM = "builder.api.subscribe_to_newsletter"
PAGE = """
const window = globalThis;
const sent = [];
const made = {};
const element = (id) => (made[id] ??= {
	id, dataset: {}, style: {}, value: "reader@example.com", textContent: "", handlers: {},
	addEventListener(name, handler) { this.handlers[name] = handler; },
});
globalThis.document = { getElementById: element, documentElement: { lang: "de-CH" } };
globalThis.fetch = (url, options) => {
	sent.push({ url, token: options.headers["X-Frappe-CSRF-Token"], language: JSON.parse(options.body)._lang });
	return Promise.resolve({ json: () => Promise.resolve({ message: { success: true, message: "Thank you" } }) });
};
"""
SUBMIT = """
let error = null;
try { element("newsletter-form").handlers.submit({ preventDefault() {} }); } catch (e) { error = String(e); }
setTimeout(() => console.log(JSON.stringify({
	error, sent, said: element("newsletter-message").textContent, disabled: element("newsletter-submit").disabled,
})), 20);
"""


@unittest.skipUnless(shutil.which("node"), "Node plays the script of the page")
class TestNewsletterOnAPageOfTheShop(unittest.TestCase):
	def play(self, page: str) -> dict:
		html = render_footer(newsletter_popup=0, show_newsletter=1)
		scripts = [s for s in re.findall(r"<script>(.*?)</script>", html, re.S) if FORM in s]
		self.assertEqual(1, len(scripts))
		done = subprocess.run(
			["node", "-e", PAGE + page + scripts[0] + SUBMIT], capture_output=True, text=True, timeout=30
		)
		self.assertEqual("", done.stderr)
		return json.loads(done.stdout)

	def assert_subscribed(self, played: dict, token: str):
		self.assertIsNone(played["error"])
		self.assertEqual([token], [request["token"] for request in played["sent"]])
		self.assertEqual("Thank you", played["said"])
		self.assertEqual(["de-CH"], [request["language"] for request in played["sent"]])
		self.assertFalse(played["disabled"])

	def test_the_form_answers_where_frappe_does_not_exist(self):
		self.assert_subscribed(
			self.play("window.commera_storefront_config = { csrf_token: 'shop' };"), "shop"
		)
		self.assert_subscribed(self.play("window.commera_storefront_config = { csrf_token: null };"), "")
		self.assert_subscribed(self.play(""), "")

	def test_a_page_of_the_site_keeps_its_own_token(self):
		self.assert_subscribed(self.play("window.frappe = { csrf_token: 'site' };"), "site")

	def test_no_part_of_the_chrome_reads_frappe_bare(self):
		chrome = Path(frappe.get_app_path("builder", "templates", "includes", "header_footer"))
		pages = list(chrome.rglob("*.html"))
		self.assertTrue(pages)
		bare = [page.name for page in pages if re.search(r"(?<![\w.])frappe\?\.", page.read_text("utf-8"))]
		self.assertEqual([], bare)
