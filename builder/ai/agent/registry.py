"""Tool registry for the Builder AI agent.

Every capability the agent has is a `Tool`. A tool declares its OpenAI-style
function schema and a *side* that tells the loop how to handle a call to it:

  - "client":   a page edit (block ops, scripts). The loop applies it to the
                authoritative server-side WorkingTree first, then mirrors the
                accepted ops to the editor canvas (a live view).
  - "server":   the loop runs `handler(ctx, args)` immediately and feeds the
                returned string back to the model as a tool result, then loops.
  - "terminal": the call ends the turn and hands control back to the user
                (e.g. ask a clarifying question, propose a plan). The loop calls
                `handler(ctx, args)` to emit the appropriate event and stops.

A tool may additionally produce a large *streamed artifact* (e.g. a full page
of markup). Such a tool sets `artifact` + `generator`: when the conversational
model calls it, the loop hands execution to the generator, which produces the
artifact on the heavy model and streams it to the client as content (reliable),
then returns the canonical client op(s) to apply. The agent calling the tool is
the signal to generate — no out-of-band state decides it.

Adding a capability = registering one `Tool`. The loop never changes.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

import frappe  # //// Neoffice — for hook_tools

ToolSide = Literal["client", "server", "terminal"]


@dataclass
class Tool:
	name: str
	side: ToolSide
	description: str
	parameters: dict
	# Required for "server" and "terminal" tools; ignored for "client" tools.
	# Signature: handler(ctx, args: dict) -> str | None
	handler: Callable | None = None
	# When set, this tool produces a streamed artifact of the given kind (e.g.
	# "page_markup"). The loop runs `generator(ctx, args) -> list[dict]` instead of
	# emitting a plain client op; the generator streams the artifact as content
	# and returns the canonical client op(s) to apply. None = ordinary tool.
	artifact: str | None = None
	generator: Callable | None = None
	# A skill-bound tool is offered only once its skill is in the model's context:
	# rarely used schemas stay off the rounds that never need them.
	skill: str | None = None
	# available(ctx) -> bool: whether the tool can work for this turn's user and model.
	# One that can't is left out of the schemas, so the model never plans around it.
	available: Callable | None = None
	# //// Neoffice — (while running, once done): the tool's line in the chat's timeline, in the words of the person who
	# //// asked for a page. The tools an app brings through `builder_agent_tools` carry theirs; the agent's own are named
	# //// in loop.TOOL_LABELS.
	label: tuple[str, str] | None = None

	def schema(self) -> dict:
		return {
			"type": "function",
			"function": {
				"name": self.name,
				"description": self.description,
				"parameters": self.parameters,
			},
		}


class ToolRegistry:
	def __init__(self):
		self._tools: dict[str, Tool] = {}

	def register(self, tool: Tool) -> Tool:
		self._tools[tool.name] = tool
		return tool

	def extend(self, tools: list[Tool]) -> None:
		for tool in tools:
			self.register(tool)

	def get(self, name: str) -> Tool | None:
		return self._tools.get(name)

	def side(self, name: str) -> ToolSide:
		tool = self._tools.get(name)
		return tool.side if tool else "client"

	def schemas(self, skills: set[str] | None = None, hidden: frozenset[str] = frozenset()) -> list[dict]:
		return [
			tool.schema()
			for tool in self._tools.values()
			if tool.name not in hidden and (not tool.skill or tool.skill in (skills or ()))
		]

	def unavailable(self, ctx) -> frozenset[str]:
		return frozenset(
			tool.name for tool in self._tools.values() if tool.available and not tool.available(ctx)
		)

	def names(self) -> list[str]:
		return list(self._tools)


# //// Neoffice — added: the timeline lines of the tools apps brought through the hook, by tool name (see hook_tools).
APP_TOOL_LABELS: dict[str, tuple[str, str]] = {}


def hook_tools() -> list[Tool]:
	"""//// Neoffice — the tools the installed apps give the agent through the `builder_agent_tools` hook (a function that
	returns `Tool`s). Upstream reads it; our fork read its two sibling hooks and not this one, so the tools Commera
	declares for its theme pages were never offered. An app that fails or answers with something else adds nothing and
	costs the other apps and the agent nothing: this runs at the start of every turn."""
	tools: list[Tool] = []
	for method in frappe.get_hooks("builder_agent_tools") or []:
		try:
			given = frappe.get_attr(method)()
		except Exception:
			frappe.log_error(f"builder_agent_tools: {method}"[:140], frappe.get_traceback())
			continue
		tools.extend(tool for tool in given or [] if isinstance(tool, Tool))
	return tools


def build_default_registry() -> ToolRegistry:
	"""Assemble the registry from the tool modules. Imported lazily to avoid
	import cycles (tool handlers reference the agent context type)."""
	from builder.ai.agent.tools import (
		blocks,
		components,
		conversation,
		data,
		forms,
		generate,
		images,
		memory,
		pages,
		plugins,
		preview,
		python,
		query,
		scripts,
		settings,
		skills,
		web,
	)

	registry = ToolRegistry()
	registry.extend(generate.TOOLS)
	registry.extend(blocks.TOOLS)
	registry.extend(pages.TOOLS)
	registry.extend(query.TOOLS)
	registry.extend(scripts.TOOLS)
	registry.extend(conversation.TOOLS)
	registry.extend(memory.TOOLS)
	registry.extend(data.TOOLS)
	registry.extend(python.TOOLS)
	registry.extend(forms.TOOLS)
	registry.extend(settings.TOOLS)
	registry.extend(images.TOOLS)
	# //// Neoffice — drawing a picture is offered where the site can draw one (images.generate_image, 2026-11-18): a tool the
	# //// model is offered but that can only refuse is a tool it keeps trying
	if images.image_generation_available():
		registry.extend([images.generate_image])
	registry.extend(web.TOOLS)
	registry.extend(preview.TOOLS)
	registry.extend(components.TOOLS)
	registry.extend(skills.TOOLS)
	registry.extend(plugins.TOOLS)
	# //// Neoffice — the tools of the installed apps (hook_tools). Read before the list below is applied, so a managed
	# //// instance can switch one off by name, and before the whole-site tool, so that no app takes the name of one of ours.
	for tool in hook_tools():
		if registry.get(tool.name):
			continue
		registry.register(tool)
		if tool.label:
			APP_TOOL_LABELS[tool.name] = tool.label
	# //// Neoffice — a managed instance keeps run_python, create_doctype and seed_sample_data out of
	# //// the model's reach: the confirm card is not a gate against a customer administrator having
	# //// a model write ERP schema from the site editor. The list is a server capability
	# //// (builder/site_ai/capabilities.py), empty on a self-hosted bench.
	from builder.site_ai.capabilities import disabled_tools
	from builder.site_ai.nora import tools as nora_tools

	for name in disabled_tools():
		registry._tools.pop(name, None)
	# //// Neoffice — the assistant's tools on the forms of the website (2026-10-20): offered only where the site keeps forms
	# //// (the theme is installed and migrated). Unpress shares this code without the theme, and a tool the model is
	# //// offered but that can only refuse is a tool it keeps trying.
	from builder import site_forms as site_forms_module
	from builder.ai.agent.tools import site_forms as site_form_tools

	if site_forms_module.available():
		registry.extend(site_form_tools.TOOLS)
	# //// Neoffice — the whole-site tool (builder/site_ai/nora): our pipeline on this page engine.
	registry.extend(nora_tools.TOOLS)
	return registry
