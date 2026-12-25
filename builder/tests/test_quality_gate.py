# //// Neoffice — added file (no upstream equivalent): tests of the look's authority.
"""The pure parts of the quality gate (2026-09-16): the verdict a report earns, the measured
findings at three widths, the interior-page contract, the judge that is not the writer, the
logo a rebuild keeps, the reasoning effort K3 is asked for, and the site plan the page brief
executes. No browser, no model: what each helper decides from what it is given."""

import unittest
from unittest.mock import patch

import frappe

from builder.ai.llm import patch_params_for_provider
from builder.site_ai.nora import site_plan, visual_check
from builder.site_ai.nora.layout import interior_top
from builder.site_ai.nora.site_builder import keeps_own_footer_mark, keeps_own_logo, page_brief_text


def report(**kw):
	base = {"name": "p1", "title": "Contact", "route": "/contact", "professional": True, "issues": [], "error": None, "overall": "", "gate": [], "chrome": [], "http_error": None}
	base.update(kw)
	return base


class TestTheVerdict(unittest.TestCase):
	"""A page is accepted when nothing measured or seen stands against it; refused when the
	judge calls it unprofessional, the browser measured it broken, or it did not render."""

	def test_a_clean_professional_page_is_accepted(self):
		self.assertTrue(visual_check.accepted(report()))
		self.assertFalse(visual_check.refused(report()))

	def test_a_page_the_judge_calls_unprofessional_is_refused(self):
		r = report(professional=False, overall="the title wraps letter by letter")
		self.assertFalse(visual_check.accepted(r))
		self.assertTrue(visual_check.refused(r))
		self.assertIn("the designer", visual_check.why_refused(r))

	def test_a_measured_break_refuses_a_page_the_judge_liked(self):
		r = report(gate=[{"kind": "starved-text", "severity": "high", "width": 375, "where": 'h1 "Contactez-nous"', "detail": "88px wide, wrapped on 9 lines"}])
		self.assertFalse(visual_check.accepted(r))
		self.assertTrue(visual_check.refused(r))
		self.assertIn("measured at 375px", visual_check.why_refused(r))

	def test_a_medium_point_blocks_the_first_verdict_only(self):
		r = report(issues=[{"area": "hero", "severity": "medium", "problem": "the kicker is faint", "fix": "darken it"}])
		self.assertFalse(visual_check.accepted(r))
		self.assertFalse(visual_check.refused(r))
		# revised once: a professional page with medium leftovers is accepted, not chased
		self.assertTrue(visual_check.accepted(r, lenient=True))

	def test_a_high_point_blocks_acceptance_however_lenient(self):
		r = report(issues=[{"area": "hero", "severity": "high", "problem": "the headline is cut", "fix": "wrap it"}])
		self.assertFalse(visual_check.accepted(r, lenient=True))
		self.assertFalse(visual_check.refused(r))

	def test_a_closing_band_of_a_heading_and_its_button_keeps_the_page(self):
		# //// Neoffice — measured on a contact page (2026-12-11): the band « Write to us » over one button was a refusal,
		# //// four revisions left it as it was and the page was taken off the site. A heading over a call to action is now a
		# //// medium point (screenshotter, `thin-call-to-action`); a heading over nothing at all stays a refusal.
		thin = {"kind": "thin-call-to-action", "severity": "medium", "width": 1440, "where": 'section "Écrivez-nous"', "detail": "a heading and one button with no sentence"}
		void = {"kind": "heading-over-nothing", "severity": "high", "width": 1440, "where": 'section "Nos services"', "detail": "the section is its heading and nothing else"}
		self.assertTrue(visual_check.accepted(report(gate=[thin])))
		self.assertFalse(visual_check.refused(report(gate=[thin])))
		self.assertTrue(visual_check.refused(report(gate=[thin, void])))

	def test_the_browser_check_tells_a_call_to_action_from_a_void(self):
		from builder.site_ai.inspiration import screenshotter

		source = open(screenshotter.__file__).read()
		self.assertIn("kind: 'thin-call-to-action', severity: 'medium'", source)
		# the call to action is told only under a heading: a section that is a lone label stays refused
		self.assertIn("const calls = heads.length ?", source)
		self.assertLess(source.index("thin-call-to-action"), source.index("kind: 'heading-over-nothing'"))

	def test_a_page_that_answered_an_error_is_refused(self):
		r = report(http_error=417, error="the page answered HTTP 417")
		self.assertTrue(visual_check.refused(r))
		self.assertFalse(visual_check.accepted(r))
		self.assertIn("417", visual_check.why_refused(r))

	def test_a_page_that_could_not_be_read_is_neither_accepted_nor_refused(self):
		r = report(professional=None, error="screenshot failed")
		self.assertFalse(visual_check.accepted(r))
		self.assertFalse(visual_check.refused(r))


