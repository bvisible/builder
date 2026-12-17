# //// Neoffice — needed by the generation/chat/chrome code added below; upstream's api.py
# //// has no json import (7deba177: NameError on every site-generation path).
import json
import os
import re
from io import BytesIO
from itertools import count
from types import FunctionType, MethodType, ModuleType
from typing import Any
from urllib.parse import quote, unquote, urlparse

import frappe
# //// Neoffice — `import frappe.utils`: upstream dropped it, our code calls frappe.utils.now() 13 times, so it
# //// stays (treat it as ours). `ipaddress` and `requests` went with the SSRF guard that moved to public_fetch.py.
import frappe.utils
from frappe import _
from frappe.apps import get_apps as get_permitted_apps
from frappe.core.doctype.file.file import get_local_image
from frappe.core.doctype.file.utils import delete_file
from frappe.model.document import Document
# //// Neoffice — rate_limit: the two allow_guest endpoints we added below (newsletter
# //// subscription, click autocapture) had no ceiling at all.
from frappe.rate_limiter import rate_limit
from frappe.utils.caching import redis_cache
from frappe.utils.safe_exec import NamespaceDict, get_safe_globals
from PIL import Image
from werkzeug.wrappers import Response

from builder import builder_analytics
from builder.builder.doctype.builder_page.builder_page import BuilderPageRenderer
from builder.builder.doctype.builder_snapshot import builder_snapshot
# //// Neoffice — the footer fields a site started from another site's settings does not inherit (its VAT number,
# //// hours and payment methods are its own business); read where the site chrome is bootstrapped below.
from builder.hf_utils.footer_details import OWN_TO_THE_SITE
# //// Neoffice — builder_role_required: the guard the AI/chat/site-chrome endpoints below
# //// carry. Upstream needs none — it ships no endpoint that an untrusted caller can reach.
from builder.public_fetch import public_session
from builder.site_menu.chrome import own_menus
from builder.utils import (
	builder_role_required,
	compact_json,
	get_builder_path,
	has_page_read,
	has_page_write,
	normalize_renamed_doc,
)


@frappe.whitelist()
def get_versioned_doc(snapshot: str) -> dict:
	return builder_snapshot.get_versioned_doc(snapshot).as_dict()


# =============================================================================
# SITE TYPE CONFIGURATION CONSTANTS
# =============================================================================

# Default header/footer settings for each site type
SITE_TYPE_HEADER_FOOTER_DEFAULTS = {
	"one_page": {
		"header_style": "Transparent",
		"header_layout": "Logo | Menu Center | Icons",
		"search_type": "None",
		"show_cta": True,
		"show_user": False,
		"show_wishlist": False,
		"show_cart": False,
		"footer_template": "Minimal",
		"sticky_header": True,  # Important for one-page navigation
	},
	"vitrine": {
		"header_style": "Classic",
		"header_layout": "Logo | Menu Center | Icons",
		"search_type": "None",
		"show_cta": True,
		"show_user": False,
		"show_wishlist": False,
		"show_cart": False,
		"footer_template": "Standard",
	},
	"vitrine_user": {
		"header_style": "Classic",
		"header_layout": "Logo | Menu Center | Icons",
		"search_type": "None",
		"show_cta": True,
		"show_user": True,
		"show_wishlist": False,
		"show_cart": False,
		"footer_template": "Standard",
	},
	"blog": {
		"header_style": "Minimal",
		"header_layout": "Logo | Menu Center | Icons",
		"search_type": "Icon (overlay)",
		"show_cta": True,
		"show_user": True,
		"show_wishlist": False,
		"show_cart": False,
		"footer_template": "Standard",
	},
	"ecommerce": {
		"header_style": "Classic",
		"header_layout": "Logo | Menu Center | Icons",
		"search_type": "Icon (overlay)",
		"show_cta": False,
		"show_user": True,
		"show_wishlist": True,
		"show_cart": True,
		# //// Neoffice — a shop's footer is centred, the mark on top (2026-09-15): the columns of
		# //// an Extended footer read as a site map on a site whose footer carries a brand and its
		# //// legal pages.
		"footer_template": "Centered",
	},
	"ecommerce_search": {
		"header_style": "Classic",
		"header_layout": "Logo | Menu Center | Icons",
		"search_type": "Search Bar (inline)",
		"show_cta": False,
		"show_user": True,
		"show_wishlist": True,
		"show_cart": True,
		# //// Neoffice — see the marker above: a shop's footer is centred
		"footer_template": "Centered",
	},
	"saas": {
		"header_style": "Floating",
		"header_layout": "Logo | Menu Right | Icons",
		"search_type": "None",
		"show_cta": True,
		"show_user": True,
		"show_wishlist": False,
		"show_cart": False,
		"footer_template": "Extended",
	},
	"portfolio": {
		"header_style": "Minimal",
		"header_layout": "Logo | Menu Center | Icons",
		"search_type": "None",
		"show_cta": True,
		"show_user": False,
		"show_wishlist": False,
		"show_cart": False,
		"footer_template": "Minimal",
	},
}

# Default pages to generate for each site type
# Page configurations by site type
# Note: The AI has full creative freedom for sections - we only define pages and routes
DEFAULT_PAGES_BY_SITE_TYPE = {
	"one_page": [
		# Single page with all sections - menu will use anchor links
		{"title": "Accueil", "route": "home", "type": "one_page"},
	],
	"vitrine": [
		{"title": "Accueil", "route": "home", "type": "accueil"},
		{"title": "À propos", "route": "about", "type": "about"},
		{"title": "Services", "route": "services", "type": "services"},
		{"title": "Contact", "route": "contact", "type": "contact"},
	],
	"vitrine_user": [
		{"title": "Accueil", "route": "home", "type": "accueil"},
		{"title": "À propos", "route": "about", "type": "about"},
		{"title": "Services", "route": "services", "type": "services"},
		{"title": "Contact", "route": "contact", "type": "contact"},
	],
	"blog": [
		{"title": "Accueil", "route": "home", "type": "accueil"},
		{"title": "Articles", "route": "blog", "type": "blog"},
		{"title": "À propos", "route": "about", "type": "about"},
		{"title": "Contact", "route": "contact", "type": "contact"},
	],
	"ecommerce": [
		{"title": "Accueil", "route": "home", "type": "accueil_ecommerce"},
		{"title": "À propos", "route": "about", "type": "about"},
		{"title": "Contact", "route": "contact", "type": "contact"},
	],
	"ecommerce_search": [
		{"title": "Accueil", "route": "home", "type": "accueil_ecommerce"},
		{"title": "À propos", "route": "about", "type": "about"},
		{"title": "Contact", "route": "contact", "type": "contact"},
	],
	"saas": [
		{"title": "Accueil", "route": "home", "type": "accueil"},
		{"title": "Fonctionnalités", "route": "features", "type": "features"},
		{"title": "Tarifs", "route": "pricing", "type": "pricing"},
		{"title": "À propos", "route": "about", "type": "about"},
		{"title": "Contact", "route": "contact", "type": "contact"},
	],
	"portfolio": [
		{"title": "Accueil", "route": "home", "type": "accueil"},
		{"title": "Projets", "route": "projects", "type": "portfolio"},
		{"title": "À propos", "route": "about", "type": "about"},
		{"title": "Contact", "route": "contact", "type": "contact"},
	],
}

# Optional pages available per site type (proposed in chat, user selects)
OPTIONAL_PAGES_BY_SITE_TYPE = {
	"vitrine": [
		{"title": "FAQ", "route": "faq", "type": "faq", "description": "Frequently asked questions"},
		{"title": "Équipe", "route": "team", "type": "team", "description": "Team members presentation"},
		{"title": "Blog", "route": "articles", "type": "blog", "description": "Blog articles listing"},
		{"title": "Témoignages", "route": "testimonials", "type": "testimonials", "description": "Customer testimonials"},
	],
	"vitrine_user": [
		{"title": "FAQ", "route": "faq", "type": "faq", "description": "Frequently asked questions"},
		{"title": "Équipe", "route": "team", "type": "team", "description": "Team members presentation"},
		{"title": "Blog", "route": "articles", "type": "blog", "description": "Blog articles listing"},
		{"title": "Témoignages", "route": "testimonials", "type": "testimonials", "description": "Customer testimonials"},
	],
	"ecommerce": [
		{"title": "FAQ", "route": "faq", "type": "faq", "description": "Frequently asked questions"},
		{"title": "Livraison", "route": "shipping", "type": "custom", "description": "Shipping information"},
		{"title": "CGV", "route": "terms", "type": "custom", "description": "Terms and conditions"},
		{"title": "Blog", "route": "articles", "type": "blog", "description": "Blog articles listing"},
	],
	"ecommerce_search": [
		{"title": "FAQ", "route": "faq", "type": "faq", "description": "Frequently asked questions"},
		{"title": "Livraison", "route": "shipping", "type": "custom", "description": "Shipping information"},
		{"title": "CGV", "route": "terms", "type": "custom", "description": "Terms and conditions"},
		{"title": "Blog", "route": "articles", "type": "blog", "description": "Blog articles listing"},
	],
	"blog": [
		{"title": "FAQ", "route": "faq", "type": "faq", "description": "Frequently asked questions"},
		{"title": "Équipe", "route": "team", "type": "team", "description": "Team members presentation"},
		{"title": "Portfolio", "route": "portfolio", "type": "portfolio", "description": "Portfolio / projects showcase"},
	],
	"saas": [
		{"title": "FAQ", "route": "faq", "type": "faq", "description": "Frequently asked questions"},
		{"title": "Blog", "route": "articles", "type": "blog", "description": "Blog articles listing"},
		{"title": "Équipe", "route": "team", "type": "team", "description": "Team members presentation"},
		{"title": "Changelog", "route": "changelog", "type": "custom", "description": "Product changelog"},
	],
	"portfolio": [
		{"title": "Blog", "route": "articles", "type": "blog", "description": "Blog articles listing"},
		{"title": "Témoignages", "route": "testimonials", "type": "testimonials", "description": "Customer testimonials"},
		{"title": "Services", "route": "services", "type": "services", "description": "Services offered"},
	],
}


# =============================================================================
# AI GENERATION API (Creative AI with full freedom)
# =============================================================================


# //// Neoffice ▼▼▼ — the component catalogue, for the editor's panel (2026-09-15).
# //// The generator reads the same catalogue (site_ai/components.py); this is the other half of
# //// the promise made when it was written — that a person could drop a products carousel or a
# //// blog listing themselves, and set what it takes, instead of only the assistant being able to.
def translate_param(param: dict) -> dict:
	"""A parameter as the panel shows it: its label, meaning and choices translated, its name, type and
	default untouched. Every parameter gets a label (declared, else its name made readable): a person
	should not read `contact_model`."""
	from builder.site_ai import components

	param = dict(param)
	# //// Neoffice — the label and the choices are what the picker shows (2026-10-19), translated like `about`
	param["label"] = _(components.param_label(param))
	if param.get("about"):
		param["about"] = _(param["about"])
	# //// Neoffice — choices as [{value, label}], the value untouched
	# //// Neoffice — a parameter that names a function that lists them (`choices_from`: the shop's categories, the forms
	# //// of the site) is given that list too: the panel draws a list only for a parameter with `choices`, and drew a
	# //// free text for these, which the server then refused unless it matched a listed value to the letter. A source
	# //// that fails leaves the box a free text, so one app's list never takes the whole panel down.
	if param.get("choices") or param.get("choices_from"):
		try:
			param["choices"] = [
				{"value": c["value"], "label": _(c["label"])} for c in components.choices_of(param)
			]
		except Exception:
			frappe.log_error(f"Choices of {param['name']}"[:140], frappe.get_traceback())
	return param


# //// Neoffice — `page` added (2026-10-19): the catalogue as it stands for the open page, the suited ones first
@frappe.whitelist()
@builder_role_required()
def get_site_components(page: str | None = None, website_profile: str | None = None) -> list[dict]:
	"""The components this site can place on a page, with their parameters.

	Each one carries what it shows, the pages it suits, the parameters it takes (label, meaning,
	choices, default) and the tag to insert. A component with nothing to show on this site, a
	products carousel with no pictured product, a team with nobody in it, is reported as such
	rather than hidden: the panel says why it is greyed out, which is the answer the user needs.

	Given the open `page`, each one also says whether it is `suited` to that page (its type is one
	the component declares, and it has something to show), and the suited ones come first. The type
	is read from the page's route; a route the generator does not know (None) recommends nothing,
	every component then offers itself."""
	from builder.site_ai import components

	# //// Neoffice — the open page decides the type (its route) and the site (its profile)
	from builder.site_ai.nora.prompts import page_profile

	page_type = None
	if page:
		page_type = components.page_type_for_route(frappe.db.get_value("Builder Page", page, "route"))
		website_profile = website_profile or page_profile(page)

	out = []
	# //// Neoffice — what the site turned off in the registry (builder.api.get_available_shortcodes reads the same switch)
	off = components.disabled_paths()
	for component in components.catalogue():
		has = components.has_data(component, website_profile)
		out.append(
			{
				# //// Neoffice — the catalogue is written in English because the generator reads it as its
				# //// prompt, and the panel shows these fields exactly as they arrive: a French user
				# //// saw "Contact form" and a sentence of English under it. What a person reads goes
				# //// through _() here; the generator still reads the English. Names, paths, tags and
				# //// defaults are identifiers and stay as declared.
				"label": _(component.label),
				"path": component.path,
				"app": component.app,
				# //// Neoffice — see the block marker above: shows text translated
				"shows": _(component.shows) if component.shows else "",
				"pages": list(component.pages),
				# //// Neoffice — see the block marker above: params translated per-field
				"params": [translate_param(p) for p in component.params],
				"tag": component.tag(),
				# //// Neoffice — what a person reads, translated (2026-10-19). Not `component.note`: that one is
				# //// the generator's instruction ("never write a <form> of your own beside it"), and shown to a
				# //// person it was an English order given to somebody else.
				"help": _(component.help) if component.help else "",
				# None when the component declares no check: nothing to say about it
				"has_data": has,
				# //// Neoffice — false when the site turned it off in the registry: the panel stops offering it, and
				# //// still reads a block that carries it, so that block's options can be changed
				"enabled": component.path not in off,
				# //// Neoffice — None when the page's type is not known: nothing is recommended
				"suited": None
				if page_type is None
				else (page_type in component.pages and has is not False and component.path not in off),
			}
		)
	# //// Neoffice — the components suited to the open page first (False sorts after True, None counts as not suited)
	return sorted(out, key=lambda c: (c["suited"] is not True, c["app"], c["label"]))


