import frappe
from frappe.integrations.frappe_providers.frappecloud_billing import is_fc_site
from frappe.pulse.utils import get_app_version
from frappe.translate import get_translations_from_apps, get_user_translations
from frappe.utils.telemetry import capture
from frappe.utils.telemetry.pulse.client import is_enabled as is_telemetry_enabled

from builder.editor_demo import EditorDemo
from builder.utils import get_builder_path

no_cache = 1


def get_context(context):
	context.builder_path = get_builder_path()
	context.boot = get_boot()
	if demo := EditorDemo.from_app_path(frappe.form_dict.app_path):
		# no csrf token or session details: the demo must stay inert for signed-in visitors too
		demo.set_context(context)
		return

	# //// Neoffice — the opt-in, inert editor demo above is public by design (it carries only a page the
	# //// site already publishes). Everything below is the shell, and the shell is for people who may author pages. Upstream serves it to any
	# //// signed-in user and lets the router alert() "no permission" and send them to /app:
	# //// for a portal customer (no desk) that is a modal dead end ending on "Not permitted".
	# //// Refused here instead, on the same source of truth as require_builder_role (the
	# //// Builder Page write permission): frappe renders its 403 page. A Guest goes straight
	# //// to the login page the router would have sent them to, without loading the app.
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = f"/login?redirect-to=/{context.builder_path}"
		raise frappe.Redirect
	if not frappe.has_permission("Builder Page", "write"):
		raise frappe.PermissionError(frappe._("You do not have permission to use the site builder"))
	csrf_token = frappe.sessions.get_csrf_token()
	frappe.db.commit()  # nosemgrep
	context.csrf_token = csrf_token
	context.site_name = frappe.local.site
	if frappe._dev_server:
		# production proxies socket.io on the page's origin, bench start runs it on a port of its own
		context.socketio_port = frappe.conf.socketio_port
	context.builder_version = get_app_version("builder")
	# developer mode
	context.is_developer_mode = frappe.conf.developer_mode
	context.is_fc_site = is_fc_site()
	context.is_read_only_mode = bool(frappe.flags.read_only)
	if frappe.session.user != "Guest":
		capture("active_site", "builder")


def get_boot() -> dict:
	from builder.account_onboarding import is_password_needed  # it imports this module

	# only Builder's own catalog, the editor never looks up another app's strings
	lang = frappe.local.lang
	# //// Neoffice — and the catalogs the Neoffice cockpit around the editor draws its own words from
	# //// (neoffice_theme, frappe): the editor never looks them up, the cockpit does, through this same __.
	# //// Without them « Search… », « Favorites », « Collapse menu » stayed English on /builder (07.10).
	# //// Builder's own catalog comes last, so its words keep its translations.
	messages = get_translations_from_apps(lang, cockpit_catalogs())
	# //// Neoffice — and, under them, the desk's word for each string of Builder's own they leave untranslated
	# //// (see desk_words): « Disable », « Video », « Your trial has ended » stayed English on /builder (11.12).
	messages = {**desk_words(lang), **messages}
	messages.update(get_user_translations(lang) or {})
	# //// Neoffice — the Chat tab draws Nora's one conversation (see nora_chat_boot): its files, and only
	# //// its own strings, under the cockpit's and Builder's, which keep their words.
	nora_chat = nora_chat_boot(lang)
	if nora_chat:
		messages = {**nora_chat.pop("messages"), **messages}
	# //// Neoffice — the assistant's name and what this instance allows (managed models, tools
	# //// kept off, Users tab) ride the boot so a registry condition can read them at module load,
	# //// before any request. See builder/site_ai/capabilities.py and builder/plugins.py.
	from builder.plugins import get_capabilities
	from builder.site_ai.capabilities import ai_capabilities
	from builder.site_ai.editor_extension import is_on as editor_extension_on

	return {
		"system_timezone": frappe.utils.get_system_timezone(),
		# Frappe Cloud v2 signs the first user in without one, and onboarding asks for it
		"is_password_needed": is_password_needed(),
		"translated_messages": messages,
		"assistant_name": ai_capabilities()["assistant_name"],  # //// Neoffice — see above
		# //// Neoffice — editor_extension: our editor extension, not the editor, registers our items, at every site (no site key since 15.12.2026)
		"capabilities": {**get_capabilities(), "ai": ai_capabilities(), "editor_extension": editor_extension_on()},
		# the trial card opens Cloud Settings with this context, so the SDK skips its own lookup
		"cloud_settings": get_cloud_settings(),
		# content blockers stop the Pulse client, so onboarding reads the server's verdict instead
		"telemetry_enabled": is_telemetry_enabled(),
		# //// Neoffice — the Studio's telemetry plugin calls frappe.utils.telemetry.pulse (v16);
		# //// on a v15 bench that call fails with a 417 on every load. The flag tells main.ts
		# //// whether the endpoint exists. Drop with the flag once the fleet is on v16.
		"telemetry_pulse": _has_pulse(),
		# //// Neoffice — None where nora is not installed: the Chat tab is then upstream's panel.
		"nora_chat": nora_chat,
		# the home route decides on the persona survey with this, before the settings request lands
		"persona_survey_done": bool(
			frappe.get_cached_value("Builder Settings", "Builder Settings", "persona_survey_done")
		),
	}


