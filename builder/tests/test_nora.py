# //// Neoffice — added file (no upstream equivalent): tests of the site playbook helpers.
"""The pure parts of builder/site_ai/nora: page normalisation, token prefixes, the
layout choice, the page brief, the text-card parser and the capability rules. No
model is called; frappe is only needed for the capability and managed-model
helpers (site_config)."""

import unittest
from unittest.mock import patch

import frappe

from builder.site_ai.capabilities import MANAGED_DISABLED_TOOLS, disabled_tools
from builder.site_ai.nora.adopt import rewrite_blocks
from builder.site_ai.nora.cards import parse_card
from builder.site_ai.nora.contrast import NAMED, accent_shade, contrast, palette_roles, parse_color, repair_contrast
from builder.site_ai.nora.site_builder import (
	_color,
	available_includes,
	choose_layout_system,
	normalise_pages,
	page_brief_text,
	placeholder_photos,
	token_prefix,
)


class FakeBrief:
	design_concept = "Editorial workshop"
	signature_element = "Oversized numerals"
	site_tone = "professional"
	hero_style = "split"
	heading_font = "Raleway"
	body_font = "Source Sans 3"
	border_radius_style = "subtle"
	cta_shape = "Rounded"
	button_hover = "Darken"
	motion_style = "Calm"


class TestPages(unittest.TestCase):
	def test_known_titles_get_their_route_and_type(self):
		pages = normalise_pages(["Accueil", "À propos", "Prestations", "Contact", "FAQ", "Boutique"], "vitrine")
		self.assertEqual([p["route"] for p in pages], ["home", "about", "services", "contact", "faq", "shop"])
		self.assertEqual(pages[0]["type"], "accueil")
		self.assertEqual(pages[2]["type"], "services")

	# //// Neoffice — renamed and reworded to match the new behaviour: every page but home now keeps the model's proposed route (7d215ff3 "test(nora): only the home keeps its canonical route over the model's proposal")
	def test_the_home_keeps_its_canonical_route_the_others_their_proposal(self):
		pages = normalise_pages([{"title": "Accueil", "route": "accueil"}, {"title": "Contact", "route": "nous-contacter"}, {"title": "Nos ateliers", "route": "ateliers"}], "vitrine")
		# //// Neoffice — expectation updated: routes now honour the model's proposal for every page except home (2d78d71d "fix(nora): includes written as offered, routes honoured but home, and the build's routes stated as final")
		self.assertEqual([p["route"] for p in pages], ["home", "nous-contacter", "ateliers"])

	def test_home_comes_first_whatever_the_order(self):
		pages = normalise_pages(["Contact", "Accueil"], "vitrine")
		self.assertEqual(pages[0]["route"], "home")

	def test_unknown_title_is_slugged_and_generic(self):
		(page,) = normalise_pages([{"title": "Nos ateliers créatifs"}], "vitrine")
		self.assertEqual(page["route"], "nos-ateliers-creatifs")
		self.assertEqual(page["type"], "generic")

	def test_duplicate_routes_collapse(self):
		pages = normalise_pages(["Accueil", "Home", "Contact"], "vitrine")
		self.assertEqual(len(pages), 2)

	def test_empty_list_falls_back_to_the_site_type_defaults(self):
		pages = normalise_pages([], "vitrine")
		self.assertTrue(pages and pages[0]["route"] == "home")


class TestTokens(unittest.TestCase):
	def test_prefix_is_the_initials_or_the_first_word(self):
		self.assertEqual(token_prefix("Torrent Lake Apparel"), "tla")
		self.assertEqual(token_prefix("The 5 Beacons"), "t5b")
		self.assertEqual(token_prefix("Fromagerie"), "fromager")

	def test_colour_values_are_literal_or_the_fallback(self):
		self.assertEqual(_color("var(--muted-color)", "#123456", fallback="#000"), "#123456")
		self.assertEqual(_color("", None, fallback="#1a1a1a"), "#1a1a1a")
		self.assertEqual(_color("rgba(0,0,0,0.5)", fallback="#000"), "rgba(0,0,0,0.5)")


class TestLayout(unittest.TestCase):
	def test_direction_words_pick_the_system(self):
		self.assertEqual(choose_layout_system("Poster affirmé", FakeBrief()), "poster-brutalist")
		self.assertEqual(choose_layout_system("grille éditoriale", FakeBrief()), "editorial-grid")

	def test_tone_decides_without_a_direction(self):
		self.assertEqual(choose_layout_system("", FakeBrief()), "editorial-grid")


class TestPageBrief(unittest.TestCase):
	def test_brief_carries_handles_photos_and_rules(self):
		site = {"site_name": "Atelier Lumen", "activity": "Menuiserie", "differentiators": "Bois suisse"}
		handles = {k: f"var(--al-{k})" for k in ("primary", "secondary", "background", "text", "font-heading", "font-body")}
		page = {"title": "Contact", "route": "contact", "type": "contact"}
		photos = placeholder_photos(page, "Menuiserie sur mesure")
		palette = {"al-primary": "#3B2B20", "al-secondary": "#B08548", "al-background": "#FBF7F2", "al-text": "#1a1a1a"}
		text = page_brief_text(site, FakeBrief(), page, handles, "", "editorial-grid", "French", photos, ("Contactez-nous", "/contact"), palette=palette)
		self.assertIn("var(--al-primary)", text)
		self.assertIn("CONTRAST:", text)
		self.assertIn("var(--al-background) = #FBF7F2 (LIGHT", text)
		self.assertIn("var(--al-primary) = #3B2B20 (DARK", text)
		self.assertIn("INTERIOR page", text)
		self.assertIn("placehold.co", text)
		self.assertIn("no header, navigation or footer", text)
		self.assertIn("u-btn", text)
		self.assertIn("'Atelier Lumen'", text)

	def test_the_contact_page_learns_its_includes(self):
		site = {"site_name": "X", "activity": "Y"}
		handles = {k: "var(--x)" for k in ("primary", "secondary", "background", "text", "font-heading", "font-body")}
		text = page_brief_text(site, FakeBrief(), {"title": "Contact", "route": "contact", "type": "contact"}, handles, "", "bento", "French", [], ("CTA", "/"))
		# //// Neoffice — the frozen INCLUDES list became the COMPONENTS catalogue (2026-09-15)
		self.assertIn("COMPONENTS", text)
		self.assertIn("builder/templates/includes/contact_form.html", text)
		self.assertIn("`text` of its own plain div block", text)
		self.assertTrue(all(c.tag().startswith("{%") for c in available_includes("contact")))
		# //// Neoffice — an ordinary page is offered what books, and nothing else (2026-12-25: a page that sells one thing takes its booking)
		self.assertTrue(all(c.books for c in available_includes("generic")))
		# the contact form is an order, not an option: the model wrote its own inert <form>
		self.assertIn("COMPONENTS REQUIRED", text)
		self.assertIn("the include IS the working block", text)
		self.assertIn("Never write a <form> of your own beside it", text)
		about = page_brief_text(site, FakeBrief(), {"title": "À propos", "route": "about", "type": "about"}, handles, "", "bento", "French", [], ("CTA", "/"))
		self.assertNotIn("COMPONENTS REQUIRED", about)

	# //// Neoffice — added test (2026-09-15): the pages already written are looked at, and what the
	# //// reviewer saw travels to the next page's brief (build_site's page loop).
	def test_the_next_page_is_told_what_the_reviewer_saw(self):
		site = {"site_name": "X", "activity": "Y", "seen_before": ["Home: the title sits on a busy part of the photograph"]}
		handles = {k: "var(--x)" for k in ("primary", "secondary", "background", "text", "font-heading", "font-body")}
		page = {"title": "About", "route": "about", "type": "about"}
		text = page_brief_text(site, FakeBrief(), page, handles, "", "bento", "English", [], ("CTA", "/"))
		self.assertIn("SEEN BY THE REVIEWER", text)
		self.assertIn("the title sits on a busy part of the photograph", text)
		# nothing seen yet: no such section
		self.assertNotIn("SEEN BY THE REVIEWER", page_brief_text({"site_name": "X", "activity": "Y"}, FakeBrief(), page, handles, "", "bento", "English", [], ("CTA", "/")))

	# //// Neoffice — added test (2026-09-29): the brands are named, never counted. A brands page opened
	# //// on "Nine brands, one shelf" and its client asked for it to go: the roster changes too fast.
	def test_the_brands_are_named_and_never_counted(self):
		site = {"site_name": "X", "activity": "Y", "brands": ["Northwind", "Copper Fern"]}
		handles = {k: "var(--x)" for k in ("primary", "secondary", "background", "text", "font-heading", "font-body")}
		page = {"title": "Brands", "route": "brands", "type": "brands"}
		text = page_brief_text(site, FakeBrief(), page, handles, "", "bento", "English", [], ("CTA", "/"))
		self.assertIn("Northwind, Copper Fern", text)
		self.assertIn("Never count them in a headline or a sentence", text)
		# no brands given: no such rule, nothing to count
		plain = page_brief_text({"site_name": "X", "activity": "Y"}, FakeBrief(), page, handles, "", "bento", "English", [], ("CTA", "/"))
		self.assertNotIn("Never count them", plain)

	def test_known_pages_keep_their_canonical_type(self):
		pages = normalise_pages([{"title": "Contact", "type": "form"}, {"title": "Accueil", "route": "accueil", "type": "landing"}], "vitrine")
		self.assertEqual([(p["route"], p["type"]) for p in pages], [("home", "accueil"), ("contact", "contact")])

	def test_home_page_opens_with_the_hero(self):
		site = {"site_name": "X", "activity": "Y"}
		handles = {k: "var(--x)" for k in ("primary", "secondary", "background", "text", "font-heading", "font-body")}
		text = page_brief_text(site, FakeBrief(), {"title": "Accueil", "route": "home", "type": "accueil"}, handles, "", "bento", "French", [], ("CTA", "/"))
		self.assertIn("HOME page", text)


class TestTextCards(unittest.TestCase):
	def test_a_one_line_multi_choices_card(self):
		spec = parse_card("Quelles pages ? [choices multi: Accueil, Contact, FAQ] [buttons: Continue]")
		self.assertEqual(spec["text"], "Quelles pages ?")
		choices = spec["ui"][0]
		self.assertEqual(choices["kind"], "choices")
		self.assertTrue(choices["multi"])
		self.assertEqual([o["label"] for o in choices["options"]], ["Accueil", "Contact", "FAQ"])
		self.assertEqual(spec["ui"][-1]["kind"], "actions")

	def test_palettes_keep_their_colours_and_buttons_split(self):
		text = (
			"Couleurs.\n[choices: \n- Noyer: chaleureux\n  [colors: #3B2B20, #B08548]\n- Ardoise: sobre\n  [colors: #31413A, #A98A5B]]\n"
			"[color_input: Ou vos couleurs\n- Primaire: dominante, #3B2B20\n- Secondaire: accents, #B08548]\n[buttons: Créer le site / Modifier]"
		)
		spec = parse_card(text)
		self.assertEqual(spec["ui"][0]["options"][0]["colors"], ["#3B2B20", "#B08548"])
		self.assertEqual(spec["ui"][1]["kind"], "color_input")
		self.assertEqual([b["label"] for b in spec["ui"][-1]["buttons"]], ["Créer le site", "Modifier"])

	def test_a_recap_with_heading_and_list(self):
		spec = parse_card("Récap :\n[heading: Atelier]\n[list:\n- Pages : Accueil\n- Couleurs : #000]\n[buttons: Créer le site, Modifier]")
		self.assertEqual([el["kind"] for el in spec["ui"]], ["heading", "list", "actions"])

	def test_an_options_line_is_a_list_not_one_option(self):
		spec = parse_card("Which site?\n[choices: Site\n- options: Site principal, Nora Test, Nora Test 3]\n[buttons: Build the site]")
		self.assertEqual([o["label"] for o in spec["ui"][0]["options"]], ["Site principal", "Nora Test", "Nora Test 3"])
		self.assertEqual(spec["ui"][0].get("label"), "Site")
		spec = parse_card("Pages?\n[choices multi: Pages\nAccueil, Contact, FAQ]")
		self.assertEqual([o["label"] for o in spec["ui"][0]["options"]], ["Accueil", "Contact", "FAQ"])

	def test_a_head_written_as_tool_arguments_sets_label_and_multi(self):
		spec = parse_card("Pages ?\n[choices: label: Pages; multi: true\n- Accueil — la vitrine\n- Contact — le formulaire]\n[buttons: Continuer]")
		group = spec["ui"][0]
		self.assertEqual(group.get("label"), "Pages")
		self.assertTrue(group.get("multi"))
		self.assertEqual([o["label"] for o in group["options"]], ["Accueil", "Contact"])
		spec = parse_card("Couleurs\n[choices: Palette, single-select\n- Lilas doux: violet #9B7CB6\n- Jardin: rose #E8B4B8]")
		self.assertEqual(spec["ui"][0].get("label"), "Palette")
		self.assertFalse(spec["ui"][0].get("multi"))

	def test_plain_prose_is_not_a_card(self):
		self.assertIsNone(parse_card("Le site est créé. Il comprend cinq pages."))
		self.assertIsNone(parse_card(""))

	def test_a_card_without_any_control_is_not_materialised(self):
		self.assertIsNone(parse_card("Voici :\n[heading: Titre]\n[list:\n- a]"))


class TestCapabilities(unittest.TestCase):
	def test_managed_instance_drops_the_schema_tools(self):
		with patch.dict(frappe.local.conf, {"ai_managed": 1, "nora_disabled_tools": None}):
			self.assertEqual(disabled_tools(), list(MANAGED_DISABLED_TOOLS))

	def test_self_hosted_keeps_everything(self):
		with patch.dict(frappe.local.conf, {"ai_managed": 0, "nora_disabled_tools": None}):
			self.assertEqual(disabled_tools(), [])

	def test_site_config_overrides_the_list(self):
		with patch.dict(frappe.local.conf, {"ai_managed": 1, "nora_disabled_tools": "run_python, seed_sample_data"}):
			self.assertEqual(disabled_tools(), ["run_python", "seed_sample_data"])
		with patch.dict(frappe.local.conf, {"ai_managed": 1, "nora_disabled_tools": []}):
			self.assertEqual(disabled_tools(), [])


PALETTE = {"nt2-primary": "#C68E3F", "nt2-secondary": "#F7F0E3", "nt2-background": "#F7F0E3", "nt2-text": "#1a1a1a"}


