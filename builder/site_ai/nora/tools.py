# //// Neoffice — added file (no upstream equivalent): the generate_site tool for the editor agent.
"""The generate_site tool: our site pipeline, callable by the editor agent."""

from __future__ import annotations

import re

import frappe

from builder.ai.agent.registry import Tool

# vitrine_user: a showcase whose customers sign in (account entry in the header); ecommerce:
# the online shop (account, cart, search); ecommerce_search: the same with an inline search bar
SITE_TYPES = ["vitrine", "vitrine_user", "one_page", "blog", "ecommerce", "ecommerce_search", "saas", "portfolio"]


RECAP_FIRST = (
    "FAILED: a whole site is built only after the person approved the recap card (step 5 of the playbook), and none was "
    "presented in this conversation. If step 4 (the logo, the sites they like, their own photographs) was not asked, ask it "
    "now with its present_ui card; then present the recap (a heading, a list, actions 'Build the site' / 'Change "
    "something', in the person's language) and call generate_site after they approve it."
)


def recap_was_presented(session_id: str | None) -> bool:
    """Whether one of the conversation's latest cards is the recap, a card ending on a build button (cards.BUILD_BUTTON).
    The model built a site straight from the style answer, skipping the photographs step and the recap the playbook says
    is never skipped (13.11, osiris): the person never saw what would be built nor gave their pictures. Without a
    conversation (a build run from the console or a bench), nothing is asked."""
    if not session_id:
        return True
    from builder.ai.session import AISession
    from builder.site_ai.nora.cards import BUILD_BUTTON

    rows = frappe.get_all(
        AISession.MESSAGE_DOCTYPE,
        filters={"session": session_id, "role": "assistant", "message_type": "clarification"},
        fields=["metadata_json"],
        order_by="creation desc",
        limit=10,
    )
    for row in rows:
        ui = AISession.load_metadata(row.metadata_json).get("ui") or []
        for element in ui if isinstance(ui, list) else []:
            if isinstance(element, dict) and element.get("kind") == "actions":
                if any(BUILD_BUTTON.search(str((b or {}).get("label") or "")) for b in element.get("buttons") or []):
                    return True
    return False


ANSWER_LINE = re.compile(r"^\s*([^:\n]{2,80}?)\s*:\s*(.+?)\s*$", re.M)
# //// the names of the four languages as a person or the model writes them in any of the four: « inglese » and « tedesco » too (18.11)
LANGUAGES = {
    "fran": "fr", "french": "fr", "engl": "en", "angl": "en", "inglese": "en", "deutsch": "de", "allem": "de", "german": "de",
    "tedesco": "de", "ital": "it",
}
# //// Neoffice — one answer, read a line at a time with the bare addresses written under it (2026-11-18): see _answer_entries
ENTRY_LINE = re.compile(r"^\s*([^:\n]{2,80}?)\s*:\s*(.*?)\s*$")
ADDRESS_LINE = re.compile(r"^\s*(?:/files/\S+|https?://\S+)\s*$")
# //// Neoffice — the label the editor's « my images » button writes, then one address a line (NoraEditorChat.vue, BuilderAIChatPanel.vue)
IMAGES_BUTTON = "Here are my images (logo, photos):"
SITE_LANGUAGES = ("fr", "en", "de", "it")


def _words(label: str, *words: str) -> bool:
    return any(word in label for word in words)


def _answer_entries(content: str) -> list[tuple[str, list[str]]]:
    """The « Label: value » answers of a message, each with its values: those on its line, comma separated, and the bare
    addresses on the lines under it. The editor's « my images » button writes its label alone, then one address a line: read
    one line at a time, the label kept its first address only and the others were lost (a client's ten pictures came down to
    one logo and no photograph, 17.11)."""
    entries: list[tuple[str, list[str]]] = []
    for line in (content or "").splitlines():
        if ADDRESS_LINE.match(line):
            if entries:
                entries[-1][1].append(line.strip())
            continue
        match = ENTRY_LINE.match(line)
        if match:
            entries.append((match.group(1), [v.strip() for v in match.group(2).split(",") if v.strip()]))
    return entries


def _bare_label(text: str) -> str:
    return re.sub(r"\s*:\s*$", "", str(text or "")).strip().lower()