# //// Neoffice — added function: the flag telemetry_pulse of get_boot (see there)
def _has_pulse() -> bool:
	# find_spec raises on a v15 bench, where frappe.utils.telemetry is a module, not a
	# package (the first deploy of the flag answered 500 on every Studio page)
	import importlib.util

	try:
		return importlib.util.find_spec("frappe.utils.telemetry.pulse") is not None
	except (ImportError, ValueError, AttributeError):
		return False


def get_cloud_settings() -> dict:
	try:
		from frappe.integrations.frappe_providers.cloud_settings import get_boot_context
	except ImportError:  # Cloud Settings shipped with frappe v16
		return {"enabled": False}
	return get_boot_context()


# //// Neoffice — added function (see get_boot).
def cockpit_catalogs() -> list:
	"""The apps whose translations /builder carries: the cockpit's, then Builder's own."""
	installed = set(frappe.get_installed_apps())
	return [app for app in ("frappe", "neoffice_theme") if app in installed] + ["builder"]


# //// Neoffice — added functions (see get_boot). Builder's catalog leaves a bare word empty when another app of the
# //// bench already translates it: Frappe merges every catalog into one dictionary, so a word of ours would override
# //// theirs across the desk (neoffice-devops scripts/translate/fill_po_in_place.py, `todo`). The desk shows such a
# //// word in French; the editor, which loads three catalogs only, showed it in English. Here the editor takes the
# //// desk's own word for the strings Builder says, and for those only: the whole catalogs of erpnext, crm or hrms
# //// would weigh megabytes on every opening, and nothing in any catalog changes, so the desk stays as it is.
def desk_words(lang: str) -> dict:
	"""The desk's translation of each string of Builder's own that the editor's catalogs leave untranslated."""
	if not lang or lang == "en":
		return {}
	# cleared with the site's cache (bench clear-cache, migrate), as the desk's own merged dictionary is
	return frappe.cache().hget("builder_editor_desk_words", lang, lambda: words_left_to_the_desk(lang))


def words_left_to_the_desk(lang: str) -> dict:
	"""{string Builder says: the desk's translation}, for the strings frappe, the theme and Builder leave untranslated."""
	from frappe import translate

	# every app's catalog in the desk's order; the users' translations ride on top of the boot, as before
	desk = translate.get_translations_from_apps(lang)
	own = translate.get_translations_from_apps(lang, cockpit_catalogs())
	return {key: desk[key] for key in builder_strings() if key in desk and key not in own}


def builder_strings() -> list:
	"""Every string Builder says, keyed as the editor's __ looks it up: its template locale/main.pot, read once."""
	import os

	path = frappe.get_app_path("builder", "locale", "main.pot")
	try:
		stamp = str(os.path.getmtime(path))
	except OSError:
		return []

	def build() -> list:
		from babel.messages.pofile import read_po

		# //// Neoffice — a string said with a context is keyed with it, and only so: the plain word of
		# //// another app is the very meaning the context was given to avoid (the « Built » of a page
		# //// build would read as a year of construction)
		with open(path, "rb") as handle:
			keys = {
				f"{message.id}:{message.context}" if message.context else message.id
				for message in read_po(handle)
				if message.id and isinstance(message.id, str)
			}
		return sorted(keys)

	return frappe.cache().hget("builder_editor_strings", stamp, build)


# //// Neoffice — added functions (see get_boot). Nora's one conversation in the editor's Chat tab.
# //// The desk's pages that talk with Nora share one conversation, nora.chat.Core (app nora), so that what
# //// improves it improves them all (13.11). The editor is no desk: the tab loads that conversation's files
# //// at run time (frontend/src/utils/noraChatHost.ts) with what they need of frappe. This says where they
# //// are, as the apps' own hooks name them (their ?v= included), and carries their translated strings only:
# //// the whole catalogues of nora and neoffice_activity would add some 800 KB to every opening of the editor.
NORA_CHAT_JQUERY = "/assets/frappe/js/lib/jquery/jquery.min.js"


