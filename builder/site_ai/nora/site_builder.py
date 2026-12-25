# //// Neoffice — added file (no upstream equivalent): the site pipeline behind the generate_site tool.
"""The site pipeline behind the generate_site tool.

Our orchestration (brief with design intelligence, design tokens, site chrome,
multi-profile scoping, menu, images) on upstream's page engine: every page is
YAML written by the heavy model under GENERATION_YAML (yaml_prompt.py) and expanded by
builder.ai.page_writer, so the result is a page the editor agent edits with
its own conventions. Runs inside the agent's turn (a server tool), reporting
progress on the chat channel and in the generation status cache.
"""

from __future__ import annotations

import json
import re
import time
import unicodedata
from urllib.parse import quote

import frappe
from frappe import _
from frappe.utils import now

from builder.shop_routes import get_listing_route, has_shop  # //// Neoffice — see _webshop_installed
from builder.site_ai.nora import (
    held_pages,  # //// Neoffice — a refused page, held then published, see held_pages.py
    legal,  # //// Neoffice — the legal pages, see legal.py
    thinking,  # //// Neoffice — how hard the host's model thinks at each step, see thinking.py
)
from builder.site_ai.nora.contrast import palette_roles
from builder.site_ai.nora.page_form import ensure_form, made_to_book, wants_form  # //// Neoffice — see page_form.py
from builder.site_editor.sales_terms import shop_terms  # //// Neoffice — see write_page, the terms page

PLACEHOLDER = "https://placehold.co/{w}x{h}/e5e7eb/9ca3af/png?text={text}"

# title (lower, accents stripped) -> (route, page type)
KNOWN_PAGES = {
    "accueil": ("home", "accueil"), "home": ("home", "accueil"), "index": ("home", "accueil"),
    "a propos": ("about", "about"), "about": ("about", "about"), "qui sommes-nous": ("about", "about"),
    # //// Neoffice — the French titles of a company page (2026-11-01): the table knew the German "das Unternehmen" and not "L'entreprise", which came out a
    # //// generic page, offered neither the team nor the timeline. `_bare` drops the apostrophe, hence "lentreprise"
    "lentreprise": ("about", "about"), "entreprise": ("about", "about"), "notre entreprise": ("about", "about"),
    "notre histoire": ("about", "about"), "qui nous sommes": ("about", "about"),
    "services": ("services", "services"), "prestations": ("services", "services"),
    "contact": ("contact", "contact"),
    "faq": ("faq", "faq"),
    "equipe": ("team", "team"), "team": ("team", "team"), "lequipe": ("team", "team"), "notre equipe": ("team", "team"),
    "blog": ("blog", "blog"), "articles": ("blog", "blog"), "actualites": ("blog", "blog"),
    "temoignages": ("testimonials", "testimonials"), "testimonials": ("testimonials", "testimonials"),
    "boutique": ("shop", "shop"), "shop": ("shop", "shop"), "produits": ("shop", "shop"),
    "tarifs": ("pricing", "pricing"), "pricing": ("pricing", "pricing"),
    "projets": ("projects", "portfolio"), "portfolio": ("projects", "portfolio"), "realisations": ("projects", "portfolio"),
    "fonctionnalites": ("features", "features"), "features": ("features", "features"),
    # //// Neoffice — the legal pages are pages like the others (2026-09-15): a shop that carries
    # //// neither its terms nor its privacy policy cannot trade — no payment provider and no ad
    # //// network accepts it — so they are planned, written and linked in the footer like the rest.
    "conditions generales": ("terms-conditions", "legal"), "conditions generales de vente": ("terms-conditions", "legal"),
    "cgv": ("terms-conditions", "legal"), "cgu": ("terms-conditions", "legal"),
    "terms": ("terms-conditions", "legal"), "terms conditions": ("terms-conditions", "legal"),
    "terms and conditions": ("terms-conditions", "legal"), "agb": ("terms-conditions", "legal"),
    "politique de confidentialite": ("privacy-policy", "legal"), "confidentialite": ("privacy-policy", "legal"),
    "privacy": ("privacy-policy", "legal"), "privacy policy": ("privacy-policy", "legal"),
    "datenschutz": ("privacy-policy", "legal"),
    "mentions legales": ("legal-notice", "legal"), "legal notice": ("legal-notice", "legal"),
    "impressum": ("legal-notice", "legal"),
}

# //// Neoffice — the titles of the other two languages of the generator (2026-10-23). Only French and English titles were known: a German
# //// site's "Startseite" was no home (typed "generic", routed "startseite", no hero, and the root of the site served the instance's own
# //// default page), its "Leistungen" no services page, its "Über uns" no about page. Every title is the bare form (lower case, no accent).
# //// The routes stay the canonical ones, as for a French site ("Prestations" is /services).
_OTHER_LANGUAGE_PAGES = {
    ("home", "accueil"): ("startseite", "start", "willkommen", "hauptseite", "pagina iniziale", "pagina principale", "benvenuti"),
    ("about", "about"): ("uber uns", "ueber uns", "wer wir sind", "unser unternehmen", "das unternehmen", "uber das unternehmen", "chi siamo", "la nostra storia", "su di noi"),
    ("services", "services"): ("leistungen", "dienstleistungen", "angebot", "unsere leistungen", "unser angebot", "leistungsangebot", "servizi", "prestazioni", "i nostri servizi", "cosa facciamo"),
    ("contact", "contact"): ("kontakt", "kontaktieren sie uns", "kontaktformular", "contatti", "contatto", "contattaci", "contattateci"),
    ("faq", "faq"): ("haufige fragen", "fragen und antworten", "domande frequenti"),
    ("team", "team"): ("unser team", "das team", "il team", "il nostro team", "squadra"),
    ("blog", "blog"): ("neuigkeiten", "aktuelles", "news", "magazin", "novita", "notizie", "attualita"),
    ("testimonials", "testimonials"): ("kundenstimmen", "kundenmeinungen", "bewertungen", "testimonianze", "recensioni"),
    ("shop", "shop"): ("onlineshop", "online-shop", "webshop", "produkte", "negozio", "negozio online", "shop online", "prodotti"),
    ("pricing", "pricing"): ("preise", "tarife", "preisliste", "unsere preise", "prezzi", "tariffe", "listino prezzi"),
    ("projects", "portfolio"): ("projekte", "unsere projekte", "referenzen", "referenzprojekte", "galerie", "progetti", "i nostri progetti", "realizzazioni", "referenze"),
    ("features", "features"): ("funktionen", "eigenschaften", "funzionalita", "caratteristiche"),
    ("terms-conditions", "legal"): ("allgemeine geschaftsbedingungen", "allgemeine geschaeftsbedingungen", "nutzungsbedingungen", "condizioni generali", "condizioni generali di vendita", "termini e condizioni"),
    ("privacy-policy", "legal"): ("datenschutzerklarung", "datenschutzerklaerung", "datenschutzhinweise", "informativa sulla privacy", "informativa privacy"),
    ("legal-notice", "legal"): ("note legali",),
}
KNOWN_PAGES.update({title: page for page, titles in _OTHER_LANGUAGE_PAGES.items() for title in titles})

# a section asking for proof, figures, prices or people is filled from the brief or left out: asked
# for "proof: testimonials, figures" and "three plans side by side", a practice about to open came
# out with a patient's testimonial, three prices and a "most chosen" badge, and its contact page
# with a drawn access map showing a street address nobody gave (2026-09-13)
SECTION_PLANS = {
    "accueil": [
        "hero: the site's promise in one line, a supporting sentence and the main CTA",
        "three or four value propositions with Lucide icons",
        "the featured services or products, one card each",
        "an about teaser with a photo and a link to the About page",
        "proof, only what the brief gives: its testimonials, figures, clients or partners by name (no such section when it gives none)",
        "a final CTA band",
    ],
    "about": ["the story and the mission", "values, three of them", "the team or the founder", "milestones or key figures the brief gives (none when it gives none)", "a CTA"],
    "services": ["the services, one detailed card each", "how it works in three steps", "what is included / packages", "three FAQ entries", "a CTA"],
    "contact": [
        "the contact details from BUSINESS DATA, verbatim: address, phone, email, opening hours",
        "a contact form: name, email, message, one submit button",
        "how to find the place, in words, from the address in BUSINESS DATA",
        "a CTA to call or write",
    ],
    "faq": ["an intro line", "eight questions and answers grouped by theme", "a CTA to contact"],
    "team": ["an intro", "the team members the brief names, as cards with photo placeholders", "a CTA to contact"],
    "blog": ["an intro", "three article teasers with placeholder photos", "a newsletter or CTA band"],
    "testimonials": ["an intro", "the testimonials the brief gives, one card each (without any: an invitation to share one, never a made-up quote)", "a CTA"],
    "shop": ["an intro to the catalogue", "featured products with placeholders", "why buy here", "a CTA to the shop's products list"],
    "pricing": ["an intro", "the prices the brief gives, as plans or a list (without prices in the brief: how prices are set and how to get one, no amount)", "what is included", "FAQ", "a CTA"],
    "portfolio": ["an intro", "a project grid with placeholder photos", "the way of working", "a CTA"],
    "features": ["an intro", "the features as an alternating rows layout with icons", "a comparison, or figures the brief gives", "a CTA"],
    "one_page": ["hero", "services", "about", "proof the brief gives (none when it gives none)", "contact details and form", "final CTA"],
    "generic": ["an intro", "the page's content in two or three sections", "a CTA"],
    # //// Neoffice — a legal page is read, not looked at (2026-09-15): no hero, no photograph, no
    # //// CTA band. Headings and paragraphs, numbered clauses, and the merchant's own details from
    # //// BUSINESS DATA — never a company number, a jurisdiction or a provider nobody gave.
    "legal": [
        "an intro: what this document covers and the date it takes effect",
        "the clauses, each one a heading and its paragraphs, numbered, in the order the law of the "
        "site's country reads them",
        "who to write to: the details from BUSINESS DATA, verbatim",
    ],
    # //// Neoffice — a legal page is one column of reading (2026-09-15): written with the site's
    # //// two-column habit, the first one came out with its clauses squeezed into the left third
    # //// of the screen and the right half empty, and a numeral of the logo stamped over every
    # //// heading. The plan above is the content; this is its shape.
}

# //// Neoffice ▼▼▼ — an image-led site: the photographs carry the page and the copy steps
# //// back to names and a line. A brief saying "less is more", "not much text", "people
# //// consume through the image" still got the standard plan above: value propositions
# //// with icons, testimonials, an about teaser, every one of them a paragraph
# //// (2026-09-10). These plans build the same pages out of pictures.
# //// Neoffice — few words is not few shapes (2026-09-15). These plans were a stack of full-bleed
# //// photographs with a black bar under each name, on every page: "c'est comme si on n'avait jamais
# //// travaillé sur une cohérence graphique". The copy stays minimal; the composition comes back —
# //// tiles of unequal weight, a two-column band, a quiet strip — and a name sits ON its photograph.
IMAGE_LED_PLANS = {
    "accueil": [
        "hero: one full-bleed photograph, the site's name or promise in two to five words over it, one button",
        "who they are: a short introduction, a heading of a few words and two or three lines saying what the place "
        "is and what it carries — a visitor who lands here must know what this is",
        "the categories, segments or collections the activity names, as photo tiles of unequal weight — one large "
        "beside smaller ones — each showing its name ON the photograph over a veil, never in a bar under it",
        "a two-column band: a statement of three to eight words in large type on one side, one photograph on the other",
        "the brands the brief names, as one quiet row of their names (no such section when it names none)",
        "one wide photograph with a single short line over it (at most twelve words)",
        "a closing band: one line and one button",
    ],
    "shop": [
        "the collections as photo tiles of unequal weight, each name ON its photograph",
        "a strip of products",
        "a two-column band: one short line beside one photograph",
        "one line and a button",
    ],
    "about": [
        "one large photograph of the people, with the name or one short line over it",
        "two columns: three short lines on who they are on one side, one photograph on the other",
        "the categories or segments the brief names, one photo tile each, the name ON the photograph",
        "a quiet strip: the brands the brief names, or three short facts it gives (nothing invented; none given: no such section)",
        "one line and a button",
    ],
    "contact": ["the contact details from BUSINESS DATA, verbatim, with no introduction", "a contact form: name, email, message, one submit button"],
    "generic": [
        "one large photograph with the page's point in one line over it",
        "the content as photo tiles with short captions, each caption ON its photograph",
        "a two-column band: one short line beside one photograph",
        "one line and a button",
    ],
}
# //// Neoffice — a brands page shows the brands the brief names (2026-09-14): given inside the
# //// activity, they never reached an image-led brands page, which laid out the site's segments
# //// and named no brand. The categories keep their tiles below, where the home's tiles lead.
BRAND_WORDS = re.compile(r"\bbrands?\b|\bmarques?\b|\bmarken\b", re.I)
BRAND_PLAN = [
    "an intro line",
    "the brands the brief names, one card each: the brand's name as its title and one line on what it makes",
    "the categories the brief names, one card each with its photograph (none named: no such section)",
    "a CTA",
]
BRAND_PLAN_IMAGE_LED = [
    "the brands the brief names, as a grid of cards, two or three to a row: the brand's name as the card's title, "
    "one short line under it, and its logo when the brief gives one",
    "one wide photograph with a single short line over it",
    "the categories the brief names, one photo tile each, the name ON the photograph (none named: no such section)",
    "one line and a button",
]


def brands_page(page: dict) -> bool:
    return page.get("type") == "brands" or bool(BRAND_WORDS.search(f"{page.get('title', '')} {page.get('route', '')}"))


# a page that is text by nature keeps its own plan whatever the density
TEXT_BY_NATURE = {"faq", "blog", "legal"}

# the words of a brief, or of the chosen direction, that ask for less copy
MINIMAL_COPY_WORDS = re.compile(
    r"less is more|not much text|little text|no text|almost no text|minimal (?:text|copy)|image[- ]led|"
    r"photo(?:graph)?[- ]first|through the image|peu de texte|moins de texte|pas (?:besoin )?d['’]autant de texte|par l['’]image",
    re.I,
)


def wants_minimal_copy(*texts) -> bool:
    """True when the brief asks for the pictures to carry the page and the copy to step back."""
    return any(MINIMAL_COPY_WORDS.search(str(t or "")) for t in texts)


def page_word_count(blocks: list) -> int:
    """The words a visitor reads on a page (headings, paragraphs, buttons), templates aside."""
    count = 0

    def walk(block: dict) -> None:
        nonlocal count
        text = re.sub(r"\{\{.*?\}\}|\{%.*?%\}|<[^>]+>", " ", str(block.get("innerHTML") or ""))
        count += len(re.findall(r"[^\W\d_]{2,}", text))
        for child in block.get("children") or []:
            walk(child)

    for block in blocks or []:
        walk(block)
    return count
# //// Neoffice ▲▲▲

CLASS_CONTRACT = (
    "set `classes` on the matching elements: buttons ['u-btn', 'u-btn--primary'] (or --secondary / --outline / --ghost), "
    "cards ['u-card'] (add 'u-card--raised' or 'u-card--flat'), photos and media frames ['u-media'], form fields ['u-input'], "
    "a wrapper that puts text over a photo ['u-over-image'] (add --bottom, --diagonal, --soft, or --center for copy in the middle), a set of 2 to 4 equal items "
    "(cards, stats, steps, logos) in a container ['u-grid', 'u-grid--3'] (--2, --3 or --4) with NO gridTemplateColumns of its own: "
    "the site lays it out on every screen. "
    # //// Neoffice — the design system's accordion (theme_variables.html, .u-faq, 2026-09-29)
    "Questions and answers fold: a container ['u-faq'] holding one `details` element per question, its first child a `summary` "
    "with the question, the answer after it; the site draws the rules and the open/close marker. "
    "These classes carry the site's corners, elevation, hover, motion and grids, so do not "
    "hand-write borderRadius, boxShadow, hover rules or the columns of such a set."
)

LAYOUT_BY_TONE = {
    "professional": "editorial-grid",
    "elegant": "split-screen",
    "bold": "poster-brutalist",
    "playful": "bento",
    "minimal": "classic-centered",
}


def _slug(text: str) -> str:
    text = frappe.utils.strip_html(text or "")
    text = "".join(c for c in __import__("unicodedata").normalize("NFKD", text) if not __import__("unicodedata").combining(c))
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _bare(text: str) -> str:
    """lower-cased, accents stripped, punctuation trimmed: the lookup key of KNOWN_PAGES"""
    text = "".join(c for c in __import__("unicodedata").normalize("NFKD", text or "") if not __import__("unicodedata").combining(c))
    return re.sub(r"[^a-z0-9 -]+", "", text.lower()).strip()


NO_LOGO_WORDS = {"", "none", "null", "no", "non", "aucun", "aucune", "skip", "pas de logo"}


def clean_logo(value) -> str | None:
    """The logo argument as a path or URL, or None: the model answers "none" in words
    when the user skipped the logo, and a truthy "none" used to reach the brief as an
    image to analyse (neoffice-maintenance #296)."""
    text = str(value or "").strip()
    if text.lower() in NO_LOGO_WORDS:
        return None
    return text if text.startswith(("/", "http://", "https://", "data:")) else None


def pages_by_name(pages: list[dict], created: list[dict]) -> list[dict]:
    """The page specs (title, route, type) of the pages that were written, keyed later by
    the Builder Page name they got, so a revision pass can rebuild a page from its brief.

    A page is found by the route it was PLANNED under: one written beside a kept page that
    holds its route is suffixed ("about-d0ec"), and matching on that route left three
    pages of four out of the visual check's revision pass (2026-09-11)."""
    by_route = {p["route"]: p for p in pages}
    out = []
    for item in created:
        spec = by_route.get(item.get("planned") or "")
        spec = spec or by_route.get(item["route"].strip("/")) or by_route.get("home" if item["route"] in ("/", "/home") else item["route"].strip("/"))
        if spec:
            out.append({**spec, "name": item["name"]})
    return out


def pages_to_replace(classes: dict, replace_existing: str, routes: set[str] | None = None) -> list[str]:
    """The existing pages a build replaces: the untouched AI pages unless the user keeps
    everything ('none'), the hand-made ones too only when they said so ('force').

    'keep_edited' is what "keep them" means after a CONFIRM_NEEDED: the hand-made pages
    stay and the rest goes as usual. Answered with 'none', a question about one page kept
    the whole previous site beside the new one: two home pages, the new pages' routes
    suffixed, their calls to action on the old contact page (2026-09-11).

    //// Neoffice — `routes` added 2026-09-15: a build of ONE page asked to replace what it
    replaces, and got back every AI page of the site. Rebuilding a privacy policy would have
    deleted the home, the brands, the about and the contact to write it — with the default
    setting, and without a word. When the build writes only part of the site (scope="pages"),
    it replaces only the routes it writes; the rest is not its business."""
    if replace_existing == "none":
        return []
    pages = list(classes.get("untouched") or [])
    if replace_existing == "force":
        pages += list(classes.get("protected") or [])
    if routes is not None:
        pages = [p for p in pages if str(p.get("route") or "").strip("/") in routes]
    return [p["name"] for p in pages]


def moved_routes(created: list[dict]) -> dict[str, str]:
    """Planned route -> the route the page really got, for the pages suffixed at write
    time because a kept page held their route. The home page answers for "/" as well."""
    moved: dict[str, str] = {}
    for item in created:
        planned = (item.get("planned") or "").strip("/")
        if not planned or f"/{planned}" == item["route"]:
            continue
        moved[f"/{planned}"] = item["route"]
        if planned in ("home", "index"):
            moved["/"] = item["route"]
    return moved


def _repoint_moved_links(created: list[dict], moved: dict[str, str]) -> dict[str, list[str]]:
    """Rewrite the new pages' links to the routes their targets really got. The stored
    fingerprint follows, or the page would read as edited by hand at the next build."""
    from builder.api import _blocks_fingerprint
    from builder.site_ai.nora.buttons import remap_routes

    edits: dict[str, list[str]] = {}
    for item in created:
        draft, published = frappe.db.get_value("Builder Page", item["name"], ["draft_blocks", "blocks"])
        changes = {}
        for field, raw in (("draft_blocks", draft), ("blocks", published)):
            try:
                blocks = json.loads(raw or "[]")
            except ValueError:
                continue
            done = remap_routes(blocks if isinstance(blocks, list) else [blocks], moved)
            if done:
                changes[field] = json.dumps(blocks)
                edits.setdefault(item["title"], []).extend(done)
        if changes:
            changes["ai_blocks_hash"] = _blocks_fingerprint(changes.get("draft_blocks") or draft or changes.get("blocks") or published)
            frappe.db.set_value("Builder Page", item["name"], changes, update_modified=False)
    return edits


def normalise_pages(pages: list, site_type: str) -> list[dict]:
    """Every page gets a route and a type; the home page comes first."""
    out, seen = [], set()
    for raw in pages or []:
        if isinstance(raw, str):
            raw = {"title": raw}
        title = (raw.get("title") or "").strip()
        if not title:
            continue
        known_route, ptype = KNOWN_PAGES.get(_bare(title), (None, None))
        # //// Neoffice — a page made to be written to (its title says book, reserve, quote...) is a contact page: it is offered the
        # //// contact form and the plan plans it (page_form.py, 2026-10-21: a restaurant's booking page, typed "generic", had no form)
        if ptype is None and wants_form(_bare(title)):
            ptype = "contact"
        # the home page keeps its canonical route whatever the model proposed: on the
        # B2C regeneration the model sent route "accueil" for Accueil, so the home
        # page lost its "home" route and everything keyed on it (the host page, the
        # profile's home_page, the hero brief). Every other page keeps the route the
        # model proposed (the French "a-propos" over the canonical "about"): forced to
        # the canonical one, the model "corrected" the routes after the build of a
        # reseller site and renamed the open page, the home, to a-propos (2026-09-09)
        # //// Neoffice — see reasoning above; every page but home now keeps the model's proposed route instead of always falling back to the canonical one (2d78d71d "fix(nora): includes written as offered, routes honoured but home, and the build's routes stated as final")
        proposed = _slug(str(raw.get("route") or "").strip("/")) if raw.get("route") else ""
        route = "home" if known_route == "home" else (proposed or known_route or _slug(title))
        # the canonical type wins as well: with the model's own label ("form", "contact-page")
        # the Contact page of the B2B regeneration got no includes and no CTA link
        ptype = ptype or raw.get("type") or "generic"
        if site_type == "one_page" and route == "home":
            ptype = "one_page"
        if route in seen:
            continue
        seen.add(route)
        page = {"title": title, "route": route, "type": ptype}
        # //// Neoffice — the example page it is made from, as the model named it (examples.matching_page, 18.11)
        if isinstance(raw.get("example_page"), str) and raw["example_page"].strip():
            page["example_page"] = raw["example_page"].strip()[:120]
        out.append(page)
    if not out:
        from builder.api import DEFAULT_PAGES_BY_SITE_TYPE

        out = [dict(p) for p in DEFAULT_PAGES_BY_SITE_TYPE.get(site_type, DEFAULT_PAGES_BY_SITE_TYPE["vitrine"])]
    out.sort(key=lambda p: 0 if p["route"] == "home" else 1)
    return out


# //// Neoffice — every site has an About page (Jérémy, 2026-11-01: the five first complete sites had none under that name, their menus held two links and read empty). A list
# //// of pages that holds none gets one, before its contact page; the single-page site carries it as a section of its own.
ABOUT_TITLES = {"fr": "À propos", "en": "About", "de": "Über uns", "it": "Chi siamo"}


def with_about_page(pages: list[dict], site_type: str, language: str) -> list[dict]:
    """The pages of a site, its About page among them."""
    if site_type == "one_page" or any(page.get("type") == "about" for page in pages):
        return pages
    about = {"title": ABOUT_TITLES.get((language or "").split("-")[0], ABOUT_TITLES["en"]), "route": "about", "type": "about"}
    if any(page.get("route") == about["route"] for page in pages):
        return pages
    place = next((i for i, page in enumerate(pages) if page.get("type") == "contact"), len(pages))
    return [*pages[:place], about, *pages[place:]]


def token_prefix(name: str) -> str:
    words = [w for w in re.split(r"[^a-z0-9]+", _bare(name)) if w]
    if len(words) >= 2:
        prefix = "".join(w[0] for w in words)[:6]
    else:
        prefix = (words[0] if words else "site")[:8]
    return prefix or "site"


def unique_token_prefix(name: str, profile: str | None) -> str:
    """The prefix of a site's tokens, distinct from the prefix of every other site of the instance.

    //// Neoffice — added (2026-10-22). The prefix is the initials of the site's name ("Chez Paul" and "Café Pierre" are both
    `cp`), and the tokens of a prefix are the colours and the fonts of whichever site holds it: the second site's build rewrote the
    first one's six tokens, and the first site changed colour with nobody touching it. A site whose initials are already held by the
    chrome of ANOTHER site takes a short suffix from its own name (stable: the same site gets the same prefix on every rebuild, and a
    site that already holds its initials keeps them)."""
    import hashlib

    base = token_prefix(name)
    own = ("Website Header Footer Variant", profile) if profile else ("Website Header Footer Config", "Website Header Footer Config")
    holders: list[tuple[str, str]] = []
    try:
        if frappe.db.exists("DocType", "Website Header Footer Variant"):
            holders += [("Website Header Footer Variant", n) for n in frappe.get_all("Website Header Footer Variant", filters={"token_prefix": base}, pluck="name")]
        if frappe.db.get_single_value("Website Header Footer Config", "token_prefix") == base:
            holders.append(("Website Header Footer Config", "Website Header Footer Config"))
    except Exception:
        return base
    if all(holder == own for holder in holders):
        return base
    return base + hashlib.md5((profile or name).encode("utf-8")).hexdigest()[:3]


def choose_layout_system(style_direction: str, brief) -> str:
    s = (style_direction or "").lower()
    for word, system in (
        ("editorial", "editorial-grid"), ("éditorial", "editorial-grid"), ("grille", "editorial-grid"),
        ("poster", "poster-brutalist"), ("affirm", "poster-brutalist"), ("brut", "poster-brutalist"),
        ("bento", "bento"), ("mosa", "bento"),
        ("split", "split-screen"), ("scind", "split-screen"),
        ("classi", "classic-centered"), ("sobre", "classic-centered"), ("clair", "classic-centered"), ("clean", "classic-centered"),
        ("zine", "zine-collage"), ("collage", "zine-collage"),
        ("stage", "single-object stage"), ("produit", "single-object stage"),
    ):
        if word in s:
            return system
    return LAYOUT_BY_TONE.get(getattr(brief, "site_tone", "") or "", "editorial-grid")


COLOR_LITERAL = re.compile(r"^(#[0-9a-fA-F]{3,8}|rgba?\(|hsla?\()")


def _color(*candidates: str, fallback: str) -> str:
    """The first candidate that is a literal colour. A default brief carries CSS
    variable references (var(--muted-color)) that would leave a token pointing at
    nothing on the published page."""
    for value in candidates:
        value = (value or "").strip()
        if value and COLOR_LITERAL.match(value):
            return value
    return fallback


def palette_values(prefix: str) -> dict[str, str]:
    """The colour tokens of the site by id (nt2-primary -> #C68E3F): what the
    contrast repair resolves var(--id) against, and what the brief's light/dark
    line is computed from."""
    values = {}
    for key in ("primary", "secondary", "background", "text", "accent"):
        value = frappe.db.get_value("Builder Token", f"{prefix}-{key}", "value")
        if value:
            values[f"{prefix}-{key}"] = value
    return values


# //// Neoffice — the text token must read on the background token: the brief of a reseller site gave a dark site a dark text (#1a1a1a on #1b1f24) and every page frappe renders itself (login, shop, account request) came out unreadable (be2042bd "fix(nora): the text token reads on the background token")
def ensure_readable_text(prefix: str, palette: dict) -> str | None:
    """The text token must read on the background token: the brief of a reseller site gave a
    dark site a dark text (#1a1a1a on #1b1f24), and every page frappe renders itself
    (login, shop, account request) came out unreadable (2026-09-09). Below the WCAG
    ratio the text becomes near-white on a dark background, near-black on a light one.
    Returns the new value, None when nothing moved."""
    from builder.site_ai.nora.contrast import MIN_RATIO, contrast, luminance, parse_color

    bg, text = parse_color(palette.get(f"{prefix}-background"), palette), parse_color(palette.get(f"{prefix}-text"), palette)
    if not bg or not text or contrast(text, bg) >= MIN_RATIO:
        return None
    value = "#f5f5f5" if luminance(bg) < 0.4 else "#1a1a1a"
    doc_id = f"{prefix}-text"
    if frappe.db.exists("Builder Token", doc_id):
        doc = frappe.get_doc("Builder Token", doc_id)
        doc.value = value
        doc.save(ignore_permissions=True)
        frappe.db.commit()
    palette[doc_id] = value
    return value


def mint_accent_token(prefix: str, group: str, value: str) -> str:
    """The seventh token, minted from the first page that leans on a colour of its own
    (see accent.py). Returns the handle."""
    doc_id = f"{prefix}-accent"
    label = f"{group} Accent"
    if frappe.db.exists("Builder Token", doc_id):
        doc = frappe.get_doc("Builder Token", doc_id)
        doc.update({"type": "Color", "value": value, "token_name": label, "group": group})
        doc.save(ignore_permissions=True)
    else:
        frappe.get_doc({"doctype": "Builder Token", "token_name": label, "type": "Color", "value": value, "group": group}).insert(
            ignore_permissions=True, set_name=doc_id
        )
    frappe.db.commit()
    return f"var(--{doc_id})"


def mint_tokens(prefix: str, group: str, brief, primary: str, secondary: str) -> dict:
    """Six Builder Tokens with stable ids: the site's design system, referenced by
    the pages as var(--<prefix>-<key>) and by the chrome through its aliases."""
    backgrounds = getattr(brief, "section_backgrounds", None) or []
    spec = [
        ("primary", "Color", _color(primary, getattr(brief, "primary_color", ""), fallback="#1a1a1a")),
        ("secondary", "Color", _color(secondary, getattr(brief, "secondary_color", ""), fallback="#444444")),
        ("background", "Color", _color(backgrounds[0] if backgrounds else "", fallback="#ffffff")),
        ("text", "Color", _color(getattr(brief, "body_color", ""), getattr(brief, "heading_color", ""), fallback="#1a1a1a")),
        ("font-heading", "Font", getattr(brief, "heading_font", "") or "Inter"),
        ("font-body", "Font", getattr(brief, "body_font", "") or "Inter"),
    ]
    handles = {}
    for key, ttype, value in spec:
        doc_id = f"{prefix}-{key}"
        label = f"{group} {key.replace('-', ' ').title()}"
        _write_token(doc_id, label, ttype, value, group)
        handles[key] = f"var(--{doc_id})"
    frappe.db.commit()
    return handles


# //// Neoffice — a token collision does not kill a build (2026-09-15). Two builds running at once on
# //// the same instance — two operators, or one relaunched — write the same six token documents, and
# //// the loser died on TimestampMismatchError in step 4, twenty-five minutes of work thrown away for
# //// a colour that both were writing the same way. The write is retried on the fresh document.
def _write_token(doc_id: str, label: str, ttype: str, value, group: str) -> None:
    """Writes one Builder Token, retrying once on a concurrent write."""
    fields = {"type": ttype, "value": value, "token_name": label, "group": group}
    for attempt in (1, 2):
        try:
            if frappe.db.exists("Builder Token", doc_id):
                doc = frappe.get_doc("Builder Token", doc_id)
                doc.update(fields)
                doc.save(ignore_permissions=True)
            else:
                frappe.get_doc({"doctype": "Builder Token", **fields}).insert(ignore_permissions=True, set_name=doc_id)
            return
        except (frappe.TimestampMismatchError, frappe.DuplicateEntryError):
            if attempt == 2:
                raise
            frappe.db.rollback()