def _images_button_labels() -> set[str]:
    """The « my images » button's label in each language a site speaks: its own text, translated by frappe (an exact match on
    what our editor writes, not a guess from the words)."""
    labels = {IMAGES_BUTTON}
    for lang in (*SITE_LANGUAGES, getattr(frappe.local, "lang", None)):
        if lang:
            try:
                labels.add(frappe._(IMAGES_BUTTON, lang=lang))
            except Exception:
                pass
    return {_bare_label(label) for label in labels}


def language_code(value) -> str:
    """The two-letter code of a language the site may be written in, from an ISO code or a name; empty when it is none of them.
    The same codes the build writes in (build_site), read the same way the person's answers are (LANGUAGES)."""
    text = str(value or "").strip().lower()
    if text[:2] in SITE_LANGUAGES and (len(text) == 2 or text[2:3] in ("-", "_")):
        return text[:2]
    return next((code for key, code in LANGUAGES.items() if key in text), "")


def persons_language() -> str:
    """The language this person works in: their account's, else the instance's."""
    user = frappe.session.user
    own = frappe.db.get_value("User", user, "language") if user and user != "Guest" else None
    return language_code(own or frappe.db.get_single_value("System Settings", "language"))


# //// Neoffice — the language of the site is checked against the person's own (2026-11-18): the model called the build in English for a
# //// person writing in French, whose account and instance are French, and the whole site came out in English, its contact form too
LANGUAGE_CHECK = (
    "FAILED: the site would be written in {wanted}, while this person works in {person} (their account) and named no language "
    "in this conversation. Ask them with ONE present_ui choices card, in their language, which language the site is written in "
    "({person} or {wanted}); then call generate_site again with their answer as `language` and language_confirmed=true."
)
LANGUAGE_NAMES = {"fr": "French", "en": "English", "de": "German", "it": "Italian"}


def language_to_ask(session_id: str | None, args: dict) -> str | None:
    """The question to put to the person before a whole site is built in a language that is not theirs, or None. Asked once:
    the call that carries their answer says language_confirmed. A page added to a site keeps the site's language."""
    if str((args or {}).get("scope") or "site") == "pages" or (args or {}).get("language_confirmed"):
        return None
    wanted, person = language_code((args or {}).get("language")), persons_language()
    if not wanted or not person or wanted == person:
        return None
    if language_code(answers_of_the_conversation(session_id).get("language")) == wanted:
        return None
    return LANGUAGE_CHECK.format(wanted=LANGUAGE_NAMES[wanted], person=LANGUAGE_NAMES[person])


def answers_of_the_conversation(session_id: str | None) -> dict:
    """What the person gave on the playbook's cards, read from their answers (« Label: value » lines): the logo, their own
    photographs, the pictures and the sites they like, the site's language. The model built a site without any of them
    though its own recap said « your logo and photos included » (13.11, osiris): generate_site takes them from here when
    the model leaves them out, and never over what the model passed."""
    if not session_id:
        return {}
    from builder.ai.session import AISession

    rows = frappe.get_all(
        AISession.MESSAGE_DOCTYPE, filters={"session": session_id, "role": "user"}, fields=["content"], order_by="creation asc"
    )
    found: dict = {}
    images_button = _images_button_labels()
    for row in rows:
        # //// Neoffice — the values written under a label count too (_answer_entries, 2026-11-18)
        for label, values in _answer_entries(row.content or ""):
            value = ", ".join(values)
            files = [v for v in values if v.startswith("/files/")]
            links = [v for v in values if re.match(r"^https?://", v)]
            # //// Neoffice — the « my images » button sends the logo AND the photographs, which file is which unsaid: every file is a
            # //// photograph here, and the build takes the logo the vision recognises among them (site_builder.library_logo). Read on
            # //// the word « logo », the first file became the logo and the other nine were dropped (17.11)
            if files and _bare_label(label) in images_button:
                found["photos"] = list(dict.fromkeys([*(found.get("photos") or []), *files]))
                continue
            label = label.lower()
            if files and _words(label, "logo", "emblem", "embl"):
                key = "footer_logo_image" if _words(label, "pied", "footer", "fuß", "fuss", "piè") else "logo_image"
                found[key] = files[0]
            elif files and _words(label, "aim", "like", "inspir", "gefall", "piac"):
                found["inspiration_images"] = files
            elif files:
                found["photos"] = files
            elif links and _words(label, "site", "lien", "link", "url", "web"):
                found["inspiration_urls"] = links
            # //// Neoffice — a choice with a picture answers with its address: the example site the person picked (examples.py)
            elif links and label.startswith("(chosen image"):
                from builder.site_ai.nora import examples

                chosen = examples.find(links[0].rstrip(")"))  # the reply closes the address with a parenthesis
                if chosen:
                    found["example_site"] = chosen["name"]
            elif _words(label, "langue", "language", "sprache", "lingua"):
                code = next((c for k, c in LANGUAGES.items() if k in value.lower()), None)
                if code:
                    found["language"] = code
    return found