class TestContrast(unittest.TestCase):
	def test_colours_parse_including_handles_and_alpha(self):
		self.assertEqual(parse_color("var(--nt2-text)", PALETTE), (26.0, 26.0, 26.0, 1.0))
		self.assertEqual(parse_color("#fff", PALETTE), (255.0, 255.0, 255.0, 1.0))
		self.assertEqual(parse_color("rgba(255,255,255,0.82)", PALETTE)[3], 0.82)
		self.assertEqual(parse_color("var(--unknown, #000)", PALETTE), (0.0, 0.0, 0.0, 1.0))
		self.assertIsNone(parse_color("linear-gradient(#000, #fff)", PALETTE))
		self.assertIsNone(parse_color("url(/files/x.png)", PALETTE))

	def test_the_cream_band_with_white_copy_gets_the_text_handle(self):
		"""The CTA band of neoffice-maintenance #281, as the model wrote it on osiris."""
		band = {"blockName": "cta-section", "baseStyles": {"backgroundColor": "var(--nt2-secondary)"}, "children": [
			{"element": "div", "baseStyles": {"color": "var(--nt2-primary)"}, "innerHTML": "<svg viewBox='0 0 1 1'></svg>"},
			{"element": "h2", "baseStyles": {"color": "#ffffff"}, "innerHTML": "Prêt à goûter le levain ?"},
			{"element": "p", "baseStyles": {"color": "rgba(255,255,255,0.82)"}, "innerHTML": "Passez commande"},
			{"element": "a", "classes": ["u-btn", "u-btn--primary"], "innerHTML": "Contactez-nous"},
		]}
		fixes = repair_contrast([band], PALETTE)
		self.assertEqual(len(fixes), 2)
		self.assertEqual(band["children"][1]["baseStyles"]["color"], "var(--nt2-text)")
		self.assertEqual(band["children"][2]["baseStyles"]["color"], "var(--nt2-text)")
		# the icon keeps its accent colour: no text under it
		self.assertEqual(band["children"][0]["baseStyles"]["color"], "var(--nt2-primary)")
		# the button's colours come from its class, nothing was written on it
		self.assertNotIn("baseStyles", band["children"][3])

	def test_a_dark_band_with_inherited_dark_text_gets_the_light_handle(self):
		dark = {"blockName": "dark-band", "baseStyles": {"backgroundColor": "#1a1a1a"}, "children": [{"element": "h2", "innerHTML": "Titre"}]}
		fixes = repair_contrast([dark], PALETTE)
		self.assertEqual(len(fixes), 1)
		self.assertEqual(dark["baseStyles"]["color"], "var(--nt2-background)")

	def test_photos_and_gradients_are_left_alone(self):
		over = {"classes": ["u-over-image"], "children": [{"element": "h2", "baseStyles": {"color": "#fff"}, "innerHTML": "Sur photo"}]}
		grad = {"baseStyles": {"background": "linear-gradient(#000, #fff)"}, "children": [{"element": "p", "baseStyles": {"color": "#fff"}, "innerHTML": "x"}]}
		img = {"baseStyles": {"background": "url(/files/hero.png) center/cover"}, "children": [{"element": "p", "baseStyles": {"color": "#fff"}, "innerHTML": "x"}]}
		self.assertEqual(repair_contrast([over, grad, img], PALETTE), [])
		self.assertEqual(over["children"][0]["baseStyles"]["color"], "#fff")

	def test_readable_text_is_untouched(self):
		ok = {"baseStyles": {"backgroundColor": "var(--nt2-primary)"}, "children": [{"element": "h2", "baseStyles": {"color": "var(--nt2-text)"}, "innerHTML": "Titre"}]}
		self.assertEqual(repair_contrast([ok], PALETTE), [])

	def test_palette_roles_read_the_luminance(self):
		roles = palette_roles(PALETTE)
		self.assertIn("var(--nt2-secondary) = #F7F0E3 (LIGHT", roles)
		self.assertIn("var(--nt2-text) = #1a1a1a (DARK", roles)
		self.assertIn("var(--nt2-primary) = #C68E3F (MID", roles)
		self.assertLess(contrast(parse_color("#C68E3F", PALETTE), NAMED["white"]), 3.0)

	def test_an_accent_kicker_is_deepened_not_flattened(self):
		kicker = {"element": "span", "blockName": "kicker", "baseStyles": {"color": "var(--nt2-primary)"}, "innerHTML": "BOULANGERIE ARTISANALE"}
		band = {"baseStyles": {"backgroundColor": "var(--nt2-background)"}, "children": [kicker]}
		fixes = repair_contrast([band], PALETTE)
		self.assertEqual(len(fixes), 1)
		self.assertTrue(kicker["baseStyles"]["color"].startswith("color-mix(in srgb, var(--nt2-primary) "), kicker["baseStyles"]["color"])
		self.assertIn("black)", kicker["baseStyles"]["color"])
		shade = accent_shade("var(--nt2-primary)", parse_color("#C68E3F", PALETTE), parse_color("#F7F0E3", PALETTE))
		self.assertIsNotNone(shade)
		self.assertGreaterEqual(contrast(shade[1], parse_color("#F7F0E3", PALETTE)), 3.0)

	def test_white_on_cream_is_not_an_accent_case(self):
		h2 = {"element": "h2", "baseStyles": {"color": "#ffffff"}, "innerHTML": "Titre"}
		band = {"baseStyles": {"backgroundColor": "var(--nt2-secondary)"}, "children": [h2]}
		repair_contrast([band], PALETTE)
		self.assertEqual(h2["baseStyles"]["color"], "var(--nt2-text)")

	def test_copy_over_a_positioned_photo_is_left_alone(self):
		"""The proof section of Boulangerie Solstice: an absolute cover image, a gradient
		overlay, then white numbers. The section itself inherits the cream page."""
		numbers = {"element": "h3", "baseStyles": {"color": "#ffffff"}, "innerHTML": "12h"}
		section = {"blockName": "proof-section", "baseStyles": {"position": "relative"}, "children": [
			# //// Neoffice — the photograph has a file (2026-10-19): an img with no src at all paints
			# //// nothing, and copy over it is judged on the colour behind it (TestCopyOverAPlainSlot)
			{"element": "img", "classes": ["u-media"], "attributes": {"src": "/files/proof.jpg"}, "baseStyles": {"position": "absolute", "inset": "0", "objectFit": "cover"}},
			{"element": "div", "baseStyles": {"position": "absolute", "inset": "0", "backgroundImage": "linear-gradient(180deg, rgba(15,15,15,0.45), rgba(15,15,15,0.65))"}},
			{"element": "div", "baseStyles": {"position": "relative"}, "children": [numbers]},
		]}
		self.assertEqual(repair_contrast([section], PALETTE), [])
		self.assertEqual(numbers["baseStyles"]["color"], "#ffffff")

	def test_a_card_on_a_dark_site_is_judged_on_its_dark_face(self):
		"""An address in dark ink sat in a card that the theme paints in the site's dark
		background colour, inside a light band: judged against white, it passed."""
		dark_site = {"dk-primary": "#e578d1", "dk-secondary": "#f5f5f5", "dk-background": "#1b1f24", "dk-text": "#f5f5f5"}
		address = {"element": "p", "baseStyles": {"color": "rgba(0,0,0,0.72)"}, "innerHTML": "Route de la Gare 1, 1000 Lausanne"}
		band = {"baseStyles": {"backgroundColor": "#fefefe"}, "children": [{"classes": ["u-card", "u-card--flat"], "children": [address]}]}
		self.assertTrue(repair_contrast([band], dark_site))
		self.assertGreaterEqual(contrast(parse_color(address["baseStyles"]["color"], dark_site), parse_color("#1b1f24", dark_site)), 4.5)
		# on a light site the same card is light, and dark ink reads
		light = {"element": "p", "baseStyles": {"color": "#1a1a1a"}, "innerHTML": "Route de la Gare 1"}
		self.assertEqual(repair_contrast([{"children": [{"classes": ["u-card"], "children": [light]}]}], PALETTE), [])


QV = {"qv-primary": "#5b2a4a", "qv-secondary": "#f0d3e0", "qv-background": "#faf6f0", "qv-text": "#1a1a1a"}
ALL_PALE = {"qv-primary": "#f0d3e0", "qv-secondary": "#f7f0e3", "qv-background": "#faf6f0", "qv-text": "#e8e0d8"}


class TestCopyOverAPlainSlot(unittest.TestCase):
	"""Copy written for a photograph reads on the block that stands in for it (contrast.py,
	placeholders.py). With image generation off every photo slot is a plain block, or no picture at
	all: a florist's shop page was refused for a feature card whose cream and white copy sat on a
	pale pink ground, 1.2 to 1.3:1 (neoffice-maintenance #1723)."""

	@staticmethod
	def feature(picture, copy=None, band="#f5e6eb"):
		"""A feature card as a weaker model writes it: a picture, a gradient laid over it, and the copy
		in light inks, for the photograph that was meant to be there, on a pale band."""
		copy = copy or [
			{"element": "span", "baseStyles": {"color": "var(--qv-secondary)"}, "innerHTML": "Hiver"},
			{"element": "h3", "baseStyles": {"color": "var(--qv-background)"}, "innerHTML": "Bouquet de décembre"},
			{"element": "p", "baseStyles": {"color": "rgba(255,255,255,0.85)"}, "innerHTML": "Poinsettias et houx"},
		]
		frame = {"element": "div", "blockName": "feature", "baseStyles": {"position": "relative", "overflow": "hidden"}, "children": [
			picture,
			{"element": "div", "baseStyles": {"position": "absolute", "inset": "0", "backgroundImage": "linear-gradient(180deg, rgba(26,26,26,0) 30%, rgba(26,26,26,0.72))"}},
			{"element": "div", "blockName": "feature-copy", "baseStyles": {"position": "absolute", "bottom": "0", "left": "0"}, "children": copy},
		]}
		return {"element": "section", "baseStyles": {"backgroundColor": band}, "children": [frame]}, frame, copy

	@staticmethod
	def empty_picture():
		# the shape of the refused page: an img the writer left without a src
		return {"element": "img", "baseStyles": {"display": "block", "height": "100%", "objectFit": "cover", "width": "100%"}}

	@staticmethod
	def slot(url="https://placehold.co/1200x600/e5e7eb/9ca3af/png?text=Hiver"):
		return {"element": "img", "attributes": {"src": url}, "baseStyles": {"position": "absolute", "inset": "0", "objectFit": "cover", "width": "100%", "height": "100%"}}

	def assert_reads(self, copy, ground, palette, ratio=4.5):
		from builder.site_ai.nora.contrast import composite

		for block in copy:
			ink = parse_color(block["baseStyles"]["color"], palette)
			self.assertGreaterEqual(contrast(composite(ink, ground) if ink[3] < 1 else ink, ground), ratio, block["innerHTML"])

	def test_copy_over_a_picture_with_no_file_gets_a_dark_brand_block(self):
		band, frame, copy = self.feature(self.empty_picture())
		fixes = repair_contrast([band], QV)
		self.assertTrue(fixes)
		self.assertEqual(frame["baseStyles"]["backgroundColor"], "var(--qv-primary)")
		self.assert_reads(copy, parse_color("var(--qv-primary)", QV), QV)
		# written for a dark ground, the copy keeps the inks it was written in
		self.assertEqual(copy[1]["baseStyles"]["color"], "var(--qv-background)")
		# and a second look finds nothing left to repair
		self.assertEqual(repair_contrast([band], QV), [])

	def test_an_img_with_no_src_holds_its_place_as_a_plain_block(self):
		from builder.site_ai.nora.placeholders import neutral_empty_slots, neutral_paint

		empty = self.empty_picture()
		bound = {"element": "img", "dynamicValues": [{"key": "photo", "property": "src", "type": "key"}]}
		responsive = {"element": "img", "attributes": {"srcset": "/files/a.jpg 1x"}}
		skeleton = {"referenceBlockId": "b1", "isChildOfComponent": "c1"}
		self.assertEqual(neutral_empty_slots([{"element": "section", "children": [empty, bound, responsive, skeleton]}], QV, "qv"), 1)
		self.assertEqual(neutral_paint(empty["attributes"]["src"])[:2], (1200, 600))
		self.assertNotIn("attributes", bound)
		self.assertNotIn("src", responsive["attributes"])
		self.assertNotIn("attributes", skeleton)

	def test_the_placeholder_pass_leaves_an_empty_img_to_the_build(self):
		from builder.site_ai.nora.placeholders import neutral_placeholders

		empty = self.empty_picture()
		self.assertEqual(neutral_placeholders([{"element": "section", "children": [empty]}], QV, "qv"), 0)
		self.assertNotIn("attributes", empty)

	def test_a_page_with_an_empty_img_and_no_placeholder_is_rendered_as_it_is(self):
		"""A hand-built page may carry an img whose picture is not chosen yet: showing a pale
		rectangle there is not the render's to decide."""
		from builder.site_ai.nora.placeholders import neutral_for_render

		band, _frame, _copy = self.feature(self.empty_picture())
		stored = [band]
		with patch("builder.site_ai.nora.buttons._render_palette", return_value={**QV, "primary": "#111111"}):
			self.assertIs(neutral_for_render(stored), stored)
		self.assertNotIn("attributes", band["children"][0]["children"][0])

	def test_a_feature_card_with_no_photograph_comes_out_dark_and_with_a_body(self):
		"""The shape of the refused shop page, through the passes the build runs in this order."""
		from builder.site_ai.nora.placeholders import neutral_empty_slots, neutral_paint, neutral_placeholders

		picture = self.empty_picture()
		band, frame, copy = self.feature(picture)
		neutral_placeholders([band], QV, "qv")
		neutral_empty_slots([band], QV, "qv")
		repair_contrast([band], QV)
		# the card has a picture again, so a height of its own, drawn in the dark token the copy reads on
		self.assertEqual(neutral_paint(picture["attributes"]["src"])[2:4], ("#5b2a4a", None))
		self.assertEqual(frame["baseStyles"]["backgroundColor"], "var(--qv-primary)")
		self.assertEqual(copy[1]["baseStyles"]["color"], "var(--qv-background)")
		self.assertEqual(repair_contrast([band], QV), [])

	def test_an_empty_img_gets_its_plain_block_with_images_on_too(self):
		from builder.site_ai.nora.placeholders import neutral_empty_slots, neutral_paint

		empty, waiting = self.empty_picture(), self.slot()
		self.assertEqual(neutral_empty_slots([{"element": "section", "children": [empty, waiting]}], QV, "qv"), 1)
		self.assertEqual(neutral_paint(empty["attributes"]["src"])[:2], (1200, 600))
		# a slot waiting for the image job is not an empty one
		self.assertIn("placehold.co", waiting["attributes"]["src"])

	def test_a_page_being_rendered_only_gets_its_plain_slot_darkened(self):
		from builder.site_ai.nora.contrast import darken_plain_slots
		from builder.site_ai.nora.placeholders import neutral_paint, neutral_placeholders

		picture = self.slot()
		band, _frame, _copy = self.feature(picture)
		elsewhere = {"element": "p", "baseStyles": {"color": "#ffffff"}, "innerHTML": "Ailleurs"}
		band["children"].append(elsewhere)
		neutral_placeholders([band], QV, "qv")
		self.assertEqual(len(darken_plain_slots([band], QV)), 1)
		self.assertEqual(neutral_paint(picture["attributes"]["src"])[2], "#5b2a4a")
		# nothing else of a page that is only being shown is rewritten
		self.assertEqual(elsewhere["baseStyles"]["color"], "#ffffff")

	def test_the_tokens_of_a_page_are_those_of_its_own_site(self):
		from builder.site_ai.nora.contrast import page_tokens

		render = {"primary": "#111111", "qv-primary": "#5b2a4a", "qv-text": "#1a1a1a", "ot-primary": "#000000", "ot-text": "#ffffff"}
		self.assertEqual(page_tokens('[{"baseStyles": {"color": "var(--qv-text)"}}]', render), {"qv-primary": "#5b2a4a", "qv-text": "#1a1a1a"})
		self.assertEqual(page_tokens('[{"baseStyles": {"color": "red"}}]', render), {})

	def test_a_page_waiting_for_its_photos_is_rendered_with_a_dark_stand_in(self):
		import json

		from builder.site_ai.nora.placeholders import neutral_for_render, neutral_paint

		band, _frame, _copy = self.feature(self.slot())
		stored = json.dumps([band])
		with patch("builder.site_ai.nora.buttons._render_palette", return_value={**QV, "primary": "#111111", "ot-primary": "#000000"}):
			rendered = neutral_for_render(stored)
		frame = rendered[0]["children"][0]
		self.assertEqual(neutral_paint(frame["children"][0]["attributes"]["src"])[2], "#5b2a4a")
		self.assertEqual(frame["baseStyles"]["backgroundColor"], "var(--qv-primary)")
		# the stored page keeps its slot for the image job
		self.assertIn("placehold.co", stored)

	def test_a_neutral_block_under_light_copy_is_redrawn_in_the_dark_token(self):
		from builder.site_ai.nora.placeholders import neutral_paint, neutral_placeholders

		picture = self.slot()
		band, frame, _copy = self.feature(picture)
		neutral_placeholders([band], QV, "qv")
		self.assertNotEqual(neutral_paint(picture["attributes"]["src"])[2], "#5b2a4a")
		self.assertTrue(repair_contrast([band], QV))
		width, height, base, wash, _opacity = neutral_paint(picture["attributes"]["src"])
		self.assertEqual((width, height, base, wash), (1200, 600, "#5b2a4a", None))
		self.assertEqual(frame["baseStyles"]["backgroundColor"], "var(--qv-primary)")
		self.assertEqual(repair_contrast([band], QV), [])

	def test_a_section_scrimmed_over_a_neutral_block_is_redrawn_in_the_dark_token(self):
		from builder.site_ai.nora.placeholders import neutral_paint, neutral_placeholders

		picture = self.slot("https://placehold.co/1920x1080/e5e7eb/9ca3af/png")
		heading = {"element": "h2", "baseStyles": {"color": "#ffffff"}, "innerHTML": "Nos bouquets"}
		hero = {"element": "section", "classes": ["u-over-image", "u-over-image--bottom"], "baseStyles": {"position": "relative"}, "children": [picture, {"element": "div", "children": [heading]}]}
		neutral_placeholders([hero], QV, "qv")
		self.assertTrue(repair_contrast([hero], QV))
		self.assertEqual(neutral_paint(picture["attributes"]["src"])[2], "#5b2a4a")
		self.assertEqual(heading["baseStyles"]["color"], "#ffffff")

	def test_a_section_whose_own_background_is_a_neutral_block_is_redrawn_dark(self):
		from builder.site_ai.nora.placeholders import neutral_paint, neutral_placeholders

		heading = {"element": "h2", "baseStyles": {"color": "#ffffff"}, "innerHTML": "Nos bouquets"}
		hero = {"element": "section", "baseStyles": {"backgroundImage": "url('https://placehold.co/1920x1080/e5e7eb/9ca3af/png')"}, "children": [heading]}
		neutral_placeholders([hero], QV, "qv")
		self.assertTrue(repair_contrast([hero], QV))
		self.assertEqual(neutral_paint(hero["baseStyles"]["backgroundImage"])[2], "#5b2a4a")
		self.assertEqual(heading["baseStyles"]["color"], "#ffffff")
		self.assertEqual(repair_contrast([hero], QV), [])

	def test_dark_copy_over_a_plain_block_is_left_alone(self):
		from builder.site_ai.nora.placeholders import neutral_placeholders

		picture = self.slot()
		ink = [{"element": "h3", "baseStyles": {"color": "var(--qv-text)"}, "innerHTML": "Bouquet de décembre"}]
		band, frame, _copy = self.feature(picture, copy=ink)
		neutral_placeholders([band], QV, "qv")
		before = picture["attributes"]["src"]
		self.assertEqual(repair_contrast([band], QV), [])
		self.assertEqual(picture["attributes"]["src"], before)
		self.assertNotIn("backgroundColor", frame["baseStyles"])

	def test_a_photograph_that_is_there_or_on_its_way_is_left_alone(self):
		for picture in (
			{"element": "img", "attributes": {"src": "/files/hiver.jpg"}},
			{"element": "img", "dynamicValues": [{"key": "photo", "property": "src", "type": "key"}]},
			# the image job has not drawn it yet: the copy is written for what will be there
			{"element": "img", "attributes": {"src": "https://placehold.co/1200x600/e5e7eb/9ca3af/png"}},
		):
			band, frame, copy = self.feature(picture)
			self.assertEqual(repair_contrast([band], QV), [], picture)
			self.assertEqual(copy[1]["baseStyles"]["color"], "var(--qv-background)")
			self.assertNotIn("backgroundColor", frame["baseStyles"])

	def test_copy_that_is_part_dark_is_flipped_not_put_on_a_dark_block(self):
		copy = [
			{"element": "h3", "baseStyles": {"color": "var(--qv-background)"}, "innerHTML": "Bouquet de décembre"},
			{"element": "p", "baseStyles": {"color": "var(--qv-text)"}, "innerHTML": "Poinsettias et houx"},
		]
		band, frame, copy = self.feature(self.empty_picture(), copy=copy)
		self.assertTrue(repair_contrast([band], QV))
		self.assertNotIn("backgroundColor", frame["baseStyles"])
		self.assertEqual(copy[0]["baseStyles"]["color"], "var(--qv-text)")
		self.assertEqual(copy[1]["baseStyles"]["color"], "var(--qv-text)")

	def test_with_no_dark_token_the_copy_is_flipped(self):
		band, frame, copy = self.feature(self.empty_picture())
		self.assertTrue(repair_contrast([band], ALL_PALE))
		self.assertNotIn("backgroundColor", frame["baseStyles"])
		self.assert_reads(copy, parse_color("#f5e6eb", ALL_PALE), ALL_PALE, ratio=3.0)


