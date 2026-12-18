"""Server-side markup -> blocks apply path, the authoritative one for ALL turns.

Generated markup (builder/ai/markup.py) is expanded to the editor's serialized
Block shape and persisted to `draft_blocks` here; the editor canvas receives the
expanded tree (same block ids) and only renders it. While a page is still being
written, the generation step parses the partial markup here too and streams the
expanded tree as the live preview, so the frontend carries no parser of its own.
"""

import json
import keyword  # //// Neoffice — see python_identifier
import re
import unicodedata  # //// Neoffice — see python_identifier

import frappe
import yaml  # //// Neoffice — see expand_page_yaml

from builder.ai.block_codec import BlockCodec
from builder.ai.lucide import lucide_svg
from builder.ai.public_files import publish_attachments
from builder.utils import compact_json

logger = frappe.logger("builder.ai.page_writer")

# --- style normalization (frontend twin: components/ai/normalizeStyles.ts) ---

# The model camelCases keyword VALUES too (justifyContent: 'spaceBetween'); map back.
KEYWORD_VALUE_FIX = {
	"spaceBetween": "space-between",
	"spaceAround": "space-around",
	"spaceEvenly": "space-evenly",
	"flexStart": "flex-start",
	"flexEnd": "flex-end",
	"rowReverse": "row-reverse",
	"columnReverse": "column-reverse",
	"wrapReverse": "wrap-reverse",
	"preWrap": "pre-wrap",
	"preLine": "pre-line",
	"noWrap": "nowrap",
}

# Length props: a bare number gets 'px'. Whitelist so unitless props (lineHeight,
# fontWeight, opacity, zIndex, flex*) are never touched.
LENGTH_PROPS = {
	"padding",
	"paddingTop",
	"paddingRight",
	"paddingBottom",
	"paddingLeft",
	"margin",
	"marginTop",
	"marginRight",
	"marginBottom",
	"marginLeft",
	"top",
	"right",
	"bottom",
	"left",
	"inset",
	"width",
	"height",
	"minWidth",
	"maxWidth",
	"minHeight",
	"maxHeight",
	"fontSize",
	"gap",
	"rowGap",
	"columnGap",
	"borderRadius",
	"borderWidth",
	"letterSpacing",
	"wordSpacing",
	"textIndent",
	"outlineWidth",
	"flexBasis",
}

# Props where a leading/trailing quote is meaningful CSS — don't strip it.
# gridTemplateAreas/gridTemplate: each row is a double-quoted string ("hero hero").
QUOTE_MEANINGFUL = {"content", "quotes", "gridTemplateAreas", "gridTemplate"}

BARE_NUMBER = re.compile(r"^-?\d+(\.\d+)?$")


def kebab_to_camel(text: str) -> str:
	return re.sub(r"-([a-z])", lambda m: m.group(1).upper(), text)


def normalize_value(prop: str, value):
	if prop == "fontFamily" and isinstance(value, str):
		v = value.replace("'", "").replace('"', "").strip()
		# A font TOKEN handle: return var(--id) clean. Never split on comma first —
		# the model sometimes bakes a fallback INSIDE the parens (var(--id, Inter)),
		# and splitting there truncates the var() and drops its closing ) (invalid
		# CSS → the family silently falls back to serif on the published page).
		if match := re.search(r"var\(\s*(--[A-Za-z0-9_-]+)", v):
			return f"var({match.group(1)})"
		# Literal family: bare name only — strip any fallback stack.
		return v.split(",")[0].strip()
	if isinstance(value, str):
		v = value.strip()
		if prop not in QUOTE_MEANINGFUL:
			v = re.sub(r"^['\"]+", "", v)
			v = re.sub(r"['\"]+$", "", v).strip()
		if v in KEYWORD_VALUE_FIX:
			return KEYWORD_VALUE_FIX[v]
		if prop in LENGTH_PROPS and BARE_NUMBER.match(v) and v != "0":
			return f"{v}px"
		# A cut-off value (`var(--x, #hex` with its tail lost) arrives unclosed:
		# the value arrives as "var(--x," — valid as a lenient inline style (the editor
		# looks right) but dropped by the compiled stylesheet (published page breaks).
		# Reclose the parens; the lost fallback is redundant (the token itself resolves).
		if "(" in v and v.count("(") > v.count(")"):
			v = v.rstrip(", ")
			v += ")" * (v.count("(") - v.count(")"))
		return v
	if isinstance(value, (int, float)) and not isinstance(value, bool):
		if prop in LENGTH_PROPS and value != 0:
			return f"{value}px"
	return value


