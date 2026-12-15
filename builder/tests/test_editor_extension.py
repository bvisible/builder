# //// Neoffice — added file (no upstream equivalent): our editor extension, shipped by this app, turned on and kept on.
"""Our editor extension (`builder/neoffice_editor`, manifest name `neoffice/editor`): upstream 1.40's `builder_plugins`
hook declares it, CI builds it and commits the build, the update turns it on, nobody turns it off, and it registers what
Neoffice adds at every site, with no site key (15.12.2026); the editor registers the same where it did not run."""

import json
import re
import unittest
from pathlib import Path
from unittest.mock import patch

import frappe

from builder.site_ai import editor_extension

MODULE = Path(frappe.get_app_path("builder"))
PROJECT = MODULE / editor_extension.FOLDER
BUILD = MODULE / "public" / "builder_plugins" / editor_extension.FOLDER


class FakeRow:
	"""A Builder Plugin row as `validate` sees it."""

	def __init__(
		self, plugin=editor_extension.PLUGIN, enabled=0, new=False, changed=("enabled",), source="App"
	):
		self.values = {"plugin": plugin, "enabled": enabled, "source": source}
		self.new = new
		self.changed = changed

	def get(self, key):
		return self.values.get(key)

	def is_new(self):
		return self.new

	def has_value_changed(self, key):
		return key in self.changed


class TestTheExtensionIsShipped(unittest.TestCase):
	def test_the_hook_names_the_project_folder(self):
		self.assertIn(editor_extension.FOLDER, frappe.get_hooks("builder_plugins", app_name="builder"))

	def test_the_project_manifest_is_read_as_upstream_reads_it(self):
		from builder.plugins.package import parse_manifest

		manifest = parse_manifest((PROJECT / "manifest.json").read_bytes())
		self.assertEqual(manifest["name"], editor_extension.PLUGIN)
		self.assertEqual(manifest["entry"], "main.js")

	def test_the_build_is_committed_where_upstream_looks_for_it(self):
		for name in ("main.js", "manifest.json", "icon.svg"):
			self.assertTrue((BUILD / name).is_file(), name)

	def test_it_imports_only_what_the_editor_serves(self):
		# a module upstream renames or removes would make the import throw, and every item the extension
		# registers would be gone without a sound. The editor serves `builder/internal/<path>` for each
		# frontend/src/<path>.ts and <path>.vue (frontend/vite/hostModules.mjs); read from the sources, not
		# from the committed import map, which CI rewrites only after the commit that adds a module
		src = MODULE.parent / "frontend" / "src"
		code = (BUILD / "main.js").read_text(encoding="utf-8")
		imported = set(re.findall(r'(?:from|import)\s*"([^"]+)"', code))
		self.assertIn("builder/internal/utils/neofficeBoot", imported)
		missing = []
		for name in sorted(imported - {"builder"}):
			path = name.removeprefix("builder/internal/")
			served = (src / path).is_file() if path.endswith(".vue") else (src / f"{path}.ts").is_file()
			if path == name or path in ("main", "main.ts") or not served:
				missing.append(name)
		self.assertEqual(missing, [])

	def test_each_item_has_its_two_registrations(self):
		# one copy of each item (components/neofficeEditorItems.ts), registered by the extension and by the editor where the
		# extension did not run: an item that only one side registers is gone on the other, without a sound
		# the extension's side is the one list it calls (components/neofficeEditorRegistration.ts, 12.12), which the
		# editor also calls where the extension did not run
		src = MODULE.parent / "frontend" / "src"
		items = src / "components" / "neofficeEditorItems.ts"
		registration = src / "components" / "neofficeEditorRegistration.ts"
		code = items.read_text(encoding="utf-8")
		exported = set(re.findall(r"^export const (\w+)", code, re.M)) - {"isChat"}
		self.assertIn("mediaView", exported)
		self.assertIn("registerNeofficeItems()", (PROJECT / "src" / "main.ts").read_text(encoding="utf-8"))
		extension = registration.read_text(encoding="utf-8")
		editor = "\n".join(
			path.read_text(encoding="utf-8")
			for path in src.rglob("*.ts")
			if path not in (items, registration) and not path.name.endswith((".test.ts", ".d.ts"))
		)
		missing = [
			f"{name} ({side})"
			for name in sorted(exported)
			for side, code in (("extension", extension), ("editor", editor))
			if not re.search(rf"\b{name}\b", code)
		]
		self.assertEqual(missing, [])

	def test_a_server_never_builds_it(self):
		# the root `build` is what `bench build --app builder` runs on a server
		root = json.loads((MODULE.parent / "package.json").read_text())
		self.assertNotIn(editor_extension.FOLDER, json.dumps(root["scripts"]))
		self.assertNotIn(f"builder/{editor_extension.FOLDER}", root.get("workspaces", []))