class TestTheMeasuredFindings(unittest.TestCase):
	def measured(self):
		sticks = {"kind": "sticks-out", "severity": "high", "where": 'div "mark"', "detail": "spans -120px to 200px"}
		return {
			"status": 200,
			"widths": {
				1440: {"findings": [sticks], "facts": {"band": True, "body_h1": 0, "header_logo": True, "header_text": "", "width": 1440}},
				768: {"findings": [sticks], "facts": {"band": True, "body_h1": 0, "width": 768}},
				375: {"findings": [sticks, {"kind": "starved-text", "severity": "high", "where": 'h1 "Nos marques"', "detail": "88px wide"}], "facts": {"band": True, "body_h1": 0, "width": 375}},
			},
		}

	def test_a_finding_seen_at_every_width_is_reported_once_with_the_widest_screen(self):
		found = visual_check.dedupe_findings(self.measured())
		self.assertEqual([(f["kind"], f["width"]) for f in found], [("sticks-out", 1440), ("starved-text", 375)])

	def test_the_measured_points_lead_the_revision(self):
		gate = visual_check.dedupe_findings(self.measured())
		issues = [{"area": "hero", "severity": "high", "problem": "faint", "fix": "darken"}]
		text = visual_check.revision_instructions(issues, gate)
		lines = text.splitlines()
		self.assertTrue(lines[1].startswith("- [measured, high] at 1440px"))
		self.assertTrue(lines[-1].startswith("- [high] hero"))

	def test_an_interior_page_without_its_band_breaks_the_contract(self):
		m = {"widths": {1440: {"findings": [], "facts": {"band": False, "body_h1": 1, "header_logo": True, "width": 1440}}}}
		page, chrome = visual_check.contract_findings(m, is_home=False)
		self.assertEqual([p["kind"] for p in page], ["band-missing"])
		self.assertEqual(chrome, [])

	def test_a_band_and_an_h1_is_a_double_title(self):
		m = {"widths": {1440: {"findings": [], "facts": {"band": True, "body_h1": 1, "header_logo": True, "width": 1440}}}}
		page, _chrome = visual_check.contract_findings(m, is_home=False)
		self.assertEqual([p["kind"] for p in page], ["double-title"])

	def test_the_home_owes_no_band_and_a_bare_header_is_the_chrome_s_finding(self):
		m = {"widths": {1440: {"findings": [], "facts": {"band": False, "body_h1": 1, "header_logo": False, "header_text": "", "width": 1440}}}}
		page, chrome = visual_check.contract_findings(m, is_home=True)
		self.assertEqual(page, [])
		self.assertEqual([c["kind"] for c in chrome], ["logo-missing"])


class TestTheJudge(unittest.TestCase):
	"""The judge is never the writer when a stronger reader is registered."""

	def registry(self, known: dict):
		from builder.ai.models import ModelRegistry

		return patch.multiple(ModelRegistry, find=lambda name: known.get(name), supports_vision=lambda name: bool((known.get(name) or {}).get("vision")))

	def test_the_configured_reader_wins(self):
		with self.registry({"openrouter/anthropic/claude-sonnet-5": {"vision": True}, "managed/kimi-k3": {"vision": True}}), patch.object(frappe, "conf", {"nora_review_model": "openrouter/anthropic/claude-sonnet-5"}):
			self.assertEqual(visual_check.judge_model("managed/kimi-k3"), "openrouter/anthropic/claude-sonnet-5")

	def test_without_a_configured_reader_the_strongest_managed_kimi_reads(self):
		with self.registry({"managed/kimi-k3": {"vision": True}}), patch.object(frappe, "conf", {}):
			self.assertEqual(visual_check.judge_model("managed/kimi-k2.7-code-highspeed"), "managed/kimi-k3")

	def test_the_writer_reads_its_own_pages_only_when_nobody_else_can(self):
		with self.registry({"managed/kimi-k2.7-code": {"vision": True}}), patch.object(frappe, "conf", {}):
			self.assertEqual(visual_check.judge_model("managed/kimi-k2.7-code"), "managed/kimi-k2.7-code")

	def test_a_reader_that_cannot_see_is_not_a_judge(self):
		with self.registry({"managed/kimi-k3": {"vision": False}}), patch.object(frappe, "conf", {"nora_review_model": "managed/kimi-k3"}):
			self.assertEqual(visual_check.judge_model("managed/kimi-k2.7-code"), "managed/kimi-k2.7-code")


