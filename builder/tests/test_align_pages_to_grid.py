# //// Neoffice — added file (no upstream equivalent): the pass that puts the pages generated before the
# site grid on the grid (2026-12-17). Pure functions, no Frappe: the module is loaded by path.
import copy
import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GRID = {"container": "1200px", "gutter": "64px", "gutter-phone": "24px"}


def adopt():
	spec = importlib.util.spec_from_file_location("adopt_under_test", ROOT / "site_ai/nora/adopt.py")
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


def legacy_section():
	"""What the generator wrote before the site grid: the section carries the side padding, the inner
	container a literal width and no padding of its own."""
	return {
		"element": "section",
		"baseStyles": {"padding": "96px 24px 80px"},
		"mobileStyles": {"padding": "72px 16px 56px"},
		"children": [
			{
				"element": "div",
				"baseStyles": {
					"maxWidth": "1200px",
					"width": "100%",
					"marginLeft": "auto",
					"marginRight": "auto",
				},
				"children": [{"element": "p", "baseStyles": {"maxWidth": "680px"}}],
			}
		],
	}


class TestAlignPagesToGrid(unittest.TestCase):
	def rewrite(self, blocks, grid=None):
		return adopt().rewrite_grid(blocks, "gf", GRID if grid is None else grid)

	def test_the_container_takes_the_grid_handles_and_its_gutters(self):
		blocks = [legacy_section()]
		self.assertEqual(self.rewrite(blocks), 1)
		inner = blocks[0]["children"][0]
		self.assertEqual(inner["baseStyles"]["maxWidth"], "var(--gf-container)")
		self.assertEqual(inner["baseStyles"]["paddingLeft"], "var(--gf-gutter)")
		self.assertEqual(inner["baseStyles"]["paddingRight"], "var(--gf-gutter)")
		self.assertEqual(inner["mobileStyles"]["paddingLeft"], "var(--gf-gutter-phone)")
		self.assertEqual(inner["mobileStyles"]["paddingRight"], "var(--gf-gutter-phone)")
		self.assertEqual(inner["baseStyles"]["marginLeft"], "auto")

	def test_its_section_gives_up_its_side_padding_and_keeps_the_vertical_one(self):
		blocks = [legacy_section()]
		self.rewrite(blocks)
		self.assertEqual(blocks[0]["baseStyles"]["padding"], "96px 0 80px")
		self.assertEqual(blocks[0]["mobileStyles"]["padding"], "72px 0 56px")

	def test_each_form_of_the_padding_shorthand_loses_only_its_sides(self):
		forms = {
			"40px": "40px 0",
			"96px 24px": "96px 0",
			"96px 24px 80px": "96px 0 80px",
			"96px 24px 80px 32px": "96px 0 80px 0",
			"clamp(48px, 8vw, 96px) 24px": "clamp(48px, 8vw, 96px) 0",
		}
		for before, after in forms.items():
			blocks = [legacy_section()]
			blocks[0]["baseStyles"]["padding"] = before
			self.rewrite(blocks)
			self.assertEqual(blocks[0]["baseStyles"]["padding"], after, before)

	def test_a_section_with_separate_side_paddings_loses_them_too(self):
		blocks = [legacy_section()]
		blocks[0]["baseStyles"] = {"paddingTop": "96px", "paddingLeft": "24px", "paddingRight": "24px"}
		self.rewrite(blocks)
		self.assertEqual(blocks[0]["baseStyles"]["paddingLeft"], "0")
		self.assertEqual(blocks[0]["baseStyles"]["paddingRight"], "0")
		self.assertEqual(blocks[0]["baseStyles"]["paddingTop"], "96px")

	def test_a_second_run_changes_nothing(self):
		blocks = [legacy_section()]
		self.rewrite(blocks)
		once = copy.deepcopy(blocks)
		self.assertEqual(self.rewrite(blocks), 0)
		self.assertEqual(blocks, once)

	def test_a_section_that_holds_other_content_keeps_its_padding_and_its_container(self):
		blocks = [legacy_section()]
		blocks[0]["children"].insert(0, {"element": "h2", "baseStyles": {"fontSize": "32px"}})
		before = copy.deepcopy(blocks)
		# taking the side padding off would push the heading to the edge of the page
		self.assertEqual(self.rewrite(blocks), 0)
		self.assertEqual(blocks, before)

	def test_a_block_already_on_the_grid_is_left_alone(self):
		blocks = [legacy_section()]
		blocks[0]["children"][0]["baseStyles"] = {
			"maxWidth": "var(--gf-container)",
			"paddingLeft": "var(--gf-gutter)",
			"paddingRight": "var(--gf-gutter)",
			"width": "100%",
		}
		before = copy.deepcopy(blocks)
		self.assertEqual(self.rewrite(blocks), 0)
		self.assertEqual(blocks, before)

	def test_only_the_sites_own_container_width_counts(self):
		blocks = [legacy_section()]
		before = copy.deepcopy(blocks)
		# the site's grid is 1440 wide: a 1200 block is somebody's own choice, not the container
		self.assertEqual(
			self.rewrite(blocks, {"container": "1440px", "gutter": "48px", "gutter-phone": "24px"}), 0
		)
		self.assertEqual(blocks, before)
		# and a text measure is never a container
		self.assertEqual(blocks[0]["children"][0]["children"][0]["baseStyles"]["maxWidth"], "680px")

	def test_a_container_that_pads_itself_is_left_alone(self):
		blocks = [legacy_section()]
		blocks[0]["children"][0]["baseStyles"]["padding"] = "0 48px"
		before = copy.deepcopy(blocks)
		self.assertEqual(self.rewrite(blocks), 0)
		self.assertEqual(blocks, before)

	def test_a_container_without_full_width_is_left_alone(self):
		blocks = [legacy_section()]
		del blocks[0]["children"][0]["baseStyles"]["width"]
		before = copy.deepcopy(blocks)
		self.assertEqual(self.rewrite(blocks), 0)
		self.assertEqual(blocks, before)

	def test_every_section_of_a_page_is_aligned_and_the_count_is_the_containers(self):
		blocks = [{"element": "body", "children": [legacy_section(), legacy_section(), legacy_section()]}]
		self.assertEqual(self.rewrite(blocks), 3)
		text = json.dumps(blocks)
		self.assertNotIn("1200px", text.replace("680px", ""))

	def test_a_site_without_grid_tokens_is_not_touched(self):
		blocks = [legacy_section()]
		before = copy.deepcopy(blocks)
		self.assertEqual(self.rewrite(blocks, {}), 0)
		self.assertEqual(blocks, before)

	def test_the_pass_is_a_patch_of_every_update(self):
		patches = (ROOT / "patches.txt").read_text()
		self.assertIn("builder.builder.patches.align_pages_to_the_site_grid", patches)
		module = ROOT / "builder/patches/align_pages_to_the_site_grid.py"
		self.assertTrue(module.exists(), "the patch file is missing: bench migrate would die on it")
		self.assertIn("def execute()", module.read_text())


if __name__ == "__main__":
	unittest.main()