# //// Neoffice — the answer to step 1b, read from the person's replies (Jérémy 14.11, « Nora le demande »): the model asked it, then left it
# //// out of generate_site, and the build asked it a second time
ANOTHER_BUSINESS = re.compile(r"\b(?:une autre entreprise|another (?:business|company)|ein(?:em)? andere[sn]? (?:unternehmen|firma)|un'altra azienda)\b", re.I)
YES = re.compile(r"^\s*(?:[^:\n]{0,80}:\s*)?(?:oui|yes|ja|s[iì])\b", re.I)


def business_from_answers(session_id: str | None) -> bool | None:
    """The person's answer to « is the site the instance company's own, or another business's? »: True, False, or None when they gave none.
    Their last answer wins."""
    if not session_id:
        return None
    from builder.ai.session import AISession

    # //// Neoffice — « Global Defaults » is ERPNext's: builder's own tests run on a site without it, where there is no
    # //// instance company to recognise (15.11), as site_builder's readers of the same value already allow
    try:
        company = str(frappe.db.get_single_value("Global Defaults", "default_company") or "").strip().lower()
    except frappe.DoesNotExistError:
        company = ""
    rows = frappe.get_all(
        AISession.MESSAGE_DOCTYPE, filters={"session": session_id, "role": "user"}, fields=["content"], order_by="creation asc"
    )
    answer = None
    for row in rows:
        for line in str(row.content or "").splitlines():
            if company and company in line.lower() and YES.match(line):
                answer = True
            elif ANOTHER_BUSINESS.search(line):
                answer = False
    return answer


def with_the_persons_answers(session_id: str | None, args: dict) -> dict:
    """The tool's arguments, completed by what the person answered and the model left out."""
    answers = answers_of_the_conversation(session_id)
    missing = {key: value for key, value in answers.items() if not (args or {}).get(key)}
    if missing:
        from builder.site_ai.logging import ai_log

        ai_log("info", "Brief completed from the person's answers", keys=sorted(missing))
    return {**(args or {}), **missing}


# //// Neoffice ▼▼▼ — the call the recap was made from (18.11, osiris). The model's first call carried the language (en), the example and its
# //// use (restaurant, as_is) and the site; it was turned back for the recap, the person approved a recap saying « Langue : anglais » and
# //// « reprend tel quel l'exemple Restaurant », and the call after their tap carried only the name, the activity and the pages: the site
# //// came out in French, the instance's default, without its example. A call turned back is kept for the conversation; the call that
# //// builds and leaves out what it carried goes back to the model once, which calls again with the recap (or says the person changed it).
CARRIED = (
    "language", "language_confirmed", "example_site", "example_use", "website_profile", "instance_business", "site_type", "primary_color",
    "secondary_color", "style_direction", "palette_mode", "background_mode", "copy_density", "visitor_address", "logo_image",
    "footer_logo_image", "inspiration_urls", "inspiration_images", "photos", "categories", "brands", "keep_texts",
)
TURNED_BACK_SECONDS = 6 * 3600
DROPPED = (
    "FAILED: the recap the person approved was made from your earlier generate_site call, which carried {items}. This call leaves "
    "them out, and the site would be built without them (in the instance's default language, without the example). Call "
    "generate_site again now with everything the recap says: those values, unless the person changed them since."
)


def _turned_back_key(session_id: str) -> str:
    return f"nora_site_call_turned_back:{session_id}"


def _given(key: str, value) -> bool:
    """Whether a call says something for this key: an empty value says nothing, nor does False, except for the person's answer
    on whose business the site is (instance_business=false is an answer)."""
    if value in (None, "", [], {}):
        return False
    return value is not False or key == "instance_business"


def remember_turned_back(session_id: str | None, args: dict) -> None:
    """A whole-site call turned back before the build (the recap, the examples, the language, a confirmation): what it carried."""
    if not session_id or str((args or {}).get("scope") or "site") == "pages":
        return
    import json

    kept = {key: args[key] for key in CARRIED if _given(key, (args or {}).get(key))}
    if kept:
        frappe.cache.set_value(_turned_back_key(session_id), json.dumps(kept), expires_in_sec=TURNED_BACK_SECONDS)


