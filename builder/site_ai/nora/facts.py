# //// Neoffice — added file (no upstream equivalent): the facts a written page states that its
# //// brief never gave, found so that the page is written again without them.
"""Facts a page states that nobody gave.

A physiotherapy practice about to open, whose brief named its four services and nothing else,
came out with prices (CHF 120, 90 and 400), session lengths that differed from one page to the
next, an opening in "Octobre 2024", two years in the past, and a testimonial signed "Marie,
patiente" for a practice that had not seen a patient yet (2026-09-13). A visitor takes each for
true. The page brief forbids them (FACTS_RULE); what the model writes all the same is found
here: amounts of money, years, percentages, ratings and quantities with a unit (minutes, years,
sessions, clients...) whose number the brief does not contain, and a quotation signed by a name
the brief does not know. The page then goes back to the writer with these as issues.

Pure functions over the block tree and the page's data script."""

from __future__ import annotations

import re

FACTS_RULE = (
    "FACTS: state only what this brief gives (BRAND, POSITIONING, CATEGORIES, BUSINESS DATA). Never invent a price, "
    "a duration, a date or a year, a figure or a percentage, a rating, a testimonial or a review, a client, a partner, "
    "an award, or an insurance, legal or medical claim: a visitor takes each for true. "
    # //// Neoffice — nor how full or how sought after it is (2026-12-25): a page of an activity for children said its places « go fast on
    # //// Wednesdays and Saturdays », which nobody had said and which the visitor books on.
    "Never say either how full or how sought after the business is (places that go fast, the last ones, the busiest day, the most popular "
    "offer) unless the brief says it. A section that needs a fact "
    "the brief does not give is written without it (how to get a price, what a first visit covers) or left out. "
    "Never write a placeholder in brackets ([email address], [phone]): a detail the brief does not give is left "
    "out, and its label with it. Never write an e-mail address, a web address or a phone number that BUSINESS "
    "DATA does not give. "
    # //// Neoffice — never a person nobody named (2026-10-22): a team page of a practice that gave no team came out as cards
    # //// "Partenaire 1", "Partenaire 2" under a role ("Juriste"). A person is on a page only if the brief names them.
    "Never invent a person: no team member, founder, expert or author, and no numbered stand-in such as \"Partner 1\" "
    "or \"Team member 2\", unless the brief names them. A team or about section without named people speaks of the way "
    "the business works, never of faces."
)

TAG = re.compile(r"<[^>]+>")
NUMBER = re.compile(r"\d[\d'’.,]*")
MONEY = re.compile(
    r"(?:\b(?:CHF|SFr\.?|Fr\.|EUR|USD|GBP)|[€$£])\s?\d[\d'’.,]*"
    r"|\b\d[\d'’.,]*\s?(?:CHF\b|francs?\b|EUR\b|euros?\b|€|\$|£)"
    r"|\b\d+\.[-–]",
    re.I,
)
QUANTITY = re.compile(
    r"\b\d+(?:[.,]\d+)?\s?(?:min(?:utes?|uten)?|h|heures?|hours?|stunden?|ans|années?|years?|jahren?"
    r"|séances?|sessions?|sitzungen|jours?|days?|tagen?|semaines?|weeks?|wochen|mois|months?|monaten?"
    r"|clients?|clientes?|customers?|kunden|patients?|patientes?|patienten|projets?|projects?|projekten?"
    r"|avis|reviews?|bewertungen)\b",
    re.I,
)
PERCENT = re.compile(r"\b\d+(?:[.,]\d+)?\s?%")
RATING = re.compile(r"\b\d(?:[.,]\d)?\s?/\s?(?:5|10)\b")
YEAR = re.compile(r"\b(?:19|20)\d{2}\b")

# a quotation: its words in quotation marks, a blockquote, italic copy, or the quote icon beside it
QUOTE_MARKS = re.compile(r"^[«“\"„‹]|[»”\"›]$")
QUOTE_ICON = re.compile(r"data-lucide=[\"']?quote\b|lucide-quote\b")
# "Marie, patiente", "— Julien R., client", "Anna M. - Kundin": a name, then who they are
SIGNATURE = re.compile(r"^[—–-]?\s*([A-ZÀ-Ý][\w'’-]+(?:\s+[A-ZÀ-Ý][\w'’.-]*)?)\s*(?:,|—|–|\s-)\s*\w")
TITLES = ("h1", "h2", "h3")
TESTIMONIAL_KEY = re.compile(r"[\"'](?:quote|citation|t[ée]moignage|testimonial|review|avis)[\"']\s*:", re.I)
TESTIMONIAL_WORD = re.compile(r"t[ée]moign|testimonial|review|avis|bewertung", re.I)

STRING = re.compile(r'"((?:[^"\\\n]|\\.)*)"|\'((?:[^\'\\\n]|\\.)*)\'')
NOT_COPY = re.compile(r"^(?:/|https?:|#|var\(|data:)|\.(?:png|jpe?g|webp|gif|svg|avif)\b", re.I)

