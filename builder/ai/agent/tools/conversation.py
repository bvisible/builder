"""Conversational UI primitive — the agent's way of pausing the loop to talk.

One terminal tool, `present_ui`: instead of hardcoded cards (a clarify card, a
plan card, …) the agent composes whatever the moment needs from a small set of
UI atoms — text, heading, list, swatches, image, choices, input, actions — and
the frontend has ONE generic renderer for them. The user's interaction comes
back as their next ordinary chat message, so approval/refinement is just
conversation, no magic strings.

The persisted message content is a plain-text rendering of the whole card:
that's what the model sees on replay, so it always knows exactly what it
offered (options, plan sections, buttons) without any per-card special-casing.
"""

import json
import re
from typing import TYPE_CHECKING

import frappe

from builder.ai.agent.registry import Tool
from builder.ai.session import AISession
from builder.ai.stock_look import unseen_creams

if TYPE_CHECKING:
	from builder.ai.agent.registry import ToolContext

ELEMENT_KINDS = frozenset(
	{
		"text",
		"heading",
		"list",
		"swatches",
		"image",
		"choices",
		"input",
		"upload",
		"color_input",
		"actions",
		"divider",
		"note",
	}
)
MAX_ELEMENTS = 30
# A card is text, options and colours now, so this is a sanity bound rather than a
# real constraint — big enough that no honest multi-step card ever hits it.
MAX_UI_JSON = 24000


# //// Neoffice — added function, see run_present_ui: a list of choices written as text over a single button.
LISTED_LINE = re.compile(r"^\s*(?:[-*•–]|\d+[.)])\s+\S", re.M)


def listed_choices_over_one_button(text: str, ui: list[dict]) -> bool:
	"""Two lines or more of a list in the card's text, and nothing in its `ui` but one actions group of a single button.
	A confirmation (two buttons), a recap (two buttons) or any card with a group to answer is not one."""
	if len(ui) != 1 or ui[0].get("kind") != "actions" or len(ui[0].get("buttons") or []) != 1:
		return False
	return len(LISTED_LINE.findall(text or "")) >= 2


# //// Neoffice — added function, see run_present_ui: a narration that repeats the card is dropped.
def _without_echo(steps: list[dict], text: str) -> list[dict]:
	"""The timeline without its last narration when that says what the card says. Only a
	narration written after the last tool call counts: one before it is another moment."""
	from builder.site_ai.nora.cards import says_the_same

	for index in range(len(steps) - 1, -1, -1):
		kind = steps[index].get("kind")
		if kind == "tool":
			break
		if kind == "text":
			if says_the_same(steps[index].get("text") or "", text):
				return steps[:index] + steps[index + 1 :]
			break
	return steps


STOCK_TILES = (
	"FAILED: {colours} on the direction tiles is a warm near-white, the ground of the stock "
	"generated look under any name. Unless the user asked for it or their brand already uses it, "
	"give those tiles pure white, near-black or a colour you'd name and call present_ui again. If "
	"they did, send the same card again and it shows."
)