# //// Neoffice ▼▼▼ — the site grid the chrome shares with the pages (2026-09-14). Header, footer and top
# //// page band sat on 1280 px / 24 px while an editorial grid's pages sat on 1440 px / 48 px: a 36 px
# //// staircase at 1400 px, and 16 px against 24 px on a phone. The container of each layout system
# //// (builder/ai/prompts.py, "Layout systems") becomes three Dimension tokens that the chrome reads
# //// (theme_variables.html) and that the pages are told to use (site_grid_line).
SITE_GRIDS = {
    "editorial-grid": ("1440px", "48px"),
    "classic-centered": ("1200px", "64px"),
    "bento": ("1280px", "24px"),
}
DEFAULT_GRID = ("1280px", "24px")
# the craft floor's section padding on a phone, '64px 24px' (builder/ai/prompts.py)
PHONE_GUTTER = "24px"


def site_grid(layout_system: str) -> dict:
    """The container width, the gutter and the phone gutter of a layout system."""
    width, gutter = SITE_GRIDS.get(layout_system, DEFAULT_GRID)
    return {"container": width, "gutter": gutter, "gutter-phone": PHONE_GUTTER}


def mint_grid_tokens(prefix: str, group: str, layout_system: str) -> dict:
    """The site grid as three Dimension tokens with stable ids; returns their handles."""
    handles = {}
    for key, value in site_grid(layout_system).items():
        doc_id = f"{prefix}-{key}"
        label = f"{group} {key.replace('-', ' ').title()}"
        if frappe.db.exists("Builder Token", doc_id):
            doc = frappe.get_doc("Builder Token", doc_id)
            doc.update({"type": "Dimension", "value": value, "token_name": label, "group": group})
            doc.save(ignore_permissions=True)
        else:
            frappe.get_doc(
                {"doctype": "Builder Token", "token_name": label, "type": "Dimension", "value": value, "group": group}
            ).insert(ignore_permissions=True, set_name=doc_id)
        handles[key] = f"var(--{doc_id})"
    frappe.db.commit()
    return handles


def site_grid_line(handles: dict) -> str:
    """The page brief's line on the site grid, when the site has one."""
    if not handles.get("container"):
        return ""
    return (
        f"SITE GRID: when a section has an inner container, it is maxWidth {handles['container']}, margin '0 auto', "
        f"paddingLeft and paddingRight {handles['gutter']} (m_style {handles['gutter-phone']}). The header, the top page "
        "band and the footer sit on this grid, so the content lines up with them."
    )
# //// Neoffice ▲▲▲


def placeholder_photos(page: dict, activity: str, categories=(), listing: bool = False) -> list[str]:
    """The photo slots a page is written with when the client gave no photograph. The home and
    the page that lists the offer get one per category besides: given two for four services, a
    practice's services grid came out with photos on some cards and icons on the others
    (2026-09-13)."""
    subject = (activity or "").strip()[:60] or page["title"]
    shots = {
        "accueil": [f"{subject}, hero", f"{subject}, in action", f"{subject}, team"],
        "about": [f"{subject}, at work", f"{subject}, workshop"],
        "services": [f"{subject}, service detail", f"{subject}, result"],
        "contact": [f"{subject}, storefront", f"{subject}, welcome"],
        "team": [f"{subject}, team member portrait", f"{subject}, team member portrait 2", f"{subject}, team member portrait 3"],
        "blog": [f"{subject}, article 1", f"{subject}, article 2", f"{subject}, article 3"],
        "portfolio": [f"{subject}, project 1", f"{subject}, project 2", f"{subject}, project 3", f"{subject}, project 4"],
        "shop": [f"{subject}, product 1", f"{subject}, product 2", f"{subject}, product 3"],
        "one_page": [f"{subject}, hero", f"{subject}, in action", f"{subject}, storefront"],
    }.get(page["type"], [f"{subject}, {page['title']}"])
    # one slot per category where the categories are shown, after the page's first photograph
    if categories and (page["type"] == "accueil" or listing):
        shots = [shots[0], *(f"{subject}, {name}" for name in categories), *shots[1:2]]
    urls = []
    for i, text in enumerate(shots):
        w, h = (1600, 900) if i == 0 else (1200, 800)
        urls.append(PLACEHOLDER.format(w=w, h=h, text=quote(text)))
    return urls


# The client's own photographs go to the page that shows them. Written with three generic
# placeholders matched afterwards, an image-led home dropped its category wall and placed
# two of twelve photographs (2026-09-11): the page is now written with the real pictures,
# each with what the vision read in it and what it is for.
CATEGORY_LIST = re.compile(
    r"(?:segments?|categories|collections|departments|univers|rayons|sections)\b[^:(.\n]{0,30}[:：(]\s*([^.\n)]+)",
    re.I,
)
# //// Neoffice — "legal": 0 (2026-09-15): terms and a privacy policy are read, and a
# //// photograph on them spends one of the client's pictures to decorate small print.
PAGE_PHOTO_COUNT = {"about": 2, "contact": 1, "shop": 3, "portfolio": 4, "services": 3, "legal": 0}

# //// Neoffice ▼▼▼ — what each page is looking for in a photograph (2026-09-15). The page type and
# //// the title alone matched nothing in what the vision read of the client's pictures ("about
# //// about"), so a page took whatever was left: a workshop scene opened the page about the people
# //// who run the shop. These words are matched against what each photograph shows.
PAGE_PHOTO_WORDS = {
    "about": ("team", "crew", "people", "staff", "portrait", "workshop", "shop", "store"),
    "contact": ("shop", "store", "front", "entrance", "counter", "building", "street"),
    "team": ("team", "crew", "people", "staff", "portrait"),
    "services": ("work", "hands", "tool", "detail", "workshop"),
    "shop": ("product", "shelf", "rack", "display", "shop", "store"),
    "testimonials": ("people", "customer", "portrait"),
}
# //// Neoffice ▲▲▲

# a business whose contact details nobody verified gets none written: asked for "clearly
# generic placeholders the client will replace", the model wrote a real Zurich street and a
# plausible phone number, a different one at each build, on a contact page published at once
# (2026-09-12)
UNVERIFIED_CONTACT = (
    " Contact details: none are verified for this business. Write no address, phone number or e-mail anywhere on "
    "the site, not even a placeholder (a visitor takes a made-up one for real), and never another company's name, "
    "logo, address or e-mail: the contact form is the way to reach it."
)


def category_names(*texts) -> list[str]:
    """The categories a brief names ("five segments: Snow, Street, Water, Outdoor, Home"),
    in its own words: an image-led home gives each one its photograph."""
    for text in texts:
        found = CATEGORY_LIST.search(text or "")
        if not found:
            continue
        names = [n.strip(" '\"") for n in re.split(r",|;|/|\band\b|\bet\b|\bund\b", found.group(1))]
        names = [n for n in names if n and len(n.split()) <= 3]
        if len(names) >= 2:
            return names[:8]
    return []


def library_photos(session_id: str | None, only: list[str] | None = None) -> list[dict]:
    """The photographs this conversation took in, with what the vision read in them;
    `only` keeps the ones the build was given. Read whether the build took them in just
    now or an earlier build of the same conversation did: a rebuild found all twelve
    already known, took in none, and wrote its pages with placeholders (2026-09-11)."""
    if not session_id or not frappe.db.exists("DocType", "Builder Content Asset"):
        return []
    rows = frappe.get_all(
        "Builder Content Asset",
        filters={"session_id": session_id, "asset_type": "Image"},
        # //// Neoffice — suggested_slots added: a logo is no photograph for a page (see is_seen_logo)
        fields=["file", "original_filename", "summary", "tags", "orientation", "quality", "extracted_text", "suggested_section", "understanding", "suggested_slots"],
        order_by="creation asc",
    )
    wanted = set(only or [])
    photos = []
    for row in rows:
        if not (row.file or "").startswith("/files/") or (wanted and row.file not in wanted):
            continue
        # //// Neoffice — the logo the vision recognised among the person's pictures stays off the pages (2026-11-18): the « my images »
        # //// button sends the logo with the photographs, and the matcher already skipped it while this list laid it on a page
        if is_seen_logo(row):
            continue
        stem = (row.original_filename or row.file).rsplit("/", 1)[-1].rsplit(".", 1)[0]
        words = {w for w in re.split(r"[^a-z0-9]+", f"{stem} {row.tags or ''} {row.suggested_section or ''}".lower()) if len(w) > 2}
        photos.append(
            {
                "url": row.file,
                "shows": re.split(r"(?<=[.!?])\s", (row.summary or "").strip())[0][:140],
                "words": words,
                "text": (row.summary or "").lower(),
                "landscape": (row.orientation or "") == "landscape",
                "quality": row.quality or "",
                "has_text": bool((row.extracted_text or "").strip()) or _vision_saw_text(row.understanding),
            }
        )
    return photos


# //// Neoffice — added (2026-11-18): what the summary says of the client's photographs and of the pages the look could not see. The
# //// assistant reports from this summary: what it does not say, the assistant fills in (« your ten pictures are in the site »).
def photo_report_line(client_photos: list, photos_used: dict, placed: int, building_part: bool) -> str:
    if client_photos:
        return (
            f"{len(photos_used)} of the client's {len(client_photos)} photographs were laid into the pages as they were "
            f"written; {placed} leftover photo slot(s) were filled with them afterwards."
        )
    if building_part:
        return ""
    return (
        "No photograph of the client reached this build: the pages carry drawn or plain pictures. Never say the client's own "
        "photographs are in the site; if they sent some, say they were not used and ask for them again (step 4)."
    )


def unlooked_line(unlooked: list[str]) -> str:
    if not unlooked:
        return ""
    return (
        f"{len(unlooked)} page(s) could not be looked at in the browser before publishing, and are published without the visual "
        f"check: {', '.join(unlooked)}. Say so to the person, and offer to look at them together in the editor."
    )


# //// Neoffice — added (2026-11-18): the forms of the site that no page shows (a former build's, in its language). Nora asks the person.
def unused_forms_line(profile: str | None) -> str:
    # ai_log is imported where it is used: it is not a name of this module (a NameError hid in a branch, 20.10)
    from builder.site_ai.logging import ai_log

    try:
        from builder import site_forms

        unused = site_forms.unused_forms(profile)
    except Exception as e:
        ai_log("warning", "Unused forms not listed", error=str(e)[:160])
        return ""
    if not unused:
        return ""
    names = ", ".join(f"« {f['title']} »" for f in unused)
    return (
        f"{len(unused)} form(s) of this site are shown on no page and still enabled (a former build's, maybe in another language): "
        f"{names}. Tell the person and ask whether to keep or delete them; delete nothing yourself."
    )


# //// Neoffice — added (2026-11-18): the pages where the judge still reads text in another language than the site's (visual_check
# //// LANGUAGE_CONTEXT), after the revisions. A site rebuilt in French kept English words a reused part had brought, and Nora told
# //// the person all was in French: she can only say what she is told.
def foreign_language_line(reviews: list[dict], language: str) -> str:
    left = []
    for review in reviews or []:
        texts = [str(i.get("problem") or "")[:120] for i in (review.get("issues") or []) if i.get("language")]
        if texts:
            left.append(f"{review.get('title')} ({'; '.join(texts[:2])})")
    if not left:
        read = [review for review in reviews or [] if not review.get("error")]
        if not read:
            return ""
        return (
            f"The visual check read {len(read)} page(s) and found no text in another language than {language} on them "
            "(pages it could not read are said apart)."
        )
    return (
        f"Text in another language than {language} remains on {len(left)} page(s): {', '.join(left)}. Say so to the person, "
        f"never that the whole site is in {language}, and offer to translate it with them in the editor."
    )


# //// Neoffice — a site written in another language than the person's (18.11, osiris): the summary, the pages and their reviews are all in
# //// the site's language, and Nora asked a French person in English what to do with a refused page, options and buttons included
def answer_language_line(site_lang: str | None) -> str:
    """The last line of the summary when the site is written in another language than the person's: the answer is in theirs."""
    from builder.site_ai.nora.tools import LANGUAGE_NAMES, persons_language

    person = persons_language()
    if not person or not site_lang or person == site_lang[:2]:
        return ""
    site_name, person_name = LANGUAGE_NAMES.get(site_lang[:2], site_lang), LANGUAGE_NAMES.get(person, person)
    return (
        f"The site is written in {site_name}; the conversation is not. Write your answer and every card (its question, options and "
        f"buttons) in the language of the person's messages ({person_name} on their account), never in {site_name} because the site is."
    )


def kept_pages_line(profile: str | None, lang_code: str | None, language: str, written: set) -> str:
    """The pages of the site this build left as they were (edits kept, a partial build), which the visual check did not read.

    //// Neoffice — added (2026-11-18): a page kept from a former build in another language stayed so, and Nora said the site was in
    its language. A page says the language it was written in (Builder Page.language, set at its writing since 18.11): one in another
    language is named, one that says none was not checked, and Nora says so instead of claiming the whole site."""
    if not profile or not lang_code or not frappe.db.has_column("Builder Page", "neo_website_profile"):
        return ""
    rows = frappe.get_all(
        "Builder Page",
        filters={"neo_website_profile": profile, "is_template": 0, "published": 1},
        fields=["name", "page_title", "language"],
        order_by="creation asc",
    )
    kept = [row for row in rows if row.name not in written]
    if not kept:
        return ""
    own = lang_code.split("-")[0].lower()
    other = [f"{row.page_title} ({row.language})" for row in kept if row.language and row.language.split("-")[0].lower() != own]
    unknown = [row.page_title for row in kept if not row.language]
    parts = []
    if other:
        parts.append(f"{len(other)} page(s) kept from before are written in another language than {language}: {', '.join(other[:6])}")
    if unknown:
        parts.append(f"{len(unknown)} page(s) kept from before were not read for their language: {', '.join(unknown[:6])}")
    if not parts:
        return ""
    return "; ".join(parts) + f". Say so to the person, never that the whole site is in {language}, and offer to rebuild those pages in it."


# //// Neoffice — added (2026-11-18): the logo among the person's pictures, as the vision read them (content_understanding flags
# //// is_logo as suggested_slots "logo"). The « my images » button sends the logo with the photographs and says which is which nowhere.
def is_seen_logo(row) -> bool:
    return str((row or {}).get("suggested_slots") or "").strip().lower() == "logo"


def library_logo(session_id: str | None, only: list[str] | None = None) -> str | None:
    """The first picture of this conversation's library the vision recognised as a logo (among `only` when given), or None."""
    if not session_id or not frappe.db.exists("DocType", "Builder Content Asset"):
        return None
    wanted = set(only or [])
    rows = frappe.get_all(
        "Builder Content Asset",
        filters={"session_id": session_id, "asset_type": "Image"},
        fields=["file", "suggested_slots"],
        order_by="creation asc",
    )
    return next((row.file for row in rows if (row.file or "").startswith("/files/") and (not wanted or row.file in wanted) and is_seen_logo(row)), None)


def _vision_saw_text(understanding) -> bool:
    """Whether the vision pass found the picture carrying text (ImageUnderstanding's
    contains_text). A photograph's reading lives in `understanding`; `extracted_text` is a
    document's only: read from it alone, a beach photograph lettered "Thank You!" counted as
    plain and went onto a category tile (2026-09-12)."""
    try:
        return bool(json.loads(understanding or "{}").get("contains_text"))
    except (TypeError, ValueError, AttributeError):
        return False


LISTING_WORDS = re.compile(r"brand|shop|catalog|collection|product|boutique|store|marque", re.I)


def listing_page(pages: list[dict]) -> dict | None:
    """The page that shows what the site offers (a shop, the brands, the collections): where
    a category tile leads, and a page that shows each category with its own photograph."""
    return next((p for p in pages if p.get("type") == "shop" or LISTING_WORDS.search(f"{p.get('title', '')} {p.get('route', '')}")), None)


# //// Neoffice — a category word and a photograph's word are the same word when one begins the
# //// other (2026-09-18). The categories are nouns ("Snowboard") and the vision files verbs and
# //// gerunds ("snowboarding", "skateboarding", "surfing"): matched on equality, four photographs
# //// of riders in powder scored ZERO for the Snowboard tile, which went to a brand's product shot
# //// that merely mentioned the word in its description. Four letters at least, so "sur" does not
# //// catch "surface".
def _filed_under(word: str, words) -> bool:
    if word in words:
        return True
    if len(word) < 4:
        return False
    return any(len(other) >= 4 and (other.startswith(word) or word.startswith(other)) for other in words)


def _best_photo(library: list[dict], used: dict, wanted=(), landscape=None, avoid=frozenset(), must_fit: bool = False) -> dict | None:
    """The client's photograph that fits `wanted` best, counted as used.

    //// Neoffice — `must_fit` (2026-09-18): nothing rather than anything. max() always returns a
    photograph, even when not one in the library has a word in common with what was asked, so a
    SNOWBOARD tile was given a brand's product shot of a pink plush toy and a SKATE tile a picture
    of a crowd — the judge read the home and said the images do not match their labels. Where the
    caller labels what it shows, a picture that is not about it is worse than no picture."""
    # a picture carrying text (a banner, an advert) goes nowhere while anything else is left
    pool = [p for p in library if not p["has_text"]] or library
    if landscape is not None:
        pool = [p for p in pool if p["landscape"] == landscape] or pool

    def fit_of(p):
        # the client's own filing (file name, tags, section) outweighs a word the vision
        # used in passing, and a photograph filed under another category steps back: a
        # painting "in street-art style" filed under Home won the Street tile over three
        # street photographs, on quality alone (2026-09-12). Filed under the category, a
        # photograph already shown still beats one that is not about it.
        return sum(4 if _filed_under(w, p["words"]) else 1 if w in p["text"] else 0 for w in wanted) - 2 * len(avoid & p["words"])

    def rank(p):
        return fit_of(p) + {"high": 1.0, "medium": 0.5}.get(p["quality"], 0) - 3 * used.get(p["url"], 0)

    best = max(pool, key=rank)
    if must_fit and fit_of(best) <= 0:
        return None
    used[best["url"]] = used.get(best["url"], 0) + 1
    return best


def photos_for_page(page: dict, library: list[dict], used: dict, categories: list[str], minimal: bool, listing: bool = False) -> tuple[list[str], list[str]]:
    """The client's photographs a page is written with, and what each is for.

    The home gets its hero, one photograph per category the brief names (matched on what
    the vision read in it, else the best left), and a wide one. The page that lists the
    offer (`listing`) shows each category with its own photograph too: given two, it drew
    four of its five category panels as flat colour (2026-09-12). A photograph carrying
    text never opens a page, and the ones already used go last, so the pages do not repeat
    each other."""
    if not library:
        return [], []

    category_words = {w for name in categories for w in re.split(r"[^a-z0-9]+", name.lower()) if len(w) > 2}

    def take(wanted=(), landscape=None, avoid=frozenset(), must_fit: bool = False) -> dict | None:
        return _best_photo(library, used, wanted, landscape, avoid, must_fit)

    # the category tiles choose first: each needs one precise photograph, the hero any good
    # one (served first, the hero took the only snow picture and the snow tile got the banner)
    tiles = []
    if categories and (page["type"] == "accueil" or listing):
        for name in categories:
            wanted = [w for w in re.split(r"[^a-z0-9]+", name.lower()) if len(w) > 2]
            # //// Neoffice — the tile of a category shows that category or nothing (2026-09-18):
            # //// a SNOWBOARD tile was given a brand's pink plush toy, a SKATE tile a crowd
            tiles.append((take(wanted, avoid=category_words - set(wanted), must_fit=True), f"the tile of '{name}'"))
    if page["type"] == "accueil":
        picks = [(take(landscape=True), "the hero, full bleed"), *tiles, (take(landscape=True), "a wide photograph")]
    elif tiles:
        picks = [(take(landscape=True), "the first photograph of the page"), *tiles]
    else:
        # //// Neoffice — the page's own subject, in words (2026-09-15): "about about" matched nothing
        # //// in what the vision read, so the About page took whatever was left — a workshop scene,
        # //// on a page about the people who run the shop. PAGE_PHOTO_WORDS says what each page is
        # //// looking for; the title and the type stay in the list, they sometimes carry it.
        wanted = [w for w in re.split(r"[^a-z0-9]+", f"{page['title']} {page['type']}".lower()) if len(w) > 2]
        wanted += list(PAGE_PHOTO_WORDS.get(page["type"], ()))
        picks = [(take(wanted), "the first photograph of the page" if i == 0 else "a photograph") for i in range(PAGE_PHOTO_COUNT.get(page["type"], 2))]
    urls, notes = [], []
    for photo, role in picks:
        if photo is None or photo["url"] in urls:
            continue
        urls.append(photo["url"])
        notes.append(f"{role}; it shows: {photo['shows']}" if photo["shows"] else role)
    return urls, notes


# //// Neoffice — the photograph of each category, for the whole site (2026-09-14): only the home and the
# //// listing page were handed one per category, and an About page that showed the five categories as
# //// tiles drew four of them in flat grey beside one photograph. Every page that shows the categories
# //// as tiles is now told each one's photograph (page_brief_text), and layout.complete_tile_photos
# //// completes a grid the model still leaves half photographed.
def category_photo_map(library: list[dict], categories: list[str]) -> dict[str, str]:
    """The photograph of each category, chosen as the home's tiles are (_best_photo): filed under the
    category first, a different one for each while the library allows."""
    if not library or not categories:
        return {}
    category_words = {w for name in categories for w in re.split(r"[^a-z0-9]+", name.lower()) if len(w) > 2}
    used: dict[str, int] = {}
    mapping = {}
    for name in categories:
        wanted = [w for w in re.split(r"[^a-z0-9]+", name.lower()) if len(w) > 2]
        # //// Neoffice — a tile is ABOUT its category or carries no photograph (2026-09-18)
        chosen = _best_photo(library, used, wanted, avoid=category_words - set(wanted), must_fit=True)
        if chosen:
            mapping[name] = chosen["url"]
    return mapping


def revision_photos(planned: list[str], planned_notes: list[str], blocks_json: str | None, data_script: str | None) -> tuple[list[str], list[str] | None]:
    """The photographs a revision writes with: the ones the page was written with, keeping
    their roles (the tile of each category), then any other the page carries, its data
    script included. Read from the blocks alone, a revised home lost the tile photographs
    its data script held and drew three of its five tiles as gradients (2026-09-12)."""
    found = re.findall(r"/files/[^\"'\s)]+?\.(?:jpe?g|png|webp)", f"{blocks_json or ''}\n{data_script or ''}")
    photos = list(dict.fromkeys([*(planned or []), *found]))
    return photos, (list(planned_notes) if planned and planned_notes else None)


# Jinja includes a page may carry, by page type: the site's own components (a
# working contact form, a map, a team grid) and, where the shop app is installed,
# its live widgets. The old generator listed them per page in its system prompt
# (site_ai/prompts/system_prompts.py); the page brief does the same for the
# upstream page writer. An include is the innerHTML of its own plain block: the
# Builder renderer runs Jinja on block content, so the widget appears at render.
# an include listed here is REQUIRED on its page: the model wrote its own <form> on the
# Contact page of the B2B regeneration, five inputs that post nowhere
# //// Neoffice — PAGE_INCLUDES, REQUIRED_INCLUDES and CAROUSEL_TITLE lived here until 2026-09-15:
# //// seven frozen tag strings that were the generator's whole knowledge of what a page could
# //// carry. They are the component catalogue now (builder/site_ai/components.py), declared by
# //// each app in its own hooks.py, with the parameters each component takes.
# //// Neoffice ▼▼▼ — new: an include a page carries must be the one the brief offered, written exactly as offered; the model wrote the shop's opening hours with builder's path instead of webshop's and the Contact page of a reseller site answered 417 for a template it could not find (2d78d71d "fix(nora): includes written as offered, routes honoured but home, and the build's routes stated as final")
INCLUDE_TAG = re.compile(r"\{%-?\s*include\s+['\"]([^'\"]+)['\"]\s*-?%\}")
ALWAYS_ALLOWED_INCLUDES = (
    "{% include 'builder/templates/includes/contact_form.html' %}",
    # //// Neoffice — the form the build made out of it (adopt_contact_forms) is not an include the brief offered: it must survive a later repair
    "{% include 'builder/templates/includes/site_form.html' %}",
)


def repair_includes(blocks: list, allowed) -> tuple[int, int]:
    """A page keeps a component it was offered, with the parameters it chose; anything else goes.

    //// Neoffice — rewritten 2026-09-15. This used to rewrite every include back to the exact
    string the brief offered, which is how a generator told "title of your choice" got its title
    replaced at every build, and why no parameter of any component was reachable. It now asks the
    catalogue: a tag whose component was offered to this page is kept, minus the parameters that
    component does not declare; a tag for a component this page was not offered is removed, which
    is the rule that mattered — the Contact page of a reseller site answered 417 for a template it
    could not find (2026-09-09). Returns (rewritten, removed)."""
    from builder.site_ai import components as catalogue
    from builder.site_ai.nora.layout import _walk

    # //// Neoffice — the file name comes from the include's PATH, not from rsplit on the whole
    # //// tag: that kept the trailing quote ("contact_form.html' %}") and the form was removed
    # //// from every page as an include nobody had offered.
    always = {m.group(1).rsplit("/", 1)[-1] for t in ALWAYS_ALLOWED_INCLUDES if (m := INCLUDE_TAG.search(t))}
    # //// Neoffice — a component the catalogue no longer holds (its app was uninstalled between
    # //// the offer and the write) comes through as None: it is simply not offered, and it must
    # //// not take the page write down with an AttributeError.
    offered = {c.file for c in allowed if c is not None} | always
    rewritten = removed = 0
    for block in _walk(blocks):
        kids = [c for c in (block.get("children") or []) if isinstance(c, dict)]
        kept = []
        for child in kids:
            html = child.get("innerHTML") if isinstance(child.get("innerHTML"), str) else ""
            found = INCLUDE_TAG.search(html) if html and "include" in html else None
            if not found:
                kept.append(child)
                continue
            if found.group(1).rsplit("/", 1)[-1] not in offered:
                removed += 1
                continue
            clean = catalogue.clean_tag(html)
            if clean is None:
                # catalogued nowhere but always allowed (the contact form): keep it as offered
                clean = next((t for t in ALWAYS_ALLOWED_INCLUDES if found.group(1) in t), html)
            if html.strip() != clean:
                child["innerHTML"] = clean
                rewritten += 1
            kept.append(child)
        if len(kept) != len(block.get("children") or []):
            block["children"] = kept
    return rewritten, removed
# //// Neoffice ▲▲▲


# //// Neoffice — added (2026-11-01): a revision answers a judge, and a judge that disliked the brands of a shop's records got them replaced by a hand-written
# //// row of brands nobody gave: the component is the site's own truth, a revision never takes it away
def _included_files(block: dict) -> set[str]:
    from builder.site_ai import components as catalogue
    from builder.site_ai.nora.layout import _walk

    found = (catalogue.INCLUDE_PATH.search(b.get("innerHTML")) for b in _walk([block]) if isinstance(b.get("innerHTML"), str))
    return {m.group(1).rsplit("/", 1)[-1] for m in found if m}


def _top_sections(blocks: list) -> list:
    """The list that holds a page's sections: the children of its root block when it has one."""
    if len(blocks) == 1 and isinstance(blocks[0].get("children"), list) and blocks[0].get("element") != "section":
        return blocks[0]["children"]
    return blocks


def restore_lost_components(before: list, after: list) -> list[str]:
    """Puts back in `after` the sections of `before` that held a live component `after` no longer has: in place of the section of that name, else at
    their old position. Returns the file names of the components it put back."""
    was, now = _top_sections(before), _top_sections(after)
    kept = {file for block in now for file in _included_files(block)}
    back: list[str] = []
    for index, section in enumerate(was):
        lost = _included_files(section) - kept
        if not lost:
            continue
        same = next((i for i, block in enumerate(now) if block.get("blockName") and block.get("blockName") == section.get("blockName")), None)
        if same is None:
            now.insert(min(index, len(now)), section)
        else:
            now[same] = section
        kept |= lost
        back.extend(sorted(lost))
    return back


# //// Neoffice — added (2026-11-01): what a recipe carries survives repair_includes
def recipe_includes(page: dict, site: dict) -> list:
    """The components the section recipes of this page carry, whatever the page's type is offered. A title the table of pages does not know makes a
    generic page, which is offered none; the plan gave a section of one the company's timeline all the same, the recipe drew its tag, repair_includes
    took it away, and the section stood as a heading over an empty column. A recipe carrying a component reached the registry because this site can
    show it (hub_blocks.sync_registry)."""
    from builder.site_ai import components

    uses = (site.get("recipe_uses") or {}).get(page["route"]) or {}
    files = {use.recipe.component for use in uses.values() if use.recipe.form and use.recipe.component}
    return [c for c in components.enabled_catalogue() if c.file in files] if files else []


def components_prompt(components) -> str:
    """The COMPONENTS section of a page brief, written from the catalogue."""
    from builder.site_ai import components as catalogue

    return catalogue.prompt_block(components)


def _business_key(name: str) -> str:
    """A company name reduced to what identifies it: lower-cased, accents and legal
    forms (SA, Sàrl, AG, GmbH, SARL, Ltd) and punctuation stripped."""
    text = unicodedata.normalize("NFKD", str(name or "")).encode("ascii", "ignore").decode().lower()
    words = [w for w in re.findall(r"[a-z0-9]+", text) if w not in LEGAL_FORMS]
    return " ".join(words)


LEGAL_FORMS = {"sa", "sarl", "ag", "gmbh", "ltd", "llc", "inc", "sagl", "snc", "societe", "company", "co"}


def _other_business(profile: str | None, site_name: str = "") -> bool:
    """Whether the site being built is another business than the instance's shop. The
    shop app's data (products, brands, opening hours, the cart) is instance-wide, so a
    site of ANOTHER business must not show it (the B2B test site listed the host bakery's
    products and opening hours), while a second storefront of the SAME company (a B2B
    space beside the shop) shows exactly the same shop and hours, as it should. Website
    Profile carries no company: a profile is a storefront of the instance's company by
    design, so the test is the name the user gave the site against the instance's
    default company, reduced to what identifies them."""
    if not profile:
        return False
    try:
        if frappe.db.get_value("Website Profile", profile, "is_default"):
            return False
        # //// Neoffice — the person's answer, kept on the site's record, decides before any guess (answered_business)
        answer = answered_business(profile)
        if answer:
            return answer == ANOTHER_BUSINESS
        company = frappe.db.get_single_value("Global Defaults", "default_company") or ""
        title = frappe.db.get_value("Website Profile", profile, "title") or ""
    except Exception:
        return True
    mine = _business_key(site_name)
    if not mine:
        return True
    # the instance's company, or the profile's own name (a second brand of the company
    # gets a profile named after it: "a second brand" beside "the agency")
    for theirs in (_business_key(company), _business_key(title)):
        if theirs and (mine in theirs or theirs in mine):
            return False
    return True


# //// Neoffice — whose business a site is, asked once by Nora and kept on the site's record (Jérémy, 14.11). « A site with Nora »
# //// names the site's record after the site, so the guess above took every site created that way for a brand of the instance's
# //// company: a beauty institute's test site showed the test company's name, telephone and address, and a sports centre's
# //// classes. The name cannot tell a brand of the company from another business; the person can, once.
SITE_BUSINESS_FIELD = "site_business"
OUR_COMPANY = "Our Company"
ANOTHER_BUSINESS = "Another Business"


def _can_keep_the_answer() -> bool:
    """Whether the site's record has the field that keeps the answer (neoffice_theme's Website Profile)."""
    try:
        return bool(frappe.db.has_column("Website Profile", SITE_BUSINESS_FIELD))
    except Exception:
        return False


def answered_business(profile: str | None) -> str | None:
    """OUR_COMPANY or ANOTHER_BUSINESS as the person answered it for this site, None while nobody has."""
    if not profile or not _can_keep_the_answer():
        return None
    value = frappe.db.get_value("Website Profile", profile, SITE_BUSINESS_FIELD)
    return value if value in (OUR_COMPANY, ANOTHER_BUSINESS) else None


