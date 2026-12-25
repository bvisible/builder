# //// Neoffice — added file (no upstream equivalent): the visual check waits out a web server
# //// that is restarting (builder/site_ai/nora/visual_check.py).
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from builder.site_ai.nora import visual_check

CAPTURE = "builder.site_ai.inspiration.screenshotter.capture_website_screenshot"
REFUSED = RuntimeError("Page.goto: net::ERR_CONNECTION_REFUSED at http://127.0.0.1:8000/about")


class TestScreenshotWaitsForTheServer(unittest.TestCase):
	def setUp(self):
		# the log is the production log: a test writes nothing there (its lines misled a diagnosis)
		logging = patch.object(visual_check, "ai_log")
		logging.start()
		self.addCleanup(logging.stop)

	def test_a_refused_connection_is_waited_out(self):
		good = {"success": True, "file_url": "/files/shot.png"}
		with (
			patch(CAPTURE, side_effect=[REFUSED, REFUSED, good]) as capture,
			patch.object(visual_check.time, "sleep") as sleep,
		):
			self.assertEqual(visual_check._screenshot("http://127.0.0.1:8000/about", "About"), good)
		self.assertEqual(capture.call_count, 3)
		self.assertEqual(sleep.call_count, 2)
		self.assertTrue(all(call.kwargs.get("full_page") for call in capture.call_args_list))

	def test_another_failure_goes_straight_to_the_viewport(self):
		viewport = {"success": True, "file_url": "/files/top.png"}
		with (
			patch(CAPTURE, side_effect=[RuntimeError("Timeout 30000ms exceeded"), viewport]) as capture,
			patch.object(visual_check.time, "sleep") as sleep,
		):
			self.assertEqual(visual_check._screenshot("http://127.0.0.1:8000/services", "Services"), viewport)
		self.assertFalse(capture.call_args_list[1].kwargs.get("full_page"))
		sleep.assert_not_called()

	def test_the_wait_has_an_end(self):
		viewport = {"success": False, "error": "net::ERR_CONNECTION_REFUSED"}
		refusals = [REFUSED] * (visual_check.SERVER_RETRIES + 1)
		with (
			patch(CAPTURE, side_effect=[*refusals, viewport]) as capture,
			patch.object(visual_check.time, "sleep") as sleep,
		):
			self.assertEqual(visual_check._screenshot("http://127.0.0.1:8000/about", "About"), viewport)
		self.assertEqual(capture.call_count, visual_check.SERVER_RETRIES + 2)
		self.assertEqual(sleep.call_count, visual_check.SERVER_RETRIES)


class TestTheCaptureIsDropped(unittest.TestCase):
	"""Every build left one public PNG per page reviewed among the site's files (78 on a test
	instance in three days)."""

	def setUp(self):
		logging = patch.object(visual_check, "ai_log")
		logging.start()
		self.addCleanup(logging.stop)

	def review(self, **critique):
		page = {"name": "p1", "title": "About", "route": "/about"}
		shot = {"success": True, "file_url": "/files/shot.png"}
		with (
			patch.object(visual_check, "_screenshot", return_value=shot),
			# //// Neoffice — the measured gate and the phone capture are the browser's, not this test's (2026-09-16)
			patch.object(visual_check, "measure_page", return_value={"status": 200, "widths": {}}),
			patch.object(visual_check, "capture_phone", return_value=None),
			patch.object(visual_check.frappe.db, "commit"),
			patch("builder.site_ai.ingestion.visual_critique.critique_screenshot", **critique),
			patch.object(visual_check, "_drop_capture") as drop,
		):
			report = visual_check.review_page(page, None, "model")
		# //// Neoffice — the desktop capture is dropped, and so is the phone's (None here)
		drop.assert_any_call(shot)
		return report

	def test_after_the_critique_and_after_a_failure(self):
		# //// Neoffice — a reading says something (2026-11-02): an answer with no overall line and no issue is no verdict
		# //// and takes the road of a judge that failed (see read() in review_page), so the stub gives one line
		read = SimpleNamespace(looks_professional=True, overall="fine", issues=[])
		self.assertTrue(self.review(return_value=(read, "model"))["professional"])
		self.assertEqual(self.review(side_effect=RuntimeError("model down"))["error"], "model down")

	def test_the_file_record_goes(self):
		with (
			patch.object(visual_check.frappe, "get_all", return_value=["f1"]) as get_all,
			patch.object(visual_check.frappe, "delete_doc") as delete,
			patch.object(visual_check.frappe.db, "commit"),
		):
			visual_check._drop_capture({"success": True, "file_url": "/files/shot.png"})
			visual_check._drop_capture(None)
		get_all.assert_called_once_with("File", filters={"file_url": "/files/shot.png"}, pluck="name")
		delete.assert_called_once_with("File", "f1", ignore_permissions=True, delete_permanently=True)