LABELS = {
    "price": "prices",
    "testimonial": "a testimonial",
    "year": "years",
    "figure": "percentages",
    "rating": "ratings",
    "quantity": "durations or quantities",
}
FIXES = {
    "price": "remove every amount: the brief gives no price; say how the price is given instead (on request, at the first appointment)",
    "testimonial": "remove the quotation and the section built around it: the brief gives no testimonial",
    "year": "remove the year, or use the one the brief gives; a month it names without a year is the next one to come",
    "figure": "remove the percentage, or write the sentence without it",
    "rating": "remove the rating",
    "quantity": "remove the number, or write the sentence without it",
}


def today_line(today: str) -> str:
    """The date the page is written on: the model's own calendar stops years earlier, and an opening
    "in October" came out as October 2024 (2026-09-13)."""
    return f"TODAY: {today}. A month the brief names without its year is the next one to come."


def _norm(number: str) -> str:
    return re.sub(r"[’'.,]", "", number).lstrip("0")


def _first_number(text: str) -> str:
    match = NUMBER.search(text)
    return _norm(match.group(0)) if match else ""


def _children(block: dict) -> list[dict]:
    return [child for child in block.get("children") or [] if isinstance(child, dict)]


def _plain(block: dict) -> str:
    """The text a block shows, its children's included, without markup or template code."""
    parts = []
    html = block.get("innerHTML")
    if isinstance(html, str) and "{%" not in html and "{{" not in html and not html.lstrip().startswith("<svg"):
        parts.append(TAG.sub(" ", html))
    parts += [_plain(child) for child in _children(block)]
    return " ".join(" ".join(parts).split())


def _copy(blocks: list):
    """Each text of the page, one block at a time (template code and icons left out)."""
    stack = [b for b in blocks if isinstance(b, dict)]
    while stack:
        block = stack.pop()
        html = block.get("innerHTML")
        if isinstance(html, str) and html.strip() and "{%" not in html and "{{" not in html and not html.lstrip().startswith("<svg"):
            yield " ".join(TAG.sub(" ", html).split())
        stack.extend(_children(block))


def _script_copy(script: str):
    """The strings of the data script that are copy, not a path, an address or an image."""
    for match in STRING.finditer(script or ""):
        value = match.group(1) if match.group(1) is not None else match.group(2)
        if value and not NOT_COPY.search(value.strip()):
            yield value


def _is_quotation(block: dict, text: str) -> bool:
    if (block.get("element") or "").lower() == "blockquote":
        return True
    if QUOTE_ICON.search(str(block.get("innerHTML") or "")):
        return True
    if len(text) < 50:
        return False
    italic = str((block.get("baseStyles") or {}).get("fontStyle") or "").lower() == "italic"
    return italic or bool(QUOTE_MARKS.search(text))


def _signed_quotations(blocks: list, known: str) -> list[str]:
    """The signatures under a quotation that name someone the brief does not know."""
    found: list[str] = []

    def visit(children: list[dict]) -> None:
        texts = [(child, _plain(child)) for child in children]
        if any(_is_quotation(child, text) for child, text in texts):
            for child, text in texts:
                if (child.get("element") or "").lower() in TITLES or not 0 < len(text) <= 60:
                    continue
                match = SIGNATURE.match(text)
                if match and match.group(1).lower() not in known:
                    found.append(text)
        for child in children:
            visit(_children(child))

    visit([b for b in blocks if isinstance(b, dict)])
    return found


def invented_facts(blocks: list, data_script: str, known: str, today: str = "") -> list[dict]:
    """The facts of a written page that its brief (`known`: everything the writer was given about
    the business) does not contain, as [{"kind", "text"}]: prices, durations and quantities,
    percentages, ratings, years (the current and the next one pass: an opening "in October"),
    and a quotation signed by a name the brief does not know."""
    numbers = {_norm(n) for n in NUMBER.findall(known or "")}
    year = int(str(today)[:4]) if str(today)[:4].isdigit() else None
    this_year = {str(year), str(year + 1)} if year else set()
    found: list[dict] = []
    seen: set[tuple[str, str]] = set()

    def add(kind: str, text: str) -> None:
        key = (kind, text.lower())
        if key not in seen:
            seen.add(key)
            found.append({"kind": kind, "text": text})

    for text in [*_copy(blocks), *_script_copy(data_script)]:
        rest = text
        for kind, pattern in (("price", MONEY), ("quantity", QUANTITY), ("figure", PERCENT), ("rating", RATING)):
            for match in pattern.finditer(rest):
                if _first_number(match.group(0)) not in numbers:
                    add(kind, match.group(0).strip())
            # a year inside an amount is the amount's: blanked before the years are read
            rest = pattern.sub(" ", rest)
        for match in YEAR.finditer(rest):
            if match.group(0) not in numbers and match.group(0) not in this_year:
                add("year", " ".join(rest[max(0, match.start() - 12) : match.end()].split()[-2:]))
    lowered = (known or "").lower()
    for signature in _signed_quotations(blocks, lowered):
        add("testimonial", signature)
    if TESTIMONIAL_KEY.search(data_script or "") and not TESTIMONIAL_WORD.search(known or ""):
        add("testimonial", "the testimonials of the page's data")
    return found