def normalize_styles(styles) -> dict:
	if not isinstance(styles, dict):
		return {}
	out = {}
	for raw_key, value in styles.items():
		if value is None:
			continue
		# Custom properties (--brand) are arbitrary — pass through untouched.
		if raw_key.startswith("--"):
			out[raw_key] = value
			continue
		# State-prefixed keys (hover:boxShadow) keep the prefix; only the name after
		# the colon is a CSS property to normalize.
		colon = raw_key.find(":")
		prefix = "" if colon == -1 else raw_key[: colon + 1]
		prop = kebab_to_camel(raw_key if colon == -1 else raw_key[colon + 1 :])
		# A gradient belongs in backgroundImage, never the `background` shorthand.
		if prop == "background" and isinstance(value, str) and "gradient(" in value:
			prop = "backgroundImage"
		out[prefix + prop] = normalize_value(prop, value)
	return out


# --- markup node -> serialized editor Block ---

# Defaults the editor injects on an icon svg wrapper (frontend convertIconBlock).
ICON_WRAPPER_DEFAULTS = {
	"display": "inline-flex",
	"alignItems": "center",
	"justifyContent": "center",
	"lineHeight": "0",
	"flexShrink": 0,
}


def new_block_id() -> str:
	# Mirrors the frontend generateId() (a short random handle). The editor reassigns
	# ids on open, but a stable id lets the headless renderer/preview key off it.
	return frappe.generate_hash(length=9)


def convert_icon_block(node: dict) -> dict:
	name = str(node.get("icon")).strip()
	style = normalize_styles(node.get("style"))
	raw_size = node.get("size") or "24px"
	size = f"{int(raw_size)}px" if re.match(r"^\d+$", str(raw_size)) else str(raw_size)
	base = {**ICON_WRAPPER_DEFAULTS, "width": size, "height": size, **style}
	block = {
		"blockId": new_block_id(),
		"element": "svg",
		"blockName": node.get("name") or f"Icon: {name}",
		"baseStyles": base,
		# Bake the SVG here: this tree is authoritative (the canvas reloads it and
		# the published page renders it); data-lucide stays the round-trip hint.
		"customAttributes": {"data-lucide": name},
		"innerHTML": lucide_svg(name, node.get("stroke") or 2),
		"children": [],
	}
	if isinstance(node.get("attrs"), dict):
		block["attributes"] = node["attrs"]
	mob = normalize_styles(node.get("m_style"))
	if mob:
		block["mobileStyles"] = mob
	tab = normalize_styles(node.get("t_style"))
	if tab:
		block["tabletStyles"] = tab
	if isinstance(node.get("classes"), list) and node["classes"]:
		block["classes"] = node["classes"]
	return block


# A value that is EXACTLY one moustache ("{{ item.city }}"). On the published page
# such text goes through Jinja and an undefined variable crashes the whole route —
# so generation absorbs these into real bindings instead of shipping them.
MOUSTACHE_BINDING = re.compile(r"^\s*\{\{\s*([A-Za-z_][A-Za-z0-9_.]*)\s*\}\}\s*$")

# Elements that never belong in a block tree: code (doesn't execute in the editor,
# bypasses the script system) and document plumbing. Dropped at conversion.
FORBIDDEN_ELEMENTS = frozenset({"style", "script", "link", "meta", "head", "title", "base", "noscript"})


def absorb_moustache_bindings(block: dict) -> None:
	"""Convert pure-moustache attribute/text values the model wrote into proper
	dynamicValues bindings (prefixes like item./data. normalized away)."""
	for key, value in list((block.get("attributes") or {}).items()):
		if isinstance(value, str) and (m := MOUSTACHE_BINDING.match(value)):
			block.setdefault("dynamicValues", []).append(
				{"key": strip_binding_prefix(m.group(1)), "property": key, "type": "attribute"}
			)
			block["attributes"][key] = ""
	text = block.get("innerHTML")
	if isinstance(text, str) and (m := MOUSTACHE_BINDING.match(text)):
		bound = {dv.get("property") for dv in block.get("dynamicValues") or []}
		if "innerHTML" not in bound:
			block.setdefault("dynamicValues", []).append(
				{"key": strip_binding_prefix(m.group(1)), "property": "innerHTML", "type": "key"}
			)
		block["innerHTML"] = ""


def strip_binding_prefix(key) -> str:
	"""Models habitually write 'item.image' or 'data.merch_items', but the renderer
	resolves binding keys RELATIVE to their context — the loop record inside a
	repeater, the page-data root elsewhere — so those prefixes silently break
	resolution. Normalize here, at the single point keys land, instead of hoping
	prompts prevent it."""
	key = str(key or "").strip()
	for prefix in ("data.", "item.", "row."):
		if key.startswith(prefix):
			return key[len(prefix) :]
	return key