def dropped_since_turned_back(session_id: str | None, args: dict) -> dict:
    """What the conversation's call turned back carried and this call leaves out, asked once: the second call is the model's word."""
    if not session_id or str((args or {}).get("scope") or "site") == "pages":
        return {}
    import json

    raw = frappe.cache.get_value(_turned_back_key(session_id))
    if not raw:
        return {}
    frappe.cache.delete_value(_turned_back_key(session_id))
    try:
        earlier = json.loads(raw)
    except (TypeError, ValueError):
        return {}
    return {key: value for key, value in (earlier or {}).items() if key in CARRIED and not _given(key, (args or {}).get(key))}


def turned_back(session_id: str | None, args: dict, answer: str) -> str:
    remember_turned_back(session_id, args)
    return answer
# //// Neoffice ▲▲▲


def run_generate_site(ctx, args: dict) -> str:
    from builder.site_ai.nora.site_builder import build_site

    session_id = getattr(ctx, "session_id", None)
    # a whole site waits for the recap the person approved; a page or two of a site that exists does not (scope='pages')
    if str((args or {}).get("scope") or "site") != "pages" and not recap_was_presented(session_id):
        return turned_back(session_id, args, RECAP_FIRST)
    # the logo, the photographs, the sites they like and the language the person gave on the cards reach the build
    args = with_the_persons_answers(session_id, args or {})
    # //// Neoffice — what the call turned back carried and this one leaves out goes back to the model once (dropped_since_turned_back)
    dropped = dropped_since_turned_back(session_id, args)
    if dropped:
        from builder.site_ai.logging import ai_log

        ai_log("info", "Site build call left out what the recap was made from", dropped=sorted(dropped))
        # not kept again: the next call is the model's word, built as it comes
        return DROPPED.format(items=", ".join(f"{key}={value!r}" for key, value in dropped.items()))
    # //// Neoffice — a site being made is never built before the person saw the example sites (examples.py, Jérémy 14.11: « il faudrait
    # //// pouvoir voir »): the model skipped step 1c once and went straight to the pages
    if str((args or {}).get("scope") or "site") != "pages" and not (args or {}).get("example_site"):
        from builder.site_ai.nora import examples
        from builder.site_ai.nora.prompts import page_profile

        try:
            profile = (args or {}).get("website_profile") or page_profile(getattr(getattr(ctx, "workspace", ctx), "page_id", None))
            if examples.first_site(profile) and not examples.shown(session_id):
                return turned_back(session_id, args, examples.EXAMPLES_FIRST)
        except Exception as e:
            frappe.log_error("generate_site: examples not checked", str(e))
    # //// Neoffice — a whole site in a language that is not the person's is asked first (language_to_ask, 2026-11-18)
    question = language_to_ask(session_id, args)
    if question:
        from builder.site_ai.logging import ai_log

        ai_log("info", "Site language asked before the build", wanted=args.get("language"), person=persons_language())
        return turned_back(session_id, args, question)
    if args.get("instance_business") in (None, ""):
        given = business_from_answers(session_id)
        if given is not None:
            args = {**args, "instance_business": given}
    try:
        answer = build_site(ctx, args or {})
        # a confirmation asked by the build (whose business it is, hand-made pages) is a call turned back too
        if isinstance(answer, str) and answer.startswith("CONFIRM_NEEDED"):
            remember_turned_back(session_id, args)
        return answer
    except Exception as e:
        frappe.log_error("generate_site failed", frappe.get_traceback())
        return f"FAILED: the site generation stopped with an error: {str(e)[:300]}. Tell the user, and suggest trying again."