def run_present_ui(ctx: "ToolContext", args: dict) -> str | None:
	text = (args.get("text") or "").strip()
	ui = sanitize_ui(args.get("ui"))
	# A choices group with zero usable options renders nothing tappable — the
	# turn would end on a dead card (seen live: 'more options' answered with an
	# empty options array). Bounce it back instead of stranding the user.
	if any(el.get("kind") == "choices" and not el.get("options") for el in ui):
		return (
			"FAILED: a choices group has no usable options — nothing renders and the user "
			"cannot answer. Every option must be an object like {label, description?, font?, "
			"svg?, colors?}. Call present_ui again with real options."
		)
	# Same dead end, reached the other way: everything sanitized away (unknown
	# kinds, or an oversized card trimmed to nothing). present_ui ends the turn,
	# so a card with no controls strands the user just as badly.
	if not ui:
		return (
			"FAILED: the card has no elements, so it renders as a question the user cannot "
			"answer. `ui` must be an ARRAY of element objects, e.g. "
			"[{'kind': 'choices', 'options': [...]}]. Call present_ui again with real elements."
		)
	tiles = [
		colour for el in ui for option in el.get("options") or [] for colour in option.get("colors") or []
	]
	if creams := unseen_creams(ctx, tiles):
		return STOCK_TILES.format(colours=", ".join(creams))
	# //// Neoffice — a card that lists its choices in its text and offers one button leaves nothing to choose: the
	# //// site playbook's style step came as five bullets (palette, colours, layout, ground) over a lone « Continue »
	# //// (13.11, osiris). Bounced like the dead cards above, so the model puts the groups in `ui` in the same turn.
	if listed_choices_over_one_button(text, ui):
		return (
			"FAILED: the card lists its choices in its text and offers only one button, so the user cannot choose "
			"any of them. Put each question in `ui` as its own group (choices with options, color_input, input), "
			"keep `text` to one short sentence, and call present_ui again."
		)
	# //// Neoffice — the recap before a build names the site it is built for, from the page open
	# //// in the editor (cards.recap_names_the_site): a whole recap listed the name, the pages and
	# //// the colours of a new site, but not the site it would be built on (2026-09-13).
	from builder.site_ai.nora.cards import recap_names_the_site
	from builder.site_ai.nora.prompts import page_profile

	# //// Neoffice — the turn's page lives on its workspace since upstream 1.41 (ctx.workspace.page_id)
	ui = recap_names_the_site(ui, text, page_profile(getattr(getattr(ctx, "workspace", None), "page_id", None)))
	# //// Neoffice — the playbook's labels the model copies (« Build the site ») said in the person's language (cards.py)
	from builder.site_ai.nora.cards import buttons_in_the_persons_language, split_joined_buttons

	# //// Neoffice — and one button per label when the model joined them in one (« Continuer · Passer », cards.split_joined_buttons)
	ui = buttons_in_the_persons_language(split_joined_buttons(ui), getattr(frappe.local, "lang", None))
	# //// Neoffice — a card that shows the hub's example sites carries the links that open each one whole (examples.with_links): the model
	# //// left them out once, and the person saw the pictures with no way to see the sites (14.11)
	from builder.site_ai.nora import examples

	try:
		ui = examples.with_links(ui, getattr(frappe.local, "lang", None)) or ui
	except Exception as e:
		frappe.log_error("present_ui: example links not added", str(e))
	content = render_ui_text(text, ui)
	metadata = {"status": "ui", "text": text, "ui": ui}
	if timeline := ctx.events.timeline:
		# //// Neoffice — the model often writes the card's question as its message too, and the
		# //// panel showed it twice, as the narration and as the card's text (2026-09-13).
		timeline = _without_echo(timeline, text)
		metadata["steps"] = timeline  # research done before asking survives a reload
	if ctx.web_sources:
		metadata["sources"] = ctx.web_sources
	# after_commit: the event triggers a session reload on the client, which must
	# see this message already in the DB.
	AISession.try_append_message(
		ctx.session_id,
		"assistant",
		content,
		message_type="clarification",
		task_type="agent",
		metadata=metadata,
	)
	ctx.events.emit("clarify", question=text, ui=ui, after_commit=True)


def sanitize_ui(raw) -> list[dict]:
	"""Keep only dict elements with a known kind, capped in count and size —
	the renderer skips anything else anyway; this keeps garbage out of the DB."""
	# A single-element card often arrives as the bare element instead of a
	# one-item array (seen live: a fully-formed font-pairing choices group that
	# was dropped whole, leaving a question with nothing to tap).
	if isinstance(raw, dict):
		raw = [raw]
	if not isinstance(raw, list):
		return []
	elements = [e for e in raw if isinstance(e, dict) and e.get("kind") in ELEMENT_KINDS]
	elements = elements[:MAX_ELEMENTS]
	for el in elements:
		if el.get("kind") == "choices":
			sanitized = (sanitize_option(o) for o in el.get("options") or [])
			el["options"] = [o for o in sanitized if o]
		elif el.get("kind") == "color_input":
			el["colors"] = sanitize_color_slots(el.get("colors"))
		# //// Neoffice — an upload atom always says whether it takes one picture or a
		# //// batch; see upload_takes_many.
		elif el.get("kind") == "upload":
			el["multiple"] = upload_takes_many(el)
			el.pop("multi", None)
	while elements and len(json.dumps(elements)) > MAX_UI_JSON:
		elements.pop()
	return elements