# //// Neoffice — added: a repeater's data key and its item fields become Python identifiers, in the
# //// parsed YAML itself, before anything is built from it. The key is written into the page data
# //// script as `data.<key> = [...]`: a model that wrote `event-services` (kebab-case, the way it names
# //// routes and CSS classes) produced `data.event-services = ...`, a SyntaxError that Frappe raised
# //// when the page was saved, and a whole site build stopped on page three of five (2026-10-19, with
# //// the local 27B model). The item fields obey the same rule: Jinja cannot read `item.event-title`,
# //// and a binding on it rendered nothing.
IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def python_identifier(raw, taken=()) -> str:
	"""`raw` as a Python identifier: accents folded, anything else turned into "_", never a keyword,
	never a digit first, and never one of `taken`."""
	text = unicodedata.normalize("NFKD", str(raw or "")).encode("ascii", "ignore").decode()
	text = re.sub(r"\W+", "_", text).strip("_") or "items"
	if text[0].isdigit():
		text = "_" + text
	if keyword.iskeyword(text):
		text += "_"
	candidate, n = text, 2
	while candidate in taken:
		candidate, n = f"{text}_{n}", n + 1
	return candidate


def is_data_identifier(name) -> bool:
	return bool(IDENTIFIER.match(str(name))) and not keyword.iskeyword(str(name))


def rename_item_bindings(node, renames: dict) -> None:
	"""Follow an item field's new name inside a repeater's template: `bind` values and the
	moustaches a model writes straight into a text or an attribute."""
	if isinstance(node, list):
		for n in node:
			rename_item_bindings(n, renames)
		return
	if not isinstance(node, dict):
		return
	for key, value in list(node.items()):
		if key == "bind" and isinstance(value, dict):
			for prop, field in list(value.items()):
				bare = strip_binding_prefix(field)
				if bare in renames:
					value[prop] = renames[bare]
		elif isinstance(value, str) and "{{" in value:
			for old, new in renames.items():
				value = re.sub(r"(\{\{\s*(?:item\.|row\.)?)" + re.escape(old) + r"(\s*\}\})", lambda m, new=new: m.group(1) + new + m.group(2), value)
			node[key] = value
		elif isinstance(value, (dict, list)):
			rename_item_bindings(value, renames)


# //// Neoffice — added: a repeater written flat (`el: repeat` with data/items/item beside it) is a
# //// repeater, not an empty block named "repeat" (2026-10-19): see adopt_flat_repeater.
FLAT_REPEATER_ELEMENTS = frozenset({"repeat", "repeater", "loop", "each", "for"})


def adopt_flat_repeater(node: dict, taken=()) -> bool:
	"""A repeater written flat: `el: repeat` (or any element) with `data`, `items` and `item` as
	siblings of `el`, instead of `repeat: {data, items, item}` under a div; or `repeat: {data, items}`
	with its `item` beside it instead of inside (one section of three on a home, 2026-10-19: the
	cards never rendered, the heading stood alone, the page was refused after four revisions). The block builder reads
	only `repeat`, so the section announced its content and showed an empty block named `repeat`: a
	page refused after four revisions for "content that never appears" (2026-10-19, with the local
	27B model, on two pages of three; the revision cannot cure what the model does not see). The
	three keys move under `repeat`, an element that is not an HTML tag becomes a div, and a repeater
	with no `data` is named after the block (or `items`) without colliding with another."""
	# //// Neoffice — an `item` written beside `repeat` goes inside it (2026-10-19), see the docstring
	existing = node.get("repeat")
	if isinstance(existing, dict) and not existing.get("item") and isinstance(node.get("item"), dict):
		# `repeat: {data, items}` with `item:` one level too shallow, beside it: the template belongs inside
		existing["item"] = node.pop("item")
		return True
	if isinstance(existing, dict) or not isinstance(node.get("item"), dict):
		return False
	if "items" not in node and "data" not in node:
		return False
	repeat = {key: node.pop(key) for key in ("data", "items", "item") if key in node}
	if not repeat.get("data"):
		repeat["data"] = python_identifier(node.get("name") or "items", taken=taken)
	node["repeat"] = repeat
	if str(node.get("el") or "").strip().lower() in FLAT_REPEATER_ELEMENTS:
		node["el"] = "div"
	return True


# //// Neoffice — added: a block key written one level too deep, inside `style:` (2026-10-19): see
# //// hoist_misplaced_keys.
MISPLACED_IN_STYLE = ("text", "c", "bind", "classes", "attrs", "repeat", "name")

# //// Neoffice — added: an HTML attribute written on the block or inside `style:` (2026-10-19,
# //// neoffice-maintenance #1723). The format keeps them under `attrs:`; a model that wrote `src:` beside `el:`
# //// or among the CSS gave an img with no src at all (a hole that paints nothing) and an `a` with no href, and
# //// nothing said so. No CSS property and no block key goes by these names.
MISPLACED_ATTRIBUTES = ("src", "srcset", "alt", "href", "target", "rel")


