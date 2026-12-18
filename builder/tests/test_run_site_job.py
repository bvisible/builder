# //// Neoffice — added file (no upstream equivalent): the job of a conversation of the Website tab
# //// (builder/site_ai/nora/site_chat.py: run_site_job, run_resumed_site_job, resume_job).
"""The queue keeps a job by its arguments, so a turn queued before an upgrade runs after it.

`run_site_job` builds the tab's workspace and runs its runner. It takes what the tab sends today (`home`,
`screen_context`, `workspace_args`) and what a turn queued before upstream 1.40 and 1.41 still carries: the
runner's old names for the one image (`image_url`, `image_file_url`), the page (`page_id`), a key and a canvas
theme that no longer belong in a queue. No model, no network: the runner is replaced and only what it is given
is read."""

import unittest
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from builder.ai import llm
from builder.site_ai.nora import site_chat
from builder.site_ai.nora.site_chat import SiteWorkspace

KEY = "key-the-job-resolved-itself"


class JobCase(IntegrationTestCase):
	def setUp(self):
		patches = (
			patch.object(site_chat, "SiteChatRunner"),
			patch.object(llm, "resolve_api_key", return_value=KEY),
			patch("builder.site_ai.nora.api.site_home_page", return_value="home-page"),
			patch("frappe.set_user_lang"),
		)
		self.runner, self.resolved, self.home_page, self.language = (p.start() for p in patches)
		for p in patches:
			self.addCleanup(p.stop)

	def started(self):
		"""What the job gave the runner: its arguments, its keywords, and the workspace among them."""
		self.runner.assert_called_once()
		call = self.runner.call_args
		self.runner.return_value.run.assert_called_once_with()
		return call.args, call.kwargs, call.kwargs["workspace"]


class TestTheJobOfToday(JobCase):
	def test_the_tab_sends_its_home_screen_and_workspace_arguments(self):
		next_builds = [{"page_id": "page-2", "title": "Contact", "route": "contact"}]
		site_chat.run_site_job(
			"change the title",
			"vendor/model",
			"Main",
			home="site:Main",
			screen_context={"tab": "pages"},
			workspace_args={"page_id": "page-1", "next_builds": next_builds},
			session_id="a-chat",
			user="someone@example.com",
			effort="high",
		)

		args, kwargs, workspace = self.started()
		# the key is the job's own, resolved from the model; what rides along is the runner's
		self.assertEqual(args, ("change the title", "vendor/model", KEY))
		self.resolved.assert_called_once_with("vendor/model")
		self.assertEqual(
			{key: value for key, value in kwargs.items() if key != "workspace"},
			{"session_id": "a-chat", "user": "someone@example.com", "effort": "high"},
		)
		self.assertIsInstance(workspace, SiteWorkspace)
		self.assertEqual(workspace.home, "site:Main")
		self.assertEqual(workspace.site_profile, "Main")
		self.assertEqual(workspace.page_id, "page-1")
		self.assertEqual(workspace.screen_context, {"tab": "pages"})
		self.assertEqual(workspace.next_builds, next_builds)
		# the worker speaks the person's language, not the site's config language
		self.language.assert_called_once_with(frappe.session.user)

	def test_the_site_is_the_homes_when_the_job_names_none(self):
		site_chat.run_site_job("hello", "m", home="site:Other site")

		workspace = self.started()[2]
		self.assertEqual(workspace.site_profile, "Other site")
		self.assertEqual(workspace.home, "site:Other site")
		self.home_page.assert_called_once_with("Other site")

	def test_the_instances_only_site_has_no_profile(self):
		site_chat.run_site_job("hello", "m", home="site:")

		workspace = self.started()[2]
		self.assertIsNone(workspace.site_profile)
		self.home_page.assert_called_once_with(None)

	def test_a_resumed_turn_names_no_page_and_goes_on_from_the_sites_home_page(self):
		site_chat.run_site_job("go on", "m", "Main", session_id="a-chat")

		workspace = self.started()[2]
		self.assertEqual(workspace.page_id, "home-page")
		self.home_page.assert_called_once_with("Main")
		self.assertEqual(workspace.home, "site:Main")

	def test_the_page_the_tab_names_is_kept(self):
		site_chat.run_site_job("hello", "m", "Main", workspace_args={"page_id": "page-1"})

		self.assertEqual(self.started()[2].page_id, "page-1")


