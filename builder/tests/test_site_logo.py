# //// Neoffice — added file (no upstream equivalent): each site of an instance keeps its own logo.
"""A second site's logo never replaces the business's own, which the ERP and the main site wear."""

import os
import tempfile
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from builder import branding

VARIANT = "Website Header Footer Variant"
SITE = "essai-second-site"


class TestEachSiteKeepsItsLogo(FrappeTestCase):
	def setUp(self):
		self.folder = tempfile.mkdtemp()
		for target, stub in (
			("builder.branding._public_files_dir", {"return_value": self.folder}),
			# the upload's bytes are its address: one upload is told from another
			("builder.branding._read_uploaded", {"side_effect": lambda url: url.encode()}),
		):
			patcher = patch(target, **stub)
			patcher.start()
			self.addCleanup(patcher.stop)
		if not frappe.db.exists(VARIANT, SITE):
			variant = frappe.new_doc(VARIANT)
			variant.website_profile = SITE
			variant.logo_image = branding.LOGO_PATH
			variant.insert(ignore_permissions=True, ignore_links=True)
		frappe.db.set_value(VARIANT, SITE, {"logo_image": branding.LOGO_PATH, "logo_type": "Image"})

	def file(self, path):
		with open(os.path.join(self.folder, os.path.basename(path)), "rb") as f:
			return f.read()

	def test_a_second_site_writes_its_own_file_and_leaves_the_business_logo(self):
		branding.apply_logo("/files/main.png")

		branding.apply_logo("/files/second.png", SITE)

		own = frappe.db.get_value(VARIANT, SITE, "logo_image")
		self.assertNotEqual(own, branding.LOGO_PATH)
		self.assertEqual(self.file(own), b"/files/second.png")
		self.assertEqual(self.file(branding.LOGO_PATH), b"/files/main.png")

	def test_the_second_site_shows_its_logo_with_the_version_of_its_own_file(self):
		branding.apply_logo("/files/main.png")
		branding.apply_logo("/files/second.png", SITE)
		variant = frappe.get_doc(VARIANT, SITE)

		shown = variant.get_logo_data()["image"]

		self.assertTrue(shown.startswith(f"{variant.logo_image}?v="), shown)
		self.assertNotEqual(shown.split("?v=")[1], branding.logo_version())

	def test_the_editor_shows_the_site_its_own_logo(self):
		branding.apply_logo("/files/second.png", SITE)

		found = branding.get_logo(SITE)

		self.assertFalse(found["custom"])
		self.assertTrue(found["url"].startswith(f"{frappe.db.get_value(VARIANT, SITE, 'logo_image')}?v="))

	def test_a_site_without_its_own_logo_shows_the_business_one(self):
		branding.apply_logo("/files/main.png")

		found = branding.get_logo(SITE)

		self.assertFalse(found["custom"])
		self.assertTrue(found["url"].startswith(f"{branding.LOGO_PATH}?v="), found)