def hoist_misplaced_keys(node: dict) -> int:
	"""A key the model indented as if it belonged to the style: `text: "..."` under `style:` is read
	as a CSS property named "text", and the heading or paragraph it was meant for has no words. A
	whole legal page came out as seventy-six empty blocks and one word (the local 27B model,
	2026-10-19); it was refused, and the revision could not know why. A block key found in `style`
	moves up to the block unless the block already has it. Returns how many keys moved."""
	moved = 0
	styles = node.get("style")
	if isinstance(styles, dict):
		for key in MISPLACED_IN_STYLE:
			if key in styles and not node.get(key):
				node[key] = styles.pop(key)
				moved += 1
	return moved


# //// Neoffice — added: see MISPLACED_ATTRIBUTES
def hoist_misplaced_attributes(node: dict) -> int:
	"""An attribute found on the block or in its `style` moves to `attrs`, unless `attrs` already has it
	(then the block's own wins and the stray key is left where it is). Returns how many attributes moved."""
	moved = 0
	styles = node.get("style")
	holders = [node] + ([styles] if isinstance(styles, dict) else [])
	for key in MISPLACED_ATTRIBUTES:
		source = next((holder for holder in holders if holder.get(key)), None)
		if source is None:
			continue
		attrs = node.get("attrs") if isinstance(node.get("attrs"), dict) else {}
		if attrs.get(key):
			continue
		attrs[key] = source.pop(key)
		node["attrs"] = attrs
		moved += 1
	return moved


def normalise_repeaters(parsed) -> int:
	"""Rename, in the parsed YAML, every repeater key and item field that is not a Python
	identifier, in the data and in the bindings that read it. Returns how many names changed."""
	changed = 0
	keys: dict = {}  # raw key -> identifier, one per page: two repeaters on the same data share it

	def visit(node):
		nonlocal changed
		if isinstance(node, list):
			for n in node:
				visit(n)
			return
		if not isinstance(node, dict):
			return
		# //// Neoffice — a block key written inside `style:` goes back to the block (hoist_misplaced_keys)
		changed += hoist_misplaced_keys(node)
		# //// Neoffice — and an attribute written off `attrs:` goes into it (hoist_misplaced_attributes)
		changed += hoist_misplaced_attributes(node)
		# //// Neoffice — a repeater written flat is moved under `repeat` before anything reads it
		# //// (adopt_flat_repeater)
		if adopt_flat_repeater(node, taken=set(keys.values())):
			changed += 1
		rep = node.get("repeat")
		if isinstance(rep, dict) and rep.get("data"):
			raw = strip_binding_prefix(rep["data"])
			if raw not in keys:
				keys[raw] = raw if is_data_identifier(raw) else python_identifier(raw, taken=set(keys.values()))
			if keys[raw] != raw:
				changed += 1
			rep["data"] = keys[raw]
			items = rep.get("items")
			if isinstance(items, list):
				fields = {k for row in items if isinstance(row, dict) for k in row}
				renames = {}
				for field in fields:
					if not is_data_identifier(field):
						renames[field] = python_identifier(field, taken=fields | set(renames.values()))
				if renames:
					changed += len(renames)
					rep["items"] = [
						{renames.get(k, k): v for k, v in row.items()} if isinstance(row, dict) else row for row in items
					]
					rename_item_bindings(rep.get("item"), renames)
			visit(rep.get("item"))
		visit(node.get("c"))

	visit(parsed)
	return changed



# Key prefixes that SELECT a binding source: a component instance's props, or the
# component data script's output. Anything else resolves against page data.
BINDING_SOURCES = {"props.": "props", "component.": "componentData"}


# //// Neoffice — added: the properties a `bind` sets as CSS. A tile's photograph bound as
# //// `backgroundImage` went out as an HTML attribute named backgroundImage and the tile rendered
# //// empty (2026-09-12); builder renders a "style" binding into the style attribute and the canvas
# //// applies it too. Width and height stay attributes: they are an image's own.
STYLE_BINDINGS = frozenset(
	{
		"background",
		"backgroundImage",
		"backgroundColor",
		"backgroundPosition",
		"backgroundSize",
		"color",
		"borderColor",
		"opacity",
		"objectPosition",
		"aspectRatio",
	}
)


def binding_entry(prop: str, field) -> dict:
	key = str(field or "").strip()
	comes_from = None
	for prefix, source in BINDING_SOURCES.items():
		if key.startswith(prefix):
			key = key[len(prefix) :]
			comes_from = source
			break
	else:
		key = strip_binding_prefix(key)
	entry = (
		{"key": key, "property": "innerHTML", "type": "key"}
		if prop in ("innerHTML", "text")
		# //// Neoffice — a CSS property binds a style, not an HTML attribute (see STYLE_BINDINGS)
		else {"key": key, "property": prop, "type": "style" if prop in STYLE_BINDINGS else "attribute"}
	)
	if comes_from:
		entry["comesFrom"] = comes_from
	return entry