class TestBriefHeroColours(unittest.TestCase):
	def test_missing_hero_colours_follow_the_palette(self):
		from builder.site_ai.schemas.design_brief import DesignBrief

		dark = DesignBrief(primary_color="#1a1a1a", secondary_color="#B08548")
		self.assertEqual(dark.hero_background, "#1a1a1a")
		self.assertEqual(dark.hero_text_color, "#ffffff")
		light = DesignBrief(primary_color="#F7F0E3", secondary_color="#C68E3F", body_color="#222222")
		self.assertEqual(light.hero_background, "#F7F0E3")
		self.assertEqual(light.hero_text_color, "#222222")
		kept = DesignBrief(primary_color="#1a1a1a", hero_background="#ffffff", hero_text_color="#333333")
		self.assertEqual((kept.hero_background, kept.hero_text_color), ("#ffffff", "#333333"))

	def test_fonts_named_in_the_concept_replace_a_default(self):
		from builder.site_ai.schemas.design_brief import DesignBrief

		b = DesignBrief(design_concept="Cormorant Garamond supplies the headline voice, while Manrope keeps the body crisp.")
		self.assertEqual((b.heading_font, b.body_font), ("Cormorant Garamond", "Manrope"))
		chosen = DesignBrief(design_concept="Cormorant Garamond for headlines", heading_font="Playfair Display", body_font="Lora")
		self.assertEqual((chosen.heading_font, chosen.body_font), ("Playfair Display", "Lora"))
		plain = DesignBrief(design_concept="A warm, quiet workshop.")
		self.assertEqual((plain.heading_font, plain.body_font), ("Inter", "Inter"))


class TestAdoption(unittest.TestCase):
	PALETTE = {"primary": "#1c3d52", "secondary": "#b0843f", "background": "#ffffff", "text": "#1a1a1a"}
	FONTS = {"font-heading": "Cormorant Garamond", "font-body": "DM Sans"}

	def test_palette_literals_become_handles_with_their_semantics(self):
		blocks = [{"baseStyles": {"backgroundColor": "#1C3D52", "color": "#ffffff", "border": "1px solid #b0843f", "--primary-color": "#1c3d52"},
			"mobileStyles": {"color": "#1a1a1a", "backgroundColor": "#fff"},
			"children": [{"baseStyles": {"color": "#b0843f80", "backgroundImage": "linear-gradient(#1c3d52, #b0843f)"}}]}]
		changed = rewrite_blocks(blocks, "gf", self.PALETTE, self.FONTS)
		self.assertEqual(changed, 7)
		base = blocks[0]["baseStyles"]
		self.assertEqual(base["backgroundColor"], "var(--gf-primary)")
		self.assertEqual(base["color"], "#ffffff")  # white copy on a dark band is not "the background"
		self.assertEqual(base["border"], "1px solid var(--gf-secondary)")
		self.assertEqual(base["--primary-color"], "var(--gf-primary)")
		self.assertEqual(blocks[0]["mobileStyles"], {"color": "var(--gf-text)", "backgroundColor": "var(--gf-background)"})
		child = blocks[0]["children"][0]["baseStyles"]
		self.assertEqual(child["color"], "#b0843f80")  # an alpha shade is not the token
		self.assertEqual(child["backgroundImage"], "linear-gradient(var(--gf-primary), var(--gf-secondary))")

	def test_fonts_become_handles_and_keep_their_fallbacks(self):
		blocks = [{"baseStyles": {"fontFamily": "'DM Sans', sans-serif"}, "children": [{"baseStyles": {"fontFamily": "Cormorant Garamond"}}, {"baseStyles": {"fontFamily": "Cormorant, serif"}}]}]
		self.assertEqual(rewrite_blocks(blocks, "gf", self.PALETTE, self.FONTS), 2)
		self.assertEqual(blocks[0]["baseStyles"]["fontFamily"], "var(--gf-font-body), sans-serif")
		self.assertEqual(blocks[0]["children"][0]["baseStyles"]["fontFamily"], "var(--gf-font-heading)")
		self.assertEqual(blocks[0]["children"][1]["baseStyles"]["fontFamily"], "Cormorant, serif")

	def test_a_rewritten_page_is_stable(self):
		blocks = [{"baseStyles": {"backgroundColor": "#1c3d52", "fontFamily": "DM Sans"}}]
		rewrite_blocks(blocks, "gf", self.PALETTE, self.FONTS)
		self.assertEqual(rewrite_blocks(blocks, "gf", self.PALETTE, self.FONTS), 0)


class TestPageStream(unittest.TestCase):
	"""Liveness of a streamed page: a thinking model's reasoning counts as output."""

	def test_delta_parts_reads_reasoning_before_content(self):
		from types import SimpleNamespace as NS

		from builder.site_ai.nora.site_builder import _delta_parts

		thinking = NS(choices=[NS(delta=NS(content=None, reasoning_content="let me think"))])
		content = NS(choices=[NS(delta=NS(content="el: div", reasoning_content=None))])
		provider = NS(choices=[NS(delta=NS(content=None, provider_specific_fields={"reasoning_content": "hmm"}))])
		empty = NS(choices=[])
		self.assertEqual(_delta_parts(thinking), ("", "let me think"))
		self.assertEqual(_delta_parts(content), ("el: div", ""))
		self.assertEqual(_delta_parts(provider), ("", "hmm"))
		self.assertEqual(_delta_parts(empty), ("", ""))


class TestAccent(unittest.TestCase):
	"""The page's own accent colour joins the design system (accent.py)."""

	palette = {"nt2-primary": "#1E3A5F", "nt2-secondary": "#C9D2DC", "nt2-background": "#ffffff", "nt2-text": "#1a1a1a"}

	def blocks(self):
		return [{"element": "section", "baseStyles": {"backgroundColor": "#1E3A5F", "borderTop": "3px solid #F59E0B"}, "children": [
			{"element": "span", "baseStyles": {"color": "#f59e0b"}, "mobileStyles": {"color": "#F59E0B"}},
			{"element": "p", "baseStyles": {"color": "#777777", "background": "linear-gradient(#f59e0b, #ffffff)", "boxShadow": "0 0 0 #f59e0b33"}},
		]}]

	def test_dominant_accent_ignores_the_palette_and_the_neutrals(self):
		from builder.site_ai.nora.accent import dominant_accent, foreign_colours

		counts = foreign_colours(self.blocks(), self.palette)
		self.assertEqual(dict(counts), {"#f59e0b": 4})
		self.assertEqual(dominant_accent(self.blocks(), self.palette), "#f59e0b")
		self.assertIsNone(dominant_accent([{"baseStyles": {"color": "#f59e0b"}}], self.palette))

	def test_rewrite_hex_folds_every_use_into_the_token_but_the_alpha_form(self):
		from builder.site_ai.nora.accent import rewrite_hex

		blocks = self.blocks()
		edits = rewrite_hex(blocks, {"#f59e0b": "var(--nt2-accent)"})
		self.assertEqual(edits, 4)
		self.assertEqual(blocks[0]["baseStyles"]["borderTop"], "3px solid var(--nt2-accent)")
		span, p = blocks[0]["children"]
		self.assertEqual(span["baseStyles"]["color"], "var(--nt2-accent)")
		self.assertEqual(span["mobileStyles"]["color"], "var(--nt2-accent)")
		self.assertEqual(p["baseStyles"]["background"], "linear-gradient(var(--nt2-accent), #ffffff)")
		self.assertEqual(p["baseStyles"]["boxShadow"], "0 0 0 #f59e0b33")
		self.assertEqual(blocks[0]["baseStyles"]["backgroundColor"], "#1E3A5F")

	def test_the_brief_hands_the_accent_handle_over_once_minted(self):
		site = {"site_name": "X", "activity": "Y"}
		handles = {k: "var(--x)" for k in ("primary", "secondary", "background", "text", "font-heading", "font-body")}
		page = {"title": "Services", "route": "services", "type": "services"}
		self.assertNotIn("ACCENT:", page_brief_text(site, FakeBrief(), page, handles, "", "bento", "French", [], ("CTA", "/")))
		handles["accent"] = "var(--nt2-accent)"
		self.assertIn("ACCENT: var(--nt2-accent)", page_brief_text(site, FakeBrief(), page, handles, "", "bento", "French", [], ("CTA", "/")))


# //// Neoffice ▼▼▼ — added tests (2026-09-16): a question written as plain markdown.
class TestAQuestionWrittenAsABulletList(unittest.TestCase):
	"""The bracketed and brace shapes cards.py already reads are what the models write when they
	half-remember present_ui. This is what they write when they forget it entirely — ordinary
	markdown. Seen live: the page question came as a bullet list the user could not tick, and the
	build stalled until someone typed the answer."""

	PAGES = (
		"Quelles pages veux-tu sur le site ? (plusieurs choix possibles)\n\n"
		"- Accueil — vitrine avec le carrousel de marques\n"
		"- Nos marques — présentation des marques distribuées\n"
		"- Notre offre — pourquoi travailler avec nous\n"
		"- Contact — coordonnées et demande de compte"
	)

	def card(self, text):
		from builder.site_ai.nora.cards import parse_card

		return parse_card(text)

	def test_the_list_the_user_could_not_tick_becomes_a_real_card(self):
		card = self.card(self.PAGES)
		self.assertIsNotNone(card)
		group = card["ui"][0]
		self.assertEqual("choices", group["kind"])
		self.assertEqual(4, len(group["options"]))
		self.assertEqual("Accueil", group["options"][0]["label"])
		self.assertEqual("vitrine avec le carrousel de marques", group["options"][0]["description"])
		self.assertEqual("actions", card["ui"][1]["kind"])

	def test_plusieurs_choix_possibles_makes_it_multi_select(self):
		self.assertTrue(self.card(self.PAGES)["ui"][0]["multi"])
		single = self.PAGES.replace(" (plusieurs choix possibles)", "")
		self.assertFalse(self.card(single)["ui"][0]["multi"])

	def test_a_report_is_not_a_question(self):
		"""Without this the model's own summary would grow a control under it."""
		self.assertIsNone(self.card("Voici ce qui est en place :\n\n- Accueil\n- À propos\n- Contact"))

	def test_a_list_of_routes_is_a_fact_not_an_option(self):
		self.assertIsNone(self.card("Quelles pages existent ?\n\n- Accueil : /\n- À propos : /a-propos\n- Contact : /contact"))

	def test_two_bullets_right_under_a_question_are_a_card(self):
		"""Two answers were left out on purpose (2026-09-16), and a real question of two answers then stayed raw text the person
		could not tap, twice (whose business the site is, 14.11). They count when the question sits right over them."""
		card = self.card("Tu préfères quoi ?\n\n- Clair\n- Foncé")
		self.assertEqual([o["label"] for o in card["ui"][0]["options"]], ["Clair", "Foncé"])
		self.assertIsNone(self.card("Tu préfères quoi ?\nJ'ai noté deux pistes :\n- Clair\n- Foncé"))

	def test_the_bracketed_shape_still_wins(self):
		"""The explicit syntax keeps its own parser: the bullet reader is the last resort."""
		card = self.card("Choisis :\n[choices: Clair, Foncé]\n[buttons: Continuer]")
		self.assertIsNotNone(card)
		self.assertEqual("choices", card["ui"][0]["kind"])


# //// Neoffice ▼▼▼ — added tests (2026-09-16): a decorative mark stays inside its section.
class TestTheMarkStaysInside(unittest.TestCase):
	"""A live About page laid the site's logo as a 560px background layer at 8% opacity with
	right:-112px: a fifth of the glyph was sliced off by the section's overflow:hidden and the
	rest lay across the column. The device is right, the placement is not."""

	MARK = "/files/tla-logo.png"

	def watermark(self, **styles):
		base = {"position": "absolute", "backgroundImage": f'url("{self.MARK}")', "width": "560px", "height": "560px"}
		base.update(styles)
		return {"element": "div", "baseStyles": base}

	def test_a_mark_bleeding_out_of_its_section_is_pulled_back(self):
		from builder.site_ai.nora.layout import settle_bleeding_marks

		block = self.watermark(right="-112px", top="-40px")
		moved = settle_bleeding_marks([{"children": [block]}], self.MARK)
		self.assertEqual("0px", block["baseStyles"]["right"])
		self.assertEqual("0px", block["baseStyles"]["top"])
		self.assertEqual(1, len(moved))
		self.assertIn("-112px", moved[0])

	def test_a_mark_already_inside_is_left_alone(self):
		from builder.site_ai.nora.layout import settle_bleeding_marks

		block = self.watermark(right="24px")
		self.assertEqual([], settle_bleeding_marks([{"children": [block]}], self.MARK))
		self.assertEqual("24px", block["baseStyles"]["right"])

	def test_a_photograph_that_bleeds_on_purpose_is_not_touched(self):
		"""Only the MARK is pulled back: a full-bleed photograph is a deliberate composition."""
		from builder.site_ai.nora.layout import settle_bleeding_marks

		photo = {"element": "div", "baseStyles": {"position": "absolute", "backgroundImage": 'url("/files/hero.jpg")', "left": "-80px"}}
		self.assertEqual([], settle_bleeding_marks([{"children": [photo]}], self.MARK))
		self.assertEqual("-80px", photo["baseStyles"]["left"])

	def test_a_mark_laid_in_flow_is_not_touched(self):
		"""Only an ABSOLUTELY positioned layer is a watermark; in flow it is a real element."""
		from builder.site_ai.nora.layout import settle_bleeding_marks

		block = self.watermark(position="relative", right="-112px")
		self.assertEqual([], settle_bleeding_marks([{"children": [block]}], self.MARK))
		self.assertEqual("-112px", block["baseStyles"]["right"])

	def test_the_pass_reaches_a_mark_nested_deep_in_the_page(self):
		from builder.site_ai.nora.layout import settle_bleeding_marks

		block = self.watermark(left="-200px")
		page = [{"children": [{"children": [{"children": [block]}]}]}]
		self.assertEqual(1, len(settle_bleeding_marks(page, self.MARK)))
		self.assertEqual("0px", block["baseStyles"]["left"])


# //// Neoffice ▼▼▼ — added tests (2026-09-16): light or dark ground is the CLIENT's answer.
# //// Left to the brief, a B2B distributor came out with a near-black hero and a near-black
# //// call-to-action nobody had asked for, and the only way to change it was for an operator to
# //// say so afterwards — one page at a time. The question now lives in the playbook, the answer
# //// travels as background_mode, and the build turns it into an instruction the brief must obey.
class TestTheGroundIsAsked(unittest.TestCase):
	def test_the_tool_accepts_the_three_answers(self):
		from builder.site_ai.nora.tools import generate_site

		field = generate_site.parameters["properties"].get("background_mode")
		self.assertIsNotNone(field, "generate_site does not accept background_mode")
		self.assertEqual(["auto", "light", "dark"], field["enum"])
		# the description has to say what each one paints, or the model guesses
		self.assertIn("light", field["description"].lower())
		self.assertIn("dark", field["description"].lower())

	def test_the_playbook_asks_the_question_instead_of_deciding(self):
		from builder.site_ai.nora.prompts import site_playbook

		text = site_playbook(None)
		self.assertIn("background_mode", text)
		self.assertIn("Background", text)
		# and it must be an actual card question, not a line the model may skip
		self.assertIn("FOUR groups in one card", text)

	def test_the_answer_reaches_generate_site_in_the_recap(self):
		from builder.site_ai.nora.prompts import site_playbook

		recap = site_playbook(None).split("5. The recap")[1]
		self.assertIn("background_mode", recap)


# //// Neoffice — the CI's bench has no webshop, and these tests are about the RULES, not about
# //// what a given bench happens to have installed: they declare the apps they need.
def with_apps(*apps):
	return patch("builder.site_ai.components.frappe.get_installed_apps", return_value=list(apps))


