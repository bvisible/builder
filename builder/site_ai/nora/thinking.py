# //// Neoffice — added file (no upstream equivalent): how hard the host's own model thinks at each step of a site build.
"""How hard the host's own model thinks at each step of a site build.

The host's model (Mistral 5 Nano since 2026-12-22) thinks at the level a request names: `reasoning_effort` none, low
or high, read from `chat_template_kwargs`. Its two lanes are the same model behind two gates:

- the plain lane (`nora/<id>`, site_config `nora_base_url`) forces thinking off on every request without tools,
  whatever the caller asks: the "high" a page asks for (llm.TASK_PARAMS["complex"]) never reached the model;
- the reasoning lane (`nora-think/<id>`, `nora_thinking_url`) thinks, at the level the request names in
  `chat_template_kwargs` ("medium", read "high", when it names none). Its gate caps an answer at 6 000 tokens,
  reasoning included; a request that carries `X-Nora-Family: site` and asks for more is served up to 12 000 (since
  2026-12-11, for the pages of 4 000 to 5 000 tokens this builder writes).

**No thinking is said `none` on the wire (`WIRE`), never `off`** (2026-12-25). `off` was the word of the model before; this
one does not know it and thinks as if nothing had been asked: 9 000 of the 12 000 tokens went into reasoning nobody
reads, 3 000 were left for the page, and every page of the site was cut in its middle.

Neither lane carries on from a cut answer (the engine does not read `continue_final_message`): a page cut at its
ceiling is asked again, shorter (`resumes`, site_builder._stream_text).

`SETTING` says how hard the model thinks at each step, at every site (no site_config key, 15.12.2026):

    {"brief": "high", "plan": "high", "page": "off"}

A step with a level goes to the reasoning lane of the same model, with its level and the builder's family, so its
answer has room, and the priority of work done in the background: "off" is that lane without thinking. On a model that
is not the host's (Kimi, Claude…), or where the reasoning lane is not registered, nothing changes: the call goes where
it went, as it went.
"""

from __future__ import annotations

STEPS = ("brief", "plan", "page")
LEVELS = ("off", "low", "high", "xhigh")
# //// Neoffice — how a level is written to the engine when its word is not ours (see the module's docstring): a word the
# //// engine does not know is not refused, it is read as "think"
WIRE = {"off": "none"}
# Measured on the test instance with the reasoning lane's "site" ceiling of 12 000 tokens (2026-12-11): thinking at
# "high" over the design brief and the site plan, and writing the pages on that lane without thinking, gave richer
# sites than the plain lane, with no page cut at 4 096 tokens and written again shorter, for about a sixth more time.
# Thinking over the pages too was slower and less sure of its words.
SETTING = {"brief": "high", "plan": "high", "page": "off"}
PLAIN_PREFIX = "nora"  # managed.NORA_ROUTE_PREFIX
THINK_PREFIX = "nora-think"  # managed.NORA_JUDGE_LANES, the reasoning lane
FAMILY = {"X-Nora-Family": "site"}  # what the reasoning lane's gate serves up to its "site" ceiling
PRIORITY = 20  # the box's convention for work done in the background: served after the voice and the agents


def level(step: str) -> str | None:
	"""The level `SETTING` names for `step`, or None for a step it does not name."""
	return SETTING.get(step)


def resumes(model: str) -> bool:
	"""//// Neoffice — whether the model carries on from an answer cut at its ceiling. The host's own does not
	(2026-12-25): given back the start of its page as its own message, it wrote the page again, went on at another
	indentation or said three words, and the two parts glued together were no page any more."""
	return (model or "").partition("/")[0] not in (PLAIN_PREFIX, THINK_PREFIX)


def route(step: str, model: str) -> tuple[str, dict]:
	"""(model, extra call parameters) for one call of `step`: the reasoning lane of the host's model with the step's
	level and the builder's family, or `model` and nothing when the step has no level of its own or the model is not
	the host's."""
	wanted = level(step)
	if not wanted or not model:
		return model, {}
	prefix, _, model_id = model.partition("/")
	if prefix not in (PLAIN_PREFIX, THINK_PREFIX) or not model_id:
		return model, {}
	lane = f"{THINK_PREFIX}/{model_id}"
	from builder.ai.models import ModelRegistry

	if not ModelRegistry.find(lane):
		return model, {}
	return lane, {
		"extra_body": {"chat_template_kwargs": {"reasoning_effort": WIRE.get(wanted, wanted)}, "priority": PRIORITY},
		"extra_headers": dict(FAMILY),
	}


def page_params(params: dict, extra: dict) -> dict:
	"""A page's call parameters on the reasoning lane: the level rides in `chat_template_kwargs`, so the top-level
	`reasoning_effort` (meant for Kimi and Claude) does not go along to say something else; the family rides in the
	headers."""
	if not extra:
		return params
	merged = {k: v for k, v in params.items() if k != "reasoning_effort"}
	merged["extra_body"] = {**(params.get("extra_body") or {}), **extra.get("extra_body", {})}
	if extra.get("extra_headers"):
		merged["extra_headers"] = {**(params.get("extra_headers") or {}), **extra["extra_headers"]}
	return merged
