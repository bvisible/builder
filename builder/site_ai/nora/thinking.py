# //// Neoffice — added file (no upstream equivalent): how hard the host's own model thinks at each step of a site build.
"""How hard the host's own model thinks at each step of a site build.

The host's model (Qwen4-35B-A3B since 2026-12-04) thinks at the level a request names: `reasoning_effort` off, low,
high or xhigh, read from `chat_template_kwargs`. Its two lanes are the same model behind two gates:

- the plain lane (`nora/<id>`, site_config `nora_base_url`) forces thinking off on every request without tools,
  whatever the caller asks: the "high" a page asks for (llm.TASK_PARAMS["complex"]) never reached the model;
- the reasoning lane (`nora-think/<id>`, `nora_thinking_url`) thinks, at the level the request names in
  `chat_template_kwargs` ("medium" when it names none). Its gate caps an answer at 6 000 tokens, reasoning included.

site_config `nora_site_thinking` says how hard the model thinks at each step:

    "low"                                                every step at that level
    {"brief": "high", "plan": "high", "page": "low"}     step by step; a step left out stays as it was

A step at a level other than "off" goes to the reasoning lane of the same model, with its level. Without the key, at
"off", or on a model that is not the host's (Kimi, Claude…), nothing changes: the call goes where it went, as it went.
"""

from __future__ import annotations

import json

import frappe

STEPS = ("brief", "plan", "page")
LEVELS = ("off", "low", "high", "xhigh")
PLAIN_PREFIX = "nora"  # managed.NORA_ROUTE_PREFIX
THINK_PREFIX = "nora-think"  # managed.NORA_JUDGE_LANES, the reasoning lane


def level(step: str) -> str | None:
	"""The level site_config names for `step`, or None when it names none (or one the model does not know)."""
	try:
		value = frappe.conf.get("nora_site_thinking")
	except Exception:
		return None
	if isinstance(value, str) and value.strip().startswith("{"):
		try:
			value = json.loads(value)
		except ValueError:
			return None
	if isinstance(value, dict):
		value = value.get(step)
	value = str(value or "").strip().lower()
	return value if value in LEVELS else None


def route(step: str, model: str) -> tuple[str, dict]:
	"""(model, extra call parameters) for one call of `step`: the reasoning lane of the host's model with the step's
	level, or `model` and nothing when the step has no level of its own, is "off", or the model is not the host's."""
	wanted = level(step)
	if not wanted or wanted == "off" or not model:
		return model, {}
	prefix, _, model_id = model.partition("/")
	if prefix not in (PLAIN_PREFIX, THINK_PREFIX) or not model_id:
		return model, {}
	lane = f"{THINK_PREFIX}/{model_id}"
	from builder.ai.models import ModelRegistry

	if not ModelRegistry.find(lane):
		return model, {}
	return lane, {"extra_body": {"chat_template_kwargs": {"reasoning_effort": wanted}}}


def page_params(params: dict, extra: dict) -> dict:
	"""A page's call parameters on the reasoning lane: the level rides in `chat_template_kwargs`, so the top-level
	`reasoning_effort` (meant for Kimi and Claude) does not go along to say something else."""
	if not extra:
		return params
	merged = {k: v for k, v in params.items() if k != "reasoning_effort"}
	merged["extra_body"] = {**(params.get("extra_body") or {}), **extra["extra_body"]}
	return merged