# //// Neoffice ▼▼▼ — added tests (2026-09-16): the catalogue itself, on components these tests
# //// declare. Everything else that reads the catalogue depends on what the bench has installed;
# //// this class must not, because it is testing the RULES — what a tag may carry, what the prompt
# //// says about it, and what a page's tag is allowed to keep.
class TestComponentCatalogue(unittest.TestCase):
	"""The catalogue: what a component offers, what it accepts, and what it refuses."""

	def sample(self, **kw):
		from builder.site_ai.components import Component

		fields = dict(
			path="demo/templates/includes/thing.html",
			label="Thing",
			shows="the thing",
			pages=("accueil", "contact"),
			app="demo",
			params=[
				{"name": "limit", "type": "int", "default": 8, "about": "how many"},
				{"name": "title", "type": "str", "default": "", "about": "the heading"},
				{"name": "only_new", "type": "bool", "default": False, "about": "the new ones only"},
			],
		)
		fields.update(kw)
		return Component(**fields)

	def test_a_tag_carries_the_declared_parameters_and_nothing_else(self):
		tag = self.sample().tag({"limit": 12, "title": 'The "best" ones', "only_new": True, "nonsense": 3})
		self.assertIn("{%- set limit = 12 -%}", tag)
		# a string is quoted, and a quote inside it cannot end the Jinja string early
		self.assertIn("{%- set title = \"The 'best' ones\" -%}", tag)
		self.assertIn("{%- set only_new = true -%}", tag)
		self.assertNotIn("nonsense", tag)
		self.assertTrue(tag.endswith('{% include "demo/templates/includes/thing.html" %}'))

	def test_the_prompt_line_says_what_the_component_takes(self):
		line = self.sample(note="Only one per page.").describes()
		self.assertIn('{% include "demo/templates/includes/thing.html" %}', line)
		self.assertIn("the thing", line)
		self.assertIn("parameters", line)
		for name in ("limit", "title", "only_new"):
			self.assertIn(name, line)
		self.assertIn("default 8", line)
		self.assertIn("Only one per page.", line)
		# a component with no parameter says nothing about parameters
		self.assertNotIn("parameters", self.sample(params=()).describes())

	def test_a_required_component_is_ordered_and_an_optional_one_offered(self):
		from builder.site_ai.components import prompt_block

		block = prompt_block([self.sample(required=True), self.sample(path="demo/templates/includes/other.html", label="Other")])
		self.assertIn("COMPONENTS REQUIRED", block)
		self.assertIn("COMPONENTS available (optional", block)
		self.assertEqual(prompt_block([]), "")

	def test_a_page_tag_keeps_what_is_declared_and_loses_what_is_not(self):
		from builder.site_ai import components

		with patch.object(components, "catalogue", return_value=[self.sample()]):
			kept = components.clean_tag('{%- set limit = 12 -%}{%- set nonsense = 3 -%}{% include "demo/templates/includes/thing.html" %}')
			self.assertEqual(kept, '{%- set limit = 12 -%}{% include "demo/templates/includes/thing.html" %}')
			# a tag that is already right is returned untouched, not rewritten
			exact = '{%- set limit = 12 -%}{% include "demo/templates/includes/thing.html" %}'
			self.assertEqual(components.clean_tag(exact), exact)
			# the file is catalogued under another app's path: the catalogue's path wins
			self.assertEqual(
				components.clean_tag("{% include 'wrong/place/thing.html' %}"),
				'{% include "demo/templates/includes/thing.html" %}',
			)
			# and an include the catalogue does not hold is not a component at all
			self.assertIsNone(components.clean_tag("{% include 'demo/templates/includes/unknown.html' %}"))
			self.assertIsNone(components.clean_tag("Nous incluons tout le monde."))

	def test_a_page_is_offered_only_what_suits_it_has_data_and_is_allowed(self):
		from builder.site_ai import components

		thing = self.sample()
		with patch.object(components, "catalogue", return_value=[thing]), patch.object(
			components, "has_data", return_value=None
		):
			self.assertEqual(components.for_page("accueil"), [thing])
			# a page the component does not suit
			self.assertEqual(components.for_page("legal"), [])
			# the caller's own rule, asked about each one
			self.assertEqual(components.for_page("accueil", allow=lambda c: False), [])
		# nothing to show yet: not offered
		with patch.object(components, "catalogue", return_value=[thing]), patch.object(
			components, "has_data", return_value=False
		):
			self.assertEqual(components.for_page("accueil"), [])

	# //// Neoffice — added test (2026-09-16): the declaration must match the template it describes.
	# //// The bridge declared seven parameters for the products carousel while the template reads
	# //// thirteen — carousel_brand and carousel_item_group among them, so "only this brand" stayed
	# //// unreachable even after the catalogue was supposed to have made it reachable. A catalogue
	# //// that does not match its templates is a catalogue that lies to the generator AND to the
	# //// person in the editor, so this reads the templates that are actually on this bench.
	def test_every_declared_parameter_is_read_by_its_template(self):
		import os

		import frappe

		from builder.site_ai import components

		checked = 0
		for component in components.catalogue():
			app, _, inside = component.path.partition("/")
			try:
				file = frappe.get_app_path(app, *inside.split("/"))
			except Exception:
				continue
			if not os.path.exists(file):
				continue
			source = open(file, encoding="utf-8").read()
			checked += 1
			for param in component.params:
				self.assertIn(
					param["name"],
					source,
					f"{component.path} does not read the parameter {param['name']} the catalogue offers",
				)
		self.assertTrue(checked, "no component template was found to check the catalogue against")

	# //// Neoffice — added test (2026-09-16): a declared DEFAULT must be the one the template
	# //// actually applies. The previous test proves a parameter exists in its template; it says
	# //// nothing about what the template does with it. The brands carousel was declared
	# //// "default 0, 0 for all" while the template slices `[:carousel_limit|default(20)]` —
	# //// and Jinja's default() fires only on an UNDEFINED variable, never on 0. The generator
	# //// passed 0 in good faith and a live home page announced its brands over "Aucune marque
	# //// disponible". A catalogue that describes what would be nice instead of what the template
	# //// does is worse than no catalogue: it is confidently wrong.
	def test_a_declared_default_matches_the_one_the_template_applies(self):
		import os
		import re

		import frappe

		from builder.site_ai import components

		JINJA_DEFAULT = "{name}\\s*\\|\\s*default\\(\\s*([^)]+?)\\s*\\)"
		checked = 0
		for component in components.catalogue():
			app, _, inside = component.path.partition("/")
			try:
				file = frappe.get_app_path(app, *inside.split("/"))
			except Exception:
				continue
			if not os.path.exists(file):
				continue
			source = open(file, encoding="utf-8").read()
			for param in component.params:
				found = re.search(JINJA_DEFAULT.format(name=re.escape(param["name"])), source)
				if not found:
					continue
				written = found.group(1).strip().strip("\'\"")
				declared = param.get("default")
				checked += 1
				self.assertEqual(
					str(declared).lower(),
					written.lower(),
					f"{component.path}: the catalogue offers {param['name']} with default "
					f"{declared!r}, but the template applies default({written}) — one of the two lies",
				)
		self.assertTrue(checked, "no parameter had a |default() in its template to check against")

	def test_the_catalogue_holds_only_installed_apps_and_a_declaration_beats_the_bridge(self):
		from builder.site_ai import components

		declared = {
			"path": "webshop/templates/includes/product_carousel.html",
			"label": "Declared by the app itself",
			"shows": "its own products",
			"app": "webshop",
		}
		with patch.object(components.frappe, "get_hooks", return_value=[declared]), patch.object(
			components.frappe, "get_installed_apps", return_value=["frappe", "builder", "webshop"]
		):
			carousel = components.by_file("product_carousel.html")
			self.assertEqual(carousel.label, "Declared by the app itself")
			self.assertEqual(len([c for c in components.catalogue() if c.file == "product_carousel.html"]), 1)
		# and with the app gone, so is everything it owns — the site must not offer a shop it has not got
		with patch.object(components.frappe, "get_hooks", return_value=[]), patch.object(
			components.frappe, "get_installed_apps", return_value=["frappe", "builder"]
		):
			self.assertIsNone(components.by_file("product_carousel.html"))
			self.assertEqual([c for c in components.catalogue() if c.app == "webshop"], [])


