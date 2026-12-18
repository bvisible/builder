# //// Neoffice — added file (no upstream equivalent): the host's model has one name, "Nora".
"""The local model is one model (the alias `nora`): it reads documents, checks pages, writes sites and holds the
conversation. Its row was labelled "Nora vision", a name from the days it only read documents, and a person who opened
the editor's chat or /providers saw "Nora vision" and took it for a separate reading model. The label is "Nora", on a
new row and on a row an earlier migrate named otherwise. No model is called (2026-12-18)."""

import unittest
from unittest.mock import MagicMock, patch

from builder.site_ai import managed

HOST = {"nora_base_url": "https://plain/v1", "nora_api_key": "k"}


class TestTheHostsModelIsCalledNora(unittest.TestCase):
	def sync(self, row_exists):
		fake = MagicMock()
		fake.conf = dict(HOST)
		fake.db.exists.side_effect = lambda doctype, name=None: (
			doctype == "DocType" or (doctype == "Builder AI Model" and row_exists)
		)
		fake.get_all.return_value = []
		with patch.object(managed, "frappe", fake):
			self.assertEqual(managed.sync_nora_vision_provider(), "Nora Vision")
		return fake

	def test_a_new_row_is_called_nora(self):
		fake = self.sync(row_exists=False)
		(row,), _ = fake.get_doc.call_args
		self.assertEqual(row["doctype"], "Builder AI Model")
		self.assertEqual(row["label"], "Nora")

	def test_a_row_an_earlier_migrate_called_nora_vision_is_renamed(self):
		fake = self.sync(row_exists=True)
		changes = [
			call.args[2]
			for call in fake.db.set_value.call_args_list
			if call.args[:2] == ("Builder AI Model", "nora/nora")
		]
		self.assertEqual(len(changes), 1)
		self.assertEqual(changes[0]["label"], "Nora")
		self.assertEqual(changes[0]["enabled"], 1)
		self.assertEqual(changes[0]["supports_vision"], 1)

	def test_the_name_is_the_same_on_both_paths(self):
		self.assertEqual(managed.NORA_MODEL_LABEL, "Nora")