class TestTheExtensionRegistersEverywhere(unittest.TestCase):
	def on(self, conf):
		with patch.object(frappe, "conf", frappe._dict(conf)):
			return editor_extension.is_on()

	def test_with_no_site_key_the_extension_registers_our_items(self):
		self.assertTrue(self.on({}))

	def test_the_former_site_key_left_at_zero_changes_nothing(self):
		# `bench set-config` without -p writes "0" as text: neither form takes our items from the extension
		for value in (0, "0"):
			with self.subTest(value):
				self.assertTrue(self.on({"builder_neoffice_plugin": value}))


class TestTheEditorStandsIn(unittest.TestCase):
	"""Where the extension does not run, the editor registers our items (12.12)."""

	def test_the_editor_calls_its_guard_after_the_plugins_install(self):
		main = (MODULE.parent / "frontend" / "src" / "main.ts").read_text(encoding="utf-8")
		installed = main.index("installPlugins(app, loaded);")
		guard = main.index("registerWhereTheExtensionDidNotRun();")
		self.assertLess(installed, guard)
		self.assertLess(guard, main.index('app.mount("#app");'))

	def test_the_guard_registers_the_one_list(self):
		guard = (MODULE.parent / "frontend" / "src" / "utils" / "neofficeExtensionGuard.ts").read_text(encoding="utf-8")
		self.assertIn("runningPlugins.has(EDITOR_EXTENSION)", guard)
		self.assertIn("registerNeofficeItems()", guard)
		# a static import would load the registries before pinia exists (main.ts imports the guard first)
		self.assertNotRegex(guard, r"(?m)^import .*neofficeEditorRegistration")


class TestTheLock(unittest.TestCase):
	def test_ours_does_not_turn_off(self):
		with self.assertRaises(frappe.ValidationError):
			editor_extension.keep_on(FakeRow(enabled=0))

	def test_the_sync_may_create_it_off(self):
		editor_extension.keep_on(FakeRow(enabled=0, new=True))

	def test_it_may_turn_on(self):
		editor_extension.keep_on(FakeRow(enabled=1))

	def test_a_save_that_leaves_it_off_is_not_a_change(self):
		editor_extension.keep_on(FakeRow(enabled=0, changed=()))

	def test_the_sync_may_take_a_dev_row_over_turned_off(self):
		# AppPlugin.sync turns off a row a dev server made; the update turns it back on
		editor_extension.keep_on(FakeRow(enabled=0, source="App", changed=("enabled", "source")))

	def test_another_plugin_turns_off_as_upstream_lets_it(self):
		editor_extension.keep_on(FakeRow(plugin="someone/else", enabled=0))

	def test_the_hook_is_declared(self):
		events = frappe.get_hooks("doc_events", app_name="builder").get("Builder Plugin", {})
		self.assertIn("builder.site_ai.editor_extension.keep_on", events.get("validate", []))


class TestTheUpdateTurnsItOn(unittest.TestCase):
	def turn_on(self, row):
		with (
			patch("builder.plugins.app_plugins.sync_app_plugins") as sync,
			patch("builder.plugins.access.find_installation", return_value=row),
			patch.object(frappe.db, "set_value") as set_value,
		):
			name = editor_extension.turn_on()
		return sync, set_value, name

	def test_the_row_is_synced_then_enabled(self):
		sync, set_value, name = self.turn_on("neoffice-editor-row")
		sync.assert_called_once()
		set_value.assert_called_once_with("Builder Plugin", "neoffice-editor-row", "enabled", 1)
		self.assertEqual(name, "neoffice-editor-row")

	def test_nothing_is_written_when_the_hook_names_no_such_plugin(self):
		_sync, set_value, name = self.turn_on(None)
		set_value.assert_not_called()
		self.assertIsNone(name)

	def test_the_patch_runs_after_the_model_sync(self):
		patches = (MODULE / "patches.txt").read_text()
		after = patches.split("[post_model_sync]", 1)[1]
		self.assertIn("builder.builder.patches.turn_on_the_neoffice_editor_extension", after)
		from builder.builder.patches import turn_on_the_neoffice_editor_extension

		self.assertTrue(callable(turn_on_the_neoffice_editor_extension.execute))


class TestThePluginsLoad(unittest.TestCase):
	"""Editor plugins are imported before the editor installs the global __ (frontend/src/main.ts)."""

	def test_no_component_default_reads_the_global_translation(self):
		# a withDefaults default runs while its module loads: reading the global __ there broke
		# every plugin that imports `builder` (InlineInput, 11.12)
		frontend = MODULE.parent / "frontend" / "src"
		self.assertTrue(frontend.is_dir(), frontend)
		imports_it = re.compile(r'^import \{[^}]*\b__\b[^}]*\} from "@/translation";', re.M)
		offenders = []
		for vue in frontend.rglob("*.vue"):
			source = vue.read_text(encoding="utf-8")
			start = source.find("withDefaults(")
			if start == -1 or imports_it.search(source):
				continue
			if re.search(r"(?<![.\w$])__\(", source[start : source.find("\n);", start)]):
				offenders.append(str(vue.relative_to(frontend)))
		self.assertEqual(offenders, [])