class TestShopIncludes(unittest.TestCase):
	"""The shop's includes show instance-wide data: never on another business's profile
	(a second storefront of the same company keeps them), and the carousels only on an
	e-commerce site."""

	def test_other_business_compares_the_site_name_with_the_instance_company(self):
		from builder.site_ai.nora.site_builder import _business_key, _other_business

		self.assertEqual(_business_key("Dupont & Fils SA"), "dupont fils")
		self.assertEqual(_business_key("Boulangerie Solstice Sàrl"), "boulangerie solstice")
		defaults = {("Website Profile", "Main", "is_default"): 1, ("Website Profile", "Espace B2B", "is_default"): 0, ("Website Profile", "Nora Test", "is_default"): 0}
		defaults[("Website Profile", "Espace B2B", "title")] = "Espace B2B"
		defaults[("Website Profile", "Nora Test", "title")] = "Nora Test"
		defaults[("Website Profile", "Barrels", "is_default")] = 0
		defaults[("Website Profile", "Beacons", "title")] = "The 5 Beacons"
		with patch("builder.site_ai.nora.site_builder.frappe.db.get_value", side_effect=lambda d, n, f: defaults.get((d, n, f))), patch(
			"builder.site_ai.nora.site_builder.frappe.db.get_single_value", return_value="Dupont & Fils SA"
		):
			self.assertFalse(_other_business(None, "Acme Industrie SA"))
			self.assertFalse(_other_business("Main", "Acme Industrie SA"))
			self.assertFalse(_other_business("Espace B2B", "Dupont & Fils SA"))
			self.assertFalse(_other_business("Espace B2B", "dupont fils"))
			# a second brand of the company gets a profile named after it
			self.assertFalse(_other_business("Beacons", "The 5 Beacons"))
			self.assertTrue(_other_business("Nora Test", "Acme Industrie SA"))
			self.assertTrue(_other_business("Nora Test", ""))

	def test_the_tool_names_the_site_types_that_set_the_chrome(self):
		from builder.site_ai.nora.site_builder import CLASS_CONTRACT
		from builder.site_ai.nora.tools import SITE_TYPES

		for kind in ("vitrine", "vitrine_user", "ecommerce", "ecommerce_search", "one_page"):
			self.assertIn(kind, SITE_TYPES)
		self.assertIn("u-grid", CLASS_CONTRACT)

	def test_another_business_gets_no_shop_include(self):
		with patch("builder.site_ai.nora.site_builder._other_business", return_value=True):
			tags = [c.tag() for c in available_includes("contact", "ecommerce", "Nora Test 2", "Acme Industrie SA")]
		self.assertTrue(any("contact_form" in t for t in tags))
		self.assertFalse(any("webshop/" in t for t in tags))

	def test_the_shop_menu_entry_stays_on_the_shop(self):
		from unittest.mock import MagicMock

		from builder.site_ai.nora.site_builder import apply_navigation

		created = [{"name": "p1", "title": "Accueil", "route": "/"}, {"name": "p2", "title": "Bouquets", "route": "/bouquets"}]

		def build(secondary):
			config = MagicMock()
			config.get.return_value = None
			with patch("builder.site_ai.nora.site_builder._other_business", return_value=secondary), patch(
				"builder.site_ai.nora.site_builder.frappe"
			):
				apply_navigation(config, created, "ecommerce", "florist", "Nora Test" if secondary else None, "fr")
			return [c.args[1]["url"] for c in config.append.call_args_list if c.args[0] == "menu_items"]

		self.assertNotIn("/all-products", build(secondary=True))
		self.assertIn("/all-products", build(secondary=False))

	# //// Neoffice — added tests (2026-09-15): a shop's menu opens on the home, its home shows real
	# //// products, and its footer carries the legal pages.
	def test_a_shop_menu_opens_on_the_home_then_the_shop(self):
		from unittest.mock import MagicMock

		from builder.site_ai.nora.site_builder import apply_navigation

		created = [{"name": "p1", "title": "Home", "route": "/"}, {"name": "p2", "title": "About", "route": "/about"}]
		config = MagicMock()
		config.get.return_value = None
		config.menu_items = []

		def append(field, row):
			# the code empties and refills config.menu_items itself: append where it looks
			if field == "menu_items":
				config.menu_items.append(type("Row", (), row))

		config.append.side_effect = append
		with patch("builder.site_ai.nora.site_builder._other_business", return_value=False), patch(
			"builder.site_ai.nora.site_builder._profile_is_b2b", return_value=False
		), patch("builder.site_ai.nora.site_builder._profile_sells", return_value=True), patch(
			"builder.site_ai.nora.site_builder.legal_pages", return_value=[]
		), patch("builder.site_ai.nora.site_builder.frappe") as mock_frappe:
			mock_frappe.get_installed_apps.return_value = ["frappe", "builder", "webshop"]
			apply_navigation(config, created, "ecommerce", "boardsport store", "A Storefront", "en")
		urls = [row.url for row in config.menu_items]
		self.assertEqual(["/", "/all-products"], urls[:2])
		self.assertIn("/about", urls)

	def test_the_footer_never_prints_the_briefs_scaffolding(self):
		"""An activity arrived ending with the brief's business-data section, and the footer
		printed "## REAL BUSINESS DATA (u" on every page (2026-09-18)."""
		from builder.site_ai.nora.site_builder import footer_blurb

		activity = (
			"Un site vitrine pour une fromagerie artisanale, vente directe au marché\n\n"
			"## REAL BUSINESS DATA (use EXACTLY these values)\n- Company name: Fromagerie Test\n- Phone: 000"
		)
		self.assertEqual(footer_blurb(activity), "Un site vitrine pour une fromagerie artisanale, vente directe au marché")
		self.assertEqual(footer_blurb("# Title\nA florist in Geneva."), "A florist in Geneva.")
		self.assertEqual(footer_blurb("A florist in Geneva. Fresh flowers daily."), "A florist in Geneva. Fresh flowers daily.")
		self.assertEqual(footer_blurb(""), "")

	def test_a_home_that_sells_shows_real_products(self):
		from builder.site_ai.nora.site_builder import page_sections

		home = {"title": "Home", "route": "home", "type": "accueil"}
		selling = page_sections(home, minimal=True, sells=True)
		self.assertTrue(any("products carousel the COMPONENTS section offers" in s for s in selling))
		self.assertTrue(any("who they are" in s for s in selling))
		self.assertFalse(any("products carousel" in s for s in page_sections(home, minimal=True, sells=False)))

	def test_the_legal_pages_of_a_shop_are_found_and_the_missing_ones_named(self):
		from builder.site_ai.nora.site_builder import legal_pages, missing_legal_pages

		pages = [
			{"route": "terms-conditions", "page_title": "Terms & Conditions"},
			{"route": "home", "page_title": "Home"},
		]
		with patch("builder.site_ai.nora.site_builder.frappe") as mock_frappe:
			mock_frappe.get_all.return_value = pages
			self.assertEqual([("/terms-conditions", "Terms & Conditions")], legal_pages("A Storefront"))
			self.assertEqual(["privacy"], missing_legal_pages("A Storefront"))

	# //// Neoffice — added test (2026-09-15): a site that names itself publishes its own line,
	# //// or none — never the parent company's switchboard.
	def test_a_site_under_another_name_never_shows_the_company_line(self):
		from builder.api import site_identity

		own = frappe._dict({"business_name": "A Shop Sàrl", "business_address": "A town", "business_phone": "+41 00 000 00 00",
		                    "business_email": "hello@a-shop.test", "business_website": "https://a-shop.test"})
		self.assertEqual(
			{"company_name": "A Shop Sàrl", "address": "A town", "phone": "+41 00 000 00 00",
			 "email": "hello@a-shop.test", "website": "https://a-shop.test"},
			site_identity(own),
		)
		# named, but with no line of its own: the company's is blanked, not inherited
		named = frappe._dict({"business_name": "A Shop Sàrl", "business_address": "A town"})
		self.assertEqual({"company_name": "A Shop Sàrl", "address": "A town", "phone": "", "email": "", "website": ""}, site_identity(named))
		# a site that is the company itself keeps everything the company gives
		self.assertEqual({}, site_identity(frappe._dict({})))

	# //// Neoffice — added tests (2026-09-15): the carousel titles follow the site's language, and
	# //// the title the page chose survives the canonicalisation of its include.
	def test_the_carousel_title_is_written_in_the_site_language(self):
		from builder.site_ai.nora.site_builder import available_includes

		with with_apps("frappe", "builder", "webshop"), patch(
			"builder.site_ai.nora.site_builder._other_business", return_value=False
		), patch("builder.site_ai.components.has_data", return_value=True):
			offered = available_includes("accueil", "ecommerce", None, "", lang="en")
		carousel = next(c for c in offered if "product_carousel" in c.path)
		# the heading is the page's to write, in the site's language — not a string frozen in code
		title = next(p for p in carousel.params if p["name"] == "carousel_title")
		self.assertIn("site's language", title["about"])
		self.assertNotIn("Nos produits", carousel.tag())
		self.assertIn("carousel_title", carousel.describes())

	def test_a_storefront_of_the_house_keeps_its_product_carousel(self):
		from builder.site_ai.nora.site_builder import available_includes

		def offered(sells):
			with with_apps("frappe", "builder", "webshop"), patch(
				"builder.site_ai.nora.site_builder._other_business", return_value=False
			), patch("builder.site_ai.nora.site_builder._profile_is_b2b", return_value=False), patch(
				"builder.site_ai.nora.site_builder._profile_sells", return_value=sells
			), patch("builder.site_ai.components.has_data", return_value=True):
				return [c.tag() for c in available_includes("accueil", "vitrine", "A Storefront", "", lang="en")]

		self.assertTrue(any("product_carousel" in t for t in offered(True)))
		self.assertFalse(any("product_carousel" in t for t in offered(False)))

	def test_the_title_the_page_chose_survives_the_include_repair(self):
		from builder.site_ai.nora.site_builder import repair_includes

		from builder.site_ai import components

		carousel = next(c for c in components.BRIDGE if "product_carousel" in c.path)
		blocks = [{"children": [{"innerHTML": '{%- set carousel_title = "Fresh this week" -%}{%- set carousel_limit = 12 -%}{%- set nonsense = 3 -%}{% include "webshop/templates/includes/product_carousel.html" %}'}]}]
		with with_apps("frappe", "builder", "webshop"):
			repair_includes(blocks, [carousel])
		written = blocks[0]["children"][0]["innerHTML"]
		# the page's own choices are kept — that is the point of declaring the parameters
		self.assertIn('carousel_title = "Fresh this week"', written)
		self.assertIn("carousel_limit = 12", written)
		# and a parameter the component does not declare is dropped, not passed through
		self.assertNotIn("nonsense", written)

	# //// Neoffice — added tests (2026-09-15): a run that writes part of a site replaces only
	# //// what it writes. Without this, rebuilding one page deleted every other AI page — with the
	# //// DEFAULT setting, and without a word.
	def test_a_partial_build_replaces_only_the_routes_it_writes(self):
		from builder.site_ai.nora.site_builder import pages_to_replace

		classes = {
			"untouched": [
				{"name": "p1", "title": "Home", "route": "home"},
				{"name": "p2", "title": "About", "route": "about"},
				{"name": "p3", "title": "Privacy", "route": "privacy-policy"},
			],
			"protected": [{"name": "p4", "title": "Terms", "route": "terms-conditions"}],
		}
		# a whole-site build replaces everything it is allowed to, as before
		self.assertEqual(["p1", "p2", "p3"], pages_to_replace(classes, "auto"))
		self.assertEqual(["p1", "p2", "p3", "p4"], pages_to_replace(classes, "force"))
		# a build of one page replaces that page and nothing else
		self.assertEqual(["p3"], pages_to_replace(classes, "auto", routes={"privacy-policy"}))
		self.assertEqual(["p4"], pages_to_replace(classes, "force", routes={"terms-conditions"}))
		# a page the site does not have yet replaces nothing
		self.assertEqual([], pages_to_replace(classes, "auto", routes={"shipping"}))
		# and "keep everything" still keeps everything
		self.assertEqual([], pages_to_replace(classes, "none", routes={"privacy-policy"}))

	# //// Neoffice — added test (2026-09-15): a partial run never clears chrome it was not given.
	# //// Driven from the chat, the assistant calls the tool with the page and nothing else: no
	# //// logo in the arguments meant "this site has no logo", and the header lost its wordmark.
	def test_a_partial_run_keeps_a_logo_it_was_not_given(self):
		import inspect

		from builder.site_ai.nora import site_builder

		source = inspect.getsource(site_builder.build_site)
		# the branch that clears the logo is reached only when the whole site is being built
		self.assertIn("elif building_part:", source)
		clearing = source.index('config.logo_type = "Text"')
		guard = source.index("elif building_part:")
		self.assertLess(guard, clearing)
		# and the site-type defaults are not re-applied by a run that only writes a page
		self.assertIn("if not building_part:", source)

	def test_the_tool_offers_the_partial_scope(self):
		from builder.site_ai.nora.tools import generate_site

		field = generate_site.parameters["properties"]["scope"]
		self.assertEqual(["site", "pages"], field["enum"])

	def test_the_playbook_tells_the_assistant_how_to_redo_one_page(self):
		from builder.site_ai.nora.prompts import site_playbook

		text = site_playbook(None) if callable(site_playbook) else str(site_playbook)
		self.assertIn("scope='pages'", text)
		self.assertIn("do NOT rebuild the site", text)

	# //// Neoffice — added tests (2026-09-15): a run of one page keeps the site's whole menu.
	def test_the_menu_is_made_of_the_sites_pages_not_the_runs(self):
		from builder.site_ai.nora.site_builder import site_pages_for_menu

		built = [{"name": "p9", "title": "Privacy Policy", "route": "/privacy-policy", "planned": "privacy-policy"}]
		published = [
			{"name": "p1", "page_title": "Home", "route": "home"},
			{"name": "p2", "page_title": "Brands", "route": "brands"},
			{"name": "p9", "page_title": "Privacy Policy", "route": "privacy-policy"},
		]
		with patch("builder.site_ai.nora.site_builder.frappe") as mock_frappe:
			mock_frappe.db.has_column.return_value = True
			mock_frappe.get_all.return_value = published
			pages = site_pages_for_menu(built, "A Storefront")
		# the page just built comes first, the ones left alone follow, none twice
		self.assertEqual(["/privacy-policy", "/home", "/brands"], [p["route"] for p in pages])

	# //// Neoffice — added tests (2026-09-16): a reference read once is not read again. Every
	# //// rebuild re-screenshotted the same six sites: 46 files and 36 MB of the same half-dozen
	# //// references in one client instance's public files.
	def test_a_reference_already_captured_is_reused(self):
		from builder.site_ai.nora import inspiration

		row = frappe._dict({"screenshot": "/files/inspiration_x.png", "analysis": '{"palette": ["#111111"]}'})
		with patch.object(inspiration.frappe.db, "exists", return_value=True), patch.object(
			inspiration.frappe, "get_all", return_value=[row]
		), patch("builder.site_ai.inspiration.screenshotter.capture_website_screenshot") as capture, patch(
			"builder.site_ai.inspiration.site_extractor.assert_public_http_url", side_effect=lambda u: u
		):
			found = inspiration.read_url("https://example.test/")
		capture.assert_not_called()
		self.assertEqual("/files/inspiration_x.png", found["image"])
		self.assertEqual(["#111111"], found["analysis"]["palette"])
		self.assertTrue(found["reused"])

	def test_a_reference_whose_file_is_gone_is_captured_again(self):
		from builder.site_ai.nora import inspiration

		row = frappe._dict({"screenshot": "/files/gone.png", "analysis": "{}"})

		def exists(doctype, name=None):
			# the row is there, its File is not
			return doctype != "File"

		with patch.object(inspiration.frappe.db, "exists", side_effect=exists), patch.object(
			inspiration.frappe, "get_all", return_value=[row]
		), patch(
			"builder.site_ai.inspiration.screenshotter.capture_website_screenshot",
			return_value={"success": True, "file_url": "/files/fresh.png", "title": "T"},
		), patch("builder.site_ai.nora.inspiration._analyse", return_value={"palette": []}), patch(
			"builder.site_ai.inspiration.site_extractor.assert_public_http_url", side_effect=lambda u: u
		):
			found = inspiration.read_url("https://example.test/")
		self.assertEqual("/files/fresh.png", found["image"])
		self.assertNotIn("reused", found)

	# //// Neoffice — added test (2026-09-16): rebuilding one page must not reorder the menu.
	# //// Without this, redoing the Contact page moved Contact to the third entry of a menu the
	# //// user had twice asked to read Home, Shop, Brands, About, Contact.
	def test_rebuilding_one_page_keeps_the_menu_in_its_order(self):
		from builder.site_ai.nora.site_builder import site_pages_for_menu

		built = [{"name": "p4", "title": "Contact", "route": "/contact", "planned": "contact"}]
		published = [
			{"name": "p1", "page_title": "Home", "route": "home"},
			{"name": "p2", "page_title": "Brands", "route": "brands"},
			{"name": "p3", "page_title": "About", "route": "about"},
			{"name": "p4", "page_title": "Contact", "route": "contact"},
		]
		order = ["", "all-products", "brands", "about", "contact"]
		with patch("builder.site_ai.nora.site_builder.frappe") as mock_frappe:
			mock_frappe.db.has_column.return_value = True
			mock_frappe.get_all.return_value = published
			pages = site_pages_for_menu(built, "A Storefront", order)
		self.assertEqual(["/home", "/brands", "/about", "/contact"], [p["route"] for p in pages])

	def test_a_page_the_menu_does_not_know_yet_goes_to_the_end(self):
		from builder.site_ai.nora.site_builder import site_pages_for_menu

		built = [{"name": "p9", "title": "Privacy", "route": "/privacy-policy", "planned": "privacy-policy"}]
		published = [
			{"name": "p1", "page_title": "Home", "route": "home"},
			{"name": "p9", "page_title": "Privacy", "route": "privacy-policy"},
		]
		with patch("builder.site_ai.nora.site_builder.frappe") as mock_frappe:
			mock_frappe.db.has_column.return_value = True
			mock_frappe.get_all.return_value = published
			pages = site_pages_for_menu(built, "A Storefront", ["", "brands"])
		self.assertEqual(["/home", "/privacy-policy"], [p["route"] for p in pages])

	def test_a_page_the_run_rebuilt_is_not_listed_twice(self):
		from builder.site_ai.nora.site_builder import site_pages_for_menu

		built = [{"name": "new", "title": "Home", "route": "/home", "planned": "home"}]
		# the old page is gone from the table but another row carries the same route
		published = [{"name": "old", "page_title": "Home", "route": "home"}]
		with patch("builder.site_ai.nora.site_builder.frappe") as mock_frappe:
			mock_frappe.db.has_column.return_value = True
			mock_frappe.get_all.return_value = published
			pages = site_pages_for_menu(built, "A Storefront")
		self.assertEqual(1, len(pages))
		self.assertEqual("new", pages[0]["name"])

	def test_a_database_failure_leaves_the_run_its_own_menu(self):
		from builder.site_ai.nora.site_builder import site_pages_for_menu

		built = [{"name": "p1", "title": "Home", "route": "/home", "planned": "home"}]
		with patch("builder.site_ai.nora.site_builder.frappe") as mock_frappe:
			mock_frappe.db.has_column.side_effect = RuntimeError("no column")
			self.assertEqual(built, site_pages_for_menu(built, "A Storefront"))

	# //// Neoffice — added tests (2026-09-15): what a build spends is measured and bounded.
	def test_a_rebuild_reuses_the_brief_it_already_wrote(self):
		from builder.site_ai.nora.tools import generate_site

		field = generate_site.parameters["properties"]["reuse_brief"]
		self.assertEqual("boolean", field["type"])
		self.assertIn("Default true", field["description"])

	def test_the_reviewer_is_handed_a_picture_it_can_read(self):
		from builder.site_ai.nora import visual_check

		# a full-page capture is TALLER than it is wide: sized on the longest side it would
		# reach the model as an unreadable ribbon
		from PIL import Image
		import io

		tall = Image.new("RGB", (1440, 4219), "white")
		buf = io.BytesIO()
		tall.save(buf, format="PNG")
		url = visual_check._readable_data_url({"screenshot": buf.getvalue()})
		self.assertTrue(url.startswith("data:image/jpeg;base64,"))

		import base64

		sized = Image.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1])))
		self.assertEqual(visual_check.READ_WIDTH, sized.width)
		self.assertLessEqual(sized.height, visual_check.READ_MAX_HEIGHT)

	def test_a_capture_that_cannot_be_sized_falls_back_to_the_file(self):
		from builder.site_ai.nora import visual_check

		self.assertIsNone(visual_check._readable_data_url({}))
		self.assertIsNone(visual_check._readable_data_url({"screenshot": b"not an image"}))

	# //// Neoffice — added test (2026-09-15): the root follows the new home at once. A rebuild
	# //// deletes the old pages first, and the site served the instance's welcome screen meanwhile.
	def test_the_root_points_at_the_new_home_as_soon_as_it_exists(self):
		from builder.site_ai.nora import site_builder

		with patch.object(site_builder.frappe.db, "exists", return_value=True), patch.object(
			site_builder.frappe.db, "set_value"
		) as set_value, patch.object(site_builder.frappe.db, "commit"), patch.object(
			site_builder.frappe.cache, "delete_value"
		):
			site_builder.point_home_at("A Storefront", "page-abc")
		set_value.assert_called_once_with("Website Profile", "A Storefront", "home_page", "page-abc")

		# without a page there is nothing to point at
		with patch.object(site_builder.frappe.db, "set_value") as set_value:
			site_builder.point_home_at("A Storefront", "")
		set_value.assert_not_called()

		# and a failure here never costs the build: the end of it sets the home again
		with patch.object(site_builder.frappe.db, "exists", side_effect=RuntimeError("no doctype")):
			site_builder.point_home_at("A Storefront", "page-abc")

	# //// Neoffice — added test (2026-09-15): a token collision does not kill a build. Two builds at
	# //// once on one instance write the same six token documents; the loser threw away 25 minutes.
	def test_a_token_written_at_the_same_time_is_retried(self):
		from builder.site_ai.nora import site_builder

		calls = {"n": 0}

		class Doc:
			def update(self, fields):
				pass

			def save(self, **kwargs):
				calls["n"] += 1
				if calls["n"] == 1:
					raise frappe.TimestampMismatchError("modified after you opened it")

		with patch.object(site_builder.frappe.db, "exists", return_value=True), patch.object(
			site_builder.frappe, "get_doc", return_value=Doc()
		), patch.object(site_builder.frappe.db, "rollback"):
			site_builder._write_token("t5b-primary", "A Shop Primary", "Color", "#111111", "A Shop")
		self.assertEqual(2, calls["n"])

		# a second collision is a real problem and is raised
		calls["n"] = 0

		class Always(Doc):
			def save(self, **kwargs):
				calls["n"] += 1
				raise frappe.TimestampMismatchError("modified after you opened it")

		with patch.object(site_builder.frappe.db, "exists", return_value=True), patch.object(
			site_builder.frappe, "get_doc", return_value=Always()
		), patch.object(site_builder.frappe.db, "rollback"):
			with self.assertRaises(frappe.TimestampMismatchError):
				site_builder._write_token("t5b-primary", "A Shop Primary", "Color", "#111111", "A Shop")
		self.assertEqual(2, calls["n"])

	# //// Neoffice — added test (2026-09-15): the About page looks for the people, not for whatever
	# //// is left. "about about" matched nothing and it opened on a workshop scene.
	def test_the_about_page_looks_for_the_people(self):
		from builder.site_ai.nora.site_builder import photos_for_page

		def photo(url, shows, words):
			return {"url": url, "shows": shows, "words": set(words), "text": shows.lower(),
			        "has_text": False, "landscape": True, "quality": "high"}

		library = [
			photo("/files/studio.jpg", "a pottery workshop", {"studio", "pottery", "home"}),
			photo("/files/crew.jpg", "the crew in front of the shop", {"crew", "shop", "wall"}),
		]
		urls, _notes = photos_for_page({"title": "About", "route": "about", "type": "about"}, library, {}, [], minimal=True)
		self.assertEqual("/files/crew.jpg", urls[0])

	# //// Neoffice — added test (2026-09-15): a site may reuse its own emblem as an ornament.
	def test_the_brand_mark_is_offered_to_the_page_as_an_ornament(self):
		from builder.site_ai.nora.site_builder import page_brief_text

		def brief_for(mark):
			site = {"site_name": "A Shop", "activity": "a shop", "site_type": "ecommerce", "mark": mark}
			return page_brief_text(
				site,
				frappe._dict({}),
				{"title": "Home", "route": "home", "type": "accueil"},
				{"primary": "p", "secondary": "s", "background": "b", "text": "t", "font-heading": "fh", "font-body": "fb"},
				"",
				"a grid",
				"French",
				[],
				("Contact", "/contact"),
			)

		with_mark = brief_for("/files/emblem.png")
		self.assertIn("the IMAGE at /files/emblem.png", with_mark)
		self.assertIn("ONCE on this page", with_mark)
		self.assertIn("never a letter, a digit", with_mark)
		self.assertNotIn("THE BRAND'S MARK", brief_for(""))

	# //// Neoffice — added test (2026-09-15): a page that is text by nature gets no ornament. Given
	# //// one, the model stamped a numeral of the logo over every heading of the terms page.
	def test_a_legal_page_is_offered_no_ornament_and_one_column(self):
		from builder.site_ai.nora.site_builder import page_brief_text

		site = {"site_name": "A Shop", "activity": "a shop", "site_type": "ecommerce", "mark": "/files/emblem.png"}
		brief = page_brief_text(
			site,
			frappe._dict({}),
			{"title": "Terms", "route": "terms-conditions", "type": "legal"},
			{"primary": "p", "secondary": "s", "background": "b", "text": "t", "font-heading": "fh", "font-body": "fb"},
			"",
			"a grid",
			"English",
			[],
			("Contact", "/contact"),
		)
		self.assertNotIn("THE BRAND'S MARK", brief)
		self.assertIn("ONE column of reading", brief)
		self.assertIn("no marker of any kind before a heading", brief)

	# //// Neoffice — added test (2026-09-15): the footer keeps a mark of its own.
	def test_a_footer_mark_of_its_own_survives_a_rebuild(self):
		from unittest.mock import MagicMock

		from builder.site_ai.nora.site_builder import apply_navigation

		created = [{"name": "p1", "title": "Home", "route": "/"}]

		def build(footer_mark):
			config = MagicMock()
			stored = {"logo_type": "Image", "logo_image": "/files/wordmark.png", "logo_text": "A Shop", "footer_logo_image": footer_mark}
			config.get.side_effect = stored.get
			config.set.side_effect = lambda field, value: stored.__setitem__(field, value)
			config.menu_items = []
			config.footer_links = []
			config.append.side_effect = lambda field, row: None
			with patch("builder.site_ai.nora.site_builder._other_business", return_value=False), patch(
				"builder.site_ai.nora.site_builder._profile_is_b2b", return_value=False
			), patch("builder.site_ai.nora.site_builder._profile_sells", return_value=True), patch(
				"builder.site_ai.nora.site_builder.legal_pages", return_value=[]
			), patch("builder.site_ai.nora.site_builder.frappe") as mock_frappe:
				mock_frappe.get_installed_apps.return_value = ["frappe", "builder", "webshop"]
				apply_navigation(config, created, "ecommerce", "a shop", "A Storefront", "en")
			return stored

		# a mark chosen for the footer is left alone
		self.assertEqual("/files/emblem.png", build("/files/emblem.png")["footer_logo_image"])
		# without one, the footer wears the header's
		self.assertEqual("/files/wordmark.png", build(None)["footer_logo_image"])

	def test_the_build_takes_a_second_mark_for_the_footer(self):
		from builder.site_ai.nora.tools import generate_site

		self.assertIn("footer_logo_image", generate_site.parameters["properties"])

	# //// Neoffice — added tests (2026-09-15): a shop is built WITH its legal pages, they are
	# //// written as prose, and they stay out of the menu.
	def test_a_shop_is_planned_with_the_legal_pages_it_lacks(self):
		from builder.site_ai.nora.site_builder import plan_legal_pages

		planned = [{"title": "Home", "route": "home", "type": "accueil"}]
		with patch("builder.site_ai.nora.site_builder.legal_pages", return_value=[("/terms-conditions", "CGV")]):
			added = plan_legal_pages(planned, "A Storefront", "ecommerce", "en")
		self.assertEqual([("privacy-policy", "legal"), ("legal-notice", "legal")], [(p["route"], p["type"]) for p in added])

		# already in the plan: not planned twice
		planned = [{"title": "Home", "route": "home", "type": "accueil"}, {"title": "CGU", "route": "cgu", "type": "legal"}]
		with patch("builder.site_ai.nora.site_builder.legal_pages", return_value=[]):
			added = plan_legal_pages(planned, "A Storefront", "ecommerce", "en")
		self.assertEqual(["privacy-policy", "legal-notice"], [p["route"] for p in added])

		# //// Neoffice — a showcase site carries its privacy policy and its legal notice too (2026-10-22), not its terms
		with patch("builder.site_ai.nora.site_builder._profile_sells", return_value=False), patch(
			"builder.site_ai.nora.site_builder.legal_pages", return_value=[]
		):
			showcase = plan_legal_pages([], "A Showcase", "vitrine", "en")
		self.assertEqual(["privacy-policy", "legal-notice"], [p["route"] for p in showcase])

		# a site with neither gets both, home first untouched
		planned = [{"title": "Home", "route": "home", "type": "accueil"}]
		with patch("builder.site_ai.nora.site_builder.legal_pages", return_value=[]):
			added = plan_legal_pages(planned, "A Storefront", "ecommerce", "en")
		self.assertEqual(["terms-conditions", "privacy-policy", "legal-notice"], [p["route"] for p in added])

	def test_a_legal_title_is_recognised_as_a_legal_page(self):
		from builder.site_ai.nora.site_builder import normalise_pages

		pages = normalise_pages(["Accueil", "Conditions générales de vente", "Politique de confidentialité"], "ecommerce")
		self.assertEqual(
			[("home", "accueil"), ("terms-conditions", "legal"), ("privacy-policy", "legal")],
			[(p["route"], p["type"]) for p in pages],
		)

	def test_a_legal_page_is_prose_with_no_photograph_and_no_cta(self):
		from builder.site_ai.nora.site_builder import PAGE_PHOTO_COUNT, page_sections

		plan = page_sections({"title": "CGV", "route": "terms-conditions", "type": "legal"}, minimal=True, sells=True)
		self.assertTrue(any("clauses" in s for s in plan))
		self.assertFalse(any("CTA" in s or "photograph" in s for s in plan))
		self.assertEqual(0, PAGE_PHOTO_COUNT["legal"])

	def test_the_legal_pages_stay_out_of_the_menu(self):
		from unittest.mock import MagicMock

		from builder.site_ai.nora.site_builder import apply_navigation

		config = MagicMock()
		config.get.return_value = None
		config.menu_items = []
		config.footer_links = []

		def append(field, row):
			if field == "menu_items":
				config.menu_items.append(type("Row", (), row))
			elif field == "footer_links":
				config.footer_links.append(type("Row", (), row))

		config.append.side_effect = append
		created = [
			{"name": "p1", "title": "Home", "route": "/"},
			{"name": "p2", "title": "About", "route": "/about"},
			{"name": "p3", "title": "CGV", "route": "/terms-conditions"},
			{"name": "p4", "title": "Confidentialité", "route": "/privacy-policy"},
		]
		with patch("builder.site_ai.nora.site_builder._other_business", return_value=False), patch(
			"builder.site_ai.nora.site_builder._webshop_installed", return_value=True
		), patch("builder.site_ai.nora.site_builder._profile_sells", return_value=True), patch(
			"builder.site_ai.nora.site_builder.legal_pages", return_value=[]
		), patch("builder.site_ai.nora.site_builder.frappe") as mock_frappe:
			mock_frappe.get_installed_apps.return_value = ["frappe", "builder", "webshop"]
			apply_navigation(config, created, "ecommerce", "boardsport store", "A Storefront", "en")
		urls = [row.url for row in config.menu_items]
		self.assertEqual(["/", "/all-products", "/about"], urls)
		# and not in the footer's navigation column either: the chrome puts them lower
		columns = {str(getattr(row, "column_name", "")) for row in config.footer_links}
		self.assertEqual({"Navigation"}, columns)
		self.assertNotIn("/terms-conditions", [str(getattr(row, "url", "")) for row in config.footer_links])

	# //// Neoffice — added test (2026-09-15): a B2C storefront of the instance's own business gets
	# //// the shop in its menu whatever the site type the model chose (see _profile_sells).
	def test_a_b2c_storefront_gets_the_shop_entry(self):
		from unittest.mock import MagicMock

		from builder.site_ai.nora.site_builder import apply_navigation

		created = [{"name": "p1", "title": "Home", "route": "/"}, {"name": "p2", "title": "About", "route": "/about"}]

		def build(sells):
			config = MagicMock()
			config.get.return_value = None
			with patch("builder.site_ai.nora.site_builder._other_business", return_value=False), patch(
				"builder.site_ai.nora.site_builder._profile_is_b2b", return_value=False
			), patch("builder.site_ai.nora.site_builder._profile_sells", return_value=sells), patch(
				"builder.site_ai.nora.site_builder.frappe"
			), patch("builder.site_ai.nora.site_builder.has_shop", return_value=True):
				apply_navigation(config, created, "vitrine", "boardsport store", "A Storefront", "en")
			return [(c.args[1]["label"], c.args[1]["url"]) for c in config.append.call_args_list if c.args[0] == "menu_items"]

		self.assertEqual("/all-products", build(sells=True)[0][1])
		self.assertNotIn("/all-products", [url for _, url in build(sells=False)])

	# //// Neoffice — added test (5efa79d1 "feat(nora): a B2B site is a shop window, and
	# //// frappe's pages read on a dark site"): covers apply_navigation's new Catalogue
	# //// branch for a B2B or login-gated profile.
	def test_a_b2b_profile_gets_the_catalogue_entry(self):
		from unittest.mock import MagicMock

		from builder.site_ai.nora.site_builder import apply_navigation

		created = [{"name": "p1", "title": "Accueil", "route": "/"}, {"name": "p2", "title": "Espace revendeurs", "route": "/espace-revendeurs"}]

		def build(b2b):
			config = MagicMock()
			config.get.return_value = None
			with patch("builder.site_ai.nora.site_builder._other_business", return_value=False), patch(
				"builder.site_ai.nora.site_builder._profile_is_b2b", return_value=b2b
			), patch("builder.site_ai.nora.site_builder.frappe"), patch(
				"builder.site_ai.nora.site_builder.has_shop", return_value=True
			):
				apply_navigation(config, created, "vitrine_user", "distributor", "Espace B2B", "fr")
			return [(c.args[1]["label"], c.args[1]["url"]) for c in config.append.call_args_list if c.args[0] == "menu_items"]

		# a showcase with accounts stays a showcase: no catalogue entry
		self.assertNotIn("/all-products", [url for _, url in build(b2b=False)])
		# a B2B profile gets the catalogue first, whatever the site type
		self.assertEqual(build(b2b=True)[0], ("Catalogue", "/all-products"))
		# the logo is the way home: no "Home" entry in the row
		self.assertNotIn("/", [url for _, url in build(b2b=True)])
		self.assertEqual([url for _, url in build(b2b=False)], ["/espace-revendeurs"])

	# //// Neoffice — "shop_has_pictured" patched (2026-09-15): these tests are about the site type
	# //// and the profile, not about the catalogue. On a bare test site no article has a picture,
	# //// so the carousels would be withheld for a reason these two are not measuring.
	def test_a_b2b_profile_gets_the_product_carousels(self):
		with patch("builder.site_ai.nora.site_builder._other_business", return_value=False), patch(
			"builder.site_ai.nora.site_builder._profile_is_b2b", return_value=True
		), patch("builder.empty_includes.shop_has_pictured", return_value=True), patch(
			# //// Neoffice — the brand check asks webshop which brands the site shows (2026-09-29):
			# //// answered "no rule" here, so the patched shop_has_pictured decides, as before
			"builder.empty_includes._offered_brands", return_value=None
		), patch(
			"frappe.get_installed_apps", return_value=["frappe", "builder", "webshop"]
		):
			offered = [c.tag() for c in available_includes("accueil", "vitrine_user", "Espace B2B")]
		# a B2B space is a shop window whatever its site type: it keeps the shop's carousels
		self.assertTrue(any("product_carousel" in t for t in offered))
		self.assertTrue(any("brand_carousel" in t for t in offered))

	def test_carousels_need_an_ecommerce_site(self):
		with patch("builder.site_ai.nora.site_builder._other_business", return_value=False), patch(
			"builder.empty_includes.shop_has_pictured", return_value=True
		), patch("frappe.get_installed_apps", return_value=["frappe", "builder", "webshop"]), patch(
			"builder.empty_includes.opening_hours_configured", return_value=True
		):
			vitrine = [c.tag() for c in available_includes("accueil", "vitrine", None)]
			shop = [c.tag() for c in available_includes("accueil", "ecommerce", None)]
			hours = [c.tag() for c in available_includes("contact", "vitrine", None)]
		# a showcase gets no carousel; what else it is offered is not this test's business
		self.assertEqual([], [t for t in vitrine if "carousel" in t])
		self.assertTrue(any("carousel" in t for t in shop))
		self.assertTrue(any("opening_hours" in t for t in hours))

	# //// Neoffice — the catalogue replaced the translated tag strings (2026-09-15): listing what
	# //// a page may carry no longer calls _() at all, so frappe's translation loader — which
	# //// imports every app named in apps.txt — can no longer take the listing down with it.
	def test_listing_the_components_never_calls_the_translation_loader(self):
		with patch("builder.site_ai.nora.site_builder._other_business", return_value=False), patch(
			"builder.empty_includes.shop_has_pictured", return_value=True
		), patch("frappe.get_installed_apps", return_value=["frappe", "builder", "webshop"]), patch(
			"builder.site_ai.nora.site_builder._", side_effect=ModuleNotFoundError("No module named 'webshop'")
		):
			offered = [c.tag() for c in available_includes("accueil", "ecommerce", None, "", lang="en")]
		self.assertTrue(any("product_carousel" in t for t in offered))