# //// Neoffice — the renderer offers a batch picker only when `multiple` is set, and the
# //// model sets it only where an example shows it: a card asking a client for "Your
# //// photos (up to 13)" rendered a single-file control, each pick replacing the last, so
# //// a dozen photographs could not get through (2026-09-11). What the model states is
# //// kept; when it says nothing, a label naming pictures in the plural, or a count above
# //// one, takes a batch. A logo slot stays single, so picking again replaces it.
BATCH_UPLOAD_LABEL = re.compile(
	r"\b(?:photos|photographs|photographies|pictures|images|visuels|fotos|bilder|immagini|im[aá]genes|gallery|galerie)\b"
	r"|\b(?:up to|jusqu['’]à|bis zu|fino a|hasta)\s+(?:[2-9]|\d{2,})\b",
	re.I,
)


def upload_takes_many(el: dict) -> bool:
	"""Whether an upload atom takes a whole batch. `multi` is read too: it is the choices
	atom's word, and models carry it over."""
	stated = el.get("multiple", el.get("multi"))
	if isinstance(stated, str) and stated.strip().lower() in ("true", "false"):
		stated = stated.strip().lower() == "true"
	if isinstance(stated, bool):
		return stated
	return bool(BATCH_UPLOAD_LABEL.search(str(el.get("label") or "")))


def sanitize_color_slots(colors) -> list[dict]:
	"""A color_input's role slots: [{label, hint?, value?}]. Keep dicts with a string
	label (tolerate bare-string slot names); `value` is a curated preset hex the card
	shows as the starting point — only a plain hex survives (anything else could reach
	an inline style). Cap the count so a card can't sprawl."""
	out = []
	for slot in colors or []:
		if isinstance(slot, str) and slot.strip():
			out.append({"label": slot.strip()[:60]})
		elif isinstance(slot, dict) and slot.get("label"):
			clean = {"label": str(slot["label"])[:60]}
			if slot.get("hint"):
				clean["hint"] = str(slot["hint"])[:120]
			value = str(slot.get("value") or "").strip()
			if re.fullmatch(r"#[0-9a-fA-F]{3,8}", value):
				clean["value"] = value
			out.append(clean)
	return out[:6]


def sanitize_option(option) -> dict | None:
	"""Normalize decorations to the shapes the renderer expects, dropping what
	can't be salvaged. A bare-string option becomes a plain labelled chip —
	dropping it would strand the card."""
	if isinstance(option, str) and option.strip():
		return {"label": option.strip()[:120]}
	if not isinstance(option, dict):
		return None
	if option.get("colors") is not None and not isinstance(option["colors"], list):
		option.pop("colors")
	if option.get("image") is not None and not isinstance(option["image"], str):
		option.pop("image")
	return option


def render_ui_text(text: str, ui: list[dict]) -> str:
	"""Plain-text rendering of the card — the message content the model sees on
	replay, and the fallback display for clients without the generic renderer."""
	lines = [text] if text else []
	for el in ui:
		lines.extend(render_element_text(el))
	return "\n".join(lines).strip() or "…"


def render_element_text(el: dict) -> list[str]:
	kind = el.get("kind")
	# A note is model-only: it lands in the persisted message (replay context)
	# but the renderer never shows it to the user.
	if kind in ("heading", "text", "note"):
		return [str(el.get("text") or "")]
	if kind == "list":
		return [f"- {i}" for i in el.get("items") or []]
	if kind == "swatches":
		colors = ", ".join(str(c) for c in el.get("colors") or [])
		return [f"[palette: {colors}]"] if colors else []
	if kind == "image":
		return [f"[image: {el.get('src') or ''}]"]
	if kind == "choices":
		return [option_text(o) for o in el.get("options") or []]
	if kind == "input":
		return [f"[input: {el.get('label') or el.get('placeholder') or 'text field'}]"]
	if kind == "upload":
		# //// Neoffice — the replay says when the slot took a batch, so the model expects
		# //// several URLs under one label.
		several = " (several)" if el.get("multiple") else ""
		return [f"[upload: {el.get('label') or 'image'}{several}]"]
	if kind == "color_input":
		slots = [s.get("label") for s in el.get("colors") or [] if isinstance(s, dict) and s.get("label")]
		roles = ", ".join(slots) if slots else (el.get("label") or "brand colours")
		return [f"[colour picker — {roles}]"]
	if kind == "actions":
		labels = " / ".join(str(b.get("label") or "") for b in el.get("buttons") or [])
		return [f"[buttons: {labels}]"] if labels else []
	return []


def option_text(option) -> str:
	if not isinstance(option, dict):
		return f"* {option}"
	label = option.get("label") or option.get("value") or ""
	desc = option.get("description") or ""
	line = f"* {label} — {desc}" if desc else f"* {label}"
	if option.get("image"):
		line += f" [image: {option['image']}]"
	return line