def facts_issues(found: list[dict]) -> list[dict]:
    """The facts found, as the issues a revision pass is given (visual_check.revision_instructions)."""
    issues = []
    for kind in ("price", "testimonial", "year", "figure", "rating", "quantity"):
        texts = [f["text"] for f in found if f["kind"] == kind]
        if texts:
            issues.append({
                "severity": "high",
                "area": "facts",
                "problem": f"{LABELS[kind]} the brief does not give: " + ", ".join(f"'{t}'" for t in texts[:8]),
                "fix": FIXES[kind],
            })
    return issues


def known_text(site: dict, contact_prompt: str = "") -> str:
    """Everything the page writer was given about the business: what a page may state."""
    # //// Neoffice — the words of the replaced pages the client kept are what the client says too (page_texts, #2624): their prices,
    # //// years and people are not invented facts, and the pass would have taken them out
    parts = [site.get("site_name"), site.get("activity"), site.get("differentiators"), " ".join(site.get("categories") or []), " ".join(site.get("brands") or []), contact_prompt, site.get("client_words")]
    return " ".join(str(part) for part in parts if part)


# //// Neoffice — a bracketed placeholder never reaches a visitor (2026-09-14). With no e-mail and no
# //// website in its business data, a contact page printed "[email address]" and "[website]" under
# //// their labels, and the build published it.
PLACEHOLDER = re.compile(r"\[\s*[^\W\d_][^\[\]<>{}|]{0,40}?\s*\]")
SEPARATOR = r"\s*(?:[·|•,–—-]\s*)?"
LABEL_ELEMENTS = {"p", "span", "div", "small", "strong", "label", "dt", "h4", "h5", "h6"}


def _text_of(block: dict) -> str:
    return " ".join(TAG.sub(" ", str(block.get("innerHTML") or "")).split())


def _is_label(block: dict) -> bool:
    """A short caption naming the detail that follows ("EMAIL", "Website:")."""
    text = _text_of(block)
    return (
        str(block.get("element") or "").lower() in LABEL_ELEMENTS
        and 0 < len(text) <= 24
        and len(text.split()) <= 3
        and not PLACEHOLDER.search(text)
        and not any(isinstance(c, dict) and _text_of(c) for c in block.get("children") or [])
    )


# //// Neoffice — a sentence that held a placeholder goes whole (2026-09-18). Cutting the
# //// placeholder alone published "Payments are processed by" on a privacy page, and the reviewer
# //// read it exactly as it was: a sentence trailing off. A sentence carrying a placeholder is
# //// there to carry the value that was missing; without it there is nothing left to say. A line
# //// with no sentence at all — "Atelier Nord Sàrl · [website] · Lausanne" — is a list, not a
# //// sentence, and there only the placeholder and its separator go.
TERMINATOR = re.compile(r"[.!?…]")
SENTENCE_SPLIT = re.compile(r"(?<=[.!?…])(?=\s)")


def _cut(html: str) -> str:
    """The placeholder cut out of a longer text: the whole sentence when it was written as one,
    the placeholder and the separator that tied it to the rest when the line is a list."""
    out = []
    for piece in re.split(r"(<[^>]+>)", html):
        if piece.startswith("<") or not PLACEHOLDER.search(piece):
            out.append(piece)
            continue
        if TERMINATOR.search(piece):
            out.append("".join(s for s in SENTENCE_SPLIT.split(piece) if not PLACEHOLDER.search(s)))
            continue
        cut = re.sub(SEPARATOR + PLACEHOLDER.pattern, "", piece)
        out.append(re.sub(PLACEHOLDER.pattern + SEPARATOR, "", cut))
    return "".join(out).strip()