class TestBriefCall(unittest.TestCase):
	"""What reaches the model for the design brief (neoffice-maintenance #296)."""

	def test_a_logo_answered_in_words_is_no_logo(self):
		from builder.site_ai.nora.site_builder import clean_logo

		for value in (None, "", "none", "None", "null", "aucun", "pas de logo", "skip"):
			self.assertIsNone(clean_logo(value), value)
		self.assertEqual(clean_logo("/files/logo.png"), "/files/logo.png")
		self.assertEqual(clean_logo("https://x.test/logo.svg"), "https://x.test/logo.svg")
		self.assertIsNone(clean_logo("logo.png"))

	def test_structured_calls_leave_room_for_the_reasoning(self):
		from pydantic import BaseModel

		from builder.site_ai.providers.litellm_provider import STRUCTURED_MAX_TOKENS, LiteLLMProvider

		class Answer(BaseModel):
			x: int

		seen = {}

		def fake_complete(model, messages, params, *, stream, api_key=None):
			seen.update(params)
			return '{"x": 1}'

		provider = LiteLLMProvider(model="managed/kimi-k2.7-code-highspeed", max_tokens=16384)
		with patch("builder.ai.llm.complete", side_effect=fake_complete), patch.object(
			LiteLLMProvider, "_resolve_model", return_value="managed/kimi-k2.7-code-highspeed"
		), patch("builder.ai.models.ModelRegistry.supports_vision", return_value=False):
			answer = provider.generate_structured("give x", Answer, system_prompt="sys")
		self.assertEqual(answer.x, 1)
		self.assertGreaterEqual(seen["max_tokens"], STRUCTURED_MAX_TOKENS)
		self.assertEqual(seen["response_format"], {"type": "json_object"})


class TestTypography(unittest.TestCase):
	"""Viewport font sizes get a clamp, oversized fixed ones are lowered (typography.py)."""

	def test_vw_sizes_become_clamps_and_fixed_sizes_are_capped(self):
		from builder.site_ai.nora.typography import cap_font_sizes, capped_font_size

		# display type in a p (the hero's brand name) keeps its size class, running text does not
		self.assertEqual(capped_font_size("11vw", "p"), "clamp(2rem, 11vw, 4.5rem)")
		self.assertEqual(capped_font_size("3vw", "p"), "clamp(1rem, 3vw, 1.5rem)")
		self.assertEqual(capped_font_size("7vw", "h1"), "clamp(2rem, 7vw, 4.5rem)")
		self.assertEqual(capped_font_size("15vw", "h2", mobile=True), "clamp(1.5rem, 15vw, 2.25rem)")
		self.assertEqual(capped_font_size("96px", "h1"), "4.5rem")
		self.assertIsNone(capped_font_size("72px", "span"))
		self.assertEqual(capped_font_size("120px", "span"), "6rem")
		self.assertIsNone(capped_font_size("1.125rem", "p"))
		# a clamp of our shape, the model's included, is normalised from its vw part
		self.assertEqual(capped_font_size("clamp(1rem, 3vw, 2rem)", "h2"), "clamp(1.5rem, 3vw, 3.25rem)")
		self.assertIsNone(capped_font_size("clamp(1rem, 2vw + 0.5rem, 2rem)", "h2"))
		# a clamp written by an earlier rule is re-derived from its vw part
		self.assertEqual(capped_font_size("clamp(1rem, 11vw, 1.35rem)", "p"), "clamp(2rem, 11vw, 4.5rem)")
		self.assertIsNone(capped_font_size("clamp(2rem, 11vw, 4.5rem)", "p"))
		blocks = [{"element": "section", "children": [{"element": "p", "baseStyles": {"fontSize": "10vw"}, "mobileStyles": {"fontSize": "1rem"}}, {"element": "h2", "baseStyles": {"fontSize": "64px"}}]}]
		self.assertEqual(cap_font_sizes(blocks), 2)
		self.assertEqual(blocks[0]["children"][0]["baseStyles"]["fontSize"], "clamp(2rem, 10vw, 4.5rem)")
		self.assertEqual(blocks[0]["children"][1]["baseStyles"]["fontSize"], "3.25rem")


class TestChromeTools(unittest.TestCase):
	"""The assistant reads and changes the site chrome by dialogue (tools.py)."""

	def test_the_registry_carries_the_five_site_tools(self):
		from builder.site_ai.nora.tools import TOOLS

		# delete_site (site_delete.py, 18.11): a person who wants to start again deletes their site through Nora's card
		self.assertEqual(
			[t.name for t in TOOLS],
			["generate_site", "inspect_inspiration", "get_site_chrome", "update_site_chrome", "delete_site"],
		)
		self.assertTrue(all(callable(t.handler) for t in TOOLS))
		# every tool runs in the turn, but the deletion: it raises its card and ends the turn, the click deletes
		self.assertEqual({t.name: t.side for t in TOOLS if t.side != "server"}, {"delete_site": "terminal"})

	def test_update_payload_keeps_the_chrome_fields_only(self):
		from builder.site_ai.nora.tools import chrome_payload

		payload = chrome_payload({
			"cta_text": "Devis gratuit", "cta_url": "/contact", "show_opening_hours": 1, "primary_color": "#123456",
			"menu_items": [{"label": "Accueil", "url": "/"}, {"label": "", "url": "/x"}, "junk"],
			"footer_links": [{"label": "CGV", "url": "/cgv", "column_name": "Infos"}],
			"secret": "x", "_profile": "Nora Test",
		})
		self.assertEqual(payload["cta_text"], "Devis gratuit")
		self.assertEqual(payload["show_opening_hours"], 1)
		self.assertEqual(payload["menu_items"], [{"label": "Accueil", "url": "/"}])
		self.assertEqual(payload["footer_links"], [{"label": "CGV", "url": "/cgv", "column_name": "Infos"}])
		self.assertNotIn("secret", payload)
		self.assertNotIn("_profile", payload)
		# the design-system colours are chrome fields too (the tokens follow through the hooks)
		self.assertEqual(payload["primary_color"], "#123456")
		self.assertEqual(chrome_payload({"nope": 1}), {})