@frappe.whitelist()
@builder_role_required()
def render_component_tag(path: str, values: str | dict | None = None) -> str:
	"""The tag for one catalogued component with the values the user chose.

	Built here rather than in the browser so the catalogue stays the only thing that decides
	which parameters exist: a value for a parameter the component does not declare is dropped,
	the same way it is when a generated page carries one. A value that cannot be a literal of the
	tag (a choice not on offer, a number out of range, a character that would end the Jinja
	statement) is refused with the sentence to show. And the tag built from the values must come
	back unchanged from `lawful_tag`, the gate the assistant's block tools are held to: the editor
	writes the one Jinja a page may carry through the same door, never another."""
	from builder.site_ai import components

	path = components.replaced_includes().get(path, path)  # //// Neoffice — a stored tag of a replaced include
	component = next((c for c in components.catalogue() if c.path == path), None)
	if not component:
		frappe.throw(_("Unknown component: {0}").format(path))
	# //// Neoffice — the options are read, held to what the component declares, and written only through lawful_tag
	try:
		chosen = json.loads(values or "{}") if isinstance(values, str) else (values or {})
	except ValueError:
		chosen = None
	if not isinstance(chosen, dict):
		frappe.throw(_("The options could not be read."))
	try:
		tag = component.tag(component.checked_values(chosen))
	except ValueError as error:
		frappe.throw(str(error))
	lawful = components.lawful_tag(tag)
	if lawful is None:
		frappe.throw(_("This block cannot be written with these options."))
	return lawful


# //// Neoffice — what a component's tag draws, for the editor's canvas (2026-11-01): the canvas cannot run Jinja and showed a grey card where a person
# //// wanted to see the carousel, so a change of option could only be judged on the published page. Only a lawful tag reaches the template engine:
# //// any other text is refused before it, and is never rendered.
@frappe.whitelist()
@builder_role_required()
def render_component_preview(text: str | None = None, page: str | None = None) -> dict:
	"""{"state", "html"} for a block's text: "ok" with the HTML the published page would draw, "empty" when the site has nothing for it to show,
	"unknown" when the text is not a lawful tag of a catalogued component, "error" when it could not be drawn (the card of the canvas stands in)."""
	from frappe.utils.jinja import render_template

	from builder.site_ai import components

	tag = components.lawful_tag(text or "")
	parsed = components.parse_tag(tag) if tag else None
	if not parsed:
		return {"state": "unknown", "html": ""}
	component = parsed[0]
	previous = (getattr(frappe.local, "website_profile", None), getattr(frappe.local, "website_profile_doc", None))
	try:
		# the page's own profile: a page of a secondary site draws that site's address, not the default one's
		if page and frappe.db.exists("Builder Page", page):
			frappe.get_cached_doc("Builder Page", page)._name_website_profile()
		if components.has_data(component, getattr(frappe.local, "website_profile", None)) is False:
			return {"state": "empty", "html": ""}
		return {"state": "ok", "html": render_template(tag, {})}
	except Exception as e:
		frappe.log_error("Component preview failed", f"{component.path}: {type(e).__name__}: {e}"[:500])
		return {"state": "error", "html": ""}
	finally:
		frappe.local.website_profile, frappe.local.website_profile_doc = previous


@frappe.whitelist()
@builder_role_required()
def read_component_tag(text: str | None = None) -> dict | None:
	"""Which component a block's text is, and the options it carries, so the panel can change them.

	{path, label, values} when the text is NOTHING BUT a catalogued component's tag (components.parse_tag,
	the same reading `lawful_tag` is built on); {path, label, values: None} when it names a catalogued
	component but was written by hand, which the panel then leaves alone; None for any other text."""
	from builder.site_ai import components

	if not text or "{%" not in text:
		return None
	parsed = components.parse_tag(text)
	if parsed:
		component, values = parsed
		return {"path": component.path, "label": _(component.label), "values": values}
	component = components.component_of(text)
	if component:
		return {"path": component.path, "label": _(component.label), "values": None}
	return None


# //// Neoffice — the forms of the website, for the editor (2026-10-20, plan of neoffice-maintenance#1593).
# //// A form is a record of the theme (`Site Form`); these four endpoints list, read, create and change it for the
# //// panel and its dialog. The theme checks the caller's own right on the doctype; the Builder only checks that
# //// it is a builder user. On a site without the theme (Unpress) `get_site_forms` answers {"available": false}:
# //// the capability is an answer of the server, never a fork.
@frappe.whitelist()
@builder_role_required()
def get_site_forms(page: str | None = None, website_profile: str | None = None) -> dict:
	"""The forms the open page may carry, the presets a new one starts from, and the limits of a form."""
	from builder import site_forms

	return site_forms.editor_state(page, website_profile)


@frappe.whitelist()
@builder_role_required()
def get_site_form(name: str) -> dict:
	"""One form with all its questions, as the dialog edits it."""
	from builder import site_forms

	return site_forms.get_form(name)


@frappe.whitelist(methods=["POST"])
@builder_role_required()
def create_site_form(
	preset: str = "steps", title: str | None = None, website_profile: str | None = None, kind: str | None = None
) -> dict:
	"""A new form from a preset ("simple", "steps", "questions"), in the language of its website."""
	from builder import site_forms

	return site_forms.create_form(preset, title, website_profile, kind)


@frappe.whitelist(methods=["POST"])
@builder_role_required()
def save_site_form(name: str, data: str | dict) -> dict:
	"""Replaces what `data` carries of form `name` (its title, steps, questions, delivery...). Every rule of a form
	is checked by the theme at save: a refusal comes back as the sentence to show."""
	from builder import site_forms

	try:
		parsed = json.loads(data) if isinstance(data, str) else data
	except ValueError:
		parsed = None
	if not isinstance(parsed, dict):
		frappe.throw(_("The form could not be read."))
	return site_forms.save_form(name, parsed)
# //// Neoffice ▲▲▲


@frappe.whitelist()
# //// Neoffice — builder role required: this was a bare @frappe.whitelist(), so ANY
# //// authenticated user (a portal customer included) could call it. See require_builder_role.
@builder_role_required()
def get_ai_themes():
	"""
	Get available AI generation themes.

	Returns:
		list[dict]: List of available themes with descriptions
	"""
	from builder.site_ai.design_system.themes import THEMES

	return [
		{
			"name": name,
			"label": theme.get("name", name.title()),
			"description": theme.get("description", ""),
		}
		for name, theme in THEMES.items()
	]


def _update_generation_status(job_id: str, data: dict):
	"""Update the generation status in cache and broadcast via socketio."""
	# builder_ai_ prefix: frappe.clear_cache() erases every other key of the site, and the
	# build clears the cache before its visual check waited on the image job's status
	# (wait_for_images saw "not_found" at once and reviewed pages full of placeholders)
	cache_key = f"builder_ai_site_generation_{job_id}"
	# Stamp each update — the watchdog uses this to detect dead workers.
	data = dict(data)
	data["last_update"] = frappe.utils.now()
	frappe.cache().set_value(cache_key, data, expires_in_sec=14400)  # 4 hours TTL
	print(f"[SITE_GEN] Status update: job_id={job_id}, status={data.get('status')}, progress={data.get('progress')}%, step={data.get('current_step', '')[:50]}")

	# Push to the browser via frappe.realtime (socketio). The event name is
	# prefixed with the job_id so multiple concurrent generations don't
	# interfere. The frontend subscribes in start_generation_polling().
	try:
		frappe.publish_realtime(
			event=f"builder_gen_progress:{job_id}",
			message={**data, "job_id": job_id},
			user=frappe.session.user if getattr(frappe, "session", None) else None,
			after_commit=False,
		)
	except Exception as e:
		# Never let realtime failures break generation — polling still works.
		print(f"[SITE_GEN] publish_realtime failed: {e}")


def _get_generation_status(job_id: str) -> dict:
	"""Get the generation status from cache."""
	cache_key = f"builder_ai_site_generation_{job_id}"
	return frappe.cache().get_value(cache_key) or {"status": "not_found", "error": "Job not found"}


def generate_one_image(prompt: str, width: int = 1024, height: int = 576) -> str:
	"""One image, through whichever backend this site actually has.

	The site image worker picks between Codex, ComfyUI and an OpenAI-compatible
	endpoint. Anything else that wants a picture — an article cover — has to
	make the same choice, or it works on the developer's bench and silently
	produces nothing on a site configured differently.

	Returns the /files/ URL. Raises if no backend produced one.
	"""
	from builder.site_ai.config import get_image_settings
	from builder.site_ai.generators import comfyui_client
	from builder.site_ai.logging import ai_log

	settings = get_image_settings()

	if comfyui_client.is_configured():
		healthy, why = comfyui_client.health()
		if healthy:
			return comfyui_client.generate_image(prompt, width=width, height=height)
		ai_log("warning", "ComfyUI unavailable for image, falling back", reason=why)

	from builder.site_ai.generators.image_generator import ImageGenerator

	return ImageGenerator().generate(prompt=prompt, size=f"{width}x{height}").file_url


def _image_backend_available() -> bool:
	"""Is an image backend usable on this site?

	ComfyUI must be explicitly pointed at a server (comfyui_url with its key). An OpenAI-compatible images endpoint
	alone does not switch images on: the site keeps its placeholders.
	"""
	from builder.site_ai.generators import comfyui_client

	# //// Neoffice — no site_config flag any more (15.12.2026): the key image_generation_enabled was only ever written
	# //// where ComfyUI is configured, which comfyui_client.is_configured() already says; the legacy OpenAI-compatible
	# //// endpoint alone never switched images on, and still does not.
	return bool(comfyui_client.is_configured())


def _enqueue_image_generation(placeholder_images: list) -> str:
	"""Queue the image worker and return its job id.

	Shared by the automatic post-generation path and the chat's explicit
	trigger, so both report progress under the same cache key.
	"""
	img_job_id = f"img_gen_{frappe.generate_hash(length=10)}"

	_update_generation_status(img_job_id, {
		"status": "queued",
		"progress": 0,
		"total_images": len(placeholder_images),
		"images_completed": 0,
		"images_failed": 0,
		"current_image": None,
		"error": None,
	})

	# the text-to-image backend answers in 60 to 70 s per picture since 2026-09-09
	# (Codex behind the ComfyUI proxy): the worker's budget follows the slot count
	frappe.enqueue(
		"builder.api._generate_images_worker",
		queue="default",
		# //// Neoffice — see the block marker above: timeout sized on slot count
		timeout=max(1800, 90 * len(placeholder_images) + 300),
		job_name=img_job_id,
		img_job_id=img_job_id,
		placeholder_images=placeholder_images,
	)
	return img_job_id


@frappe.whitelist()
# //// Neoffice — builder role required: this was a bare @frappe.whitelist(), so ANY
# //// authenticated user (a portal customer included) could call it. See require_builder_role.
@builder_role_required()
def get_site_generation_status(job_id: str):
	"""
	Get the status of a site generation job.

	Args:
		job_id: The job ID returned by generate_complete_site()

	Returns:
		dict: Job status with progress, current step, pages created, etc.
	"""
	return _get_generation_status(job_id)


@frappe.whitelist()
def is_site_read_only() -> bool:
	return bool(frappe.flags.read_only)


@frappe.whitelist()
def get_page_preview_html(page: str, **kwargs) -> Response:
	if not frappe.has_permission("Builder Page", "read", page):
		# //// Neoffice — PermissionError (403) rather than the plain ValidationError (417):
		# //// a refusal must be machine-readable (see builder.utils.require_builder_role).
		frappe.throw(_("No permission to preview this page"), frappe.PermissionError)

	# to load preview without publishing
	frappe.form_dict.update(kwargs)
	frappe.local.request.for_preview = True
	renderer = BuilderPageRenderer(path="")
	renderer.docname = page
	renderer.doctype = "Builder Page"
	frappe.local.no_cache = 1
	renderer.init_context()
	response = renderer.render()
	page_doc = frappe.get_cached_doc("Builder Page", page)
	frappe.enqueue_doc(
		page_doc.doctype,
		page_doc.name,
		"generate_page_preview_image",
		html=str(response.data, "utf-8"),
		queue="short",
	)
	return response


@frappe.whitelist()
@has_page_write("You do not have permission to upload assets.")
def upload_builder_asset():
	from frappe.handler import upload_file

	image_file = upload_file()
	if (
		image_file
		and image_file.file_url.endswith((".png", ".jpeg", ".jpg"))
		and frappe.get_cached_value("Builder Settings", "Builder Settings", "auto_convert_images_to_webp")
	):
		# //// Neoffice — the conversion is an optimisation, and an optimisation must never
		# //// cost the upload. It reads the file through frappe's get_local_image, which
		# //// another installed app can own: on a bench carrying the office suite, that
		# //// version refuses a plain /files/... url and threw "The File URL you've entered
		# //// is incorrect" — so EVERY image uploaded from the editor failed, logo included,
		# //// with an error naming a URL the user never typed. The file is already saved by
		# //// then; keep it, and leave it unconverted.
		try:
			convert_to_webp(file_doc=image_file)
		except Exception:
			frappe.log_error("Builder upload: webp conversion skipped", frappe.get_traceback())
			frappe.clear_messages()
			image_file.reload()
	return image_file


@frappe.whitelist()
@has_page_write("You do not have permission to import assets.")
def import_remote_assets(urls: list[str] | str) -> dict[str, str]:
	"""Pull remote images into this site and return {original_url: local_url}.

	A page that arrives from somewhere else (a paste from another site, an import)
	points at images it does not own. They break when the source moves, cannot be
	optimised, and leak traffic to a third party. URLs that cannot be fetched are
	left out so the caller keeps the original.
	"""
	if isinstance(urls, str):
		urls = frappe.parse_json(urls)

	imported = {}
	for url in list(dict.fromkeys(urls))[:MAX_IMPORTED_ASSETS]:
		if not isinstance(url, str) or not url.startswith("http"):
			continue
		try:
			imported[url] = import_remote_asset(url)
		except Exception:
			frappe.log_error(title="Builder: remote asset import failed", message=frappe.get_traceback())
	return imported


@frappe.whitelist()
@has_page_write("You do not have permission to import fonts.")
def import_remote_fonts(fonts: list[dict] | str) -> dict[str, str]:
	"""Recreate remote webfonts as User Fonts and return {family: file_url}.

	A font that keeps loading from the site it was copied from is the one asset most
	likely to fail outright, since a self hosted font is usually served without the
	CORS headers a cross origin webfont needs. Recreating it here also puts the family
	in Builder's font picker, so it can be used on blocks that never had it.
	"""
	if isinstance(fonts, str):
		fonts = frappe.parse_json(fonts)

	imported = {}
	for font in fonts[:MAX_IMPORTED_FONTS]:
		family = (font or {}).get("family", "").strip()
		url = (font or {}).get("url", "")
		if not family or not isinstance(url, str) or not url.startswith("http"):
			continue
		try:
			imported[family] = import_remote_font(family, url)
		except Exception:
			frappe.log_error(title="Builder: remote font import failed", message=frappe.get_traceback())
	return imported


