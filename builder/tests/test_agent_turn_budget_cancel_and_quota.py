# //// Neoffice — added file (no upstream equivalent): what our fork changes in the agent's turn. Its
# //// clock follows the job's own timeout (four hours), a cancel set by another process is seen, and a
# //// refusal for quota or balance is said as such, never with the provider's own words.
"""Three behaviours of `AgentRunner` that upstream does not have.

* The turn's clock follows the job's timeout (`llm.agent_job_timeout`): a whole-site build runs inside one
  turn and takes ninety minutes and more, and the effort's own budget (half an hour) ended the turn as the
  build returned.
* `is_cancelled` reads Redis, not `frappe.local.cache`: on Frappe 15 `get_value` pins the first (empty)
  answer for the rest of the turn, and the cancel is set by ANOTHER web worker.
* A turn that fails on quota or balance says so in one fixed sentence, and the Error Log gets a short title
  first and the provider's message after (a long provider string as the title made `log_error` itself
  raise).

No network and no model: the provider is a function that raises."""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from builder.ai import api, llm
from builder.ai.agent.loop import AgentRunner
from builder.ai.agent.page.workspace import PageWorkspace
from builder.ai.agent.workspace import AgentWorkspace
from builder.ai.session import AISession, page_home
from builder.ai.test_page_changes import heading, make_page

QUOTA_SENTENCE = (
	"The AI provider refused the request — quota or balance exhausted. Please tell your administrator."
)
LOG_TITLE = "AgentRunner.run: LLM call failed"
# what a provider's message can carry: a key and a model id
SECRET = "sk-zz-test-0000-not-a-real-key"


def a_runner(effort: str | None = None, session_id: str | None = None) -> AgentRunner:
	"""A real turn's runner on a workspace with nothing in it: no page, no model."""
	return AgentRunner(
		"go", model="m", api_key="k", workspace=AgentWorkspace("test"), effort=effort, session_id=session_id
	)


class TestTheClockFollowsTheJobsTimeout(IntegrationTestCase):
	def left(self, effort: str | None, configured: int | None) -> float:
		with patch.dict(frappe.local.conf, {"builder_agent_job_timeout": configured}):
			return a_runner(effort).clock.left()

	def test_the_jobs_timeout_is_four_hours_unless_the_site_sets_one(self):
		for level in (None, *llm.Effort.LEVELS):
			with self.subTest(level=level):
				with patch.dict(frappe.local.conf, {"builder_agent_job_timeout": 0}):
					self.assertEqual(llm.agent_job_timeout(llm.Effort(level)), 14400)
		with patch.dict(frappe.local.conf, {"builder_agent_job_timeout": 7200}):
			self.assertEqual(llm.agent_job_timeout(llm.Effort("xhigh")), 7200)

	def test_the_clock_leaves_the_job_one_stalled_read_and_the_wrap_up(self):
		for level in (None, *llm.Effort.LEVELS):
			with self.subTest(level=level):
				effort = llm.Effort(level)
				expected = 14400 - effort.stall_timeout - llm.Effort.WRAP_UP
				self.assertAlmostEqual(self.left(level, 0), expected, delta=5)
				# far past the effort's own budget, which a whole-site build outlasts
				self.assertGreater(self.left(level, 0), effort.turn_budget)

	def test_the_sites_own_timeout_sets_the_clock(self):
		effort = llm.Effort("xhigh")
		expected = 7200 - effort.stall_timeout - llm.Effort.WRAP_UP
		self.assertAlmostEqual(self.left("xhigh", 7200), expected, delta=5)

	def test_a_timeout_shorter_than_the_effort_never_leaves_the_turn_less_than_the_effort_budget(self):
		effort = llm.Effort(None)
		# 100 - 120 - 60 would be a clock already spent
		self.assertAlmostEqual(self.left(None, 100), effort.turn_budget, delta=5)


class TestACancelSetByAnotherProcess(IntegrationTestCase):
	def setUp(self):
		self.session_id = f"zz-test-cancel-{frappe.generate_hash(length=8)}"
		self.runner = a_runner(session_id=self.session_id)
		self.key = self.runner.cancel_key()
		self.addCleanup(frappe.cache.delete_value, self.key)

	def tearDown(self):
		frappe.db.rollback()

	def test_the_flag_is_per_session(self):
		self.assertEqual(self.key, f"builder_ai_cancel:{self.session_id}")
		self.assertIsNone(a_runner().cancel_key())
		self.assertFalse(a_runner().is_cancelled())

	def test_a_flag_written_behind_the_runners_back_is_seen(self):
		self.assertFalse(self.runner.is_cancelled())
		# frappe.local.cache pins a miss on the first get_value: reading through it would never see the flag
		frappe.cache.get_value(self.key)
		# another worker: straight to Redis, nothing in this process's local cache
		frappe.cache.setex(frappe.cache.make_key(self.key), 60, b"1")

		self.assertTrue(self.runner.is_cancelled())
		self.runner.clear_cancel_flag()
		self.assertFalse(self.runner.is_cancelled())

	def test_the_flag_the_cancel_endpoint_sets_is_the_one_the_runner_reads(self):
		session = AISession.create({"home": "dashboard"})
		runner = a_runner(session_id=session.name)
		self.addCleanup(frappe.cache.delete_value, runner.cancel_key())
		self.assertFalse(runner.is_cancelled())

		# no turn holds the session's lock: the endpoint says so on the home's channel, to nobody here
		with patch("frappe.publish_realtime"):
			self.assertEqual(api.cancel(session.name), {"status": "not_running"})

		self.assertTrue(runner.is_cancelled())

	def test_a_redis_that_fails_is_no_cancel(self):
		with patch.object(frappe.cache, "get", side_effect=ConnectionError("redis is away")):
			self.assertFalse(self.runner.is_cancelled())