class TestVisualCheck(unittest.TestCase):
	"""The final look at the built pages (visual_check.py)."""

	def test_loopback_url_names_the_profile(self):
		from builder.site_ai.nora import visual_check

		with patch.object(visual_check.frappe, "local") as local, patch.object(visual_check.frappe, "conf", {"webserver_port": 8000}):
			local.site = "prod.local"
			# //// Neoffice — assert the loopback URL targets 127.0.0.1 and the site is named via header, not host (0445cc94 "fix(visual-check): the loopback render names its site by header, not by host")
			self.assertEqual(visual_check.loopback_page_url("/projects", "Nora Test 2"), "http://127.0.0.1:8000/projects?_website_profile=Nora%20Test%202")
			self.assertEqual(visual_check.loopback_headers(), {"X-Frappe-Site-Name": "prod.local"})
			self.assertEqual(visual_check.loopback_page_url("/", None), "http://127.0.0.1:8000/")
			# /home redirects to / and loses the query string: ask for / directly
			# //// Neoffice — same 127.0.0.1 loopback target as above (0445cc94 "fix(visual-check): the loopback render names its site by header, not by host")
			self.assertEqual(visual_check.loopback_page_url("/home", "Nora Test 2"), "http://127.0.0.1:8000/?_website_profile=Nora%20Test%202")

	def test_only_body_defects_are_actionable_and_become_instructions(self):
		from types import SimpleNamespace as NS

		from builder.site_ai.nora.visual_check import actionable, revision_instructions

		critique = NS(issues=[
			NS(area="hero", severity="high", problem="stretched photo", fix="use object-fit cover"),
			NS(area="footer", severity="high", problem="wrong logo", fix="chrome"),
			NS(area="services", severity="low", problem="tight spacing", fix="more padding"),
			NS(area="gallery", severity="medium", problem="empty band", fix="remove the band"),
		])
		issues = actionable(critique)
		self.assertEqual([i["area"] for i in issues], ["hero", "gallery"])
		text = revision_instructions(issues)
		self.assertTrue(text.startswith("REVISION"))
		self.assertIn("[high] hero: stretched photo -> use object-fit cover", text)
		self.assertIn("keep everything else", text)

	def test_summary_lines_relay_the_verdicts(self):
		from builder.site_ai.nora.visual_check import summary_lines

		reviews = [
			{"name": "p1", "title": "Accueil", "route": "/", "professional": True, "issues": [], "error": None},
			{"name": "p2", "title": "Services", "route": "/services", "professional": False, "issues": [{"area": "grid", "severity": "high", "problem": "empty column", "fix": "fill"}], "error": None},
			{"name": "p3", "title": "Contact", "route": "/contact", "professional": None, "issues": [], "error": "screenshot failed"},
		]
		lines = summary_lines(reviews, {"p2": 1})
		self.assertEqual(len(lines), 4)
		self.assertIn("Accueil: looks professional", lines[1])
		self.assertIn("Services: needs work; 1 point(s) fixed in a revision pass", lines[2])
		self.assertIn("Contact: not reviewed", lines[3])
		self.assertEqual(summary_lines([], {}), [])

	def test_created_pages_map_back_to_their_specs(self):
		from builder.site_ai.nora.site_builder import pages_by_name

		pages = [{"title": "Accueil", "route": "home", "type": "accueil"}, {"title": "Contact", "route": "contact", "type": "contact"}]
		created = [{"name": "p1", "title": "Accueil", "route": "/home"}, {"name": "p2", "title": "Contact", "route": "/contact"}]
		self.assertEqual([(p["name"], p["type"]) for p in pages_by_name(pages, created)], [("p1", "accueil"), ("p2", "contact")])

	def test_the_brief_carries_the_revision(self):
		site = {"site_name": "X", "activity": "Y"}
		handles = {k: "var(--x)" for k in ("primary", "secondary", "background", "text", "font-heading", "font-body")}
		page = {"title": "Services", "route": "services", "type": "services"}
		text = page_brief_text(site, FakeBrief(), page, handles, "", "bento", "French", [], ("CTA", "/"), revision="REVISION: fix the hero")
		self.assertTrue(text.rstrip().endswith("REVISION: fix the hero"))


class TestGridPlacement(unittest.TestCase):
	"""An unplaced child of a wide grid spans the row (layout.py)."""

	def test_orphans_of_a_twelve_column_grid_span_the_row(self):
		from builder.site_ai.nora.layout import place_orphans

		grid = {"element": "div", "baseStyles": {"display": "grid", "gridTemplateColumns": "repeat(12, 1fr)"}, "children": [
			{"element": "span", "baseStyles": {"gridColumn": "1 / -1"}},
			{"element": "h2", "baseStyles": {"gridColumn": "1 / -1"}},
			{"element": "div", "baseStyles": {}, "children": [{"element": "div"}]},
		]}
		logos = {"element": "div", "baseStyles": {"display": "grid", "gridTemplateColumns": "repeat(12, 1fr)"}, "children": [{"element": "img", "baseStyles": {}} for _ in range(12)]}
		narrow = {"element": "div", "baseStyles": {"display": "grid", "gridTemplateColumns": "repeat(3, 1fr)"}, "children": [{"element": "div", "baseStyles": {}} for _ in range(3)]}
		blocks = [{"element": "section", "children": [grid, logos, narrow]}]
		self.assertEqual(place_orphans(blocks), 1)
		self.assertEqual(grid["children"][2]["baseStyles"]["gridColumn"], "1 / -1")
		self.assertNotIn("gridColumn", logos["children"][0]["baseStyles"])
		self.assertNotIn("gridColumn", narrow["children"][0]["baseStyles"])


class TestBraceCards(unittest.TestCase):
	"""A card printed as the tool's arguments in pseudo-JSON is still a card (cards.py)."""

	def test_the_recap_written_in_braces_becomes_a_card(self):
		from builder.site_ai.nora.cards import looks_like_card, parse_card

		text = (
			"Voici le récapitulatif.\n{kind: heading, text: Récapitulatif — Lilas & Co}\n"
			"{kind: list, items: ['Nom : Lilas & Co', 'Type : Boutique en ligne', 'Logo : aucun']}\n"
			"{kind: actions, buttons: [{label: Construire le site}, {label: Modifier quelque chose, variant: secondary}]}"
		)
		self.assertTrue(looks_like_card(text))
		card = parse_card(text)
		self.assertEqual([u["kind"] for u in card["ui"]], ["heading", "list", "actions"])
		self.assertEqual(len(next(u for u in card["ui"] if u["kind"] == "list")["items"]), 3)
		self.assertEqual([b["label"] for b in next(u for u in card["ui"] if u["kind"] == "actions")["buttons"]], ["Construire le site", "Modifier quelque chose"])

	def test_choices_written_in_braces_keep_their_options(self):
		from builder.site_ai.nora.cards import parse_card

		text = "Quel type ?\n{kind: choices, label: Type de site, multi: false, options: [{label: Vitrine, description: sans comptes}, {label: Boutique en ligne}]}\n{kind: actions, buttons: [{label: Continuer}]}"
		card = parse_card(text)
		choices = next(u for u in card["ui"] if u["kind"] == "choices")
		self.assertEqual([o["label"] for o in choices["options"]], ["Vitrine", "Boutique en ligne"])
		self.assertEqual(choices["options"][0]["description"], "sans comptes")



class TestRenderFidelity(unittest.TestCase):
	"""The page the visual check reviews is the page a visitor sees (screenshotter.py,
	visual_check.py), and the mechanical passes behind the card-driven B2C run of
	2026-09-08 (layout.py, punctuation.py, the includes gate, the footer credit)."""

	def test_static_urls_resolve_on_disk_and_never_escape_the_root(self):
		import os
		import tempfile

		from builder.site_ai.inspiration.screenshotter import static_file_for

		with tempfile.TemporaryDirectory() as root:
			os.makedirs(os.path.join(root, "builder"))
			with open(os.path.join(root, "builder", "reset.css"), "w") as f:
				f.write("*{box-sizing:border-box}")
			roots = {"/assets/": root}
			self.assertEqual(static_file_for("http://prod.local:8000/assets/builder/reset.css?v=7", roots), os.path.join(root, "builder", "reset.css"))
			self.assertEqual(static_file_for("http://prod.local:8000/assets/builder/missing.css", roots), "")
			self.assertEqual(static_file_for("http://prod.local:8000/assets/../../etc/passwd", roots), "")
			self.assertIsNone(static_file_for("https://fonts.googleapis.com/css2?family=Inter", roots))
			self.assertIsNone(static_file_for("http://prod.local:8000/about?_website_profile=X", roots))

	def test_a_single_plain_wrapper_in_a_grid_is_unwrapped(self):
		from builder.site_ai.nora.layout import unwrap_grid_wrappers

		cards = [{"element": "div", "classes": ["u-card"]} for _ in range(3)]
		grid = {"element": "div", "classes": ["u-grid", "u-grid--3"], "baseStyles": {"gridColumn": "2 / span 10"}, "children": [{"element": "div", "baseStyles": {}, "children": cards}]}
		styled = {"element": "div", "classes": ["u-grid"], "children": [{"element": "div", "baseStyles": {"display": "flex", "flexDirection": "column"}, "children": list(cards)}]}
		single = {"element": "div", "classes": ["u-grid"], "children": [{"element": "div", "children": [cards[0]]}]}
		blocks = [{"element": "section", "children": [grid, styled, single]}]
		self.assertEqual(unwrap_grid_wrappers(blocks), 1)
		self.assertEqual(grid["children"], cards)
		self.assertEqual(len(styled["children"]), 1)
		self.assertEqual(len(single["children"]), 1)

	def test_a_repeater_alone_in_a_grid_becomes_the_grid(self):
		from builder.site_ai.nora.layout import unwrap_grid_wrappers

		template = {"element": "div", "classes": ["u-card"], "children": [{"element": "h3", "dynamicValues": [{"key": "name", "property": "innerHTML", "type": "key"}]}]}
		repeater = {"element": "div", "isRepeaterBlock": True, "dataKey": {"key": "featured", "property": "innerHTML", "type": "key"}, "baseStyles": {"display": "flex", "flexDirection": "column"}, "children": [template]}
		grid = {"element": "div", "classes": ["u-grid", "u-grid--3"], "baseStyles": {"gridColumn": "2 / span 10", "gap": "24px"}, "children": [repeater]}
		self.assertEqual(unwrap_grid_wrappers([{"element": "section", "children": [grid]}]), 1)
		self.assertEqual(grid["children"], [repeater])
		self.assertEqual(grid["classes"], [])
		self.assertEqual(grid["baseStyles"], {"gridColumn": "2 / span 10"})
		self.assertEqual(repeater["classes"], ["u-grid", "u-grid--3"])
		self.assertEqual(repeater["baseStyles"], {"gap": "24px"})
		self.assertTrue(repeater["isRepeaterBlock"])

	def test_the_title_band_of_an_interior_page_is_dropped(self):
		from builder.site_ai.nora.layout import strip_title_band

		band = {"element": "section", "blockName": "page-title", "children": [{"element": "div", "children": [{"element": "h1", "innerHTML": "A propos"}, {"element": "p", "innerHTML": "Notre histoire"}]}]}
		story = {"element": "section", "children": [{"element": "h2", "innerHTML": "Une serre éditoriale"}]}
		blocks = [{"element": "div", "children": [band, story]}]
		self.assertEqual(strip_title_band(blocks, "À propos"), 1)
		self.assertEqual(blocks[0]["children"], [story])
		# a first section that is more than the title keeps its content, minus the repeated heading
		hero = {"element": "section", "children": [{"element": "h1", "innerHTML": "Contact"}, {"element": "p", "innerHTML": "Écrivez-nous"}, {"element": "img"}, {"element": "p", "innerHTML": "Adresse"}]}
		blocks = [{"element": "div", "children": [hero]}]
		self.assertEqual(strip_title_band(blocks, "Contact"), 1)
		self.assertEqual([c.get("element") for c in hero["children"]], ["p", "img", "p"])
		self.assertEqual(strip_title_band([{"element": "div", "children": [story]}], "À propos"), 0)

	def test_french_spacing_before_double_punctuation(self):
		from builder.site_ai.nora.punctuation import NNBSP, french_spacing

		blocks = [
			{"element": "h2", "innerHTML": "Envie d'un bouquet qui vous ressemble ?"},
			{"element": "p", "innerHTML": 'Prix : dès CHF 55 <a href="/x">Voir !</a>'},
			{"element": "div", "innerHTML": "{% include 'x.html' %} ?"},
			{"element": "div", "innerHTML": '<svg viewBox="0 0 1 1"> </svg> ?'},
		]
		self.assertEqual(french_spacing(blocks), 2)
		self.assertEqual(blocks[0]["innerHTML"], f"Envie d'un bouquet qui vous ressemble{NNBSP}?")
		self.assertEqual(blocks[1]["innerHTML"], f'Prix{NNBSP}: dès CHF 55 <a href="/x">Voir{NNBSP}!</a>')
		self.assertIn(" ?", blocks[2]["innerHTML"])
		self.assertIn(" ?", blocks[3]["innerHTML"])

	def test_an_elision_written_with_a_space_gets_its_apostrophe(self):
		"""A practice's services page read "les bases d un travail" and "un temps d écoute"."""
		from builder.site_ai.nora.punctuation import french_elisions, script_elisions

		blocks = [
			{"element": "p", "innerHTML": "Les bases d un travail, un temps d écoute. L évaluation, qu il faut, aujourd hui."},
			{"element": "img", "attributes": {"alt": "Résultat d une prise en charge"}},
			{"element": "p", "innerHTML": "À 5 m à pied, il a une idée : y aller <a href='/d un'>ici</a>"},
		]
		self.assertEqual(french_elisions(blocks), 2)
		self.assertEqual(blocks[0]["innerHTML"], "Les bases d’un travail, un temps d’écoute. L’évaluation, qu’il faut, aujourd’hui.")
		self.assertEqual(blocks[1]["attributes"]["alt"], "Résultat d’une prise en charge")
		self.assertEqual(blocks[2]["innerHTML"], "À 5 m à pied, il a une idée : y aller <a href='/d un'>ici</a>")
		script, edits = script_elisions('data.steps = [{"title":"L\\u2019\\u00e9valuation","text":"Les bases d un travail"}]\nx = 1')
		self.assertEqual(edits, 1)
		self.assertIn("d\\u2019un travail", script)
		self.assertTrue(script.endswith("\nx = 1"))

	def test_another_business_gets_the_contact_form_only(self):
		with patch("builder.site_ai.nora.site_builder._other_business", return_value=True), patch(
			"frappe.get_installed_apps", return_value=["frappe", "builder", "webshop"]
		):
			about = [c.tag() for c in available_includes("about", "vitrine", "Nora Test", "Lilas & Co")]
			contact = [c.tag() for c in available_includes("contact", "ecommerce", "Nora Test", "Lilas & Co")]
		self.assertEqual(about, [])
		self.assertEqual(len(contact), 1)
		self.assertIn("contact_form", contact[0])

	def test_powered_by_comes_from_the_edition_hook(self):
		from builder.site_ai.config import POWERED_BY, get_powered_by

		hooks = {"builder_powered_by_label": ["Neoffice"], "builder_powered_by_url": ["https://neoffice.ch"]}
		with patch("frappe.get_hooks", side_effect=lambda key, *a, **k: hooks.get(key, [])):
			self.assertEqual(get_powered_by(), {"label": "Neoffice", "url": "https://neoffice.ch"})
		with patch("frappe.get_hooks", return_value=[]):
			self.assertEqual(get_powered_by(), POWERED_BY)


class TestInspirations(unittest.TestCase):
	"""The sites and pictures a client likes reach the brief again (inspiration.py; the
	Nora playbook had lost them in the move from the modal, 2026-09-08)."""

	def test_lists_arrive_in_any_shape(self):
		from builder.site_ai.nora.inspiration import clean_list

		self.assertEqual(clean_list("https://a.ch, <https://b.ch>\nnone"), ["https://a.ch", "https://b.ch"])
		self.assertEqual(clean_list('["/files/x.png", "/files/x.png"]'), ["/files/x.png"])
		self.assertEqual(clean_list(None), [])
		self.assertEqual(clean_list(["skip", " "]), [])

	def test_gather_reads_sites_and_pictures_and_keeps_going(self):
		from builder.site_ai.nora.inspiration import gather

		def read_url(url):
			if "bad" in url:
				raise RuntimeError("timeout")
			return {"kind": "URL", "source": url, "image": "/files/shot.png", "analysis": {"dominant_colors": [{"hex": "#111111"}, {"hex": "#eeeeee"}], "is_dark_theme": False}, "title": "A"}

		# the log is the production log: a test writes nothing there (its "bad.ch" line misled a reading)
		with patch("builder.site_ai.nora.inspiration.read_url", side_effect=read_url), patch(
			"builder.site_ai.nora.inspiration._analyse", return_value={"dominant_colors": [{"hex": "#abcdef"}], "is_dark_theme": True}
		), patch("builder.site_ai.nora.inspiration.ai_log"):
			found = gather(["https://a.ch", "https://bad.ch"], ["/files/pic.png", "https://not-a-site-file/x.png"], record=False)
		self.assertEqual(found["images"], ["/files/shot.png", "/files/pic.png"])
		# What this test owns is the gathering: one note per source, prefixed by where
		# it came from, and a failure that does not stop the others. The rest of the
		# note belongs to `_notes`, which has its own tests -- asserting the whole
		# string here tied this test to a wording it does not own, and a new clause in
		# that wording broke it (neoffice-maintenance#341).
		self.assertEqual(len(found["notes"]), 2)
		self.assertTrue(found["notes"][0].startswith("https://a.ch: colours #111111, #eeeeee, light"))
		self.assertTrue(found["notes"][1].startswith("picture: colours #abcdef, dark"))
		self.assertEqual(len(found["failed"]), 2)

	def test_describe_lists_the_findings_without_a_model(self):
		from builder.site_ai.nora.inspiration import describe

		found = {"sources": [{"kind": "URL", "source": "https://a.ch", "analysis": {"dominant_colors": [{"hex": "#111111"}]}}], "images": ["/files/shot.png"], "failed": ["https://bad.ch (timeout)"]}
		text = describe(found, model=None)
		self.assertIn("1. https://a.ch — colours #111111", text)
		self.assertIn("Could not read https://bad.ch", text)
		self.assertIn("generate_site", text)

	def test_the_tool_and_the_playbook_carry_the_inspirations(self):
		from builder.site_ai.nora.prompts import site_playbook
		from builder.site_ai.nora.tools import TOOLS, generate_site

		self.assertIn("inspiration_urls", generate_site.parameters["properties"])
		self.assertIn("inspiration_images", generate_site.parameters["properties"])
		self.assertIn("inspect_inspiration", [t.name for t in TOOLS])
		text = site_playbook(None)
		self.assertIn("inspect_inspiration", text)
		self.assertIn("Sites you like", text)


