# //// Neoffice — added file (no upstream equivalent): who may call what the Media and Articles views of the dashboard call.
"""Media (the site's images, its links) and Articles (the blog) are views of the dashboard since 11.12.2026
(`/builder/dashboard/media`, `/builder/dashboard/articles`). Hiding their entries is not access control: the methods they
call answer a desk user who holds only Website Manager, and refuse a seller, a customer of the portal and a visitor.
Each act is played by that person, never by Administrator."""

import unittest

import frappe
from frappe.tests.roles import as_role

from builder import blog_api, media, plugins

PREFIX = "E2E-roles"
MANAGER = f"{PREFIX}-manager@yopmail.com"
SELLER = f"{PREFIX}-seller@yopmail.com"
PORTAL = f"{PREFIX}-portal@yopmail.com"

# what the views call, with arguments that touch nothing (a name that does not exist, a job that was never queued)
CALLS = (
	(media.list_media, {}),
	(media.list_links, {}),
	(media.delete_media, {"file_url": "/files/no-such-image-e2e.png"}),
	(blog_api.get_status, {}),
	(blog_api.list_posts, {}),
	(blog_api.get_post, {"name": "no-such-post-e2e"}),
	(blog_api.set_published, {"name": "no-such-post-e2e", "published": 0}),
	(blog_api.delete_post, {"name": "no-such-post-e2e"}),
	(blog_api.article_status, {"job_id": "no-such-job-e2e"}),
)


def _make_user(email: str, roles: list[str]):
	if frappe.db.exists("User", email):
		frappe.delete_doc("User", email, force=True, ignore_permissions=True)
	user = frappe.get_doc(
		{
			"doctype": "User",
			"email": email,
			"first_name": PREFIX,
			"send_welcome_email": 0,
			"user_type": "System User",
			"roles": [{"role": role} for role in roles],
		}
	)
	user.flags.no_welcome_mail = True
	user.insert(ignore_permissions=True)
	return user


class TestMediaAndArticlesAreForTheSiteManagers(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		_make_user(MANAGER, ["Website Manager"])
		_make_user(SELLER, ["Sales User"])
		frappe.db.commit()  # nosemgrep: the users are removed in tearDownClass

	@classmethod
	def tearDownClass(cls):
		for email in (MANAGER, SELLER):
			frappe.delete_doc("User", email, force=True, ignore_permissions=True)
		frappe.db.commit()  # nosemgrep

	def test_the_scene_gives_the_manager_no_system_manager(self):
		roles = set(frappe.get_roles(MANAGER))
		self.assertIn("Website Manager", roles)
		self.assertNotIn("System Manager", roles)

	def test_a_website_manager_alone_lists_the_media_and_the_links(self):
		with as_role(MANAGER):
			listed = media.list_media()
			links = media.list_links()
		self.assertEqual({"items", "total", "external", "unused"}, set(listed))
		self.assertIn("internal", links)

	def test_a_website_manager_alone_reads_the_blog_status(self):
		with as_role(MANAGER):
			status = blog_api.get_status()
		self.assertIn("installed", status)

	def test_a_website_manager_alone_lists_the_articles_while_the_blog_is_on(self):
		if not plugins.is_enabled(blog_api.PLUGIN):
			self.skipTest("the blog plugin is off on this site")
		with as_role(MANAGER):
			self.assertIsInstance(blog_api.list_posts(), list)

	def test_a_seller_is_refused_every_call_of_the_views(self):
		for method, args in CALLS:
			with self.subTest(method=method.__name__), as_role(SELLER):
				self.assertRaises(frappe.PermissionError, method, **args)

	def test_a_website_user_without_a_customer_is_refused_every_call_of_the_views(self):
		# the portal account alone, as a site without ERPNext has it (the CI's has no Customer)
		if frappe.db.exists("User", PORTAL):
			frappe.delete_doc("User", PORTAL, force=True, ignore_permissions=True)
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": PORTAL,
				"first_name": PREFIX,
				"send_welcome_email": 0,
				"user_type": "Website User",
			}
		)
		user.flags.no_welcome_mail = True
		user.insert(ignore_permissions=True)
		frappe.db.commit()  # nosemgrep: the account is removed below
		try:
			self.assertEqual(frappe.db.get_value("User", PORTAL, "user_type"), "Website User")
			for method, args in CALLS:
				with self.subTest(method=method.__name__):
					frappe.set_user(PORTAL)
					try:
						self.assertRaises(frappe.PermissionError, method, **args)
					finally:
						frappe.set_user("Administrator")
		finally:
			frappe.set_user("Administrator")
			frappe.db.rollback()
			frappe.delete_doc("User", PORTAL, force=True, ignore_permissions=True)
			frappe.db.commit()  # nosemgrep

	def test_a_customer_of_the_portal_is_refused_every_call_of_the_views(self):
		if not frappe.db.exists("DocType", "Customer"):
			self.skipTest("no Customer on this site (ERPNext is not installed)")
		customer = frappe.get_doc(
			{
				"doctype": "Customer",
				"customer_name": f"{PREFIX} Portail",
				"customer_type": "Individual",
				"email_id": PORTAL,
			}
		).insert(ignore_permissions=True)
		try:
			for method, args in CALLS:
				with (
					self.subTest(method=method.__name__),
					as_role("portal_customer", email=PORTAL, customer=customer.name),
				):
					self.assertRaises(frappe.PermissionError, method, **args)
		finally:
			# the persona commits what it makes: remove the customer, its contacts and the account by name
			frappe.db.rollback()
			for contact in frappe.get_all(
				"Contact", filters={"email_id": PORTAL}, pluck="name"
			) + frappe.get_all("Contact", filters={"user": PORTAL}, pluck="name"):
				frappe.delete_doc("Contact", contact, force=True, ignore_permissions=True)
			frappe.delete_doc("Customer", customer.name, force=True, ignore_permissions=True)
			if frappe.db.exists("User", PORTAL):
				frappe.delete_doc("User", PORTAL, force=True, ignore_permissions=True)
			frappe.db.commit()  # nosemgrep

	def test_a_visitor_is_refused_every_call_of_the_views(self):
		for method, args in CALLS:
			with self.subTest(method=method.__name__), as_role("Guest"):
				self.assertRaises(frappe.PermissionError, method, **args)