def drop_placeholders(blocks: list) -> list[str]:
    """Takes the bracketed placeholders out of a written page. A block that shows nothing else goes,
    with the short label just before it, and a wrapper they leave empty goes too; inside a longer
    text the placeholder alone is cut. Jinja and bound text are left alone. Returns one line per
    edit."""
    edits: list[str] = []

    def clean(parent: dict) -> bool:
        """Cleans the children of `parent`; True when it had some and has none left."""
        kids = parent.get("children")
        if not isinstance(kids, list) or not kids:
            return False
        kept: list = []
        for child in kids:
            if not isinstance(child, dict):
                kept.append(child)
                continue
            html = str(child.get("innerHTML") or "")
            if html and "{%" not in html and "{{" not in html and PLACEHOLDER.search(html):
                text = _text_of(child)
                if PLACEHOLDER.fullmatch(text):
                    if kept and isinstance(kept[-1], dict) and _is_label(kept[-1]):
                        edits.append(f"label '{_text_of(kept.pop())}' dropped with its placeholder")
                    edits.append(f"'{text}' dropped")
                    continue
                child["innerHTML"] = _cut(html)
                # //// Neoffice — nothing left to show (2026-09-18): a block whose only sentence
                # //// held the placeholder goes the way a bare placeholder does, label included.
                if not _text_of(child):
                    if kept and isinstance(kept[-1], dict) and _is_label(kept[-1]):
                        edits.append(f"label '{_text_of(kept.pop())}' dropped with its placeholder")
                    edits.append(f"'{text[:48]}' dropped with the sentence that held its placeholder")
                    continue
                edits.append(f"placeholder cut from '{text[:48]}'")
            if clean(child) and not _text_of(child):
                edits.append("wrapper left empty dropped")
                continue
            kept.append(child)
        parent["children"] = kept
        return not kept

    for block in blocks or []:
        if isinstance(block, dict):
            clean(block)
    return edits


# //// Neoffice — a contact detail comes from the business data or does not appear (2026-09-14). Told to
# //// leave out a detail it did not have, the model wrote a plausible one instead: a consumer site's contact
# //// page showed an e-mail address and a website that do not exist, under the real phone number.
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
WEB = re.compile(
    r"\b(?:https?://)?(?:www\.)?[a-z0-9][a-z0-9-]*(?:\.[a-z0-9-]+)*\.(?:ch|com|net|org|io|swiss|shop|store|fr|de|it|eu|co|info|biz)\b(?:/[^\s<\"']*)?",
    re.I,
)
PHONE = re.compile(r"(?:\+|\b00)\d[\d\s().-]{7,}\d")


def _host(address: str) -> str:
    return re.sub(r"^(?:https?://)?(?:www\.)?", "", address.lower()).split("/", 1)[0]


def _digits(number: str) -> str:
    return re.sub(r"\D", "", number)[-9:]


def invented_contacts(text: str, known: str) -> list[str]:
    """The e-mail addresses, web addresses and phone numbers of `text` that `known` (what the brief
    and the business data give) does not contain."""
    emails = {e.lower() for e in EMAIL.findall(known or "")}
    hosts = {_host(w) for w in WEB.findall(known or "")} | {e.split("@", 1)[1] for e in emails}
    phones = {_digits(p) for p in PHONE.findall(known or "")}
    found: list[str] = []
    for email in EMAIL.findall(text or ""):
        if email.lower() not in emails:
            found.append(email)
    rest = EMAIL.sub(" ", text or "")
    for web in WEB.findall(rest):
        if _host(web) not in hosts:
            found.append(web)
    for phone in PHONE.findall(rest):
        if _digits(phone) not in phones:
            found.append(phone)
    return found


def drop_invented_contacts(blocks: list, known: str) -> list[str]:
    """Takes out of a written page the contact details the brief does not give. A block that shows
    nothing else goes, with the short label just before it; inside a longer text the detail is cut,
    with its link. Jinja and bound text are left alone. Returns one line per edit."""
    edits: list[str] = []

    def clean(parent: dict) -> bool:
        kids = parent.get("children")
        if not isinstance(kids, list) or not kids:
            return False
        kept: list = []
        for child in kids:
            if not isinstance(child, dict):
                kept.append(child)
                continue
            html = str(child.get("innerHTML") or "")
            if html and "{%" not in html and "{{" not in html:
                text = _text_of(child)
                invented = invented_contacts(text, known)
                if invented:
                    rest = text
                    for item in invented:
                        rest = rest.replace(item, " ")
                    if len(re.sub(r"[\W_]+", "", rest)) < 3:
                        if kept and isinstance(kept[-1], dict) and _is_label(kept[-1]):
                            edits.append(f"label '{_text_of(kept.pop())}' dropped with its contact")
                        edits.append(f"'{text[:48]}' dropped: not in the business data")
                        continue
                    for item in invented:
                        html = re.sub(r"<a\b[^>]*>[^<]*" + re.escape(item) + r"[^<]*</a>", "", html)
                        html = re.sub(SEPARATOR + re.escape(item), "", html).replace(item, "")
                    child["innerHTML"] = html.strip()
                    edits.append(f"{', '.join(invented)} cut: not in the business data")
            if clean(child) and not _text_of(child):
                edits.append("wrapper left empty dropped")
                continue
            kept.append(child)
        parent["children"] = kept
        return not kept

    for block in blocks or []:
        if isinstance(block, dict):
            clean(block)
    return edits

