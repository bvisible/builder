# //// Neoffice — added file (no upstream equivalent): the generator's captures wait for the live components of the page.
"""The booking block draws grey places while it reads its days and its times. The picture of the review left before they came, the
reviewer read « four empty time buttons », and a page with nothing wrong was refused after three revisions (2026-12-25)."""

import asyncio
import inspect
import unittest

from builder.site_ai.inspiration import screenshotter


class Page:
	def __init__(self, reads):
		self.reads, self.asked = reads, []

	async def wait_for_function(self, script, timeout=None):
		self.asked.append((script, timeout))
		if not self.reads:
			raise TimeoutError("still reading")


class TestTheCaptureWaitsForLiveBlocks(unittest.TestCase):
	def test_it_waits_and_never_holds_a_build(self):
		ready, slow = Page(True), Page(False)
		self.assertTrue(asyncio.run(screenshotter.wait_for_live_blocks(ready)))
		self.assertFalse(asyncio.run(screenshotter.wait_for_live_blocks(slow)))
		script, timeout = ready.asked[0]
		self.assertIn(".nb-ghosts", script)
		self.assertIn("aria-busy", script)
		self.assertLessEqual(timeout, 20000)

	def test_the_picture_and_the_measure_both_wait(self):
		capture = inspect.getsource(screenshotter.WebsiteScreenshotter.capture_async)
		measure = inspect.getsource(screenshotter._measure_async)
		self.assertLess(capture.index("wait_for_live_blocks(page)"), capture.index("page.screenshot("))
		self.assertLess(measure.index("wait_for_live_blocks(page)"), measure.index("evaluate(LAYOUT_PROBE)"))