generate_site = Tool(
    name="generate_site",
    # //// Neoffice — the line of the chat's timeline, in the person's words (upstream asks every server tool for one)
    label=("Building the site", "Built the site"),
    side="server",
    handler=run_generate_site,
    description=(
        "Build a COMPLETE site for this business: the design brief, the site's design tokens, the header and "
        "footer (chrome), every requested page written and published, the menu and the footer links, the home "
        "page, and the images (generated afterwards in the background). Call it ONLY after the user approved "
        "the recap card of the site playbook. Runs for several minutes and streams its progress; returns the "
        "list of created pages, or CONFIRM_NEEDED when existing hand-made pages would be replaced (then ask the "
        "user and call again with replace_existing set to their choice)."
    ),
    parameters={
        "type": "object",
        "properties": {
            "site_name": {"type": "string", "description": "The business or project name, as the site should show it."},
            "activity": {"type": "string", "description": "What the business does, in one to three sentences, in the user's words."},
            "differentiators": {"type": "string", "description": "What makes it different: positioning, tone, values, signature offer."},
            "pages": {
                "type": "array",
                "description": "The pages to build, in menu order. Each {title, route?, type?}; route and type are derived from the title when omitted. Each title as the site's menu shows it, in the site's `language` (translate the titles the card showed in the user's language or an example's).",
                "items": {
                    "type": "object",
                    "properties": {
                        "title": {"type": "string"},
                        "route": {"type": "string"},
                        "type": {"type": "string"},
                        "example_page": {
                            "type": "string",
                            "description": "With an example site: the title of the example's page this page is made from, as the example lists it (« La carte » for « The Menu » on a site written in English). Leave it out for a page the example has not.",
                        },
                    },
                    "required": ["title"],
                },
            },
            "site_type": {"type": "string", "enum": SITE_TYPES, "description": "Kind of site: vitrine (showcase, default), vitrine_user (showcase with customer accounts), ecommerce (online shop: account, cart, search), ecommerce_search (shop with an inline search bar), blog, portfolio, saas, one_page. It sets the header and footer (account entry, cart, search, footer template)."},
            "primary_color": {"type": "string", "description": "Hex colour chosen by the user, or the primary of the palette they picked."},
            "secondary_color": {"type": "string", "description": "Hex colour, optional."},
            "style_direction": {"type": "string", "description": "The layout direction the user picked, in a few words (e.g. 'editorial grid, calm', 'bold poster')."},
            "logo_image": {"type": "string", "description": "Site file URL of the uploaded logo (/files/...), if any."},
            # //// Neoffice — the footer's own mark (2026-09-15): brands hand out two files, the
            # //// wordmark for the header and an emblem or a monochrome version for the foot. The
            # //// build used to copy the header's over the footer at every rebuild.
            "footer_logo_image": {"type": "string", "description": "Site file URL of a SECOND mark for the footer, when the client has one (an emblem, a monogram, a monochrome version). Leave it out and the footer reuses the header's."},
            # //// Neoffice — inspiration bounds widened from 3 to 8 (a screenshot and a colour
            # //// count are cheap), and two new fields: `photos` for the client's own pictures
            # //// to place in the pages, `palette_mode` for an explicit "no colour" direction
            # //// (918629eb "feat(site build): the client's own photographs, every reference site, and a monochrome direction")
            "inspiration_urls": {"type": "array", "items": {"type": "string"}, "description": "Public sites the user likes (up to 8 URLs): each is screenshotted and read for its colours, and the brief sees the pictures. Pass EVERY site the user named, not a selection."},
            "inspiration_images": {"type": "array", "items": {"type": "string"}, "description": "Pictures the user likes, as REFERENCES for the look (up to 8 site file URLs). Not the site's own photographs: those go in `photos`."},
            "photos": {"type": "array", "items": {"type": "string"}, "description": "The client's OWN photographs, to be placed in the pages (site file URLs, up to 40). Each is read for what it shows, its shape and its quality, then laid into the matching image slots; only the slots no photo fits are drawn. Send everything the client supplied. A rebuild in the same conversation with no list at hand may leave it out: the build then reuses every photograph this conversation already took in."},
            # //// Neoffice — the categories travel as their own list: summarised into the activity
            # //// by the model, "five segments: Snow, Street, Water, Outdoor, Home" was lost, and the
            # //// home's category wall came out with two repeated photographs and no name (2026-09-12)
            "categories": {"type": "array", "items": {"type": "string"}, "description": "The categories, segments or collections the site is organised in, in the user's own words (an image-led home gives each one a photo tile). Pass every one the user named."},
            # //// Neoffice — the brands travel as their own list too: given inside the activity, they
            # //// never reached the brands page, which laid out the site's segments instead (2026-09-14)
            "brands": {"type": "array", "items": {"type": "string"}, "description": "The brands the business carries, makes or represents, by name, in the user's words: a brands page lists them. Pass every one the user named; none when the user named none."},
            "palette_mode": {"type": "string", "enum": ["auto", "monochrome"], "description": "'monochrome' when the client wants NO colour: black, white and greys only, the photographs carrying the page. Default 'auto', which also turns monochrome by itself when every inspiration site read has no colour."},
            # //// Neoffice — the client's answer, not the model's taste (2026-09-16): left to the
            # //// brief, a site came out with a near-black hero nobody had asked for.
            "background_mode": {"type": "string", "enum": ["auto", "light", "dark"], "description": "The GROUND of every section. 'light' = white or off-white sections with dark ink everywhere (a photograph may still be dark); 'dark' = deep near-black sections with light ink. Ask the client — this is the single choice that decides how the whole site reads. Default 'auto' leaves it to the design brief."},
            "copy_density": {"type": "string", "enum": ["auto", "standard", "minimal"], "description": "'minimal' when the photographs must carry the site and the copy step back: headlines of a few words, a line at most under each, no paragraphs. Default 'auto', which turns minimal by itself when the brief or the chosen direction asks for little text ('less is more', 'through the image')."},
            # //// Neoffice — said by name (2026-12-25): inside the positioning text, « on tutoie » was read by nobody (site_plan.address_line)
            "visitor_address": {"type": "string", "enum": ["formal", "informal"], "description": "How the site speaks to its visitor, in a language that has two ways: 'informal' (« tu », « du ») when the person asked for it or writes their own texts that way; 'formal' (« vous », « Sie »), the default, otherwise."},
            "website_profile": {"type": "string", "description": "The Website Profile (site) to build for; the open page's profile when omitted."},
            # //// Neoffice — a rebuild reuses the brief it already wrote (2026-09-15): it is the
            # //// build's most expensive call, and rebuilding pages is not rethinking the design.
            # //// Neoffice — scope (2026-09-15): a run that writes part of a site must not replace
            # //// the rest of it. Without this, rebuilding one page deleted every other AI page.
            "scope": {"type": "string", "enum": ["site", "pages"], "description": "'site' (default) builds or rebuilds the WHOLE site. 'pages' writes ONLY the pages listed and leaves every other page of the site alone — its menu, its footer and its home are kept. Use 'pages' whenever the user asks for one page to be added or redone on a site that already exists: it costs a fraction of a full rebuild."},
            "reuse_brief": {"type": "boolean", "description": "Default true: a site that already has a design brief reuses it, so a rebuild changes the pages without re-deciding the art direction (and without re-reading every reference site, the costliest call of a build). Pass false ONLY when the user asks to change the site's look."},
            # //// Neoffice — the language is required: the recap step listed every field but this
            # //// one, and the default filled in (the instance's, else French) wrote a site asked
            # //// for in English in French (2026-09-11).
            "language": {"type": "string", "description": "The language the site is WRITTEN in (ISO code or name): the one the user asked for, else the language of their messages. Always pass it: the instance default is only a guess."},
            # //// Neoffice — the answer to the language question generate_site asks (tools.language_to_ask, 2026-11-18)
            "language_confirmed": {"type": "boolean", "description": "true ONLY when the person has just chosen the site's language on the card generate_site asked you to present; never set it otherwise."},
            # //// Neoffice — keep_edited: "keep them" after a CONFIRM_NEEDED meant keeping the
            # //// hand-made pages, and 'none' kept the whole previous site beside the new one.
            "replace_existing": {
                "type": "string",
                "enum": ["auto", "force", "keep_edited", "none"],
                "description": "What to do with the site's existing pages: auto (replace untouched AI pages, ask before touching hand-made ones), force (replace all), keep_edited (keep the hand-made pages, replace the untouched AI pages: the answer 'keep them' to a CONFIRM_NEEDED), none (keep every existing page and add the new ones beside, only when the user asks for exactly that).",
            },
            # //// Neoffice — the texts of the pages a rebuild replaces, kept when the person says so (page_texts, #2624)
            "keep_texts": {"type": "boolean", "description": "True when the person answered 'keep my texts': every new page is written from the words of the page it replaces (same route or title), their prices, dates, names, people and testimonials kept. Default false: the site is written from the brief alone."},
            # //// Neoffice — whose business the site is, the person's answer kept on the site's record (site_builder.business_to_ask, 14.11)
            # //// Neoffice — the example site the person chose to start from, and how (examples.py, Jérémy 14.11)
            "example_site": {"type": "string", "description": "The name of the example site the person chose in step 1c, exactly as listed. Leave it out when they chose none."},
            "example_use": {"type": "string", "enum": ["look", "as_is"], "description": "The person's answer to step 1d: 'look' writes the site in the example's colours, type and section layout with their words and photographs; 'as_is' lays the example's pages on the site and writes every word and photograph of them again."},
            "instance_business": {"type": "boolean", "description": "The person's answer to 'is this site one of the company this instance belongs to (or one of its brands)?': true shows the company's contact details, team, history, opening hours and shop on the site; false shows none of them. Pass it ONLY when the person answered that question, never a guess: left out, the build asks for it when it is needed."},
        },
        "required": ["site_name", "activity", "pages", "language"],
    },
)