# //// Neoffice ▼▼▼ — new: tests covering the first client build fixes (2d78d71d "fix(nora): includes written as offered, routes honoured but home, and the build's routes stated as final")
class TestFirstClientRun(unittest.TestCase):
	"""What the first client build (a reseller site, 2026-09-09) taught: includes written as
	offered, routes honoured but home, and the build's routes stated as final."""

	def test_includes_are_written_as_offered_or_dropped(self):
		from builder.site_ai.nora.site_builder import repair_includes

		from builder.site_ai import components

		wrong = {"element": "div", "innerHTML": "{% include 'builder/templates/includes/opening_hours.html' %}"}
		right = {"element": "div", "innerHTML": "{% include 'builder/templates/includes/google_map.html' %}"}
		form = {"element": "div", "innerHTML": "{% include 'builder/templates/includes/contact_form.html' %}"}
		alien = {"element": "div", "innerHTML": "{% include 'builder/templates/includes/team_grid.html' %}"}
		text = {"element": "p", "innerHTML": "Nous incluons tout le monde."}
		section = {"element": "section", "children": [wrong, right, form, alien, text]}
		# //// Neoffice — the whole body runs under the patch: repair_includes reads the catalogue
		# //// again for every tag it meets, so offering a component outside it and repairing inside
		# //// would test two different catalogues.
		with with_apps("frappe", "builder", "webshop"):
			offered = [components.by_file("google_map.html"), components.by_file("opening_hours.html")]
			self.assertTrue(all(offered), "the catalogue must hold both for this test to mean anything")
			self.assertEqual(repair_includes([{"element": "div", "children": [section]}], offered), (1, 1))
		# the wrong path is corrected to the one the catalogue holds for that file
		self.assertEqual(wrong["innerHTML"], '{% include "webshop/templates/includes/opening_hours.html" %}')
		self.assertEqual(section["children"], [wrong, right, form, text])

	def test_a_proposed_route_is_honoured_except_for_home(self):
		pages = normalise_pages(
			[{"title": "Accueil", "route": "accueil"}, {"title": "À propos", "route": "a-propos"}, {"title": "Contact"}, {"title": "Nos marques", "route": "/Nos Marques/"}],
			"vitrine_user",
		)
		self.assertEqual([(p["route"], p["type"]) for p in pages], [("home", "accueil"), ("a-propos", "about"), ("contact", "contact"), ("nos-marques", "generic")])

	def test_the_build_states_its_routes_are_final_and_the_playbook_agrees(self):
		from builder.site_ai.nora.prompts import site_playbook

		self.assertIn("routes it reports are FINAL", site_playbook(None))


class TestWebsiteSwitch(unittest.TestCase):
	"""An offline site hides itself from visitors, never from staff nor from the build's own render."""

	def test_the_server_side_render_sees_the_offline_site(self):
		import frappe

		from builder.website_switch import hidden_from_visitor

		offline = {"name": "P", "website_online": 0}
		with patch.object(frappe, "get_roles", return_value=["Guest"]):
			with patch.object(frappe.local, "website_profile_doc", offline, create=True):
				frappe.local.flags.server_side_render = False
				self.assertTrue(hidden_from_visitor())
				frappe.local.flags.server_side_render = True
				self.assertFalse(hidden_from_visitor())
				frappe.local.flags.server_side_render = False
			with patch.object(frappe.local, "website_profile_doc", {"name": "P", "website_online": 1}, create=True):
				self.assertFalse(hidden_from_visitor())
		with patch.object(frappe, "get_roles", return_value=["System Manager"]), patch.object(frappe.local, "website_profile_doc", offline, create=True):
			self.assertFalse(hidden_from_visitor())

# //// Neoffice ▲▲▲


class TestHeaderOffLogo(unittest.TestCase):
	"""The header never wears one of the logo's own colours (inspiration.py)."""

	def test_a_header_in_a_logo_colour_moves_to_the_site_background_or_white(self):
		from types import SimpleNamespace as NS

		from builder.site_ai.nora.inspiration import colour_near, header_off_logo_palette

		self.assertTrue(colour_near("#d6aaa8", "#d8aca9"))
		self.assertFalse(colour_near("#d6aaa8", "#faf7f2"))
		with patch("builder.site_ai.nora.inspiration.logo_colours", return_value=["#e5d3b4", "#d6aaa8", "#6c655f"]):
			config = NS(header_bg_color="#d6aaa8", header_text_color="#2d2926", get=lambda k, d=None: getattr(config, k, d))
			self.assertEqual(header_off_logo_palette(config, "/files/logo.png", {"tb-background": "#faf7f2", "tb-text": "#3f3833"}, "tb"), "#faf7f2")
			self.assertEqual((config.header_bg_color, config.header_text_color), ("#faf7f2", "#3f3833"))
			cream = NS(header_bg_color="#d6aaa8", header_text_color="#2d2926", get=lambda k, d=None: getattr(cream, k, d))
			self.assertEqual(header_off_logo_palette(cream, "/files/logo.png", {"tb-background": "#e5d3b4"}, "tb"), "#ffffff")
			safe = NS(header_bg_color="#ffffff", header_text_color="#111111", get=lambda k, d=None: getattr(safe, k, d))
			self.assertIsNone(header_off_logo_palette(safe, "/files/logo.png", {}, "tb"))

	def test_a_logo_that_is_seen_keeps_the_header_the_brief_gave(self):
		"""A badge of white, yellow and black on the near-black bar of a black site: black is one of its colours, and the badge
		is seen all the same. The bar turned white under the site's light text, and the logo was lost (2026-12-25)."""
		from types import SimpleNamespace as NS

		from builder.site_ai.nora.inspiration import header_off_logo_palette

		palette = {"tb-background": "#0b0b0d", "tb-text": "#d1d5db"}
		seen_on = {"#0b0b0d": True, "#ffffff": False}
		with (
			patch("builder.site_ai.nora.inspiration.logo_colours", return_value=["#ffffff", "#fbbc00", "#0a0a0a"]),
			patch("builder.site_ai.nora.logo_contrast.logo_reads", side_effect=lambda logo, ground, *_: seen_on.get(ground)),
		):
			bar = NS(header_bg_color="#0b0b0d", header_text_color="#ffffff", get=lambda k, d=None: getattr(bar, k, d))
			self.assertIsNone(header_off_logo_palette(bar, "/files/badge.png", palette, "tb"))
			self.assertEqual((bar.header_bg_color, bar.header_text_color), ("#0b0b0d", "#ffffff"))
			white = NS(header_bg_color="#ffffff", header_text_color="#1a1a1a", get=lambda k, d=None: getattr(white, k, d))
			self.assertEqual(header_off_logo_palette(white, "/files/badge.png", palette, "tb"), "#0b0b0d")
			self.assertEqual((white.header_bg_color, white.header_text_color), ("#0b0b0d", "#d1d5db"))

	def test_the_text_of_a_moved_header_reads_on_its_new_ground(self):
		"""The site's light text is not written on a white bar."""
		from types import SimpleNamespace as NS

		from builder.site_ai.nora.inspiration import header_off_logo_palette

		seen_on = {"#0b0b0d": False, "#ffffff": True}
		with (
			patch("builder.site_ai.nora.inspiration.logo_colours", return_value=["#0a0a0a"]),
			patch("builder.site_ai.nora.logo_contrast.logo_reads", side_effect=lambda logo, ground, *_: seen_on.get(ground)),
		):
			bar = NS(header_bg_color="#0b0b0d", header_text_color="#ffffff", get=lambda k, d=None: getattr(bar, k, d))
			palette = {"tb-background": "#0b0b0d", "tb-text": "#d1d5db"}
			self.assertEqual(header_off_logo_palette(bar, "/files/black.png", palette, "tb"), "#ffffff")
			self.assertEqual(bar.header_text_color, "#1a1a1a")


class TestJsonCards(unittest.TestCase):
	def test_a_recap_printed_as_json_becomes_the_last_card_drafted(self):
		"""A recap came back as 61,000 characters of deliberation and JSON drafts, and the
		card was never tappable."""
		from builder.site_ai.nora.cards import parse_card

		draft = '{"text": "First try", "ui": [{"kind": "actions", "buttons": [{"label": "Old"}]}]}'
		final = (
			'{\n  "text": "Here is the rebuild recap:",\n  "ui": [\n    {"kind": "heading", "text": "The site"},\n'
			'    {"kind": "list", "items": ["Pages: Home, Brands"]},\n    {"kind": "note", "text": "Draft generate_site params"},\n'
			'    {"kind": "actions", "buttons": [{"label": "Build the site", "variant": "primary"}, {"label": "Change something", "variant": "secondary"}]}\n  ]\n}'
		)
		card = parse_card("OK, let me think. " + draft + " No, again. Calling present_ui.\n\n" + final + "\nand that is it")
		self.assertEqual(card["text"], "Here is the rebuild recap:")
		self.assertEqual([el["kind"] for el in card["ui"]], ["heading", "list", "actions"])
		self.assertEqual(card["ui"][-1]["buttons"][0]["label"], "Build the site")

	def test_a_ui_list_alone_and_a_json_without_control(self):
		from builder.site_ai.nora.cards import parse_card

		card = parse_card('Here: [{"kind": "text", "text": "Pick one"}, {"kind": "buttons", "buttons": [{"label": "Go"}]}]')
		self.assertEqual([el["kind"] for el in card["ui"]], ["text", "actions"])
		self.assertIsNone(parse_card('{"text": "Recap", "ui": [{"kind": "heading", "text": "Only a title"}]}'))

class TestStackedCardsAndPlaceholders(unittest.TestCase):
	"""Cards never stack in a column (layout.py), and a photo slot without a photo is a plain
	block in the site's colours (placeholders.py)."""

	def test_a_card_repeater_and_a_card_wrapper_get_a_grid(self):
		from builder.site_ai.nora.layout import grid_stacked_cards, repeater_counts

		counts = repeater_counts('data.reasons = [{"t":"a"},{"t":"b"},{"t":"c"},{"t":"d"}]\ndata.steps = [{"t":"a"},{"t":"b"}]')
		self.assertEqual(counts, {"reasons": 4, "steps": 2})
		template = {"element": "div", "classes": ["u-card", "u-card--flat"], "children": [{"element": "h3"}]}
		repeater = {"element": "div", "isRepeaterBlock": True, "dataKey": {"key": "reasons"}, "baseStyles": {"gridColumn": "1 / -1"}, "children": [template]}
		wrapper = {"element": "div", "baseStyles": {"display": "flex", "flexDirection": "column"}, "children": [{"element": "div", "classes": ["u-card"]} for _ in range(3)]}
		row = {"element": "div", "baseStyles": {"display": "flex"}, "children": [{"element": "div", "classes": ["u-card"]} for _ in range(2)]}
		grid = {"element": "div", "classes": ["u-grid", "u-grid--3"], "children": [{"element": "div", "classes": ["u-card"]} for _ in range(3)]}
		self.assertEqual(grid_stacked_cards([{"element": "section", "children": [repeater, wrapper, row, grid]}], counts), 2)
		self.assertEqual(repeater["classes"], ["u-grid", "u-grid--4"])
		self.assertEqual(wrapper["classes"], ["u-grid", "u-grid--3"])
		self.assertEqual(wrapper["baseStyles"], {})
		self.assertNotIn("classes", row)

	def test_placeholders_become_inline_blocks_in_the_site_colours(self):
		from builder.site_ai.nora.placeholders import neutral_placeholders

		img = {"element": "img", "attributes": {"src": "https://placehold.co/1200x800/e5e7eb/9ca3af/png?text=Atelier", "alt": "Atelier"}}
		bg = {"element": "div", "baseStyles": {"backgroundImage": "url('https://placehold.co/800x600/e5e7eb/9ca3af/png?text=Vue')"}}
		clean = {"element": "img", "attributes": {"src": "/files/gen_1.png"}}
		self.assertEqual(neutral_placeholders([{"element": "section", "children": [img, bg, clean]}], {"tb-background": "#faf7f2", "tb-secondary": "#d6aaa8"}, "tb"), 2)
		self.assertTrue(img["attributes"]["src"].startswith("data:image/svg+xml;utf8,"))
		self.assertIn("1200", img["attributes"]["src"])
		self.assertIn("%23d6aaa8", img["attributes"]["src"])
		self.assertNotIn("placehold.co", bg["baseStyles"]["backgroundImage"])
		self.assertEqual(clean["attributes"]["src"], "/files/gen_1.png")


class TestReadableText(unittest.TestCase):
	"""The text token reads on the background token (site_builder.ensure_readable_text)."""

	def test_a_dark_text_on_a_dark_background_turns_light(self):
		from builder.site_ai.nora.site_builder import ensure_readable_text

		palette = {"x-background": "#1b1f24", "x-text": "#1a1a1a"}
		with patch("frappe.db.exists", return_value=False):
			self.assertEqual(ensure_readable_text("x", palette), "#f5f5f5")
		self.assertEqual(palette["x-text"], "#f5f5f5")
		light = {"x-background": "#faf7f2", "x-text": "#f0ede8"}
		with patch("frappe.db.exists", return_value=False):
			self.assertEqual(ensure_readable_text("x", light), "#1a1a1a")
		fine = {"x-background": "#faf7f2", "x-text": "#3f3833"}
		self.assertIsNone(ensure_readable_text("x", fine))


class TestCardContrast(unittest.TestCase):
	"""A card wears the chrome's surface, not the section behind it (contrast.py)."""

	def test_light_text_on_a_card_of_a_dark_section_is_repaired(self):
		from builder.site_ai.nora.contrast import repair_contrast

		# a theme that paints its cards white on a dark site: the palette names that surface
		palette = {"x-background": "#1b1f24", "x-text": "#f5f5f5", "x-primary": "#1b1f24", "surface": "#ffffff"}
		card = {"element": "div", "classes": ["u-card", "u-card--flat"], "baseStyles": {}, "children": [{"element": "h3", "baseStyles": {"color": "var(--x-text)"}, "innerHTML": "Sélection exigeante"}]}
		section = {"element": "section", "baseStyles": {"backgroundColor": "var(--x-background)"}, "children": [card]}
		fixes = repair_contrast([section], palette)
		self.assertTrue(fixes)
		self.assertNotEqual(card["children"][0]["baseStyles"]["color"], "var(--x-text)")
		# without one, the card wears the site's dark background (--surface-color), where light text reads
		dark_card = {"element": "div", "classes": ["u-card"], "baseStyles": {}, "children": [{"element": "h3", "baseStyles": {"color": "var(--x-text)"}, "innerHTML": "Sélection exigeante"}]}
		dark_site = {k: v for k, v in palette.items() if k != "surface"}
		repair_contrast([{"element": "section", "baseStyles": {"backgroundColor": "var(--x-background)"}, "children": [dark_card]}], dark_site)
		self.assertEqual(dark_card["children"][0]["baseStyles"]["color"], "var(--x-text)")

	def test_a_repeater_template_bound_to_data_counts_as_text(self):
		from builder.site_ai.nora.contrast import repair_contrast

		palette = {"x-background": "#1b1f24", "x-text": "#f5f5f5", "x-primary": "#1b1f24"}
		template = {"element": "div", "classes": ["u-card"], "baseStyles": {"backgroundColor": "#fefefe"}, "children": [{"element": "h3", "baseStyles": {"color": "var(--x-text)"}, "dynamicValues": [{"key": "title", "property": "innerHTML", "type": "key"}]}]}
		repeater = {"element": "div", "isRepeaterBlock": True, "dataKey": {"key": "reasons"}, "children": [template]}
		section = {"element": "section", "baseStyles": {"backgroundColor": "var(--x-background)"}, "children": [repeater]}
		self.assertTrue(repair_contrast([section], palette))
		self.assertNotEqual(template["children"][0]["baseStyles"]["color"], "var(--x-text)")
