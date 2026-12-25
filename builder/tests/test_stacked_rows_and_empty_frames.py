# //// Neoffice — added file (no upstream equivalent): two layout passes of site_ai/nora/layout.py.
"""On a phone, what stood side by side keeps apart once stacked; a round frame left empty is not on the page. Nothing written, no model."""

import unittest

from builder.site_ai.nora.layout import drop_empty_frames, stacked_children_keep_a_gap


def row(*children, base=None, phone=None):
	return {
		"element": "div",
		"baseStyles": {"display": "grid", "gridTemplateColumns": "repeat(12, minmax(0, 1fr))", "columnGap": "24px", **(base or {})},
		"mobileStyles": {"gridTemplateColumns": "minmax(0, 1fr)", **(phone or {})},
		"children": list(children),
	}


def text(**styles):
	return {"element": "p", "innerHTML": "Words", "baseStyles": {"margin": 0, **styles}}


class TestStackedChildrenKeepAGap(unittest.TestCase):
	def test_a_button_under_its_text_takes_the_gap_of_the_columns(self):
		grid = row(text(), {"element": "a", "innerHTML": "See", "baseStyles": {"gridColumn": "9 / span 4"}})
		self.assertEqual(stacked_children_keep_a_gap([grid]), 1)
		self.assertEqual(grid["mobileStyles"], {"gridTemplateColumns": "minmax(0, 1fr)", "rowGap": "24px"})
		self.assertNotIn("rowGap", grid["baseStyles"])
		self.assertEqual(stacked_children_keep_a_gap([grid]), 0)

	def test_a_grid_that_has_a_gap_or_stays_in_columns_is_left_alone(self):
		for grid in (
			row(text(), text(), base={"gap": "32px"}),
			row(text(), text(), phone={"rowGap": "0"}),
			row(text(), text(), phone={"gridTemplateColumns": "1fr 1fr"}),
			row(text()),
		):
			self.assertEqual(stacked_children_keep_a_gap([grid]), 0, grid)

	def test_children_that_keep_their_own_margin_are_left_alone(self):
		self.assertEqual(stacked_children_keep_a_gap([row(text(margin="0 0 2rem"), text())]), 0)
		self.assertEqual(stacked_children_keep_a_gap([row(text(), text(marginTop="16px"))]), 0)
		# one neighbour with air, the next without: the gap is needed
		self.assertEqual(stacked_children_keep_a_gap([row(text(margin="0 0 2rem"), text(), text())]), 1)

	def test_a_decoration_laid_over_the_row_is_no_neighbour(self):
		self.assertEqual(stacked_children_keep_a_gap([row(text(), {"element": "div", "baseStyles": {"position": "absolute"}})]), 0)


def frame(*children, **styles):
	return {"element": "div", "baseStyles": {"border": "8px solid #fc0", "borderRadius": "50%", "width": "64px", "height": "64px", **styles}, "children": list(children)}


class TestAnEmptyFrameIsNotOnThePage(unittest.TestCase):
	def kept(self, block):
		section = {"element": "section", "children": [block, text()]}
		return drop_empty_frames([section]), len(section["children"])

	def test_an_empty_ring_goes_and_one_that_holds_a_coloured_box_too(self):
		self.assertEqual(self.kept(frame()), (1, 1))
		self.assertEqual(self.kept(frame({"element": "div", "baseStyles": {"backgroundColor": "red"}})), (1, 1))

	def test_a_frame_with_a_photo_a_sign_or_a_background_picture_stays(self):
		for block in (
			frame({"element": "img", "attributes": {"src": "/files/a.jpg"}}),
			frame({"element": "span", "innerHTML": "★"}),
			frame({"element": "div", "innerHTML": "<svg></svg>"}),
			frame(backgroundImage="url(/files/a.jpg)"),
			frame({"element": "div", "dynamicValues": [{"key": "photo"}]}),
		):
			self.assertEqual(self.kept(block), (0, 2), block)

	def test_an_ornament_stays(self):
		for block in (frame(border="none"), frame(position="absolute"), frame(width="12px", height="12px"), frame(height="200px"), frame(borderRadius="8px")):
			self.assertEqual(self.kept(block), (0, 2), block)