class TestTheInteriorTop(unittest.TestCase):
	def test_every_h1_of_an_interior_page_becomes_an_h2_with_its_styles(self):
		blocks = [{"element": "div", "children": [
			{"element": "section", "children": [{"element": "h1", "innerHTML": "Une équipe à votre écoute", "baseStyles": {"fontSize": "3rem"}}]},
			{"element": "section", "children": [{"element": "h1", "innerHTML": "Nos valeurs"}]},
		]}]
		self.assertEqual(interior_top(blocks, "À propos"), 2)
		heads = [b for s in blocks[0]["children"] for b in s["children"]]
		self.assertEqual([h["element"] for h in heads], ["h2", "h2"])
		self.assertEqual(heads[0]["baseStyles"]["fontSize"], "3rem")

	def test_a_page_without_h1_is_left_alone(self):
		blocks = [{"element": "div", "children": [{"element": "section", "children": [{"element": "h2", "innerHTML": "Nos valeurs"}]}]}]
		self.assertEqual(interior_top(blocks, "À propos"), 0)


class TestTheLogoARebuildKeeps(unittest.TestCase):
	def test_the_client_s_own_logo_is_kept(self):
		self.assertTrue(keeps_own_logo("Image", "/files/client-wordmark.svg", "/files/logo-default.png"))

	def test_the_host_s_inherited_logo_is_not(self):
		self.assertFalse(keeps_own_logo("Image", "/files/logo-default.png", "/files/logo-default.png"))

	def test_no_image_is_not_a_logo_of_its_own(self):
		self.assertFalse(keeps_own_logo("Image", "", None))
		self.assertFalse(keeps_own_logo("Text", "", None))

	# //// Neoffice — a logo the chrome parked (neoffice-maintenance #1766): it was "Text" here, and a
	# //// rebuild asked without a logo wiped the client's file out of the config.
	def test_a_logo_parked_behind_the_site_name_is_kept(self):
		self.assertTrue(keeps_own_logo("Text", "/files/client-wordmark.svg", "/files/logo-default.png"))
		self.assertFalse(keeps_own_logo("Text", "/files/logo-default.png", "/files/logo-default.png"))


class TestTheFooterMarkARebuildKeeps(unittest.TestCase):
	"""//// Neoffice — added tests (neoffice-maintenance #1773): the footer's mark is the client's only
	when it is neither the header's nor one the Variant inherited from the host's Single."""

	HOST = frozenset({"/files/logo-default.png", "/files/host-emblem.png"})

	def test_an_emblem_the_client_chose_for_the_footer_is_kept(self):
		self.assertTrue(keeps_own_footer_mark("/files/client-emblem.svg", "/files/client-wordmark.svg", self.HOST))
		self.assertTrue(keeps_own_footer_mark("/files/client-emblem.svg", None, self.HOST))

	def test_the_logo_of_the_host_is_not_the_client_s_wherever_it_sits(self):
		"""The header's logo was wiped (None) when the footer's inherited one was judged: the footer's
		differed from nothing, so it passed for a choice."""
		self.assertFalse(keeps_own_footer_mark("/files/logo-default.png", None, self.HOST))
		self.assertFalse(keeps_own_footer_mark("/files/host-emblem.png", None, self.HOST))
		self.assertFalse(keeps_own_footer_mark("/files/host-emblem.png", "/files/client-wordmark.svg", self.HOST))

	def test_a_copy_of_the_header_s_logo_is_not_a_mark_of_its_own(self):
		self.assertFalse(keeps_own_footer_mark("/files/client-wordmark.svg", "/files/client-wordmark.svg", self.HOST))

	def test_no_image_is_no_mark(self):
		self.assertFalse(keeps_own_footer_mark("", "/files/client-wordmark.svg", self.HOST))
		self.assertFalse(keeps_own_footer_mark(None, None, set()))

	def test_without_a_host_to_inherit_from_the_footer_is_judged_by_the_header_alone(self):
		"""The site's own chrome (no profile) has no host: its footer logo is its own."""
		self.assertTrue(keeps_own_footer_mark("/files/logo-default.png", "/files/other.png", set()))