def visibility_condition(field) -> dict:
	"""A `bind.visible` key → the block's visibilityCondition (rendered only when truthy)."""
	entry = binding_entry("visible", field)
	return {"key": entry["key"], "comesFrom": entry.get("comesFrom", "dataScript")}


def bind_to_dynamic_values(bind: dict) -> list:
	"""{property: item_key} → dynamicValues entries (the editor's binding shape).
	innerHTML/text bind by content ("key"); anything else binds an HTML attribute.
	'props.<name>' / 'component.<key>' keys bind to those sources instead of page
	data — a props binding resolves live in the editor canvas too."""
	return [binding_entry(prop, field) for prop, field in bind.items()]


def convert_node(node, is_root: bool = False) -> dict | None:
	if not isinstance(node, dict):
		return node
	# Icon reference → inline-svg wrapper (see convert_icon_block).
	if node.get("icon"):
		return convert_icon_block(node)
	# Code/document elements never belong in the block tree: scripts don't execute
	# in the editor, style blocks bypass the styling system (Google Fonts load from
	# fontFamily automatically). Drop them — the page script tools are the code path.
	if (node.get("el") or "").strip().lower() in FORBIDDEN_ELEMENTS:
		return None

	block = {
		"blockId": "root" if is_root else new_block_id(),
		"element": node.get("el") or "div",
	}
	if node.get("name"):
		block["blockName"] = node["name"]
	if is_root:
		block["originalElement"] = "body"

	base = normalize_styles(node.get("style"))
	if base:
		block["baseStyles"] = base
	mob = normalize_styles(node.get("m_style"))
	if mob:
		block["mobileStyles"] = mob
	tab = normalize_styles(node.get("t_style"))
	if tab:
		block["tabletStyles"] = tab
	# Generation dumps every attr into `attributes` (the standard/custom split is a
	# tool-edit concern, not a generation one).
	# //// Neoffice — a `bind` written inside `attrs` is the block's binding, not an HTML
	# //// attribute: left there, a repeated tile's image and link bound nothing and rendered
	# //// as an empty frame and a dead link (2026-09-12).
	attrs = dict(node["attrs"]) if isinstance(node.get("attrs"), dict) else {}
	misplaced_bind = attrs.pop("bind", None)
	if attrs:
		block["attributes"] = attrs
	if isinstance(node.get("classes"), list) and node["classes"]:
		block["classes"] = node["classes"]
	if node.get("text"):
		# //// Neoffice — a bare number in YAML (`text: 2024`, a key figure) arrives as an int and
		# //// every consumer of innerHTML expects a string (contrast.py stripped it: AttributeError).
		block["innerHTML"] = node["text"] if isinstance(node["text"], str) else str(node["text"])
	if node.get("component"):
		block["extendedFromComponent"] = node["component"]
	if node.get("child_of"):
		block["isChildOfComponent"] = node["child_of"]

	# `bind` maps a template field → loop-item key. innerHTML/text bind by content;
	# anything else binds an HTML attribute (href, src, …).
	bind = node.get("bind")
	# //// Neoffice — see above: the misplaced bind joins the block's own
	if isinstance(misplaced_bind, dict):
		bind = {**misplaced_bind, **(bind if isinstance(bind, dict) else {})}
	if isinstance(bind, dict) and bind:
		bind = dict(bind)
		if (visible := bind.pop("visible", None)) is not None:
			block["visibilityCondition"] = visibility_condition(visible)
		if bind:
			block["dynamicValues"] = bind_to_dynamic_values(bind)

	children = node.get("c")
	child_blocks = (
		[b for c in children if isinstance(c, dict) and (b := convert_node(c))]
		if isinstance(children, list)
		else []
	)

	# `repeat` = a static repeater: ONE template child + JSON data. The data array is
	# NOT stored on the block — it lands in the page_data_script shim (build_repeater_
	# data_script); the block keeps only the loop wiring + template child.
	repeat = node.get("repeat")
	if isinstance(repeat, dict) and repeat.get("item"):
		item = convert_node(repeat["item"])
		if item:
			block["isRepeaterBlock"] = True
			block["dataKey"] = {
				"key": strip_binding_prefix(repeat.get("data")),
				"property": "innerHTML",
				"type": "key",
			}
			child_blocks = [item]

	if child_blocks:
		block["children"] = child_blocks
	elif block.get("extendedFromComponent"):
		block["children"] = component_instance_children(block["extendedFromComponent"])
	absorb_moustache_bindings(block)
	if needs_border_box(block):
		block["baseStyles"]["boxSizing"] = "border-box"
	return block