# //// Neoffice — added tests (2026-09-15): a short answer asks for a short ceiling. Every
# //// structured call used to ask for 40 000 tokens of room, and this model bills its reasoning.
class TestCritiqueCeiling(unittest.TestCase):
	def test_the_critique_asks_for_its_own_ceiling(self):
		from unittest.mock import MagicMock, patch

		from builder.site_ai.ingestion import visual_critique

		provider = MagicMock()
		with patch.object(visual_critique, "get_provider", return_value=provider):
			visual_critique.critique_screenshot("data:image/jpeg;base64,x", model="kimi")
		self.assertEqual(
			visual_critique.CRITIQUE_MAX_TOKENS,
			provider.generate_structured.call_args.kwargs["max_tokens"],
		)
		self.assertLess(visual_critique.CRITIQUE_MAX_TOKENS, 40000)

	def test_a_caller_that_names_no_ceiling_keeps_the_full_one(self):
		from builder.site_ai.providers.litellm_provider import STRUCTURED_MAX_TOKENS

		# the design brief's answer really is long: it keeps the room it needs
		self.assertEqual(40000, STRUCTURED_MAX_TOKENS)


# //// Neoffice — added tests (2026-09-15, rewritten 2026-10-26): the reviewer is told what a legal page is. It was told its bracketed blanks
# //// were deliberate; no legal page asks its owner to complete it any more, so a blank is a defect and the reviewer is told so.
class TestLegalPageContext(unittest.TestCase):
	def setUp(self):
		# //// Neoffice — the production log is not this test's (its "Visual check ... model=kimi" lines were read as a build's, 2026-10-20)
		logging = patch.object(visual_check, "ai_log")
		logging.start()
		self.addCleanup(logging.stop)

	def _context_for(self, page_type):
		from unittest.mock import MagicMock, patch

		seen = {}

		# //// Neoffice — extra_images: the judge also gets the phone capture (2026-09-16)
		# //// Neoffice — style: the judge reads under instructions that follow it (2026-10-20)
		def critique(url, model=None, context="", extra_images=None, style="default"):
			seen["context"] = context
			return SimpleNamespace(looks_professional=True, overall="fine", issues=[]), "kimi"

		page = {"name": "p1", "title": "Terms", "route": "/terms-conditions", "type": page_type}
		with (
			patch.object(visual_check, "_screenshot", return_value={"success": True, "file_url": "/files/x.png"}),
			patch.object(visual_check, "measure_page", return_value={"status": 200, "widths": {}}),
			patch.object(visual_check, "capture_phone", return_value=None),
			patch.object(visual_check, "_drop_capture"),
			patch("builder.site_ai.ingestion.visual_critique.critique_screenshot", side_effect=critique),
			patch.object(visual_check.frappe.db, "commit"),
			patch.object(visual_check, "_readable_data_url", return_value=None),
		):
			visual_check.review_page(page, "A Storefront", "kimi", site_name="A Shop", activity="a shop")
		return seen.get("context", "")

	def test_a_legal_page_is_told_a_bracketed_blank_is_a_defect(self):
		context = self._context_for("legal")
		self.assertIn("UNFINISHED PLACEHOLDER", context)
		self.assertIn("[to be completed", context)
		self.assertNotIn("DELIBERATE", context)

	def test_any_other_page_is_not_told_about_legal_documents(self):
		self.assertNotIn("UNFINISHED PLACEHOLDER", self._context_for("accueil"))