def business_to_ask(profile: str | None, site_name: str = "") -> str | None:
    """The instance's company Nora asks about — is this site its own? — or None when there is nothing to ask: no site record or
    the default one, an answer already kept, a site named as the company itself, or a record that cannot keep the answer (an
    instance whose theme is older: the guess of _other_business stays). '' when the instance names no company."""
    if not profile or not _can_keep_the_answer():
        return None
    try:
        if frappe.db.get_value("Website Profile", profile, "is_default") or answered_business(profile):
            return None
        company = frappe.db.get_single_value("Global Defaults", "default_company") or ""
    except Exception:
        return None
    mine, theirs = _business_key(site_name), _business_key(company)
    if mine and theirs and (mine in theirs or theirs in mine):
        return None
    return company


def instance_business_answer(value) -> bool | None:
    """generate_site's instance_business as True, False or None (not answered), whatever form the model gave it in."""
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in ("true", "yes", "oui", "ja", "si", "sì", "1"):
        return True
    if text in ("false", "no", "non", "nein", "0"):
        return False
    return None


def keep_business_answer(profile: str | None, ours: bool) -> None:
    """The person's answer, kept on the site's record: asked once, never again, and readable (and changeable) on the record."""
    if profile and _can_keep_the_answer():
        frappe.db.set_value("Website Profile", profile, SITE_BUSINESS_FIELD, OUR_COMPANY if ours else ANOTHER_BUSINESS)


def business_question(site_name: str, company: str) -> str:
    """What generate_site answers while whose business the site is was never asked (business_to_ask)."""
    whose = company or "the company this instance belongs to"
    named = company or "votre entreprise"
    return (
        f"CONFIRM_NEEDED: whose business « {site_name} » is has never been asked, and it decides what the site may show. This "
        f"instance belongs to the company {whose}. Ask the person ONCE, with ONE present_ui card holding a single-select choices "
        f"group of two options (it submits on tap), in their language, whether « {site_name} » is a site of {whose} (the company "
        f"itself or one of its brands) or of another business. Name {whose} in the question and in the first option, never "
        f"« {site_name} »: for example « Ce site est-il celui de {named} ou d'une de ses marques, ou celui d'une autre entreprise ? » "
        f"with « Oui, {named} » (description: its contact details, team, history, opening hours and shop appear on the site) and "
        f"« Non, une autre entreprise » (description: none of {whose}'s details appear, only what the person gave). Then call "
        "generate_site again with the same arguments plus instance_business=true or false. The answer is kept with the site: it is "
        "never asked again."
    )


# //// Neoffice — added helper and _webshop_installed() below (5efa79d1 "feat(nora): a B2B
# //// site is a shop window, and frappe's pages read on a dark site"): a B2B or login-gated
# //// profile had no way to the catalogue in its menu, whatever the site type the model chose
# //// (a reseller site, 2026-09-09: "on a pas la page shop dans le b2b").
def _profile_is_b2b(profile: str | None) -> bool:
    """Whether the profile is a business-to-business site (its kind, or the sign-in
    gate). Such a site is a shop window whatever the site type the model chose:
    visitors browse the catalogue at the public price and sign in for their tariff and
    the cart, so it gets the catalogue entry in its menu and the product carousels on
    its pages (a reseller site, 2026-09-09: "on a pas la page shop dans le b2b")."""
    if not profile:
        return False
    try:
        kind, gated = frappe.db.get_value("Website Profile", profile, ["site_kind", "b2b_only"]) or (None, 0)
    except Exception:
        return False
    return kind == "B2B" or bool(gated)


# //// Neoffice — a storefront shows what a storefront has (2026-09-15). A B2C site of the instance's
# //// own business was built with no shop in its menu, no cart and no account: only an "ecommerce"
# //// site type or a B2B profile got them, and the model had chosen another type. The profile's kind
# //// says it — B2B or B2C is a storefront, whatever the type the model picked.
def _profile_sells(profile: str | None) -> bool:
    """Whether the profile is a storefront: a site whose visitors browse a catalogue and order."""
    if not profile:
        return False
    try:
        kind, gated = frappe.db.get_value("Website Profile", profile, ["site_kind", "b2b_only"]) or (None, 0)
    except Exception:
        return False
    return kind in ("B2B", "B2C") or bool(gated)


def _webshop_installed() -> bool:
    # //// Neoffice — a shop of any app counts: a site run on another shop sold nothing in what Nora wrote
    return has_shop()


# //// Neoffice — added ACCOUNT_REQUEST_ROUTE and _account_request_route() below (8756214d
# //// "feat(chrome): a menu that folds by itself, a CTA that reads on its header, no Home
# //// entry"): a B2B site now gets "Request an account" on the theme's request page as its
# //// CTA instead of doubling the resellers page or the sign-in entry.
# neoffice_theme/www/compte_professionnel.py: the form that opens a B2B Account Request
ACCOUNT_REQUEST_ROUTE = "/business-account"


def _account_request_route() -> str | None:
    """The theme's professional account request page, when the theme is installed."""
    try:
        return ACCOUNT_REQUEST_ROUTE if "neoffice_theme" in frappe.get_installed_apps() else None
    except Exception:
        return None


def available_includes(page_type: str, site_type: str = "vitrine", profile: str | None = None, site_name: str = "", lang: str = "fr", generator: bool = False):
    """The components this page may carry, from the catalogue (site_ai/components.py).

    //// Neoffice — rewritten 2026-09-15. This used to read PAGE_INCLUDES, a dict of seven frozen
    tag strings: the generator could not learn that a component existed unless it was listed here,
    and could not vary a single parameter, because repair_includes rewrote its tag back. The
    catalogue answers both — it is declared by each app, it carries the parameters, and it is what
    the prompt is written from. The rules that stay here are the ones about THIS site rather than
    about the component: whose data it would show, and which sites may show a shop at all."""
    from builder.site_ai import components

    return components.for_page(page_type, profile, allow=include_rule(site_type, profile, site_name, generator))


# //// Neoffice — a rule of its own (2026-11-01): the blocks of the hub that carry a component are offered by the same one (hub_blocks.sync_registry)
def include_rule(site_type: str = "vitrine", profile: str | None = None, site_name: str = "", generator: bool = False):
    """allowed(component): whether THIS site may show a component, whatever the page."""
    shop_data = not _other_business(profile, site_name)
    sells = site_type in ("ecommerce", "ecommerce_search") or _profile_is_b2b(profile) or _profile_sells(profile)

    def allowed(component) -> bool:
        # //// Neoffice — the generator writes the contact form with its options, as it always did; the build then makes
        # //// the Site Form of the website out of them (adopt_contact_forms). Offered both, it wrote both (2026-10-20).
        if generator and component.file == "site_form.html":
            return False
        # a site built for ANOTHER business must not show this instance's shop, its team or its
        # hours: only its own contact form is left to it (the About page of a B2C test site
        # carried the host's employees and milestones, 2026-09-08)
        if not shop_data and "contact_form" not in component.path:
            return False
        # a component that only makes sense on a site that sells says so itself: the products
        # carousel does, the shop's opening hours do not — they are about the premises, and they
        # belong on the contact page of a plain showcase too
        return not (component.needs_shop and not sells)

    return allowed


# //// Neoffice — the booking in the page, in the static plans (page_sections)
BOOKING_SECTION = (
    "the booking itself, with the component of the COMPONENTS section the visitor books through, set to the category or the service "
    "this page is about (it brings its own calendar, hours and prices: draw none of them beside it)"
)


def page_sections(page: dict, minimal: bool, contact_verified: bool = True, others=(), brands=(), sells: bool = False, books: bool = False) -> list[str]:
    """The sections a page is planned with: the image-led plan on an image-led site, else the
    page type's own. Without verified contact details no section asks for them: asked for them
    anyway, the model made them up (see UNVERIFIED_CONTACT).

    `others` are the types of the site's other pages: one page answers the questions and one
    gives the prices. The two FAQs of a site answered the same question two ways (a session of
    45 minutes on one page, of 60 on the other), and its services page listed packages its
    pricing page did not have (2026-09-13)."""
    # //// Neoffice — a page that is text by nature is never image-led (2026-09-15), wherever it is
    # //// planned from: an image-led legal page came back as a photograph and a button.
    if page["type"] in TEXT_BY_NATURE:
        minimal = False
    plan = (IMAGE_LED_PLANS.get(page["type"]) or IMAGE_LED_PLANS["generic"]) if minimal else SECTION_PLANS.get(page["type"], SECTION_PLANS["generic"])
    if brands and brands_page(page):
        plan = BRAND_PLAN_IMAGE_LED if minimal else BRAND_PLAN
    # //// Neoffice — a shop's home sells (2026-09-15): a site built to sell showed no product at
    # //// all. The row comes from the shop's own include, never drawn by hand (PAGE_INCLUDES).
    if sells and page["type"] in ("accueil", "shop"):
        row = (
            "a row of real products from the shop, with the products carousel the COMPONENTS section offers "
            "(never a product drawn by hand); give it the title and the number of products this page wants"
        )
        if not any("product carousel" in s for s in plan):
            plan = plan[:2] + [row] + plan[2:]
    # //// Neoffice — `books`: this page is offered a component the visitor books through (components.py, 2026-12-25). A page made to
    # //// book carries it where the contact form stood; a page about one thing carries it when that thing is one the site books.
    if books and page["type"] == "contact" and made_to_book(_bare(page["title"])):
        plan = [BOOKING_SECTION if s.startswith("a contact form") else s for s in plan]
    elif books and page["type"] == "generic":
        plan = [*plan[:1], BOOKING_SECTION + "; only when what this page is about is one of the things it names", *plan[1:]]
    if not contact_verified:
        plan = [s for s in plan if not s.startswith(("the contact details", "how to find the place", "a CTA to call or write"))]
    others = set(others or ())
    if page["type"] == "services" and others & {"faq", "pricing"}:
        plan = [s for s in plan if "FAQ" not in s]
    if page["type"] == "pricing" and "faq" in others:
        plan = [s for s in plan if s != "FAQ"]
    if page["type"] != "pricing" and "pricing" in others:
        plan = [s.replace("what is included / packages", "what is included (prices and packages belong to the pricing page)") for s in plan]
    return list(plan)


def page_headlines(blocks: list, categories: list[str] | None = None) -> list[str]:
    """The headlines a written page uses (its h1 and h2), for the pages written after it:
    each page reached for the home's line, and "Five cultures, one collective." opened the
    home, then Brands, then About (2026-09-13). A label of one or two words (a category,
    "Contact") is left out: the pages share those on purpose."""
    names = {c.strip().lower() for c in categories or []}
    found: list[str] = []

    def walk(block) -> None:
        if not isinstance(block, dict):
            return
        if str(block.get("element") or "").lower() in ("h1", "h2"):
            text = " ".join(re.sub(r"<[^>]+>", " ", str(block.get("innerHTML") or "")).split())
            if len(text.split()) >= 3 and text.lower() not in names and text not in found and "{{" not in text:
                found.append(text[:120])
        for child in block.get("children") or []:
            walk(child)

    for block in blocks or []:
        walk(block)
    return found[:8]


def stored_page(name: str) -> tuple[list, str]:
    """The blocks and the data script a page was saved with."""
    stored = frappe.db.get_value("Builder Page", name, ["blocks", "page_data_script"], as_dict=True) or frappe._dict()
    try:
        blocks = json.loads(stored.get("blocks") or "[]")
    except ValueError:
        blocks = []
    return (blocks if isinstance(blocks, list) else [blocks]), stored.get("page_data_script") or ""


def page_facts(name: str, known: str) -> list[dict]:
    """The facts the stored page states that `known` (what its writer was given) does not
    contain: see facts.py."""
    from builder.site_ai.nora.facts import invented_facts

    blocks, script = stored_page(name)
    return invented_facts(blocks, script, known, today=frappe.utils.today())


def headline_echoes(blocks: list, earlier: list[str]) -> list[dict]:
    """The headlines of a page that say what a page written before it already says, as revision
    issues. Given the lines already taken, a services page still opened on "Des soins adaptés à
    chaque étape de votre récupération" under the home's "Des soins pensés pour chaque étape de
    votre récupération" (2026-09-13)."""
    from builder.site_ai.nora.cards import says_the_same

    issues = []
    for line in page_headlines(blocks):
        twin = next((other for other in earlier if says_the_same(line, other)), None)
        if twin:
            issues.append({
                "severity": "medium",
                "area": "headline",
                "problem": f"'{line}' says what another page already says ('{twin}')",
                "fix": "write a headline of this page's own",
            })
    return issues


COPY_FLOOR_WORDS = {"home": 200, "interior": 150, "contact": 90}


def copy_length_line(page: dict, is_home: bool, density: str | None) -> str:
    """How much copy a page carries, for every page that is not text by nature and not asked to be minimal."""
    if density == "minimal" or page["type"] in TEXT_BY_NATURE:
        return ""
    floor = COPY_FLOOR_WORDS["home" if is_home else "contact" if page["type"] == "contact" else "interior"]
    return (
        "COPY LENGTH: every section carries its copy in full: a heading and two or three real sentences (30 to 60 "
        "words), or three or four items with a heading and a line each. A section that is a heading over one short "
        f"line is unfinished. The page reads at least {floor} words in all."
    )


# //// Neoffice — the editorial vocabulary the local writer was missing (2026-10-20). Measured on the content pages of the
# //// builds of one brief: the hosted writer put 4.4 headings per page with an italic accent word, 2.3 small-caps labels,
# //// 5.0 sections and 3.0 different section grounds; the local writer 0.0, 0.4, 2.8 and 1.9, with the same long craft prompt
# //// (ai/prompts.py GENERATION_YAML), which says what to avoid far more than what to do. A blind comparison by pairs by a judge
# //// put the hosted writer's home pages ahead of every local one, in both orders, and named these very moves. The block says
# //// what to do and shows two sections in the writer's own YAML, with the site's own token handles.
DESIGN_VOCABULARY = """# Design vocabulary: the editorial moves of a considered page
The brief's concept and signature decide the look; these are the moves a designer reaches for, to carry it. A page that reads as designed uses most of them.
- ONE accent word per big heading, in the SAME h1/h2 text, as inline markup: an <em> in italic and the secondary colour. Two or three headings of a page carry one; the hero heading always does; a word or a short phrase, never a sentence, never in body text.
- A small all-caps LABEL (fontSize 0.75rem, fontWeight 700, letterSpacing 0.3em, textTransform uppercase, color <secondary>) above the hero heading and above two or three section headings. Not every section: that is the template fingerprint.
- Section OPENERS that are not all the same: an index numeral (01, 02) with a short rule (width 3rem, height 1px, background <secondary>) above a left-aligned heading, with its lead paragraph in a narrow column (maxWidth 30rem to 34rem); or a label; or the heading alone.
- Display type with real contrast: hero h1 fontSize 4.5rem, lineHeight 1.08, letterSpacing -0.01em (m_style 2.5rem); section h2 fontSize 2.75rem to 3.25rem, lineHeight 1.15 (m_style 1.75rem); body 1.0625rem to 1.125rem, lineHeight 1.7.
- Rhythm by GROUND: at least three different section grounds on a page (the page background, a warm tint of it, one deep brand band), alternating, with generous padding (6rem 0 for a major section, 3.5rem 0 for a statement; m_style 4rem 0 and 2.5rem 0).
- At least one ASYMMETRIC composition: text and a photo block in two columns of unequal width (gridTemplateColumns 5fr 7fr or 7fr 5fr), the heading left-aligned. Not everything centred.
- CARDS only when the content is a set: a top rule (borderTop 2px solid <secondary>), padding 2rem, the heading in the display font at 1.5rem, a hairline and no shadow.
Two sections of the writer's own format, to echo (their words, sizes and colours are examples: yours come from the brief; the home's hero takes its background from the HERO BACKGROUND line of the page brief, a flat colour is never enough):
- el: section
  name: hero
  style: {backgroundColor: <primary>, backgroundImage: 'linear-gradient(160deg, <primary> 0%, <text> 100%)', width: 100%, display: flex, justifyContent: center, minHeight: 80vh, alignItems: center}
  c:
    - el: div
      style: {maxWidth: <container>, width: 100%, paddingLeft: <gutter>, paddingRight: <gutter>, display: flex, flexDirection: column, alignItems: flex-start}
      m_style: {paddingLeft: <gutter-phone>, paddingRight: <gutter-phone>}
      c:
        - el: p
          style: {fontFamily: <font-body>, fontSize: 0.75rem, fontWeight: '700', letterSpacing: 0.3em, textTransform: uppercase, color: <secondary>, margin: 0 0 1.5rem}
          text: Kicker of the brand
        - el: h1
          style: {fontFamily: <font-heading>, fontSize: 4.5rem, fontWeight: '700', lineHeight: '1.08', letterSpacing: -0.01em, color: <background>, margin: 0 0 1.5rem, maxWidth: 42rem}
          m_style: {fontSize: 2.5rem}
          text: 'A headline that names the place and the <em style="font-style: italic; color: <secondary>">craft</em>'
- el: section
  name: opener
  style: {backgroundColor: <background>, padding: 6rem 0, width: 100%}
  m_style: {padding: 4rem 0}
  c:
    - el: div
      style: {maxWidth: <container>, margin: 0 auto, paddingLeft: <gutter>, paddingRight: <gutter>}
      m_style: {paddingLeft: <gutter-phone>, paddingRight: <gutter-phone>}
      c:
        - el: span
          style: {fontFamily: <font-body>, fontSize: 0.75rem, fontWeight: '700', letterSpacing: 0.35em, color: <text>}
          text: '01'
        - el: hr
          style: {backgroundColor: <secondary>, border: none, height: 1px, width: 3rem, margin: 0.75rem 0 1.25rem}
        - el: h2
          style: {fontFamily: <font-heading>, fontSize: 3rem, fontWeight: '700', lineHeight: '1.15', color: <text>, margin: 0 0 1.25rem, maxWidth: 44rem}
          m_style: {fontSize: 1.75rem}
          text: 'What the house does, in <em style="font-style: italic; color: <primary>">one line</em>'
        - el: p
          style: {fontFamily: <font-body>, fontSize: 1.125rem, lineHeight: '1.7', color: 'rgba(0,0,0,0.65)', maxWidth: 32rem}
          text: One or two real sentences from the brief.
"""


def design_vocabulary(handles: dict) -> str:
    """DESIGN_VOCABULARY with the site's own token handles in place of the <names>, or "" when it is switched off
    (`nora_design_vocabulary` = 0 in site_config)."""
    try:
        if str(frappe.conf.get("nora_design_vocabulary", 1)).strip().lower() in ("0", "false", "no", "off"):
            return ""
    except Exception:
        pass
    text = DESIGN_VOCABULARY
    for name in ("font-heading", "font-body", "gutter-phone", "gutter", "container", "primary", "secondary", "background", "text"):
        text = text.replace(f"<{name}>", handles.get(name) or {"container": "1200px", "gutter": "48px", "gutter-phone": "24px"}.get(name, ""))
    return text


# //// Neoffice — thin copy is a measure, not an opinion (2026-10-20). With the strong hosted model as the judge the pages
# //// the local writer left short came back "sparse" and were rewritten longer (108 to 130 words became 180 to 200); a
# //// judge under the instructions made for the local model reports a defect a visitor would refuse, not a short page, so
# //// the floor the brief states is checked here, on the words the page really carries, and a page below it is revised
# //// once (a medium point: the judge's own medium points are fixed once, not chased; visual_check.accepted).
def script_word_count(script: str) -> int:
    """The words of the sentences a page's data script carries (the titles and bodies of a repeater's items): text a
    visitor reads that is not in the blocks. The script is `data.name = <JSON>` lines; keys, icon names and one-word
    values are not counted."""

    def sentences(value) -> int:
        if isinstance(value, dict):
            return sum(sentences(v) for v in value.values())
        if isinstance(value, list):
            return sum(sentences(v) for v in value)
        if isinstance(value, str) and " " in value.strip():
            return len(re.findall(r"[^\W\d_]{2,}", value))
        return 0

    decoder, count = json.JSONDecoder(), 0
    for match in re.finditer(r"=\s*(?=[\[{])", script or ""):
        try:
            value, _end = decoder.raw_decode(script, match.end())
        except ValueError:
            continue
        count += sentences(value)
    return count


def thin_copy_issue(blocks: list, page: dict, is_home: bool, density: str | None, script: str = "") -> dict | None:
    """The revision point for a page that carries fewer words than the brief said (copy_length_line), or None."""
    if density == "minimal" or page["type"] in TEXT_BY_NATURE:
        return None
    floor = COPY_FLOOR_WORDS["home" if is_home else "contact" if page["type"] == "contact" else "interior"]
    words = page_word_count(blocks) + script_word_count(script)
    if words >= floor:
        return None
    # under half of the floor the page is a skeleton, not a short page: a high point, so it is rewritten again (up to
    # MAX_REVISIONS) instead of being accepted after one pass (a page written with 3 words came out of one with 46)
    return {
        "severity": "high" if words < floor // 2 else "medium",
        "area": "copy length",
        "problem": f"the page carries {words} words and this kind of page carries at least {floor}: sections are a heading over one short line",
        "fix": "give every section its copy in full (a heading and two or three real sentences, or three or four items with a line each), without adding sections",
    }


# //// Neoffice — the section recipes of a page (recipes.py, 2026-10-21): the plan proposes a starting structure per section, the writer adapts it
def section_recipes_brief(uses: dict, handles: dict, language: str) -> list[str]:
    from builder.site_ai.nora import recipes as section_recipes

    return section_recipes.brief_lines(uses, handles, language)


def _page_recipes(site: dict, planned, page: dict, is_home: bool, hero_line: str, photos: list[str], handles: dict, palette: dict | None, cta: tuple[str, str], motion: str = "Brisk") -> dict:
    """The recipes of a planned page, drawn once and kept for its revisions (so that a plan which ignored the field does not draw
    other variants at every attempt); {} when recipes are switched off or the page is a legal one."""
    from builder.site_ai.logging import ai_log
    from builder.site_ai.nora import recipes as section_recipes

    if not section_recipes.enabled() or page["type"] == "legal":
        return {}
    kept = site.setdefault("recipe_uses", {})
    if page["route"] in kept:
        return kept[page["route"]]
    # the home's first photograph is the hero's (hero.py)
    pool = list(photos[1:] if (is_home and hero_line and photos) else photos)
    dropped: list[str] = []
    uses = section_recipes.uses_for_page(
        planned,
        handles=handles,
        palette=palette,
        page_photos=pool,
        mint=lambda text, n: PLACEHOLDER.format(w=1200, h=800, text=quote(text)),
        cta_href=cta[1],
        seed=site.get("site_name") or "",
        taken=site.setdefault("recipes_taken", {}),
        # with the image backend off a photograph slot is a plain block and costs nothing
        budget=site.setdefault("recipe_budget", {"left": 10**6 if site.get("images_on") is False else section_recipes.image_budget()}),
        left_out=dropped,
        material=section_recipes.site_material(site),
        # //// Neoffice — a section moves no more than the site does (recipes.moves_within, 2026-10-30)
        motion=motion,
    )
    kept[page["route"]] = uses
    if dropped:
        ai_log("info", "Section recipes left out for want of a photograph", page=page["title"], recipes=dropped)
    if uses:
        ai_log(
            "info", "Section recipes", page=page["title"], recipes={i + 1: u.recipe.id for i, u in uses.items()},
            chosen_by_code=[i + 1 for i, u in uses.items() if u.fallback],
        )
    return uses


# //// Neoffice — the client's own words for a page, from the page it replaces (page_texts, neoffice-maintenance#2624): a rebuild
# //// that kept them writes the new page FROM them, and drops none of the facts they state.
def client_words_line(site: dict, page: dict) -> str:
    from builder.site_ai.nora.page_texts import words_for

    words = words_for(page, site.get("client_texts") or [])
    if not words:
        return ""
    return (
        "THE CLIENT'S OWN WORDS for this page (from the page it replaces; the client asked to keep them):\n"
        f"<<<\n{words}\n>>>\n"
        "Write this page FROM them: keep every fact they state (prices, dates and years, names, people, quotes, figures, opening "
        "hours) and what they mean; reorder and reword them to fit the sections and the site's language; drop none, and add no "
        "fact they do not give."
    )