MAX_IMPORTED_FONTS = 12
MAX_FONT_BYTES = 6 * 1024 * 1024
FONT_EXTENSIONS = ("woff2", "woff", "ttf", "otf")


def download_remote_file(url: str, max_bytes: int) -> tuple[bytes, str]:
	"""Body and media type of a remote file, refused as soon as it passes max_bytes."""
	response = public_session().get(url, timeout=20, stream=True, headers={"User-Agent": "FrappeBuilder/1.0"})
	response.raise_for_status()
	content = bytearray()
	for chunk in response.iter_content(64 * 1024):
		content += chunk
		if len(content) > max_bytes:
			frappe.throw(f"File is larger than {max_bytes // (1024 * 1024)}MB: {url}")
	return bytes(content), response.headers.get("content-type", "").split(";")[0].strip().lower()


def import_remote_font(family: str, url: str) -> str:
	existing = frappe.db.get_value("User Font", {"font_name": family}, "font_file")
	if existing:
		return existing

	extension = next((e for e in FONT_EXTENSIONS if urlparse(url).path.lower().endswith(f".{e}")), None)
	if not extension:
		frappe.throw(f"Not a font file: {url}")

	content = download_remote_file(url, MAX_FONT_BYTES)[0]

	file = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": f"{frappe.scrub(family)}.{extension}",
			"is_private": 0,
			"folder": "Home/Builder Uploads/Fonts",
			"content": content,
		}
	).insert()
	frappe.get_doc({"doctype": "User Font", "font_name": family, "font_file": file.file_url}).insert()
	return file.file_url


MAX_IMPORTED_ASSETS = 200
MAX_ASSET_BYTES = 12 * 1024 * 1024
# formats that lose something on a webp round trip (animation, vector text)
KEEP_AS_IS = {"image/svg+xml": "svg", "image/gif": "gif"}
# the canvas never draws more than a couple of thousand pixels across, even at 2x
MAX_IMAGE_EDGE = 2048


def import_remote_asset(url: str) -> str:
	import hashlib

	digest = hashlib.md5(url.encode()).hexdigest()[:10]
	# the name is derived from the URL, so importing the same asset twice reuses the file
	stem = f"builder-import-{digest}"
	existing = frappe.db.get_value("File", {"file_name": ["like", f"{stem}.%"]}, "file_url")
	if existing:
		return existing

	content, content_type = download_remote_file(url, MAX_ASSET_BYTES)
	extension = KEEP_AS_IS.get(content_type) or guess_keep_as_is_extension(url)
	if extension:
		return save_imported_asset(f"{stem}.{extension}", content)

	image = Image.open(BytesIO(content))
	if image.mode not in ("RGB", "RGBA"):
		image = image.convert("RGBA" if "A" in image.mode else "RGB")
	buffer = BytesIO()
	image.save(buffer, "WEBP")
	return save_imported_asset(f"{stem}.webp", buffer.getvalue())


def guess_keep_as_is_extension(url: str) -> str | None:
	path = urlparse(url).path.lower()
	for extension in KEEP_AS_IS.values():
		if path.endswith(f".{extension}"):
			return extension
	return None


def save_imported_asset(file_name: str, content: bytes) -> str:
	file = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": file_name,
			"is_private": 0,
			"folder": "Home/Builder Uploads",
			"content": content,
		}
	).insert()
	return file.file_url


@frappe.whitelist()
@has_page_write("You do not have permission to convert images.")
def convert_to_webp(image_url: str | None = None, file_doc: Document | None = None) -> str:
	"""
	Convert image to webp format.
	Handles local files, builder assets, and external URLs.
	Returns the new webp file URL or the original if conversion is not possible.
	"""
	import hashlib

	CONVERTIBLE_IMAGE_EXTENSIONS = ["png", "jpeg", "jpg"]

	def can_convert_image(extn: str) -> bool:
		return extn.lower() in CONVERTIBLE_IMAGE_EXTENSIONS

	def get_extension(filename: str) -> str:
		return filename.split(".")[-1].lower() if "." in filename else ""

	def save_as_webp(image, path: str | BytesIO) -> None:
		# a 5000px original costs ~100MB decoded and thrashes the browser's image cache,
		# so the canvas re-decodes it on every pan; thumbnail() only ever shrinks
		image.thumbnail((MAX_IMAGE_EDGE, MAX_IMAGE_EDGE))
		image.save(path, "WEBP")

	def to_webp_url(url: str, extn: str) -> str:
		return url.replace(extn, "webp")

	def to_webp_path(path: str, extn: str) -> str:
		return path.replace(extn, "webp")

	def handle_file_doc(file_doc: Document) -> str:
		if not file_doc.file_url.startswith("/files"):
			return file_doc.file_url
		image, _, extn = get_local_image(file_doc.file_url)
		if not can_convert_image(extn):
			return file_doc.file_url
		save_as_webp(image, to_webp_path(file_doc.get_full_path(), extn))
		delete_file(file_doc.get_full_path())
		file_doc.file_url = to_webp_url(file_doc.file_url, extn)
		file_doc.save()
		return file_doc.file_url

	def handle_local_url(image_url: str) -> str:
		image, _, extn = get_local_image(image_url)
		if not can_convert_image(extn):
			return image_url
		files = frappe.get_all("File", filters={"file_url": image_url}, fields=["name"], limit=1)
		if not files:
			return image_url
		file = frappe.get_doc("File", files[0].name)
		save_as_webp(image, to_webp_path(file.get_full_path(), extn))
		new_file = frappe.copy_doc(file)
		new_file.file_name = to_webp_url(file.file_name, extn)
		new_file.file_url = to_webp_url(file.file_url, extn)
		new_file.save()
		return new_file.file_url

	def handle_builder_asset(image_url: str) -> str:
		assets_path = os.path.abspath(frappe.get_app_path("builder", "www", "builder_assets"))
		image_path = os.path.abspath(frappe.get_app_path("builder", "www", image_url.lstrip("/")))
		image_path = image_path.replace("_", "-").replace("/builder-assets", "/builder_assets")
		extn = get_extension(image_path)
		if not image_path.startswith(assets_path + os.sep) or not can_convert_image(extn):
			return image_url
		image = Image.open(image_path)
		save_as_webp(image, to_webp_path(image_path, extn))
		return to_webp_url(image_url, extn)

	def get_external_webp_filename(image_url: str) -> str:
		filename = image_url.split("/")[-1].split("?")[0]
		base = filename.rsplit(".", 1)[0] if "." in filename else ""
		if not base or base.lower() == "webp" or filename.lower() == "webp":
			return f"external-{hashlib.md5(image_url.encode()).hexdigest()[:8]}.webp"
		return base + ".webp"

	def handle_external_url(image_url: str) -> str:
		url = unquote(image_url)
		content = download_remote_file(url, MAX_ASSET_BYTES)[0]
		buffer = BytesIO()
		save_as_webp(Image.open(BytesIO(content)), buffer)
		return save_imported_asset(get_external_webp_filename(url), buffer.getvalue())

	if not image_url and not file_doc:
		return ""
	if file_doc:
		return handle_file_doc(file_doc)

	image_url = image_url or ""
	if image_url.startswith("/files"):
		return handle_local_url(image_url)
	if image_url.startswith("/builder_assets"):
		return handle_builder_asset(image_url)
	if image_url.startswith("http"):
		return handle_external_url(image_url)
	return image_url


def check_app_permission():
	if frappe.session.user == "Administrator":
		return True

	if frappe.has_permission("Builder Page", ptype="write"):
		return True

	return False


@frappe.whitelist()
def open_editor(page: str | None = None) -> None:
	location = f"/{get_builder_path()}"
	if page:
		location += f"/page/{quote(page, safe='')}"
	frappe.local.response["type"] = "redirect"
	frappe.local.response["location"] = location


@frappe.whitelist()
def get_pending_invitations() -> list[dict]:
	from frappe.core.doctype.user_invitation.user_invitation import UserInvitation

	UserInvitation.validate_role("builder")
	invitations = frappe.get_all(
		"User Invitation",
		filters={"status": "Pending", "app_name": "builder"},
		fields=["name", "email", "creation", "invited_by"],
		order_by="creation desc",
	)
	for invitation in invitations:
		invitation.invited_by_name = frappe.db.get_value("User", invitation.invited_by, "full_name")
	return invitations


@frappe.whitelist()
def get_builder_users() -> list[dict]:
	from frappe.core.doctype.user_invitation.user_invitation import UserInvitation

	UserInvitation.validate_role("builder")
	role_rows = frappe.get_all(
		"Has Role",
		filters={"role": ["in", ["System Manager", "Website Manager"]], "parenttype": "User"},
		fields=["parent", "role"],
	)
	admins = {row.parent for row in role_rows if row.role == "System Manager"}
	users = frappe.get_all(
		"User",
		filters=[
			["name", "in", list({row.parent for row in role_rows})],
			["name", "not in", ["Administrator", "Guest"]],
			["enabled", "=", 1],
			["user_type", "=", "System User"],
		],
		fields=["name", "full_name", "user_image"],
		order_by="full_name",
	)
	for user in users:
		user.is_admin = user.name in admins
	return users


@frappe.whitelist()
@redis_cache()
def get_apps():
	apps = get_permitted_apps()
	app_list = [
		{
			"name": "frappe",
			"logo": "/assets/builder/images/desk.png",
			"title": "Desk",
			"route": "/app",
		}
	]
	app_list += filter(lambda app: app.get("name") != "builder", apps)

	return app_list


@frappe.whitelist()
@has_page_write("You do not have permission to update page folder.")
def update_page_folder(pages: list[str], folder_name: str) -> None:
	if not pages:
		return
	frappe.db.set_value(
		"Builder Page", {"name": ["in", pages]}, "project_folder", folder_name, update_modified=False
	)


def clone_client_scripts(source_page, new_page) -> None:
	"""Clone the source page's client scripts onto new_page with hashed names,
	so the copy never shares scripts with the source."""
	client_scripts = source_page.client_scripts
	new_page.client_scripts = []
	for script in client_scripts:
		new_script = copy_client_script(script.builder_script)
		new_page.append("client_scripts", {"builder_script": new_script.name})


# //// Neoffice — added endpoint (no upstream equivalent). The editor used to save its draft
# //// through frappe.client.set_value, which RE-READS the document before writing: check_if_latest
# //// then compares the document to itself, so frappe's optimistic lock can never fire. A draft
# //// computed before a server-side rewrite (the AI's generate_site rewrites blocks AND
# //// draft_blocks, then asks the client to refetch) was therefore accepted as-is and silently
# //// reverted the freshly built page — neoffice-maintenance#306, a reseller site, 2026-09-09: one
# //// "Publish" away from replacing the built site with the old design. The client sends the
# //// version it loaded; a draft computed on an older one is refused instead of overwriting.
@frappe.whitelist()
@has_page_write("You do not have permission to edit this page.")
def save_page_draft(page: str, draft_blocks: str | None = None, loaded_modified: str | None = None):
	"""Save the editor's draft only if it was computed on the page's current version.

	`loaded_modified` is the `modified` the editor last synchronised with. When the
	document has moved on since — another editor, or a server tool that rewrote the
	page — the draft in hand describes a page that no longer exists, so it is refused
	and the editor reloads instead of persisting a stale design.
	"""
	doc = frappe.get_doc("Builder Page", page)

	if loaded_modified:
		current = frappe.utils.get_datetime(doc.modified)
		loaded = frappe.utils.get_datetime(loaded_modified)
		if loaded < current:
			frappe.throw(
				_("This page was changed elsewhere while you were editing it. Reload before saving."),
				frappe.TimestampMismatchError,
				title=_("Page out of date"),
			)

	doc.draft_blocks = draft_blocks
	doc.save()
	return doc.as_dict()


def copy_client_script(name: str, script: str | None = None):
	new_script = frappe.copy_doc(frappe.get_doc("Builder Client Script", name), ignore_no_copy=False)
	new_script.name = get_copy_script_name(name)
	if script is not None:
		new_script.script = script
	return new_script.insert(ignore_permissions=True)


@frappe.whitelist()
@has_page_write("You do not have permission to edit client scripts")
def save_client_script_as_copy(page_name: str, script_name: str, script: str) -> str:
	"""Moves one page off a shared script onto its own copy, which carries the edit."""
	page = frappe.get_doc("Builder Page", page_name)
	rows = [row for row in page.client_scripts if row.builder_script == script_name]
	if not rows:
		frappe.throw(_("{0} is not attached to this page").format(script_name))
	new_script = copy_client_script(script_name, script)
	for row in rows:
		row.builder_script = new_script.name
	page.save()
	new_script.clear_page_cache()
	return new_script.name


@frappe.whitelist()
@has_page_write("You do not have permission to edit client scripts")
def save_client_script(name: str, script: str, modified: str | None = None) -> str:
	"""Saves a script. Pass the `modified` it was loaded with to refuse overwriting a newer save."""
	doc = frappe.get_doc("Builder Client Script", name)
	doc.script = script
	if modified:
		doc.modified = modified
	doc.save()
	return str(doc.modified)


def get_copy_script_name(name: str) -> str:
	"""Swaps the trailing hash for a fresh one, so copies of copies don't keep growing the name."""
	base = re.sub(r"(-[0-9a-f]{5})+$", "", name)
	return f"{base}-{frappe.generate_hash(length=5)}"


def get_copy_title(title: str) -> str:
	"""Numbers copies like "Home (Copy)", "Home (Copy 2)" so copying a copy doesn't stack suffixes.

	The trailing number alternative strips titles made while the number sat outside the parens."""
	base = re.sub(r" \(Copy(?: \d+)?\)(?: \d+)?$", "", title)
	siblings = frappe.get_all(
		"Builder Page", filters={"page_title": ["like", f"{base} (Copy%"]}, pluck="page_title"
	)
	pattern = rf"{re.escape(base)} \(Copy(?: (\d+))?\)"
	numbers = [int(m.group(1) or 1) for t in siblings if (m := re.fullmatch(pattern, t))]
	return f"{base} (Copy {max(numbers) + 1})" if numbers else f"{base} (Copy)"