FULL_WIDTH = frozenset({"100%", "100vw"})
SIDE_LONGHANDS = ("paddingLeft", "paddingRight", "paddingInline", "borderLeft", "borderRight")
ZERO = frozenset({"0", "0px", "none"})


def needs_border_box(block: dict) -> bool:
	"""A full-width block with side padding or a side border is wider than its parent
	under Builder's content-box sizing; centred in a column it overflows both edges and
	its padding vanishes. border-box is what width:100% with padding means."""
	base = block.get("baseStyles") or {}
	if str(base.get("width")) not in FULL_WIDTH or base.get("boxSizing"):
		return False
	devices = (base, block.get("tabletStyles") or {}, block.get("mobileStyles") or {})
	return any(has_side_space(styles) for styles in devices)


def has_side_space(styles: dict) -> bool:
	if any(str(styles.get(key) or "0") not in ZERO for key in SIDE_LONGHANDS):
		return True
	for key in ("padding", "borderWidth"):
		parts = str(styles.get(key) or "0").split()
		sides = parts[1::2] if len(parts) > 1 else parts
		if any(side not in ZERO for side in sides):
			return True
	border = str(styles.get("border") or "none").split()
	return bool(border) and border[0] not in ZERO


def normalize_component_instances(root: dict | None) -> dict | None:
	"""Repair childless component instances anywhere in a tree. The editor and the
	published renderer both render an instance through the PAGE block's children
	(matched to the component via referenceBlockId) — an instance with no children
	shows NOTHING. add_block and generation attach the skeleton at conversion, but
	The model can hand-build `{extendedFromComponent: id}` dicts, so
	every tree that reaches the WorkingTree passes through here. Mutates in place."""
	if not isinstance(root, dict):
		return root
	stack = [root]
	while stack:
		block = stack.pop()
		# Weaker models sometimes carry text in a bare
		# `text` field — the format generate_page/add_block use — but Builder renders
		# from innerHTML, so the block would show empty. Promote it here (the one path
		# every hand-built tree passes through) rather than in each edit tool.
		if isinstance(block.get("text"), str) and not block.get("innerHTML"):
			block["innerHTML"] = block.pop("text")
		comp_id = block.get("extendedFromComponent")
		if comp_id and not block.get("children"):
			block["children"] = component_instance_children(comp_id)
		else:
			stack.extend(c for c in block.get("children") or [] if isinstance(c, dict))
	return root


def component_instance_children(component_id: str) -> list:
	"""Instance-side child skeletons for a component embed. The published renderer
	(extend_block) renders the PAGE block's children matched to component blocks
	via referenceBlockId — an instance with NO children publishes empty. The editor
	papers over that by syncing children on load, but headless-built pages can be
	published without ever passing through an editor, so embeds must carry the
	skeleton. Content, styles and element stay in the component; the skeleton
	carries linkage only, so component edits keep propagating."""
	raw = frappe.db.get_value("Builder Component", component_id, "block")
	if not raw:
		return []
	try:
		component = json.loads(raw)
	except (json.JSONDecodeError, TypeError):
		return []

	def walk(children) -> list:
		return [
			{
				"blockId": new_block_id(),
				"referenceBlockId": child.get("blockId"),
				"isChildOfComponent": component_id,
				"children": walk(child.get("children")),
			}
			for child in children or []
			if isinstance(child, dict)
		]

	return walk(component.get("children"))


# --- repeater data shim — port of collectRepeaterData + buildRepeaterDataScript ---


def collect_repeater_data(node, out: dict) -> None:
	if isinstance(node, list):
		for n in node:
			collect_repeater_data(n, out)
		return
	if not isinstance(node, dict):
		return
	rep = node.get("repeat")
	if isinstance(rep, dict) and rep.get("data") and isinstance(rep.get("items"), list):
		out[str(rep["data"])] = rep["items"]
		collect_repeater_data(rep.get("item"), out)  # a template may nest a repeater
	if isinstance(node.get("c"), list):
		for n in node["c"]:
			collect_repeater_data(n, out)


def build_repeater_data_script(parsed) -> str:
	out: dict = {}
	collect_repeater_data(parsed, out)
	# //// Neoffice — default=str: an unquoted `2024-05-01` in a model's item is a date to YAML, and json.dumps
	# //// raised on it, dropping the whole page. (Booleans and null stay JSON: see utils.execute_script.)
	return "\n".join(
		f"data.{key} = {json.dumps(items, separators=(',', ':'), default=str)}" for key, items in out.items()
	)


# --- top level ---


ROOT_STYLE = {"display": "flex", "flexDirection": "column", "alignItems": "center", "width": "100%"}


