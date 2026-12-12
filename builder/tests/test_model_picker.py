# //// Neoffice — added file (no upstream equivalent): which models a conversation is offered.
import unittest
from unittest.mock import MagicMock, patch

from builder.ai.models import ModelRegistry
from builder.site_ai.managed import NORA_PROVIDER_NAME

# as load_models() returns them: creation order, the host's vision endpoint seeded first
ROWS = [
	{"name": "nora/nora", "label": "Nora vision", "provider": NORA_PROVIDER_NAME, "vision": True},
	{"name": "managed/chat-model", "label": "chat-model", "provider": "Managed", "vision": True},
	{"name": "managed/page-model", "label": "page-model", "provider": "Managed", "vision": True},
]


def seeded_catalog(rows=ROWS):
	return patch.object(ModelRegistry, "catalog", return_value=[dict(r) for r in rows])


def picker(rows=ROWS, host=None):
	"""The picker's entries (name, default), with the host naming `host` for the assistant (None: it names none)."""
	settings = MagicMock()
	settings.get_password.return_value = None
	with seeded_catalog(rows), patch("builder.ai.llm.provider_api_key", return_value="key"), patch(
		"frappe.get_single", return_value=settings
	), patch.object(ModelRegistry, "host_assistant_model", return_value=host), patch(
		"builder.ai.models.get_configured_default", return_value=None
	):
		return [(m["name"], m["default"]) for group in ModelRegistry.available() for m in group["models"]]


# a client of the fleet: no managed provider, the host's lanes only (2026-12-12)
CLIENT_ROWS = [
	{"name": "nora/nora", "label": "Nora", "provider": NORA_PROVIDER_NAME, "vision": True},
	{"name": "nora-think/nora", "label": "Nora think", "provider": "Nora Think", "vision": False},
	{"name": "nora-judge/nora", "label": "Nora judge", "provider": "Nora Judge", "vision": True},
]


class TestModelPicker(unittest.TestCase):
	def test_the_conversation_starts_on_the_chat_model(self):
		"""The picker starts on its first entry, and a client has no picker at all: with the
		vision endpoint seeded first, every conversation ran on the OCR model."""
		self.assertEqual([name for name, _ in picker()], ["managed/chat-model", "managed/page-model"])

	def test_a_client_is_offered_the_model_the_host_names(self):
		"""Without it a client's list was empty, and the editor's Nora sent nothing: a turn needs a selected model."""
		self.assertEqual(picker(CLIENT_ROWS, host="nora/nora"), [("nora/nora", True)])

	def test_the_host_model_is_where_a_conversation_starts(self):
		self.assertEqual(picker(host="nora/nora")[0], ("nora/nora", True))
		self.assertFalse(any(default for name, default in picker(host="nora/nora") if name != "nora/nora"))

	def test_the_judge_lanes_stay_out(self):
		self.assertEqual(picker(CLIENT_ROWS, host=None), [])

	def test_an_unknown_selection_falls_back_to_a_chat_model(self):
		with seeded_catalog():
			self.assertEqual(ModelRegistry.get_default("openrouter"), "managed/chat-model")
			# a model named explicitly still passes through
			self.assertEqual(ModelRegistry.get_default("managed/page-model"), "managed/page-model")

	def test_the_vision_endpoint_still_resolves_for_its_callers(self):
		with seeded_catalog():
			self.assertEqual(ModelRegistry.find("nora/nora")["label"], "Nora vision")
			self.assertTrue(ModelRegistry.supports_vision("nora/nora"))