# //// Neoffice — added 2026-09-18: a local picture that does not exist is not a picture.
# //// Shown nine brand names and a folder of files called marque-<brand>.jpg, the writer filled
# //// the gap by inventing the one it lacked: <img src="/files/marque-west_snowboards.jpg"> for a
# //// file nobody ever uploaded. It reached the published home as a broken frame, the gate saw it
# //// (broken-image), and the only thing that could repair it was another model call. A path that
# //// resolves to nothing is checked here instead, before the page is written.
IMG_SRC = re.compile(r'<img\b[^>]*\bsrc="([^"]+)"[^>]*>', re.I)
LOCAL_FILE = re.compile(r"^/(?:files|private/files)/")


def _file_is_there(url: str) -> bool:
    """Whether a /files path resolves on this site. Anything not local is left alone."""
    if not LOCAL_FILE.match(url or ""):
        return True
    clean = (url or "").split("?")[0]
    try:
        import os

        import frappe

        if frappe.db.exists("File", {"file_url": clean}):
            return True
        if clean.startswith("/files/"):
            return os.path.exists(frappe.get_site_path("public", "files", clean[len("/files/"):]))
        return os.path.exists(frappe.get_site_path("private", "files", clean[len("/private/files/"):]))
    except Exception:
        # unknowable here: never drop a picture on a doubt
        return True


def drop_missing_pictures(blocks: list) -> list[str]:
    """Takes out every <img> whose local file is not there, and the wrapper it leaves empty.
    Returns one line per edit."""
    edits: list[str] = []

    def clean(parent: dict) -> None:
        kids = parent.get("children")
        if not isinstance(kids, list) or not kids:
            return
        kept: list = []
        for child in kids:
            if not isinstance(child, dict):
                kept.append(child)
                continue
            src = ((child.get("attributes") or {}).get("src") or "").strip()
            if str(child.get("element") or "").lower() == "img" and src and not _file_is_there(src):
                edits.append(f"picture dropped, no such file: {src[:70]}")
                continue
            html = child.get("innerHTML")
            if isinstance(html, str) and "<img" in html:
                missing = [u for u in IMG_SRC.findall(html) if not _file_is_there(u)]
                for url in missing:
                    html = IMG_SRC.sub(lambda m: "" if m.group(1) == url else m.group(0), html)
                    edits.append(f"picture dropped, no such file: {url[:70]}")
                if missing:
                    child["innerHTML"] = html
            clean(child)
            kept.append(child)
        parent["children"] = kept

    for block in blocks or []:
        if isinstance(block, dict):
            clean(block)
    return edits

# //// Neoffice — added 2026-09-18: a name the business gave is spelled the way the business gave
# //// it. Handed the exact list of the nine brands it distributes, a writer published one of them
# //// with a single letter changed — on a partner's name, in the section that exists to name them.
# //// A near miss of a given name is a typo, not a choice.
WORD = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ][\wÀ-ÖØ-öø-ÿ'’-]*")


def _distance(a: str, b: str, ceiling: int = 3) -> int:
    """Levenshtein, stopped at `ceiling`: past it the two words are not the same name."""
    if abs(len(a) - len(b)) > ceiling:
        return ceiling + 1
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (ca != cb)))
        if min(current) > ceiling:
            return ceiling + 1
        previous = current
    return previous[-1]


def _protected(chunk: str, given: list[str]) -> list[tuple[int, int]]:
    """Where the chunk already spells a given name exactly. Nothing inside is a misspelling.

    //// Neoffice — 2026-09-18, found on a client site the same hour the rule shipped: the brands
    included a two-word name whose SECOND word was also a category on its own, one letter apart in
    the plural. The one-word category rewrote the inside of the brand, and five published pages
    lost a partner's name. A span inside a name that is already right is never a near miss."""
    spans = []
    for name in sorted(given, key=len, reverse=True):
        for found in re.finditer(re.escape(name), chunk, re.I):
            spans.append((found.start(), found.end()))
    return spans


def _respell(chunk: str, given: list[str], lowered: set[str], edits: list[str]) -> str:
    """One text chunk, with every near miss of a given name put right."""
    tokens = list(WORD.finditer(chunk))
    if not tokens:
        return chunk
    safe = _protected(chunk, given)
    plurals = {f"{n}s" for n in lowered} | {f"{n}es" for n in lowered}
    swaps = []
    taken: set[int] = set()
    for name in given:
        count = len(name.split())
        # a short name is a typo only one letter away; a long one may be two
        limit = 1 if len(name) < 8 else 2
        for i in range(len(tokens) - count + 1):
            if taken & set(range(i, i + count)):
                continue
            start, end = tokens[i].start(), tokens[i + count - 1].end()
            if any(a <= start and end <= b for a, b in safe):
                continue
            found = chunk[start:end]
            if not found[:1].isupper() or found == name:
                continue
            low = found.lower()
            if low == name.lower() or low in lowered:
                continue
            # //// Neoffice — a plural is not a typo: a page naming the category in the plural is
            # //// writing French, not misspelling the business's word (2026-09-18)
            if low in plurals:
                continue
            if _distance(low, name.lower(), limit) > limit:
                continue
            swaps.append((start, end, name, found))
            taken.update(range(i, i + count))
    for start, end, name, found in sorted(swaps, reverse=True):
        chunk = chunk[:start] + name + chunk[end:]
        edits.append(f"'{found}' spelled as the business gave it: '{name}'")
    return chunk