# The site chrome (header, menu, footer, CTA, logo text, social links, opening hours) is
# the theme's, rendered around every page from Website Header Footer Config / Variant.
# These two tools let the assistant read and change it by dialogue, per profile.
CHROME_READ_FIELDS = (
    "header_layout", "header_style", "sticky_header", "header_height", "logo_type", "logo_text", "show_cta", "cta_text",
    "cta_url", "cta_style", "search_type", "show_user", "show_wishlist", "show_cart", "footer_template", "footer_logo_height",
    "footer_menu_source", "footer_description", "copyright_text", "show_social_links", "facebook_url", "instagram_url",
    "linkedin_url", "youtube_url", "twitter_url", "pinterest_url", "show_newsletter", "newsletter_title", "show_opening_hours",
    "opening_hours_display", "show_breadcrumbs", "breadcrumb_position", "page_header_template", "menu_items",
    "footer_links",
)


def chrome_payload(settings: dict) -> dict:
    """What update_site_chrome accepts: the readable fields only, menu and footer rows as
    lists of {label, url}; anything else the model invents is dropped."""
    from builder.hf_utils.chrome_api import SIMPLE_FIELDS

    allowed = set(SIMPLE_FIELDS) | {"menu_items", "footer_links"}
    out = {}
    for key, value in (settings or {}).items():
        if key not in allowed:
            continue
        if key in ("menu_items", "footer_links"):
            rows = []
            for row in value or []:
                if isinstance(row, dict) and (row.get("label") or "").strip() and (row.get("url") or "").strip():
                    rows.append({k: row.get(k) for k in ("label", "url", "open_in_new_tab", "column_name") if row.get(k) is not None})
            out[key] = rows
        else:
            out[key] = value
    return out