@frappe.whitelist()
@has_page_write("You do not have permission to duplicate a page.")
def duplicate_page(page_name: str):
	page = frappe.get_doc("Builder Page", page_name)
	new_page = frappe.copy_doc(page)
	del new_page.page_name
	new_page.page_title = get_copy_title(page.page_title or page.page_name)
	new_page.route = None
	new_page.published = 0
	new_page.staging = 0
	new_page.published_at = None
	new_page.is_standard = 0
	new_page.app = None
	clone_client_scripts(page, new_page)
	new_page.flags.source = "duplicate"
	new_page.insert()
	return new_page


# Templates live on a central Builder Hub site. Builder just fetches the catalog
# and, on use, a per-page bundle over HTTP (server-side — no CORS), then builds a
# page from it. Point at the hub via `template_hub_url` in the site config (or
# common_site_config for the whole bench).
# TODO: read `builder_hub_url` too, as the plugin catalog does, so one key sets the Hub.
DEFAULT_HUB_URL = "https://preview.frappe.cloud"
# //// Neoffice — added constants for get_template_groups below (see the note there): how long a
# //// failed hub call is remembered (as long as a good answer is cached, 600 s) and how often
# //// the failure is written to the Error Log.
TEMPLATE_HUB_DOWN_KEY = "builder:template_hub_down"
TEMPLATE_HUB_DOWN_SECONDS = 600
TEMPLATE_HUB_ERROR_LOGGED_KEY = "builder:template_hub_error_logged"
TEMPLATE_HUB_ERROR_LOG_SECONDS = 3600


def hub_url() -> str:
	return (frappe.conf.get("template_hub_url") or DEFAULT_HUB_URL).rstrip("/")


@redis_cache(ttl=600)
def hub_get_cached(method: str, params_key: tuple):
	# make_get_request (not builder's make_safe_get_request, which blocks private
	# IPs and would reject a localhost hub). Trust = admin-set hub URL.
	from frappe.integrations.utils import make_get_request

	resp = make_get_request(
		f"{hub_url()}/api/method/builder_hub.api.{method}", params=dict(params_key) or None
	)
	return resp.get("message") if resp else None


def hub_get(method: str, **params):
	return hub_get_cached(method, tuple(sorted(params.items())))


@frappe.whitelist()
@has_page_read("You do not have permission to view templates.")
def get_template_groups() -> list[dict]:
	"""Template groups for the picker, fetched live from the hub. Empty (just
	Blank page) if the hub is unreachable."""
	# //// Neoffice — upstream (v1.35+) prefetches the gallery at every opening of the editor
	# //// and of the dashboard. A hub that cannot answer (unreachable, or a server without the
	# //// builder_hub app: HTTP 417) is never cached, so every page load called it again and
	# //// wrote two Error Log rows (ours, plus the one frappe's make_request writes with the
	# //// stack). The gallery stays empty either way, so a failure is remembered for
	# //// TEMPLATE_HUB_DOWN_SECONDS (the hub is not called meanwhile) and our own row is
	# //// written at most once an hour. Remove when upstream stops logging on every failure.
	cache = frappe.cache()
	down_key = f"{TEMPLATE_HUB_DOWN_KEY}:{hub_url()}"
	if cache.get_value(down_key):
		return []
	try:
		return hub_get("get_catalog") or []  # type: ignore[return-value]
	except Exception:
		# //// Neoffice — remember the failure, and log it once an hour only (see the note above).
		cache.set_value(down_key, 1, expires_in_sec=TEMPLATE_HUB_DOWN_SECONDS)
		if not cache.get_value(TEMPLATE_HUB_ERROR_LOGGED_KEY):
			frappe.log_error("Failed to fetch templates from hub")
			cache.set_value(TEMPLATE_HUB_ERROR_LOGGED_KEY, 1, expires_in_sec=TEMPLATE_HUB_ERROR_LOG_SECONDS)
		return []


# //// Neoffice — added. A hub template ships its own navbar/footer blocks, but a Neoffice
# //// site renders the centrally-managed header/footer (Website Header Footer Config)
# //// around every page: importing verbatim stacked two of each (e545a8b3).
def _strip_template_navigation(blocks: list, components: list) -> list:
	"""bvisible: drop a template's own top-level navigation/footer blocks.

	Neoffice sites render the centrally-managed header/footer (Website Header
	Footer Config) around every page; importing a hub template verbatim would
	stack the template's navbar/footer on top of ours. Removes root-level
	<nav>/<footer> elements and root-level blocks extending a bundle component
	whose name says it is a navbar/header/footer."""
	nav_component_ids = set()
	for comp in components:
		label = f"{comp.get('component_name') or ''} {comp.get('name') or ''}".lower()
		if any(token in label for token in ("navbar", "nav bar", "header", "footer")):
			if comp.get("component_id"):
				nav_component_ids.add(comp["component_id"])
			if comp.get("name"):
				nav_component_ids.add(comp["name"])

	def is_navigation(block: dict) -> bool:
		if not isinstance(block, dict):
			return False
		if block.get("element") in ("nav", "footer"):
			return True
		return block.get("extendedFromComponent") in nav_component_ids

	def strip(level_blocks: list) -> list:
		kept = [b for b in level_blocks if not is_navigation(b)]
		# Single root container (body/wrapper): strip one level deeper too
		if len(kept) == 1 and isinstance(kept[0], dict) and kept[0].get("children"):
			kept[0]["children"] = [c for c in kept[0]["children"] if not is_navigation(c)]
		return kept

	return strip(blocks if isinstance(blocks, list) else [blocks])


def create_page_from_bundle(
	bundle: dict,
	project_folder: str | None = None,
	template_page: str | None = None,
	route: str | None = None,
) -> str:
	"""Create an editable page from a fetched hub bundle and return its name.

	Installs shared components/variables/scripts/fonts, then builds the page
	from its blocks. Created pages hot-link the hub's /builder_assets/ images."""
	from frappe.modules.import_file import import_doc

	for font in bundle.get("fonts") or []:
		import_doc(docdict=font)
	for var in bundle.get("variables") or []:
		# a hub still on the pre-rename schema sends Builder Variable docs
		import_doc(docdict=normalize_renamed_doc(var))
	for comp in bundle.get("components") or []:
		import_doc(docdict=comp)

	page = bundle.get("page")
	assert isinstance(page, dict)
	preview = page.get("preview")
	# //// Neoffice — see _strip_template_navigation above (e545a8b3).
	# bvisible: hub templates ship their own navbar/footer components, but on
	# Neoffice instances navigation is provided site-wide by Website Header
	# Footer Config — keeping both stacks two headers/footers on every page.
	page_blocks = _strip_template_navigation(
		page.get("blocks") or [], bundle.get("components") or []
	)
	new_page = frappe.get_doc(
		{
			"doctype": "Builder Page",
			# //// Neoffice — a new page is named in the person's language (« Ma page »), not in English (#1200)
			"page_title": page.get("page_title") or _("My Page"),
			"preview": preview or None,
			# //// Neoffice — the stripped blocks, not the bundle's raw ones (e545a8b3).
			"draft_blocks": compact_json(page_blocks),
			"page_data_script": page.get("page_data_script"),
			"head_html": page.get("head_html"),
			"body_html": page.get("body_html"),
			"meta_description": page.get("meta_description"),
			"project_folder": project_folder or None,
			"route": route,
		}
	)
	for cs in bundle.get("client_scripts") or []:
		new_script = frappe.get_doc(
			{
				"doctype": "Builder Client Script",
				"name": get_copy_script_name(cs.get("name")),
				"script_type": cs.get("script_type"),
				"script": cs.get("script"),
			}
		)
		new_script.insert(ignore_permissions=True)
		new_page.append("client_scripts", {"builder_script": new_script.name})
	new_page.flags.source = "template"
	new_page.flags.template_page = template_page
	new_page.insert()
	# only fall back to async generation when the template carried no preview
	if not preview:
		frappe.enqueue_doc(
			"Builder Page",
			new_page.name,
			"generate_page_preview_image",
			queue="short",
			enqueue_after_commit=True,
		)
	return new_page.name or ""


@frappe.whitelist()
@has_page_write("You do not have permission to create a page.")
def create_page_from_template(template_page: str, project_folder: str | None = None) -> str:
	"""Create an editable page from a hub template and return its name."""
	try:
		bundle = hub_get("get_template_bundle", page=template_page)
	except Exception:
		frappe.log_error("Failed to fetch template bundle")
		bundle = None
	if not bundle or not bundle.get("page"):
		frappe.throw(frappe._("Could not load the selected template. Please try again."))

	assert isinstance(bundle, dict)
	return create_page_from_bundle(bundle, project_folder, template_page)


@frappe.whitelist()
@has_page_write("You do not have permission to create pages.")
def import_template_group(template_group: str) -> dict:
	"""Import all pages of a template group into a new folder and return it with the page names.

	Pages keep their template paths under one shared route prefix, so the group's relative
	nav links (href="rooms") resolve between the imported pages."""
	groups = get_template_groups()
	group = next((g for g in groups if g.get("name") == template_group), None)
	if not group:
		frappe.throw(frappe._("Template group not found."))

	pages = group.get("pages") or []
	if not pages:
		frappe.throw(frappe._("No pages found in this template group."))

	# fetch before creating the folder, so its row lock isn't held across hub requests
	bundles = fetch_group_bundles(pages)
	if not bundles:
		frappe.throw(frappe._("Could not import any pages from this template group."))

	slug = frappe.scrub(template_group).replace("_", "-")
	folder, prefix = create_import_folder(group.get("title") or template_group, slug)
	imported = import_group_pages(bundles, template_group, folder, prefix)

	# //// Neoffice — added (4c3a4979): a template group's manifest can carry a header/footer
	# //// design, applied to the site-wide config so navigation matches the template.
	# bvisible: adopting a template group = adopting its design. The group's
	# manifest can carry a header/footer design (colors, height, CTA shape...)
	# that we apply to the centrally-managed Website Header Footer Config, so
	# the site-wide navigation matches the imported template instead of
	# clashing with it (the template's own navbar/footer blocks are stripped
	# at import — see _strip_template_navigation).
	_apply_template_header_footer(group.get("header_footer"))

	return {"folder": folder, "pages": imported}


def import_group_pages(
	bundles: list[tuple[str, dict]], template_group: str, folder: str, prefix: str
) -> list[str]:
	created = []
	for name, bundle in bundles:
		route = f"{prefix}/{template_path(bundle, name, template_group)}"
		created.append(create_page_from_bundle(bundle, folder, name, route))
	return created


def fetch_group_bundles(pages: list[dict]) -> list[tuple[str, dict]]:
	bundles = []
	for page in pages:
		try:
			bundle = hub_get("get_template_bundle", page=page.get("name"))
		except Exception:
			frappe.log_error(f"Failed to fetch template bundle for {page.get('name')}")
			continue
		if bundle and bundle.get("page"):
			bundles.append((page.get("name"), bundle))
	return bundles


def template_path(bundle: dict, template_page: str, template_group: str) -> str:
	"""The route below the hub's templates/<group>/, so nested template pages keep distinct paths."""
	route = (bundle["page"].get("route") or template_page).strip("/")
	hub_prefix = f"templates/{template_group}/"
	return route.removeprefix(hub_prefix) if route.startswith(hub_prefix) else route.rsplit("/", 1)[-1]


def create_import_folder(title: str, slug: str) -> tuple[str, str]:
	"""Create a folder for an import and take its route prefix from the same suffix.

	The folder name is the doctype's primary key, so two concurrent imports can never
	claim the same folder, and with it the same prefix."""
	taken_names, taken_prefixes = taken_folder_names(title), taken_route_prefixes(slug)
	for suffix in count(1):
		name, prefix = (title, slug) if suffix == 1 else (f"{title} {suffix}", f"{slug}-{suffix}")
		if name in taken_names or prefix in taken_prefixes:
			continue
		if insert_folder(name):
			return name, prefix
		taken_names.add(name)


def insert_folder(name: str) -> bool:
	frappe.db.savepoint("builder_import_folder")
	try:
		frappe.get_doc({"doctype": "Builder Project Folder", "folder_name": name}).insert()
	except frappe.DuplicateEntryError:
		frappe.db.rollback(save_point="builder_import_folder")
		return False
	return True


def taken_folder_names(title: str) -> set[str]:
	return set(
		frappe.get_all("Builder Project Folder", filters={"name": ["like", f"{title}%"]}, pluck="name")
	)


def taken_route_prefixes(slug: str) -> set[str]:
	routes = frappe.get_all("Builder Page", filters={"route": ["like", f"{slug}%/%"]}, pluck="route")
	return {route.split("/")[0] for route in routes}


# //// Neoffice — added: the address a map include falls back to when the page passes none.
# //// A Jinja method (hooks.jinja), not an API endpoint.
def site_map_address() -> str:
	"""The business address a map include shows when its page passes none: a page the site
	generator writes includes the map without one, and the include showed every visitor
	"Map placeholder - configure address" (2026-09-13). The generator offers the map only to
	a site of the instance's own company (site_builder.available_includes), so this is that
	company's address, as get_site_contact_context reads it. "" when there is none."""
	try:
		return get_site_contact_context(getattr(frappe.local, "website_profile", None)).get("address") or ""
	except Exception:
		return ""


def get_site_contact_context(website_profile=None) -> dict:  # //// Neoffice multi-site
	"""bvisible: real, verified contact data of this site — ERPNext Company,
	its linked Address, and the header config logo. Injected into generation
	prompts so the model never fabricates an address/phone/email."""
	data = {}
	try:
		company_name = frappe.db.get_default("company")
		if not company_name:
			companies = frappe.get_all("Company", limit=1, pluck="name")
			company_name = companies[0] if companies else None
		if company_name:
			company = frappe.get_doc("Company", company_name)
			data["company_name"] = company.company_name or company_name
			if company.get("phone_no"):
				data["phone"] = company.phone_no
			if company.get("email"):
				data["email"] = company.email
			if company.get("website"):
				data["website"] = company.website
			# Note: on the Neoffice fleet /files/logo-default.png IS the client's
			# logo (the default file gets replaced per instance) — don't filter it.
			if company.get("company_logo"):
				data["logo"] = company.company_logo
			# //// Neoffice — the company's identification and VAT numbers, so a legal notice states them instead of asking the owner to fill
			# //// them in (2026-10-26): the Swiss UID (CHE-nnn.nnn.nnn) is the UID-BFS field, else the Tax ID when it is one; a company liable to
			# //// VAT states its VAT number, which is that same UID followed by "TVA" (legal.py writes the suffix of the language)
			uid = swiss_uid(company.get("ch_uid_bfs")) or swiss_uid(company.get("tax_id"))
			if uid:
				data["uid"] = uid
				if company.get("is_vat_company"):
					data["vat_registered"] = True
			address_name = frappe.db.get_value(
				"Dynamic Link",
				{"link_doctype": "Company", "link_name": company_name, "parenttype": "Address"},
				"parent",
			)
			if address_name:
				address = frappe.get_doc("Address", address_name)
				parts = [
					address.address_line1,
					address.address_line2,
					f"{address.get('pincode') or ''} {address.get('city') or ''}".strip(),
					address.get("country"),
				]
				data["address"] = ", ".join(p for p in parts if p)
				if not data.get("phone") and address.get("phone"):
					data["phone"] = address.phone
				if not data.get("email") and address.get("email_id"):
					data["email"] = address.email_id
	except Exception:
		pass

	try:
		# //// Neoffice multi-site: logo fallback comes from the target site's chrome
		config = _get_site_chrome_config(website_profile)
		if not data.get("logo") and config.get("logo_image"):
			data["logo"] = config.logo_image
		# //// Neoffice — the name and the address a site shows are the site's own when its
		# //// settings name them: one company in ERPNext may run a shop under another legal name,
		# //// without a pickup address to publish (a consumer site asked for its new legal name
		# //// and its town alone, 2026-09-14). The company record is never renamed for a site.
		identity = site_identity(config)
		data.update(identity)
		# //// Neoffice — the company's identification and VAT numbers belong to the company, not to another legal entity the site names (2026-10-26)
		if identity.get("company_name"):
			data.pop("uid", None)
			data.pop("vat_registered", None)
		# //// Neoffice — a key the site blanked is not "empty", it is absent: every reader tests
		# //// `data.get(key)`, and a phone left as "" would still read as a field that exists.
		for key in [k for k, v in data.items() if v == ""]:
			del data[key]
	except Exception:
		pass

	return data