def spell_names_as_given(blocks: list, names: list[str]) -> list[str]:
    """Puts every near miss of a name the business gave (its brands, its categories) back to the
    spelling it was given, in the copy only — never inside a tag. Returns one line per edit."""
    given = [n.strip() for n in dict.fromkeys(names or []) if len(n.strip()) >= 4]
    if not given:
        return []
    lowered = {n.lower() for n in given}
    edits: list[str] = []

    def walk(block) -> None:
        if not isinstance(block, dict):
            return
        html = block.get("innerHTML")
        if isinstance(html, str) and html and "{%" not in html and "{{" not in html:
            pieces = re.split(r"(<[^>]+>)", html)
            rebuilt = [p if p.startswith("<") else _respell(p, given, lowered, edits) for p in pieces]
            joined = "".join(rebuilt)
            if joined != html:
                block["innerHTML"] = joined
        for child in block.get("children") or []:
            walk(child)

    for block in blocks or []:
        walk(block)
    return edits


# //// Neoffice — a person nobody named is not published (2026-10-22). A practice that gave no team got a team page of cards
# //// "Partenaire 1", "Partenaire 2", each under a role: stand-ins a visitor reads as a firm that does not know its own people.
STAND_IN_PERSON = re.compile(
    r"^(?:(?:team|staff)\s+member|member|partner|associate|employee|colleague|expert|specialist|lawyer|consultant|"
    r"membre|partenaire|associ[ée]e?|collaborat(?:eur|rice)|employ[ée]e?|expert(?:e)?|sp[ée]cialiste|avocat(?:e)?|juriste|conseill(?:er|[èe]re)|"
    r"mitarbeiter(?:in)?|teammitglied|partner(?:in)?|kolleg(?:e|in)|berater(?:in)?|"
    r"collaborat(?:ore|rice)|membro|socio|dipendente|esperto|consulente)"
    r"\s*(?:n[°o.]?\s*)?#?\d{1,2}$"
    r"|^(?:pr[ée]nom\s+nom|nom\s+pr[ée]nom|first\s*name\s+last\s*name|full\s+name|name\s+surname|vorname\s+nachname|nome\s+cognome"
    r"|nom\s+du\s+(?:membre|collaborateur|associ[ée])|name\s+of\s+(?:the\s+)?(?:member|partner))$",
    re.I,
)


def _stand_ins(block: dict) -> int:
    own = 1 if STAND_IN_PERSON.match(_text_of(block)) else 0
    return own + sum(_stand_ins(c) for c in block.get("children") or [] if isinstance(c, dict))


def _hollow(section: dict) -> bool:
    """A section that lost its cards: what is left is a heading and a line, no picture, no list."""
    texts, pictures = 0, 0
    stack = [section]
    while stack:
        node = stack.pop()
        if str(node.get("element") or "").lower() == "img":
            pictures += 1
        if _text_of(node) and not any(isinstance(c, dict) and _text_of(c) for c in node.get("children") or []):
            texts += 1
        stack.extend(c for c in node.get("children") or [] if isinstance(c, dict))
    return pictures == 0 and texts <= 3


def drop_unnamed_people(blocks: list) -> list[str]:
    """Takes the stand-in people ("Partenaire 1", "Team member 2", "Prénom Nom") out of a written page: the card that shows one goes,
    and a section left with only its heading goes with it. A lone stand-in line goes alone. Returns one line per edit."""
    edits: list[str] = []

    def strip(parent: dict) -> int:
        """Removes the stand-in cards below `parent`; the number of children it removed."""
        kids = [c for c in parent.get("children") or [] if isinstance(c, dict)]
        hit = [c for c in kids if _stand_ins(c)]
        removed = 0
        if len(hit) >= 2 and all(_stand_ins(c) == 1 for c in hit):
            keep = [c for c in parent.get("children") or [] if not (isinstance(c, dict) and c in hit)]
            parent["children"] = keep
            edits.append(f"{len(hit)} stand-in people dropped ('{_text_of(_first_stand_in(hit[0]))[:30]}')")
            return len(hit)
        for child in hit:
            if STAND_IN_PERSON.match(_text_of(child)):
                parent["children"] = [c for c in parent.get("children") or [] if c is not child]
                edits.append(f"stand-in '{_text_of(child)[:30]}' dropped")
                removed += 1
            else:
                removed += strip(child)
        return removed

    def _first_stand_in(block: dict) -> dict:
        if STAND_IN_PERSON.match(_text_of(block)):
            return block
        for c in block.get("children") or []:
            if isinstance(c, dict) and _stand_ins(c):
                return _first_stand_in(c)
        return block

    for root in blocks or []:
        if not isinstance(root, dict):
            continue
        for section in list(root.get("children") or []):
            if isinstance(section, dict) and _stand_ins(section):
                # the section itself may be a single card (no grid), or hold the cards below its container
                # a section that lost its CARDS and kept only its heading goes; a lone stand-in line leaves the section as it is
                if strip(section) >= 2 and _hollow(section):
                    root["children"] = [c for c in root.get("children") or [] if c is not section]
                    edits.append("section left with no person dropped")
    return edits