present_ui = Tool(
	name="present_ui",
	side="terminal",
	handler=run_present_ui,
	description=(
		"Show the user an interactive card composed from UI atoms, then end your turn and "
		"wait. This is your only conversational UI: a question with tappable options, a "
		"confirmation, a small form, or several questions as one multi-step card. Their "
		"interaction (option tapped, button clicked, text typed) arrives as their next "
		"ordinary message; free-typed text is an equally valid reply. Elements render in "
		"order. A lone single-select 'choices' submits on tap; 'input' fields and "
		"multi-select choices are collected and sent by an 'actions' button, so add one "
		"when using them. Never ask for what you can read (an existing page, an image, the "
		"user's current site). Ask what you need now in one card; when the answers raise new "
		"questions, ask those in a follow-up card, never again for what was answered. A field left "
		"blank comes back with your suggestion: go with it for a preference, but a fact about their "
		"business left blank (a name, an address, prices, contact) gets a marked placeholder on "
		"the page, never your guess. `text` is "
		"one short sentence that asks, with no praise opener. Past cards "
		"replay to you as '[input: …]'-style notation: that is history, not syntax, so a "
		"question is always a present_ui call."
	),
	parameters={
		"type": "object",
		"properties": {
			"text": {
				"type": "string",
				"description": "The message above the card — the question being asked or what you're proposing. Short.",
			},
			"ui": {
				"type": "array",
				"description": (
					"UI elements, rendered in order. A card with more than ONE question renders "
					"as a MULTI-STEP form — one question per step — so give EVERY question atom "
					"(choices/input/upload) its own short `label`: it is that step's "
					"question, and it is what names the answer in the user's reply. The one "
					"exception is the FIRST question, which `text` already asks. Otherwise keep "
					"the card COMPACT: `text` renders above it, so never repeat the question as "
					"a heading. Kinds:\n"
					"{kind:'heading', text} — bold card heading (for plan titles etc., NEVER a "
					"restatement of `text`)\n"
					"{kind:'text', text} — paragraph (line breaks preserved)\n"
					"{kind:'list', items:[str]} — bulleted list\n"
					"{kind:'swatches', colors:['#hex'], label?} — colour palette row\n"
					"{kind:'image', src, caption?} — an image (site file or https URL)\n"
					"{kind:'choices', label?, multi?, options:[{label, description?, colors:['#hex']?, "
					"image:'https://…'?}]} — tappable option cards; a lone single-select submits on tap, "
					"multi shows checkboxes and collects any number. An option's `colors` renders as a "
					"small palette strip. An option's `image` is a photo thumbnail URL (use the `thumb` "
					"from search_images) — for letting the user pick a hero/section photo; the chosen "
					"option's image URL comes back in their reply\n"
					"{kind:'input', label?, placeholder?} — one-line text field; the placeholder is your "
					"suggested answer, written as one ('Slow flow for beginners'), never an instruction\n"
					# //// Neoffice — `multiple` is documented here: a model sets a flag it has been
					# //// shown, and a photo slot without it took one file (see upload_takes_many).
					"{kind:'upload', label?, multiple?} — upload field for an image or video of their own "
					"(logo, photo, a background clip), up to 25 MB. Their reply carries each exact file "
					"URL marked '(uploaded image)' or '(uploaded video)': an image goes in an img, a "
					"video in a video element (muted autoplay loop playsinline for a background), never "
					# //// Neoffice — multiple:true, see the note above (upload_takes_many)
					"an img. multiple:true takes a whole batch in one go — their own photographs, "
					"pictures they like, a gallery; leave it out for ONE file such as the logo. "
					"Pair with an actions button, and usually alongside a choices card of found "
					"images as the 'or upload your own' escape hatch\n"
					"{kind:'note', text} — model-only context: persisted as part of your message "
					"(you'll see it on replay) but NEVER shown to the user. Put detailed working "
					"notes here (e.g. the brief behind the card) so the visible card "
					"stays scannable\n"
					"{kind:'actions', buttons:[{label, variant:'primary'|'secondary'?}]} — "
					"submit buttons (e.g. 'Build it'); the clicked label + all collected "
					"values become the user's reply\n"
					"{kind:'divider'}"
				),
				"items": {"type": "object"},
			},
		},
		"required": ["text"],
	},
)

TOOLS = [present_ui]
