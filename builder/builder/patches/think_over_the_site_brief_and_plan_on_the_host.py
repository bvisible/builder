# //// Neoffice — added file (no upstream equivalent): an instance whose sites the host's model writes thinks over the brief and the plan.
# Neoffice migration, listed in patches.txt; frappe/builder has no equivalent (2026-12-11).
#
# The host's model (Qwen4-35B-A3B since 2026-12-04) thinks at the level a request names, on its reasoning lane
# (builder.site_ai.nora.thinking). Measured on the test instance with the lane's "site" ceiling of 12 000 tokens:
# thinking at "high" over the design brief and the site plan, and writing the pages on that lane without thinking,
# gave richer sites than the plain lane, with no page cut at 4 096 tokens and written again shorter, for about a
# sixth more time. Thinking over the pages too was slower and less sure of its words. Jérémy wants it on every client:
# an update does it. This patch, which runs on the next migrate of every instance, names that setting
# (`nora_site_thinking`) where:
#
#   - the host's model writes the sites (`nora_site_model` is a `nora/…` route, set by
#     use_the_host_model_for_site_generation), and
#   - the host's reasoning lane exists (the "Nora Think" provider, created from `nora_thinking_url`),
#
# unless the site already says something about it. An empty value is a decision ("" thinks nowhere) and stays.
# Setting `nora_site_thinking` to "" in site_config is the way out.
import frappe
from frappe.installer import update_site_config

from builder.site_ai.managed import NORA_ROUTE_PREFIX, sync_nora_providers

REASONING_LANE_PROVIDER = "Nora Think"  # managed.NORA_JUDGE_LANES
SETTING = {"brief": "high", "plan": "high", "page": "off"}


def execute():
	if frappe.conf.get("nora_site_thinking") is not None:
		return
	if not str(frappe.conf.get("nora_site_model") or "").startswith(f"{NORA_ROUTE_PREFIX}/"):
		return
	if REASONING_LANE_PROVIDER not in sync_nora_providers():
		return
	update_site_config("nora_site_thinking", dict(SETTING))
