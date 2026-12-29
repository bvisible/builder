# //// Neoffice — added file (no upstream equivalent): « Log out » in the bar's account menu. Frappe 16 takes a sign-out by
# //// POST alone, and the menu asked by GET: refused, the click did nothing and the customer stayed signed in.
import json
import re
import shutil
import subprocess
import unittest

from builder.tests.test_header_shop_bridge import SHOP, render_header

LOGOUT = "/api/method/logout"
PAGE = """
const window = globalThis;
const went = [];
const made = {};
const element = (id) => (made[id] ??= {
	id, style: {}, dataset: {}, handlers: {}, classList: { add() {}, remove() {}, toggle() {}, contains: () => false },
	addEventListener(name, handler) { this.handlers[name] = handler; }, setAttribute() {}, querySelector: () => null,
	querySelectorAll: () => [], contains: () => false, closest: () => null,
});
globalThis.document = {
	cookie: "user_id=reader%40example.com; full_name=Zoe", readyState: "complete", getElementById: element,
	querySelector: () => null, querySelectorAll: () => [], addEventListener() {}, documentElement: element("html"),
};
globalThis.addEventListener = () => {};
globalThis.location = { set href(address) { went.push(address); } };
const asked = [];
globalThis.fetch = (url, options) => {
	if (url === LOGOUT) asked.push([options.method, options.headers["X-Frappe-CSRF-Token"]]);
	return Promise.resolve({ ok: TAKEN.includes(options.method), json: () => Promise.resolve({}) });
};
"""
CLICK = """
element("builder-user-logout").handlers.click({ preventDefault() {}, stopPropagation() {} });
setTimeout(() => console.log(JSON.stringify({ asked, went })), 20);
"""


@unittest.skipUnless(shutil.which("node"), "Node plays the script of the page")
class TestSigningOutFromTheHeader(unittest.TestCase):
	def click(self, taken: list[str], page: str = "") -> dict:
		scripts = re.findall(r"<script>(.*?)</script>", render_header(shop=SHOP), re.S)
		script = next(script for script in scripts if LOGOUT in script)
		given = f"const LOGOUT = {json.dumps(LOGOUT)}, TAKEN = {json.dumps(taken)};"
		source = given + PAGE + page + script + CLICK
		done = subprocess.run(["node", "-e", source], capture_output=True, text=True, timeout=30)
		self.assertEqual("", done.stderr)
		return json.loads(done.stdout)

	def test_frappe_16_signs_out_by_post(self):
		self.assertEqual({"asked": [["POST", ""]], "went": ["/"]}, self.click(["POST"]))

	def test_the_customer_is_led_to_the_home_page_of_their_language(self):
		"""Asked again without a session, a page of the account answered « Not permitted »."""
		self.assertEqual(["/de/"], self.click(["POST"], "window.__ml = { prefix: '/de' };")["went"])

	def test_the_token_of_the_session_goes_with_it(self):
		site = self.click(["POST"], "window.frappe = { csrf_token: 'site' };")
		shop = self.click(["POST"], "window.commera_storefront_config = { csrf_token: 'shop' };")
		self.assertEqual(([["POST", "site"]], [["POST", "shop"]]), (site["asked"], shop["asked"]))

	def test_a_kept_page_without_the_token_leads_to_the_page_that_signs_out(self):
		self.assertEqual({"asked": [["POST", ""]], "went": ["/logout"]}, self.click([]))