class TestK3ReasoningEffort(unittest.TestCase):
	def test_k3_is_asked_to_think_at_the_configured_effort(self):
		with patch.object(frappe, "conf", {"nora_reasoning_effort": "low"}):
			params = patch_params_for_provider("openai/kimi-k3", {"max_tokens": 40000, "temperature": 0.7})
		self.assertEqual(params["extra_body"], {"reasoning_effort": "low"})
		self.assertEqual(params["temperature"], 1)

	def test_high_is_the_default_and_a_wrong_value_falls_back_to_it(self):
		with patch.object(frappe, "conf", {"nora_reasoning_effort": "turbo"}):
			self.assertEqual(patch_params_for_provider("openai/kimi-k3", {})["extra_body"]["reasoning_effort"], "high")
		with patch.object(frappe, "conf", {}):
			self.assertEqual(patch_params_for_provider("openai/kimi-k3", {})["extra_body"]["reasoning_effort"], "high")

	def test_k2_gets_no_reasoning_effort(self):
		with patch.object(frappe, "conf", {"nora_reasoning_effort": "low"}):
			self.assertNotIn("extra_body", patch_params_for_provider("openai/kimi-k2.7-code", {"temperature": 0.7}))

	def test_a_caller_s_own_effort_is_not_overridden(self):
		with patch.object(frappe, "conf", {"nora_reasoning_effort": "low"}):
			params = patch_params_for_provider("openai/kimi-k3", {"extra_body": {"reasoning_effort": "max"}})
		self.assertEqual(params["extra_body"]["reasoning_effort"], "max")


class FakeBrief:
	design_concept = "Calm editorial"
	signature_element = "A sage rule above each h2"
	site_tone = "professional"
	hero_style = "split"
	heading_font = "Fraunces"
	body_font = "Source Sans 3"
	border_radius_style = "subtle"
	cta_shape = "Rounded"
	button_hover = "Darken"
	motion_style = "Calm"


class TestTheSitePlan(unittest.TestCase):
	def plan(self):
		return site_plan.SitePlan(
			direction="Light ground, ink navy, one sage accent.",
			signature_move="a 2px sage rule 48px wide above every h2",
			interior_top="a two-column intro: a short statement left, one photograph right, 96px of padding",
			rhythm="sections at 96px, content 1200px wide",
			logo_notes="the wordmark is wide: header on white",
			pages=[site_plan.PlannedPage(route="about", title="À propos", sections=[
				site_plan.PlannedSection(kind="intro", purpose="who they are", copy="two lines, warm", layout="two columns 7fr 5fr", photos=["/files/team.jpg"]),
				site_plan.PlannedSection(kind="hours", purpose="when the shop is open", component="webshop/templates/includes/opening_hours.html"),
			], notes="no team section: nobody is named")],
		)

	def test_the_page_brief_executes_the_plan_s_sections_and_carries_the_contract(self):
		site = {"site_name": "Atelier Test", "activity": "a workshop", "site_type": "vitrine", "profile": None, "page_types": ["accueil", "about"], "plan": self.plan()}
		page = {"title": "À propos", "route": "about", "type": "about"}
		handles = {"primary": "var(--t-primary)", "secondary": "var(--t-secondary)", "background": "var(--t-background)", "text": "var(--t-text)", "font-heading": "var(--t-font-heading)", "font-body": "var(--t-font-body)"}
		with patch("builder.site_ai.nora.site_builder.available_includes", return_value=[]):
			text = page_brief_text(site, FakeBrief(), page, handles, "", "classic-centered", "French", [], ("Contact", "/contact"))
		self.assertIn("1. [intro] (its purpose, for you: never written on the page) who they are — copy: two lines, warm — layout: two columns 7fr 5fr — photos: /files/team.jpg", text)
		self.assertIn('2. [hours] (its purpose, for you: never written on the page) when the shop is open — component: {% include "webshop/templates/includes/opening_hours.html" %}', text)
		self.assertIn("THIS PAGE OPENS WITH (the site's title band is drawn above it): a two-column intro", text)
		self.assertIn("SIGNATURE MOVE, exactly this on every page: a 2px sage rule", text)
		self.assertIn("PAGE NOTES from the plan: no team section", text)
		self.assertNotIn("the story and the mission", text)

	def test_a_page_the_plan_does_not_cover_keeps_the_static_plan(self):
		site = {"site_name": "Atelier Test", "activity": "a workshop", "site_type": "vitrine", "profile": None, "page_types": ["accueil", "about"], "plan": self.plan()}
		page = {"title": "Contact", "route": "contact", "type": "contact"}
		handles = {"primary": "var(--t-primary)", "secondary": "var(--t-secondary)", "background": "var(--t-background)", "text": "var(--t-text)", "font-heading": "var(--t-font-heading)", "font-body": "var(--t-font-body)"}
		with patch("builder.site_ai.nora.site_builder.available_includes", return_value=[]):
			text = page_brief_text(site, FakeBrief(), page, handles, "", "classic-centered", "French", [], ("Contact", "/contact"))
		self.assertIn("a contact form: name, email, message, one submit button", text)
		# the site-wide contract still applies
		self.assertIn("RHYTHM: sections at 96px", text)

	def test_the_home_is_not_told_what_an_interior_page_opens_with(self):
		lines = site_plan.contract_lines(self.plan(), is_home=True)
		self.assertFalse(any(line.startswith("THIS PAGE OPENS WITH") for line in lines))
		self.assertTrue(any(line.startswith("LOGO: the wordmark is wide") for line in lines))

	def test_a_plan_survives_its_json(self):
		again = site_plan.from_json(site_plan.as_json(self.plan()))
		self.assertEqual(again.pages[0].sections[1].component, "webshop/templates/includes/opening_hours.html")
		self.assertIsNone(site_plan.from_json("not json"))


