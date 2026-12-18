# //// Neoffice — added file (no upstream equivalent): the assistant speaks under the instance's name.
"""Upstream's prompts say "Bob". Ours carry a {ASSISTANT_NAME} placeholder that the runner fills from the instance
(get_assistant_name: "Nora" on Neoffice), for the editor's turns and the whole-site ones. A merge of upstream's
prompts or of the runner that leaves the placeholder, or the name upstream gives, shows to every person."""

from unittest.mock import patch

from frappe.tests import UnitTestCase

from builder.ai.agent.loop import AgentRunner
from builder.ai.agent.workspace import AgentWorkspace


def system_prompt_for(name: str, **kwargs) -> str:
	with patch("builder.site_ai.config.get_assistant_name", return_value=name):
		return AgentRunner(
			"hi", model="m", api_key="k", workspace=AgentWorkspace("test"), **kwargs
		).system_prompt


class TestTheAssistantIsNamedByTheHost(UnitTestCase):
	def test_the_prompt_says_the_name_the_instance_gives(self):
		prompt = system_prompt_for("Zedna")

		self.assertIn("You are Zedna", prompt)

	def test_no_placeholder_is_left_in_the_prompt(self):
		self.assertNotIn("{ASSISTANT_NAME}", system_prompt_for("Zedna"))

	def test_another_instance_gives_another_name(self):
		first, second = system_prompt_for("Zedna"), system_prompt_for("Quillon")

		self.assertIn("Quillon", second)
		self.assertNotIn("Zedna", second)
		self.assertNotIn("Quillon", first)

	def test_a_prompt_the_caller_gives_is_named_too(self):
		prompt = system_prompt_for("Zedna", system_prompt="Hello, I am {ASSISTANT_NAME}.")

		self.assertEqual(prompt, "Hello, I am Zedna.")
