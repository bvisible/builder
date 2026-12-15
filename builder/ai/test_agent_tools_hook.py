# //// Neoffice — added file (no upstream equivalent): the agent reads the builder_agent_tools hook.
"""An installed app can give the agent tools through the `builder_agent_tools` hook (a function that returns
`Tool`s): Commera does, for the pages of its themes. Our fork read the other two hooks of that family
(`builder_page_data`, `builder_agent_context`) and not this one, so those tools were never offered."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from builder.ai.agent.loop import activity_summary
from builder.ai.agent.registry import Tool, build_default_registry

HOOK = "builder_agent_tools"
REAL_GET_HOOKS = frappe.get_hooks


def a_tool(name="app_probe"):
	return Tool(
		name=name,
		side="server",
		description="what the app's tool does",
		parameters={"type": "object", "properties": {}},
		handler=lambda ctx, args: "done",
		label=("Probing the page", "Probed the page"),
	)


def gives_one():
	return [a_tool()]


def gives_nothing():
	return None


def breaks():
	raise RuntimeError("the app's tools could not be built")


def gives_the_name_of_a_tool_of_the_agent():
	return [a_tool("read_page")]


def declaring(*methods):
	"""The hooks as the installed apps declare them, with `methods` as the builder_agent_tools of one app."""

	def get_hooks(hook=None, *args, **kwargs):
		if hook == HOOK:
			return [f"{__name__}.{method.__name__}" for method in methods]
		return REAL_GET_HOOKS(hook, *args, **kwargs)

	return patch("frappe.get_hooks", side_effect=get_hooks)


class TestAgentToolsHook(FrappeTestCase):
	def test_a_tool_an_app_declares_is_in_the_registry(self):
		with declaring(gives_one):
			tool = build_default_registry().get("app_probe")

		self.assertIsNotNone(tool)
		self.assertEqual(tool.side, "server")

	def test_the_tools_of_the_agent_are_all_still_there(self):
		with declaring():
			plain = set(build_default_registry().names())
		with declaring(gives_one):
			with_app = set(build_default_registry().names())

		self.assertEqual(with_app - plain, {"app_probe"})
		self.assertEqual(plain - with_app, set())

	def test_an_app_that_gives_nothing_or_fails_adds_nothing_and_costs_the_others_nothing(self):
		with declaring(breaks, gives_nothing, gives_one), patch("frappe.log_error") as log:
			registry = build_default_registry()

		self.assertIsNotNone(registry.get("app_probe"))
		self.assertIsNotNone(registry.get("read_page"))
		log.assert_called_once()
		self.assertIn("builder_agent_tools", log.call_args.args[0])

	def test_an_app_cannot_take_the_name_of_a_tool_of_the_agent(self):
		with declaring(gives_the_name_of_a_tool_of_the_agent):
			tool = build_default_registry().get("read_page")

		self.assertNotEqual(tool.description, "what the app's tool does")

	def test_its_line_in_the_chat_is_in_the_apps_words(self):
		with declaring(gives_one):
			build_default_registry()

		self.assertEqual(activity_summary("app_probe", {}, None, done=False), "Probing the page")
		self.assertEqual(activity_summary("app_probe", {}, None, done=True), "Probed the page")