def nora_chat_boot(lang: str) -> dict | None:
	"""Where the editor finds Nora's conversation, or None (nora not installed: upstream's panel)."""
	installed = set(frappe.get_installed_apps())
	if "nora" not in installed:
		return None
	core = hook_asset("nora", "app_include_js", "/nora_chat_core.js")
	if not core:
		return None
	# the desk's one entry (its orb, its microphone), where neoffice_activity is installed
	entry = (
		hook_asset("neoffice_activity", "app_include_js", "/nora_input.js")
		if "neoffice_activity" in installed
		else None
	)
	# //// Neoffice — the conversation's modules (blocks, dropzone, resume, document), after the conversation: on everywhere (Jérémy,
	# 13.11: « si on fait partout la même chose, c'est mieux »); they draw with the quick chat's sheet, scoped to the
	# conversation
	features = hook_asset("nora", "app_include_js", "/nora_chat_features.js")
	# //// Neoffice — the cards to validate, a module of the conversation too, after the modules (they read what the
	# desk's defaults say: desk_defaults)
	cards = hook_asset("nora", "app_include_js", "/nora_chat_cards.js") if features else None
	# //// Neoffice — the page's voice, a module too: what is said leaves as a message to the page's Nora, her answer is
	# said (Jérémy, 13.11: the page's Nora answers, never the general one); its band draws with the voice's sheet
	voice = hook_asset("nora", "app_include_js", "/nora_chat_voice.js") if features else None
	scripts = [url for url in (entry, core, features, cards, voice) if url]
	styles = [
		url
		for url in (
			hook_asset("nora", "app_include_css", "/nora_tokens.css"),
			hook_asset("nora", "app_include_css", "/nora-chat-core.css"),
			# //// Neoffice — the modules' sheet, with them (see features above)
			hook_asset("nora", "app_include_css", "/nora_quick_chat.css") if features else None,
			# //// Neoffice — the voice's band (see voice above)
			hook_asset("nora", "app_include_css", "/nora_voice_overlay.css") if voice else None,
		)
		if url
	]
	return {
		"jquery": NORA_CHAT_JQUERY,
		"styles": styles,
		"scripts": scripts,
		"lang": lang,
		"messages": nora_chat_messages(lang, scripts),
		# //// Neoffice — what the cards read of the desk (see desk_defaults)
		"desk": desk_defaults() if cards else None,
	}


# //// Neoffice — added (see nora_chat_boot): the defaults the cards to validate read as the desk does (frappe.defaults,
# //// frappe.boot.sysdefaults, the default currency's record), to write a figure, an amount and a date as it does.
DESK_DEFAULTS = (
	"currency",
	"number_format",
	"date_format",
	"float_precision",
	"currency_precision",
	"hide_currency_symbol",
	"use_number_format_from_currency",
)


def desk_defaults() -> dict:
	"""The desk's defaults the conversation's cards read, and the default currency as the desk knows it."""
	everything = frappe.defaults.get_defaults() or {}
	defaults = {key: everything.get(key) for key in DESK_DEFAULTS if everything.get(key) not in (None, "")}
	currency = None
	if defaults.get("currency"):
		currency = frappe.db.get_value(
			"Currency",
			defaults["currency"],
			["name", "symbol", "symbol_on_right", "number_format"],
			as_dict=True,
		)
	return {"defaults": defaults, "currency": currency}


def hook_asset(app: str, hook: str, name: str) -> str | None:
	"""The url an app's own hook gives one of its files (``?v=`` included), or None."""
	for url in frappe.get_hooks(hook, app_name=app) or []:
		if name in url.split("?")[0]:
			return url
	return None


def nora_chat_messages(lang: str, scripts: list[str]) -> dict:
	"""The translations of the strings these files say, from their apps' catalogues (cached per language and versions)."""
	if not lang or lang == "en" or not scripts:
		return {}

	def build() -> dict:
		import frappe.translate

		apps = sorted({url.split("/")[2] for url in scripts})
		catalog = frappe.translate.get_translations_from_apps(lang, apps)
		codes = [read_asset(url) for url in scripts]
		return strings_of(codes, catalog)

	return frappe.cache().hget("builder_nora_chat_messages", f"{lang}|{'|'.join(scripts)}", build)


def read_asset(url: str) -> str:
	"""The text of an app's public file named by its /assets url."""
	app, _, rest = url.split("?")[0].removeprefix("/assets/").partition("/")
	try:
		with open(frappe.get_app_path(app, "public", rest), encoding="utf-8") as handle:
			return handle.read()
	except OSError:
		return ""


def strings_of(codes: list[str], catalog: dict) -> dict:
	"""The part of ``catalog`` these JavaScript sources look up, keyed as the editor's __ reads it."""
	from frappe.translate import extract_messages_from_javascript_code

	out = {}
	for code in codes:
		for _line, message, context in extract_messages_from_javascript_code(code):
			key = f"{message}:{context}" if context else message
			# a string said with a context falls back to the plain one, as __ does
			for found in (key, message):
				if found in catalog:
					out[found] = catalog[found]
					break
	return out