# //// Neoffice — added helper (see the marker in get_site_contact_context)
def site_identity(config) -> dict:
	"""What a site publishes about itself, to show instead of the company's: the name, the
	address, the phone and the e-mail its chrome settings give.

	//// Neoffice — the phone and the e-mail joined the name and the address (2026-09-15). A
	consumer shop run under another legal name carried its own name and its own town and, under
	them, the parent company's switchboard and office address book. Those belong to another
	business: a site that names itself publishes its own line or none at all. So the key is
	blanked rather than left to the company's when this site is another legal entity
	(business_name filled) and gives no line of its own."""
	def field(name: str) -> str:
		return str((config.get(name) if config is not None and hasattr(config, "get") else "") or "").strip()

	identity = {}
	# //// Neoffice — business_phone and business_email added beside the name and the address
	# //// (2026-09-15): the site publishes its own line when it gives one.
	for name, key in (("business_name", "company_name"), ("business_address", "address"),
	                  ("business_phone", "phone"), ("business_email", "email"),
	                  ("business_website", "website")):
		value = field(name)
		if value:
			identity[key] = value
	# //// Neoffice — and a site that names itself and gives no line of its own publishes NONE:
	# //// the company's switchboard, mailbox and address belong to another business (see the
	# //// docstring). The contact page of a consumer shop printed the parent agency's telephone,
	# //// its office mailbox and its corporate address, under the shop's own name.
	if field("business_name"):
		for name, key in (("business_phone", "phone"), ("business_email", "email"),
		                  ("business_website", "website")):
			if not field(name):
				identity[key] = ""
	return identity


# //// Neoffice — added helper (2026-10-26): the Swiss business identification number, written the way it is printed
def swiss_uid(value) -> str:
	"""CHE-123.456.789 from CHE123456789, CHE-123.456.789 TVA, che 123 456 789…; "" when the value is not a Swiss UID (a foreign VAT number, a note)."""
	text = str(value or "")
	digits = re.sub(r"\D", "", text)
	if not re.match(r"^\s*CHE", text, re.I) or len(digits) != 9:
		return ""
	return f"CHE-{digits[:3]}.{digits[3:6]}.{digits[6:]}"


def _contact_context_prompt(data: dict) -> str:
	"""Prompt section carrying the verified business data."""
	labeled = [
		("company_name", "Company name"),
		("address", "Address"),
		("phone", "Phone"),
		("email", "Email"),
		("website", "Website"),
		# //// Neoffice — the identification number, and the VAT number of a company liable to VAT (2026-10-26): a legal page states them
		("uid", "Company identification number (UID)"),
	]
	lines = [f"- {label}: {data[key]}" for key, label in labeled if data.get(key)]
	# //// Neoffice — the VAT number, printed only when the company is liable to VAT (88149e92 "feat(legal): the map is OpenStreetMap, shown at once; the legal pages are finished, never left for the owner to complete"): a legal page states it
	if data.get("uid") and data.get("vat_registered"):
		lines.append(f"- VAT number: {data['uid']} TVA (the company is liable to VAT)")
	if not lines:
		return ""
	return (
		"\n\n## REAL BUSINESS DATA (use EXACTLY these values)\n"
		+ "\n".join(lines)
		# //// Neoffice — never a placeholder or a note for the owner to complete (88149e92 "feat(legal): the map is OpenStreetMap, shown at once; the legal pages are finished, never left for the owner to complete"): a missing detail must be left out, not flagged for later
		+ "\nNEVER invent contact details. If a detail is not listed above "
		"(opening hours, extra phone numbers...), leave it out: never a fabricated "
		"value, and never a placeholder or a note for the owner to complete."
	)


def _blocks_fingerprint(raw) -> str:
	"""bvisible: stable hash of a page's blocks JSON (order-insensitive)."""
	import hashlib

	if not raw:
		return ""
	try:
		data = json.loads(raw) if isinstance(raw, str) else raw
		normalized = json.dumps(data, sort_keys=True, ensure_ascii=False)
	except Exception:
		normalized = str(raw)
	return hashlib.md5(normalized.encode("utf-8")).hexdigest()


def _get_site_chrome_config(website_profile=None):
	"""#//// Neoffice multi-site: generation targeting a profile writes its chrome
	into the profile's Website Header Footer Variant (bootstrapped from the
	Single on first use); otherwise the global Single (default site / fleet)."""
	if website_profile and frappe.db.exists("DocType", "Website Header Footer Variant"):
		if not frappe.db.exists("Website Header Footer Variant", website_profile):
			single = frappe.get_single("Website Header Footer Config")
			variant = frappe.new_doc("Website Header Footer Variant")
			for f in variant.meta.fields:
				# //// Neoffice — Table and Table MultiSelect were skipped here with the layout
				# //// fieldtypes; that is what dropped the menu. They are copied below instead.
				if f.fieldtype in ("Section Break", "Column Break", "Tab Break", "HTML"):
					continue
				if f.fieldname == "website_profile":
					continue
				# //// Neoffice — another business's VAT number, hours and payment methods on a new site are worse than none
				if f.fieldname in OWN_TO_THE_SITE:
					continue
				# //// Neoffice — the child tables are copied too, row by row (2026-09-18). Skipping
				# //// them dropped the MENU and the footer links: the bootstrap kept every colour,
				# //// every font and every layout choice, then handed the site a header with
				# //// nothing in it. Worse, this bootstrap runs on a plain READ — a single page
				# //// rendered under a profile that had no variant yet was enough, and a live site
				# //// lost its navigation with nobody touching it (found on the dev instance, whose
				# //// variant was created by Guest on 2026-09-16 with zero rows).
				if f.fieldtype in ("Table", "Table MultiSelect"):
					for row in single.get(f.fieldname) or []:
						try:
							variant.append(f.fieldname, _child_row_values(row))
						except Exception:
							pass
					continue
				try:
					variant.set(f.fieldname, single.get(f.fieldname))
				except Exception:
					pass
			variant.website_profile = website_profile
			# //// Neoffice — a read must never 500 because it could not write: if the bootstrap
			# //// fails (no write access, a read-only replica, a transaction already doomed), the
			# //// caller gets the Single, which is exactly what this variant would have copied.
			try:
				# //// Neoffice — the new site gets its own copy of the menus, never the main site's records
				own_menus(variant, single)
				variant.insert(ignore_permissions=True)
				frappe.db.commit()
			except Exception as e:
				frappe.log_error("Site chrome variant could not be created", f"{website_profile}: {e}")
				return single
		return frappe.get_doc("Website Header Footer Variant", website_profile)
	return frappe.get_single("Website Header Footer Config")


# //// Neoffice — added function (no upstream equivalent): one child row, without the identity of
# //// the row it was copied from. name/parent/idx belong to the source document; carrying them
# //// over makes the copy fight the original for its primary key.
def _child_row_values(row) -> dict:
	skip = {"name", "owner", "creation", "modified", "modified_by", "parent", "parenttype", "parentfield", "idx", "docstatus", "doctype"}
	try:
		values = row.as_dict()
	except Exception:
		return {}
	return {k: v for k, v in values.items() if k not in skip and v is not None}


def classify_existing_pages(website_profile=None) -> dict:
	"""bvisible: classify the site's pages for the regenerate decision.

	- untouched: AI-generated pages never edited since (current blocks hash
	  still matches the hash stamped at generation) — safe to replace silently
	- protected: pages a user designed or edited (hand-made pages, imported
	  templates kept as drafts, or AI pages whose blocks changed since
	  generation) — replacing them requires explicit confirmation
	Template pages and hub staging are excluded entirely.
	"""
	filters = {"is_template": 0}
	# //// Neoffice multi-site: a profile-targeted generation only classifies its
	# //// own pages; an untargeted one never touches profile-tagged pages.
	if frappe.db.has_column("Builder Page", "neo_website_profile"):
		filters["neo_website_profile"] = website_profile if website_profile else ("is", "not set")
	pages = frappe.get_all(
		"Builder Page",
		filters=filters,
		fields=[
			# //// Neoffice — "route" added (2026-09-15): a build that writes only part of a site
			# //// replaces only the routes it writes (site_builder.pages_to_replace), and it needs
			# //// the route to tell them apart.
			"name", "page_title", "route", "project_folder",
			"ai_generated_at", "ai_blocks_hash", "blocks", "draft_blocks",
		],
	)
	untouched, protected = [], []
	for p in pages:
		if (p.project_folder or "").startswith("Hub Inbox"):
			continue
		# //// Neoffice — the route travels with the page (see the fields marker above)
		info = {"name": p.name, "title": p.page_title, "route": p.route}
		current = _blocks_fingerprint(p.draft_blocks or p.blocks)
		if p.ai_generated_at and p.ai_blocks_hash and current == p.ai_blocks_hash:
			untouched.append(info)
		else:
			protected.append(info)
	return {"untouched": untouched, "protected": protected}


# Brief fields applied 1:1 to Website Header Footer Config (site chrome).
# Colors are applied only when non-empty; enum fields always carry a value.
BRIEF_CHROME_FIELDS = (
	# the design system first: these become the site's CSS variables, and the
	# pages reference them instead of carrying their own copies
	"radius_style", "shadow_style", "button_hover", "motion_style",
	"header_bg_color", "header_text_color", "header_height", "header_border",
	"header_style",
	"cta_style", "cta_shape", "cta_size",
	"footer_template", "footer_bg_color", "footer_text_color",
	# //// Neoffice — which side of the title the trail sits on (page_header.BELOW_TITLE)
	"breadcrumb_position",
)


def apply_brief_site_chrome(design_brief, website_profile=None) -> list[str]:
	"""bvisible: apply the design brief's header/footer design (site chrome)
	to the Website Header Footer Config. Returns the list of applied fields."""
	# //// Neoffice multi-site: targeted generations write the profile's Variant
	config = _get_site_chrome_config(website_profile)
	applied, refused = [], []
	for field in BRIEF_CHROME_FIELDS:
		value = getattr(design_brief, field, None)
		if value in (None, ""):
			continue
		# //// Neoffice — a value the target doctype does not offer is left out, not saved: a
		# //// Select of a profile's Variant lacking an option of the site's Single ("Centered"
		# //// footer) failed the save, and the whole chrome from the brief was lost (2026-09-11)
		df = config.meta.get_field(field)
		if df and df.fieldtype == "Select" and df.options and str(value) not in df.options.split("\n"):
			refused.append(f"{field}={value}")
			continue
		if config.get(field) != value:
			config.set(field, value)
		applied.append(field)
	# //// Neoffice — the values left out are logged, not dropped in silence (see the marker above)
	if refused:
		frappe.logger("builder").warning(f"brief chrome values refused by {config.doctype}: {refused}")
	# //// Neoffice — a chrome with no title band gets the brief's (2026-10-26). The plan writes every interior page under the band the
	# //// site draws, and the layout check refuses a page that opens with a title of its own: on an instance whose chrome says "None"
	# //// (the older ones do) every page but the home was refused after its four revisions and un-published, the contact page included.
	band = title_band_for(config.get("page_header_template"), getattr(design_brief, "page_header_template", None))
	if band and config.meta.has_field("page_header_template"):
		config.set("page_header_template", band)
		applied.append("page_header_template")
	if applied:
		config.save(ignore_permissions=True)
		frappe.db.commit()
	return applied


# //// Neoffice — added helper (see the marker in apply_brief_site_chrome)
def title_band_for(current, wanted) -> str | None:
	"""The title band to put on a chrome that has none, or None when it has one (the owner's choice stays, a custom band included).
	Never "None" itself: every interior page of a generated site is written under a band."""
	if str(current or "None") != "None":
		return None
	return wanted if wanted not in (None, "", "None") else "Standard"


# Website Header Footer Config fields a hub template manifest may configure.
TEMPLATE_HF_ALLOWED_FIELDS = {
	"radius_style", "shadow_style", "button_hover", "motion_style",
	"header_layout", "header_style", "sticky_header", "header_height", "header_border",
	"header_bg_color", "header_text_color",
	"show_cta", "cta_text", "cta_url", "cta_style", "cta_shape", "cta_size",
	"footer_template", "footer_bg_color", "footer_text_color",
	"primary_color", "secondary_color", "background_color", "text_color",
	"heading_font", "body_font",
}


def _apply_template_header_footer(hf: dict | None) -> None:
	"""bvisible: apply a template group's header/footer design to the site's
	Website Header Footer Config (whitelisted fields only)."""
	if not hf or not isinstance(hf, dict):
		return
	try:
		config = frappe.get_single("Website Header Footer Config")
	except Exception:
		return
	changed = False
	for field, value in hf.items():
		if field in TEMPLATE_HF_ALLOWED_FIELDS and value not in (None, ""):
			config.set(field, value)
			changed = True
	if changed:
		config.save(ignore_permissions=True)
		frappe.clear_cache()


@frappe.whitelist()
@has_page_write("You do not have permission to delete a folder.")
def delete_folder(folder_name: str) -> None:
	# remove folder from all pages in a single update
	frappe.db.set_value(
		"Builder Page", {"project_folder": folder_name}, "project_folder", "", update_modified=False
	)

	frappe.db.delete("Builder Project Folder", {"folder_name": folder_name})