# //// Neoffice — a parameter whose choices are rows of the site (the forms it keeps) is read with them listed, so the
# //// assistant sees the names it may write instead of a bare option (2026-10-20, neoffice-maintenance#1593).
def _with_listed_choices(param: dict, catalogue) -> dict:
    if not param.get("choices_from"):
        return param
    listed = {key: value for key, value in param.items() if key != "choices_from"}
    listed["choices"] = [choice["value"] for choice in catalogue.choices_of(param)]
    return listed


def run_get_site_chrome(ctx, args: dict) -> str:
    import json

    from builder.hf_utils.chrome_api import get_chrome_settings
    from builder.site_ai import components as catalogue
    from builder.site_ai.nora.prompts import page_profile
    from builder.site_ai.nora.site_builder import available_includes

    profile = page_profile(ctx.workspace.page_id) or None
    settings = get_chrome_settings(profile)
    chrome = {k: settings.get(k) for k in CHROME_READ_FIELDS if k in settings}
    site_name = settings.get("logo_text") or ""
    # //// Neoffice — read from the catalogue (site_ai/components.py, 2026-09-15): the page types
    # //// are the ones the components declare themselves for, and each one is reported with the
    # //// parameters it takes, so the assistant can answer "what can I put on this page?".
    includes = {}
    for page_type in sorted({page for component in catalogue.catalogue() for page in component.pages}):
        offered = available_includes(page_type, "ecommerce" if page_type in ("accueil", "shop") else "vitrine", profile, site_name)
        if offered:
            includes[page_type] = [
                # //// Neoffice — the note too (2026-10-19): how to choose between its forms, what to never write beside it
                {"include": c.tag(), "label": c.label, "purpose": c.shows, "params": [_with_listed_choices(p, catalogue) for p in c.params], "note": c.note}
                for c in offered
            ]
    return json.dumps({"profile": profile or "main site", "chrome": chrome, "options": settings.get("_options", {}), "page_includes": includes}, ensure_ascii=False)