def expand_page_markup(text: str, is_root: bool = True, errors: list | None = None) -> tuple[list, str]:
	"""Return ([root_block_dict], page_data_script); ([], "") when nothing parses.
	A bad line costs that line, never the page: a 30k-character generation is
	paid-for work. Several top-level blocks are wrapped in one root.

	`is_root=True` marks the block as the page <body> (root); pass False when
	expanding a reusable component's block tree (it is not a page body)."""
	from builder.ai import markup

	quiet = errors is not None
	errors = [] if errors is None else errors
	roots = markup.load(BlockCodec.strip_fences(text or ""), errors=errors)
	if errors and not quiet:
		logger.warning("page markup: dropped %d bad line(s), first: %s", len(errors), errors[0])
	if not roots:
		return [], ""
	# //// Neoffice — repeater keys and item fields that are not identifiers (see normalise_repeaters).
	# //// Upstream 1.38 parses markup instead of YAML, into the same node shape (repeat, bind, attrs,
	# //// style), so the pass runs on the parsed roots as it ran on the parsed YAML.
	if renamed := normalise_repeaters(roots):
		logger.info("repeater names made into identifiers: %d", renamed)
	root = roots[0] if len(roots) == 1 else {"el": "div", "name": "body", "style": ROOT_STYLE, "c": roots}
	block = convert_node(root, is_root=is_root)
	if not block:
		return [], ""
	return [block], build_repeater_data_script(roots)


# //// Neoffice — the YAML path of our site generator (builder/site_ai/nora: site_builder, hub_templates, their tests),
# //// kept when upstream 1.38 replaced its own YAML generation with page markup (87cb860a, expand_page_markup above).
# //// Our writers and section recipes produce YAML; upstream's editor agent writes markup. Both land in convert_node,
# //// the one converter (normalise_repeaters runs on both). These three are upstream's own functions of 1.36.6, as
# //// they were, convert_yaml_block called by its new name. Remove when our pipeline writes markup.
def parse_generation_yaml(yaml_text: str):
	"""Parse a generation YAML document, tolerating fences and model slips —
	one bad line in a 30k-char page must not discard the whole (paid) generation.
	Salvage order: drop the offending line the parser points at (up to 8 times,
	losing a property or a block instead of the page), then fall back to trimming
	a truncated tail (a stream cut off by max_tokens still yields its valid prefix)."""
	text = BlockCodec.strip_fences(yaml_text or "")
	try:
		return yaml.safe_load(text)
	except yaml.YAMLError as exc:
		first_error = exc
		lines = text.split("\n")
		for attempt in range(8):
			mark = getattr(exc, "problem_mark", None)
			if mark is None or not (0 <= mark.line < len(lines)):
				break
			dropped = lines.pop(mark.line)
			try:
				parsed = yaml.safe_load("\n".join(lines))
			except yaml.YAMLError as next_exc:
				exc = next_exc
				continue
			logger.warning(
				"generation YAML salvaged by dropping %d line(s); first error: %s; last dropped: %r",
				attempt + 1,
				str(first_error).replace("\n", " "),
				dropped.strip()[:160],
			)
			return parsed
		logger.warning("generation YAML unsalvageable: %s", str(first_error).replace("\n", " "))
		lines = text.split("\n")
		for i in range(len(lines) - 1, max(0, len(lines) - 12), -1):
			try:
				if parsed := yaml.safe_load("\n".join(lines[:i])):
					return parsed
			except yaml.YAMLError:
				continue
	return None


def unwrap_root(parsed) -> dict | None:
	"""The root block of generated YAML, tolerating the wrappers models emit.
	Expected: the block itself (or a one-item list). Models sometimes wrap it in a
	mapping key — `root:` / `page:` — which used to cost a whole failed generation;
	unwrap one level when the inner value looks like a block."""
	root = parsed[0] if isinstance(parsed, list) and parsed else parsed
	if isinstance(root, dict) and not root.get("el"):
		for key in ("root", "page", "body"):
			inner = root.get(key)
			if isinstance(inner, dict) and inner.get("el"):
				return inner
		if len(root) == 1:
			inner = next(iter(root.values()))
			if isinstance(inner, dict) and inner.get("el"):
				return inner
	return root


def expand_page_yaml(yaml_text: str, is_root: bool = True) -> tuple[list, str]:
	"""Return ([root_block_dict], page_data_script). Empty ([], "") if unparseable.

	`is_root=True` marks the block as the page <body> (root); pass False when
	expanding a reusable component's block tree (it is not a page body)."""
	parsed = parse_generation_yaml(yaml_text)
	if parsed is None:
		return [], ""
	# //// Neoffice — repeater keys and item fields that are not identifiers (see normalise_repeaters)
	if renamed := normalise_repeaters(parsed):
		logger.info("repeater names made into identifiers: %d", renamed)
	root = unwrap_root(parsed)
	if not isinstance(root, dict) or not root.get("el"):
		return [], ""
	block = convert_node(root, is_root=is_root)
	if not block:
		return [], ""
	data_script = build_repeater_data_script(parsed)
	return [block], data_script


