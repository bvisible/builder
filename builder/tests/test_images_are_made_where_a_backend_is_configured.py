# //// Neoffice — added file (no upstream equivalent): a site makes images where ComfyUI is configured, with no flag.
"""An image backend is ComfyUI pointed at a server (`comfyui_url` with its key or the shared `nora_api_key`). A site
without it keeps its placeholders: an OpenAI-compatible images endpoint alone, or the text model's Ollama URL, never
switched images on. No site_config flag says it any more (15.12.2026): `image_generation_enabled` is read by nothing,
so a flag left in a site_config, on or off, changes nothing. No image is made, nothing is sent."""

import unittest
from unittest.mock import patch

import frappe

from builder.api import _image_backend_available
from builder.site_ai.config import get_image_settings

COMFYUI = {"comfyui_url": "https://comfy.example.test", "comfyui_api_key": "k-test"}
COMFYUI_SHARED_KEY = {"comfyui_url": "https://comfy.example.test", "nora_api_key": "k-shared"}
# what a site_config may still hold of the retired flag: absent, off, on
OLD_FLAG = ({}, {"image_generation_enabled": 0}, {"image_generation_enabled": 1})
FLAG_ON = {"image_generation_enabled": 1}
IMAGES_ENDPOINT = {"image_base_url": "https://images.example.test"}
TEXT_MODEL_OLLAMA = (
	{"ollama_url": "http://ollama.example.test:11434"},
	{"ollama_base_url": "http://ollama.example.test"},
)


class Site(unittest.TestCase):
	"""A site whose site_config and Builder Settings are the ones a test gives."""

	def on_site(self, conf, studio=None):
		fields = studio or {}
		with (
			patch.object(frappe, "conf", frappe._dict(conf)),
			patch("builder.site_ai.config._studio_value", side_effect=fields.get),
			patch("frappe.utils.password.get_decrypted_password", return_value=None),
		):
			return _image_backend_available(), get_image_settings()


class TestAnImageBackendIsComfyUI(Site):
	def test_comfyui_is_a_backend_whatever_the_old_flag_says(self):
		for flag in OLD_FLAG:
			self.assertTrue(self.on_site({**COMFYUI, **flag})[0], flag)
			self.assertTrue(self.on_site({**COMFYUI_SHARED_KEY, **flag})[0], flag)

	def test_a_site_without_comfyui_keeps_its_placeholders_with_the_old_flag_off_or_absent(self):
		# green on the old code too: a guard, not a proof
		for flag in OLD_FLAG[:2]:
			self.assertFalse(self.on_site(dict(flag))[0], flag)

	def test_the_old_flag_on_does_not_make_a_backend(self):
		# red on the old code, where the flag alone switched images on
		self.assertFalse(self.on_site(dict(FLAG_ON))[0])

	def test_an_images_endpoint_alone_is_no_backend_with_or_without_the_old_flag(self):
		for flag in OLD_FLAG:
			self.assertFalse(self.on_site({**IMAGES_ENDPOINT, **flag})[0], flag)
		studio = {"unpress_ai_image_base_url": "https://studio.example.test"}
		self.assertFalse(self.on_site({}, studio)[0])

	def test_the_text_model_s_ollama_url_alone_is_no_backend_with_or_without_the_old_flag(self):
		for conf in TEXT_MODEL_OLLAMA:
			for flag in OLD_FLAG:
				self.assertFalse(self.on_site({**conf, **flag})[0], (conf, flag))

	def test_a_comfyui_address_without_its_key_is_no_backend(self):
		self.assertFalse(self.on_site({"comfyui_url": "https://comfy.example.test"})[0])
		self.assertFalse(self.on_site({"comfyui_api_key": "k-test"})[0])


class TestTheImageSettings(Site):
	"""`enabled` is what a person ticked in Builder Settings; no code gates on it. `base_url` resolves as it did."""

	def test_the_site_config_flag_does_not_set_enabled(self):
		for flag in OLD_FLAG:
			self.assertFalse(self.on_site(dict(flag))[1]["enabled"], flag)

	def test_what_a_person_ticks_in_builder_settings_sets_enabled(self):
		for flag in OLD_FLAG:
			self.assertTrue(self.on_site(dict(flag), {"unpress_ai_image_enabled": 1})[1]["enabled"], flag)

	def test_the_base_url_resolves_in_the_same_order_as_before(self):
		everything = {
			"image_base_url": "https://images.example.test",
			"ollama_base_url": "http://ollama-base.example.test",
			"ollama_url": "http://ollama-url.example.test",
		}
		studio = {"unpress_ai_image_base_url": "https://studio.example.test"}
		self.assertEqual(self.on_site(everything, studio)[1]["base_url"], "https://images.example.test")
		del everything["image_base_url"]
		self.assertEqual(self.on_site(everything, studio)[1]["base_url"], "http://ollama-base.example.test")
		del everything["ollama_base_url"]
		self.assertEqual(self.on_site(everything, studio)[1]["base_url"], "http://ollama-url.example.test")
		self.assertEqual(self.on_site({}, studio)[1]["base_url"], "https://studio.example.test")
		self.assertIsNone(self.on_site({})[1]["base_url"])