@frappe.whitelist()
@has_page_write("You do not have permission to sync a component.")
def sync_component(component_id: str):
	component = frappe.get_doc("Builder Component", component_id)
	component.sync_component()


@frappe.whitelist()
@has_page_read("You do not have permission to view analytics.")
def get_page_analytics(
	route: str,
	interval: str = "daily",
	from_date: str | None = None,
	to_date: str | None = None,
	route_filter_type: str = "wildcard",
):
	return builder_analytics.get_page_analytics(
		route=route,
		interval=interval,
		from_date=from_date,
		to_date=to_date,
		route_filter_type=route_filter_type,
	)


@frappe.whitelist()
@has_page_read("You do not have permission to view analytics.")
def get_overall_analytics(
	interval: str = "daily",
	route: str | None = None,
	from_date: str | None = None,
	to_date: str | None = None,
	route_filter_type: str = "wildcard",
):
	return builder_analytics.get_overall_analytics(
		interval=interval,
		route=route,
		from_date=from_date,
		to_date=to_date,
		route_filter_type=route_filter_type,
	)


@frappe.whitelist()
@has_page_read("You do not have permission to view analytics.")
def get_page_ctr(
	route: str | None = None,
	from_date: str | None = None,
	to_date: str | None = None,
	route_filter_type: str = "wildcard",
):
	return builder_analytics.get_page_ctr(
		route=route,
		from_date=from_date,
		to_date=to_date,
		route_filter_type=route_filter_type,
	)


@frappe.whitelist(allow_guest=True, methods=["POST"])
# //// Neoffice — rate-limited. Guest POST with no ceiling: one visitor could fill
# //// `tabBuilder Page Click` (and the deferred-insert queue behind it) as fast as the
# //// network allowed. 120/min/IP is far above real autocapture — a busy page fires a
# //// handful of clicks a minute — and far below a flood.
@rate_limit(limit=120, seconds=60)
def make_click_log(
	element: str | None = None,
	text: str | None = None,
	visitor_id: str | None = None,
):
	"""Autocapture a click on a published Builder page. Mirrors Frappe's make_view_log so
	clicks share the exact same `path` (derived from the Referer) as Web Page View rows."""
	from frappe.website.doctype.web_page_view.web_page_view import is_tracking_enabled

	if not is_tracking_enabled():
		return

	path = frappe.request.headers.get("Referer")
	if not frappe.utils.is_site_link(path):
		return

	path = urlparse(path).path
	if path != "/" and path.startswith("/"):
		path = path[1:]
	if path.startswith(("api/", "app/", "assets/", "private/files/")):
		return

	# //// Neoffice — capped BEFORE the uniqueness probe, not just before the insert: the
	# //// probe below queries on `element`, so an uncapped value would look up a row that
	# //// can never exist and mark every click unique. All three are Data(140).
	element = element[:140] if element else element
	text = text[:140] if text else text
	visitor_id = visitor_id[:140] if visitor_id else visitor_id

	is_unique = bool(visitor_id) and not frappe.db.exists(
		"Builder Page Click", {"visitor_id": visitor_id, "path": path, "element": element or ""}
	)

	click = frappe.new_doc("Builder Page Click")
	click.path = path
	click.element = element
	# //// Neoffice — capped above, before the uniqueness probe (see the marker there).
	click.text = text
	click.is_unique = is_unique
	click.visitor_id = visitor_id

	try:
		click.deferred_insert()
	except Exception:
		frappe.log_error("Failed to log builder page click")


def get_keys_for_autocomplete(
	key: str,
	value: Any,
	depth: int = 0,
	max_depth: int | None = None,
):
	if max_depth and depth > max_depth:
		return None  # Or some other sentinel value to indicate termination

	if key.startswith("_"):
		return None

	if isinstance(value, NamespaceDict | dict) and value:
		result = {}
		for k, v in value.items():
			nested_result = get_keys_for_autocomplete(
				k,
				v,
				depth + 1,
				max_depth=max_depth,
			)
			if nested_result is not None:  # Only add if not terminated
				result[k] = nested_result
		return result if result else None  # Return None if the dictionary is empty

	else:
		if isinstance(value, type) and issubclass(value, Exception):
			var_type = "type"  # Exceptions are types
		elif isinstance(value, ModuleType):
			var_type = "namespace"
		elif isinstance(value, FunctionType | MethodType):
			var_type = "function"
		elif isinstance(value, type):
			var_type = "type"
		elif isinstance(value, dict):
			var_type = "property"  # Assuming dict should be mapped to other
		else:
			var_type = "property"  # Default to text if no other type matches
		return {"true_type": type(value).__name__, "type": var_type}


@frappe.whitelist()
@redis_cache()
def get_codemirror_completions():
	return get_keys_for_autocomplete(
		key="",
		value=get_safe_globals(),
	)


@frappe.whitelist()
@has_page_write("You do not have permission to reorder client scripts")
def reorder_client_scripts(script_order: list[str]):
	if not script_order:
		return
	for idx, script_name in enumerate(script_order, start=1):
		frappe.db.set_value("Builder Page Client Script", script_name, "idx", idx)
	# the rows change without a page save, so the cached page would keep the old order
	page = frappe.db.get_value("Builder Page Client Script", script_order[0], "parent")
	frappe.get_doc("Builder Page", page).clear_cache()


@frappe.whitelist()
@has_page_write("You do not have permission to evaluate component scripts")
def get_component_data(
	component_name: str, props: dict | str | None = None, script: str | None = None
) -> dict:
	from builder.builder.doctype.builder_component.builder_component import (
		get_component_data as _get_component_data,
	)

	return _get_component_data(component_name, props, script)


@frappe.whitelist()
@has_page_read("You do not have permission to submit the survey.")
def identify_persona(role: str | None = None, use_case: str | None = None, source: str | None = None) -> None:
	"""Attach the onboarding answers to the site's Pulse profile so every Builder
	metric can be split by persona without joining events."""
	if not any((role, use_case, source)):
		return
	try:
		from frappe.utils.telemetry.pulse.client import identify
	except ImportError:  # pulse identify shipped with frappe v16
		return
	identify({"builder_role": role, "builder_use_case": use_case, "builder_source": source})


# //// Neoffice — added block (no upstream equivalent), ~1350 lines to the end of the file:
# //// the site chrome API (Website Header Footer Config), the newsletter subscription, the
# //// shortcode and inspiration endpoints, and the whole AI chat / image-generation surface
# //// (5233329b and the AI-chat commits). frappe/builder has none of it — at the merge, keep
# //// everything from here down and re-apply only upstream's changes ABOVE this line.
# =============================================================================
# WEBSITE HEADER FOOTER CONFIG API
# =============================================================================

@frappe.whitelist(allow_guest=True)
def render_site_header():
	"""
	Render the site header from Website Header Footer Config.

	Returns:
		str: HTML for the header
	"""
	from builder.hf_utils.header_footer import render_header
	return render_header()


@frappe.whitelist(allow_guest=True)
def render_site_footer():
	"""
	Render the site footer from Website Header Footer Config.

	Returns:
		str: HTML for the footer
	"""
	from builder.hf_utils.header_footer import render_footer
	return render_footer()


@frappe.whitelist()
# //// Neoffice — builder role required: this was a bare @frappe.whitelist(), so ANY
# //// authenticated user (a portal customer included) could call it. See require_builder_role.
@builder_role_required()
def get_header_layout_info():
	"""
	Get information about header layouts.

	Returns:
		dict: Available layouts with descriptions
	"""
	return {
		"Logo | Menu Center | Icons": {
			"layout": "A",
			"menu": "center",
			"description": "Logo on left, menu centered, icons and CTA on right"
		},
		"Logo | Menu Right | Icons": {
			"layout": "A",
			"menu": "right",
			"description": "Logo on left, menu aligned right, icons and CTA on right"
		},
		"Menu Left | Logo Center | Icons": {
			"layout": "B",
			"menu": "left",
			"description": "Menu on left, logo centered, icons and CTA on right"
		}
	}


@frappe.whitelist()
# //// Neoffice — builder role required: this was a bare @frappe.whitelist(), so ANY
# //// authenticated user (a portal customer included) could call it. See require_builder_role.
@builder_role_required()
def get_search_type_info():
	"""
	Get information about search types.

	Returns:
		dict: Available search types with descriptions
	"""
	return {
		"None": {
			"description": "No search functionality"
		},
		"Icon (overlay)": {
			"description": "Search icon that opens a slide-down overlay"
		},
		"Search Bar (inline)": {
			"description": "Search bar displayed inline next to icons"
		},
		"Search Bar (full width bottom)": {
			"description": "Full width search bar displayed below the header"
		}
	}


@frappe.whitelist()
# //// Neoffice — builder role required: this was a bare @frappe.whitelist(), so ANY
# //// authenticated user (a portal customer included) could call it. See require_builder_role.
@builder_role_required()
def add_page_to_menu(page_name: str, label: str = None, url: str = None):
	"""
	Add a Builder Page to the Website Header Footer Config menu.

	Args:
		page_name: Name of the Builder Page
		label: Menu label (defaults to page title)
		url: Menu URL (defaults to page route)

	Returns:
		dict: The added menu item
	"""
	page = frappe.get_doc("Builder Page", page_name)

	if not label:
		label = page.page_title or page.page_name

	if not url:
		url = f"/{page.route}" if page.route else "/"

	config = frappe.get_single("Website Header Footer Config")
	config.append("menu_items", {
		"label": label,
		"url": url,
		"is_external": False,
		"open_in_new_tab": False,
	})
	config.save()

	return {
		"label": label,
		"url": url,
	}


@frappe.whitelist()
# //// Neoffice — builder role required: this was a bare @frappe.whitelist(), so ANY
# //// authenticated user (a portal customer included) could call it. See require_builder_role.
@builder_role_required()
def auto_populate_menu_from_pages():
	"""
	Auto-populate the menu with all published Builder Pages.

	Returns:
		list: Added menu items
	"""
	pages = frappe.get_all(
		"Builder Page",
		filters={"published": 1},
		fields=["name", "page_title", "route"],
		order_by="modified desc"
	)

	config = frappe.get_single("Website Header Footer Config")

	# Clear existing menu items
	config.menu_items = []

	added = []
	for page in pages:
		label = page.page_title or page.name
		url = f"/{page.route}" if page.route else "/"

		# Don't add duplicates
		if any(item.url == url for item in config.menu_items):
			continue

		config.append("menu_items", {
			"label": label,
			"url": url,
			"is_external": False,
			"open_in_new_tab": False,
		})
		added.append({"label": label, "url": url})

	config.save()
	return added


@frappe.whitelist()
# //// Neoffice — builder role required: this was a bare @frappe.whitelist(), so ANY
# //// authenticated user (a portal customer included) could call it. See require_builder_role.
@builder_role_required()
def apply_site_type_defaults(site_type: str):
	"""
	Apply default header/footer settings based on site type.

	Args:
		site_type: Type of site (vitrine, vitrine_user, blog, ecommerce, ecommerce_search)

	Returns:
		dict: Applied settings
	"""
	SITE_TYPE_DEFAULTS = {
		"vitrine": {
			"header_layout": "Logo | Menu Center | Icons",
			"search_type": "None",
			"show_cta": True,
			"show_user": False,
			"show_wishlist": False,
			"show_cart": False,
		},
		"vitrine_user": {
			"header_layout": "Logo | Menu Center | Icons",
			"search_type": "None",
			"show_cta": True,
			"show_user": True,
			"show_wishlist": False,
			"show_cart": False,
		},
		"blog": {
			"header_layout": "Logo | Menu Center | Icons",
			"search_type": "Icon (overlay)",
			"show_cta": True,
			"show_user": True,
			"show_wishlist": False,
			"show_cart": False,
		},
		"ecommerce": {
			"header_layout": "Logo | Menu Center | Icons",
			"search_type": "Icon (overlay)",
			"show_cta": False,
			"show_user": True,
			"show_wishlist": True,
			"show_cart": True,
		},
		"ecommerce_search_inline": {
			"header_layout": "Logo | Menu Center | Icons",
			"search_type": "Search Bar (inline)",
			"show_cta": False,
			"show_user": True,
			"show_wishlist": True,
			"show_cart": True,
		},
		"ecommerce_search_full": {
			"header_layout": "Logo | Menu Center | Icons",
			"search_type": "Search Bar (full width bottom)",
			"show_cta": False,
			"show_user": True,
			"show_wishlist": True,
			"show_cart": True,
		},
	}

	defaults = SITE_TYPE_DEFAULTS.get(site_type, SITE_TYPE_DEFAULTS["vitrine"])

	config = frappe.get_single("Website Header Footer Config")

	for key, value in defaults.items():
		if hasattr(config, key):
			setattr(config, key, value)

	config.save()

	return defaults


# =============================================================================
# NEWSLETTER SUBSCRIPTION API
# =============================================================================