class TestAJobQueuedBeforeTheUpgrade(JobCase):
	def test_the_runners_old_names_for_the_image_and_the_page_still_work(self):
		site_chat.run_site_job(
			"look at this",
			"m",
			"Main",
			image_url="data:image/png;base64,AAAA",
			image_file_url="/files/looked-at.png",
			page_id="queued-page",
			session_id="a-chat",
		)

		_args, kwargs, workspace = self.started()
		# the one image is the list the runner takes now
		image = {"data": "data:image/png;base64,AAAA", "url": "/files/looked-at.png"}
		self.assertEqual(kwargs["images"], [image])
		for old in ("image_url", "image_file_url", "page_id"):
			self.assertNotIn(old, kwargs)
		self.assertEqual(workspace.page_id, "queued-page")
		self.assertEqual(kwargs["session_id"], "a-chat")

	def test_an_image_with_no_file_has_an_empty_url(self):
		site_chat.run_site_job("look at this", "m", "Main", image_url="data:image/png;base64,AAAA")

		self.assertEqual(self.started()[1]["images"], [{"data": "data:image/png;base64,AAAA", "url": ""}])

	def test_a_key_and_a_canvas_theme_in_the_queue_are_dropped(self):
		site_chat.run_site_job("hello", "m", "Main", api_key="sk-zz-test-queued-key", canvas_theme="dark")

		args, kwargs, _workspace = self.started()
		self.assertEqual(args[2], KEY)
		self.assertNotIn("api_key", kwargs)
		self.assertNotIn("canvas_theme", kwargs)

	def test_the_page_of_the_workspace_arguments_wins_over_the_old_one(self):
		site_chat.run_site_job("hello", "m", "Main", page_id="old", workspace_args={"page_id": "new"})

		self.assertEqual(self.started()[2].page_id, "new")

	def test_the_workspace_arguments_given_are_not_changed(self):
		given = {"next_builds": []}
		site_chat.run_site_job("hello", "m", "Main", page_id="old", workspace_args=given)

		self.assertEqual(given, {"next_builds": []})


class TestAResumedJob(JobCase):
	def test_the_site_is_the_conversations(self):
		with patch.object(site_chat, "session_site", return_value="Main") as site_of:
			site_chat.run_resumed_site_job("go on", "m", session_id="a-chat", user="someone@example.com")

		site_of.assert_called_once_with("a-chat")
		_args, kwargs, workspace = self.started()
		self.assertEqual(workspace.site_profile, "Main")
		self.assertEqual(workspace.home, "site:Main")
		self.assertEqual(kwargs["session_id"], "a-chat")
		self.assertEqual(kwargs["user"], "someone@example.com")

	def test_the_canvas_theme_is_dropped_and_the_screen_it_resumes_on_is_kept(self):
		with patch.object(site_chat, "session_site", return_value="Main"):
			site_chat.run_resumed_site_job(
				"go on", "m", session_id="a-chat", canvas_theme="dark", screen_context={"tab": "pages"}
			)

		_args, kwargs, workspace = self.started()
		self.assertNotIn("canvas_theme", kwargs)
		self.assertEqual(workspace.screen_context, {"tab": "pages"})

	def test_a_resume_with_no_conversation_looks_the_site_up_nowhere(self):
		with patch.object(site_chat, "session_site") as site_of:
			site_chat.run_resumed_site_job("go on", "m", home="site:Other site")

		site_of.assert_not_called()
		self.assertEqual(self.started()[2].site_profile, "Other site")


class TestHowAConversationGoesOn(unittest.TestCase):
	def test_a_conversation_of_the_tab_goes_on_in_its_own_runner_and_the_editors_does_not(self):
		with patch.object(site_chat, "is_site_session", return_value=True):
			self.assertIs(site_chat.resume_job("a-chat"), site_chat.run_resumed_site_job)
		with patch.object(site_chat, "is_site_session", return_value=False):
			self.assertIsNone(site_chat.resume_job("an-editor-chat"))

	def test_the_queue_finds_the_job_by_its_import_path(self):
		for job in (site_chat.run_site_job, site_chat.run_resumed_site_job):
			with self.subTest(job=job.__name__):
				self.assertEqual(job.__qualname__, job.__name__)
				self.assertIs(frappe.get_attr(f"{job.__module__}.{job.__qualname__}"), job)