# //// Neoffice — added tests (2026-09-16): the measured gate runs before the judge, and decides.
class TestTheGateBeforeTheJudge(unittest.TestCase):
	def setUp(self):
		logging = patch.object(visual_check, "ai_log")
		logging.start()
		self.addCleanup(logging.stop)

	def review(self, measured, page=None, critique=None):
		page = page or {"name": "p1", "title": "About", "route": "/about", "type": "about"}
		read = critique or SimpleNamespace(looks_professional=True, overall="fine", issues=[])
		with (
			patch.object(visual_check, "measure_page", return_value=measured),
			patch.object(visual_check, "_screenshot", return_value={"success": True, "file_url": "/files/x.png"}),
			patch.object(visual_check, "capture_phone", return_value={"success": True, "file_url": "/files/phone.png"}),
			patch.object(visual_check, "_readable_data_url", return_value="data:image/jpeg;base64,x"),
			patch.object(visual_check, "_drop_capture"),
			patch.object(visual_check.frappe.db, "commit"),
			patch("builder.site_ai.ingestion.visual_critique.critique_screenshot", return_value=(read, "judge")) as judge,
		):
			report = visual_check.review_page(page, "A Site", "judge")
		return report, judge

	def test_a_page_that_answers_an_error_is_refused_without_asking_the_judge(self):
		report, judge = self.review({"status": 417, "widths": {}})
		self.assertEqual(report["http_error"], 417)
		self.assertTrue(visual_check.refused(report))
		judge.assert_not_called()

	def test_what_the_browser_measured_refuses_a_page_the_judge_liked(self):
		measured = {"status": 200, "widths": {1440: {"findings": [{"kind": "sticks-out", "severity": "high", "where": 'div "mark"', "detail": "spans -120px to 40px"}], "facts": {"band": True, "body_h1": 0, "header_logo": True, "width": 1440}}}}
		report, judge = self.review(measured)
		self.assertTrue(report["professional"])
		self.assertEqual([g["kind"] for g in report["gate"]], ["sticks-out"])
		self.assertTrue(visual_check.refused(report))
		self.assertFalse(visual_check.accepted(report))
		# the judge saw both pictures
		self.assertEqual(judge.call_args.kwargs["extra_images"], ["data:image/jpeg;base64,x"])

	def test_an_interior_page_without_its_band_is_refused(self):
		measured = {"status": 200, "widths": {1440: {"findings": [], "facts": {"band": False, "body_h1": 1, "header_logo": True, "width": 1440}}}}
		report, _judge = self.review(measured)
		self.assertEqual([g["kind"] for g in report["gate"]], ["band-missing"])
		self.assertTrue(visual_check.refused(report))

	def test_a_clean_measure_and_a_happy_judge_is_an_accepted_page(self):
		measured = {"status": 200, "widths": {1440: {"findings": [], "facts": {"band": True, "body_h1": 0, "header_logo": True, "width": 1440}}}}
		report, _judge = self.review(measured)
		self.assertTrue(visual_check.accepted(report))
		self.assertEqual(report["chrome"], [])


# //// Neoffice — added tests (2026-10-20, issue 1751): a look kept from before the chrome was set is measured again.
class TestAKeptLookIsMeasuredAgain(unittest.TestCase):
	def finding(self, where, severity="high", kind="unreadable-text", width=1440):
		return {"kind": kind, "severity": severity, "where": where, "width": width, "detail": "dark on dark"}

	def test_only_a_high_finding_the_look_did_not_carry_is_new(self):
		report = {"gate": [self.finding('h2 "Our team"')]}
		fresh = [
			self.finding('h2 "Our team"'),
			self.finding('h2 "Prenons contact"'),
			self.finding('span "A label"', severity="medium"),
		]
		self.assertEqual([f["where"] for f in visual_check.new_measured_breaks(report, fresh)], ['h2 "Prenons contact"'])

	def test_a_page_that_measures_as_it_did_is_not_read_again(self):
		report = {"gate": [self.finding('h2 "Our team"')]}
		self.assertEqual(visual_check.new_measured_breaks(report, [self.finding('h2 "Our team"', width=768)]), [])
		self.assertEqual(visual_check.new_measured_breaks({}, []), [])

	def test_the_measure_is_the_browser_s_findings_deduplicated(self):
		measured = {"status": 200, "widths": {1440: {"findings": [self.finding("a")], "facts": {}}, 768: {"findings": [self.finding("a", width=768)], "facts": {}}}}
		with (
			patch.object(visual_check, "measure_page", return_value=measured) as measure,
			patch.object(visual_check, "forget_page_caches"),
		):
			found = visual_check.measured_now({"route": "/contact"}, "A Site")
		self.assertEqual([f["where"] for f in found], ["a"])
		self.assertIn("/contact", measure.call_args.args[0])

	def test_a_measure_that_could_not_be_taken_says_so_and_never_raises(self):
		for result in ({"error": "timeout", "widths": {}}, {"status": 200, "widths": {}}):
			with patch.object(visual_check, "measure_page", return_value=result), patch.object(visual_check, "forget_page_caches"):
				self.assertIsNone(visual_check.measured_now({"route": "/contact"}, None))
		with patch.object(visual_check, "measure_page", side_effect=RuntimeError("browser gone")), patch.object(visual_check, "forget_page_caches"):
			self.assertIsNone(visual_check.measured_now({"route": "/contact"}, None))