class TestTheSummary(unittest.TestCase):
	def test_a_refused_page_is_named_and_the_user_is_asked(self):
		reviews = [report(name="p1", title="Contact", professional=False), report(name="p2", title="À propos")]
		held = [{"name": "p1", "title": "Contact", "route": "/contact", "attempts": 4, "why": "the designer: the title wraps letter by letter", "essential": False}]
		lines = visual_check.summary_lines(reviews, {}, held)
		self.assertTrue(any("Contact: REFUSED after 4 look(s), NOT published and NOT in the menu" in line for line in lines))
		self.assertTrue(any("À propos: looks professional" in line for line in lines))
		self.assertTrue(any(line.startswith("Ask the user, with ONE present_ui choices card") for line in lines))

	def test_an_essential_refused_page_stays_up_and_says_so(self):
		held = [{"name": "p1", "title": "Accueil", "route": "/", "attempts": 4, "why": "measured", "essential": True}]
		lines = visual_check.summary_lines([], {}, held)
		self.assertTrue(any("published but flagged" in line for line in lines))


class TestTheCallersTimeout(unittest.TestCase):
	"""A non-streamed call to a thinking model takes minutes: the provider's timeout must reach
	litellm instead of the 120 s that cut the site plan twice."""

	def test_the_provider_sends_its_timeout(self):
		from builder.site_ai.providers.litellm_provider import LiteLLMProvider

		provider = LiteLLMProvider(model="managed/kimi-k3", timeout=900)
		self.assertEqual(provider._params()["timeout"], 900)

	def test_complete_hands_it_to_litellm_and_keeps_120_by_default(self):
		from unittest.mock import MagicMock

		import litellm  # //// Neoffice — builder.ai.llm imports litellm at the call since upstream 1.38 (324d508c): patch the module

		from builder.ai import llm

		answer = MagicMock()
		answer.choices = [MagicMock(message=MagicMock(content="ok"))]
		answer.usage = None
		with patch.object(litellm, "completion", return_value=answer) as call, patch.object(llm, "route", return_value=("openai/x", {}, "k")):
			llm.complete("openai/x", [{"role": "user", "content": "hi"}], {"timeout": 900, "max_tokens": 10}, stream=False)
			self.assertEqual(call.call_args.kwargs["timeout"], 900)
			self.assertNotIn("timeout", {k: v for k, v in call.call_args.kwargs.items() if k == "params"})
			llm.complete("openai/x", [{"role": "user", "content": "hi"}], {"max_tokens": 10}, stream=False)
			self.assertEqual(call.call_args.kwargs["timeout"], 120)


class TestMeasuredContrastIsRepaired(unittest.TestCase):
	"""A colour the browser measured unreadable is fixed on the block, not sent back to the writer."""

	def test_the_block_named_by_the_probe_gets_an_ink_that_reads(self):
		from builder.site_ai.nora.contrast import repair_measured_contrast

		blocks = [{"element": "section", "baseStyles": {"backgroundColor": "#ffffff"}, "children": [
			{"element": "h2", "innerHTML": "CES MARQUES, <b>À VOS TARIFS</b>", "baseStyles": {"color": "#ffffff"}},
			{"element": "p", "innerHTML": "Un texte lisible", "baseStyles": {"color": "#222222"}},
		]}]
		findings = [{"kind": "unreadable-text", "severity": "high", "width": 1440, "where": 'h2 "CES MARQUES, À VOS TARIFS"', "detail": "contrast 1.0:1 between rgb(255, 255, 255) and the background rgb(255, 255, 255) (needs 3:1): the text cannot be read"}]
		palette = {"t-text": "#1b1a17", "t-background": "#ffffff", "t-primary": "#1d3a6e"}
		fixes = repair_measured_contrast(blocks, findings, palette)
		self.assertEqual(len(fixes), 1)
		self.assertNotEqual(blocks[0]["children"][0]["baseStyles"]["color"], "#ffffff")
		self.assertEqual(blocks[0]["children"][1]["baseStyles"]["color"], "#222222")

	def test_nothing_measured_nothing_touched(self):
		from builder.site_ai.nora.contrast import repair_measured_contrast

		blocks = [{"element": "h2", "innerHTML": "Titre", "baseStyles": {"color": "#ffffff"}}]
		self.assertEqual(repair_measured_contrast(blocks, [{"kind": "starved-text", "where": 'h2 "Titre"', "detail": "x"}], {}), [])
		self.assertEqual(blocks[0]["baseStyles"]["color"], "#ffffff")


