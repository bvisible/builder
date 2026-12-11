# //// Neoffice — added file (no upstream equivalent): the Media view's search and thumbnails, as the
# //// tester found them on 2026-12-11 (a search of spaces emptied the grid, a thumbnail whose file was
# //// gone answered 404 on every load, an explicit null for unused_only was refused).
import io
import os
import unittest

import frappe
from PIL import Image

from builder import media

PREFIX = "zz-media-search-"


def _png(size: int = 400) -> bytes:
	buffer = io.BytesIO()
	Image.new("RGB", (size, size), (120, 90, 60)).save(buffer, format="PNG")
	return buffer.getvalue()


class TestMediaSearchAndThumbnails(unittest.TestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.files = []

	def tearDown(self):
		frappe.set_user("Administrator")
		for name in self.files:
			if frappe.db.exists("File", name):
				frappe.delete_doc("File", name, force=True, ignore_permissions=True)
		frappe.db.commit()

	def _upload(self) -> "frappe.model.document.Document":
		doc = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": f"{PREFIX}{frappe.generate_hash(length=8)}.png",
				"content": _png(),
				"is_private": 0,
			}
		).insert(ignore_permissions=True)
		self.files.append(doc.name)
		return doc

	def test_a_search_of_spaces_lists_what_no_search_lists(self):
		doc = self._upload()
		everything = media.list_media()
		spaces = media.list_media(search="   ")
		self.assertEqual(spaces["total"], everything["total"])
		self.assertIn(doc.file_url, {item["file_url"] for item in spaces["items"]})

	def test_a_search_with_spaces_around_finds_the_file(self):
		doc = self._upload()
		found = media.list_media(search=f"  {doc.file_name}  ")
		self.assertEqual([item["file_url"] for item in found["items"]], [doc.file_url])

	def test_an_explicit_null_for_unused_only_lists_everything(self):
		self.assertEqual(media.list_media(unused_only=None)["total"], media.list_media()["total"])

	def test_a_thumbnail_whose_file_is_gone_is_never_handed_to_the_grid(self):
		doc = self._upload()
		gone = f"/files/{PREFIX}gone_small.png"
		self.assertFalse(os.path.exists(frappe.get_site_path("public", gone.lstrip("/"))))
		thumbnail = media._ensure_thumbnail(doc.name, doc.file_url, gone)
		self.assertNotEqual(thumbnail, gone)
		self.assertTrue(os.path.isfile(frappe.get_site_path("public", thumbnail.lstrip("/"))), thumbnail)

	def test_a_thumbnail_on_disk_is_kept(self):
		doc = self._upload()
		self.assertEqual(media._ensure_thumbnail(doc.name, doc.file_url, doc.file_url), doc.file_url)