def load_page_root(page_id: str) -> dict | None:
	"""The page's current root block dict — draft_blocks when present, else the
	published blocks. None when the page is empty or the JSON is invalid."""
	# //// Neoffice — read through load_page_draft, which also returns the draft text
	return load_page_draft(page_id)[0]


# //// Neoffice — added: the root and the draft text it was read from, the version a later
# //// write must still find in place (save_draft_blocks, neoffice-maintenance#395)
def load_page_draft(page_id: str) -> tuple[dict | None, str]:
	"""The page's root block (draft_blocks when present, else the published blocks) and the
	draft text as stored, "" when the page has no draft yet."""
	draft, published = frappe.db.get_value("Builder Page", page_id, ["draft_blocks", "blocks"]) or (None, None)
	try:
		data = json.loads(draft or published or "")
	except (json.JSONDecodeError, TypeError):
		# //// Neoffice — the draft text comes back even when it is not valid JSON (load_page_draft)
		return None, draft or ""
	if isinstance(data, list):
		data = data[0] if data else None
	# //// Neoffice — the root and the draft text it was read from (load_page_draft)
	return (data if isinstance(data, dict) else None), draft or ""


def notify_page_update(page_id: str) -> None:
	"""The list_update Document.save sends, which set_value skips: open views of the page, such as a
	plugin's preview, reload. Not doc_update, which an editor open on the page would take mid-stream."""
	data = {"doctype": "Builder Page", "name": page_id, "user": frappe.session.user}
	frappe.publish_realtime("list_update", data, doctype="Builder Page", after_commit=True)


# //// Neoffice — `expected` added, and the text written returned (neoffice-maintenance#395): a
# //// server write over blocks another editor, tab or build wrote meanwhile went through silently.
def save_draft_blocks(page_id: str, root_block: dict, expected: str | None = None) -> str | None:
	"""Persist an edited block tree back to draft_blocks (same shape persist_page
	writes). Used by the headless loop after each round of applied block ops; the
	round's checkpoint commit is what makes a cancelled or crashed turn keep it.

	With `expected` (the draft text the tree was read from, or last wrote) the write happens
	only if the page still holds that text, compared byte for byte: blocks written elsewhere
	meanwhile are not overwritten, while settings and data tools, which move `modified` but
	not the blocks, cause no conflict. Returns the text written, or None when nothing was.
	Without `expected` the write is unconditional, as upstream."""
	# //// Neoffice — the conditional write and the text returned: see the marker above the def
	text = compact_json([root_block])
	if expected is None:
		frappe.db.set_value("Builder Page", page_id, "draft_blocks", text, update_modified=True)
		notify_page_update(page_id)
		return text
	frappe.db.sql(
		"""UPDATE `tabBuilder Page` SET draft_blocks=%(new)s, modified=%(now)s, modified_by=%(user)s
		WHERE name=%(page)s AND BINARY COALESCE(draft_blocks, '') = BINARY %(expected)s""",
		{"new": text, "now": frappe.utils.now(), "user": frappe.session.user, "page": page_id, "expected": expected},
	)
	# //// Neoffice — the raw UPDATE bypasses the document cache: cleared, a later get_doc reads
	# //// this draft; the text read back says whether the write took place
	frappe.clear_document_cache("Builder Page", page_id)
	if frappe.db.get_value("Builder Page", page_id, "draft_blocks") != text:
		return None
	notify_page_update(page_id)
	return text  # //// Neoffice — the text written (the draft's version), where upstream returns nothing


def persist_page(page_id: str, text: str, errors: list | None = None) -> tuple[dict | None, str]:
	"""Expand generated markup and write it to a Builder Page's draft_blocks (+ the
	repeater data shim). The page stays a DRAFT (published=0). Returns the expanded
	root block and data script, (None, "") if the markup produced no blocks. Lines
	that did not parse go to `errors` when given."""
	# Before expanding, so the blocks, the repeater data and the op the canvas applies all carry
	# the public copy. The streamed preview keeps the private address: it is thrown away.
	text = publish_attachments(text)
	blocks, data_script = expand_page_markup(text, errors=errors)
	if not blocks:
		return None, ""
	updates = {"draft_blocks": compact_json(blocks)}
	if data_script:
		updates["page_data_script"] = data_script
	# set_value, NOT doc.save: the canvas autosaves the throwaway streamed preview
	# repeatedly throughout a generation, so a timestamp-checked save loses the race
	# arbitrarily often (a single retry was observed losing twice within 200ms). The
	# generated result is authoritative and must land regardless.
	frappe.db.set_value("Builder Page", page_id, updates, update_modified=True)
	notify_page_update(page_id)
	return blocks[0], data_script