# //// Neoffice — added tests (2026-09-17): the render must be the page that was written.
class TestTheRenderIsThisPage(unittest.TestCase):
	def setUp(self):
		logging = patch.object(visual_check, "ai_log")
		logging.start()
		self.addCleanup(logging.stop)
		sleeping = patch.object(visual_check.time, "sleep")
		sleeping.start()
		self.addCleanup(sleeping.stop)

	def measured(self, text):
		return {"status": 200, "widths": {1440: {"findings": [], "facts": {"band": True, "body_h1": 0, "header_logo": True, "width": 1440, "title": "Accueil", "text_sample": text}}}}

	def test_a_render_showing_none_of_the_page_s_headlines_is_looked_at_again_then_left_unread(self):
		with (
			patch.object(visual_check, "forget_page_caches") as forget,
			patch.object(visual_check, "measure_page", return_value=self.measured("Spécialiste en électricité et électroménager")) as measure,
			patch.object(visual_check, "_screenshot") as shot,
		):
			report = visual_check.review_page({"name": "p1", "title": "Accueil", "route": "/home"}, "A Site", "judge", expect=["La glisse en stock, livrée en 48 h."])
		self.assertEqual(measure.call_count, 2)
		self.assertEqual(forget.call_count, 2)
		shot.assert_not_called()
		self.assertIn("another page", report["error"])
		self.assertFalse(visual_check.accepted(report))
		self.assertFalse(visual_check.refused(report))

	def test_the_second_look_may_find_the_page(self):
		read = SimpleNamespace(looks_professional=True, overall="fine", issues=[])
		with (
			patch.object(visual_check, "forget_page_caches"),
			patch.object(visual_check, "measure_page", side_effect=[self.measured("another business"), self.measured("LA GLISSE EN STOCK, LIVRÉE EN 48 H. Northline")]),
			patch.object(visual_check, "_screenshot", return_value={"success": True, "file_url": "/files/x.png"}),
			patch.object(visual_check, "capture_phone", return_value=None),
			patch.object(visual_check, "_readable_data_url", return_value=None),
			patch.object(visual_check, "_drop_capture"),
			patch.object(visual_check.frappe.db, "commit"),
			patch("builder.site_ai.ingestion.visual_critique.critique_screenshot", return_value=(read, "judge")),
		):
			report = visual_check.review_page({"name": "p1", "title": "Accueil", "route": "/home"}, "A Site", "judge", expect=["La glisse en stock, livrée en 48 h."])
		self.assertTrue(visual_check.accepted(report))

	def test_a_headline_with_a_coloured_word_or_an_ampersand_is_recognised(self):
		"""The one headline of a page about birthdays coloured a word before a comma: read from its HTML it had a space the browser
		does not show, the page was taken for another one and left unjudged (2026-12-25)."""
		from builder.site_ai.nora.site_builder import page_headlines

		blocks = [{"element": "h2", "innerHTML": "Un forfait <em>clair</em>, trois prix"}]
		self.assertIs(True, visual_check.rendered_the_page(self.measured("Anniversaires Un forfait clair, trois prix Forfait"), page_headlines(blocks)))
		blocks = [{"element": "h2", "innerHTML": "Coupe &amp; couleur <b>dans la journée</b>."}]
		self.assertIs(True, visual_check.rendered_the_page(self.measured("Coupe & couleur dans la journée."), page_headlines(blocks)))
		self.assertIs(False, visual_check.rendered_the_page(self.measured("Un forfait clair, deux prix"), ["Un forfait clair , trois prix"]))

	def test_nothing_expected_means_nothing_checked(self):
		self.assertIsNone(visual_check.rendered_the_page(self.measured("anything"), []))
		self.assertTrue(visual_check.rendered_the_page(self.measured("<h2>Nos <b>marques</b></h2> et plus"), ["Nos marques"]))