def page_brief_text(site: dict, brief, page: dict, handles: dict, contact_prompt: str, layout_system: str, language: str, photos: list[str], cta: tuple[str, str], palette: dict | None = None, revision: str | None = None, photo_notes: list[str] | None = None) -> str:
    from builder.site_ai.nora.facts import FACTS_RULE, today_line
    from builder.site_ai.nora.hero import hero_recipe

    is_home = page["route"] == "home"
    used_headlines = [h for route, lines in (site.get("headlines_by_route") or {}).items() if route != page["route"] for h in lines]
    # //// Neoffice — an image-led site takes the image-led plans (IMAGE_LED_PLANS); a page
    # //// that is text by nature keeps its own
    minimal = site.get("copy_density") == "minimal" and page["type"] not in TEXT_BY_NATURE
    others = list(site.get("page_types") or [])
    if page["type"] in others:
        others.remove(page["type"])
    # //// Neoffice — read once, before the sections: whether the page can take a booking decides one of them
    offered = available_includes(page["type"], site.get("site_type") or "vitrine", site.get("profile"), site.get("site_name") or "", lang=site.get("lang") or "fr", generator=True)
    plan = page_sections(page, minimal, contact_verified=site.get("contact_verified", True), others=others, brands=site.get("brands") or (), sells=bool(site.get("sells")), books=any(c.books for c in offered))
    # //// Neoffice — the site plan's sections for this page, when a plan was written (site_plan.py,
    # //// 2026-09-16): the static list above is the fallback, not the design.
    from builder.site_ai.nora import site_plan as planner

    planned = planner.page_of(site.get("plan"), page["route"])
    # //// Neoffice — what stands behind the home's hero (hero.py, 2026-10-20): the writer was given the bare word "image" and
    # //// wrote a flat block of the primary colour in 17 homes of 23; the recipe names a photograph under the veil, a gradient or a split
    hero_line = (
        hero_recipe(
            getattr(brief, "hero_style", "") or "", handles, palette, site.get("background_mode") or "", photos[0] if photos else None, language,
            getattr(brief, "site_tone", "") or "",
        )
        if is_home
        else ""
    )
    # //// Neoffice — a revision rewrites the previous version, which carries the structure: the recipes are given to the first write only
    recipe_uses = _page_recipes(site, planned, page, is_home, hero_line, photos, handles, palette, cta, getattr(brief, "motion_style", "") or "Calm") if planned else {}
    given_recipes = {} if revision else recipe_uses
    if planned:
        plan = planner.section_lines(planned, hero_dressed=bool(hero_line), recipes=given_recipes)
    contract = planner.contract_lines(site.get("plan"), is_home)
    sections = "\n".join(f"{i}. {s}" for i, s in enumerate(plan, 1))
    concept = getattr(brief, "design_concept", "") or ""
    signature = getattr(brief, "signature_element", "") or ""
    tone = getattr(brief, "site_tone", "") or ""
    hero = getattr(brief, "hero_style", "") or ""
    # the client's own photographs come with what each shows and what it is for (photos_for_page)
    notes = photo_notes or []
    # //// Neoffice — the photographs a recipe already holds are not offered a second time
    held = {u for use in recipe_uses.values() for u in use.photos}
    photo_lines = "\n".join(f"{i}. {u}" + (f"  ({notes[i - 1]})" if i - 1 < len(notes) else "") for i, u in enumerate(photos, 1) if u not in held)
    includes = [*offered, *[c for c in recipe_includes(page, site) if c.file not in {i.file for i in offered}]]
    page_role = (
        "the HOME page: open with the hero" if is_home
        else "an INTERIOR page: the site renders a title band with the page title above the content, so start directly with the first content section, no hero banner and no repeated page title"
    )
    lines = [
        f"DESIGN DIRECTION: {concept or 'a distinctive direction that fits the brand'} (tone: {tone or 'professional'}; hero style: {hero or 'free'}).",
        f"LAYOUT SYSTEM: {layout_system}. SIGNATURE MOVE: {signature or 'choose one that fits the system'}. Keep the SAME system and move on every page of this site.",
        # //// Neoffice — the sections meet in a shape the site draws (nora/dividers.py, 2026-10-26): the writer drew its own, a row of
        # //// identical triangles on one page and a hair-thin zigzag on the next, and a signature that spoke of dividers asked for them
        (
            "SECTION DIVIDERS: the site draws the shape where two sections meet, the same on every page. Never draw one yourself: no wave, "
            "zigzag, triangle or ridge line, no decorative svg between sections, no band whose only content is a divider. If the SIGNATURE "
            "MOVE speaks of dividers, leave that part out."
        ),
        # //// Neoffice — the ground the client chose, said to the writer on every page and every
        # //// revision (2026-09-17): it was in the brief and the plan, and a revision drifted dark.
        (
            "GROUND: LIGHT, everywhere on this page. Every section's background is white or an off-white and the ink is dark; "
            "no section, band or call-to-action carries a dark or saturated fill. A photograph may be dark, with a scrim for "
            "legibility; the section behind it stays light. The accent belongs to rules, buttons and small marks."
            if site.get("background_mode") == "light"
            else "GROUND: DARK, everywhere on this page: deep backgrounds, light ink, one lighter surface for cards or forms."
            if site.get("background_mode") == "dark"
            else ""
        ),
        # //// Neoffice — the plan's site-wide contract, when there is a plan (site_plan.contract_lines)
        *contract,
        hero_line,
        (f"PAGE NOTES from the plan: {planned.notes}" if planned and planned.notes else ""),
        # //// Neoffice — the grid the header, the band and the footer share (site_grid_line)
        site_grid_line(handles),
        ("INSPIRATION (what the client likes; echo the palette and the mood, never copy): " + " | ".join(site["inspiration"])) if site.get("inspiration") else "",
        today_line(frappe.utils.today()),
        f"BRAND: {site['site_name']}. Activity: {site['activity']}",
        f"POSITIONING: {site.get('differentiators') or 'derive it from the activity'}",
        planner.address_line(site),  # //// Neoffice — « tu » where the client asked for it (site_plan.address_line)
        # //// Neoffice — the words of the page this one replaces, kept at the client's request (page_texts, #2624)
        client_words_line(site, page),
        contact_prompt.strip() if contact_prompt else "",
        FACTS_RULE,
        (
            f"PALETTE (token handles, use them for every brand colour): primary {handles['primary']}, secondary {handles['secondary']}, "
            f"background {handles['background']}, text {handles['text']}. Literal hex only for derived shades (rgba() tints)."
        ),
        (
            # the model knows the handles by role, not by luminance: a cream secondary
            # under white copy was the invisible CTA band of neoffice-maintenance #281
            f"CONTRAST: {palette_roles(palette)}. A dark band uses {handles['text']} as background with {handles['background']} "
            f"as text colour; a light band keeps {handles['text']} as text colour. Never white text on a LIGHT or MID handle."
            if palette else ""
        ),
        (
            f"FONTS: headings '{getattr(brief, 'heading_font', 'Inter')}' as fontFamily {handles['font-heading']}, "
            f"body '{getattr(brief, 'body_font', 'Inter')}' as fontFamily {handles['font-body']}."
        ),
        (
            f"SHAPE: corners {getattr(brief, 'border_radius_style', 'subtle')}, buttons {getattr(brief, 'cta_shape', 'Rounded')}, "
            f"hover {getattr(brief, 'button_hover', 'Darken')}, motion {getattr(brief, 'motion_style', 'Calm')}."
        ),
        f"PAGE: '{page['title']}' at /{page['route']} — {page_role}.",
        (
            # the chrome's band already carries them: a brands page showed "Accueil / Brands"
            # above its own "Home / Brands" (2026-09-12)
            "HEADER: the site's page header already shows the breadcrumb and the page title above this page: "
            "write no breadcrumb of your own."
            if page["type"] != "accueil"
            else ""
        ),
        (
            # //// Neoffice — a legal page is written, not designed (2026-09-15). The model wrote
            # //// marketing copy when given no rule, and a made-up company number on a legal page
            # //// is worse than no page at all.
            "LEGAL PAGE: write the real document, in full, in plain prose — headings and numbered "
            "clauses, ONE column of reading across the page's full width (never a two-column band, "
            "never a narrow column beside an empty half), no photograph, no icon, no ornament, no "
            "button, no coloured band, and no marker of any kind before a heading. Use ONLY the details "
            "BUSINESS DATA gives, and use them in full (the company and VAT numbers, the address). "
            # //// Neoffice — never a blank for the owner (2026-10-26): the page asked the owner to complete the registration and VAT numbers
            # //// the company record holds, and whatever no record holds. A page that asks its owner to finish it is a page nobody finishes.
            "NEVER leave a placeholder, a blank, a square bracket or a note for the owner to complete: what BUSINESS DATA does not give "
            "— share capital, payment providers, delivery and return windows, anything else — is LEFT OUT, the clause written without "
            "it or not written. "
            f"The site is hosted by {legal.SUBPROCESSORS['host']}, {legal.SUBPROCESSORS['host_town'][legal.language_of(site.get('lang'))]} (Switzerland). "
            "Swiss law applies, and the courts of the business's seat (the town of its address) are competent, unless BUSINESS DATA says "
            "otherwise. Never invent a number, a name or a period, and never leave a sentence hanging on a detail you do not have — "
            "'the shop at is operated by' is worse than leaving the phrase out. Close with the date of the last update."
            if page["type"] == "legal" else ""
        ),
        f"SECTIONS, in order, with real copy written in {language}:\n{sections}",
        # //// Neoffice — the starting structures of the sections that have a recipe (recipes.py)
        *section_recipes_brief(given_recipes, handles, language),
        # //// Neoffice — the length of the copy, said (2026-10-20). With the density "standard" nothing told the
        # //// writer how much to write: the strong model wrote 220 to 280 words on an interior page, the local one
        # //// 50 to 210, a heading over one short line, and the reviewer called the page thin every time.
        copy_length_line(page, is_home, site.get("copy_density")),
        (
            # the client's categories by name: without them the category wall came out with no
            # name and two repeated photographs (2026-09-12)
            f"CATEGORIES, in the client's words: {', '.join(site['categories'])}. Name each one exactly so, in this order, "
            "and give each its own photograph tile (the PHOTOS notes say which)."
            if site.get("categories") and (page["type"] == "accueil" or page["route"] == site.get("listing_route"))
            else (
                # the other pages invented sets of their own: "Gather, Studio, Trail, Water, Camp" on
                # About and "Roam, Move, Rest, Gather, Create" on Contact, beside five categories
                # that were Snow, Street, Water, Outdoor and Home (2026-09-13)
                f"CATEGORIES of the site, in the client's words: {', '.join(site['categories'])}. When this page names or "
                "lists categories, it names exactly these, in this order; never a set of its own."
                # //// Neoffice — and shown as tiles, each on its own photograph (category_photo_map)
                + (
                    " Shown as tiles, each takes its own photograph, full bleed, its name as its only text: "
                    + "; ".join(f"{name} {url}" for name, url in site["category_photos"].items())
                    + "."
                    if site.get("category_photos") else ""
                )
                if site.get("categories") else ""
            )
        ),
        (
            f"BRANDS the business carries, in the client's words: {', '.join(site['brands'])}. A page that names brands "
            "names exactly these; never a brand of its own. "
            # //// Neoffice — and never their NUMBER (2026-09-29). A shop's brands page opened on "Nine
            # //// brands, one shelf" and closed on "All nine brands, one basket"; its client asked for both
            # //// to go, because "brands change too fast", and a reseller home titled on the count read
            # //// false the day one name left the list. A count ages in the copy, the names do not.
            "Never count them in a headline or a sentence ('nine brands', 'neuf marques'): the roster changes "
            "faster than the site does and the figure goes stale. Name them, or speak of the selection without a figure."
            if site.get("brands") else ""
        ),
        (
            # //// Neoffice — what the reviewer saw on the pages already written (2026-09-15): the
            # //// same defect was written on every page of a site before anyone looked at one.
            "SEEN BY THE REVIEWER ON THE PAGES ALREADY BUILT, do not repeat them here:\n"
            + "\n".join(f"- {line}" for line in site["seen_before"][-8:])
            if site.get("seen_before") else ""
        ),
        (
            # //// Neoffice — the copy rule of an image-led site (see IMAGE_LED_PLANS)
            "COPY: minimal, the photographs carry the page. Headlines of two to five words, at most one line of twelve "
            "words under a heading, NO paragraph, no list of features, no testimonials, no grid of icons, no band of "
            "figures. When in doubt, cut the text and enlarge the photograph."
            "\nCOMPOSITION: few words is not few shapes. No two sections in a row have the same shape — a full-bleed "
            "photograph, then a two-column band (words on one side, one photograph on the other), then tiles of unequal "
            "weight, then a quiet strip. A name or a caption over a photograph sits ON it, over a veil, never in a bar "
            "under it. Vary the height: a tall section, then a short one. The page must read as one composition, not as "
            "a pile of pictures."
            if minimal else ""
        ),
        (
            # the contact page closed on a "Contact us" button to itself, under its own form
            # (2026-09-13): the page the call to action leads to carries none
            "CTA: this page is where the site's call to action leads: no button to it and no final band inviting to "
            "get in touch; the page closes on its own content."
            if cta[1].rstrip("/") == f"/{page['route']}".rstrip("/")
            else f"CTA: the primary button says '{cta[0]}' and links to '{cta[1]}'; use it once in the hero (home) or the last section, and in the final band."
        ),
        (
            # the pages are written one at a time and each reached for the home's line
            # (page_headlines)
            "HEADLINES ALREADY USED on the site's other pages (write this page's own, never one of these nor a close "
            "variant): " + " | ".join(f"'{h}'" for h in used_headlines[:12])
            if used_headlines else ""
        ),
        (
            "PHOTOS: the client's OWN photographs. Copy each URL exactly, without the note in brackets after it; give each "
            f"a descriptive alt in {language}; use each at most once and follow its note: the hero opens the page, each "
            f"category tile takes the photograph named for it, full bleed, the category's name as its only text; the tiles "
            f"of one grid are alike: each gets a photograph, or none does:\n{photo_lines}"
            if notes
            else "PHOTOS AVAILABLE (placeholders that the site replaces with real photos after the build; use each at most once, "
            f"copy the URL exactly, give it a descriptive alt in {language}; the cards of one grid are alike: each gets a photo, "
            f"or none does):\n{photo_lines}"
        ),
        (
            # //// Neoffice — the brand's own mark as an ornament (2026-09-15): a site whose emblem
            # //// is a shape (a monogram, a circle of parts, a numeral) has a graphic device of its
            # //// own, and inventing another one for the page is how a photo collage ended up
            # //// looking like a lifebuoy. Once per page at most, quiet, and never in the chrome's
            # //// place — the header already carries the logo.
            f"THE BRAND'S MARK: the IMAGE at {site['mark']} — the site's own emblem. You MAY place it ONCE on this "
            "page as a BACKGROUND ornament: a layer behind one section's copy, at least 280px across and at most 0.12 "
            "opacity, or oversized and cropped by that section's edge. It is the image file and nothing else: never a "
            "letter, a digit or a shape copied out of it. It is never an inline picture beside a heading, never a "
            "bullet or an icon, never a logo in the page (the header already shows it), never on the hero, and never "
            "in more than one section. Leave it out when nothing on this page calls for it."
            if site.get("mark") and page["type"] not in TEXT_BY_NATURE else ""
        ),
        (
            f"ACCENT: {handles['accent']} is the site's signature accent (kickers, badges, one highlight per section, "
            "sparingly); use it instead of inventing another bright colour, and no other raw hex."
            if handles.get("accent") else ""
        ),
        (
            # the model wrote "d un", "l écoute": a space where the apostrophe goes (2026-09-13)
            "FRENCH: every elision takes the apostrophe ’ (d’un, l’équipe, qu’il, aujourd’hui), never a space in its place."
            if language.lower().startswith("fr")
            else ""
        ),
        "CLASS CONTRACT: " + CLASS_CONTRACT,
        components_prompt(includes),
        (
            # //// Neoffice — two rules the look kept finding broken (2026-09-17): a brand marquee that
            # //// reads as empty at rest, and a heading promising "three reasons" over a repeater whose
            # //// data never came. What a page shows must be there when it renders.
            "RULES: everything reads at rest: no marquee, no auto-scrolling strip, nothing that only appears on hover, on "
            "scroll or after a script; a brand row is a static row of names or logos. No section is a heading over "
            "nothing: a repeat block carries its `items` inline unless the brief names a live data key, and the content "
            "a heading announces is written in full under it. "
            "no header, navigation or footer sections (the site chrome is rendered around the page); no lorem; "
            f"business data verbatim; spell the brand name exactly '{site['site_name']}'; every text in {language}; "
            "no em dashes; mobile-first m_style on every grid; font sizes in rem or clamp(), never a bare vw "
            "(h1 at most 4.5rem, h2 3.25rem, body text 1.35rem on desktop). A repeat block carries the grid classes "
            "itself (u-grid u-grid--3 on the repeat, never on a div around it: the clones would stack in one column). "
            "In a 12-column grid the spans of a text block and of a media block never overlap: text never runs under an image. "
            # //// Neoffice — added: every "Learn more" must be a real link to a route, cards of a
            # //// group share the same action, and a button never takes the colour of the section
            # //// it sits on (0d1ae82c "feat(design system): buttons that read anywhere, calls to
            # //// action that lead somewhere, no client names in comments")
            "Every invitation to go further ('Learn more', 'Discover', 'See the…') is a real link: an <a> with an href to one "
            "of this site's routes, never a bare span; the cards of a group carry the same action each. In a pair of buttons "
            "the main action comes first, on the left. A button never wears the colour of the section it sits on: no "
            "u-btn--primary on a section painted in the primary colour (use u-btn--secondary or u-btn--outline there)."
        ),
        revision or "",
    ]
    return "\n".join(line for line in lines if line)


def by_route_page(pages: list[dict], created: dict) -> dict:
    """The planned page a created entry was written from (its title, route and type)."""
    planned = created.get("planned") or str(created.get("route") or "").strip("/")
    return next((p for p in pages if p["route"] == planned), {"title": created.get("title"), "route": planned, "type": created.get("type") or "generic"})


def keeps_own_logo(logo_type, logo_image, host_logo) -> bool:
    """//// Neoffice — whether a profile's chrome carries a logo of its OWN: an image that is not
    the host site's (a new Variant is bootstrapped from the host's Single, logo included, and that
    inherited logo is the one a build must NOT keep). 2026-09-16.

    //// Neoffice — a logo the chrome parked is kept too (2026-10-20): a logo that cannot be seen on
    //// its ground gives way to the site's name (logo_contrast.settle_chrome_logos), type "Text", and
    //// its file stays on the config. The next build, asked without a logo, must not mistake it for a
    //// text logo with nothing behind it and wipe the client's file: it is measured again against the
    //// new ground. `logo_type` stays in the signature for the callers; it no longer decides."""
    return bool(logo_image) and str(logo_image) != str(host_logo or "")


def keeps_own_footer_mark(footer_image, header_image, host_logos) -> bool:
    """//// Neoffice — whether the footer carries a mark of its OWN (neoffice-maintenance #1773): an
    image that is neither a copy of the header's logo nor one a profile's Variant inherited, with the
    rest of its chrome, from the host's Single (`host_logos`: both of the Single's files, the footer's
    emblem included). The footer was judged against the header's logo alone: a header wiped of the
    host's logo (keeps_own_logo) has none, so every footer logo differed from it, and the host's passed
    for a mark the client had chosen: the host's identity stayed in the foot of another site. A site
    with no host to inherit from (the Single itself) passes an empty set: its footer logo is its own."""
    footer = str(footer_image or "")
    return bool(footer) and footer != str(header_image or "") and footer not in host_logos


def _host_logo() -> str | None:
    """The host site's own logo (the Single's), the one a profile's Variant inherits."""
    try:
        return frappe.db.get_single_value("Website Header Footer Config", "logo_image")
    except Exception:
        return None


def _host_logos() -> set[str]:
    """//// Neoffice — both logo files of the host site's Single (header, footer): the ones a profile's
    Variant is bootstrapped with (see keeps_own_footer_mark)."""
    logos = set()
    for field in ("logo_image", "footer_logo_image"):
        try:
            value = frappe.db.get_single_value("Website Header Footer Config", field)
        except Exception:
            continue
        if isinstance(value, str) and value.strip():
            logos.add(value.strip())
    return logos


def _progress(ctx, job_id: str, message: str, progress: int, extra: dict | None = None) -> None:
    from builder.api import _update_generation_status

    try:
        ctx.events.emit("progress", message=message)
    except Exception:
        pass
    _update_generation_status(job_id, {"status": "running", "progress": progress, "current_step": message, **(extra or {})})


PAGE_STREAM_MAX_CHARS = 80_000  # a page of YAML is 10 to 20 k characters; beyond this the model is looping
# a page after a long think still needs its 60 to 120 s of YAML: the ceiling sits above
# the thinking budget plus that, not at the old 480 s that cut streams mid-page
# //// Neoffice — 900 since K3 writes the pages (2026-09-16): at reasoning_effort "high" its first
# //// line came after 187 s on a four-section page and the page took 244 s; a home is longer.
PAGE_STREAM_MAX_SECONDS = 900
# a stream that has sent nothing at all after this long is a stalled connection, not
# a slow page: the Contact page of the B2C regeneration waited the full 480 s twice
# for nothing before the retry
PAGE_STREAM_FIRST_CHUNK_SECONDS = 90
# a thinking model (Kimi K2.7) streams its reasoning before the first line of YAML;
# on a home page that alone takes over 90 s, and counting only content killed two
# healthy attempts in a row (B2B regeneration, 2026-09-08). Reasoning proves the
# stream is alive; it only has to end within this budget. 300 s cut two healthy pages
# of the B2B regeneration at 42 k and 52 k characters of reasoning (they finished on
# the retry in about six minutes); 420 s covers what was measured.
# //// Neoffice — 660 for the same reason (K3 "high": 187 s measured, a home thinks longer); the
# //// limit exists to catch a stall, not to hurry a model that was asked to think.
PAGE_STREAM_THINKING_SECONDS = 660
# //// Neoffice — how much of the previous version a revision carries back to the writer
PREVIOUS_YAML_MAX_CHARS = 60_000


def _delta_parts(chunk) -> tuple[str, str]:
    """The (content, reasoning) text of one streamed chunk. Thinking models send their
    reasoning as `reasoning_content` (litellm's Delta attribute, or the provider's own
    field) with an empty content, for minutes, before the first line of the answer."""
    choices = getattr(chunk, "choices", None)
    if not choices:
        return "", ""
    delta = choices[0].delta
    reasoning = getattr(delta, "reasoning_content", None)
    if not reasoning:
        extra = getattr(delta, "provider_specific_fields", None)
        reasoning = extra.get("reasoning_content") if isinstance(extra, dict) else None
    return (getattr(delta, "content", None) or ""), (reasoning or "")


class OutputCut(Exception):
    """The provider ended the stream at its output ceiling (finish_reason "length"): what arrived is
    kept in `text`. A local model sits behind a gate that caps max_tokens whatever the caller asked
    for (4 096 on the plain lane), so a page of YAML is cut mid-section and, until now, was built
    from its valid prefix as if it were whole (2026-10-19)."""

    def __init__(self, message: str, text: str):
        super().__init__(message)
        self.text = text


# //// Neoffice — how many times a page cut at the provider's output ceiling is resumed (see _stream_text)
CONTINUATION_ROUNDS = 3


def _stream_text(ctx, model: str, messages: list, params: dict, keep_cut: bool = False) -> str:
    """A page of YAML, streamed (see _stream_once). //// Neoffice — and resumed when the provider cuts it
    at its output ceiling (finish_reason "length"): the text so far, back to its last whole line, goes
    back as the start of the assistant's own message (`continue_final_message`, which vLLM serves) and the
    model carries on from there, up to CONTINUATION_ROUNDS times. A local model behind a gate that caps
    max_tokens at 4 096 cut every page at about 17 000 characters, and the page was built from its prefix;
    a small model with a short output window does the same. Resumed, the ceiling stops mattering. A
    provider that refuses the resume leaves the page as it was: cut, retried or kept (see OutputCut).

    //// Neoffice — two more cases since 2026-12-25. The host's own model does not carry on (thinking.resumes): it is
    never asked to, its cut page is asked again, shorter. And a resume that does not fit what it follows (another
    indentation, a comment, the page from its middle) leaves the page cut as it was: glued, the two parts were no YAML
    at all, and three pages of seven were lost with "no usable blocks" where a shorter page was one retry away."""
    from builder.ai.page_writer import parse_generation_yaml
    from builder.site_ai.logging import ai_log
    from builder.site_ai.nora import thinking

    text, finish = _stream_once(ctx, model, messages, params)
    first, rounds, most = text, 0, CONTINUATION_ROUNDS if thinking.resumes(model) else 0
    while finish == "length" and rounds < most and len(text) < PAGE_STREAM_MAX_CHARS and not ctx.is_cancelled():
        rounds += 1
        head = text[: text.rfind("\n") + 1] or text
        resume = {**params, "extra_body": {**(params.get("extra_body") or {}), "continue_final_message": True, "add_generation_prompt": False}}
        try:
            more, finish = _stream_once(ctx, model, [*messages, {"role": "assistant", "content": head}], resume, already=len(head))
        except Exception as exc:
            ai_log("warning", "Page stream could not be resumed", model=model, round=rounds, error=str(exc)[:160])
            break
        # //// Neoffice — a provider that does not carry on from the assistant's own text writes the page again
        # //// from its first line (2026-12-11, Qwen4 on the host: three resumes wrote the same page three times,
        # //// 64 000 characters, then the page was asked again anyway): that is no resume. A new page that ended
        # //// is the page; one cut again leaves the first one cut
        if _starts_again(head, more):
            ai_log("warning", "Page stream resume started the page again", model=model, round=rounds, chars=len(head), added=len(more), finish=finish)
            if finish != "length":
                text = more
            break
        ai_log("info", "Page stream resumed after the output ceiling", model=model, round=rounds, chars=len(head), added=len(more))
        text = head + more
    # //// Neoffice — the parts of a resumed page read as one document, or the page is the cut one (see the docstring)
    if rounds and finish != "length" and text != first and not parse_generation_yaml(text):
        ai_log("warning", "Page stream resume does not fit the page", model=model, rounds=rounds, chars=len(first), added=len(text) - len(first))
        text, finish = first, "length"
    # //// Neoffice — a stream still cut after its resumes is a half page (see OutputCut)
    if finish == "length":
        ai_log("warning", "Page stream cut at the provider's output ceiling", model=model, chars=len(text), kept=keep_cut)
        if not keep_cut:
            raise OutputCut(f"the model's output was cut at the provider's ceiling after {len(text)} characters", text)
    return text


def _starts_again(head: str, more: str) -> bool:
    """//// Neoffice — whether a resume opens with the same first two lines as the page it was to carry on
    (see _stream_text): a page's opening (`el: div` then `name: body`) is never what follows its middle."""
    first = [line for line in head.splitlines() if line.strip()][:2]
    again = [line for line in more.splitlines() if line.strip()][:2]
    return len(first) == 2 and first == again


def _stream_once(ctx, model: str, messages: list, params: dict, already: int = 0) -> tuple[str, str | None]:
    """A page of YAML takes minutes to write: stream it, as upstream's artifact
    generator does, so the provider's read timeout counts between chunks instead
    of over the whole completion. Stops early when the user cancels the turn, and
    gives up on a runaway generation (size or wall clock) so the page is retried
    instead of holding the whole build. Returns (text, finish_reason)."""
    from builder.ai import llm

    stream = llm.complete(model, messages, params, stream=True)
    parts: list[str] = []
    size, thought, started = 0, 0, time.time()
    finish = None
    try:
        for chunk in stream:
            if ctx.is_cancelled():
                break
            elapsed = time.time() - started
            if already + size > PAGE_STREAM_MAX_CHARS or elapsed > PAGE_STREAM_MAX_SECONDS:
                raise TimeoutError(f"page generation runaway after {size} chars / {int(elapsed)} s")
            if not size and not thought and elapsed > PAGE_STREAM_FIRST_CHUNK_SECONDS:
                raise TimeoutError(f"page generation stalled: no output after {int(elapsed)} s")
            if not size and elapsed > PAGE_STREAM_THINKING_SECONDS:
                raise TimeoutError(f"page generation still thinking after {int(elapsed)} s ({thought} chars of reasoning)")
            try:
                ctx.record_usage(chunk, model=model)
            except Exception:
                pass
            # //// Neoffice — and into the build's own tally (builder/ai/meter.py, 2026-09-15): the
            # //// agent's ctx counts a chat turn, and a scripted build has no ctx worth the name.
            try:
                from builder.ai import meter

                meter.add(model, getattr(chunk, "usage", None))
            except Exception:
                pass
            delta, reasoning = _delta_parts(chunk)
            thought += len(reasoning)
            if delta:
                parts.append(delta)
                size += len(delta)
            choices = getattr(chunk, "choices", None)
            if choices and getattr(choices[0], "finish_reason", None):
                finish = choices[0].finish_reason
    finally:
        try:
            stream.close()
        except Exception:
            pass
    return "".join(parts), finish


def _page_model(ctx) -> str:
    """The heavy model for page YAML (and for the brief, the plan and the pictures read on the way): the host's
    own site model when `nora_site_model` names a registered route, else the managed page model when the
    instance is managed and it is registered, else the chat's model."""
    from builder.ai.models import ModelRegistry
    from builder.site_ai.capabilities import is_managed
    from builder.site_ai.config import get_ai_settings
    from builder.site_ai.managed import ROUTE_PREFIX

    # //// Neoffice — a host that writes its sites with a model of its own names it once, in site_config
    # //// (`nora_site_model`, e.g. "nora/nora" for the local one), whatever model the chat is on and
    # //// whatever the managed provider serves: `openai_model` and `openai_page_model` cannot say it, they
    # //// also feed the managed provider, which drops an id its gateway does not serve (2026-10-20).
    # //// Unset, or naming a route nobody registered: nothing changes. Remove the key to go back.
    site_model = str(frappe.conf.get("nora_site_model") or "").strip()
    if site_model and ModelRegistry.find(site_model):
        return site_model
    if is_managed():
        candidate = f"{ROUTE_PREFIX}/{get_ai_settings().page_model}"
        if ModelRegistry.find(candidate):
            return candidate
    return ctx.model


# //// Neoffice — the site editor lists a site's legal pages, and its footer links them, from these two fields
def _name_nature(doc, page: dict) -> None:
    legal_page = page.get("type") == "legal"
    doc.page_nature = "Legal" if legal_page else "Designed"
    route = str(page.get("route") or "").strip("/").lower()
    kinds = {"terms": "Terms of sale", "privacy": "Privacy policy", "legal": "Legal notice"}
    doc.legal_type = next((kinds[kind] for kind, routes in LEGAL_ROUTES.items() if route in routes), "") if legal_page else ""


def _write_page(page: dict, blocks: list, data_script: str, profile: str | None, host_page: str | None, description: str) -> tuple[str, str]:
    """Create (or refill the host page as) a published Builder Page. Returns (name, route)."""
    # compact_json lives in builder.utils (page_writer only re-exported it until upstream 1.38.0)
    from builder.api import _blocks_fingerprint
    from builder.utils import compact_json

    payload = compact_json(blocks)
    # a page that carries its own description (the fixed legal pages: legal.description) keeps it over the one taken from its body
    description = page.get("description") or description
    scoped = frappe.db.has_column("Builder Page", "neo_website_profile")
    # //// Neoffice — the page says the site's language (2026-11-18): `<html lang>` came from the Builder's setting, so a site built in
    # //// English on a French instance said « fr » to browsers, screen readers and the words its forms choose by it
    language = page_language(profile)
    if host_page and frappe.db.exists("Builder Page", host_page):
        name = host_page
        doc = frappe.get_doc("Builder Page", name)
        doc.page_title = page["title"]
        doc.blocks = payload
        doc.draft_blocks = payload
        doc.page_data_script = data_script or ""
        doc.published = 1
        doc.meta_description = description
        if scoped:
            doc.neo_website_profile = profile
        if language:
            doc.language = language
        _name_nature(doc, page)
        doc.save(ignore_permissions=True)
    else:
        doc = frappe.new_doc("Builder Page")
        doc.page_title = page["title"]
        doc.blocks = payload
        doc.draft_blocks = payload
        doc.page_data_script = data_script or ""
        doc.published = 1
        doc.meta_description = description
        if scoped and profile:
            doc.neo_website_profile = profile
        if language:
            doc.language = language
        _name_nature(doc, page)
        doc.insert(ignore_permissions=True)
        name = doc.name
    route = page["route"]
    occupant_filters = {"route": route, "is_template": 0, "name": ("!=", name)}
    if scoped:
        occupant_filters["neo_website_profile"] = profile if profile else ("is", "not set")
    if frappe.db.get_value("Builder Page", occupant_filters, "name"):
        route = f"{route}-{frappe.generate_hash(length=4)}"
    # the fingerprint must match what the row holds: the doctype re-serialises blocks on
    # save, and the draft is what classify_existing_pages hashes first
    stored_draft, stored_blocks = frappe.db.get_value("Builder Page", name, ["draft_blocks", "blocks"])
    frappe.db.set_value(
        "Builder Page",
        name,
        {"route": route, "ai_generated_at": now(), "ai_blocks_hash": _blocks_fingerprint(stored_draft or stored_blocks)},
        update_modified=False,
    )
    # //// Neoffice — db.set_value skips on_update, so the route cache is cleared here (2026-09-17):
    # //// a suffixed route, or a page that replaced a deleted one, must be found at once
    try:
        from builder.builder.doctype.builder_page.builder_page import find_page_with_path

        find_page_with_path.clear_cache()
    except Exception:
        pass
    frappe.db.commit()
    return name, route


def _describe(blocks: list) -> str:
    from builder.api import _describe_page

    try:
        return _describe_page(blocks) or ""
    except Exception:
        return ""


# //// Neoffice — added (2026-11-18): the language a page of this site is written in, as its profile says (set at the start of a build)
def page_language(profile: str | None) -> str | None:
    if not profile or not frappe.db.has_column("Website Profile", "language"):
        return None
    return (frappe.db.get_value("Website Profile", profile, "language") or "").strip() or None


def remember_site_language(profile: str | None, lang: str | None) -> bool:
    """The site speaks the language it was written in: the theme renders the chrome of a
    profile's pages (breadcrumb, footer, forms) in the profile's language, where an English
    site built on a French instance showed "Accueil" and a French contact form (2026-09-12)."""
    if not (profile and lang) or not frappe.db.has_column("Website Profile", "language") or not frappe.db.exists("Language", lang):
        return False
    frappe.db.set_value("Website Profile", profile, "language", lang)
    return True


# //// Neoffice — the legal pages of a shop (2026-09-15): their routes, whatever language they were
# //// written in. A storefront links every one it has in its footer, and the build says which are
# //// missing.
LEGAL_ROUTES = {
    "terms": ("terms", "terms-conditions", "terms-and-conditions", "cgv", "cgu", "conditions-generales", "conditions-generales-de-vente", "agb"),
    "privacy": ("privacy", "privacy-policy", "politique-de-confidentialite", "confidentialite", "datenschutz"),
    "legal": ("legal", "legal-notice", "mentions-legales", "impressum"),
}


def legal_pages(profile: str | None) -> list[tuple[str, str]]:
    """The site's legal pages, as (route, title), in the order a footer names them."""
    try:
        filters = {"published": 1}
        if profile:
            filters["neo_website_profile"] = profile
        rows = frappe.get_all("Builder Page", filters=filters, fields=["route", "page_title"])
    except Exception:
        return []
    found: list[tuple[str, str]] = []
    for kind in ("terms", "privacy", "legal"):
        for row in rows:
            route = str(row.get("route") or "").strip("/").lower()
            if route in LEGAL_ROUTES[kind] and not any(route == known.strip("/") for known, _ in found):
                found.append((f"/{route}", row.get("page_title") or route))
                break
    return found


def _is_legal_route(route: str) -> bool:
    """Whether a route is one of the site's legal pages (terms, privacy, legal notice)."""
    bare = str(route or "").strip("/").lower()
    return any(bare in known for known in LEGAL_ROUTES.values())


class BriefAlreadyWritten(Exception):
    """//// Neoffice — the site's design brief was reused, so this build does not write one."""


LEGAL_PLANNED = {
    "terms": ("terms-conditions", "Terms & Conditions"),
    "privacy": ("privacy-policy", "Privacy Policy"),
    # //// Neoffice — added (2026-10-22): the legal notice every site carries beside its privacy policy (legal.py)
    "legal": ("legal-notice", "Legal Notice"),
}


def sells_to_visitors(profile: str | None, site_type: str) -> bool:
    """Whether the site is a shop for its legal pages: a storefront by its type, or a profile that sells (an account to request, a basket,
    an order). The terms and the privacy policy follow the same answer (2026-10-23: the terms were planned for such a profile and its
    policy spoke of neither accounts nor orders, because the policy asked a narrower question than the plan)."""
    return site_type in ("ecommerce", "ecommerce_search") or bool(profile and _profile_sells(profile))


def plan_legal_pages(pages: list[dict], profile: str | None, site_type: str, lang: str = "fr") -> list[dict]:
    """The legal pages a site must have and does not: neither already planned nor already on the site.

    //// Neoffice — every site carries its privacy policy and its legal notice (2026-10-22, legal.py): the Swiss
    Federal Act on Data Protection (art. 19) asks that a visitor be told who processes what they give and why, and
    a showcase site has a contact form like the others. The terms stay a shop's: only a shop sells under them."""
    sells = sells_to_visitors(profile, site_type)
    planned = {str(p.get("route") or "").strip("/").lower() for p in pages}
    already = {route.strip("/") for route, _ in legal_pages(profile)}
    out: list[dict] = []
    for kind in ("terms", "privacy", "legal") if sells else ("privacy", "legal"):
        known = LEGAL_ROUTES[kind]
        if any(route in known for route in planned | already):
            continue
        route, title = LEGAL_PLANNED[kind]
        title = legal.title({"terms": "terms", "privacy": "privacy"}.get(kind, "notice"), lang)
        out.append({"title": title, "route": route, "type": "legal"})
    return out


def missing_legal_pages(profile: str | None) -> list[str]:
    """Which of the legal pages a shop needs it does not have."""
    have = {route.strip("/") for route, _ in legal_pages(profile)}
    return [kind for kind in ("terms", "privacy") if not any(route in LEGAL_ROUTES[kind] for route in have)]


# //// Neoffice ▼▼▼ — the site's root points at the new home as soon as it exists (2026-09-15).
# //// A rebuild deletes the old pages first, and the profile was only told its home page at the very
# //// end: for the twenty-five minutes in between, the root of a live site served the instance's own
# //// welcome screen — "Bienvenue sur Neoffice", with a sign-in button, to the client's visitors.
def point_home_at(profile: str | None, page_name: str) -> None:
    """Tells the site which page is its home, now rather than at the end of the build."""
    if not page_name:
        return
    try:
        if profile and frappe.db.exists("DocType", "Website Profile"):
            frappe.db.set_value("Website Profile", profile, "home_page", page_name)
            frappe.cache.delete_value("nt_website_profiles_by_host")
            # //// Neoffice — every name that begins with it: Frappe 15 keeps the pages in one hash, Frappe 16 one name a page
            frappe.cache.delete_keys("website_page")
            # //// Neoffice — and the route lookup (2026-09-17): cached for an hour, it answered
            # //// "home" for this profile with a page deleted at the start of the build
            from builder.builder.doctype.builder_page.builder_page import find_page_with_path

            find_page_with_path.clear_cache()
        else:
            frappe.db.set_value("Website Settings", "Website Settings", "home_page", "home")
            frappe.db.set_value("Builder Settings", "Builder Settings", "home_page", "home")
        frappe.db.commit()
    except Exception:
        # the end of the build sets it again: a failure here is not worth losing the build over
        pass