# //// Neoffice — a person the brief does not name is not published, even with a believable name (2026-10-23). Told never to invent a person,
# //// the writer of a German site's "Über uns" still gave a family of three: "Hans Lindenhof, Inhaber", "Anna Lindenhof, Planerin", a bio each
# //// (the brief said "a family business, third generation" and named nobody). The cards were a repeated template, their names in the page's
# //// data. A visitor reads each as true. A card, or a row of the data, whose name is a forename and a surname the brief does not contain,
# //// inside a section about the team, goes, with the section when it has nothing else.
TEAM_CONTEXT = re.compile(
    r"\b(?:team|[eé]quipe|famille|familie|famiglia|mitarbeit\w*|inhaber\w*|gr[uü]nder\w*|fondat\w*|fondator\w*|collaborat\w*|squadra|staff|personen|menschen|persone)\b",
    re.I,
)
PERSON_NAME = re.compile(
    r"^(?:(?:Dr|Prof|Me|Maître|Herr|Frau|Dott|Mag|Dipl)\.?\s+)?[A-ZÀ-ÖØ-Þ][^\W\d_]{1,}(?:\s+(?:de|von|van|di|da|du|del|della|le|la)\s+|\s+)[A-ZÀ-ÖØ-Þ][^\W\d_'’-]{1,}(?:[-'’][A-ZÀ-ÖØ-Þ][^\W\d_]+)?(?:\s+[A-ZÀ-ÖØ-Þ][^\W\d_]{1,})?$"
)
NAME_HEADINGS = {"h3", "h4", "h5"}
TITLE_WORDS = {"herr", "frau", "prof", "dott", "dipl", "maître", "von", "van", "del", "della", "dr"}


def _names_nobody_known(text: str, known: str) -> bool:
    """Whether a text reads as a person's name that the brief does not contain: two or three capitalised words, one of them absent from `known`."""
    text = " ".join(str(text or "").split())
    if not PERSON_NAME.match(text) or any(ch.isdigit() for ch in text):
        return False
    lowered = (known or "").lower()
    if text.lower() in lowered:
        return False
    tokens = [t for t in re.split(r"[\s.]+", text) if len(t) >= 3 and t.lower() not in TITLE_WORDS]
    return any(t.lower() not in lowered for t in tokens)


def _flat(node: dict) -> list[dict]:
    found, todo = [], [node]
    while todo:
        n = todo.pop()
        found.append(n)
        todo.extend(c for c in n.get("children") or [] if isinstance(c, dict))
    return found


def _tree(blocks: list):
    """(parent of every block by id, the roots' ids) of a block tree."""
    parent: dict[int, dict] = {}
    stack = [b for b in blocks or [] if isinstance(b, dict)]
    roots = {id(b) for b in stack}
    while stack:
        node = stack.pop()
        for child in node.get("children") or []:
            if isinstance(child, dict):
                parent[id(child)] = node
                stack.append(child)
    return parent, roots


def _team_context(section: dict, skip: set) -> bool:
    """Whether the heading, the label or the short lines of a section (outside the cards) speak of a team."""
    stack = [section]
    while stack:
        node = stack.pop()
        if id(node) in skip:
            continue
        element = str(node.get("element") or "").lower()
        text = _text_of(node)
        if text and (element in ("h1", "h2") or (element in ("p", "span", "div") and len(text) <= 40 and not node.get("children"))) and TEAM_CONTEXT.search(text):
            return True
        stack.extend(c for c in node.get("children") or [] if isinstance(c, dict))
    return False


def _team_section(card: dict, parent: dict, roots: set, skip: set) -> dict | None:
    """The lowest ancestor of a card, below the page's root, that speaks of a team."""
    node = card
    while id(node) in parent and id(parent[id(node)]) not in roots:
        node = parent[id(node)]
        if _team_context(node, skip):
            return node
    return None


def _blank(node: dict) -> bool:
    """A block that shows nothing: no words and no picture anywhere below it."""
    return not any(_text_of(n) or str(n.get("element") or "").lower() in ("img", "video", "picture") for n in _flat(node))