class TestLinksToAHeldPage(unittest.TestCase):
	def test_every_link_to_a_held_route_goes_to_the_target_fragment_included(self):
		from builder.site_ai.nora.buttons import repoint_links

		blocks = [{"element": "div", "children": [
			{"element": "a", "attributes": {"href": "/nos-marques#snow"}},
			{"element": "a", "attributes": {"href": "/nos-marques"}},
			{"element": "a", "attributes": {"href": "/contact"}},
		]}]
		self.assertEqual(repoint_links(blocks, ["/nos-marques"], "/"), 2)
		self.assertEqual([c["attributes"]["href"] for c in blocks[0]["children"]], ["/", "/", "/contact"])


class TestTheGroundIsMeasured(unittest.TestCase):
	def test_a_dark_section_on_a_light_site_is_a_measured_break(self):
		m = {"widths": {1440: {"findings": [], "facts": {"band": True, "body_h1": 0, "header_logo": True, "width": 1440, "dark_sections": [{"where": 'section "Prêt à équiper votre shop ?"', "height": 420}]}}}}
		page, _chrome = visual_check.contract_findings(m, is_home=False, background_mode="light")
		self.assertEqual([p["kind"] for p in page], ["dark-ground"])
		page, _chrome = visual_check.contract_findings(m, is_home=False, background_mode="auto")
		self.assertEqual(page, [])

	def test_a_page_laid_from_its_example_keeps_the_examples_ground(self):
		# the example's dark sections, kept « as is », were measured against the light ground read off that same example, and the
		# home was rewritten on them again and again (18.11); a page the writer wrote is still held to the site's ground
		from builder.site_ai.nora.site_builder import ground_to_measure

		laid = {"home": {"name": "page-home"}}
		self.assertEqual(ground_to_measure("home", laid, "light"), "auto")
		self.assertEqual(ground_to_measure("contact", laid, "light"), "light")
		self.assertEqual(ground_to_measure("home", {}, "light"), "light")

	def test_the_page_brief_repeats_the_ground_on_every_page(self):
		site = {"site_name": "Atelier Test", "activity": "a workshop", "site_type": "vitrine", "profile": None, "page_types": ["accueil"], "background_mode": "light"}
		page = {"title": "Accueil", "route": "home", "type": "accueil"}
		handles = {"primary": "var(--t-primary)", "secondary": "var(--t-secondary)", "background": "var(--t-background)", "text": "var(--t-text)", "font-heading": "var(--t-font-heading)", "font-body": "var(--t-font-body)"}
		with patch("builder.site_ai.nora.site_builder.available_includes", return_value=[]):
			text = page_brief_text(site, FakeBrief(), page, handles, "", "classic-centered", "French", [], ("Contact", "/contact"))
		self.assertIn("GROUND: LIGHT, everywhere on this page", text)


class TestMeasuredContrastFindsTheBlockByItsText(unittest.TestCase):
	def test_a_kicker_written_as_a_span_inside_a_p_is_found(self):
		from builder.site_ai.nora.contrast import repair_measured_contrast

		blocks = [{"element": "section", "baseStyles": {"backgroundColor": "#ffffff"}, "children": [
			{"element": "p", "innerHTML": "<span>ACTUALITÉS</span>", "baseStyles": {"color": "#fafafa"}},
		]}]
		findings = [{"kind": "unreadable-text", "severity": "high", "width": 1440, "where": 'span "ACTUALITÉS"', "detail": "contrast 1.0:1 between rgb(250, 250, 250) and the background rgb(255, 255, 255) (needs 4.5:1): the text cannot be read"}]
		fixes = repair_measured_contrast(blocks, findings, {"t-text": "#1b1a17", "t-background": "#ffffff"})
		self.assertEqual(len(fixes), 1)
		self.assertNotEqual(blocks[0]["children"][0]["baseStyles"]["color"], "#fafafa")



class TestAListingNeedsEnoughToList(unittest.TestCase):
	def test_one_post_is_not_a_listing(self):
		from builder import empty_includes

		with patch.object(empty_includes.frappe.db, "exists", return_value=True), patch.object(empty_includes.frappe.db, "count", return_value=1):
			self.assertFalse(empty_includes.has_blog_posts())
		with patch.object(empty_includes.frappe.db, "exists", return_value=True), patch.object(empty_includes.frappe.db, "count", return_value=empty_includes.LISTING_MIN_POSTS):
			self.assertTrue(empty_includes.has_blog_posts())