@frappe.whitelist(allow_guest=True)
# //// Neoffice — rate-limited. Guest endpoint that inserts a row with
# //// ignore_permissions and sends a welcome mail: unthrottled it was a free mailer and a
# //// free way to grow tabEmail Group Member. 5/min/IP is a form nobody fills faster.
@rate_limit(limit=5, seconds=60)
def subscribe_to_newsletter(email: str, email_group: str = None):
	"""
	Subscribe an email address to an Email Group (newsletter).

	Args:
		email: Email address to subscribe
		email_group: IGNORED (//// Neoffice — the group comes from the site config, never
			from the request; the footer form posts back the value we rendered into
			data-email-group, so the parameter stays for compatibility and is discarded).

	Returns:
		dict with success status and message
	"""
	from frappe.utils import validate_email_address

	# Validate email
	if not email:
		frappe.throw(_("Email is required"))

	email = email.strip().lower()
	if not validate_email_address(email, throw=False):
		frappe.throw(_("Invalid email address"))

	# //// Neoffice — the group comes from the SITE, never from the request. A guest used
	# //// to name any Email Group in the payload and be inserted into it — subscribing
	# //// strangers to lists nobody published, and firing that list's welcome template at
	# //// them. The footer form posts `email_group` back (it reads it from
	# //// data-email-group, which we rendered), so the parameter stays for compatibility
	# //// and is discarded. get_header_footer_config() rather than get_single(): with a
	# //// Website Profile the chrome — and its newsletter group — is per-site.
	from builder.hf_utils.header_footer import get_header_footer_config

	config = get_header_footer_config()
	email_group = (config.get("newsletter_email_group") if config else None) or None

	if not email_group:
		frappe.throw(_("No Email Group configured for newsletter"))

	# Check if Email Group exists
	if not frappe.db.exists("Email Group", email_group):
		frappe.throw(_("Email Group not found"))

	# Check if already subscribed
	if frappe.db.exists("Email Group Member", {"email_group": email_group, "email": email}):
		return {
			"success": True,
			"message": _("You are already subscribed to our newsletter"),
			"already_subscribed": True
		}

	# Add to Email Group
	try:
		doc = frappe.get_doc({
			"doctype": "Email Group Member",
			"email_group": email_group,
			"email": email
		})
		doc.insert(ignore_permissions=True)

		# Update subscriber count
		frappe.get_doc("Email Group", email_group).update_total_subscribers()

		# Send welcome email if configured
		welcome_template = frappe.db.get_value("Email Group", email_group, "welcome_email_template")
		if welcome_template:
			try:
				template = frappe.get_doc("Email Template", welcome_template)
				message = frappe.render_template(template.response_, {"email": email, "email_group": email_group})
				frappe.sendmail(email, subject=template.subject, message=message)
			except Exception:
				# //// Neoffice — logged, no longer swallowed (2026-09-29). The subscription stands and the
				# //// visitor still reads "check your inbox"; a welcome email that never left (in a shop,
				# //// the welcome code) was invisible to everyone. The Error Log names the address, so the
				# //// shop can send it by hand.
				frappe.log_error(
					"Newsletter welcome email not sent",
					f"Email Group: {email_group}\nTemplate: {welcome_template}\nSubscriber: {email}\n\n{frappe.get_traceback()}",
				)

		return {
			"success": True,
			"message": _("Thank you for subscribing to our newsletter!"),
			"already_subscribed": False
		}

	except frappe.DuplicateEntryError:
		return {
			"success": True,
			"message": _("You are already subscribed to our newsletter"),
			"already_subscribed": True
		}
	except Exception as e:
		frappe.log_error("Newsletter subscription failed", str(e))
		frappe.throw(_("Failed to subscribe. Please try again later."))


# =============================================================================
# BUILDER SHORTCODES API
# =============================================================================

@frappe.whitelist()
# //// Neoffice — builder role required: this was a bare @frappe.whitelist(), so ANY
# //// authenticated user (a portal customer included) could call it. See require_builder_role.
@builder_role_required()
def get_available_shortcodes():
	"""
	Get all enabled shortcodes for use in Builder pages.

	//// Neoffice — read from the component catalogue (site_ai/components.py), not from the Builder Shortcode rows
	//// (2026-10-20): the catalogue is the one definition, the registry is its mirror on each site and holds the site's
	//// `enabled` switch, which this honours. The shape of what is returned is the one it always had.

	Returns:
		list: List of shortcode objects with usage info
	"""
	# //// Neoffice — the catalogue, not the registry's rows: one definition (see the docstring)
	from builder.site_ai import components

	shortcodes = []
	for component in components.enabled_catalogue():
		row = components.registry_row(component)
		row["parameters"] = json.loads(row["parameters"])
		shortcodes.append(
			{key: row[key] for key in ("shortcode_name", "category", "source_app", "template_path", "description", "usage_syntax", "parameters", "example_code")}
		)
	return sorted(shortcodes, key=lambda row: (row["category"], row["shortcode_name"]))


@frappe.whitelist()
# //// Neoffice — builder role required: this was a bare @frappe.whitelist(), so ANY
# //// authenticated user (a portal customer included) could call it. See require_builder_role.
@builder_role_required()
def generate_image(
	prompt: str,
	size: str = None,
	negative_prompt: str = None,
	async_generation: bool = False,
	callback_doctype: str = None,
	callback_name: str = None,
	callback_field: str = None,
):
	# //// Neoffice — wording only: Ollama is retired (11.11.2026); the images endpoint is any OpenAI-compatible host.
	"""
	Generate an image using AI (Flux, through an OpenAI-compatible images endpoint).

	Args:
		prompt: Text description of the image to generate
		size: Image size (e.g., "1024x1024", "512x512", "1024x576")
		negative_prompt: What to avoid in the image
		async_generation: If True, runs in background and returns job ID
		callback_doctype: DocType to update when done (for async)
		callback_name: Document name to update (for async)
		callback_field: Field to store the image URL (for async)

	Returns:
		dict: Generated image info or job ID for async
	"""
	from builder.site_ai.generators.image_generator import ImageGenerator

	generator = ImageGenerator()

	if async_generation:
		# Queue as background job
		job_id = generator.generate_async(
			prompt=prompt,
			size=size,
			negative_prompt=negative_prompt,
			callback_doctype=callback_doctype,
			callback_name=callback_name,
			callback_field=callback_field,
		)
		return {
			"job_id": job_id,
			"status": "queued",
			"message": "Image generation started in background"
		}
	else:
		# Generate synchronously
		result = generator.generate(
			prompt=prompt,
			size=size,
			negative_prompt=negative_prompt,
		)
		return {
			"file_url": result.file_url,
			"file_doc_name": result.file_doc_name,
			"prompt": result.prompt,
			"width": result.width,
			"height": result.height,
		}


# =============================================================================
# INSPIRATION API
# =============================================================================

@frappe.whitelist()
# //// Neoffice — builder role required: this was a bare @frappe.whitelist(), so ANY
# //// authenticated user (a portal customer included) could call it. See require_builder_role.
@builder_role_required()
def capture_inspiration(
	url: str = None,
	image: str = None,
	sentiment: str = "like",
	description: str = None,
):
	"""
	Capture a website or image for design inspiration.

	Args:
		url: Website URL to capture (optional)
		image: Uploaded image file URL (optional)
		sentiment: User sentiment (like, dislike, neutral)
		description: User notes about what they like/dislike

	Returns:
		dict with doc name and status
	"""
	from builder.builder.doctype.builder_site_inspiration.builder_site_inspiration import (
		capture_inspiration as _capture_inspiration
	)
	return _capture_inspiration(url=url, image=image, sentiment=sentiment, description=description)


@frappe.whitelist()
# //// Neoffice — builder role required: this was a bare @frappe.whitelist(), so ANY
# //// authenticated user (a portal customer included) could call it. See require_builder_role.
@builder_role_required()
def get_inspirations(limit: int = 20, sentiment: str = None):
	"""
	Get list of captured inspirations.

	Args:
		limit: Max number to return
		sentiment: Optional filter by sentiment (like, dislike, neutral)

	Returns:
		List of inspiration summaries with dominant colors
	"""
	from builder.builder.doctype.builder_site_inspiration.builder_site_inspiration import (
		get_inspirations as _get_inspirations
	)
	return _get_inspirations(limit=int(limit), sentiment=sentiment)


@frappe.whitelist()
# //// Neoffice — builder role required: this was a bare @frappe.whitelist(), so ANY
# //// authenticated user (a portal customer included) could call it. See require_builder_role.
@builder_role_required()
def analyze_inspirations_for_generation(inspiration_names: str = None):
	"""
	Analyze inspirations and return aggregated data for AI generation.

	Args:
		inspiration_names: JSON array of inspiration names (or None for all)

	Returns:
		Aggregated inspiration data for the design brief
	"""
	from builder.builder.doctype.builder_site_inspiration.builder_site_inspiration import (
		analyze_inspirations_for_generation as _analyze
	)
	return _analyze(inspiration_names=inspiration_names)


@frappe.whitelist()
# //// Neoffice — builder role required: this was a bare @frappe.whitelist(), so ANY
# //// authenticated user (a portal customer included) could call it. See require_builder_role.
@builder_role_required()
def get_shortcodes_for_ai():
	"""
	Get shortcodes formatted for AI prompt context.

	//// Neoffice — written from the component catalogue, as get_available_shortcodes is (2026-10-20).

	Returns:
		str: Markdown formatted shortcode documentation
	"""
	# //// Neoffice — the catalogue, not the registry's rows: one definition (see the docstring)
	from builder.site_ai import components

	return components.shortcodes_markdown()


# =========================================================================
# CHAT API ENDPOINTS
# =========================================================================


# //// Neoffice — `avoid`: names kept out of the image prompts (see _build_image_prompt)
def _scan_placeholder_images(page_names: list, subject: str = "", avoid: tuple = ()) -> list:
	"""Scan Builder Pages for img blocks with placehold.co URLs."""
	import re
	results = []

	for page_name in page_names:
		try:
			page = frappe.get_doc("Builder Page", page_name)
			blocks = json.loads(page.blocks) if page.blocks else []
			# //// Neoffice — see the marker above the def: `avoid` passed down
			_walk_blocks_for_placeholders(blocks, page_name, results, subject=subject, avoid=avoid)
		except Exception as e:
			frappe.log_error("Scan placeholder images error", f"Page {page_name}: {str(e)}")

	return results


# //// Neoffice 2026-09-09 — the negation list was REMOVED from this suffix. It lands in the
# //// POSITIVE prompt of a cfg=1.0 model that has no negative-prompt path, so asking for
# //// "no text, no words, no logos, no letters" made the model draw exactly that: every hero
# //// image carried a garbled fake sign. Measured A/B the same day, same model, same seed,
# //// same steps: with the negations the image is unusable, without them plus real
# //// photographic direction it is usable. Positive direction only from here on.
QUALITY_SUFFIX = "natural lighting, shallow depth of field, photorealistic, high resolution, candid documentary style"


# //// Neoffice — `avoid` added: names kept out of the prompt (see the marker in the body)
def _build_image_prompt(context: str, is_background: bool = False, subject: str = "", avoid: tuple = ()) -> str:
	"""Build an image generation prompt from context text.

	Avoids words like 'website', 'section', 'page' that cause Flux
	to generate website mockups instead of photographs.

	`subject` is what the site is about. It is the fallback when a slot
	carries no description of its own — a hero background usually does not.
	Without it the fallback used to ask for "beautiful landscape photography",
	which is why a yoga studio got a mountain lake above the fold.
	"""
	# //// Neoffice — `avoid` (the site's own name) is kept out of the picture: asked for "the
	# //// practice <name>", the image model lettered the name on a wall and on a polo shirt, a sign
	# //// the business does not have (2026-09-13)
	import re as _re

	for name in avoid or ():
		if name and str(name).strip():
			context = _re.sub(_re.escape(str(name).strip()), " ", context or "", flags=_re.IGNORECASE)
			subject = _re.sub(_re.escape(str(name).strip()), " ", subject or "", flags=_re.IGNORECASE)
	# Words that are too generic/abstract for image generation
	generic_words = {"Hero Image", "Feature", "Image", "Photo", "Hero", "Section", "Banner"}

	if not context or context.strip() in generic_words:
		if subject:
			lead = "atmospheric photography of" if is_background else "professional photography of"
			# //// Neoffice — see the block marker above: no negation list, QUALITY_SUFFIX already has the lighting
			return f"{lead} {subject}, {QUALITY_SUFFIX}"
		if is_background:
			return f"atmospheric interior photography, soft natural lighting, {QUALITY_SUFFIX}"
		return f"professional product photography, clean background, {QUALITY_SUFFIX}"

	# Clean up context: remove page-type words that confuse image models
	import re as _re
	cleaned = context.strip()
	# Remove page-type words (Accueil, Contact, About, etc.)
	page_words = _re.compile(
		r'\b(accueil|home|contact|about|à propos|services?|blog|shop|boutique|page|section|hero|banner)\b',
		_re.IGNORECASE
	)
	cleaned = page_words.sub("", cleaned).strip()
	# Remove leftover multiple spaces
	cleaned = _re.sub(r'\s+', ' ', cleaned).strip()

	if not cleaned or len(cleaned) < 3:
		return _build_image_prompt("", is_background=is_background, subject=subject)

	# //// Neoffice — see the block marker above: no negation list, QUALITY_SUFFIX already has the lighting
	if is_background:
		return f"atmospheric photograph of {cleaned}, {QUALITY_SUFFIX}"
	return f"editorial photograph of {cleaned}, {QUALITY_SUFFIX}"


# //// Neoffice — `avoid`: names kept out of the image prompts (see _build_image_prompt)
def _walk_blocks_for_placeholders(blocks, page_name, results, subject: str = "", avoid: tuple = ()):
	"""Recursively walk blocks to find placehold.co URLs in img src or background images."""
	import re

	if not isinstance(blocks, list):
		return

	for block in blocks:
		if not isinstance(block, dict):
			continue

		block_id = block.get("blockId", "")

		# Check <img> elements
		if block.get("element") == "img":
			attrs = block.get("attributes", {})
			src = attrs.get("src", "")
			if "placehold.co" in src and block_id:
				size_match = re.search(r"placehold\.co/(\d+)x(\d+)", src)
				if size_match:
					w, h = int(size_match.group(1)), int(size_match.group(2))
					if w < 200 or h < 200:
						pass  # Skip small images (avatars, icons)
					else:
						size = f"{w}x{h}"
						alt = _build_image_prompt(attrs.get("alt", ""), is_background=False, subject=subject, avoid=avoid)  # //// Neoffice — `avoid` passed
						results.append({
							"page_name": page_name,
							"block_id": block_id,
							"src": src,
							"alt": alt,
							"size": size,
							"type": "img",
						})
				else:
					alt = _build_image_prompt(attrs.get("alt", ""), is_background=False, subject=subject, avoid=avoid)  # //// Neoffice — `avoid` passed
					results.append({
						"page_name": page_name,
						"block_id": block_id,
						"src": src,
						"alt": alt,
						"size": "1024x1024",
						"type": "img",
					})

		# Check CSS background images (backgroundImage or background with url())
		if block_id:
			styles = block.get("baseStyles", {})
			bg = styles.get("backgroundImage", "") or ""
			if not bg:
				bg_prop = styles.get("background", "") or ""
				if "url(" in bg_prop:
					bg = bg_prop

			if "placehold.co" in bg:
				size_match = re.search(r"placehold\.co/(\d+)x(\d+)", bg)
				size = f"{size_match.group(1)}x{size_match.group(2)}" if size_match else "1920x1080"
				# Extract text param as thematic context (NOT literal text to render in image)
				text_match = re.search(r"text=([^&'\"]+)", bg)
				context = text_match.group(1).replace("+", " ") if text_match else ""
				alt = _build_image_prompt(context, is_background=True, subject=subject, avoid=avoid)  # //// Neoffice — `avoid` passed
				results.append({
					"page_name": page_name,
					"block_id": block_id,
					"src": bg,
					"alt": alt,
					"size": size,
					"type": "background",
				})

		# Recurse into children
		if block.get("children"):
			_walk_blocks_for_placeholders(block["children"], page_name, results, subject=subject, avoid=avoid)  # //// Neoffice — `avoid` passed