# //// Neoffice ▲▲▲


# //// Neoffice ▼▼▼ — the menu is made of the site's pages, not of this run's (2026-09-15).
# //// apply_navigation rebuilt the menu from `created` alone, so a build of ONE page left a site
# //// with a one-entry menu. That is why every fix, however small, meant regenerating the whole
# //// site: four full rebuilds in a day, each one paying again for five pages nobody had asked to
# //// change. A run now writes the menu from what the site HAS — the pages it just built, plus the
# //// published ones it left alone, in the order they were created.
def site_pages_for_menu(created: list[dict], profile: str | None, order: list[str] | None = None) -> list[dict]:
    """The site's pages as the menu should name them: the ones just built, plus the published
    ones this run did not touch, IN THE ORDER THE MENU ALREADY HAD.

    //// Neoffice — `order` added 2026-09-16. Without it the pages this run wrote came first, so
    rebuilding the Contact page on its own moved Contact to the third entry of a menu that read
    Home, Shop, Brands, About, Contact — a rule the user had stated twice. A run that writes one
    page has no business reordering a menu: the order the site already has wins, and only a page
    the menu does not know yet is appended. On any failure, just what was built — a menu of this
    run's pages beats no menu."""
    built = {p["name"] for p in created}
    out = list(created)
    try:
        filters = {"published": 1, "is_template": 0}
        if profile and frappe.db.has_column("Builder Page", "neo_website_profile"):
            filters["neo_website_profile"] = profile
        rows = frappe.get_all("Builder Page", filters=filters, fields=["name", "page_title", "route"], order_by="creation")
    except Exception:
        return out
    seen_routes = {str(p.get("route") or "").strip("/") for p in created}
    for row in rows:
        route = str(row.get("route") or "").strip("/")
        if row["name"] in built or route in seen_routes:
            continue
        seen_routes.add(route)
        out.append({"name": row["name"], "title": row.get("page_title") or route, "route": f"/{route}", "planned": route})
    if not order:
        return out
    # the order the menu already had; a route it does not know goes to the end, in the order
    # the pages were created.
    # //// Neoffice — the home answers to three spellings: the menu names it "/" (an empty key
    # //// once stripped), the page's route is "home" or "index". Keyed on the raw string alone,
    # //// the home matched nothing and went to the END of its own menu.
    def key(route: str) -> str:
        bare = str(route or "").strip("/").lower()
        return "" if bare in ("", "home", "index") else bare

    known = {key(route): rank for rank, route in enumerate(order)}
    return sorted(out, key=lambda p: known.get(key(p["route"]), len(known) + out.index(p)))
# //// Neoffice ▲▲▲


def footer_blurb(text: str) -> str:
    """The site's activity as a visitor reads it in the footer: its first paragraph, in plain words.

    The activity a build receives is written for a model, and may carry a brief's scaffolding:
    one arrived ending with the brief's own "## REAL BUSINESS DATA (use EXACTLY these values)"
    section and its list of contact details, and the footer printed "## REAL BUSINESS DATA (u",
    cut at 200 characters, on every page of the site (2026-09-18). What follows a blank line or
    a heading is for the model, never for the footer; a heading or list marker is dropped."""
    import re

    text = (text or "").strip()
    first = re.split(r"\n\s*\n|\n\s*#{1,6}\s", text, maxsplit=1)[0]
    lines = [line.strip() for line in first.splitlines() if not re.match(r"\s*(#{1,6}\s|[-*•]\s)", line)]
    return " ".join(line for line in lines if line)


SOCIAL_LINK_FIELDS = ("facebook_url", "twitter_url", "instagram_url", "linkedin_url", "youtube_url", "pinterest_url")


def _host_social_links() -> dict[str, str]:
    """//// Neoffice — the social links of the host site's Single, the ones a profile's Variant is bootstrapped with
    (see drop_inherited_social_links)."""
    links = {}
    for field in SOCIAL_LINK_FIELDS:
        try:
            value = frappe.db.get_single_value("Website Header Footer Config", field)
        except Exception:
            continue
        if isinstance(value, str) and value.strip():
            links[field] = value.strip()
    return links


def drop_inherited_social_links(config, host_links: dict[str, str]) -> list[str]:
    """//// Neoffice — a generated site links to the networks it was GIVEN, never to the host's or to a placeholder
    (2026-10-24, found on a real build: a fiduciary's footer carried Instagram, LinkedIn and YouTube icons that
    all went to "#"). A profile's Variant is bootstrapped with every field of the host's Single, so it came with
    the host's links, and the generator never sets one. A link is dropped when it is not an address (`#`, empty,
    `javascript:`) or when it is the host's own; one the owner typed stays. With none left the row of icons goes
    too. Returns the fields cleared."""
    cleared, kept = [], 0
    for field in SOCIAL_LINK_FIELDS:
        value = str(config.get(field) or "").strip()
        if not value:
            continue
        is_address = value.lower().startswith(("http://", "https://"))
        if is_address and value != host_links.get(field):
            kept += 1
            continue
        config.set(field, "")
        cleared.append(field)
    if cleared and not kept:
        config.set("show_social_links", 0)
    return cleared


# //// Neoffice — the page the call to action leads to is not a menu entry (2026-10-26): "Contact" stood in the menu beside a "Contact us"
# //// button that leads to the same page. The button already says it, and in a menu of five entries a repeated one is the most visible fault.
def menu_pages(created: list[dict], cta_url: str = "") -> list[dict]:
    """The pages of the menu, in their order: never the home (the logo is the way home), never a legal page (the footer holds them), never
    the page the header's call to action leads to, never one twice."""
    cta = str(cta_url or "").split("#")[0].rstrip("/")
    seen, kept = set(), []
    for page in created:
        route = page["route"]
        if route in seen or route in ("/", "/home", "/index") or _is_legal_route(route):
            continue
        if cta and route.rstrip("/") == cta:
            continue
        seen.add(route)
        kept.append(page)
    return kept


def apply_navigation(config, created: list[dict], site_type: str, description: str | None, profile: str | None, lang: str = "fr", site_name: str = "") -> None:
    """Menu, footer and home page from the pages the SITE has (site_pages_for_menu), which is
    the pages this run built plus the published ones it left alone. Labels are translated into
    the site's language, not the operator's session."""
    # //// Neoffice — the order the menu already has, read BEFORE it is cleared (2026-09-16)
    previous_order = [str(getattr(row, "url", "") or "").strip("/") for row in (config.menu_items or [])]
    created = site_pages_for_menu(created, profile, previous_order)
    config.menu_items = []
    # /all-products is the instance's catalogue: on another business's profile it would
    # be someone else's shop in this site's menu (the florist listed the bakery)
    # //// Neoffice — moved out of the pages loop below (8756214d "feat(chrome): a menu that
    # //// folds by itself, a CTA that reads on its header, no Home entry"): that loop no
    # //// longer visits a "Home" entry to hang the Shop/Catalogue append off, so it now runs
    # //// once here instead.
    if not _other_business(profile, site_name):
        if site_type in ("ecommerce", "ecommerce_search"):
            config.append("menu_items", {"label": _("Shop", lang=lang), "url": get_listing_route(), "is_external": False, "open_in_new_tab": False})
        elif _profile_is_b2b(profile) and _webshop_installed():
            # a B2B site is a shop window whatever its site type (see _profile_is_b2b)
            config.append("menu_items", {"label": _("Catalogue", lang=lang), "url": get_listing_route(), "is_external": False, "open_in_new_tab": False})
        elif _profile_sells(profile) and _webshop_installed():
            # //// Neoffice — a B2C storefront of the same business sells too (see _profile_sells)
            config.append("menu_items", {"label": _("Shop", lang=lang), "url": get_listing_route(), "is_external": False, "open_in_new_tab": False})
    # //// Neoffice — a shop's menu opens on the home (2026-09-15): the Shop entry came first, and a
    # //// shop before the home is not a menu anyone writes. A showcase keeps its logo as the way
    # //// home; a storefront names both, Home then Shop.
    if config.menu_items and str(getattr(config.menu_items[0], "url", "") or "") == get_listing_route():
        shop = config.menu_items[0]
        config.menu_items = []
        config.append("menu_items", {"label": _("Home", lang=lang), "url": "/", "is_external": False, "open_in_new_tab": False})
        config.append("menu_items", {"label": shop.label, "url": get_listing_route(), "is_external": False, "open_in_new_tab": False})
    # the logo is the way home, the legal pages belong to the footer, and the page the call to action leads to is the button's (menu_pages)
    for page in menu_pages(created, config.get("cta_url") or ""):
        config.append("menu_items", {"label": page["title"], "url": page["route"], "is_external": False, "open_in_new_tab": False})
    # //// Neoffice — a mark chosen for the footer stays (2026-09-15): the build copied the header's
    # //// over it at every rebuild, and a site whose footer carries another mark lost it each time.
    # //// But the host's footer logo, inherited by a profile's Variant, is not a mark the client chose
    # //// (neoffice-maintenance #1773): it is cleared like the header's, the footer then shows the
    # //// header's logo or the site's name. Decided here, before the contrast check measures the footer.
    footer_image = config.get("footer_logo_image")
    host_logos = _host_logos() if profile and footer_image else set()
    own_mark = keeps_own_footer_mark(footer_image, config.get("logo_image"), host_logos)
    for field, value in (("footer_logo_type", config.get("logo_type")), ("footer_logo_text", config.get("logo_text")), ("footer_logo_image", config.get("logo_image")), ("show_footer_logo", True), ("footer_menu_source", "Custom links")):
        if own_mark and field in ("footer_logo_type", "footer_logo_image"):
            continue
        if hasattr(config, field):
            config.set(field, value)
    # //// Neoffice — no description (None: a partial build without a plan) keeps the footer's sentence the site has (2026-11-18)
    if hasattr(config, "footer_description") and description is not None:
        from builder.api import _shorten_for_footer

        config.footer_description = _shorten_for_footer(footer_blurb(description))
    if hasattr(config, "footer_links"):
        config.footer_links = []
        for page in created:
            home = page["route"] in ("/", "/home", "/index")
            # //// Neoffice — the legal pages are not navigation (2026-09-15): the chrome puts them
            # //// on their own row at the very bottom, quieter and lower than the site's pages
            # //// (hf_utils/header_footer.py::_legal_links). Listed here they would sit between
            # //// Brands and Contact, and on a Centered footer in the same single row as them.
            if _is_legal_route(page["route"]):
                continue
            config.append("footer_links", {"column_name": _("Navigation", lang=lang), "label": _("Home", lang=lang) if home else page["title"], "url": "/" if home else page["route"]})
    # //// Neoffice — a generated site no longer turns the cookie and privacy notice on (2026-10-26; it did from 2026-10-22, legal.py,
    # //// templates/includes/data_notice.html). Its map is OpenStreetMap's, drawn at once, it carries technical cookies only, and the
    # //// privacy policy is linked from the footer: nothing asks for the visitor's agreement, so nothing asks for a banner. The
    # //// setting stays the owner's (a site that carries its own cookie tools may still turn the notice on).
    # //// Neoffice — no icon that goes nowhere, and no network of the host's on a client's site (2026-10-24): see drop_inherited_social_links
    cleared_links = drop_inherited_social_links(config, _host_social_links() if profile else {})
    if cleared_links:
        from builder.site_ai.logging import ai_log

        ai_log("info", "Social links not given by the brief removed", fields=cleared_links)
    # //// Neoffice — a logo that cannot be seen on its ground gives way to the site's name (2026-10-20):
    # //// the chrome put the logo image in the footer whatever colour the footer was, and a dark navy
    # //// mark on a deep brown footer was a barely visible rectangle. Last, with every colour and the
    # //// footer's copy of the header's logo settled (neoffice-maintenance #1766).
    from builder.site_ai.logging import ai_log

    try:
        from builder.site_ai.nora.logo_contrast import settle_chrome_logos

        for change in settle_chrome_logos(config):
            ai_log("info", "Chrome logo replaced by the site name", change=change)
    except Exception as e:
        ai_log("warning", "Chrome logos not measured", error=str(e)[:160])
    config.save(ignore_permissions=True)
    # //// Neoffice — the home is known by what it was planned as, not only by the route it got
    # //// (2026-09-15): a home written beside one that was kept takes a hashed route ("home-b059"),
    # //// which matched none of these, so the profile was never told its home page and the site
    # //// served the instance's default page at its root.
    home_name = next(
        (p["name"] for p in created if p["route"] in ("/", "/home", "/index") or str(p.get("planned") or "") in ("", "home", "index")),
        None,
    )
    if profile and frappe.db.exists("DocType", "Website Profile"):
        if home_name:
            frappe.db.set_value("Website Profile", profile, "home_page", home_name)
        remember_site_language(profile, lang)
        frappe.cache.delete_value("nt_website_profiles_by_host")
        # //// Neoffice — every name that begins with it: Frappe 15 keeps the pages in one hash, Frappe 16 one name a page
        frappe.cache.delete_keys("website_page")
    elif home_name:
        frappe.db.set_value("Website Settings", "Website Settings", "home_page", "home")
        frappe.db.set_value("Builder Settings", "Builder Settings", "home_page", "home")
    frappe.db.commit()
    frappe.clear_cache()


# //// Neoffice — added: the chrome's font Selects, and the nearest offered family for a font they do not offer
SERIF_FONTS = frozenset(
    {"lora", "playfair display", "cormorant", "cormorant garamond", "libre baskerville", "eb garamond", "crimson text",
     "crimson pro", "source serif", "source serif 4", "spectral", "dm serif display", "dm serif text", "bitter", "noto serif",
     "pt serif", "cardo", "gelasio", "fraunces", "newsreader", "literata", "vollkorn", "domine", "alegreya", "baskervville"}
)
ROUNDED_FONTS = frozenset({"quicksand", "comfortaa", "fredoka", "baloo 2", "varela round", "nunito sans", "mulish"})
GEOMETRIC_FONTS = frozenset({"outfit", "urbanist", "sora", "lexend", "plus jakarta sans", "red hat display", "syne", "unbounded", "bricolage grotesque"})


def chrome_font(config, field: str, wanted: str) -> str:
    """`wanted` when the config's Select offers it, else the closest family it does offer: a serif
    maps to the offered serif, a rounded face to Nunito, a geometric or display face to Space Grotesk,
    anything else to Inter (or the first option when even Inter is not offered)."""
    df = config.meta.get_field(field)
    options = [o for o in (df.options or "").split("\n") if o] if df else []
    if not options or wanted in options:
        return wanted
    key = (wanted or "").strip().lower()
    for family, group in (("Merriweather", SERIF_FONTS), ("Nunito", ROUNDED_FONTS), ("Space Grotesk", GEOMETRIC_FONTS)):
        if key in group and family in options:
            return family
    return "Inter" if "Inter" in options else options[0]


# //// Neoffice — the language as the model names it, a code or a name in any of the four languages (tools.language_code, 18.11):
# //// read by its first two letters, « anglais » gave « an » and « allemand » « al », and both sites fell back to French
def site_language(spec: dict) -> str:
    """The two-letter code the site is written in: the one the call names, else the instance's default, else French."""
    from builder.site_ai.nora.tools import language_code

    return (
        language_code((spec or {}).get("language"))
        or language_code(frappe.db.get_single_value("Builder Settings", "default_language"))
        or "fr"
    )


# //// Neoffice — the ground measured on a page (visual_check.contract_findings), 18.11: a page laid from an example « as is » keeps the
# //// example's layout, its dark sections with it, and its words alone are written again; the « light » ground read off that same example
# //// measured them as breaks, and the home was rewritten again and again on them (points=0 measured=2), each look calling it professional
def ground_to_measure(route: str, example_pages: dict, background_mode: str) -> str:
    """The ground the look holds a page to: the site's, except on a page laid from its example, which keeps the example's own."""
    return "auto" if route in (example_pages or {}) else background_mode