def run_update_site_chrome(ctx, args: dict) -> str:
    from builder.hf_utils.chrome_api import update_chrome_settings
    from builder.site_ai.nora.prompts import page_profile

    payload = chrome_payload((args or {}).get("settings") or {})
    if not payload:
        return "FAILED: nothing to change (only the fields listed by get_site_chrome are accepted)."
    profile = page_profile(ctx.workspace.page_id) or None
    try:
        update_chrome_settings(payload, profile)
    except Exception as e:
        frappe.log_error("update_site_chrome failed", frappe.get_traceback())
        return f"FAILED: {str(e)[:200]}"
    frappe.db.commit()
    try:
        ctx.events.emit("refetch", resources=["canvas"], after_commit=False)
    except Exception:
        pass
    return "DONE: " + ", ".join(sorted(payload)) + " updated on " + (f"profile '{profile}'" if profile else "the main site") + "; the header and footer of every page follow."


get_site_chrome = Tool(
    name="get_site_chrome",
    # //// Neoffice — the line of the chat's timeline, in the person's words
    label=("Reading the header and footer", "Read the header and footer"),
    side="server",
    handler=run_get_site_chrome,
    description=(
        "Read the site chrome of the open page's site: header layout and style, logo text, CTA button, search/user/"
        "wishlist/cart toggles, menu items, footer template, description, links, social links, newsletter, the "
        "opening-hours block, plus the shortcodes (Jinja includes) a page may embed, by page type. Call it before "
        "update_site_chrome, and whenever the user asks what the header, menu or footer contains."
    ),
    parameters={"type": "object", "properties": {}},
)

update_site_chrome = Tool(
    name="update_site_chrome",
    # //// Neoffice — the line of the chat's timeline, in the person's words
    label=("Updating the header and footer", "Updated the header and footer"),
    side="server",
    handler=run_update_site_chrome,
    description=(
        "Change the site chrome of the open page's site: pass ONLY the fields to change, with the names and option "
        "values get_site_chrome returned (menu_items and footer_links are full lists of {label, url}; the opening "
        "hours block is show_opening_hours 0/1 with opening_hours_display). The header and the footer of every page "
        "follow at once. Never build a header, menu or footer inside a page instead. Only when the user asks for the "
        "header, the menu, the footer, the call-to-action button, the logo text, the social links or the opening hours, "
        "or for the whole site: a request about THIS page (translate it, rewrite its text, change its colours, add a "
        "section) never calls it, the chrome is not part of the page."
    ),
    parameters={
        "type": "object",
        "properties": {
            "settings": {
                "type": "object",
                "description": "The chrome fields to change, e.g. {\"cta_text\": \"Devis gratuit\", \"cta_url\": \"/contact\", \"show_opening_hours\": 1, \"menu_items\": [{\"label\": \"Accueil\", \"url\": \"/\"}]}.",
                "additionalProperties": True,
            }
        },
        "required": ["settings"],
    },
)

def run_inspect_inspiration(ctx, args: dict) -> str:
    from builder.site_ai.nora.inspiration import clean_list, describe, gather
    from builder.site_ai.nora.site_builder import _page_model

    urls, images = clean_list((args or {}).get("urls")), clean_list((args or {}).get("images"))
    if not urls and not images:
        return "FAILED: give at least one public URL or one site file URL (/files/...)."
    try:
        found = gather(urls, images)
    except Exception as e:
        frappe.log_error("inspect_inspiration failed", frappe.get_traceback())
        return f"FAILED: the inspirations could not be read: {str(e)[:200]}"
    try:
        model = _page_model(ctx)
    except Exception:
        model = None
    return describe(found, model=model)


inspect_inspiration = Tool(
    name="inspect_inspiration",
    # //// Neoffice — the line of the chat's timeline, in the person's words
    label=("Looking at the inspiration", "Looked at the inspiration"),
    side="server",
    handler=run_inspect_inspiration,
    description=(
        "Look at the sites and pictures the user likes: each URL is screenshotted, each picture read for its "
        "dominant colours, and the vision model describes their palette, typography and layout. Call it when the "
        "user shares a link or an image as something they like (in the playbook or in a free conversation), "
        "then keep the same URLs and file paths for generate_site (inspiration_urls, inspiration_images)."
    ),
    parameters={
        "type": "object",
        "properties": {
            "urls": {"type": "array", "items": {"type": "string"}, "description": "Public http(s) URLs of sites the user likes, up to 3."},
            "images": {"type": "array", "items": {"type": "string"}, "description": "Site file URLs (/files/... or /private/files/...) of pictures the user likes, up to 3."},
        },
    },
)


# //// Neoffice — delete_site added (site_delete.py, 2026-11-18): a person asked to start again had their site emptied by hand
from builder.site_ai.nora.site_delete import delete_site

TOOLS = [generate_site, inspect_inspiration, get_site_chrome, update_site_chrome, delete_site]