def _generate_images_worker(img_job_id: str, placeholder_images: list):
	# //// Neoffice — wording only: the fallback generator is no longer an Ollama one (retired, 11.11.2026).
	"""Background worker that fills placeholder images. Prefers the self-hosted
	ComfyUI server (FLUX.2, our GPU) when configured; falls back to the OpenAI-compatible
	ImageGenerator otherwise."""
	import re as _re
	from builder.site_ai.generators.image_generator import ImageGenerator
	from builder.site_ai.generators import comfyui_client

	total = len(placeholder_images)
	completed = 0
	failed = 0

	use_comfy = comfyui_client.is_configured()
	generator = None if use_comfy else ImageGenerator()

	for idx, img_info in enumerate(placeholder_images):
		prompt = img_info["alt"]
		size = img_info["size"]
		page_name = img_info["page_name"]
		block_id = img_info["block_id"]

		short_prompt = prompt[:50] + "..." if len(prompt) > 50 else prompt
		_update_generation_status(img_job_id, {
			"status": "running",
			"progress": int((idx / total) * 100),
			"total_images": total,
			"images_completed": completed,
			"images_failed": failed,
			"current_image": f"{short_prompt} ({idx + 1}/{total})",
			"error": None,
		})

		try:
			img_type = img_info.get("type", "img")
			if use_comfy:
				m = _re.match(r"(\d+)x(\d+)", size or "")
				w, h = (int(m.group(1)), int(m.group(2))) if m else (1024, 1024)
				new_url = comfyui_client.generate_image(prompt, width=w, height=h)
			else:
				new_url = generator.generate(prompt=prompt, size=size).file_url
			_replace_image_in_page(page_name, block_id, new_url, img_type=img_type)
			completed += 1
		except Exception as e:
			failed += 1
			frappe.log_error(
				"Image generation failed",
				f"Prompt: {prompt[:100]}\nPage: {page_name}\nBlock: {block_id}\nError: {str(e)}"
			)
			# //// Neoffice — a card whose picture could not be drawn is written without it: the site draws the placeholder
			# //// nobody filled as a grey block (2026-10-26, a photo card with two of them)
			if img_info.get("type", "img") == "img":
				_drop_card_photo_in_page(page_name, block_id)
			continue

	_update_generation_status(img_job_id, {
		"status": "completed",
		"progress": 100,
		"total_images": total,
		"images_completed": completed,
		"images_failed": failed,
		"current_image": None,
		"error": None,
	})


# //// Neoffice — added (2026-10-26): see the call in _generate_images_worker
def _drop_card_photo_in_page(page_name: str, block_id: str):
	"""A photograph the image job gave up on, in a card: the card is saved without it (placeholders.drop_plain_card_photos)."""
	from builder.site_ai.nora.placeholders import drop_plain_card_photos

	try:
		page = frappe.get_doc("Builder Page", page_name)
		untouched = _untouched_by_hand(page)  # //// Neoffice — see _untouched_by_hand
		changed = False
		for field in ("blocks", "draft_blocks"):
			blocks_json = page.get(field)
			if not blocks_json:
				continue
			blocks = json.loads(blocks_json)
			if drop_plain_card_photos(blocks, failed={block_id}):
				page.set(field, json.dumps(blocks))
				changed = True
		if changed:
			_keep_untouched(page, untouched)  # //// Neoffice — see _untouched_by_hand
			page.save(ignore_permissions=True)
			frappe.db.commit()
	except Exception:
		frappe.log_error("Card photo not taken out", frappe.get_traceback())


# //// Neoffice — added (14.11): a page the generator wrote and nobody touched stays the generator's once its pictures are drawn. The
# //// image job rewrote the blocks without its fingerprint (ai_blocks_hash), and the next rebuild asked to replace « pages made by
# //// hand » that were the generator's own, exactly the ones with generated photographs (classify_existing_pages).
def _untouched_by_hand(page) -> bool:
	"""Whether the page is still as the generator wrote it (its blocks match the fingerprint it left)."""
	stored = page.get("ai_blocks_hash")
	return bool(stored) and _blocks_fingerprint(page.get("draft_blocks") or page.get("blocks")) == stored


def _keep_untouched(page, was_untouched: bool) -> None:
	"""After the image job changed an untouched page, its fingerprint follows; a page someone edited is left as it is."""
	if was_untouched:
		page.set("ai_blocks_hash", _blocks_fingerprint(page.get("draft_blocks") or page.get("blocks")))


def _replace_image_in_page(page_name: str, block_id: str, new_src: str, img_type: str = "img"):
	"""Replace a placeholder image src in a Builder Page by blockId."""
	page = frappe.get_doc("Builder Page", page_name)
	untouched = _untouched_by_hand(page)  # //// Neoffice — see _untouched_by_hand

	for field in ("blocks", "draft_blocks"):
		blocks_json = page.get(field)
		if not blocks_json:
			continue

		blocks = json.loads(blocks_json)
		if _replace_block_src(blocks, block_id, new_src, img_type=img_type):
			page.set(field, json.dumps(blocks))

	_keep_untouched(page, untouched)  # //// Neoffice — see _untouched_by_hand
	page.save(ignore_permissions=True)
	frappe.db.commit()


_SCRIM = "linear-gradient(rgba(0, 0, 0, 0.55), rgba(0, 0, 0, 0.30))"
_LIGHT_TEXT = {"#fff", "#ffff", "#ffffff", "white", "rgb(255,255,255)"}


def _has_light_text(block, depth: int = 0) -> bool:
	"""Does anything inside this block rely on the background being dark?"""
	if depth > 6 or not isinstance(block, dict):
		return False
	for key in ("baseStyles", "mobileStyles", "tabletStyles"):
		colour = str((block.get(key) or {}).get("color", "")).strip().lower().replace(" ", "")
		if colour in _LIGHT_TEXT:
			return True
	return any(_has_light_text(child, depth + 1) for child in block.get("children") or [])


# Layout properties that belong on the constrained container, not on the
# full-bleed section that carries the background.
_LAYOUT_PROPS = (
	"display", "gridTemplateColumns", "gridTemplateRows", "gridAutoFlow",
	"gap", "rowGap", "columnGap", "alignItems", "justifyContent",
	"flexDirection", "flexWrap", "alignContent",
)

_SITE_CONTAINER = {
	"maxWidth": "var(--container-width, 1280px)",
	"marginLeft": "auto",
	"marginRight": "auto",
	"width": "100%",
}


def _split_padding(styles: dict) -> tuple:
	"""(vertical, horizontal) from whatever padding notation the block used."""
	for axis in ("paddingLeft", "paddingRight"):
		if styles.get(axis):
			return None, str(styles[axis])
	shorthand = str(styles.get("padding") or "").strip()
	if not shorthand:
		return None, None
	parts = shorthand.split()
	if len(parts) == 1:
		return parts[0], parts[0]
	if len(parts) in (2, 3):
		return parts[0], parts[1]
	return parts[0], parts[1]


def _describe_page(blocks) -> str:
	"""One line describing this page, taken from what the page itself says.

	It fills `meta_description`, which does two jobs: the search snippet, and
	the line under the title in the shared page header. Generated pages had
	neither — the prompt never asked for a description, so every page shipped
	without one and every band rendered as a bare breadcrumb + title.

	It deliberately prefers a **paragraph** over the page's headline. Taking the
	headline printed the same sentence twice, a few centimetres apart: once as
	the band's subtitle, once as the big coloured heading right below it. The
	first real sentence of body copy says the same thing without the echo.
	"""
	import html
	import re

	HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}

	def walk(node, found, depth=0):
		if depth > 8 or not isinstance(node, dict):
			return
		raw = node.get("innerHTML") or node.get("innerText") or ""
		if raw:
			# the blocks carry markup: strip the tags, then turn &nbsp; and
			# friends back into characters — this line is read by a human and
			# by a search engine, not by a browser
			clean = re.sub(r"<[^>]+>", " ", str(raw))
			# //// Neoffice \u2014 Jinja left out: a contact page whose first text was its form's
			# //// include printed "{% include '\u2026/contact_form.html' %}" under its title (2026-09-12)
			clean = re.sub(r"\{%.*?%\}|\{\{.*?\}\}|\{#.*?#\}", " ", clean, flags=re.S)
			clean = html.unescape(clean).replace("\u00a0", " ")
			clean = re.sub(r"\s+", " ", clean).strip()
			# skip eyebrows (short, shouted) and bare stat numerals
			if len(clean) > 40 and not clean.isupper():
				found.setdefault(
					"heading" if str(node.get("element", "")).lower() in HEADINGS else "body",
					clean,
				)
		for child in node.get("children") or []:
			walk(child, found, depth + 1)

	found = {}
	for block in blocks if isinstance(blocks, list) else []:
		walk(block, found)
		if "body" in found:
			break

	chosen = found.get("body") or found.get("heading") or ""
	return _shorten_for_footer(chosen, limit=180) if chosen else ""


# //// Neoffice — the words a cut never ends on (neoffice-maintenance#2717), in the four languages a site is
# //// written in: an article, a preposition, a conjunction, a possessive. "…maquillage de…" reads as a text
# //// that broke, not as one that stops.
FOOTER_TAIL_WORDS = frozenset(
	(
		# French
		"à a au aux avec chez contre dans de des du en entre et ou où par pour sans selon sous sur vers un une le la les "
		"son sa ses leur leurs votre vos notre nos ce cet cette ces qui que dont mais ni car puis "
		# English
		"an the and or of to in on at by for from with into about as than that which your our their its "
		# German
		"der die das den dem des ein eine einen einem einer und oder mit für von zu zum zur im am an auf bei aus nach "
		"über unter vor ihr ihre unser unsere "
		# Italian
		"il lo i gli uno di da del dello della dei degli delle al allo alla ai agli alle dal nel nella con per su tra "
		"fra e ed o"
	).split()
)


def _shorten_for_footer(text: str, limit: int = 200) -> str:
	"""A short version of the brief that does not stop mid-word.

	`text[:200]` left the footer of a generated site reading "... et les
	possib", on every page. Prefer whole sentences; failing that, the last
	complete word, with an ellipsis so the cut is visibly deliberate.
	"""
	import re

	text = (text or "").strip()
	if len(text) <= limit:
		return text

	kept = ""
	for sentence in re.findall(r"[^.!?]*[.!?]", text):
		if len(kept) + len(sentence) > limit:
			break
		kept += sentence
	if kept.strip():
		return kept.strip()

	# //// Neoffice — the cut reads as meant (neoffice-maintenance#2717). The last whole word left a site's footer
	# //// reading "…beauté du regard (rehaussement et teinture des cils), maquillage de…" on every page. An
	# //// activity this long is a list: the cut ends where an item of it ends (a comma, a semicolon, a closing
	# //// parenthesis) when one falls past half the limit, never inside an open parenthesis, and never on a word
	# //// that announces another (FOOTER_TAIL_WORDS).
	cut = text[:limit]
	return _footer_tail(_cut_at_list_end(cut, limit) or _cut_at_word(text, limit), limit) + "…"


def _balanced(piece: str) -> bool:
	return piece.count("(") <= piece.count(")")


def _cut_at_list_end(cut: str, limit: int) -> str:
	"""The longest part of `cut` that ends with an item of a list, or "" when none ends past half the limit."""
	import re

	for found in reversed(list(re.finditer(r"[,;]|\)", cut))):
		end = found.end() if found.group() == ")" else found.start()
		if end < limit // 2:
			break
		piece = cut[:end].rstrip()
		if _balanced(piece):
			return piece
	return ""


def _cut_at_word(text: str, limit: int) -> str:
	"""The last whole word within the limit, and not inside a parenthesis left open when it can be helped."""
	cut = text[:limit]
	if not text[limit : limit + 1].isspace():
		space = cut.rfind(" ")
		cut = cut[:space] if space > 0 else cut
	if not _balanced(cut) and cut.rfind("(") >= limit // 2:
		cut = cut[: cut.rfind("(")]
	return cut


def _footer_tail(piece: str, limit: int) -> str:
	"""`piece` without the punctuation and the words a sentence cannot end on, unless that leaves too little."""
	piece = piece.rstrip(" ,;:-–—(")
	words = piece.split(" ")
	while len(words) > 1:
		last = words[-1].strip(" ,;:-–—(").lower()
		if last and last.rstrip("'’") != last:  # an elided article (l', d', qu') belongs to the next word
			last = ""
		if last and last not in FOOTER_TAIL_WORDS:
			break
		shorter = " ".join(words[:-1]).rstrip(" ,;:-–—(")
		if len(shorter) < limit // 3:
			break
		words = shorter.split(" ")
	return " ".join(words)


def _background_with_scrim(block, new_src: str) -> str:
	"""The new photo, keeping (or earning) the veil the text needs to stay readable.

	Two failures this prevents, both seen on a generated homepage:

	- Overwriting `backgroundImage` wholesale **destroyed** the gradient the AI
	  had put in front of its own placeholder. The scrim is part of the design,
	  not part of the placeholder.
	- Where the AI never wrote one, a slate placeholder hid the problem: white
	  text on a dark rectangle reads fine. Swap in a real photo with a bright
	  sky and the headline disappears.

	So: keep an existing gradient, and add a default one when the block draws
	light text over the image. A section with dark text is left alone — a veil
	there would only muddy the photo.
	"""
	previous = str((block.get("baseStyles") or {}).get("backgroundImage") or "")
	prefix = previous.split("url(")[0].strip().rstrip(",").strip()
	if "gradient(" in prefix:
		return f"{prefix}, url('{new_src}')"
	if _has_light_text(block):
		return f"{_SCRIM}, url('{new_src}')"
	return f"url('{new_src}')"


def _replace_block_src(blocks, block_id: str, new_src: str, img_type: str = "img") -> bool:
	"""Recursively find a block by blockId and replace its image source."""
	if not isinstance(blocks, list):
		return False

	for block in blocks:
		if not isinstance(block, dict):
			continue

		if block.get("blockId") == block_id:
			if img_type == "background":
				# Replace CSS background image with proper cover styles
				if "baseStyles" not in block:
					block["baseStyles"] = {}
				block["baseStyles"]["backgroundImage"] = _background_with_scrim(block, new_src)
				block["baseStyles"]["backgroundSize"] = "cover"
				block["baseStyles"]["backgroundPosition"] = "center"
				block["baseStyles"]["backgroundRepeat"] = "no-repeat"
				# Clean up background shorthand if it contained the old URL
				if "background" in block["baseStyles"] and "placehold.co" in block["baseStyles"].get("background", ""):
					del block["baseStyles"]["background"]
			else:
				# Replace <img> src attribute
				if "attributes" not in block:
					block["attributes"] = {}
				block["attributes"]["src"] = new_src
			return True

		if block.get("children"):
			if _replace_block_src(block["children"], block_id, new_src, img_type=img_type):
				return True

	return False


