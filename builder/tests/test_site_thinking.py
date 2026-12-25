# //// Neoffice — added file (no upstream equivalent): how hard the host's model thinks at each step of a build.
"""The host's model (Mistral 5 Nano since 2026-12-22) thinks at the level a request names in `chat_template_kwargs`,
but its plain lane forces thinking off on every request without tools: the "high" the page writer asked for never
reached it (2026-12-11). `thinking.SETTING` sends a step to the reasoning lane of the same model with a level and the
builder's family (the lane's "site" ceiling), at every site: no site_config key says it (15.12.2026). No model is
called."""

import unittest
from unittest.mock import patch

import frappe

from builder.site_ai.nora import thinking
from builder.site_ai.providers.litellm_provider import LiteLLMProvider

REGISTERED = {"name": "nora-think/nora"}
FAMILY = {"X-Nora-Family": "site"}
# what site_config said before there was no key: none of it changes the setting any more
OLD_KEY_VALUES = ("low", "", "off", {"brief": "off", "plan": "low", "page": "xhigh"}, '{"page": "xhigh"}')


def lane_call(level):
	"""What a step on the reasoning lane at `level` carries."""
	return (
		"nora-think/nora",
		{
			"extra_body": {"chat_template_kwargs": {"reasoning_effort": level}, "priority": 20},
			"extra_headers": FAMILY,
		},
	)


class TestRoute(unittest.TestCase):
	def route(self, step, model="nora/nora", registered=True, conf=None):
		"""One call of `step` on a site whose site_config is `conf` (nothing set by default)."""
		with (
			patch.object(frappe, "conf", {} if conf is None else conf),
			patch("builder.ai.models.ModelRegistry.find", return_value=REGISTERED if registered else None),
		):
			return thinking.route(step, model)

	def test_the_brief_and_the_plan_go_to_the_reasoning_lane_at_high(self):
		self.assertEqual(self.route("brief"), lane_call("high"))
		self.assertEqual(self.route("plan"), lane_call("high"))

	def test_the_page_goes_to_the_reasoning_lane_with_thinking_off(self):
		self.assertEqual(self.route("page"), lane_call("none"))

	def test_no_thinking_is_said_in_the_engine_s_own_word(self):
		"""`off` is not a word of the engine: it does not refuse it, it thinks. Asked that way, a page spent 9 000 of its
		12 000 tokens on reasoning and was cut in its middle (2026-12-25)."""
		for step in thinking.STEPS:
			_, extra = self.route(step)
			sent = extra["extra_body"]["chat_template_kwargs"]["reasoning_effort"]
			self.assertNotEqual(sent, "off", step)
			self.assertEqual(sent, "none" if thinking.level(step) == "off" else thinking.level(step), step)

	def test_the_host_s_model_is_not_asked_to_carry_on_from_a_cut_page(self):
		for model in ("nora/nora", "nora-think/nora"):
			self.assertFalse(thinking.resumes(model), model)
		for model in ("managed/kimi-k3", "openrouter/anthropic/claude-sonnet-5", "m"):
			self.assertTrue(thinking.resumes(model), model)

	def test_a_call_already_on_the_reasoning_lane_stays_there_at_the_same_level(self):
		self.assertEqual(self.route("brief", model="nora-think/nora"), lane_call("high"))

	def test_the_level_of_a_step_is_the_setting_s(self):
		self.assertEqual({step: thinking.level(step) for step in thinking.STEPS}, thinking.SETTING)
		self.assertEqual(thinking.SETTING, {"brief": "high", "plan": "high", "page": "off"})
		self.assertTrue(set(thinking.SETTING.values()) <= set(thinking.LEVELS))

	def test_a_step_the_setting_does_not_name_stays_on_its_lane(self):
		self.assertIsNone(thinking.level("review"))
		self.assertEqual(self.route("review"), ("nora/nora", {}))

	def test_site_config_does_not_change_it(self):
		for value in OLD_KEY_VALUES:
			conf = {"nora_site_thinking": value}
			self.assertEqual(self.route("brief", conf=conf), lane_call("high"), value)
			self.assertEqual(self.route("page", conf=conf), lane_call("none"), value)

	def test_a_model_that_is_not_the_hosts_is_left_alone(self):
		for model in ("managed/kimi-k3", "openrouter/anthropic/claude-sonnet-5", "nora", ""):
			for step in thinking.STEPS:
				self.assertEqual(self.route(step, model=model), (model, {}), model)

	def test_without_a_reasoning_lane_the_plain_lane_stays(self):
		for step in thinking.STEPS:
			self.assertEqual(self.route(step, registered=False), ("nora/nora", {}), step)


class TestPageParams(unittest.TestCase):
	def test_without_a_level_the_parameters_are_the_same_object(self):
		params = {"max_tokens": 40000, "reasoning_effort": "high"}
		self.assertIs(thinking.page_params(params, {}), params)

	def test_the_level_rides_in_the_template_kwargs_and_the_resume_keeps_it(self):
		extra = {"extra_body": {"chat_template_kwargs": {"reasoning_effort": "low"}}, "extra_headers": FAMILY}
		params = thinking.page_params(
			{"max_tokens": 40000, "temperature": 0.7, "reasoning_effort": "high"}, extra
		)
		self.assertNotIn("reasoning_effort", params)
		self.assertEqual(params["extra_body"], extra["extra_body"])
		self.assertEqual(params["extra_headers"], FAMILY)
		# the resume after the output ceiling (site_builder._stream_text) adds its own keys to extra_body
		resume = {**params, "extra_body": {**params["extra_body"], "continue_final_message": True}}
		self.assertEqual(resume["extra_body"]["chat_template_kwargs"], {"reasoning_effort": "low"})


class TestProviderParams(unittest.TestCase):
	def test_a_provider_without_extra_params_sends_what_it_sent(self):
		provider = LiteLLMProvider(model="nora/nora", temperature=0.7, timeout=900)
		self.assertEqual(
			provider._params(None, 4000, json_mode=True),
			{
				"temperature": 0.7,
				"max_tokens": 4000,
				"response_format": {"type": "json_object"},
				"timeout": 900,
			},
		)

	def test_extra_params_reach_every_call(self):
		extra = {
			"extra_body": {"chat_template_kwargs": {"reasoning_effort": "high"}},
			"extra_headers": FAMILY,
		}
		provider = LiteLLMProvider(model="nora-think/nora", temperature=0.7, timeout=900, extra_params=extra)
		params = provider._params(None, 4000, json_mode=True)
		self.assertEqual(params["extra_body"], extra["extra_body"])
		self.assertEqual(params["extra_headers"], FAMILY)