def _drop_card(card: dict, section: dict, parent: dict, edits: list[str], label: str) -> None:
    """Takes a card out of its holder, the wrappers it leaves empty, and the section left with only its heading (and the shells around it)."""

    def remove(node: dict) -> dict | None:
        up = parent.get(id(node))
        if up is None or not any(node is c for c in up.get("children") or []):
            return None
        up["children"] = [c for c in up["children"] if c is not node]
        return up

    holder = remove(card)
    if holder is None:
        return
    edits.append(f"person '{label}' dropped (the brief names nobody)")
    node = holder
    while id(node) in parent and _blank(node):
        up = remove(node)
        if up is None:
            break
        node = up
    if id(section) in parent and any(section is n for n in _flat(parent[id(section)])) and _hollow(section):
        up = remove(section)
        if up is not None:
            edits.append("section left with no person dropped")
            while id(up) in parent and _blank(up):
                above = remove(up)
                if above is None:
                    break
                up = above


def drop_invented_people(blocks: list, known: str) -> list[str]:
    """Takes out the cards of people the brief does not name, in the sections about a team: the card (the person's picture, name, role and
    words), the wrappers it leaves empty and the section left with only its heading. A name the brief contains stays. Returns one line per
    edit. The cards of a repeated template are read from the data: drop_invented_people_rows."""
    edits: list[str] = []
    parent, roots = _tree(blocks)
    order = [n for b in blocks or [] if isinstance(b, dict) for n in _flat(b)]

    def names_below(node: dict) -> list[dict]:
        """The headings below a block that read as a person's name, the brief's own people included (a card never takes a neighbour with it)."""
        return [n for n in _flat(node) if str(n.get("element") or "").lower() in NAME_HEADINGS and PERSON_NAME.match(_text_of(n))]

    people = [n for n in order if str(n.get("element") or "").lower() in NAME_HEADINGS and _names_nobody_known(_text_of(n), known)]
    # the card of a name: the highest ancestor that holds this name alone and no page or section title
    cards: list[dict] = []
    for heading in people:
        card = heading
        while id(card) in parent and id(parent[id(card)]) not in roots:
            up = parent[id(card)]
            if len(names_below(up)) != 1 or any(str(n.get("element") or "").lower() in ("h1", "h2") for n in _flat(up)):
                break
            card = up
        if not any(card is other for other in cards):
            cards.append(card)
    skip = {id(n) for card in cards for n in _flat(card)}
    for card in cards:
        section = _team_section(card, parent, roots, skip)
        if section is not None:
            _drop_card(card, section, parent, edits, _first_name(card))
    return edits


def _first_name(card: dict) -> str:
    for n in _flat(card):
        if str(n.get("element") or "").lower() in NAME_HEADINGS and _text_of(n):
            return _text_of(n)[:40]
    return _text_of(card)[:40]


def _name_field(repeater: dict) -> str:
    """The data field the heading of a repeated card shows."""
    for template in repeater.get("children") or []:
        for n in _flat(template):
            if str(n.get("element") or "").lower() in NAME_HEADINGS:
                for d in n.get("dynamicValues") or []:
                    if isinstance(d, dict) and d.get("property") == "innerHTML" and d.get("key"):
                        return str(d["key"])
    return ""


def drop_invented_people_rows(blocks: list, data_script: str, known: str) -> tuple[list[str], str]:
    """The same for the cards of a repeated template, whose names are rows of the page's data (`data.team = [{"name": ...}]`): the rows
    that name nobody the brief knows go from the data; when none is left the repeated block goes, and its section when it has nothing else.
    Returns the edits and the data script."""
    import json

    edits: list[str] = []
    parent, roots = _tree(blocks)
    for block in [n for b in blocks or [] if isinstance(b, dict) for n in _flat(b)]:
        key = ((block.get("dataKey") or {}).get("key") or "") if block.get("isRepeaterBlock") else ""
        field = _name_field(block) if key else ""
        match = re.search(r"^(\s*data\." + re.escape(key) + r"\s*=\s*)(\[.*\])(\s*;?\s*)$", data_script or "", re.M) if field else None
        if not match:
            continue
        try:
            rows = json.loads(match.group(2))
        except ValueError:
            continue
        if not rows or not all(isinstance(r, dict) for r in rows):
            continue
        invented = [r for r in rows if _names_nobody_known(r.get(field), known)]
        if not invented:
            continue
        section = _team_section(block, parent, roots, {id(n) for n in _flat(block)})
        if section is None:
            continue
        kept = [r for r in rows if r not in invented]
        if kept:
            data_script = data_script[: match.start(2)] + json.dumps(kept, ensure_ascii=False) + data_script[match.end(2) :]
            edits += [f"person '{str(r.get(field))[:40]}' dropped from the data (the brief names nobody)" for r in invented]
        else:
            _drop_card(block, section, parent, edits, str(invented[0].get(field))[:40])
            edits += [f"person '{str(r.get(field))[:40]}' dropped from the data" for r in invented[1:]]
    return edits, data_script