def provider_error(name: str, message: str, status_code: int | None = None) -> Exception:
	"""An exception named as litellm's (the loop matches by class name), with the provider's own message."""
	error = type(name, (Exception,), {})(message)
	if status_code:
		error.status_code = status_code
	return error


class TestAFailedTurn(IntegrationTestCase):
	def setUp(self):
		tag = frappe.generate_hash(length=6)
		route = f"zz-test-failed-turn-{tag}"
		self.page = make_page("ZZ Test failed turn", route, [heading("ftfhead", "Hello")])

	def tearDown(self):
		frappe.db.rollback()

	def fail_with(self, error: Exception):
		"""Run one turn whose provider raises `error`. Returns the message the chat saved, the error events
		sent and the Error Log calls."""
		session_id = AISession.create({"home": page_home(self.page)}).name
		runner = AgentRunner(
			"make it bolder", "m", "k", workspace=PageWorkspace(page_home(self.page)), session_id=session_id
		)

		def refuse(*args, **kwargs):
			raise error

		with (
			patch.object(llm, "complete_with_tools", refuse),
			patch("frappe.publish_realtime") as published,
			patch("frappe.log_error") as logged,
			patch.object(AgentRunner, "maybe_name_session"),
			# a RateLimitError is retried, with a sleep between the rounds
			patch.object(AgentRunner, "interruptible_sleep"),
			patch.object(frappe.db, "commit"),
		):
			runner.run()
		saved = AISession.get(session_id).get_messages()[-1]
		sent = [call.args for call in published.call_args_list]
		errors = [args[1] for args in sent if args[0].startswith("ai_chat_error")]
		logs = [call.args for call in logged.call_args_list if call.args and call.args[0] == LOG_TITLE]
		return saved, errors, logs

	def test_a_refusal_for_quota_or_balance_says_so_and_only_so(self):
		for name, message in (
			("BadRequestError", f"Insufficient balance for model vendor/secret-model with key {SECRET}"),
			("RateLimitError", f"You exceeded your current quota, please check your plan ({SECRET})"),
			("APIError", f"Your credit balance is too low to access the API ({SECRET})"),
			# a class the loop would word by itself (the key is refused): the quota wins over it
			("PermissionDeniedError", f"This account is suspended ({SECRET})"),
		):
			with self.subTest(error=name):
				saved, errors, logs = self.fail_with(provider_error(name, message))

				self.assertEqual(saved["content"], QUOTA_SENTENCE)
				self.assertEqual(saved["metadata"]["status"], "error")
				self.assertEqual([error["message"] for error in errors], [QUOTA_SENTENCE])
				# nothing the provider wrote reaches the chat, the key and the model least of all
				for shown in (saved["content"], str(saved["metadata"]), str(errors)):
					self.assertNotIn(SECRET, shown)
					self.assertNotIn("secret-model", shown)
				# the Error Log keeps all of it, the short title first
				self.assertEqual(len(logs), 1)
				title, details = logs[0]
				self.assertLessEqual(len(title), 140)
				self.assertTrue(details.startswith("Agent LLM call failed:"))
				self.assertIn(message, details)

	def test_a_provider_string_too_long_for_a_title_still_goes_to_the_log_as_a_message(self):
		message = "Insufficient balance. " + "x" * 600
		saved, _errors, logs = self.fail_with(provider_error("BadRequestError", message))

		self.assertEqual(saved["content"], QUOTA_SENTENCE)
		self.assertEqual(len(logs), 1)
		title, details = logs[0]
		self.assertEqual(title, LOG_TITLE)
		self.assertGreater(len(details), 600)
		self.assertIn(message, details)

	def test_any_other_failure_keeps_the_loops_own_words(self):
		for error, expected in (
			(provider_error("AuthenticationError", f"Invalid API key {SECRET}"), None),
			# a limit on requests is the loop's "wait a minute", not a balance the administrator must fill
			(provider_error("RateLimitError", f"Too many requests, slow down {SECRET}"), None),
			(provider_error("APIError", f"billing problem {SECRET}", status_code=402), llm.PAYMENT_FAILURE),
			(RuntimeError(f"boom {SECRET}"), llm.GENERIC_FAILURE),
		):
			with self.subTest(error=type(error).__name__):
				saved, errors, logs = self.fail_with(error)

				self.assertEqual(saved["content"], expected or llm.user_facing_error(error))
				self.assertNotEqual(saved["content"], QUOTA_SENTENCE)
				self.assertNotIn(SECRET, saved["content"])
				self.assertEqual([e["message"] for e in errors], [saved["content"]])
				self.assertEqual(len(logs), 1)
				self.assertIn(SECRET, logs[0][1])