class TestWhatCountsAsChrome(unittest.TestCase):
	def test_a_brand_logos_section_of_the_page_is_actionable_the_header_logo_is_not(self):
		from types import SimpleNamespace as NS

		critique = NS(issues=[
			NS(area="Brand logos section", severity="high", problem="sparse", fix="show all nine"),
			NS(area="Header logo", severity="high", problem="missing", fix="upload one"),
			NS(area="footer", severity="medium", problem="faint", fix="darken"),
		])
		self.assertEqual([i["area"] for i in visual_check.actionable(critique)], ["Brand logos section"])


class TestAVeilNeedsAPicture(unittest.TestCase):
	def test_a_veiled_section_without_a_picture_loses_its_veil_and_its_white_ink(self):
		from builder.site_ai.nora.contrast import read_over_photos

		blocks = [{"element": "section", "classes": ["u-over-image", "u-over-image--bottom"], "baseStyles": {"backgroundColor": "var(--t-background)", "color": "#ffffff"}, "children": [
			{"element": "div", "baseStyles": {"color": "#ffffff"}, "children": [{"element": "h2", "innerHTML": "Ces marques dans votre magasin", "baseStyles": {"color": "#ffffff"}}]},
		]}]
		fixes = read_over_photos(blocks, {"t-background": "#ffffff", "t-text": "#111111"})
		self.assertTrue(any("no picture" in f for f in fixes))
		self.assertEqual(blocks[0]["classes"], [])
		self.assertNotIn("color", blocks[0]["baseStyles"])
		self.assertNotIn("color", blocks[0]["children"][0]["children"][0]["baseStyles"])

	def test_a_veiled_section_with_a_picture_keeps_its_white_ink(self):
		from builder.site_ai.nora.contrast import read_over_photos

		blocks = [{"element": "section", "classes": ["u-over-image"], "baseStyles": {"position": "relative", "color": "#ffffff"}, "children": [
			{"element": "img", "baseStyles": {"position": "absolute", "inset": "0", "objectFit": "cover"}},
			{"element": "h2", "innerHTML": "Titre", "baseStyles": {"color": "#111111"}},
		]}]
		read_over_photos(blocks, {})
		self.assertEqual(blocks[0]["classes"], ["u-over-image"])
		self.assertEqual(blocks[0]["children"][1]["baseStyles"]["color"], "#ffffff")


class TestAnOnImageButtonNeedsAPicture(unittest.TestCase):
	def test_off_a_picture_the_on_image_button_becomes_primary(self):
		from builder.site_ai.nora.buttons import repair_button_variants

		blocks = [{"element": "section", "baseStyles": {"backgroundColor": "#faf7f2"}, "children": [
			{"element": "a", "innerHTML": "Demander un compte", "classes": ["u-btn", "u-btn--on-image"], "attributes": {"href": "/compte"}},
		]}]
		edits = repair_button_variants(blocks, {"t-primary": "#e85d2b", "t-secondary": "#1e293b", "t-background": "#faf7f2", "t-text": "#1e293b"})
		self.assertTrue(any("no picture under it" in e for e in edits))
		self.assertIn("u-btn--primary", blocks[0]["children"][0]["classes"])
		self.assertNotIn("u-btn--on-image", blocks[0]["children"][0]["classes"])


class TestATileWithItsOwnPictureGetsTheScrim(unittest.TestCase):
	def test_a_caption_on_a_background_image_tile_is_veiled(self):
		from builder.site_ai.nora.contrast import veil_copy_on_photos

		blocks = [{"element": "a", "baseStyles": {"backgroundImage": "url(/files/snow.jpg)", "backgroundSize": "cover"}, "children": [
			{"element": "h3", "innerHTML": "SNOWBOARD", "baseStyles": {"color": "#ffffff"}},
		]}]
		fixes = veil_copy_on_photos(blocks)
		self.assertEqual(len(fixes), 1)
		self.assertIn("u-over-image", blocks[0]["classes"])


class TestAnInlineColourIsRepairedToo(unittest.TestCase):
	def test_a_link_styled_inline_inside_a_paragraph_gets_a_readable_ink(self):
		from builder.site_ai.nora.contrast import repair_measured_contrast

		blocks = [{"element": "p", "innerHTML": 'Téléphone : <a href="tel:+41219888400" style="font-weight:600; color:#E85D2B">+41 21 988 84 00</a>', "baseStyles": {"color": "#1e293b"}}]
		findings = [{"kind": "unreadable-text", "severity": "medium", "width": 1440, "where": 'a "+41 21 988 84 00"', "detail": "contrast 3.5:1 between rgb(232, 93, 43) and the background rgb(255, 255, 255) (needs 4.5:1): hard to read"}]
		fixes = repair_measured_contrast(blocks, findings, {"t-text": "#1e293b", "t-background": "#ffffff", "t-primary": "#e85d2b"})
		self.assertEqual(len(fixes), 1)
		self.assertNotIn("#E85D2B", blocks[0]["innerHTML"])
		self.assertIn('style="font-weight:600; color: ', blocks[0]["innerHTML"])


