# //// Neoffice — added file (no upstream equivalent): the burger menu of the site header played in a real browser
# //// (neoffice-maintenance#3342). A link to a place of the same page loads nothing, so the menu itself must close and
# //// give the scroll back. A bench without a headless Chromium (the CI of an app has none) skips the file.
import unittest

from builder.tests.test_contact_popup_browser import HOST, page

PHONE = {"width": 390, "height": 800}


class TestBurgerMenuAnchorInABrowser(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		try:
			from playwright.sync_api import sync_playwright

			cls.playwright = sync_playwright().start()
		except Exception as error:
			raise unittest.SkipTest(f"Playwright is not usable here: {error}")
		try:
			cls.browser = cls.playwright.chromium.launch()
		except Exception as error:
			cls.playwright.stop()
			raise unittest.SkipTest(f"no headless Chromium on this bench: {error}")

	@classmethod
	def tearDownClass(cls):
		cls.browser.close()
		cls.playwright.stop()

	def test_a_link_to_a_place_of_the_page_closes_the_menu_and_frees_the_scroll(self):
		context = self.browser.new_context(viewport=PHONE)
		self.addCleanup(context.close)
		html = page(window=False).replace(
			'href="#contact">Contact</a></nav>', 'href="#services">Services</a></nav>'
		)
		context.route("**/*", lambda route: route.fulfill(content_type="text/html", body=html))
		tab = context.new_page()
		tab.goto(f"{HOST}/about")
		tab.click(".site-header__burger")
		self.assertEqual(tab.get_attribute(".site-header__mobile-menu", "aria-hidden"), "false")
		tab.click("#mobile-contact")
		self.assertEqual(tab.get_attribute(".site-header__mobile-menu", "aria-hidden"), "true")
		self.assertEqual(tab.evaluate("document.body.style.overflow"), "")
