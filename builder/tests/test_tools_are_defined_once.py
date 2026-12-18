# //// Neoffice — added file (no upstream equivalent): a tool is defined once per module, and upstream's version wins.
"""A merge of upstream's `tools/*.py` can leave our older copy of a tool under upstream's rewritten one: both
parse, nothing conflicts, and the second `publish_page_tool = Tool(...)` silently replaces the first, dropping
what upstream added to it (the `describe` that words the step in the chat). Reading the source is enough, so
this test needs no site."""

import ast
import unittest
from pathlib import Path

import builder

ROOT = Path(builder.__file__).parent
FOLDERS = ("ai/agent/tools", "ai/agent", "site_ai/nora")


def defined_twice(path: Path) -> dict[str, list[int]]:
	seen: dict[str, list[int]] = {}
	for node in ast.parse(path.read_text(encoding="utf-8")).body:
		if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
			seen.setdefault(node.name, []).append(node.lineno)
		elif isinstance(node, ast.Assign):
			for target in node.targets:
				if isinstance(target, ast.Name):
					seen.setdefault(target.id, []).append(node.lineno)
	return {name: lines for name, lines in seen.items() if len(lines) > 1 and name != "__all__"}


class TestToolsAreDefinedOnce(unittest.TestCase):
	def test_no_module_of_the_agent_defines_a_name_twice(self):
		found = {}
		for folder in FOLDERS:
			for path in sorted((ROOT / folder).glob("*.py")):
				if path.name.startswith("test_"):
					continue
				if twice := defined_twice(path):
					found[str(path.relative_to(ROOT))] = twice
		self.assertEqual(found, {})

	def test_publish_page_keeps_upstreams_step_wording(self):
		source = (ROOT / "ai/agent/tools/settings.py").read_text(encoding="utf-8")
		for node in ast.parse(source).body:
			if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "publish_page_tool" for t in node.targets):
				self.assertIn("describe", {kw.arg for kw in node.value.keywords})
				return
		self.fail("publish_page_tool is not defined")
