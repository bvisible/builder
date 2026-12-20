# //// Neoffice — added file (no upstream equivalent): the has_permission hook of the AI providers answers « no objection » on Frappe 16.
"""The hook of `Builder AI Provider` only refuses (a client of a managed instance never saves or deletes a provider).

Frappe 15 takes a None for « nothing to say » and asks the next hook. Frappe 16 takes every falsy value for a refusal, None included,
and asks the next hook on True: the hook answered None for every read, so an account that was not Administrator was refused the
providers its picker lists (20.12.2026). Nothing is written, no model is called.
"""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

import frappe

from builder.site_ai import capabilities

CLIENT = "someone@example.com"


def engine(version):
	"""The Frappe the hook believes it runs on, for the length of one `with`."""
	return patch.object(frappe, "__version__", version)


class TestTheAIProviderHookLeavesNoObjectionOnFrappe16(unittest.TestCase):
	def test_a_read_is_left_to_the_roles_on_both_engines(self):
		with patch.object(capabilities, "is_managed", return_value=True):
			with engine("16.67.1"):
				self.assertIs(capabilities.ai_provider_permission(ptype="read", user=CLIENT), True)
			with engine("15.124.0"):
				self.assertIsNone(capabilities.ai_provider_permission(ptype="read", user=CLIENT))

	def test_a_client_of_a_managed_instance_never_saves_or_deletes_on_either_engine(self):
		with patch.object(capabilities, "is_managed", return_value=True):
			for version in ("16.67.1", "15.124.0"):
				with engine(version):
					for ptype in ("write", "create", "delete"):
						self.assertIs(capabilities.ai_provider_permission(ptype=ptype, user=CLIENT), False)

	def test_the_host_and_a_self_hosted_instance_are_left_to_the_roles(self):
		with engine("16.67.1"):
			with patch.object(capabilities, "is_managed", return_value=True):
				self.assertIs(capabilities.ai_provider_permission(ptype="write", user="Administrator"), True)
			with patch.object(capabilities, "is_managed", return_value=False):
				self.assertIs(capabilities.ai_provider_permission(ptype="write", user=CLIENT), True)
		with engine("15.124.0"):
			with patch.object(capabilities, "is_managed", return_value=False):
				self.assertIsNone(capabilities.ai_provider_permission(ptype="write", user=CLIENT))

	def test_the_session_user_is_read_when_no_user_is_given(self):
		with (
			patch.object(capabilities, "is_managed", return_value=True),
			patch.object(frappe, "session", SimpleNamespace(user=CLIENT)),
		):
			self.assertIs(capabilities.ai_provider_permission(ptype="delete"), False)