class TestAMeasuredButtonChangesItsVariant(unittest.TestCase):
	def test_an_on_image_button_measured_on_white_becomes_primary(self):
		from builder.site_ai.nora.contrast import repair_measured_contrast

		blocks = [{"element": "a", "innerHTML": "Écrire à l’équipe", "classes": ["u-btn", "u-btn--on-image"], "baseStyles": {}}]
		findings = [{"kind": "unreadable-text", "severity": "high", "width": 1440, "where": 'a "Écrire à l’équipe"', "detail": "contrast 1.0:1 between rgb(255, 255, 255) and the background rgb(255, 255, 255) (needs 3:1): the text cannot be read"}]
		fixes = repair_measured_contrast(blocks, findings, {"t-text": "#1e293b", "t-background": "#ffffff"})
		self.assertEqual(len(fixes), 1)
		self.assertEqual(blocks[0]["classes"], ["u-btn", "u-btn--primary"])
		self.assertNotIn("color", blocks[0]["baseStyles"])


class TestCopyMeasuredOnAPhotoGetsTheScrim(unittest.TestCase):
	def test_the_headline_goes_white_and_its_section_takes_the_veil(self):
		from builder.site_ai.nora.contrast import repair_measured_contrast

		blocks = [{"element": "section", "baseStyles": {"position": "relative"}, "children": [
			{"element": "img", "baseStyles": {"position": "absolute", "inset": "0", "objectFit": "cover"}},
			{"element": "div", "children": [{"element": "h1", "innerHTML": "NEUF MARQUES. UN INTERLOCUTEUR SUISSE.", "baseStyles": {"color": "#1e293b"}}]},
		]}]
		findings = [{"kind": "unreadable-on-photo", "severity": "high", "width": 1440, "where": 'h1 "NEUF MARQUES. UN INTERLOCUTEUR SUISSE."', "detail": "contrast 2.1:1 between its ink rgb(30, 41, 59) and the photograph behind it (mean luminance 0.30)"}]
		fixes = repair_measured_contrast(blocks, findings, {})
		self.assertEqual(len(fixes), 1)
		self.assertIn("u-over-image", blocks[0]["classes"])
		self.assertEqual(blocks[0]["children"][1]["children"][0]["baseStyles"]["color"], "#ffffff")

	def test_the_picture_the_probe_read_names_the_section_to_veil(self):
		from builder.site_ai.nora.contrast import repair_measured_contrast

		# a two-column hero: the picture is a plain img in the second column, nothing "covers"
		blocks = [{"element": "section", "children": [
			{"element": "div", "children": [{"element": "h1", "innerHTML": "Neuf marques", "baseStyles": {"color": "#1e293b"}}]},
			{"element": "div", "children": [{"element": "img", "attributes": {"src": "/files/hero-rider.jpg"}}]},
		]}]
		findings = [{"kind": "unreadable-on-photo", "severity": "high", "width": 1440, "where": 'h1 "Neuf marques"', "picture": "/files/hero-rider.jpg", "detail": "contrast 1.5:1"}]
		fixes = repair_measured_contrast(blocks, findings, {})
		self.assertTrue(any("scrim" in f for f in fixes))
		self.assertIn("u-over-image", blocks[0]["classes"])


class TestAPictureAtInsetZeroCovers(unittest.TestCase):
	def test_an_integer_inset_of_zero_is_a_covering_picture(self):
		from builder.site_ai.nora.contrast import _covering_picture, repair_measured_contrast

		img = {"element": "img", "baseStyles": {"position": "absolute", "inset": 0, "width": "100%", "height": "100%", "objectFit": "cover"}, "dynamicValues": [{"key": "src", "property": "src", "type": "attribute"}]}
		self.assertTrue(_covering_picture(img))
		blocks = [{"element": "section", "children": [
			{"element": "div", "children": [img]},
			{"element": "div", "children": [{"element": "h1", "innerHTML": "Neuf marques.", "baseStyles": {"color": "#ffffff"}}]},
		]}]
		findings = [{"kind": "unreadable-on-photo", "severity": "high", "width": 1440, "where": 'h1 "Neuf marques."', "picture": "/files/ambiance-j0a2917.jpg", "detail": "contrast 1.5:1"}]
		fixes = repair_measured_contrast(blocks, findings, {})
		self.assertTrue(any("scrim" in f for f in fixes))
		self.assertIn("u-over-image", blocks[0]["classes"])

