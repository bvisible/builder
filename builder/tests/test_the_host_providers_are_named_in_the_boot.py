# //// Neoffice — added file (no upstream equivalent): /providers does not list the host's own routes.
"""The host's one model is served on three routes (its main lane, and the two lanes of the page judge), each a
`Builder AI Provider` row: "Nora Vision", "Nora Think", "Nora Judge". Listed in /providers beside the providers a
person connects, they read as three models, and "Disconnect" on one of them cuts the model a whole instance writes
with. The Studio boot names them (`host_providers`) and the command leaves them out. No model is called (2026-12-18)."""

import unittest

from builder.site_ai import capabilities, managed
from builder.tests.test_host_owns_ai_settings import as_user


class TestTheHostProvidersAreNamedInTheBoot(unittest.TestCase):
	def test_the_boot_names_the_providers_the_host_runs_for_itself(self):
		with as_user("Administrator", managed=False):
			self.assertEqual(capabilities.ai_capabilities()["host_providers"], list(managed.HOST_ONLY_PROVIDERS))

	def test_they_are_the_three_routes_of_the_one_model(self):
		self.assertEqual(list(managed.HOST_ONLY_PROVIDERS), ["Nora Vision", "Nora Think", "Nora Judge"])

	def test_a_client_gets_the_same_names(self):
		with as_user("someone@example.com", managed=True):
			self.assertEqual(capabilities.ai_capabilities()["host_providers"], list(managed.HOST_ONLY_PROVIDERS))