def build_site(ctx, spec: dict) -> str:
    from builder.ai import llm
    from builder.ai.block_codec import BlockCodec
    from builder.ai.page_writer import expand_page_yaml
    from builder.api import (
        SITE_TYPE_HEADER_FOOTER_DEFAULTS,
        _contact_context_prompt,
        _enqueue_image_generation,
        _get_site_chrome_config,
        _image_backend_available,
        _scan_placeholder_images,
        _update_generation_status,
        apply_brief_site_chrome,
        classify_existing_pages,
        get_site_contact_context,
    )
    from builder.hf_utils.header_footer import NEWSLETTER_DEFAULTS
    from builder.site_ai.config import get_ai_settings
    from builder.site_ai.generators.brief_generator import BriefGenerator, get_default_brief
    from builder.site_ai.logging import ai_log
    from builder.site_ai.nora import visual_check
    from builder.site_ai.nora.accent import dominant_accent, rewrite_hex
    from builder.site_ai.nora.contrast import repair_contrast
    from builder.site_ai.nora.facts import facts_issues, invented_facts, known_text

    # //// Neoffice — cards stack on a grid (grid_stacked_cards/repeater_counts) and, with image
    # //// generation off, placehold.co slots become inline SVGs (neutral_placeholders) instead of
    # //// broken external images (65d8f360 "fix(nora): cards never stack in a column, and photo slots without photos are plain blocks")
    from builder.site_ai.nora.layout import (
        grid_stacked_cards,
        place_orphans,
        repeater_counts,
        strip_title_band,
        unwrap_grid_wrappers,
    )
    from builder.site_ai.nora.placeholders import neutral_named_slots, neutral_placeholders
    from builder.site_ai.nora.prompts import page_profile
    from builder.site_ai.nora.punctuation import (
        french_elisions,
        french_spacing,
        script_elisions,
        stray_quotes,
    )
    from builder.site_ai.nora.typography import cap_font_sizes

    # the YAML page prompt is ours since upstream 1.38.0 dropped Prompts.GENERATION_YAML (yaml_prompt.py)
    from builder.site_ai.nora.yaml_prompt import GENERATION_YAML

    started = time.time()
    site_name = (spec.get("site_name") or "").strip()
    activity = (spec.get("activity") or "").strip()
    if not site_name or not activity:
        return "FAILED: site_name and activity are required."
    site_type = spec.get("site_type") if spec.get("site_type") in SECTION_PLANS or spec.get("site_type") in ("vitrine", "vitrine_user", "ecommerce", "ecommerce_search", "saas", "blog", "portfolio", "one_page") else "vitrine"
    pages = normalise_pages(spec.get("pages") or [], site_type)
    profile = (spec.get("website_profile") or "").strip() or page_profile(ctx.workspace.page_id)
    if profile and not frappe.db.exists("Website Profile", profile):
        return f"FAILED: unknown website_profile '{profile}'."
    # //// Neoffice — whose business the site is, asked once and kept (business_to_ask): read before anything that shows the instance's data
    ours = instance_business_answer(spec.get("instance_business"))
    if ours is not None:
        keep_business_answer(profile, ours)
    else:
        company = business_to_ask(profile, site_name)
        if company is not None:
            ai_log("info", "Site build asks whose business the site is", site_name=site_name, profile=profile)
            return business_question(site_name, company)
    replace_existing = spec.get("replace_existing") or "auto"
    lang_code = site_language(spec)
    language = {"fr": "French", "en": "English", "de": "German", "it": "Italian"}[lang_code]
    primary = (spec.get("primary_color") or "").strip() or None
    secondary = (spec.get("secondary_color") or "").strip() or None
    # //// Neoffice — the example site the person chose to start from, and how (examples.py, Jérémy 14.11): its colours, type and ground
    # //// are the site's, its home is read as a reference, the plan is told its sections; `as_is` lays its own pages and rewrites their words
    from builder.site_ai.nora import examples

    example, example_rows, example_prefix, example_look = None, [], "", {}
    if spec.get("example_site"):
        example = examples.find(spec.get("example_site"), lang_code)
        if example:
            example_prefix, example_rows = examples.tokens(example)
            example_look = examples.look(example, example_rows)
            primary = primary or example_look.get("primary") or None
            secondary = secondary or example_look.get("secondary") or None
        else:
            ai_log("warning", "Example site not found, the site is written without it", example=spec.get("example_site"))
    example_use = str(spec.get("example_use") or "look") if example else ""
    if example_use not in examples.USES:
        example_use = "look" if example else ""
    logo_image = clean_logo(spec.get("logo_image"))
    footer_logo_image = clean_logo(spec.get("footer_logo_image"))
    # //// Neoffice — a run that writes only the pages it names, leaving the rest of the site — and
    # //// the rest of its chrome — alone (2026-09-15). Read here: the chrome step needs it too.
    building_part = str(spec.get("scope") or "site") == "pages"
    # //// Neoffice — see with_about_page; a run that writes a few pages writes those it was asked for
    if not building_part:
        pages = with_about_page(pages, site_type, lang_code)
    # //// Neoffice — a site that sells says so to every page (2026-09-15): its home shows real
    # //// products taken from the shop, and its footer is the centred one. Read here, before the
    # //// chrome step, which runs long before the pages.
    _sells_here = bool(
        site_type in ("ecommerce", "ecommerce_search")
        or (profile and _profile_sells(profile) and _webshop_installed() and not _other_business(profile, site_name))
    )
    # //// Neoffice — a showcase on a profile of a selling kind is built as a storefront (2026-10-26): a client's site was written for a
    # //// service business, its profile still held the default kind (B2C), and it came out with a shop entry and a cart it does not have.
    # //// The profile's Site Kind decides (Showcase = no shop, the sign-in stays); the build says so rather than guess against it.
    if profile and site_type == "vitrine" and _sells_here:
        ai_log(
            "warning",
            "A showcase is built on a profile of a selling kind: the site gets a shop entry and a cart. Set its Site Kind to Showcase if it does not sell",
            profile=profile,
        )
    job_id = f"site_gen_{frappe.generate_hash(length=10)}"
    # //// Neoffice — what this build spends, counted from here (builder/ai/meter.py, 2026-09-15)
    from builder.ai import meter

    meter.start()

    # //// Neoffice — the blocks of the Builder Hub join the section recipes of this build (hub_blocks.py, 2026-10-30): the registry of a worker
    # //// outlives a build, so it is made to hold exactly what THIS site can carry, before the plan reads it (every site, no site key since 15.12.2026)
    try:
        from builder.site_ai.nora import hub_blocks

        _hub = hub_blocks.sync_registry(profile=profile, allow=include_rule(site_type, profile, site_name))
        ai_log("info", "Hub blocks offered to the plan", source=_hub["source"], blocks=_hub["ids"], left_out=_hub["left_out"])
    except Exception as e:
        # a hub that cannot be reached or read never stops a build: the recipes written in code are the library
        ai_log("warning", "Hub blocks skipped", error=str(e)[:200])

    # 1. the site's existing pages
    classes = classify_existing_pages(profile)
    host_page = ctx.workspace.page_id if ctx.workspace.page_id and frappe.db.exists("Builder Page", ctx.workspace.page_id) else None
    host_is_blank = False
    if host_page:
        blocks_raw = frappe.db.get_value("Builder Page", host_page, "draft_blocks") or frappe.db.get_value("Builder Page", host_page, "blocks")
        try:
            host_is_blank = not blocks_raw or not any((json.loads(blocks_raw) or [{}])[0].get("children") or [])
        except Exception:
            host_is_blank = False
    protected = [p for p in classes["protected"] if p["name"] != host_page or not host_is_blank]
    # //// Neoffice — a partial build is only asked about the pages it would actually replace
    if building_part:
        wanted = {str(p["route"]).strip("/") for p in pages}
        protected = [p for p in protected if str(p.get("route") or "").strip("/") in wanted]
    if replace_existing == "auto" and protected:
        names = ", ".join(f"'{p['title']}'" for p in protected[:6])
        ai_log("info", "Site build needs confirmation", site_name=site_name, profile=profile, protected=len(protected))
        return (
            f"CONFIRM_NEEDED: {len(protected)} existing page(s) were designed or edited by hand ({names}). "
            "Ask the user whether to replace them too (replace_existing='force') or keep them, the untouched pages "
            "being replaced as usual (replace_existing='keep_edited'), then call generate_site again with the same "
            "arguments plus their choice. 'none' keeps every existing page beside the new site: pass it only when "
            "the user asks for exactly that."
        )
    # the build is real from here on: the confirmation round trip above must leave neither
    # a "running" job behind (get_site_generation_status) nor a START line without an end
    to_delete = pages_to_replace(
        classes,
        replace_existing,
        routes={str(p["route"]).strip("/") for p in pages} if building_part else None,
    )
    host_reusable = host_page and (host_is_blank or host_page in to_delete)
    # //// Neoffice — the words of the pages about to be replaced, read before they are deleted, when the person asked to keep
    # //// them (page_texts, neoffice-maintenance#2624): every new page is written from the page it replaces
    client_texts = []
    if spec.get("keep_texts"):
        from builder.site_ai.nora import page_texts

        client_texts = page_texts.read_pages(list(to_delete) + ([host_page] if host_page and not host_is_blank else []))
        ai_log("info", "Texts of the replaced pages kept", pages=[t["title"] or t["route"] for t in client_texts])
    to_delete = [n for n in to_delete if n != host_page]
    _progress(ctx, job_id, _("Preparing the site"), 3)
    # //// Neoffice — the conversations with Nora on the pages a rebuild replaces are kept, archived, as when a site is deleted
    # //// (site_delete.keep_the_conversations, 2026-11-18): Builder Page.on_trash deletes every chat on a page, and a rebuild took
    # //// the conversations of the pages it replaced with them
    if to_delete:
        from builder.site_ai.nora.site_delete import keep_the_conversations

        # no site: the tab's own conversation (home site:<profile>) is the one running this rebuild, it stays
        kept_chats = keep_the_conversations("", list(to_delete))
        if kept_chats:
            ai_log("info", "Conversations of the replaced pages kept", conversations=kept_chats)
    for name in to_delete:
        try:
            frappe.delete_doc("Builder Page", name, ignore_permissions=True, force=True)
        except Exception:
            frappe.db.delete("Dynamic Link", {"link_doctype": "Builder Page", "link_name": name})
            frappe.delete_doc("Builder Page", name, ignore_permissions=True, force=True)
    frappe.db.commit()
    # //// Neoffice — a shop is built with its legal pages (2026-09-15): the first storefront the
    # //// pipeline produced had neither terms nor a privacy policy, and a shop without them cannot
    # //// trade. Planned AFTER the pages being replaced are gone — a terms page the build is about
    # //// to delete is not a terms page the site has — then written by the page loop like any
    # //// other, and linked in the footer by the chrome (hf_utils/header_footer.py::_legal_links).
    pages += plan_legal_pages(pages, profile, site_type, lang_code)
    total = len(pages)
    _update_generation_status(job_id, {"status": "running", "progress": 0, "total_pages": total, "current_step": "Starting", "pages_created": [], "error": None, "site_name": site_name, "started_at": now()})
    ai_log("info", "=== NORA SITE BUILD STARTED ===", job_id=job_id, site_name=site_name, profile=profile, lang=lang_code, replace=replace_existing, pages=[p["title"] for p in pages])
    # //// Neoffice — the site's language is the profile's from the start of a whole build (2026-11-18), not only at its end: the
    # //// theme renders the forms, the includes and the chrome of a profile's pages in the profile's language, and each page is
    # //// looked at while it is written. A site rebuilt in French was looked at with the English forms of its former build, and
    # //// now that the judge reads the language, it would have sent pages back for words no writer can change.
    if not building_part and profile and remember_site_language(profile, lang_code):
        frappe.cache.delete_value("nt_website_profiles_by_host")
        ai_log("info", "Site language set before the pages are written", profile=profile, lang=lang_code)

    # 2. the chrome basics
    config = _get_site_chrome_config(profile)
    # //// Neoffice — the site-type defaults are for a site being BUILT (2026-09-15): re-applied by
    # //// a run that only writes a page, they undo every chrome choice made since — the footer
    # //// template, the search, the account entry — none of which that run was asked about.
    if not building_part:
        for key, value in SITE_TYPE_HEADER_FOOTER_DEFAULTS.get(site_type, SITE_TYPE_HEADER_FOOTER_DEFAULTS["vitrine"]).items():
            if hasattr(config, key):
                setattr(config, key, value)
    # a B2B or login-gated profile needs the account entry in its header whatever the
    # site type: its visitors sign in for their tariff and the cart (the catalogue itself
    # stays open, at the public price)
    # //// Neoffice — inlined into _profile_is_b2b() (5efa79d1): same site_kind/b2b_only lookup
    # //// as the menu's Catalogue entry, kept in one place.
    if profile and hasattr(config, "show_user") and _profile_is_b2b(profile):
        config.show_user = True
    # //// Neoffice — and a storefront of the instance's own business carries the cart and the
    # //// account, whatever the site type the model chose (see _profile_sells). On a B2B site the
    # //// cart still waits for the sign-in: that is the cart's audience, not its absence.
    if profile and _profile_sells(profile) and _webshop_installed() and not _other_business(profile, site_name):
        for field in ("show_user", "show_cart"):
            if hasattr(config, field):
                setattr(config, field, True)
    if logo_image:
        config.logo_type = "Image"
        config.logo_image = logo_image
    elif building_part:
        # //// Neoffice — a run that writes part of a site never clears the chrome it was not
        # //// given (2026-09-15). Asked from the chat to redo one page, the assistant calls the
        # //// tool with the page and nothing else: no logo in the arguments meant "this site has
        # //// no logo", and the branch below wiped the client's wordmark out of the header.
        pass
    elif profile and not keeps_own_logo(config.get("logo_type"), config.get("logo_image"), _host_logo()):
        # a profile's Variant is bootstrapped from the main site's Single, logo
        # included: without an upload the new site shows its own name, not the
        # host's logo (on the Single, logo-default.png IS the client's logo)
        # //// Neoffice — but a logo the site ALREADY HAS of its own is kept (2026-09-16): a full
        # //// rebuild asked without a logo in its arguments wiped the client's uploaded wordmark
        # //// out of the header while the footer kept its own. keeps_own_logo tells the host's
        # //// inherited logo (wiped, as before) from the client's (kept).
        config.logo_type = "Text"
        config.logo_image = None
    else:
        config.logo_type = "Image" if config.get("logo_image") else "Text"
    config.logo_text = site_name
    if hasattr(config, "footer_logo_text"):
        config.footer_logo_text = site_name
    # //// Neoffice — the footer's own mark (2026-09-15): a brand hands out two files, the wordmark
    # //// for the header and an emblem or a monochrome version for the foot. Set here, apply_navigation
    # //// leaves it alone (own_mark) instead of copying the header's over it at every rebuild.
    if footer_logo_image and hasattr(config, "footer_logo_image"):
        config.footer_logo_type = "Image"
        config.footer_logo_image = footer_logo_image
        config.show_footer_logo = True
    # the newsletter strings the Variant still carries as English defaults go blank:
    # footer.html translates an empty field in the visitor's language ("Subscribe to
    # our newsletter" sat on the French B2C footer, 2026-09-08)
    for field, default in NEWSLETTER_DEFAULTS.items():
        if hasattr(config, field) and (config.get(field) or "").strip() == default:
            config.set(field, "")
    if primary and hasattr(config, "primary_color"):
        config.primary_color = primary
    if secondary and hasattr(config, "secondary_color"):
        config.secondary_color = secondary
    # //// Neoffice — the page the site calls Contact comes first: a booking page typed "contact" by its title (page_form.py) is only the fallback
    contact_page = next((p for p in pages if p["type"] == "contact" and KNOWN_PAGES.get(_bare(p["title"]), (None,))[0] == "contact"), None) or next(
        (p for p in pages if p["type"] == "contact"), None
    )
    cta = (_("Contact us", lang=lang_code), f"/{contact_page['route']}" if contact_page else "/")
    # a B2B site opens accounts before it sells: its CTA asks for one on the theme's
    # request page, and never doubles the "Sign in" entry or a resellers page of the menu
    # //// Neoffice — added (8756214d "feat(chrome): a menu that folds by itself, a CTA that
    # //// reads on its header, no Home entry"): a B2B profile's CTA points to
    # //// _account_request_route() instead of the default "Contact us" link.
    if _profile_is_b2b(profile) and _account_request_route():
        cta = (_("Request an account", lang=lang_code), _account_request_route())
    config.cta_text, config.cta_url = cta
    if primary and hasattr(config, "cta_button_color"):
        config.cta_button_color = primary
    # //// Neoffice — the menu is NOT emptied here (2026-09-15): a rebuild takes twenty-five
    # //// minutes, and for all of them the live site showed a header with no menu at all.
    # //// apply_navigation replaces it in one go at the end, when the new pages exist.
    config.save(ignore_permissions=True)
    frappe.db.commit()

    # 3. the design brief (K3 with design intelligence), grounded in real business data
    # the instance's own company (ERPNext Company, its address, its logo) grounds the
    # site of THAT business; a site built for another business on a secondary profile
    # must not inherit its logo, address, phone or e-mail (the B2B test site carried the
    # host company's logo in its header and its address on every page, 2026-09-08)
    if _other_business(profile, site_name):
        contact_data = {}
        contact_prompt = UNVERIFIED_CONTACT
    else:
        contact_data = get_site_contact_context(profile)
        # the instance's own business without an address on file is no better known
        contact_prompt = _contact_context_prompt(contact_data) or UNVERIFIED_CONTACT
    if not logo_image and contact_data.get("logo"):
        logo_image = contact_data["logo"]
    # the sites and pictures the client likes: read once, shown to the brief's vision
    # pass, and summarised for every page (inspiration.py)
    # //// Neoffice — imports monochrome() too, needed below to read "no colour" off the
    # //// inspirations when the client didn't say it (918629eb "feat(site build): the client's own photographs, every reference site, and a monochrome direction")
    from builder.site_ai.nora.inspiration import clean_list, gather, monochrome

    inspiration = {"images": [], "notes": [], "failed": []}
    inspiration_urls, inspiration_images = clean_list(spec.get("inspiration_urls")), clean_list(spec.get("inspiration_images"))
    # //// Neoffice — the example's home is the first reference of the site (examples.py): the brief and the plan see it
    if example and example.get("url") and example["url"] not in inspiration_urls:
        inspiration_urls = [example["url"], *inspiration_urls]
    if inspiration_urls or inspiration_images:
        _progress(ctx, job_id, _("Reading the inspirations"), 5)
        try:
            inspiration = gather(inspiration_urls, inspiration_images)
            ai_log("info", "Inspirations read", sites=len(inspiration_urls), pictures=len(inspiration_images), notes=inspiration["notes"], failed=inspiration["failed"])
        except Exception as e:
            ai_log("warning", "Inspirations skipped", error=str(e)[:200])
    inspiration_prompt = (" Inspirations the client likes (echo their palette and mood): " + " | ".join(inspiration["notes"])) if inspiration["notes"] else ""

    # //// Neoffice ▼▼▼ — "no colour" is a design direction of its own, and it arrives two
    # //// ways: the client says it, or every site they point at is neutral (inspiration.
    # //// monochrome). Left to the brief, a black-and-white reference read back as the
    # //// browns and greys of its own photographs, and the site came out muddy.
    palette_mode = (spec.get("palette_mode") or "auto").strip().lower()
    if palette_mode == "auto" and not primary and monochrome(inspiration):
        palette_mode = "monochrome"
        ai_log("info", "Monochrome read from the inspirations", sources=len(inspiration.get("sources") or []))
    monochrome_prompt = ""
    if palette_mode == "monochrome":
        primary, secondary = primary or "#000000", None
        monochrome_prompt = (
            " PALETTE: no colour at all. Black, white and greys ONLY, on every page and in every section — "
            "no accent, no tinted background, no coloured button, and never a colour taken from the inspirations "
            "or from the logo. Contrast comes from the photographs, the type and the empty space."
        )
    # //// Neoffice ▼▼▼ — light or dark GROUND is a question for the client, not a taste of the
    # //// model (2026-09-16). Left to the brief, a B2B distributor came out with a near-black
    # //// hero and a near-black call-to-action, and the only way to change it was for an operator
    # //// to say so afterwards — which is exactly what must not be needed. Nora now asks it in the
    # //// recap card and passes the answer here. "auto" keeps the old behaviour: the brief decides.
    background_mode = (spec.get("background_mode") or "auto").strip().lower()
    if background_mode not in ("light", "dark"):
        background_mode = "auto"
    # //// Neoffice — an example's ground is the site's (examples.look)
    if background_mode == "auto" and example_look.get("background_mode"):
        background_mode = example_look["background_mode"]
    background_prompt = ""
    if background_mode == "light":
        background_prompt = (
            " GROUND: light, everywhere. Every section's background is white or an off-white, and the ink is dark. "
            "No section — hero, call-to-action or band — may carry a dark or saturated fill. A PHOTOGRAPH may be dark, "
            "and a scrim over a photograph is allowed for legibility; the section behind it stays light. "
            "The accent colour belongs to buttons, rules and small marks, never to a whole section."
        )
    elif background_mode == "dark":
        background_prompt = (
            " GROUND: dark, everywhere. Every section's background is a deep near-black or the palette's darkest tone, "
            "and the ink is light. Keep one lighter surface for cards or forms so the page has depth."
        )
    # //// Neoffice ▼▼▼ — "less text" is a direction too (IMAGE_LED_PLANS), given as
    # //// copy_density or read off the brief's own words and the direction it chose
    copy_density = (spec.get("copy_density") or "auto").strip().lower()
    if copy_density not in ("standard", "minimal"):
        copy_density = "minimal" if wants_minimal_copy(spec.get("style_direction"), spec.get("differentiators"), activity) else "standard"
    density_prompt = (
        " COPY: minimal. The photographs carry the site: short headlines, one line at most under each, no paragraphs."
        if copy_density == "minimal" else ""
    )
    # //// Neoffice ▲▲▲
    prompt = f"{site_name}: {activity}. {spec.get('differentiators') or ''} Style: {spec.get('style_direction') or ''}{contact_prompt}{inspiration_prompt}{monochrome_prompt}{background_prompt}{density_prompt}"

    # the client's own photographs, read into the session's library so the pages can be
    # laid out with them (placed at step 7, after the pages exist)
    library = {"taken": 0, "understood": 0}
    photos = clean_list(spec.get("photos"))
    if photos and getattr(ctx, "session_id", None):
        _progress(ctx, job_id, _("Reading your photos"), 6)
        try:
            from builder.site_ai.ingestion.content_understanding import ingest_and_understand

            library = ingest_and_understand(ctx.session_id, photos)
            ai_log("info", "Client library ready", **library)
        except Exception as e:
            ai_log("warning", "Client library skipped", error=str(e)[:200])
    # the pages are written with the client's own photographs (photos_for_page), and the
    # categories the brief names get their tiles and a link to the page that lists them
    # without a list, a rebuild takes every photograph the conversation already took in: asked
    # for "the same 12 photos", the model hunted them in the File list and found 10 on the pages,
    # or product shots beside them (2026-09-12)
    client_photos = library_photos(getattr(ctx, "session_id", None), only=photos or None)
    # //// Neoffice — the person's logo, when they sent it among their pictures and named none (2026-11-18): the vision recognised it
    # //// (library_logo); it heads the site instead of the company's logo from the instance, which logo_image held until now
    if photos and not clean_logo(spec.get("logo_image")) and not building_part:
        seen_logo = library_logo(getattr(ctx, "session_id", None), only=photos)
        if seen_logo:
            logo_image = seen_logo
            config.logo_type, config.logo_image = "Image", seen_logo
            config.save(ignore_permissions=True)
            ai_log("info", "Logo taken from the person's pictures", file=seen_logo.rsplit("/", 1)[-1])
    # //// Neoffice — the photographs that do not belong on THIS site stay out (photo_fit.unusable_photos, 2026-10-21): a modern home
    # //// office brought among the photographs of a mountain restaurant was laid on its booking page, because the picker takes whatever is left
    library_all = list(client_photos)
    left_out: dict[str, str] = {}
    if len(client_photos) >= 2:
        from builder.site_ai.nora import photo_fit

        left_out = photo_fit.unusable_photos(_page_model(ctx), site_name, activity, client_photos)
        if left_out:
            client_photos = [p for p in client_photos if p["url"] not in left_out]
            ai_log("info", "Photographs left out as foreign to the site", photos=[u.rsplit("/", 1)[-1] for u in left_out], reasons=list(left_out.values()))
    # the categories travel as their own list; the brief's own words are only the fallback
    categories = [str(c).strip() for c in (spec.get("categories") or []) if str(c).strip()][:8] or category_names(
        activity, spec.get("differentiators") or "", spec.get("style_direction") or ""
    )
    # //// Neoffice — what the reviewer must not translate: the pages and the offers, as they were named (visual_check.NAMES_CONTEXT)
    given_names = list(dict.fromkeys(str(name).strip() for name in [*(p.get("title") for p in pages), *(spec.get("categories") or [])] if str(name or "").strip()))
    ai_log("info", "Client photos ready", photos=len(client_photos), categories=categories)
    photos_used: dict[str, int] = {}
    # //// Neoffice — each category's photograph, for every page that shows the categories as tiles
    category_photos = category_photo_map(client_photos, categories)
    # //// Neoffice ▲▲▲
    # announced when the brief is really written: said before the inspirations and the photos
    # were read, it left the panel on "Reading the inspirations" through the brief's minutes
    # of thinking, and the bar went 8, 6, 7 (2026-09-11)
    _progress(ctx, job_id, _("Writing the design brief"), 8)
    settings = get_ai_settings()
    brief = None
    # //// Neoffice ▼▼▼ — a rebuild reuses the brief it already wrote (2026-09-15). The brief is the
    # //// single most expensive call of a build: it carries the logo and three inspiration
    # //// screenshots, measured at 618 kB of pictures per call, and it is written from the same
    # //// inputs every time. Rebuilding a site to change its pages re-read the same six reference
    # //// sites and re-decided the same art direction, for nothing. Pass reuse_brief=False to make
    # //// it think again — that is what changing the direction means.
    if spec.get("reuse_brief", True):
        try:
            stored = _get_site_chrome_config(profile).get("ai_brief")
            if stored:
                from builder.site_ai.schemas.design_brief import DesignBrief

                brief = DesignBrief.model_validate_json(stored)
                ai_log("info", "Design brief reused", profile=profile, tone=getattr(brief, "site_tone", ""))
                _progress(ctx, job_id, _("Reusing this site's design brief"), 9)
        except Exception as e:
            brief = None
            ai_log("info", "Stored design brief unusable, writing a new one", error=str(e)[:160])
    # //// Neoffice ▲▲▲
    try:
        if brief is not None:
            raise BriefAlreadyWritten
        logo_url = (frappe.utils.get_url() + logo_image) if logo_image and logo_image.startswith("/") else logo_image
        # the page model: the same Kimi as the chat on its highspeed serving, so the brief's
        # minute of reasoning becomes seconds
        # //// Neoffice — the host's model thinks over the brief at the level thinking.SETTING names (2026-12-11, thinking.route)
        brief_model, brief_extra = thinking.route("brief", _page_model(ctx))
        brief, validation = BriefGenerator(provider="litellm", model=brief_model, config=settings, extra_params=brief_extra).generate_brief_with_validation(
            prompt=prompt,
            site_name=site_name,
            site_type=site_type,
            theme="modern",
            primary_color=primary,
            secondary_color=secondary,
            pages_config=pages,
            max_retries=2,
            logo_image=logo_url,
            inspiration_images=inspiration["images"] or None,
        )
        ai_log("info", "Design brief ready", tone=brief.site_tone, valid=validation.is_valid)
    except BriefAlreadyWritten:
        pass
    except Exception as e:
        ai_log("warning", "Design brief failed, using defaults", error=str(e)[:200])
        frappe.log_error("Nora site build: design brief failed", frappe.get_traceback())
        # said where the user looks (a silent fallback hid a wrong model for weeks,
        # neoffice-maintenance #274)
        _update_generation_status(job_id, {"warning": _("The design brief failed; the site uses default styling.")})
        ctx.events.emit("progress", message=_("The design brief failed; the site uses default styling."))
        brief = get_default_brief(theme="modern", primary_color=primary, secondary_color=secondary)
    primary = primary or getattr(brief, "primary_color", None)
    secondary = secondary or getattr(brief, "secondary_color", None)
    # //// Neoffice — an example's type is the site's (examples.look): the chrome and the tokens take it from the brief
    if example_look.get("heading_font"):
        for field, key in (("heading_font", "heading_font"), ("body_font", "body_font")):
            if example_look.get(key):
                try:
                    setattr(brief, field, example_look[key])
                except Exception:
                    pass

    # 4. the design system as tokens, and the chrome from the brief
    # //// Neoffice — a prefix no other site of the instance holds (unique_token_prefix)
    prefix = unique_token_prefix(profile or site_name, profile)
    handles = mint_tokens(prefix, profile or site_name, brief, primary, secondary)
    # //// Neoffice — and the site grid the chrome shares with the pages (SITE_GRIDS)
    try:
        handles.update(mint_grid_tokens(prefix, profile or site_name, choose_layout_system(spec.get("style_direction"), brief)))
    except Exception as e:
        ai_log("warning", "Grid tokens failed", error=str(e)[:200])
    # //// Neoffice — and its tokens, as they are, over the ones just minted: colours, type, container and gutters (examples.adopt_tokens)
    if example_rows:
        try:
            # colours the person chose themselves win over the example's: its type, container and gutters are still taken
            own_colours = bool((spec.get("primary_color") or "").strip())
            rows = [r for r in example_rows if not (own_colours and r.get("type") == "Color")]
            adopted = examples.adopt_tokens(rows, prefix, profile or site_name, _write_token)
            frappe.db.commit()
            ai_log("info", "Example tokens adopted", example=example["name"], use=example_use, tokens=adopted)
        except Exception as e:
            ai_log("warning", "Example tokens not adopted", error=str(e)[:200])
    palette = palette_values(prefix)
    # //// Neoffice — see the block marker above: text made readable on background
    readable = ensure_readable_text(prefix, palette)
    if readable:
        ai_log("info", "Text token made readable on the background", value=readable)
    try:
        apply_brief_site_chrome(brief, website_profile=profile)
        config = _get_site_chrome_config(profile)
        # //// Neoffice — a shop closes on a centred footer (2026-09-15): the brief picked the rich
        # //// multi-column one and a storefront's footer became a directory, with the terms buried
        # //// in a column. A shop's foot is its mark, one row of links, and the legal row under it.
        if _sells_here and hasattr(config, "footer_template") and config.get("footer_template") in ("Standard", "Extended"):
            config.footer_template = "Centered"
        # //// Neoffice — the chrome's two font Selects offer thirteen families and a brief names any Google
        # //// font: "Lora" failed the save with a validation error and the whole build stopped before its
        # //// first page (2026-10-19, local model). The nearest offered family is taken, and logged.
        if getattr(brief, "heading_font", None):
            for field, wanted in (("heading_font", brief.heading_font), ("body_font", brief.body_font or "Inter")):
                offered = chrome_font(config, field, wanted)
                if offered != wanted:
                    ai_log("info", "Chrome font not offered, nearest taken", field=field, wanted=wanted, taken=offered)
                config.set(field, offered)
        # the chrome's variables alias the tokens from now on (theme_variables.html)
        if hasattr(config, "token_prefix"):
            config.token_prefix = prefix
        # the brief behind the site, shown under Settings > Theme ("what the AI decided")
        if hasattr(config, "ai_brief"):
            try:
                config.ai_brief = brief.model_dump_json() if hasattr(brief, "model_dump_json") else json.dumps(brief.__dict__, default=str)
            except Exception:
                pass
        # the four colour fields carry the token VALUES (a literal each): the brief's
        # own body_color is a CSS variable on a default brief, which left the Variant
        # with `text_color = var(--muted-color)` on the third complete run
        for field, key in (("primary_color", "primary"), ("secondary_color", "secondary"), ("background_color", "background"), ("text_color", "text")):
            value = palette.get(f"{prefix}-{key}")
            if value and hasattr(config, field):
                config.set(field, value)
        # //// Neoffice — move the header off a background close to a dominant logo colour, see inspiration.py (925e2366 "fix(nora): the header never wears one of the logo's own colours")
        # the header never wears one of the logo's own colours (inspiration.py)
        if logo_image and hasattr(config, "header_bg_color"):
            from builder.site_ai.nora.inspiration import header_off_logo_palette

            moved = header_off_logo_palette(config, logo_image, palette, prefix)
            if moved:
                ai_log("info", "Header colour moved off the logo palette", background=moved)
        config.save(ignore_permissions=True)
        frappe.db.commit()
    except Exception as e:
        ai_log("warning", "Chrome from brief failed", error=str(e)[:200])
    try:
        ctx.events.emit("refetch", resources=["variables"], after_commit=True)
    except Exception:
        pass

    # 5. the pages, on upstream's page engine
    layout_system = choose_layout_system(spec.get("style_direction"), brief)
    page_model = _page_model(ctx)
    # //// Neoffice — the brands the brief names (see BRAND_PLAN)
    brands = [str(b).strip() for b in (spec.get("brands") or []) if str(b).strip()][:24]
    site = {"site_name": site_name, "activity": activity, "differentiators": spec.get("differentiators"), "site_type": site_type, "profile": profile, "inspiration": inspiration["notes"], "copy_density": copy_density, "categories": categories, "brands": brands, "page_types": [p["type"] for p in pages],
            # //// Neoffice — the brand's own mark, offered to the pages as an ornament (2026-09-15):
            # //// the footer's emblem when the client gave one, else the header's logo.
            "mark": footer_logo_image or logo_image or "",
            # //// Neoffice — the words of the replaced pages the person kept (page_texts, #2624): each page's own (page_brief_text),
            # //// and all of them as what a page may state (facts.known_text)
            "client_texts": client_texts,
            "client_words": "\n".join(t["text"] for t in client_texts),
            # //// Neoffice — the site's language reaches the includes too (2026-09-15)
            "lang": lang_code,
            # //// Neoffice — and how it speaks to its visitor (site_plan.address_line, 2026-12-25)
            "visitor_address": (spec.get("visitor_address") or "").strip().lower(),
            # //// Neoffice — and the ground the client chose reaches every page brief (2026-09-17)
            "background_mode": background_mode}
    site["sells"] = _sells_here
    # //// Neoffice — the example whose look the site takes: the plan is told its pages and their sections (examples.plan_lines); with `as_is`
    # //// its own pages are fetched, to be laid on the site and written again for the business in write_page (examples.page_from_example)
    example_pages, example_links, example_facts = {}, {}, ""
    if example:
        try:
            site["example_plan"] = examples.plan_lines(example)
        except Exception as e:
            ai_log("warning", "Example sections not read for the plan", error=str(e)[:200])
        if example_use == "as_is":
            example_links = examples.route_map(example, pages)
            for wanted in pages:
                candidate = examples.matching_page(example, wanted)
                found = examples.bundle(candidate["name"]) if candidate else None
                if found:
                    example_pages[wanted["route"]] = found
            example_facts = "\n".join(
                line
                for line in (
                    f"- name: {site_name}",
                    f"- what it does: {activity}",
                    f"- what makes it different: {spec.get('differentiators')}" if spec.get("differentiators") else "",
                    f"- its categories: {', '.join(categories)}" if categories else "",
                    f"- its brands: {', '.join(brands)}" if brands else "",
                    f"- contact: {contact_prompt.strip()}" if contact_prompt else "",
                    ("- its own words, from its previous pages: " + " ".join(t["text"] for t in client_texts)[:3000]) if client_texts else "",
                )
                if line
            )
        ai_log("info", "Example site taken", example=example["name"], use=example_use, laid=sorted(example_pages))
    # //// Neoffice ▼▼▼ — the site plan (site_plan.py, 2026-09-16): every page's sections decided
    # //// once, by the model that thinks best, from the brief and the client's material — logo,
    # //// references, their photographs and what the vision read in them, categories, brands —
    # //// with the geometry of the signature move and what every interior page opens with. The
    # //// pages are then executed from it. Without a plan the static plans apply, as before.
    from builder.site_ai.nora import site_plan as planner

    site["plan"] = None
    # //// Neoffice — whether the site generates the photographs a page asks for (read by the plan's photograph line and the recipes'
    # //// photograph budget, 2026-10-21): a plan told that a photo slot is "a plain block" wrote plain blocks over the recipes' photographs
    site["images_on"] = _image_backend_available()
    if not building_part and spec.get("plan_site", True) and not ctx.is_cancelled():
        # //// Neoffice — a rebuild of the same pages reuses the plan it already has (2026-09-17),
        # //// as it reuses the brief: six minutes of the strong model's thinking, kept 48 h. A
        # //// changed page list, or reuse_brief=False, thinks again.
        # //// Neoffice — the language is part of the key (2026-11-18): the plan's directions and section words were written in the
        # //// language of its build, and a site rebuilt in another language reused the plan of the former one
        plan_key = f"nora_site_plan::{profile or site_name}::{lang_code}"
        wanted_routes = sorted(p["route"] for p in pages)
        if spec.get("reuse_brief", True):
            try:
                kept = frappe.cache.get_value(plan_key)
                stored = planner.from_json(kept) if kept else None
                if stored and sorted((p.route or "").strip("/") for p in stored.pages) == wanted_routes:
                    site["plan"] = stored
                    ai_log("info", "Site plan reused", profile=profile, pages=len(stored.pages))
            except Exception:
                site["plan"] = None
        if site["plan"] is None:
            _progress(ctx, job_id, _("Planning the site"), 9)
            try:
                offered_by_route = {p["route"]: available_includes(p["type"], site_type, profile, site_name, lang=lang_code, generator=True) for p in pages}
                includes_by_route = {route: [c.offer() for c in found] for route, found in offered_by_route.items()}
                # //// Neoffice — the plan is told how a booking stands in a page only where a page can take one (site_plan.plan_prompt)
                site["books"] = any(c.books for found in offered_by_route.values() for c in found)
                plan_logo = (frappe.utils.get_url() + logo_image) if logo_image and logo_image.startswith("/") else logo_image
                with meter.kind(meter.WRITING):
                    site["plan"] = planner.plan_site(
                        page_model, site, brief, pages, includes_by_route, client_photos, language,
                        logo_image=plan_logo, inspiration_images=inspiration["images"], background_mode=background_mode,
                    )
                if site["plan"] is not None:
                    frappe.cache.set_value(plan_key, planner.as_json(site["plan"]), expires_in_sec=48 * 3600)
            except Exception as e:
                ai_log("warning", "Site plan step failed, the static plans apply", error=str(e)[:200])
    # //// Neoffice ▲▲▲
    # //// Neoffice — the pages' titles and the footer's sentence in the site's language, as the plan wrote them (2026-11-18): the titles came
    # //// as the person's card showed them, and the footer said the activity as typed. A partial build keeps the footer's sentence it has.
    retitled = planner.titles_in_language(site["plan"], pages)
    if retitled:
        ai_log("info", "Page titles written in the site's language", titles=retitled)
    footer_text = planner.footer_line(site["plan"]) or (None if building_part else activity)
    created, failed, cancelled = [], [], False
    # //// Neoffice — what the look decided (2026-09-16): the pages it refused, how many looks each
    # //// page took, what it measured on the chrome, and how many passed at first look
    held, looked, chrome_findings, first_look_accepted, accepted_later = [], {}, [], 0, 0
    # //// Neoffice — the pages the look could not see, said in the summary (unlooked_line, 2026-11-18)
    unlooked: list[str] = []
    judge = visual_check.judge_model(page_model)
    # //// Neoffice — what the reviewer already read, and the page's state when it did (2026-09-15)
    reviewed_already: dict[str, dict] = {}
    # //// Neoffice — the page at which the token budget was passed, if it was (meter.over_budget)
    over_budget_at = ""

    # //// Neoffice — image generation was switched off (the pictures were not good enough):
    # //// gates the neutral-SVG fallback below (65d8f360 "fix(nora): cards never stack in a column, and photo slots without photos are plain blocks")
    images_on = _image_backend_available()

    # //// Neoffice — the sections of a page, and the page against the band under the header and the footer, meet in a shape (dividers.py,
    # //// 2026-10-26): one style for the site, chosen by its brief, drawn on the page just written. What the writer drew itself between
    # //// sections is removed. The fixed legal pages meet the band and the footer too, so no page of a site ends on a ruler.
    def draw_dividers(blocks: list, page: dict, with_lines: bool = True) -> list[str]:
        from builder.site_ai.nora import dividers

        style = dividers.style_for(getattr(brief, "section_divider", ""), getattr(brief, "design_concept", ""), getattr(brief, "signature_element", ""), activity)
        tokens = {**dividers.site_palette(prefix), **palette}
        accent_token = f"{prefix}-accent" if f"{prefix}-accent" in palette else f"{prefix}-primary"
        try:
            top, bottom = dividers.chrome_grounds(_get_site_chrome_config(profile), prefix, page["route"] in ("home", "index"))
        except Exception as e:
            ai_log("warning", "Chrome grounds not read for the dividers", error=str(e)[:160])
            top, bottom = "", ""
        drawn = dividers.apply_dividers(
            blocks, tokens, style, seed=f"{prefix}:{page['route']}", accent=f"var(--{accent_token})" if with_lines else "", top=top, bottom=bottom
        )
        if drawn:
            ai_log("info", "Section dividers drawn", page=page["title"], style=style, edits=drawn[:8])
        return drawn

    def write_page(page: dict, photos: list[str], revision: str | None = None, notes: list[str] | None = None) -> tuple[list, str, str | None]:
        """One page through the writer and the mechanical passes: (blocks, data_script, error)."""
        # //// Neoffice — the privacy policy and the legal notice are not written by a model (2026-10-22, legal.py): a fixed
        # //// document filled with what the business gave and what the site holds, the same on every revision
        # //// Neoffice — the terms of a shop, which its ERP holds, are not written by a model: the page shows the record the
        # //// checkout makes a buyer accept (a written one could say something else)
        route = str(page.get("route") or "").strip("/").lower()
        if page.get("type") == "legal" and route in LEGAL_ROUTES["terms"] and shop_terms():
            made, made_script = expand_page_yaml(legal.terms_page_yaml(handles, palette))
            page["description"] = page["title"]
            return (made, made_script, None) if made else ([], "", "the legal page could not be expanded")
        if legal.is_mechanical(page):
            import datetime

            uses = legal.uses_of(profile, site_type)
            # the same answer as the plan's: a site whose terms were planned is a shop for its policy too (sells_to_visitors)
            uses["shop"] = sells_to_visitors(profile, site_type)
            facts = legal.facts_from(contact_data, site_name, uses)
            yaml_text = legal.page_yaml(legal.kind_of(page), facts, lang_code, handles, palette, datetime.date.today())
            made, made_script = expand_page_yaml(yaml_text)
            if made:
                # the line under the title is what the page is for, never the first line of its body (see legal.description)
                page["description"] = legal.description(legal.kind_of(page), lang_code)
                draw_dividers(made, page, with_lines=False)
            return (made, made_script, None) if made else ([], "", "the legal page could not be expanded")
        # //// Neoffice — a revision REWRITES the page it revises (2026-09-16). It used to be a fresh
        # //// page from the same brief plus "fix these points and keep everything else" — with
        # //// nothing to keep, since the writer never saw what it had written: the second version
        # //// had other defects (Contact: 3 points, then 4). The previous YAML now travels with the
        # //// points, and the writer reproduces it, changing only what the points require.
        previous = (site.get("last_yaml") or {}).get(page["route"])
        if revision and previous:
            revision = (
                revision
                + "\nPREVIOUS VERSION of this page, in YAML. Reproduce it and change ONLY what the points above "
                "require: the structure, the copy and the photographs stay as they are.\n"
                + previous[:PREVIOUS_YAML_MAX_CHARS]
            )
        brief_text = page_brief_text(site, brief, page, handles, contact_prompt, layout_system, language, photos, cta, palette=palette, revision=revision, photo_notes=notes)
        messages = [
            # //// Neoffice — the editorial vocabulary follows the craft prompt in the SAME system message (a second system message
            # //// is refused by some chat templates), with the site's own handles (design_vocabulary)
            {"role": "system", "content": GENERATION_YAML + ("\n\n" + design_vocabulary(handles) if design_vocabulary(handles) else "")},
            {"role": "user", "content": f"Build this page now:\n{brief_text}"},
        ]
        blocks, data_script, error = [], "", None
        # //// Neoffice — a page the example has, with `as_is`: its own blocks laid and its words and photographs written again
        # //// (examples.page_from_example), then the same passes as a written page; the writer writes it when that fails
        example_found = example_pages.get(page["route"]) if page["type"] != "legal" else None
        for attempt in range(2):
            try:
                blocks = []
                if example_found is not None:
                    with meter.kind(meter.WRITING):
                        laid, done = examples.page_from_example(
                            example_found, example_prefix, prefix, example_links, page, example_facts, language, page_model, client_photos,
                            notes="\n".join(x for x in (revision or "", *(notes or [])) if x),
                        )
                    if laid:
                        blocks, data_script, raw = laid, "", ""
                        photos = [*(photos or []), *(p["url"] for p in client_photos)]
                        ai_log("info", "Example page laid and written again", page=page["title"], example=example["name"], texts=done["texts"],
                               photos=done["photos"], made=done["made"], emptied=done["emptied"][:6])
                    else:
                        example_found = None
                        ai_log("warning", "Example page not written again, the writer writes it", page=page["title"])
                if not blocks:
                    # //// Neoffice — a first attempt cut at the provider's output ceiling is asked again for a
                    # //// more compact page; the second keeps what it gets (OutputCut, _stream_text)
                    with meter.kind(meter.WRITING):
                        # //// Neoffice — and over the page at the level thinking.SETTING names (2026-12-11, thinking.route)
                        write_model, write_extra = thinking.route("page", page_model)
                        raw = _stream_text(ctx, write_model, messages, thinking.page_params(llm.TASK_PARAMS["complex"], write_extra), keep_cut=attempt == 1)
                    blocks, data_script = expand_page_yaml(BlockCodec.strip_fences(raw))
                # //// Neoffice — a page written without the words of its headings is asked for again, once, with the
                # //// elements named: the visual check only saw "a hero with no headline" after a screenshot round
                # //// and its revision did not know which elements had no text (layout.textless_blocks)
                if attempt == 0 and blocks and example_found is None:
                    from builder.site_ai.nora.layout import textless_blocks

                    missing = textless_blocks(blocks)
                    # //// Neoffice — and a recipe's slot left as it was given (recipes.unfilled_slots) is asked for in the same way
                    from builder.site_ai.nora import recipes as section_recipes

                    left_slots = section_recipes.unfilled_slots(blocks)
                    if left_slots:
                        missing = [*missing, *(f"{label} still a WRITE slot" for label in left_slots)]
                    if missing:
                        error = "the page was written without the text of: " + ", ".join(missing)
                        ai_log("warning", "Page written with textless elements, asked again", page=page["title"], elements=missing)
                        messages = [
                            *messages[:-1],
                            {
                                "role": "user",
                                "content": messages[-1]["content"]
                                + "\n\nIMPORTANT: your previous attempt left these elements WITHOUT TEXT: "
                                + ", ".join(missing)
                                + ". Every heading, paragraph, link and button needs its `text:` (or a `bind` to the repeated data). "
                                "Write the whole page again with the copy of every element.",
                            },
                        ]
                        blocks, data_script = [], ""
                        continue
                if blocks:
                    # //// Neoffice — a slot of a recipe that is still there after the second try is removed, never published (recipes.scrub_unfilled)
                    from builder.site_ai.nora import recipes as section_recipes

                    scrubbed_slots = section_recipes.scrub_unfilled(blocks)
                    if scrubbed_slots:
                        ai_log("warning", "Recipe slots left in the page removed", page=page["title"], slots=scrubbed_slots)
                    # //// Neoffice — a section left with its heading alone goes, its blank texts first (layout.drop_hollow_sections, 18.11)
                    from builder.site_ai.nora.layout import drop_hollow_sections

                    hollow = drop_hollow_sections(blocks)
                    if hollow:
                        ai_log("info", "Sections left with their heading alone dropped", page=page["title"], headings=hollow[:4])
                    # //// Neoffice — the movement the writer dropped from a section of a recipe that moves is put back (recipes.restore_motion, 2026-10-30)
                    restored_motion = section_recipes.restore_motion(blocks, (site.get("recipe_uses") or {}).get(page["route"], {}))
                    if restored_motion:
                        ai_log("info", "Motion classes put back", page=page["title"], restored=restored_motion[:8])
                    # //// Neoffice — every section but the first rises as it comes into view when the site moves at all (recipes.apply_reveals, 2026-10-30)
                    if (getattr(brief, "motion_style", "") or "Calm") != "None" and page["type"] != "legal":
                        revealed = section_recipes.apply_reveals(blocks)
                        if revealed:
                            ai_log("info", "Reveals added to the page", page=page["title"], added=len(revealed), first=revealed[:4])
                        # //// Neoffice — and every figure of a written page counts up the same way (recipes.apply_counts, 2026-10-31):
                        # //// after the reveals, which skip a section that already moves
                        counting = section_recipes.apply_counts(blocks)
                        if counting:
                            ai_log("info", "Counters added to the page", page=page["title"], added=len(counting), first=counting[:4])
                    # //// Neoffice — and a stock-photo address the writer remembered in place of a photograph slot goes back to a placeholder
                    # //// the site fills (recipes.replace_invented_pictures)
                    here = (site.get("recipe_uses") or {}).get(page["route"], {})
                    given = {*(photos or []), *(u for use in here.values() for u in use.photos)}
                    # the recipes' photograph slots were counted in the site's budget of generated photographs when the page was briefed; a
                    # picture beyond them costs one more, and the site has only so many (recipes.IMAGE_BUDGET): the rest is taken out
                    prepaid = {"left": sum(len(use.photos) for use in here.values())}
                    spendable = site.setdefault("recipe_budget", {"left": 10**6 if site.get("images_on") is False else section_recipes.image_budget()})

                    def made_up_picture(alt: str):
                        if prepaid["left"] > 0:
                            prepaid["left"] -= 1
                        elif spendable["left"] > 0:
                            spendable["left"] -= 1
                        else:
                            return None
                        return PLACEHOLDER.format(w=1200, h=800, text=quote((alt or page["title"])[:60]))

                    made_up = section_recipes.replace_invented_pictures(blocks, given, None if page["type"] == "legal" else made_up_picture)
                    if made_up:
                        ai_log("warning", "Made-up picture addresses replaced by placeholders", page=page["title"], edits=made_up[:6])
                    # //// Neoffice — kept for the revision (see the top of write_page)
                    site.setdefault("last_yaml", {})[page["route"]] = BlockCodec.strip_fences(raw)
                    # //// Neoffice — new call: repairs includes to the offered tag or drops them (2d78d71d "fix(nora): includes written as offered, routes honoured but home, and the build's routes stated as final")
                    # an include is one the brief offered, written as offered (a wrong
                    # path is a 417 at render time): see repair_includes
                    # //// Neoffice — a page made to be written to carries the site's form whatever the plan and the writer did (page_form.ensure_form)
                    if ensure_form(blocks, page, _bare(page["title"]), handles, palette):
                        ai_log("info", "Contact form added to a page made to be written to", page=page["title"])
                    fixed, dropped = repair_includes(blocks, [*available_includes(page["type"], site["site_type"], site["profile"], site["site_name"], lang=site.get("lang") or "fr", generator=True), *recipe_includes(page, site)])
                    if fixed or dropped:
                        ai_log("info", "Includes repaired", page=page["title"], rewritten=fixed, removed=dropped)
                    # //// Neoffice — and nothing around a live component limits its height (layout.components_keep_their_height): a booking was
                    # //// written into a box of 360 px with a scroll of its own (2026-12-25)
                    from builder.site_ai.nora.layout import components_keep_their_height

                    freed = components_keep_their_height(blocks)
                    if freed:
                        ai_log("info", "Height limits taken off around live components", page=page["title"], edits=freed)
                    # //// Neoffice — where the site keeps forms, the contact form the page was written with becomes a Site
                    # //// Form of the website (neoffice-maintenance#1593, 2026-10-20): its questions are then edited in the
                    # //// editor, the desk or by the assistant, which markup in a page cannot be. The pages of one build that
                    # //// ask the same things share one form, and a rebuild adds none.
                    from builder.site_forms import adopt_contact_forms

                    adopted = adopt_contact_forms(blocks, site.get("profile"), site.get("lang"), site.setdefault("site_forms", {}))
                    if adopted:
                        ai_log("info", "Contact form made editable", page=page["title"], tags=adopted)
                    # the page's own accent joins the design system (accent.py): minted
                    # from the first page that has one, every later one is folded into it
                    foreign = dominant_accent(blocks, palette)
                    if foreign:
                        if not handles.get("accent"):
                            handles["accent"] = mint_accent_token(prefix, profile or site_name, foreign)
                            palette[f"{prefix}-accent"] = foreign
                            ai_log("info", "Accent token minted", page=page["title"], value=foreign)
                        edits = rewrite_hex(blocks, {foreign: handles["accent"]})
                        ai_log("info", "Accent folded into the token", page=page["title"], value=foreign, edits=edits)
                    # nor the placement on the 12-column grid: see layout.py (a cards wrapper
                    # squeezed into one column)
                    # //// Neoffice — a section laid on `repeat(2, …)` and placed `1 / span 6` + `7 / span 6` opened
                    # //// an implicit column past the edge (a refused page at 375 px): the template is widened to
                    # //// the placements and the phone gets spans that fit (layout.fit_grid_placements).
                    from builder.site_ai.nora.layout import fit_grid_placements, fit_phone_widths

                    fitted = fit_grid_placements(blocks)
                    if fitted:
                        ai_log("info", "Grid placements fitted to the columns", page=page["title"], edits=fitted)
                    # //// Neoffice — and a `minWidth: 30rem` kept a legal page 528 px wide on a 375 px phone
                    # //// (layout.fit_phone_widths): a wide minimum is released on the phone, a wide fixed width capped.
                    widths = fit_phone_widths(blocks)
                    if widths:
                        ai_log("info", "Wide minimums and widths released on the phone", page=page["title"], edits=widths)
                    # //// Neoffice — and the container's side gutter has its phone value (layout.fit_phone_gutters):
                    # //// a hero kept 64 px a side on a 375 px phone and its heading was starved
                    from builder.site_ai.nora.layout import fit_phone_gutters

                    gutters = fit_phone_gutters(blocks, handles.get("gutter"), handles.get("gutter-phone"))
                    if gutters:
                        ai_log("info", "Phone gutters set on containers", page=page["title"], edits=gutters)
                    # //// Neoffice — and the words of a card never touch its edges (layout.cards_keep_their_side_padding, 2026-12-25)
                    from builder.site_ai.nora.layout import cards_keep_their_side_padding

                    padded = cards_keep_their_side_padding(blocks)
                    if padded:
                        ai_log("info", "Cards given their side padding", page=page["title"], edits=padded)
                    # //// Neoffice — and what stands side by side keeps apart once stacked on the phone (layout.stacked_children_keep_a_gap, 2026-12-25)
                    from builder.site_ai.nora.layout import stacked_children_keep_a_gap

                    spaced = stacked_children_keep_a_gap(blocks)
                    if spaced:
                        ai_log("info", "Stacked children kept apart on the phone", page=page["title"], edits=spaced)
                    # //// Neoffice — and a heading that holds an accent word or a square is a line of text, not a flex container: each run of
                    # //// its text would be an item of its own and the accent word would fly off to the right (layout.settle_marked_headings, 2026-10-26)
                    from builder.site_ai.nora.layout import settle_marked_headings

                    unflexed = settle_marked_headings(blocks)
                    if unflexed:
                        ai_log("info", "Headings with markup made lines of text", page=page["title"], edits=unflexed)
                    # //// Neoffice — and a flex row that cannot wrap squeezes its items on a phone (layout.wrap_phone_rows)
                    from builder.site_ai.nora.layout import (
                        buttons_keep_their_size_in_a_centred_column,
                        flex_rows_off_the_grid,
                        spread_rows_fill_their_column,
                        titles_follow_a_centred_form,
                        wrap_phone_rows,
                    )

                    wrapped = wrap_phone_rows(blocks)
                    if wrapped:
                        ai_log("info", "Flex rows allowed to wrap on the phone", page=page["title"], edits=wrapped)
                    # //// Neoffice — and on the phone a section number laid over its heading goes into the flow, a caption held on one
                    # //// line in a box may wrap (layout.numbers_in_flow_on_the_phone, layout.captions_wrap_on_the_phone, #1750)
                    from builder.site_ai.nora.layout import (
                        captions_wrap_on_the_phone,
                        numbers_in_flow_on_the_phone,
                    )

                    unlaid = numbers_in_flow_on_the_phone(blocks) + captions_wrap_on_the_phone(blocks)
                    if unlaid:
                        ai_log("info", "Numbers and captions kept whole on the phone", page=page["title"], edits=unlaid)
                    # //// Neoffice — see layout.flex_rows_off_the_grid (2026-11-01)
                    # //// Neoffice — see the three passes of layout.py (2026-11-01): what the eye calls misaligned
                    aligned = spread_rows_fill_their_column(blocks) + buttons_keep_their_size_in_a_centred_column(blocks) + titles_follow_a_centred_form(blocks)
                    if aligned:
                        ai_log("info", "Rows, buttons and titles aligned", page=page["title"], edits=aligned)
                    ungridded = flex_rows_off_the_grid(blocks)
                    if ungridded:
                        ai_log("info", "Grid classes taken off rows laid out by hand", page=page["title"], edits=ungridded)
                    # //// Neoffice — and a bare `1fr` track grows to its widest word: minmax(0, 1fr) (layout.fluid_tracks)
                    from builder.site_ai.nora.layout import fluid_tracks

                    fluid = fluid_tracks(blocks)
                    if fluid:
                        ai_log("info", "Bare fr tracks made fluid", page=page["title"], edits=fluid)
                    placed = place_orphans(blocks)
                    if placed:
                        ai_log("info", "Grid orphans placed", page=page["title"], edits=placed)
                    hoisted = unwrap_grid_wrappers(blocks)
                    if hoisted:
                        ai_log("info", "Grid wrappers unwrapped", page=page["title"], edits=hoisted)
                    # //// Neoffice — a card repeater or card wrapper without a grid now stacks in a column
                    # //// (the trust section of a reseller site's home listed its four reasons as rows), and with
                    # //// image generation off every placehold.co slot becomes an inline SVG instead of a
                    # //// broken external image (65d8f360 "fix(nora): cards never stack in a column, and photo slots without photos are plain blocks")
                    stacked = grid_stacked_cards(blocks, repeater_counts(data_script))
                    if stacked:
                        ai_log("info", "Stacked cards laid on a grid", page=page["title"], edits=stacked)
                    # //// Neoffice — nor a grid that ends on a hole it can avoid (layout.balance_grids)
                    from builder.site_ai.nora.layout import balance_grids

                    balanced = balance_grids(blocks, repeater_counts(data_script))
                    if balanced:
                        ai_log("info", "Grids balanced", page=page["title"], edits=balanced)
                    # //// Neoffice — and a grid of equal items gets columns of its own on the phone (layout.phone_columns)
                    from builder.site_ai.nora.layout import phone_columns

                    phoned = phone_columns(blocks, repeater_counts(data_script))
                    if phoned:
                        ai_log("info", "Grids given phone columns", page=page["title"], edits=phoned)
                    # //// Neoffice — and the last item alone on its phone row takes the row (layout.fill_last_phone_row)
                    from builder.site_ai.nora.layout import fill_last_phone_row

                    filled = fill_last_phone_row(blocks)
                    if filled:
                        ai_log("info", "Last phone rows filled", page=page["title"], edits=filled)
                    # //// Neoffice — the passes above rewrite templates and move children (a wrapper unwrapped, a
                    # //// grid balanced): the two fits that guarantee a grid's placements and tracks run once more
                    # //// on the result, so they hold at the end (layout.fit_grid_placements, layout.fluid_tracks)
                    refitted = fit_grid_placements(blocks) + fluid_tracks(blocks)
                    if refitted:
                        ai_log("info", "Grid fits repeated after the layout passes", page=page["title"], edits=refitted)
                    # //// Neoffice — added: wire orphaned CTAs to real routes and repair button
                    # //// variants so a button never keeps the section's own colour (0d1ae82c
                    # //// "feat(design system): buttons that read anywhere, calls to action that
                    # //// lead somewhere, no client names in comments")
                    # a "Learn more" that goes nowhere, a card without the action its siblings
                    # carry, a primary button on a primary-coloured section: see buttons.py
                    from builder.site_ai.nora.buttons import (
                        repair_button_variants,
                        repair_foreign_links,
                        wire_dead_ctas,
                    )

                    routes = ["/" if p["route"] in ("home", "index") else "/" + p["route"].lstrip("/") for p in pages]
                    routes.append("/login")
                    if _webshop_installed() and not _other_business(profile, site_name):
                        routes.append(get_listing_route())
                    if _profile_is_b2b(profile) and _account_request_route():
                        routes.append(_account_request_route())
                    wired = wire_dead_ctas(blocks, routes, cta[1])
                    if wired:
                        ai_log("info", "Calls to action wired", page=page["title"], edits=wired)
                    # //// Neoffice — on a multi-site instance a link pointing at another site's
                    # //// route is sent home: to the page its words match, or to the site's call
                    # //// to action; files, assets and external addresses are left alone
                    # //// (16a271e0 "feat(buttons): a link to another site's page comes home")
                    # a link to another site of the instance, or to a page that does not exist
                    # a category tile the model linked to a page the site does not have goes to
                    # the page that lists what the site offers, not to the contact form
                    listing = next((r for p, r in zip(pages, routes) if p["route"] == lister_route), None)
                    foreign = repair_foreign_links(blocks, routes, cta[1], categories=categories, listing=listing)
                    if foreign:
                        ai_log("info", "Foreign links brought home", page=page["title"], edits=foreign)
                    # a call to action never leads to the page it is on (buttons.py)
                    from builder.site_ai.nora.buttons import retarget_self_links

                    own = retarget_self_links(blocks, page["route"], cta[1])
                    if own:
                        ai_log("info", "Links to the page itself retargeted", page=page["title"], edits=own)
                    # nor does that page close on a band sending the visitor back to it (buttons.py)
                    if cta[1].rstrip("/") == f"/{page['route']}".rstrip("/"):
                        from builder.site_ai.nora.buttons import drop_closing_band

                        closing = drop_closing_band(blocks, page["route"])
                        if closing:
                            ai_log("info", "Closing band to the page itself dropped", page=page["title"], band=closing)
                    # the routes the data script hands to repeated blocks pass the same check
                    from builder.site_ai.nora.buttons import repair_data_routes

                    data_script, data_moved = repair_data_routes(data_script, routes, cta[1], categories=categories, listing=listing, blocks=blocks)
                    if data_moved:
                        ai_log("info", "Data script links brought home", page=page["title"], edits=data_moved)
                    # a category tile leads to its own panel on the page that lists them, not to
                    # the top of that page (anchors.py)
                    if listing and categories:
                        from builder.site_ai.nora.anchors import (
                            anchor_category_data_links,
                            anchor_category_links,
                            anchor_category_panels,
                            anchor_repeated_panels,
                        )
                        from builder.site_ai.nora.buttons import _href_keys

                        anchored = anchor_category_panels(blocks, categories) if page["route"] == lister_route else []
                        if page["route"] == lister_route:
                            # panels repeated over the data script carry their name bound
                            data_script, repeated = anchor_repeated_panels(blocks, data_script, categories)
                            anchored += repeated
                        pointed = anchor_category_links(blocks, listing, categories)
                        data_script, bound = anchor_category_data_links(data_script, listing, categories, _href_keys(blocks))
                        if anchored or pointed or bound:
                            ai_log("info", "Category anchors", page=page["title"], panels=anchored, links=pointed + bound)
                    # //// Neoffice — a bracketed placeholder never reaches a visitor (facts.drop_placeholders),
                    # //// and a layer over a photograph is a veil, never a wall (contrast.repair_opaque_overlays)
                    from builder.site_ai.nora.contrast import repair_opaque_overlays
                    from builder.site_ai.nora.facts import drop_placeholders

                    scrubbed = drop_placeholders(blocks)
                    if scrubbed:
                        ai_log("info", "Placeholders dropped", page=page["title"], edits=scrubbed[:6])
                    # //// Neoffice — and a person nobody named is not published: "Partenaire 1" under a role (facts.drop_unnamed_people)
                    from builder.site_ai.nora.facts import (
                        drop_invented_people,
                        drop_invented_people_rows,
                        drop_unnamed_people,
                    )

                    unnamed = drop_unnamed_people(blocks)
                    if unnamed:
                        ai_log("info", "Stand-in people dropped", page=page["title"], edits=unnamed[:6])
                    # //// Neoffice — and so is a believable one the brief does not name: "Hans Lindenhof, Inhaber" (facts.drop_invented_people),
                    # //// whether the cards are written out or repeated over the page's data
                    people_known = known_text(site, contact_prompt)
                    invented_people = drop_invented_people(blocks, people_known)
                    rows_dropped, data_script = drop_invented_people_rows(blocks, data_script, people_known)
                    if invented_people or rows_dropped:
                        ai_log("info", "People the brief does not name dropped", page=page["title"], edits=[*invented_people, *rows_dropped][:6])
                    # //// Neoffice — nor a picture whose file does not exist: shown a folder of
                    # //// marque-<brand>.jpg the writer invented the one brand it was missing
                    # //// (facts.drop_missing_pictures)
                    from builder.site_ai.nora.facts import drop_missing_pictures

                    absent = drop_missing_pictures(blocks)
                    if absent:
                        ai_log("info", "Pictures with no file dropped", page=page["title"], edits=absent[:6])
                    # //// Neoffice — and a partner's name is spelled the way the business gave it:
                    # //// given the exact list of the brands a business distributes, a writer
                    # //// published one of them a letter off (facts.spell_names_as_given)
                    from builder.site_ai.nora.facts import spell_names_as_given

                    respelled = spell_names_as_given(blocks, [*(site.get("brands") or []), *(site.get("categories") or [])])
                    if respelled:
                        ai_log("info", "Names spelled as the business gave them", page=page["title"], edits=respelled[:6])
                    # //// Neoffice — nor a contact detail the business data does not give: told to leave one
                    # //// out, the model wrote a plausible e-mail and website instead (facts.drop_invented_contacts)
                    from builder.site_ai.nora.facts import drop_invented_contacts

                    invented = drop_invented_contacts(blocks, known_text(site, contact_prompt))
                    if invented:
                        ai_log("info", "Invented contact details dropped", page=page["title"], edits=invented[:6])
                    veiled = repair_opaque_overlays(blocks, palette)
                    if veiled:
                        ai_log("info", "Opaque layers over photos made scrims", page=page["title"], edits=veiled)
                    # //// Neoffice — and copy laid on a photograph without a veil gets the design system's
                    # //// scrim (contrast.veil_copy_on_photos)
                    from builder.site_ai.nora.contrast import veil_copy_on_photos

                    scrimmed = veil_copy_on_photos(blocks)
                    if scrimmed:
                        ai_log("info", "Copy on photos given a scrim", page=page["title"], edits=scrimmed)
                    # //// Neoffice — and copy inside a scrim reads on it (contrast.read_over_photos): a
                    # //// hero's heading was white and read, its "Shop now" link black and invisible on
                    # //// the same photograph (2026-09-15)
                    from builder.site_ai.nora.contrast import read_over_photos

                    on_scrim = read_over_photos(blocks, palette)
                    if on_scrim:
                        ai_log("info", "Dark copy on a scrim given the reading ink", page=page["title"], edits=on_scrim)
                    # //// Neoffice — and the tiles of one grid are alike: a category tile left flat beside
                    # //// photographed ones takes its category's photograph (layout.complete_tile_photos)
                    from builder.site_ai.nora.layout import complete_tile_photos

                    completed = complete_tile_photos(blocks, site.get("category_photos") or {})
                    if completed:
                        ai_log("info", "Category tiles given their photographs", page=page["title"], edits=completed)
                    # //// Neoffice — and no photograph twice on one page (layout.one_photo_once): a home
                    # //// opened on a skateboarder and showed the same skateboarder again three sections
                    # //// down, beside its statement (2026-09-15)
                    from builder.site_ai.nora.layout import one_photo_once

                    # //// Neoffice — a repeat takes, failing the page's own spare, the least used photograph of the whole library
                    # //// (2026-10-21): a banquet page showed the same hall twice because its list had no third photograph
                    spare = [p["url"] for p in sorted(client_photos, key=lambda p: photos_used.get(p["url"], 0)) if p["url"] not in (photos or [])]
                    swapped = one_photo_once(blocks, [*(photos or []), *spare])
                    if swapped:
                        ai_log("info", "Repeated photographs replaced", page=page["title"], edits=swapped)
                    # //// Neoffice — and the emblem is an ornament or nothing (layout.drop_small_marks): offered
                    # //// as a quiet background layer, it came back as a 30px bullet beside a heading (2026-09-15)
                    if site.get("mark"):
                        from builder.site_ai.nora.layout import drop_small_marks, settle_bleeding_marks

                        dropped_marks = drop_small_marks(blocks, site["mark"])
                        # //// Neoffice — and a mark laid as a background layer stays INSIDE its
                        # //// section: right:-112px sliced a fifth of the glyph off (2026-09-16)
                        dropped_marks += settle_bleeding_marks(blocks, site["mark"])
                        if dropped_marks:
                            ai_log("info", "Emblem used as a bullet removed", page=page["title"], edits=dropped_marks)
                    # //// Neoffice — and a site whose mark is a circle of segments shows them in that
                    # //// shape: one circle, one part per category (layout.category_wheel). The brief
                    # //// picks it; every other site keeps its tiles.
                    if page["type"] == "accueil" and str(getattr(brief, "category_showcase", "") or "") == "Wheel":
                        from builder.site_ai.nora.layout import category_wheel

                        mark = ""
                        try:
                            mark = str(config.get("logo_image") or "") if hasattr(config, "get") else ""
                        except Exception:
                            mark = ""
                        from builder.site_ai.nora.layout import repeater_rows

                        rows = repeater_rows(data_script)
                        if category_wheel(blocks, site.get("category_photos") or {}, hub_image=mark, data_rows=rows):
                            ai_log("info", "Categories drawn as a circle of parts", page=page["title"])
                    variants = repair_button_variants(blocks, palette)
                    if variants:
                        ai_log("info", "Button variants repaired", page=page["title"], edits=variants)
                    # no photo will come: the slots become plain blocks in the site's colours
                    if not images_on:
                        neutral = neutral_placeholders(blocks, palette, prefix)
                        if neutral:
                            ai_log("info", "Photo slots neutralised", page=page["title"], edits=neutral)
                    # a picture that would state something false is not drawn: a stranger's face
                    # for the practitioner the page names, a map with made-up streets (placeholders.py)
                    else:
                        # //// Neoffice — a picture is never left a plain block because its description named someone: it is described by the scene of the
                        # //// business instead (hero.rescue_photo_alts). The hero of the home since 2026-10-22; every picture since 2026-11-01: an About page
                        # //// asks for the team, the guard refused it, and a blank box the size of a section stayed on the page.
                        if page["type"] != "legal":
                            from builder.site_ai.nora.hero import rescue_photo_alts

                            scened = rescue_photo_alts(blocks, [site_name, *categories], activity, lang_code)
                            if scened:
                                ai_log("info", "Photographs described by the scene", page=page["title"], was=scened)
                        withheld = neutral_named_slots(blocks, palette, prefix, names=[site_name, *categories])
                        if withheld:
                            ai_log("info", "Photo slots kept from the image job", page=page["title"], slots=withheld)
                    # //// Neoffice — and an img the writer left with no src, whether images are on or off: the
                    # //// image job draws placehold.co URLs and would never find it, and its card has no body
                    # //// without a picture (#1723). Done here, on the page just written, never at render.
                    from builder.site_ai.nora.placeholders import neutral_empty_slots

                    emptied = neutral_empty_slots(blocks, palette, prefix)
                    if emptied:
                        ai_log("info", "Pictures with no source given a plain block", page=page["title"], edits=emptied)
                    # //// Neoffice — and a round frame left with nothing in it goes (layout.drop_empty_frames, 2026-12-25)
                    from builder.site_ai.nora.layout import drop_empty_frames

                    frames = drop_empty_frames(blocks)
                    if frames:
                        ai_log("info", "Empty round frames removed", page=page["title"], edits=frames)
                    # //// Neoffice — and a card whose photograph will not be drawn is written without it, never a grey block over its
                    # //// copy (placeholders.drop_plain_card_photos, 2026-10-26: a photo card with two of them)
                    from builder.site_ai.nora.placeholders import drop_plain_card_photos

                    bare = drop_plain_card_photos(blocks)
                    if bare:
                        ai_log("info", "Cards without a photograph written without it", page=page["title"], edits=bare)
                    # //// Neoffice — and every picture has an alt text (alt_text.py): the heading of its card or section, else the page's
                    # //// title, else the site's name, where the writer left none or a file name (2026-10-22)
                    from builder.site_ai.nora.alt_text import ensure_alts

                    alted = ensure_alts(blocks, page["title"], site_name)
                    if alted:
                        ai_log("info", "Pictures given an alt text", page=page["title"], edits=alted[:6])
                    # one photo treatment for the whole site: on a black-and-white site every
                    # photograph is black and white, on every page (photo_treatment.py)
                    if palette_mode == "monochrome":
                        from builder.site_ai.nora.photo_treatment import grayscale_photos

                        treated = grayscale_photos(blocks, keep={logo_image} if logo_image else frozenset())
                        if treated:
                            ai_log("info", "Photos in black and white", page=page["title"], edits=len(treated))
                    # an interior page opens under the site's own title band (page_header.py)
                    if page["route"] != "home":
                        stripped = strip_title_band(blocks, page["title"])
                        if stripped:
                            ai_log("info", "Repeated title dropped", page=page["title"], edits=stripped)
                        # //// Neoffice — and no h1 of its own at all (layout.interior_top, 2026-09-16):
                        # //// the band steps aside for a leading h1, and five page tops out of six
                        # //// came out without it
                        from builder.site_ai.nora.layout import interior_top

                        demoted = interior_top(blocks, page["title"])
                        if demoted:
                            ai_log("info", "Interior page h1 demoted", page=page["title"], edits=demoted)
                    # nor the type scale: see typography.py (a 210 px paragraph at 11vw)
                    capped = cap_font_sizes(blocks)
                    if capped:
                        ai_log("info", "Font sizes capped", page=page["title"], edits=capped)
                    # //// Neoffice — and a heading keeps its desktop size on the phone when the page wrote none:
                    # //// 52 px, where one long French word is wider than the screen (typography.shrink_phone_headings)
                    from builder.site_ai.nora.typography import shrink_phone_headings

                    shrunk = shrink_phone_headings(blocks)
                    if shrunk:
                        ai_log("info", "Phone headings sized to the screen", page=page["title"], edits=shrunk)
                    # //// Neoffice — and a token the writer invented is replaced by the one it meant (undefined_tokens.py, 2026-10-26): a band
                    # //// painted with var(--<prefix>-tint) painted nothing, and the rhythm of grounds the page was planned with was gone
                    from builder.site_ai.nora import dividers
                    from builder.site_ai.nora.undefined_tokens import repair_undefined_tokens

                    site_tokens = {**dividers.site_palette(prefix), **palette}
                    invented = repair_undefined_tokens(blocks, site_tokens, prefix)
                    if invented:
                        ai_log("info", "Undefined tokens replaced", page=page["title"], edits=invented[:6])
                    # legibility is not left to the model: see contrast.py (#281)
                    fixes = repair_contrast(blocks, palette)
                    if fixes:
                        ai_log("info", "Contrast repaired", page=page["title"], fixes=len(fixes), first=fixes[0][:80])
                    # //// Neoffice — the sections meet in a shape, not on a ruler (dividers.py, 2026-10-26): see draw_dividers
                    draw_dividers(blocks, page)
                    # //// Neoffice — a map is drawn at its point (osm_map.py, 2026-10-26): the point of its address is looked up once, here, and
                    # //// written beside the include, so the page carries it for good
                    from builder.osm_map import pin_maps

                    pinned = pin_maps(blocks, contact_data.get("address") or "")
                    if pinned:
                        ai_log("info", "Maps pinned", page=page["title"], edits=pinned)
                    # //// Neoffice — nor a closing apostrophe the model left on a text that never opened one (punctuation.py, 2026-10-31)
                    dropped = stray_quotes(blocks)
                    if dropped:
                        ai_log("info", "Stray closing quotes removed", page=page["title"], blocks=dropped)
                    # nor the spacing of French punctuation: see punctuation.py
                    if lang_code == "fr":
                        spaced = french_spacing(blocks)
                        if spaced:
                            ai_log("info", "French spacing applied", page=page["title"], edits=spaced)
                        # nor an elision written with a space for its apostrophe (punctuation.py)
                        elided = french_elisions(blocks)
                        data_script, script_elided = script_elisions(data_script)
                        if elided or script_elided:
                            ai_log("info", "French apostrophes restored", page=page["title"], blocks=elided, data=script_elided)
                    # //// Neoffice — measured, so "less text" is a number and not an impression
                    ai_log("info", "Page copy measured", page=page["title"], words=page_word_count(blocks), density=site.get("copy_density"))
                if blocks:
                    break
                error = "the model returned no usable blocks"
            except Exception as e:
                error = str(e)[:200]
                ai_log("warning", "Page generation attempt failed", page=page["title"], attempt=attempt + 1, error=error)
                if isinstance(e, OutputCut):
                    messages = [
                        *messages[:-1],
                        {
                            "role": "user",
                            "content": messages[-1]["content"]
                            + "\n\nIMPORTANT: your previous attempt was cut off by the output limit before the page was "
                            "complete. Write a MORE COMPACT page: at most five sections, short copy, at most four items in "
                            "any repeated list, and finish with the closing section.",
                        },
                    ]
        return blocks, data_script, error

    # the page that lists the offer: where the category tiles lead, and a page of tiles itself
    lister = listing_page(pages)
    lister_route = lister["route"] if lister else None
    site["listing_route"] = lister_route
    site["category_photos"] = category_photos
    site["contact_verified"] = contact_prompt != UNVERIFIED_CONTACT
    # the photographs each page was written with, and their roles: its revision keeps them
    planned_photos: dict[str, tuple[list[str], list[str]]] = {}
    for idx, page in enumerate(pages):
        if ctx.is_cancelled():
            cancelled = True
            break
        # //// Neoffice — the token ceiling stops the build BEFORE the next page, not in the middle
        # //// of one (meter.over_budget, 2026-09-15): what is written stays, the chrome and the menu
        # //// are still set below, and the summary names the page it stopped at.
        if over_budget_at:
            failed.append({"title": page["title"], "error": "the build's token budget was passed"})
            continue
        _progress(ctx, job_id, _("Writing page {0} of {1}: {2}").format(idx + 1, total, page["title"]), 10 + int(80 * idx / max(total, 1)), {"current_page": page["title"], "pages_created": created})
        page_photos, page_notes = photos_for_page(page, client_photos, photos_used, categories, copy_density == "minimal", listing=page["route"] == lister_route)
        blocks, data_script, error = write_page(page, page_photos or placeholder_photos(page, activity, categories, listing=page["route"] == lister_route), notes=page_notes or None)
        if not blocks:
            failed.append({"title": page["title"], "error": error})
            # //// Neoffice — title/message swapped to frappe's documented log_error(title,
            # //// message) order: the page title (unbounded length) was going in as the title,
            # //// over frappe's 140-char cap, making log_error itself raise (3171fff1 "fix(agent):
            # //// the error handler was killing the message it existed to deliver")
            frappe.log_error("Nora site build: page failed", f"{page['title']}: {error or 'no blocks'}")
            continue
        use_host = host_page if (host_reusable and page["route"] == "home") else None
        # //// Neoffice — a page that cannot be saved (Frappe refusing its data script, say) is one failed
        # //// page, not the end of the build: the pages already written stay, the others are still written,
        # //// and the summary names the one that failed (2026-10-19: page three of five stopped the site)
        try:
            name, route = _write_page(page, blocks, data_script, profile, use_host, _describe(blocks))
        except Exception as e:
            failed.append({"title": page["title"], "error": f"could not be saved: {str(e)[:200]}"})
            ai_log("warning", "Page could not be saved", page=page["title"], error=str(e)[:300])
            frappe.log_error("Nora site build: page not saved", f"{page['title']}: {frappe.get_traceback()[-1500:]}")
            continue
        planned_photos[name] = (page_photos, page_notes)
        # //// Neoffice — "type" travels with the page (2026-09-15): the reviewer needs it to know
        # //// that the bracketed blanks of a legal page are deliberate (visual_check.LEGAL_CONTEXT).
        # //// Neoffice — the ground travels with the page (2026-09-17): the look measures it
        created.append({"name": name, "title": page["title"], "route": f"/{route}", "planned": page["route"], "type": page["type"], "background_mode": ground_to_measure(page["route"], example_pages, background_mode)})
        # //// Neoffice — the ceiling, checked between pages (builder/ai/meter.py, 2026-09-15): the
        # //// build finishes what it has rather than dying, and says so in its summary.
        if (over := meter.over_budget()) and not over_budget_at:
            over_budget_at = page["title"]
            ai_log("warning", "Token budget passed", page=page["title"], over_by_k=over)
        ai_log("info", "Page written", page=page["title"], name=name, route=route, model=page_model, thinking=thinking.level("page") or "")
        # //// Neoffice — the root follows the new home at once (see point_home_at): the old one was
        # //// deleted at the start of the build, and until this was set the site served the
        # //// instance's own welcome screen to its visitors.
        if page["route"] in ("home", "index") or f"/{route}" in ("/", "/home", "/index"):
            point_home_at(profile, name)
        # the next pages are told the headlines this one took (page_headlines)
        site.setdefault("headlines_by_route", {})[page["route"]] = page_headlines(blocks, categories)
        # //// Neoffice — the page is looked at as soon as it is written (2026-09-15). The model saw
        # //// its own work only at the very end, once every page was written the same way: a site came
        # //// out as four pages with the same defect. Now each page is rendered, screenshotted and read
        # //// the moment it is published; what the reviewer says fixes it on the spot, and the pages
        # //// that follow are told what was seen. The final pass stays for what this one cannot see
        # //// yet: the pictures are generated after the pages.
        if visual_check.enabled() and not ctx.is_cancelled():
            # //// Neoffice ▼▼▼ — the look has authority (2026-09-16). It used to be: one look, one
            # //// unread rewrite, publish. Three pages of a site went live with the judge's own
            # //// "not professional" on them. Now: measure and look; if refused or not clean,
            # //// rewrite on the points (the previous version in hand) and look AGAIN, up to
            # //// MAX_REVISIONS times; a page still refused at the end is HELD — not published,
            # //// not in the menu — and the user is asked. The judge is not the writer
            # //// (visual_check.judge_model).
            look, attempts = None, 0
            page_pictures = page_photos or placeholder_photos(page, activity, categories, listing=page["route"] == lister_route)
            for attempt in range(visual_check.MAX_REVISIONS + 1):
                if ctx.is_cancelled():
                    break
                with meter.kind(meter.READING):
                    # //// Neoffice — the page's own headlines: the render must show them (2026-09-17)
                    look = visual_check.review_page(created[-1], profile, judge, site_name=site_name, activity=activity, language=language, names=given_names, expect=site["headlines_by_route"].get(page["route"]) or [page["title"]])
                attempts += 1
                # //// Neoffice — a measured contrast is repaired on the spot and looked at again,
                # //// without a model call (contrast.repair_measured_contrast, 2026-09-17)
                if any(g.get("kind") == "unreadable-text" for g in look.get("gate") or []) and not look.get("error"):
                    from builder.site_ai.nora.contrast import repair_measured_contrast

                    stored_blocks, stored_script = stored_page(name)
                    measured_fixes = repair_measured_contrast(stored_blocks, look.get("gate") or [], palette)
                    if measured_fixes:
                        _write_page(page, stored_blocks, stored_script, profile, name, _describe(stored_blocks))
                        # the previous YAML stays the revision's anchor: a colour set here is
                        # measured and set again if the writer loses it
                        ai_log("info", "Measured contrast repaired", page=page["title"], fixes=measured_fixes[:4])
                        with meter.kind(meter.READING):
                            look = visual_check.review_page(created[-1], profile, judge, site_name=site_name, activity=activity, language=language, names=given_names, expect=site["headlines_by_route"].get(page["route"]) or [page["title"]])
                # //// Neoffice — see thin_copy_issue: the floor of the brief is measured on the stored page
                if not look.get("error"):
                    thin_blocks, thin_script = stored_page(name)
                    thin = thin_copy_issue(thin_blocks, page, page["route"] == "home", site.get("copy_density"), script=thin_script)
                    if thin:
                        look.setdefault("issues", []).append(thin)
                        ai_log("info", "Thin copy measured", page=page["title"], problem=thin["problem"][:120])
                # the report is kept, with the page's state when it was read: the final pass
                # re-reads only what changed since (the pictures land after the pages)
                reviewed_already[name] = {"report": look, "modified": str(frappe.db.get_value("Builder Page", name, "modified") or "")}
                seen = visual_check.points_to_fix(look)
                if seen:
                    site.setdefault("seen_before", []).extend(f"{page['title']}: {i['problem']}" for i in seen[:3])
                for finding in look.get("chrome") or []:
                    if finding not in chrome_findings:
                        chrome_findings.append(finding)
                # //// Neoffice — medium points are revised once, then the page is accepted if the
                # //// judge calls it professional and nothing is measured against it (visual_check.accepted)
                if visual_check.accepted(look, lenient=attempt >= 1):
                    if attempt == 0:
                        first_look_accepted += 1
                    else:
                        accepted_later += 1
                    break
                if look.get("error") and not look.get("http_error"):
                    # a page that could not be read is not rewritten on nothing
                    break
                if attempt == visual_check.MAX_REVISIONS:
                    break
                _progress(ctx, job_id, _("Fixing {0} after looking at it ({1}/{2})").format(page["title"], attempt + 1, visual_check.MAX_REVISIONS), 10 + int(80 * idx / max(total, 1)), {"pages_created": created})
                fixed, fixed_script, fix_error = write_page(page, page_pictures, notes=page_notes or None, revision=visual_check.revision_instructions(seen, look.get("gate")))
                if not fixed:
                    ai_log("warning", "The look found points but the fix failed", page=page["title"], error=fix_error)
                    break
                # //// Neoffice — see restore_lost_components
                restored = restore_lost_components(stored_page(name)[0], fixed)
                if restored:
                    ai_log("warning", "A revision took live components away: they are back", page=page["title"], components=restored)
                _write_page(page, fixed, fixed_script, profile, name, _describe(fixed))
                site["headlines_by_route"][page["route"]] = page_headlines(fixed, categories)
                reviewed_already.pop(name, None)
                ai_log("info", "Page revised after the look", page=page["title"], attempt=attempt + 1, points=len(seen), measured=len(look.get("gate") or []))
            if look is not None:
                looked[name] = attempts
                # //// Neoffice — see unlooked_line
                if look.get("error") and not look.get("http_error"):
                    unlooked.append(page["title"])
                if visual_check.refused(look):
                    essential = page["route"] in ("home", "index") or f"/{route}".rstrip("/") == (cta[1] or "").rstrip("/")
                    why = visual_check.why_refused(look)
                    held.append({"name": name, "title": page["title"], "route": f"/{route}", "attempts": attempts, "why": why, "essential": essential})
                    ai_log("warning", "Page refused after its revisions", page=page["title"], attempts=attempts, essential=essential, why=why[:300])
            # //// Neoffice ▲▲▲
        if use_host:
            try:
                # _write_page has committed: an after_commit emit would wait for the
                # NEXT commit, i.e. the next page four minutes later (seen on the third
                # complete run, canvas blank until then)
                ctx.events.emit("refetch", resources=["page", "page_data", "canvas"], after_commit=False)
            except Exception:
                pass

    if not created:
        _update_generation_status(job_id, {"status": "failed", "progress": 0, "error": "no page could be generated", "pages_created": []})
        return "FAILED: no page could be generated (" + "; ".join(f"{f['title']}: {f['error']}" for f in failed) + "). Tell the user and offer to try again."

    # the pages written beside kept pages that held their planned routes were suffixed at
    # write time: their links, and the call to action, move to the routes they really got
    config = _get_site_chrome_config(profile)
    moved = moved_routes(created)
    if moved:
        repointed = _repoint_moved_links(created, moved)
        if (config.get("cta_url") or "") in moved:
            config.cta_url = moved[config.cta_url]
        ai_log("warning", "Pages written beside kept pages holding their routes", moved=moved, links=sum(len(v) for v in repointed.values()))

    # //// Neoffice — a refused page is not published and not in the menu (2026-09-16), unless the
    # //// site cannot stand without it (the home, the page the call to action leads to): those stay
    # //// up, flagged, and the user is asked. Nothing the judge refused goes live in silence.
    hidden = {h["name"] for h in held if not h["essential"]}
    for h in held:
        if h["name"] not in hidden:
            continue
        try:
            frappe.db.set_value("Builder Page", h["name"], "published", 0, update_modified=False)
            frappe.db.commit()
        except Exception as e:
            ai_log("warning", "Refused page not unpublished", page=h["title"], error=str(e)[:120])
    shown = [p for p in created if p["name"] not in hidden]
    # //// Neoffice — a link to a held page would be a dead link (2026-09-17): a home's category tile
    # //// pointed at /nos-marques#snow while that page was held. Those links go to the home until
    # //// the page is rebuilt, and the summary says so.
    # //// Neoffice — and both come back when the page is published (held_pages.py, 2026-12-25)
    def close_held():
        moved_links = held_pages.close(
            [h for h in held if h["name"] in hidden],
            created,
            shown,
            lambda p, blocks, script: _write_page(by_route_page(pages, p), blocks, script, profile, p["name"], _describe(blocks)),
        )
        if moved_links:
            ai_log("info", "Links to a held page repointed", edits=moved_links)

    if hidden:
        close_held()
    # 6. menu, footer, home
    _progress(ctx, job_id, _("Menu, footer and home page"), 92, {"pages_created": created})
    apply_navigation(config, shown, site_type, footer_text, profile, lang_code, site_name=site_name)

    # 7. the images: the client's own photographs first, drawings only for what is left
    # //// Neoffice ▼▼▼ — a client who supplies photographs wants THEM on the page, and a
    # //// drawn stand-in beside them is the tell that nobody read the brief. The library
    # //// (Builder Content Asset) and its matcher already existed for the old onboarding
    # //// wizard and no caller reached them; the build now places from the library, then
    # //// draws only the slots no photograph fits.
    placed = 0
    if client_photos:
        try:
            # after the menu (92), not before it: the bar went 92, 90 (2026-09-13)
            _progress(ctx, job_id, _("Placing your photos"), 93, {"pages_created": created})
            from builder.site_ai.ingestion.image_matcher import match_and_apply

            report = match_and_apply(ctx.session_id, [p["name"] for p in created], exclude=set(left_out))
            placed = report.get("matched") or 0
            # //// Neoffice — laid_while_writing: the photographs the writer put on the pages itself, which slots never counts (2026-11-18:
            # //// « placed=0 slots=0 » read as « no photograph » on a site that carried six)
            ai_log("info", "Client photos placed", placed=placed, slots=report.get("slots"), assets=report.get("assets"), laid_while_writing=len(photos_used))
        except Exception as e:
            ai_log("warning", "Client photos not placed", error=str(e)[:200])
    # //// Neoffice ▲▲▲
    pending, image_job = 0, None
    try:
        slots = _scan_placeholder_images([p["name"] for p in created], subject=activity[:180], avoid=(site_name,))
        pending = len(slots)
        if slots and _image_backend_available():
            image_job = _enqueue_image_generation(slots)
    except Exception as e:
        ai_log("warning", "Image generation not started", error=str(e)[:200])

    # 8. the final look: each page rendered, screenshotted and read against the brief by the
    # vision model; the body defects come back as one revision pass (visual_check.py). A fact
    # the brief never gave (a price, a year, a testimonial) sends the page back too (facts.py)
    reviews, revised, facts_left = [], {}, {}

    def item_for(name: str) -> dict:
        return next(p for p in created if p["name"] == name)

    if created and not cancelled:
        try:
            by_name = {p["name"]: p for p in pages_by_name(pages, created)}
            if visual_check.enabled():
                _progress(ctx, job_id, _("Visual check: waiting for the images"), 95, {"pages_created": created})
                # //// Neoffice — the text-to-image backend answers in 60 to 70 s per picture (Codex behind the ComfyUI proxy): the wait budget follows the number of slots (77601a8e "fix(images): prompts with photographic direction only, and budgets sized on the slot count")
                # a picture takes 60 to 70 s on the Codex backend: the wait follows the slot count
                visual_check.wait_for_images(image_job, timeout=min(1800, max(visual_check.IMAGE_WAIT_SECONDS, 75 * pending + 120)))
                for item in created:
                    if ctx.is_cancelled():
                        break
                    # //// Neoffice — a page the look refused and unpublished is not read again here
                    if item["name"] in hidden:
                        continue
                    # //// Neoffice — a page the reviewer already read, and that nothing has touched
                    # //// since, is not screenshotted and read a second time (2026-09-15). The
                    # //// reason this pass exists is that the generated pictures land AFTER the
                    # //// pages are written — so it re-reads the pages that actually changed, and
                    # //// reuses the report for the rest. Reading a page costs six times writing it.
                    earlier_read = reviewed_already.get(item["name"])
                    # //// Neoffice — NOT named `now`: frappe.utils.now is imported at module level,
                    # //// and a local of that name shadows it for the WHOLE function — the build
                    # //// died on UnboundLocalError at its first status update (2026-09-15).
                    last_change = str(frappe.db.get_value("Builder Page", item["name"], "modified") or "")
                    if earlier_read and earlier_read["modified"] == last_change:
                        # //// Neoffice — see visual_check.measured_now: the chrome is set after the pages, so a report
                        # //// kept from the page's look is measured again before it is trusted; a page that now breaks
                        # //// where it did not is read in full (judge and measure) like a page that changed
                        fresh = visual_check.measured_now(item, profile)
                        breaks = visual_check.new_measured_breaks(earlier_read["report"], fresh or [])
                        if not breaks:
                            reviews.append(earlier_read["report"])
                            continue
                        ai_log("info", "Page changed under its look, read again", page=item["title"], breaks=[f"{b['kind']}@{b.get('width')} {str(b.get('where'))[:50]}" for b in breaks][:4])
                    _progress(ctx, job_id, _("Visual check: {0}").format(item["title"]), 96, {"pages_created": created})
                    with meter.kind(meter.READING):
                        # //// Neoffice — read by the judge, not the writer (2026-09-16)
                        reviews.append(visual_check.review_page(item, profile, judge, site_name=site_name, activity=activity, language=language, names=given_names))
            known = known_text(site, contact_prompt)
            earlier: list[str] = []
            for item in created:
                stored_blocks, stored_script = stored_page(item["name"])
                found = invented_facts(stored_blocks, stored_script, known, today=frappe.utils.today())
                # //// Neoffice — the privacy policy and the legal notice are fixed documents (legal.py): "30 jours" is the delay the
                # //// law gives to answer a request for access, not a fact the model made up, and a revision would only rewrite the same text
                if legal.is_mechanical({"type": item.get("type"), "route": item.get("planned")}):
                    found = []
                # a page written later does not say again what an earlier one said (headline_echoes)
                echoes = headline_echoes(stored_blocks, earlier)
                earlier += page_headlines(stored_blocks, categories)
                if not found and not echoes:
                    continue
                if found:
                    ai_log("info", "Invented facts found", page=item["title"], facts=[f["text"] for f in found][:12])
                if echoes:
                    ai_log("info", "Headlines another page already says", page=item["title"], lines=[e["problem"][:120] for e in echoes])
                review = next((r for r in reviews if r["name"] == item["name"]), None)
                if review is None:
                    review = {"name": item["name"], "title": item["title"], "route": item["route"], "professional": None, "issues": [], "error": None, "overall": ""}
                    reviews.append(review)
                review["issues"] = facts_issues(found) + echoes + review["issues"]
                if found:
                    review["facts"] = len(found)
            # every page stating made-up facts is revised; the designer's points take the places
            # left: the pages that failed the first glance first, then the ones with most defects
            # //// Neoffice — the final pass revises what is WORTH a rewrite (2026-09-17): a refusal, a
            # //// high point, a measured break, an invented fact. The medium leftovers of a page the loop
            # //// accepted are not chased again: the first full run rewrote three accepted pages here on
            # //// their leftovers, after their last look, and shipped them unread.
            def worth_a_rewrite(r):
                return (
                    r.get("facts")
                    or r["professional"] is False
                    or any(i.get("severity") == "high" for i in r["issues"])
                    or any(g.get("severity") == "high" for g in r.get("gate") or [])
                )

            ranked = sorted(
                # //// Neoffice — a measured point counts like a seen one, and a hidden page is left alone (2026-09-16)
                [r for r in reviews if worth_a_rewrite(r) and r["name"] in by_name and r["name"] not in hidden],
                key=lambda r: (r["professional"] is not False, -len(r["issues"]) - len(r.get("gate") or [])),
            )
            todo = [r for r in ranked if r.get("facts")] + [r for r in ranked if not r.get("facts")][: visual_check.MAX_REVISIONS]
            for r in todo:
                if ctx.is_cancelled():
                    break
                _progress(ctx, job_id, _("Fixing {0} after the visual check").format(r["title"]), 97, {"pages_created": created})
                page = by_name[r["name"]]
                stored = frappe.db.get_value("Builder Page", r["name"], ["blocks", "page_data_script"], as_dict=True) or frappe._dict()
                # the photographs the page was written with, their roles kept, then the ones it
                # carries besides (the client's own included, not only the drawn ones)
                planned, planned_notes = planned_photos.get(r["name"], ([], []))
                photos, notes = revision_photos(planned, planned_notes, stored.get("blocks"), stored.get("page_data_script"))
                blocks, data_script, error = write_page(page, photos or placeholder_photos(page, activity, categories, listing=page["route"] == lister_route), notes=notes, revision=visual_check.revision_instructions(r["issues"], r.get("gate")))
                if not blocks:
                    ai_log("warning", "Revision pass failed", page=r["title"], error=error)
                    continue
                _write_page(page, blocks, data_script, profile, r["name"], _describe(blocks))
                revised[r["name"]] = len(r["issues"])
                ai_log("info", "Page revised after the visual check", page=r["title"], issues=len(r["issues"]))
                # //// Neoffice — and looked at again (2026-09-17): a rewrite nobody reads is the fault
                # //// this whole gate exists to end. A rewrite the look refuses is held like any other.
                with meter.kind(meter.READING):
                    again = visual_check.review_page(item_for(r["name"]), profile, judge, site_name=site_name, activity=activity, language=language, names=given_names, expect=page_headlines(blocks, categories) or [page["title"]])
                r.update({k: again.get(k) for k in ("professional", "issues", "overall", "gate", "chrome", "error", "http_error", "all_issues")})
                if visual_check.refused(again) and r["name"] not in {h["name"] for h in held}:
                    essential = page["route"] in ("home", "index") or f"/{page['route']}".rstrip("/") == (cta[1] or "").rstrip("/")
                    held.append({"name": r["name"], "title": r["title"], "route": item_for(r["name"])["route"], "attempts": looked.get(r["name"], 0) + 1, "why": visual_check.why_refused(again), "essential": essential})
                    if not essential:
                        hidden.add(r["name"])
                        frappe.db.set_value("Builder Page", r["name"], "published", 0, update_modified=False)
                        frappe.db.commit()
                    ai_log("warning", "Page refused after the final revision", page=r["title"], essential=essential, why=visual_check.why_refused(again)[:300])
            # what the revision still left made up is said in the summary, not revised again
            for r in todo:
                if r.get("facts") and r["name"] in revised:
                    left = page_facts(r["name"], known)
                    if left:
                        facts_left[r["title"]] = [f["text"] for f in left][:6]
                        ai_log("warning", "Invented facts left after the revision", page=r["title"], facts=facts_left[r["title"]])
            if revised:
                slots = _scan_placeholder_images([n for n in revised], subject=activity[:180], avoid=(site_name,))
                if slots:
                    _enqueue_image_generation(slots)
                    ai_log("info", "Images re-queued after the revision pass", slots=len(slots))
        except Exception as e:
            ai_log("warning", "Visual check skipped", error=str(e)[:200])
    # //// Neoffice — a page held by the final pass leaves the menu too (2026-09-17)
    if any(h["name"] in hidden for h in held) and len([p for p in created if p["name"] not in hidden]) != len(shown):
        shown = [p for p in created if p["name"] not in hidden]
        try:
            # //// Neoffice — its links too: the final pass left them dead (2026-12-25)
            close_held()
            apply_navigation(config, shown, site_type, footer_text, profile, lang_code, site_name=site_name)
        except Exception as e:
            ai_log("warning", "Menu not rebuilt after the final pass", error=str(e)[:160])

    duration = int(time.time() - started)
    _update_generation_status(job_id, {
        "status": "completed", "progress": 100, "total_pages": total, "current_step": "Completed", "current_page": None,
        "pages_created": created, "remaining_image_slots": pending, "image_job_id": image_job, "error": None,
        "site_name": site_name, "completed_at": now(), "duration_seconds": duration,
        # //// Neoffice — what the look refused, for the panel (2026-09-16)
        "held": [{"title": h["title"], "route": h["route"], "why": h["why"][:200]} for h in held],
    })
    ai_log("info", "=== NORA SITE BUILD COMPLETED ===", job_id=job_id, pages=len(created), failed=len(failed), duration=duration)
    lines = [f"DONE in {duration // 60} min {duration % 60} s. Site '{site_name}'" + (f" on profile '{profile}'" if profile else "") + ":"]
    lines += [f"- {p['title']} -> {p['route']} (page {p['name']})" for p in created]
    # //// Neoffice — new: tells the model its just-written routes are final, so it stops "correcting" them post-build (2d78d71d "fix(nora): includes written as offered, routes honoured but home, and the build's routes stated as final")
    lines.append("These routes are final: do not rename a page or change a route after this build, and do not rewrite the menu or the footer links, they already point at these routes.")
    if failed:
        lines.append("Pages that failed (offer to retry them one by one with generate_page on their page): " + ", ".join(f"{f['title']} ({f['error']})" for f in failed))
    if cancelled:
        lines.append("The build was cancelled by the user before every page was written.")
    # //// Neoffice — what it cost, in the summary the operator reads (2026-09-15): four full
    # //// rebuilds emptied a prepaid balance in a day and nothing anywhere said where it went.
    spent = meter.stop()
    if over_budget_at:
        lines.append(
            f"The build stopped writing new pages after '{over_budget_at}': it passed the token budget set "
            "for this site (nora_build_token_budget in site_config). Raise it, or build the rest in a second run."
        )
    if line := meter.summary_line(spent):
        lines.append(line)
        ai_log("info", "Build spend", **{k: v for k, v in spent.items() if k != "by_kind"}, by_kind=spent.get("by_kind"))
    lines.append(f"Design tokens minted with prefix '{prefix}': " + ", ".join(handles.values()) + ".")
    # //// Neoffice — reports the neutral-SVG fallback when image generation is off, instead of
    # //// always claiming a background image job is filling the slots (65d8f360 "fix(nora): cards never stack in a column, and photo slots without photos are plain blocks")
    # //// Neoffice — the client's own photographs come first, and what they filled is said
    # //// before anything about drawn images (see step 7).
    # //// Neoffice — said in every case now (photo_report_line, 2026-11-18): with no photograph, the summary said nothing, and the
    # //// assistant told the person their ten pictures were in the site while the build had received none
    if line := photo_report_line(client_photos, photos_used, placed, building_part):
        lines.append(line)
    if line := unlooked_line(unlooked):
        lines.append(line)
    # //// Neoffice — see foreign_language_line
    if line := foreign_language_line(reviews, language):
        lines.append(line)
    # //// Neoffice — the pages this build did not write, and their language (kept_pages_line)
    if line := kept_pages_line(profile, lang_code, language, {made.get("name") for made in created}):
        lines.append(line)
    # //// Neoffice — the forms no page shows any more, after a whole build (site_forms.unused_forms, 2026-11-18)
    if not building_part and (line := unused_forms_line(profile)):
        lines.append(line)
    # //// Neoffice — and the real placement, photo by photo, so the assistant tells the user where each went and which were left out
    if library_all:
        try:
            from builder.site_ai.nora import photo_fit

            page_blocks = []
            for made in created:
                raw = frappe.db.get_value("Builder Page", made["name"], "blocks") or "[]"
                page_blocks.append((made["title"], json.loads(raw)))
            lines += photo_fit.photo_plan(library_all, left_out, page_blocks)
        except Exception as e:
            ai_log("warning", "Photo plan not written", error=str(e)[:160])
    if image_job:
        lines.append(f"{pending} photo slot(s) are being filled with generated images in the background (job {image_job}).")
    # //// Neoffice — "elif pending" instead of "else": the client's own photographs may
    # //// already have filled every slot, and the old "image generation is off" line no
    # //// longer applies then (918629eb "feat(site build): the client's own photographs, every reference site, and a monochrome direction")
    elif pending:
        lines.append("Image generation is off: the photo slots hold plain blocks in the site's colours, to be replaced by the client's own pictures.")
    # //// Neoffice — reports the monochrome direction in the build summary, whether the
    # //// client asked for it or it was read off the inspirations (918629eb "feat(site build): the client's own photographs, every reference site, and a monochrome direction")
    if palette_mode == "monochrome":
        lines.append("The palette is monochrome: black, white and greys only, as asked.")
    if copy_density == "minimal":
        lines.append("The copy is minimal: short headlines and one line at most per section, the photographs carry the pages.")
    if host_reusable and any(p["name"] == host_page for p in created):
        lines.append("The page open in the editor is now the home page; the canvas has been refreshed.")
    lines.append("The header, the menu and the footer are set from the brief (Settings > Theme).")
    if contact_prompt == UNVERIFIED_CONTACT:
        lines.append(
            "No contact details are verified for this business, so the site shows none, only the contact form. "
            "Ask the client for the address, phone and e-mail to show, then add them."
        )
    # //// Neoffice — the blanks a legal page still carries, named in the summary (2026-09-15): the
    # //// reviewer once erased them and the list of what the merchant must supply went with them.
    # //// On the page they are honest; in the summary they are actionable.
    for item in created:
        if str(item.get("type") or "") != "legal":
            continue
        try:
            blocks, _script = stored_page(item["name"])
            blanks = sorted({b.strip() for b in re.findall(r"\[[^\]\[]{3,90}\]", json.dumps(blocks, ensure_ascii=False))})
        except Exception:
            blanks = []
        if blanks:
            lines.append(
                f"'{item['title']}' leaves {len(blanks)} blank(s) only the merchant can fill: "
                + "; ".join(b[:70] for b in blanks[:6])
            )

    # //// Neoffice ▼▼▼ — what a shop still needs from its owner (2026-09-15). The build can write
    # //// the legal pages and place the product row, but it cannot invent the merchant's own phone
    # //// number, nor photograph their articles: those are asked for here, in the summary the
    # //// operator reads, instead of shipping silently without them.
    if _sells_here:
        still_missing = missing_legal_pages(profile)
        if still_missing:
            names = {"terms": "terms and conditions", "privacy": "privacy policy"}
            lines.append(
                "This shop still has no " + " and no ".join(names[k] for k in still_missing)
                + ": no payment provider and no ad network accepts a shop without them. Offer to write them."
            )
        try:
            from builder.empty_includes import include_has_data

            if include_has_data("webshop/templates/includes/product_carousel.html", profile) is False:
                lines.append(
                    "None of the shop's published articles carries a photograph, so no product row was placed: "
                    "ask the client for product pictures, then the home can show what they sell."
                )
        except Exception:
            pass
    if contact_prompt != UNVERIFIED_CONTACT and str(getattr(config, "business_name", "") or "").strip():
        if not contact_data.get("phone") or not contact_data.get("email"):
            lines.append(
                f"'{config.business_name}' publishes no phone or e-mail of its own, and the company's belong to "
                "another business, so the site shows none: ask the client for the line this shop answers on."
            )
    # //// Neoffice ▲▲▲
    # //// Neoffice — the quality line (2026-09-16): the one number that says whether the writing
    # //// improves, build after build — how many pages passed at first look.
    if looked:
        # a page the look could not read (the judge down, the render failing) is none of the
        # three: it is said as such, never counted as revised
        unread = max(0, len(looked) - first_look_accepted - accepted_later - len(held))
        lines.append(
            f"Quality: {first_look_accepted} of {len(looked)} page(s) accepted at first look, "
            f"{accepted_later} after a revision, {len(held)} refused" + (f", {unread} not read (the look failed)." if unread else ".")
        )
    if chrome_findings:
        lines.append(
            "Measured on the site's chrome, not on a page: " + "; ".join(f"{c['where']}: {c['detail']}" for c in chrome_findings[:3])
            + ". The header and footer are set in Settings > Theme: tell the user (a logo is uploaded there), do not rewrite a page for it."
        )
    # //// Neoffice — the sections the judge accepted are kept as drafts in the hub's library (capture.py, 2026-10-30): off unless `nora_capture_blocks` is set
    try:
        from builder.site_ai.nora import capture

        if created and not cancelled and capture.enabled():
            kept = capture.keep_accepted(created, reviews, hidden=hidden, held=held, site_name=site_name, activity=activity)
            if kept:
                ai_log("info", "Sections kept as drafts in the hub", count=len(kept), blocks=kept[:8])
    except Exception as e:
        ai_log("warning", "Sections not kept in the hub", error=str(e)[:200])
    lines += visual_check.summary_lines(reviews, revised, held)
    rewritten = [r["title"] for r in reviews if r.get("facts") and r["name"] in revised]
    if rewritten:
        lines.append(
            "Facts the brief did not give (prices, durations, years, figures, testimonials) were found on "
            + ", ".join(rewritten) + ": those pages were rewritten without them."
        )
    for title, texts in facts_left.items():
        lines.append(f"Still on {title} after that rewrite, to confirm with the client or remove: " + ", ".join(texts))
    # //// Neoffice — see answer_language_line
    if line := answer_language_line(lang_code):
        lines.append(line)
    return "\n".join(lines)
