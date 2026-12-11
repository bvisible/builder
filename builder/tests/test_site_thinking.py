# //// Neoffice — added file (no upstream equivalent): how hard the host's model thinks at each step of a build.
"""The host's model (Qwen4-35B-A3B since 2026-12-04) thinks at the level a request names in `chat_template_kwargs`,
but its plain lane forces thinking off on every request without tools: the "high" the page writer asked for never
reached it (2026-12-11). site_config `nora_site_thinking` sends a step to the reasoning lane of the same model with
a level and the builder's family (the lane's "site" ceiling); without the key nothing changes. No model is called."""

import unittest
from unittest.mock import patch

import frappe

from builder.site_ai.nora import thinking
from builder.site_ai.providers.litellm_provider import LiteLLMProvider

REGISTERED = {"name": "nora-think/nora"}
HOST = {"nora_site_model": "nora/nora"}
LANES = ["Nora Vision", "Nora Think", "Nora Judge"]
FAMILY = {"X-Nora-Family": "site"}


def conf(value=None):
	"""site_config as a build reads it, with or without the key."""
	return {} if value is None else {"nora_site_thinking": value}


class TestRoute(unittest.TestCase):
	def route(self, value, step, model="nora/nora", registered=True):
		with (
			patch.object(frappe, "conf", conf(value)),
			patch("builder.ai.models.ModelRegistry.find", return_value=REGISTERED if registered else None),
		):
			return thinking.route(step, model)

	def test_without_the_key_nothing_changes(self):
		for step in thinking.STEPS:
			self.assertEqual(self.route(None, step), ("nora/nora", {}))

	def test_a_step_goes_to_the_reasoning_lane_with_its_level_and_the_family(self):
		levels = {"brief": "high", "plan": "high", "page": "low"}
		for step, level in levels.items():
			self.assertEqual(
				self.route(levels, step),
				(
					"nora-think/nora",
					{
						"extra_body": {"chat_template_kwargs": {"reasoning_effort": level}, "priority": 20},
						"extra_headers": FAMILY,
					},
				),
			)

	def test_off_is_the_reasoning_lane_without_thinking(self):
		self.assertEqual(
			self.route({"page": "off"}, "page"),
			(
				"nora-think/nora",
				{
					"extra_body": {"chat_template_kwargs": {"reasoning_effort": "off"}, "priority": 20},
					"extra_headers": FAMILY,
				},
			),
		)

	def test_a_step_left_out_stays_on_its_lane(self):
		self.assertEqual(self.route({"plan": "high"}, "page"), ("nora/nora", {}))

	def test_one_level_for_every_step(self):
		for step in thinking.STEPS:
			self.assertEqual(self.route("low", step)[0], "nora-think/nora")

	def test_unknown_levels_change_nothing(self):
		for value in ("medium", "max", "", {"page": "loud"}):
			self.assertEqual(self.route(value, "page"), ("nora/nora", {}), value)

	def test_a_json_string_from_set_config_is_read(self):
		self.assertEqual(self.route('{"page": "xhigh"}', "page")[0], "nora-think/nora")
		self.assertEqual(self.route('{"page": ', "page"), ("nora/nora", {}))

	def test_a_model_that_is_not_the_hosts_is_left_alone(self):
		for model in ("managed/kimi-k3", "openrouter/anthropic/claude-sonnet-5", "nora", ""):
			self.assertEqual(self.route("high", "page", model=model), (model, {}), model)

	def test_without_a_reasoning_lane_the_plain_lane_stays(self):
		self.assertEqual(self.route("high", "page", registered=False), ("nora/nora", {}))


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


class TestThePatchNamesTheSettingOnce(unittest.TestCase):
	"""An update names the measured setting on every instance whose sites the host's model writes (2026-12-11)."""

	def run_patch(self, conf, providers_on=None):
		from builder.builder.patches import think_over_the_site_brief_and_plan_on_the_host as thinking_patch

		with (
			patch.object(frappe, "conf", frappe._dict(conf)),
			patch.object(
				thinking_patch,
				"sync_nora_providers",
				return_value=LANES if providers_on is None else providers_on,
			),
			patch.object(thinking_patch, "update_site_config") as update,
		):
			thinking_patch.execute()
		return update

	def test_an_instance_written_by_the_host_thinks_over_the_brief_and_the_plan(self):
		update = self.run_patch(dict(HOST))
		update.assert_called_once_with("nora_site_thinking", {"brief": "high", "plan": "high", "page": "off"})

	def test_the_setting_it_names_is_read_as_meant(self):
		update = self.run_patch(dict(HOST))
		written = update.call_args[0][1]
		with (
			patch.object(frappe, "conf", {"nora_site_thinking": written}),
			patch("builder.ai.models.ModelRegistry.find", return_value=REGISTERED),
		):
			self.assertEqual(
				thinking.route("plan", "nora/nora")[1]["extra_body"]["chat_template_kwargs"],
				{"reasoning_effort": "high"},
			)
			self.assertEqual(
				thinking.route("page", "nora/nora")[1]["extra_body"]["chat_template_kwargs"],
				{"reasoning_effort": "off"},
			)

	def test_a_value_already_there_stays(self):
		for value in ({"page": "low"}, "low", ""):
			self.run_patch({**HOST, "nora_site_thinking": value}).assert_not_called()

	def test_an_instance_not_written_by_the_host_is_left_alone(self):
		for conf in ({}, {"nora_site_model": ""}, {"nora_site_model": "managed/kimi-k3"}):
			self.run_patch(conf).assert_not_called()

	def test_without_the_reasoning_lane_nothing_is_named(self):
		self.run_patch(dict(HOST), ["Nora Vision", "Nora Judge"]).assert_not_called()

	def test_it_runs_after_the_patch_that_names_the_host_model_and_its_module_exists(self):
		import os

		root = os.path.dirname(os.path.dirname(__file__))
		with open(os.path.join(root, "patches.txt")) as f:
			late = f.read().split("[post_model_sync]")[1]
		name = "builder.builder.patches.think_over_the_site_brief_and_plan_on_the_host"
		self.assertIn(name, late)
		self.assertLess(
			late.index("builder.builder.patches.use_the_host_model_for_site_generation"), late.index(name)
		)
		self.assertTrue(
			os.path.exists(
				os.path.join(root, "builder", "patches", "think_over_the_site_brief_and_plan_on_the_host.py")
			)
		)
