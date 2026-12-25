# //// Neoffice — added file (no upstream equivalent): the layout passes a written page goes through.
"""Layout a page can live with.

The page writer lays sections on a 12-column grid and places each child by a span
(`gridColumn: 1 / -1` for a heading, `span 4` for a card). A child it forgets to place
takes ONE of the twelve columns: on the B2B regeneration (2026-09-08) the cards wrapper
of every section rendered as a 110 px column with the cards stacked inside, on the
desktop and in the editor alike, and a revision pass did not catch it. Placing the
forgotten child across the row is what the author meant.

Pure functions over the block tree."""

import copy
import itertools
import math
import re
import unicodedata
import uuid

STYLE_KEYS = ("baseStyles", "tabletStyles")
WIDE_GRID = re.compile(r"repeat\(\s*(\d+)\s*,")
MIN_COLUMNS = 6
PLACEMENT_KEYS = ("gridColumn", "gridColumnStart", "gridColumnEnd", "gridArea")


def _walk(blocks: list):
    stack = list(blocks or [])
    while stack:
        block = stack.pop()
        if not isinstance(block, dict):
            continue
        yield block
        stack.extend(block.get("children") or [])


def _columns(styles: dict) -> int:
    if (styles or {}).get("display") != "grid":
        return 0
    m = WIDE_GRID.search(str(styles.get("gridTemplateColumns") or ""))
    return int(m.group(1)) if m else 0


def _placed(child: dict) -> bool:
    return any(key in (child.get("baseStyles") or {}) for key in PLACEMENT_KEYS)


def place_orphans(blocks: list) -> int:
    """Give a full-row span to every unplaced child of a wide grid when the unplaced
    children are too few to be a row of single-column items. Returns the edit count."""
    edits = 0
    for block in _walk(blocks):
        columns = _columns(block.get("baseStyles") or {})
        if columns < MIN_COLUMNS:
            continue
        children = [c for c in (block.get("children") or []) if isinstance(c, dict)]
        unplaced = [c for c in children if not _placed(c)]
        if not unplaced or len(unplaced) > columns // 2:
            continue
        for child in unplaced:
            child.setdefault("baseStyles", {})["gridColumn"] = "1 / -1"
            edits += 1
    return edits


def _extent(value) -> tuple | None:
    """What a `gridColumn` value asks of the grid, as (first column or None when auto-placed, last
    column it needs, columns spanned or None when it runs to the last line). None for a value that
    cannot be read."""
    text = str(value or "").strip().lower()
    m = re.fullmatch(r"span\s+(\d+)", text)
    if m:
        n = int(m.group(1))
        return (None, n, n) if n else None
    m = re.fullmatch(r"(\d+)\s*(?:/\s*(span\s+\d+|-?\d+))?", text)
    if not m or int(m.group(1)) < 1:
        return None
    first, end = int(m.group(1)), m.group(2)
    if end is None:
        return first, first, 1
    if end.startswith("span"):
        n = int(end.split()[1])
        return (first, first + n - 1, n) if n else None
    line = int(end)
    if line < 0:
        return first, first, None
    return (first, line - 1, line - first) if line > first else None


def fit_grid_placements(blocks: list) -> int:
    """A grid whose children are placed by spans beyond its columns overflows the screen. The small
    model wrote `repeat(2, ...)` for the two halves of a section and placed them `1 / span 6` and
    `7 / span 6` (the 12-column vocabulary of the brief): the second half opened an implicit column
    past the edge, and on the phone, where only the parent was told to use one column, both did
    (2026-10-19, three pages of fourteen refused at 375 px).
    - A plain `repeat(N, ...)` template narrower than the placements becomes the twelve columns
      they were written for (more if they ask for more).
    - A screen whose template has fewer columns than the layout (the phone's `1fr`) puts every child
      that asks for columns it does not have on a span that fits: its share of the row, one column
      at least, the whole row for a full-width child.
    A repeater is left alone (its template child is cloned, never placed). Returns the edit count."""
    edits = 0
    for block in _walk(blocks):
        styles = block.get("baseStyles") or {}
        template = str(styles.get("gridTemplateColumns") or "")
        kids = [c for c in block.get("children") or [] if isinstance(c, dict)]
        if styles.get("display") != "grid" or not kids or _is_repeater(block) or "auto-" in template:
            continue
        columns = _tracks(template)
        if not columns:
            continue
        needs = [e[1] for e in (_extent((c.get("baseStyles") or {}).get("gridColumn")) for c in kids) if e]
        if needs and max(needs) > columns and WIDE_GRID.match(template.strip()):
            columns = 12 if max(needs) <= 12 else max(needs)
            template = styles["gridTemplateColumns"] = f"repeat({columns}, minmax(0, 1fr))"
            edits += 1
        # a layout grid placed by spans keeps all its columns on the phone when the page says nothing for
        # it: `1 / span 5` of twelve is a 96 px column on a 375 px screen, a heading wrapped on four lines
        # and refused (2026-10-19). It collapses: one column, two when four or more narrow items share a row.
        widths = [e[2] for e in (_extent((c.get("baseStyles") or {}).get("gridColumn")) for c in kids) if e]
        if (
            columns >= MIN_COLUMNS
            and not (block.get("tabletStyles") or {}).get("gridTemplateColumns")
            and not (block.get("mobileStyles") or {}).get("gridTemplateColumns")
            and any(w is not None and w < columns for w in widths)
        ):
            narrow = len(widths) >= 4 and max(w or columns for w in widths) <= 3
            block.setdefault("mobileStyles", {})["gridTemplateColumns"] = (
                "repeat(2, minmax(0, 1fr))" if narrow else "minmax(0, 1fr)"
            )
            edits += 1
        current = [(c.get("baseStyles") or {}).get("gridColumn") for c in kids]
        for screen in ("tabletStyles", "mobileStyles"):
            template = str((block.get(screen) or {}).get("gridTemplateColumns") or template)
            if "auto-" in template:
                break
            tracks = _tracks(template)
            for i, kid in enumerate(kids):
                current[i] = (kid.get(screen) or {}).get("gridColumn") or current[i]
            if not 0 < tracks < columns:
                continue
            for i, kid in enumerate(kids):
                extent = _extent(current[i])
                if not extent or extent[1] <= tracks:
                    continue
                width = extent[2] or max(1, columns - extent[0] + 1)
                fitted = "1 / -1" if width >= columns else f"span {max(1, min(tracks, round(width * tracks / columns)))}"
                kid.setdefault(screen, {})["gridColumn"] = fitted
                current[i] = fitted
                edits += 1
    return edits


LENGTH = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*(px|rem|em|vw)\s*$")
PHONE_PX = 375
WIDE_MIN_PX = 192  # a min-width from 12rem up
WIDE_FIXED_PX = 288  # a fixed width from 18rem up


def _px(value) -> float | None:
    """A plain length in pixels (rem and em at 16 px, vw on a 375 px phone); None for anything else
    (a percentage, calc(), var(), auto)."""
    m = LENGTH.match(str(value or ""))
    if not m:
        return None
    return float(m.group(1)) * {"px": 1, "rem": 16, "em": 16, "vw": PHONE_PX / 100}[m.group(2)]


def _within_row(value) -> bool:
    """A percentage of the row, 100 % at most: a cap the phone already respects."""
    m = re.match(r"^\s*(\d+(?:\.\d+)?)\s*%\s*$", str(value or ""))
    return bool(m) and float(m.group(1)) <= 100


def fit_phone_widths(blocks: list) -> int:
    """A box that insists on more width than a phone has sticks out of it. The small model keeps a
    column wide with `minWidth: 30rem` (twelve headings of a legal page, 528 px on a 375 px screen)
    or `minWidth: 18rem` on a half of a section, and rarely says what the phone does about it. A
    min-width from 12rem up is released on the phone (`minWidth: 0`) and a fixed width from 18rem up
    is capped there (`maxWidth: 100%`), unless the page already wrote its own phone value. Returns
    the edit count."""
    edits = 0
    for block in _walk(blocks):
        base = block.get("baseStyles") or {}
        mobile = block.get("mobileStyles") or {}
        px = _px(base.get("minWidth"))
        if px is not None and px >= WIDE_MIN_PX and "minWidth" not in mobile:
            block.setdefault("mobileStyles", {})["minWidth"] = "0"
            edits += 1
        px = _px(base.get("width"))
        if px is not None and px >= WIDE_FIXED_PX and "maxWidth" not in mobile and not _within_row(base.get("maxWidth")):
            block.setdefault("mobileStyles", {})["maxWidth"] = "100%"
            edits += 1
    return edits


def fit_phone_gutters(blocks: list, gutter: str, phone_gutter: str) -> int:
    """The site grid has a side gutter (48 or 64 px on a wide screen) and a phone gutter (24 px), and
    the page brief says to write the second as the container's phone style. The small model writes
    the first and forgets the second: a hero kept 64 px on each side of a 375 px phone, its heading
    was left 247 px and refused as "starved" (2026-10-19). A block whose side padding is the gutter
    token and that says nothing for the phone gets the phone gutter there. `padding` shorthands that
    use the token are covered. Returns the edit count."""
    if not gutter or not phone_gutter or gutter == phone_gutter:
        return 0
    edits = 0
    for block in _walk(blocks):
        base = block.get("baseStyles") or {}
        mobile = block.get("mobileStyles") or {}
        for key in ("paddingLeft", "paddingRight", "padding"):
            value = str(base.get(key) or "")
            if gutter in value and key not in mobile:
                if key == "padding" and ("paddingLeft" in mobile or "paddingRight" in mobile):
                    continue
                block.setdefault("mobileStyles", {})[key] = value.replace(gutter, phone_gutter)
                edits += 1
    return edits


# //// Neoffice — added (2026-12-25)
CARD_SIDE = "24px"


def _nothing(value) -> bool:
    return re.fullmatch(r"0(?:px|rem|em|%)?", str(value).strip()) is not None


def cards_keep_their_side_padding(blocks: list) -> int:
    """A `u-card` is a box the theme draws, with its ground and its line. The writer gives it `padding: 32px 0`, the padding of a column under a rule, and the
    words touch the edges of the box, on every card of the page. Air above and none at the sides: the sides take the card's own. A card with no padding at all
    holds a picture from edge to edge, and one whose ground and line are both taken away is no box: neither is touched. Returns the edit count."""
    edits = 0
    for block in _walk(blocks):
        if not _is_card(block):
            continue
        base = block.get("baseStyles") or {}
        ground = str(base.get("backgroundColor") or base.get("background") or "").strip().lower()
        if ground in ("transparent", "none") and str(base.get("border") or "").strip().lower() in ("0", "0px", "none"):
            continue
        for styles in (base, block.get("tabletStyles") or {}, block.get("mobileStyles") or {}):
            sides = _top_level(str(styles.get("padding") or ""))
            if not 2 <= len(sides) <= 4 or _nothing(sides[0]) or not _nothing(sides[1]) or not _nothing(sides[3] if len(sides) == 4 else sides[1]):
                continue
            if "paddingLeft" in styles or "paddingRight" in styles:
                continue
            sides[1] = CARD_SIDE
            if len(sides) == 4:
                sides[3] = CARD_SIDE
            styles["padding"] = " ".join(sides)
            edits += 1
    return edits


GAP_KEYS = ("gap", "rowGap", "gridGap", "gridRowGap")
MARGIN_SIDE = {"marginTop": 0, "marginBottom": 2}


def _own_margin(child: dict, side: str) -> float:
    """What a child keeps above or below itself on the phone, in pixels; one that cannot be read (auto, calc) counts as some."""
    found = 0
    for styles in (child.get("baseStyles") or {}, child.get("mobileStyles") or {}):
        if styles.get("margin") not in (None, ""):
            parts = _top_level(str(styles["margin"]))
            found = parts[MARGIN_SIDE[side] if len(parts) > 2 else 0] if parts else 0
        if styles.get(side) not in (None, ""):
            found = styles[side]
    return 0.0 if _nothing(found) else (_px(found) or 1.0)


def stacked_children_keep_a_gap(blocks: list) -> int:
    """The site's row has a gap between its columns only (`columnGap`). On the phone it lays one column, its children stand one under the other, and nothing
    keeps them apart: the button touched the last line of its text, the eyebrow the paragraph under it (2026-12-25). A grid that goes from several columns
    to one and has two neighbours with no margin between them takes its column gap between its rows, on the phone. Returns the edit count."""
    edits = 0
    for block in _walk(blocks):
        base, phone = block.get("baseStyles") or {}, block.get("mobileStyles") or {}
        if base.get("display") != "grid" or _tracks(base.get("gridTemplateColumns")) < 2 or _tracks(phone.get("gridTemplateColumns")) != 1:
            continue
        if any(key in styles for key in GAP_KEYS for styles in (base, phone)):
            continue
        shown = [
            c for c in block.get("children") or []
            if isinstance(c, dict)
            and (c.get("baseStyles") or {}).get("position") not in ("absolute", "fixed")
            and "none" not in ((c.get("mobileStyles") or {}).get("display"), (c.get("baseStyles") or {}).get("display"))
        ]
        if not any(not _own_margin(a, "marginBottom") and not _own_margin(b, "marginTop") for a, b in itertools.pairwise(shown)):
            continue
        across = _px(base.get("columnGap"))
        block["mobileStyles"] = {**phone, "rowGap": base["columnGap"] if across and 12 <= across <= 40 else "24px"}
        edits += 1
    return edits


ROUND = frozenset({"50%", "100%", "999px", "9999px"})


def _holds_nothing(block: dict) -> bool:
    """Nothing to read and nothing to see in it: no word, picture, field, include, data nor background image."""
    if str(block.get("element") or "").lower() in SHOWS_SOMETHING or str(block.get("innerHTML") or "").strip():
        return False
    if block.get("dynamicValues") or block.get("isRepeaterBlock") or block.get("dataKey") or block.get("extendedFromComponent"):
        return False
    base = block.get("baseStyles") or {}
    if "url(" in f"{base.get('backgroundImage', '')} {base.get('background', '')}":
        return False
    return all(_holds_nothing(c) for c in block.get("children") or [] if isinstance(c, dict))


def drop_empty_frames(blocks: list) -> int:
    """A round frame (a border all around, 32 to 240 px) made for a photograph or a sign, and left with nothing in it: the signature of a site, a photo in a
    ring, stood empty above the title of three pages (2026-12-25). It is a hole, not an ornament: it goes. A disc with no border is an ornament, a frame
    laid over something (absolute) is a decoration: neither is touched. Returns how many went."""
    dropped = 0
    for block in _walk(blocks):
        children = block.get("children")
        if not isinstance(children, list):
            continue
        kept = []
        for child in children:
            base = (child.get("baseStyles") or {}) if isinstance(child, dict) else {}
            size = _px(base.get("width"))
            framed = (
                str(base.get("borderRadius") or "").strip() in ROUND
                and size is not None
                and 32 <= size <= 240
                and size == _px(base.get("height"))
                and str(base.get("border") or "").strip().lower() not in ("", "0", "0px", "none")
                and base.get("position") not in ("absolute", "fixed")
            )
            if framed and _holds_nothing(child):
                dropped += 1
            else:
                kept.append(child)
        if len(kept) != len(children):
            block["children"] = kept
    return dropped


SCROLLING_ROW = re.compile(r"carousel|slider|marquee|scroll", re.I)


GRID_CLASS = re.compile(r"^u-grid(--[\w-]+)?$")


def flex_rows_off_the_grid(blocks: list) -> int:
    """A row a recipe lays out by hand (a flex row, boxes of 33.3333% with their own padding) that the writer also dressed in `u-grid u-grid--3`: the
    utility is written with :where(), so the row's own `display: flex` wins and the class leaves only its gap, three thirds plus two gaps are more than
    the row, and the third card falls alone on a line of its own, at every width (a home page, 2026-11-01). The row's own layout is the one that was
    designed: the grid classes go. Returns the edit count."""
    edits = 0
    for block in _walk(blocks):
        classes = block.get("classes")
        if not isinstance(classes, list) or (block.get("baseStyles") or {}).get("display") not in ("flex", "inline-flex"):
            continue
        kept = [c for c in classes if not GRID_CLASS.match(str(c))]
        if len(kept) != len(classes):
            block["classes"] = kept
            edits += 1
    return edits


# //// Neoffice ▼▼▼ — three things the eye calls misaligned and no measure caught (the five complete sites, 2026-11-01): a row of label and price that shrinks to its words
# //// in a column of `align-items: flex-start`, so the prices of a list stand at five different places; a button told to fill a column that centres what it holds; a title
# //// at the left of a form the section centres under it.
LAID_OUT = ("flex-start", "start", "center", "flex-end", "end")


def spread_rows_fill_their_column(blocks: list) -> int:
    """A row that spreads its children apart has room to spread only if it fills its column: in a column that does not stretch what it holds, it takes the width. Returns
    the edit count."""
    edits = 0
    for block in _walk(blocks):
        styles = block.get("baseStyles") or {}
        if styles.get("display") not in ("flex", "inline-flex") or styles.get("flexDirection") != "column" or styles.get("alignItems") not in LAID_OUT:
            continue
        for child in block.get("children") or []:
            inner = (child or {}).get("baseStyles") or {}
            spreads = inner.get("display") == "flex" and inner.get("justifyContent") in ("space-between", "space-around", "space-evenly")
            if spreads and inner.get("flexDirection") != "column" and not inner.get("width"):
                inner["width"] = "100%"
                edits += 1
    return edits


def buttons_keep_their_size_in_a_centred_column(blocks: list) -> int:
    """A button with `width: 100%` in a column that centres what it holds runs from edge to edge of the page. It takes its own width from the tablet up; on a phone it may
    fill the line, which is what `mobileStyles` says. Returns the edit count."""
    edits = 0
    for block in _walk(blocks):
        styles = block.get("baseStyles") or {}
        if styles.get("flexDirection") != "column" or styles.get("alignItems") != "center":
            continue
        for child in block.get("children") or []:
            inner = (child or {}).get("baseStyles") or {}
            if "u-btn" in ((child or {}).get("classes") or []) and inner.get("width") == "100%":
                del inner["width"]
                child.setdefault("mobileStyles", {}).setdefault("width", "100%")
                edits += 1
    return edits


FORM_INCLUDE = re.compile(r"(?:site_form|contact_form)")


def titles_follow_a_centred_form(blocks: list) -> int:
    """A form the section centres (a narrow column with `margin: 0 auto`) under a title left at the start of the line reads as two things. The title takes the form's axis.
    Returns the edit count."""
    edits = 0
    for block in _walk(blocks):
        children = [child for child in block.get("children") or [] if isinstance(child, dict)]
        for above, form in itertools.pairwise(children):
            styles = form.get("baseStyles") or {}
            holds_form = any(FORM_INCLUDE.search(str(inner.get("innerHTML") or "")) for inner in _walk([form]))
            if not holds_form or str(styles.get("margin") or "").strip() != "0 auto" or not styles.get("maxWidth"):
                continue
            title = above.setdefault("baseStyles", {})
            if str(above.get("element") or "").lower() in ("h1", "h2", "h3") and not title.get("textAlign"):
                title["textAlign"] = "center"
                edits += 1
    return edits
# //// Neoffice ▲▲▲


# //// Neoffice ▼▼▼ — added (2026-12-25): a component drawn by the site (a booking, a form, the products of a shop) was written into a
# //// box of 360 px with a scroll of its own: the visitor of a landing page saw two of the forty times on offer, cut in half, inside a
# //// page that scrolls too. The writer cannot know how tall a component is, so nothing around it says so.
INCLUDE_IN_A_BLOCK = re.compile(r"\{%-?\s*include\s")
A_LENGTH = re.compile(r"^\s*(?:\d|calc\(|min\(|max\(|clamp\()")
OF_ITS_PARENT = re.compile(r"^\s*\d+(?:\.\d+)?%\s*$")


def components_keep_their_height(blocks: list) -> int:
    """Nothing around a live component limits its height: from the block that holds the include up to its section, on every screen, a
    `maxHeight` goes, a `height` written as a length becomes the least one on a box around it (and goes on the component's own block),
    and a scroll of its own on the vertical goes. A height given as a share of its parent is left. Returns the edit count."""
    edits = 0

    def free(block: dict, own: bool) -> int:
        done = 0
        for key in ("baseStyles", "tabletStyles", "mobileStyles", "rawStyles"):
            styles = block.get(key)
            if not isinstance(styles, dict):
                continue
            for limit in ("maxHeight", "max-height"):
                if A_LENGTH.match(str(styles.get(limit, ""))):
                    del styles[limit]
                    done += 1
            height = str(styles.get("height", ""))
            if A_LENGTH.match(height) and not OF_ITS_PARENT.match(height):
                del styles["height"]
                if not own:
                    styles.setdefault("minHeight", height)
                done += 1
            for scroll in ("overflow", "overflowY", "overflow-y"):
                if str(styles.get(scroll, "")).strip().lower() in ("auto", "scroll"):
                    del styles[scroll]
                    done += 1
        return done

    def visit(block, above: list) -> None:
        nonlocal edits
        if not isinstance(block, dict):
            return
        html = block.get("innerHTML")
        if isinstance(html, str) and INCLUDE_IN_A_BLOCK.search(html):
            edits += free(block, True) + sum(free(box, False) for box in above)
        for child in block.get("children") or []:
            visit(child, [*above, block])

    for block in blocks or []:
        visit(block, [])
    return edits


# //// Neoffice ▲▲▲


def wrap_phone_rows(blocks: list) -> int:
    """A flex row that cannot wrap squeezes its items on a phone: a number and its sentence side by
    side, the sentence 116 px wide on four lines and the page refused as "starved" (2026-10-19).
    A row of two items or more gets `flexWrap: wrap` on the phone, which changes nothing while the
    items fit and puts an item that does not on a line of its own when they do not. Left alone: a
    column, a row that says anything about wrapping, a row whose phone layout the page wrote
    (display or direction), a scrolling strip (overflow, carousel, slider, marquee). Returns the
    edit count."""
    edits = 0
    for block in _walk(blocks):
        base = block.get("baseStyles") or {}
        mobile = block.get("mobileStyles") or {}
        if base.get("display") != "flex" or str(base.get("flexDirection") or "row").startswith("column"):
            continue
        if any("flexWrap" in (block.get(key) or {}) for key in ("baseStyles", "tabletStyles", "mobileStyles")):
            continue
        if "display" in mobile or "flexDirection" in mobile:
            continue
        if len([c for c in block.get("children") or [] if isinstance(c, dict)]) < 2:
            continue
        if SCROLLING_ROW.search(" ".join(str(c) for c in block.get("classes") or [])):
            continue
        if re.search(r"auto|scroll", f"{base.get('overflow', '')} {base.get('overflowX', '')}"):
            continue
        block.setdefault("mobileStyles", {})["flexWrap"] = "wrap"
        edits += 1
    return edits


# //// Neoffice ▼▼▼ — two defects of the phone that the layout probe sees (rules 7 and 8, `overlapping-text` and `text-cut`) and
# //// the writer keeps making (neoffice-maintenance#1750). Read in the pages the local model stored on 2026-10-20 (an inn, an
# //// accounting firm), each drawn at 375 px:
# //// - a section number ("01", "02") laid with `position: absolute; top: 12px; left: 12px` in the container of the section's
# ////   heading. The writer cleared it on a wide screen (the heading 60 % wide and centred, or a 56 px left margin) and took the
# ////   clearance back for the phone (`width: 100%`, `margin: 0`): the number sat on the heading's first line;
# //// - a caption laid in a coloured square with `position: absolute; left: 50%; transform: translateX(-50%); white-space:
# ////   nowrap`: wider than the square on a phone, it was cut on both sides by the section's `overflow: hidden`.
SECTION_NUMBER = re.compile(r"^\s*(?:n°|no\.?|#)?\s*\d{1,3}\s*[.)]?\s*$", re.I)
NUMBERED_HEADINGS = ("h1", "h2", "h3", "h4")


def _absolute(block: dict) -> bool:
    return str((block.get("baseStyles") or {}).get("position") or "").strip().lower() == "absolute"


def _faint(block: dict) -> bool:
    try:
        return float((block.get("baseStyles") or {}).get("opacity")) < 0.5
    except (TypeError, ValueError):
        return False


def _own_text(block: dict) -> str:
    return re.sub(r"<[^>]+>", " ", str(block.get("innerHTML") or "")).strip()


def _holds_heading(block: dict) -> bool:
    return any(str(b.get("element") or "").lower() in NUMBERED_HEADINGS and not _absolute(b) for b in _walk([block]))


def numbers_in_flow_on_the_phone(blocks: list) -> int:
    """A short number laid absolutely in the container of a heading goes into the flow on the phone, on a line of its own
    above what follows it: `position: static`, a full line, a small gap below. On a wide screen it keeps its place. Left
    alone: a faint number (opacity under 0.5, a watermark the heading is meant to sit on), a number whose phone position
    the page wrote, and a number with no heading beside it. Returns the edit count."""
    edits = 0
    for parent in _walk(blocks):
        children = [c for c in parent.get("children") or [] if isinstance(c, dict)]
        for number in children:
            if not _absolute(number) or _faint(number) or not SECTION_NUMBER.match(_own_text(number)):
                continue
            if "position" in (number.get("mobileStyles") or {}):
                continue
            if not any(_holds_heading(other) for other in children if other is not number):
                continue
            phone = number.setdefault("mobileStyles", {})
            phone.update({"position": "static", "display": "block", "width": "100%"})
            phone.setdefault("marginBottom", "8px")
            edits += 1
    return edits


def _centred_on_its_left(styles: dict) -> bool:
    return str(styles.get("left") or "").strip() == "50%" and re.search(r"translate(?:X)?\(\s*-50%", str(styles.get("transform") or "")) is not None


def captions_wrap_on_the_phone(blocks: list) -> int:
    """A text laid absolutely in a box and held on one line (`white-space: nowrap`) is wider than the box on a phone, and
    the box cuts it. On the phone it may wrap; centred on its box, it keeps the box's width less a margin and centres its
    lines. Left alone: a text whose phone line-breaking the page wrote, one that ends on an ellipsis (`textOverflow`),
    and a block with no text of its own. Returns the edit count."""
    edits = 0
    for block in _walk(blocks):
        styles = block.get("baseStyles") or {}
        phone = block.get("mobileStyles") or {}
        if not _absolute(block) or str(styles.get("whiteSpace") or "").strip().lower() != "nowrap":
            continue
        if "whiteSpace" in phone or styles.get("textOverflow") or not _own_text(block):
            continue
        phone = block.setdefault("mobileStyles", {})
        phone["whiteSpace"] = "normal"
        if _centred_on_its_left(styles):
            phone.setdefault("width", "90%")
            phone.setdefault("textAlign", "center")
        edits += 1
    return edits


# //// Neoffice ▲▲▲


# //// Neoffice — added (2026-10-26): a heading that holds inline markup is a line of text, never a flex container. Two headings of a
# //// regenerated About page carried `display: flex; align-items: center; gap: 0.6rem` (the writer laid them out around a small square)
# //// and an accent word in <em>: each run of text of a flex container is an item of its own, so the accent word stood apart from the
# //// heading, at the right of the line.
HEADING_ELEMENTS = ("h1", "h2", "h3", "h4", "h5", "h6")
INLINE_MARKUP = re.compile(r"<\s*[a-z][^>]*>", re.I)
FLEX_ONLY = ("display", "flexDirection", "flexWrap", "alignItems", "alignContent", "justifyContent", "gap", "rowGap", "columnGap")
TEXT_ALIGN_OF = {"center": "center", "flex-end": "right", "end": "right", "right": "right"}


def settle_marked_headings(blocks: list) -> int:
    """A heading whose own text holds inline markup (an accent word in `<em>`, a square drawn by a `<span>`) and that the page made a
    flex container loses what makes it one (display, direction, wrap, alignment, gap), on every screen size: it is a line of text, and
    the inline-block square in it keeps its own place and margin. A heading centred by `justify-content` keeps its centring as
    `text-align`, unless it states one. A heading of plain text, a heading that is no flex container and any other block are left
    as they are. Returns the number of headings changed."""
    edits = 0
    for block in _walk(blocks):
        if str(block.get("element") or "").lower() not in HEADING_ELEMENTS or not INLINE_MARKUP.search(str(block.get("innerHTML") or "")):
            continue
        sets = [block[key] for key in ("baseStyles", "tabletStyles", "mobileStyles") if isinstance(block.get(key), dict)]
        if not any("flex" in str(styles.get("display") or "") for styles in sets):
            continue
        aligned = any("textAlign" in styles for styles in sets)
        for styles in sets:
            align = TEXT_ALIGN_OF.get(str(styles.get("justifyContent") or "").strip())
            if align and not aligned:
                styles["textAlign"] = align
                aligned = True
            for flex_key in FLEX_ONLY:
                styles.pop(flex_key, None)
        edits += 1
    return edits


BARE_FR = re.compile(r"^\d*\.?\d+fr$")
REPEAT_FR = re.compile(r"^repeat\(\s*(\d+)\s*,\s*(\d*\.?\d+fr)\s*\)$")


def _top_level(text: str) -> list[str]:
    """The whitespace-separated tokens of a track list, parentheses kept whole."""
    tokens, depth, current = [], 0, ""
    for ch in text.strip():
        depth += (ch == "(") - (ch == ")")
        if ch.isspace() and depth == 0:
            if current:
                tokens.append(current)
            current = ""
        else:
            current += ch
    return [*tokens, current] if current else tokens


def _fluid(value) -> str | None:
    """`value` with every bare `Nfr` track turned into `minmax(0, Nfr)`, or None when it has none."""
    text = str(value or "").strip()
    m = REPEAT_FR.match(text)
    if m:
        return f"repeat({m.group(1)}, minmax(0, {m.group(2)}))"
    tokens = _top_level(text)
    if not any(BARE_FR.match(t) for t in tokens):
        return None
    return " ".join(f"minmax(0, {t})" if BARE_FR.match(t) else t for t in tokens)


def fluid_tracks(blocks: list) -> int:
    """A bare `1fr` track is `minmax(auto, 1fr)`: it grows to the widest unbreakable thing inside
    it. On a phone, `gridTemplateColumns: 1fr` let one long French word at 52 px ("Responsabilité")
    widen the column of a whole legal page to 408 px on a 375 px screen (a refused page,
    2026-10-19). `minmax(0, 1fr)` keeps the track to its share of the row, as the Builder's own
    grids already write it. Every screen of every block is covered. Returns the edit count."""
    edits = 0
    for block in _walk(blocks):
        for key in ("baseStyles", "tabletStyles", "mobileStyles"):
            styles = block.get(key) or {}
            fluid = _fluid(styles.get("gridTemplateColumns")) if "gridTemplateColumns" in styles else None
            if fluid:
                styles["gridTemplateColumns"] = fluid
                edits += 1
    return edits


TEXT_ELEMENTS = frozenset({"h1", "h2", "h3", "h4", "h5", "h6", "p", "a", "button", "li", "label", "blockquote"})
HEADINGS = frozenset({"h1", "h2", "h3", "h4", "h5", "h6"})


def textless_blocks(blocks: list) -> list[str]:
    """The headings, paragraphs and buttons a page was written without words: `el: h1 / name: hero-title
    / style: ...` and no `text:` (the local 27B model, a home whose hero had no headline and no subtitle,
    refused after a revision that did not know what to fix, 2026-10-19). A text element counts as
    empty with no text, no binding to a repeater's data and no child. Returns "name (tag)" labels, but
    only when it is worth a second try: at least one heading, or three other elements."""
    empty = []
    for block in _walk(blocks):
        tag = str(block.get("element") or "").lower()
        if tag not in TEXT_ELEMENTS or block.get("children") or block.get("dynamicValues"):
            continue
        if str(block.get("innerHTML") or "").strip() or block.get("isRepeaterBlock") or block.get("dataKey"):
            continue
        empty.append((tag, str(block.get("blockName") or "")))
    if any(tag in HEADINGS for tag, _ in empty) or len(empty) >= 3:
        return [f"{name or 'unnamed'} ({tag})" for tag, name in empty][:8]
    return []


# //// Neoffice ▼▼▼ — a section the writer left with its heading alone (18.11, osiris): a contact page opened on « Write to the
# //// Bakery » over an empty eyebrow and an empty lead, two blank paragraphs that ask no second try (textless_blocks); the look
# //// refused the page for it (heading-over-nothing) and the revision fixed nothing. Mechanical, before the page is published.
BLANK_REMOVED = frozenset({"h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "label", "blockquote"})
SHOWS_SOMETHING = frozenset({"img", "picture", "svg", "video", "iframe", "form", "input", "textarea", "select", "table", "a", "button"})


def _blank(block: dict) -> bool:
    """A text element that shows nothing: no words, no binding to a repeater's data, no child."""
    return (
        str(block.get("element") or "").lower() in BLANK_REMOVED
        and not block.get("children")
        and not block.get("dynamicValues")
        and not block.get("isRepeaterBlock")
        and not block.get("dataKey")
        and not str(block.get("innerHTML") or "").strip()
    )


def _heading_alone(section: dict) -> str | None:
    """The heading of a section that holds nothing else: no other words, no link, picture, field, include or repeater."""
    heading, other = "", 0
    for block in _walk([section]):
        tag = str(block.get("element") or "").lower()
        html = str(block.get("innerHTML") or "")
        if tag in SHOWS_SOMETHING or block.get("isRepeaterBlock") or block.get("dataKey") or block.get("dynamicValues"):
            return None
        if "{%" in html or re.search(r"<(?:img|svg|iframe|form|video|a|button|input)\b", html, re.IGNORECASE):
            return None
        words = _plain(html)
        if not words:
            continue
        if tag in HEADINGS:
            heading = heading or re.sub(r"<[^>]+>", "", html).strip()
        else:
            other += len(words)
    return heading if heading and not other else None


def drop_hollow_sections(blocks: list) -> list[str]:
    """The page's blank text elements removed (they show nothing), then each top section left with its heading alone removed.
    Returns the headings of the sections that went."""
    for block in _walk(blocks):
        kids = block.get("children")
        if isinstance(kids, list) and any(isinstance(kid, dict) and _blank(kid) for kid in kids):
            block["children"] = [kid for kid in kids if not (isinstance(kid, dict) and _blank(kid))]
    top = [b for b in blocks or [] if isinstance(b, dict)]
    holder = top[0] if len(top) == 1 and isinstance(top[0].get("children"), list) else None
    sections = holder["children"] if holder else blocks
    dropped, kept = [], []
    for section in sections:
        heading = _heading_alone(section) if isinstance(section, dict) and section.get("element") == "section" else None
        if heading:
            dropped.append(heading)
        else:
            kept.append(section)
    if dropped:
        sections[:] = kept
    return dropped
# //// Neoffice ▲▲▲


def _is_grid(block: dict) -> bool:
    return "u-grid" in (block.get("classes") or []) or (block.get("baseStyles") or {}).get("display") == "grid"


def _is_plain_wrapper(block: dict) -> bool:
    """A div with no class, no style and no text of its own."""
    if (block.get("element") or "div") != "div" or block.get("classes"):
        return False
    text = block.get("innerHTML")
    if isinstance(text, str) and text.strip():
        return False
    for key in ("baseStyles", "mobileStyles", "tabletStyles", "rawStyles"):
        if any(value != "contents" for value in (block.get(key) or {}).values()):
            return False
    return True


GRID_STYLE_KEYS = ("gridTemplateColumns", "gridTemplateRows", "gridAutoFlow", "gap", "rowGap", "columnGap")


def _is_repeater(block: dict) -> bool:
    return bool(block.get("isRepeaterBlock") or block.get("dataKey"))


def _hand_grid_to_repeater(grid: dict, repeater: dict) -> None:
    """The repeater becomes the grid: its clones are the grid items, not the repeater."""
    grid_classes = [c for c in (grid.get("classes") or []) if c.startswith("u-grid")]
    repeater["classes"] = grid_classes + [c for c in (repeater.get("classes") or []) if c not in grid_classes]
    grid["classes"] = [c for c in (grid.get("classes") or []) if c not in grid_classes]
    styles = grid.get("baseStyles") or {}
    target = repeater.setdefault("baseStyles", {})
    for key in ("display", "flexDirection", "flexWrap"):
        target.pop(key, None)
    if styles.get("display") == "grid":
        target["display"] = styles.pop("display")
    for key in GRID_STYLE_KEYS:
        if key in styles:
            target[key] = styles.pop(key)


def unwrap_grid_wrappers(blocks: list) -> int:
    """A grid whose only item is a wrapper around the cards renders as one column with
    the cards stacked inside — twice on the Boutique page of the card-driven B2C run
    (2026-09-08), and the vision model still called the page professional. A plain
    wrapper is removed and its children become the grid's items; a repeater (one
    template child, cloned per data row) keeps its role and takes the grid over
    instead, so its clones are the items. Returns the edit count."""
    edits = 0
    for block in _walk(blocks):
        if not _is_grid(block):
            continue
        children = [c for c in (block.get("children") or []) if isinstance(c, dict)]
        if len(children) == 1 and _is_repeater(children[0]):
            _hand_grid_to_repeater(block, children[0])
            edits += 1
            continue
        if len(children) != 1 or not _is_plain_wrapper(children[0]):
            continue
        items = [c for c in (children[0].get("children") or []) if isinstance(c, dict)]
        if len(items) < 2:
            continue
        block["children"] = items
        edits += 1
    return edits


def _plain(text) -> str:
    """Text reduced for comparison: no markup, no accents, no case, no punctuation."""
    text = re.sub(r"<[^>]+>", " ", str(text or ""))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


# //// Neoffice — the heading that repeats the band's title, however it is written (2026-10-26). "Contact" stood twice, the band's title and
# //// the first heading under it (the writer's heading was a flex row of a dot and a span: no text of its own, so nothing matched, and
# //// "Nos services" under "Services" never did either). Compared on the text a heading shows, markup and nesting aside, with its
# //// article dropped and the ways a page says "contact" taken for one another.
LEADING_WORDS = frozenset({"nos", "notre", "mes", "mon", "ma", "les", "le", "la", "l", "our", "the", "my", "unsere", "unser", "die", "der", "das", "i", "il"})
CONTACT_WORDS = frozenset({"contact", "contacts", "contactez nous", "nous contacter", "contact us", "get in touch", "kontakt", "kontaktieren sie uns", "contattaci", "contatti", "contattateci"})


def _shown_text(block: dict) -> str:
    """The text a block shows: its own and that of everything under it."""
    return " ".join(_plain(b.get("innerHTML")) for b in _walk([block]) if isinstance(b.get("innerHTML"), str) and "<svg" not in b["innerHTML"]).strip()


def _core(text: str) -> str:
    words = text.split()
    while len(words) > 1 and words[0] in LEADING_WORDS:
        words.pop(0)
    return " ".join(words)


def repeats_title(heading: str, title: str) -> bool:
    """Whether a heading (already reduced by _plain) says what the band's title says."""
    heading, title = " ".join(heading.split()), " ".join(title.split())
    if not heading or not title:
        return False
    if heading == title or _core(heading) == _core(title):
        return True
    return heading in CONTACT_WORDS and title in CONTACT_WORDS


def strip_title_band(blocks: list, title: str) -> int:
    """Drop the title the model writes at the top of an interior page although the site
    renders its own band there (page_header.py): "À propos" stood twice on the card-driven
    B2C run (2026-09-08). A first section that is only the title, with at most a subtitle,
    goes; a first section with more content keeps everything but the repeated heading.
    Returns the number of blocks removed."""
    wanted = _plain(title)
    root = blocks[0] if blocks and isinstance(blocks[0], dict) else None
    sections = [c for c in ((root or {}).get("children") or []) if isinstance(c, dict)]
    if not wanted or not sections:
        return 0
    first = sections[0]
    headings = [b for b in _walk([first]) if b.get("element") in ("h1", "h2") and repeats_title(_shown_text(b), wanted)]
    if not headings:
        return 0
    texts = [b for b in _walk([first]) if isinstance(b.get("innerHTML"), str) and "<svg" not in b["innerHTML"] and _plain(b["innerHTML"])]
    images = [b for b in _walk([first]) if b.get("element") == "img" or (b.get("baseStyles") or {}).get("backgroundImage")]
    if len(texts) <= 2 and not images:
        root["children"] = [c for c in root["children"] if c is not first]
        return 1
    removed = 0
    for block in _walk([first]):
        kids = block.get("children") or []
        kept = [k for k in kids if not any(k is h for h in headings)]
        if len(kept) != len(kids):
            block["children"] = kept
            removed += len(kids) - len(kept)
    return removed


# //// Neoffice ▼▼▼ — an interior page never brings its own top (2026-09-16). The site draws a
# //// title band above every page but the home (page_header.py), and steps aside when the page's
# //// first section carries an h1 — which the model wrote on five pages out of six despite the
# //// brief, so five page tops differed and the sixth had the band: "les top pages ne sont pas
# //// designées et semblables". strip_title_band above only drops an h1 that REPEATS the title;
# //// this one settles the rest: a leading h1 that says something else becomes the section's h2
# //// (its styles kept), and any other h1 on the page too — a page has one h1, the band's.
def interior_top(blocks: list, title: str) -> int:
    """Demote every h1 of an interior page to h2 (styles and text kept), after strip_title_band
    has dropped the one that repeated the page title. Returns the number of blocks changed."""
    changed = 0
    for block in _walk(blocks):
        if block.get("element") == "h1":
            block["element"] = "h2"
            changed += 1
    return changed
# //// Neoffice ▲▲▲


# //// Neoffice ▼▼▼ — the trust section of a reseller site's home listed its four reasons as
# //// rows: a card repeater or a card wrapper without a grid now gets u-grid and a
# //// column count (65d8f360 "fix(nora): cards never stack in a column, and photo slots without photos are plain blocks")
def _is_card(block: dict) -> bool:
    return "u-card" in (block.get("classes") or [])


def repeater_counts(data_script: str) -> dict:
    """How many rows each repeater has, from the page data script (`data.key = [...]`)."""
    import json

    counts = {}
    for m in re.finditer(r"^\s*data\.(\w+)\s*=\s*(\[.*\])\s*;?\s*$", data_script or "", re.M):
        try:
            counts[m.group(1)] = len(json.loads(m.group(2)))
        except ValueError:
            continue
    return counts


def repeater_rows(data_script: str) -> dict:
	"""The rows each repeater draws, from the page data script (`data.key = [{...}]`). A generated
	page lists its categories there and clones one template over them, so the rows are where their
	words, photographs and links live."""
	import json

	rows = {}
	for m in re.finditer(r"^\s*data\.(\w+)\s*=\s*(\[.*\])\s*;?\s*$", data_script or "", re.M):
		try:
			value = json.loads(m.group(2))
		except ValueError:
			continue
		if isinstance(value, list) and value and all(isinstance(row, dict) for row in value):
			rows[m.group(1)] = value
	return rows


def grid_stacked_cards(blocks: list, data_counts: dict | None = None) -> int:
    """A repeater whose template is a card, or a plain wrapper holding two cards or
    more, stacks them in one column when it carries no grid: the trust section of a
    reseller site's home listed its four reasons as rows (2026-09-09). They get u-grid and a
    column count from the repeater's data (three when unknown) or the number of cards,
    between two and four. Returns the edit count."""
    edits = 0
    for block in _walk(blocks):
        classes = list(block.get("classes") or [])
        styles = block.get("baseStyles") or {}
        if any(c.startswith("u-grid") for c in classes) or styles.get("display") == "grid":
            continue
        if styles.get("display") == "flex" and styles.get("flexDirection") not in ("column", "column-reverse"):
            continue
        kids = [c for c in (block.get("children") or []) if isinstance(c, dict)]
        if _is_repeater(block):
            if len(kids) != 1 or not _is_card(kids[0]):
                continue
            count = (data_counts or {}).get((block.get("dataKey") or {}).get("key")) or 3
        else:
            if len(kids) < 2 or not all(_is_card(c) for c in kids):
                continue
            count = len(kids)
        block["classes"] = classes + ["u-grid", f"u-grid--{max(2, min(4, count))}"]
        for key in ("display", "flexDirection", "flexWrap"):
            styles.pop(key, None)
        edits += 1
    return edits
# //// Neoffice ▲▲▲


# //// Neoffice — columns for the phone (2026-09-14): balance_grids gave a home's five tiles five
# //// columns and nothing for the narrower screens, and a 390 px phone showed five 50 px cells with
# //// their labels cut. A grid of equal items that the phone would lay out at three columns or more
# //// gets columns of its own there: two from four items, one below.
def _tracks(value) -> int:
    """The number of columns a gridTemplateColumns value lays out: repeat(N, ...) or a list of
    tracks. 0 when there is none, 1 for a repeat(auto-fit, ...) that lays itself out."""
    text = str(value or "").strip()
    m = WIDE_GRID.match(text)
    if m:
        return int(m.group(1))
    count, depth, inside = 0, 0, False
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch.isspace() and depth == 0:
            if inside:
                count += 1
            inside = False
        else:
            inside = True
    return count + 1 if inside else count


def _narrow_screens(block: dict, items: int) -> int:
    """Columns for the tablet and the phone of a grid of `items` equal items, where the page wrote
    none: three on the tablet for six items or more, two on the phone from four items and one below.
    The odd last card of a plain grid takes the phone's whole row (a repeater's clones cannot be told
    apart). A screen inherits the wider screen's columns, so what it would inherit is what is judged.
    Returns the edit count."""
    edits = 0
    base = (block.get("baseStyles") or {}).get("gridTemplateColumns")
    tablet = block.get("tabletStyles") or {}
    mobile = block.get("mobileStyles") or {}
    if items >= 6 and "gridTemplateColumns" not in tablet and _tracks(base) >= 6:
        tablet["gridTemplateColumns"] = "repeat(3, minmax(0, 1fr))"
        block["tabletStyles"] = tablet
        edits += 1
    if "gridTemplateColumns" in mobile or _tracks(tablet.get("gridTemplateColumns") or base) < 3:
        return edits
    mobile["gridTemplateColumns"] = "repeat(2, minmax(0, 1fr))" if items >= 4 else "minmax(0, 1fr)"
    block["mobileStyles"] = mobile
    edits += 1
    kids = [c for c in block.get("children") or [] if isinstance(c, dict)]
    if items >= 4 and items % 2 and kids and not _is_repeater(block):
        last = kids[-1].get("mobileStyles") or {}
        last.setdefault("gridColumn", "1 / -1")
        kids[-1]["mobileStyles"] = last
    return edits


def phone_columns(blocks: list, data_counts: dict | None = None) -> int:
    """Every grid of equal items (no child placed by a span) that the phone would lay out at three
    columns or more gets columns of its own there (_narrow_screens). The twelve-column layout grids
    are left to place_orphans and to the page's own mobile styles. Returns the edit count."""
    edits = 0
    for block in _walk(blocks):
        styles = block.get("baseStyles") or {}
        if styles.get("display") != "grid" or _tracks(styles.get("gridTemplateColumns")) >= MIN_COLUMNS:
            continue
        kids = [c for c in block.get("children") or [] if isinstance(c, dict)]
        if any(_placed(c) for c in kids):
            continue
        if _is_repeater(block):
            items = (data_counts or {}).get((block.get("dataKey") or {}).get("key")) or _tracks(styles.get("gridTemplateColumns"))
        else:
            items = len(kids)
        edits += _narrow_screens(block, items)
    return edits


# //// Neoffice — a grid never ends on a hole it can avoid (2026-09-14): five photo tiles on three
# //// columns left the sixth cell of a home empty, a black square in a row of photographs.
def balance_grids(blocks: list, data_counts: dict | None = None) -> int:
    """A grid of up to six items that its column count does not divide lays them on one row of a
    desktop: five tiles, five columns. The count is the repeater's rows (from the page data) or the
    grid's children. The narrower screens the page wrote no columns for get some (_narrow_screens):
    five columns are a desktop answer. Returns the edit count."""
    edits = 0
    for block in _walk(blocks):
        styles = block.get("baseStyles") or {}
        columns = _columns(styles)
        if not columns:
            continue
        if _is_repeater(block):
            items = (data_counts or {}).get((block.get("dataKey") or {}).get("key"))
        else:
            items = len([c for c in block.get("children") or [] if isinstance(c, dict)])
        if not items or items > 6 or items % columns == 0:
            continue
        styles["gridTemplateColumns"] = f"repeat({items}, minmax(0, 1fr))"
        block["baseStyles"] = styles
        _narrow_screens(block, items)
        edits += 1
    # //// Neoffice — a grid drawn by the design system's classes (u-grid u-grid--3) carries no inline
    # //// columns to change: the brands page of a consumer site kept its sixth cell empty on the rebuilt
    # //// site. It takes u-grid--fill, whose items share the last row at every width (theme_variables.html).
    for block in _walk(blocks):
        classes = [str(c) for c in block.get("classes") or []]
        wide = next((c for c in classes if c.startswith("u-grid--") and c[8:].isdigit()), None)
        if not wide or "u-grid--fill" in classes or (block.get("baseStyles") or {}).get("display") == "grid":
            continue
        columns = int(wide[8:])
        if _is_repeater(block):
            items = (data_counts or {}).get((block.get("dataKey") or {}).get("key"))
        else:
            items = len([c for c in block.get("children") or [] if isinstance(c, dict)])
        if not items or items % columns == 0:
            continue
        block["classes"] = [*classes, "u-grid--fill"]
        edits += 1
    return edits


# //// Neoffice — the tiles of one grid are alike (2026-09-14): an About page showed the site's five
# //// categories as tiles, one on its photograph and four in flat grey, because only the home and the
# //// listing page were handed a photograph per category (site_builder.category_photo_map).
URL_IN_BACKGROUND = re.compile(r"url\((['\"]?)([^'\")]+)\1\)")
STYLE_FIELDS = ("baseStyles", "mobileStyles", "tabletStyles", "rawStyles", "classes")


def _tile_photo(block: dict) -> str | None:
    """The photograph a tile shows: an image's source or a background image's url."""
    for b in _walk([block]):
        if b.get("element") == "img":
            src = str((b.get("attributes") or {}).get("src") or "")
            if src and not src.startswith("data:"):
                return src
        m = URL_IN_BACKGROUND.search(str((b.get("baseStyles") or {}).get("backgroundImage") or ""))
        if m:
            return m.group(2)
    return None


def _shape(block: dict) -> tuple:
    return (block.get("element"), tuple(_shape(c) for c in block.get("children") or [] if isinstance(c, dict)))


def _texts(block: dict) -> list[dict]:
    return [b for b in _walk([block]) if isinstance(b.get("innerHTML"), str) and _plain(b["innerHTML"])]


def _tile_category(tile: dict, names: dict) -> str | None:
    """The category a tile is named after: its text is the name, or holds it as a whole word."""
    label = _plain(" ".join(b["innerHTML"] for b in _texts(tile)))
    if label in names:
        return label
    found = [n for n in names if re.search(rf"\b{re.escape(n)}\b", label)]
    return found[0] if len(found) == 1 else None


def _restyle(tile: dict, model: dict, old_url: str, new_url: str) -> None:
    """Give `tile` the styles of `model`, block by block, with its own photograph in place of the
    model's; the texts, links and bindings stay the tile's."""
    pairs = [(tile, model)]
    while pairs:
        t, m = pairs.pop()
        for field in STYLE_FIELDS:
            if field not in m:
                t.pop(field, None)
                continue
            value = copy.deepcopy(m[field])
            if isinstance(value, dict):
                value = {k: v.replace(old_url, new_url) if isinstance(v, str) else v for k, v in value.items()}
            t[field] = value
        if t.get("element") == "img" and (m.get("attributes") or {}).get("src") == old_url:
            t.setdefault("attributes", {})["src"] = new_url
        pairs.extend(
            zip(
                [c for c in t.get("children") or [] if isinstance(c, dict)],
                [c for c in m.get("children") or [] if isinstance(c, dict)],
                strict=True,
            )
        )


def _relabelled_copy(tile: dict, model: dict, old_url: str, new_url: str) -> dict | None:
    """The model tile with the tile's texts and links, when their structures differ (a veil layer the
    flat tile lacks): None unless both carry the same number of texts and links."""
    texts, model_texts = _texts(tile), _texts(model)
    links = [b for b in _walk([tile]) if b.get("element") == "a"]
    clone = copy.deepcopy(model)
    clone_links = [b for b in _walk([clone]) if b.get("element") == "a"]
    if len(texts) != len(model_texts) or len(links) != len(clone_links):
        return None
    for mine, theirs in zip(_texts(clone), texts, strict=True):
        mine["innerHTML"] = theirs["innerHTML"]
    for mine, theirs in zip(clone_links, links, strict=True):
        mine["attributes"] = {**(mine.get("attributes") or {}), **{k: v for k, v in (theirs.get("attributes") or {}).items() if k == "href"}}
    for b in _walk([clone]):
        b["blockId"] = uuid.uuid4().hex[:10]
        styles = b.get("baseStyles") or {}
        for key, value in list(styles.items()):
            if isinstance(value, str) and old_url in value:
                styles[key] = value.replace(old_url, new_url)
        if b.get("element") == "img" and (b.get("attributes") or {}).get("src") == old_url:
            b["attributes"]["src"] = new_url
    return clone


def complete_tile_photos(blocks: list, category_photos: dict) -> list[str]:
    """A grid of three tiles or more that shows some on a photograph and others flat: each flat tile
    named after a category takes that category's photograph, dressed like the photographed tile.
    Returns the names of the tiles completed."""
    names = {_plain(name): url for name, url in (category_photos or {}).items() if url and _plain(name)}
    done = []
    if not names:
        return done
    for grid in _walk(blocks):
        tiles = [c for c in grid.get("children") or [] if isinstance(c, dict)]
        if len(tiles) < 3 or not _is_grid(grid):
            continue
        photos = [_tile_photo(t) for t in tiles]
        if all(photos) or not any(photos):
            continue
        model, model_url = next((t, url) for t, url in zip(tiles, photos, strict=True) if url)
        for tile, url in zip(tiles, photos, strict=True):
            name = None if url else _tile_category(tile, names)
            if not name:
                continue
            if _shape(tile) == _shape(model):
                _restyle(tile, model, model_url, names[name])
            else:
                clone = _relabelled_copy(tile, model, model_url, names[name])
                if clone is None:
                    continue
                grid["children"][grid["children"].index(tile)] = clone
            done.append(name)
    return done


# //// Neoffice — the last item alone on its phone row takes the row (2026-09-14): an About page's five
# //// framed category tiles, on the two phone columns the page wrote itself, left a white cell beside
# //// the fifth inside the frame.
def _phone_template(block: dict) -> str | None:
    """The columns the phone lays a grid on: its own, else the tablet's, else the desktop's."""
    for key in ("mobileStyles", "tabletStyles", "baseStyles"):
        value = (block.get(key) or {}).get("gridTemplateColumns")
        if value:
            return value
    return None


def fill_last_phone_row(blocks: list) -> int:
    """In a plain grid of equal items, the last item alone on its phone row spans the row. A
    repeater's clones cannot be told apart and are left as they are. Returns the edit count."""
    edits = 0
    for block in _walk(blocks):
        if (block.get("baseStyles") or {}).get("display") != "grid" or _is_repeater(block):
            continue
        kids = [c for c in block.get("children") or [] if isinstance(c, dict)]
        columns = _tracks(_phone_template(block))
        if columns < 2 or len(kids) <= columns or len(kids) % columns != 1 or any(_placed(c) for c in kids):
            continue
        last = kids[-1].get("mobileStyles") or {}
        if "gridColumn" in last:
            continue
        last["gridColumn"] = "1 / -1"
        kids[-1]["mobileStyles"] = last
        edits += 1
    return edits


# //// Neoffice — the categories as one circle cut into parts (2026-09-15). A brand whose mark is a
# //// circle of segments — a wheel, a rosette, a pie — can show its categories in the shape of that
# //// mark: one circle, one part per category, each part on its own photograph, the mark in the
# //// middle. It is a way of showing three to six categories, not a drawing for one site: the brief
# //// picks it (design_brief.category_showcase) and every other site keeps its tiles.
WHEEL_GAP = 1.6      # the white day between two parts, in degrees
WHEEL_REACH = 75     # how far a part reaches before the circle clips it
WHEEL_MIN, WHEEL_MAX = 3, 6


def _wheel_point(index: float, count: int, reach: float) -> tuple[float, float]:
	"""A point at `reach` percent from the middle, in the direction of part `index`."""
	angle = math.radians(-90 + index * (360 / count))
	return 50 + reach * math.cos(angle), 50 + reach * math.sin(angle)


def _wheel_slice_path(index: int, count: int) -> str:
	"""The clip-path of one part, drawn from the middle of the circle out along its arc."""
	step = 360 / count
	start, end = -90 + index * step + WHEEL_GAP, -90 + (index + 1) * step - WHEEL_GAP
	points = ["50% 50%"]
	steps = max(2, int((end - start) / 6))
	for k in range(steps + 1):
		angle = math.radians(start + (end - start) * k / steps)
		points.append(f"{50 + WHEEL_REACH * math.cos(angle):.2f}% {50 + WHEEL_REACH * math.sin(angle):.2f}%")
	return "polygon(" + ", ".join(points) + ")"


def _tile_link(tile: dict) -> str:
	"""Where a tile leads: its own href, else the first link it carries."""
	for block in _walk([tile]):
		href = str((block.get("attributes") or {}).get("href") or "")
		if href:
			return href
	return ""


def _tile_label(tile: dict) -> tuple[str, dict]:
	"""The words a tile shows and the styles they are set in: its first text, empty when it has none."""
	texts = _texts(tile)
	if not texts:
		return "", {}
	return str(texts[0].get("innerHTML") or ""), dict(texts[0].get("baseStyles") or {})


def _wheel_parts(tiles: list, names: dict) -> list | None:
	"""(label, label styles, photograph, link) for each tile, or None when one of them has no
	photograph or nothing to say — a circle of parts needs every part."""
	parts = []
	for tile in tiles:
		name = _tile_category(tile, names) if names else None
		photo = _tile_photo(tile) or (names.get(name) if name else None)
		label, styles = _tile_label(tile)
		if not photo or not _plain(label):
			return None
		parts.append((label, styles, photo, _tile_link(tile)))
	return parts


def _rows_parts(rows: list, names: dict, template: dict) -> list | None:
	"""The parts a repeater's rows draw: each row's words, photograph and link, set in the face the
	template gives its words. None when a row has no picture or nothing to say."""
	_label, styles = _tile_label(template)
	parts = []
	for row in rows:
		label = str(row.get("title") or row.get("label") or row.get("name") or "")
		photo = str(row.get("photo") or row.get("image") or "") or names.get(_plain(label), "")
		if not _plain(label) or not photo:
			return None
		parts.append((label, styles, photo, str(row.get("url") or row.get("href") or "")))
	return parts


def _wheel_children(parts: list, hub_image: str) -> list:
	"""The parts of the circle, and the mark in the middle when the site has one."""
	count = len(parts)
	children = []
	for index, (label, styles, photo, href) in enumerate(parts):
		# the picture is pushed the other way, so its middle — where the subject is — lands inside the
		# part: framed towards the part, the top one showed the sky of its photograph (2026-09-15)
		frame_x, frame_y = _wheel_point(index + 0.5, count, -26)
		label_x, label_y = _wheel_point(index + 0.5, count, 33)
		children.append({
			"blockId": uuid.uuid4().hex[:10],
			"element": "a",
			"blockName": "wheel-part",
			"attributes": {"href": href} if href else {},
			"baseStyles": {
				"position": "absolute", "top": "0", "left": "0", "right": "0", "bottom": "0",
				"borderRadius": "50%", "clipPath": _wheel_slice_path(index, count),
				"backgroundImage": f"url({photo})", "backgroundSize": "cover",
				# each photograph is framed towards its own part, not towards the middle of the picture
				"backgroundPosition": f"{frame_x:.0f}% {frame_y:.0f}%",
				"textDecoration": "none",
				# the veil the words are read on, without a layer of its own
				"boxShadow": "inset 0 0 0 9999px rgba(0, 0, 0, 0.32)",
			},
			"children": [{
				"blockId": uuid.uuid4().hex[:10],
				"element": "span",
				"blockName": "wheel-label",
				"innerHTML": label,
				"baseStyles": {
					"position": "absolute", "left": f"{label_x:.2f}%", "top": f"{label_y:.2f}%",
					"transform": "translate(-50%, -50%)", "color": "#ffffff",
					"fontFamily": styles.get("fontFamily") or "inherit",
					"fontWeight": styles.get("fontWeight") or "700",
					"fontSize": "clamp(0.72rem, 0.5rem + 1.1vw, 1rem)",
					"letterSpacing": "0.1em", "textTransform": "uppercase", "whiteSpace": "nowrap",
					"textShadow": "0 2px 14px rgba(0, 0, 0, 0.7)", "pointerEvents": "none",
					# the Builder paints text with its block's picture (`.__text_block__ > *` inherits
					# background-image, for lettering cut out of a photograph): the words of a part
					# would carry the part's photograph as a dark patch behind them (2026-09-15)
					"backgroundImage": "none", "backgroundClip": "border-box",
				},
				"children": [],
			}],
		})
	if hub_image:
		children.append({
			"blockId": uuid.uuid4().hex[:10],
			"element": "div",
			"blockName": "wheel-hub",
			"baseStyles": {
				"position": "absolute", "left": "50%", "top": "50%", "width": "31%", "aspectRatio": "1",
				"transform": "translate(-50%, -50%)", "borderRadius": "50%", "background": "#ffffff",
				"display": "grid", "placeItems": "center", "boxShadow": "0 8px 28px rgba(0, 0, 0, 0.22)",
			},
			"children": [{
				"blockId": uuid.uuid4().hex[:10],
				"element": "img",
				"blockName": "wheel-mark",
				"attributes": {"src": hub_image, "alt": "", "loading": "lazy"},
				"baseStyles": {"width": "74%", "height": "auto", "display": "block"},
				"children": [],
			}],
		})
	return children


def _wheel_container(grid: dict) -> None:
	"""The grid becomes the circle: its rows and columns go, its box turns round."""
	base = grid.setdefault("baseStyles", {})
	for key in ("display", "gridAutoFlow", "alignItems", "justifyItems", *GRID_STYLE_KEYS):
		base.pop(key, None)
	for field in ("mobileStyles", "tabletStyles", "rawStyles"):
		styles = grid.get(field) or {}
		for key in ("display", "gridAutoFlow", *GRID_STYLE_KEYS):
			styles.pop(key, None)
	grid["classes"] = [c for c in (grid.get("classes") or []) if not c.startswith("u-grid")]
	# the parts are drawn one by one: nothing is cloned over rows any more
	grid.pop("isRepeaterBlock", None)
	grid.pop("dataKey", None)
	base.update({
		# the circle is the piece of the section, not a medallion in a corner
		"position": "relative", "width": "min(720px, 100%)", "aspectRatio": "1",
		"marginLeft": "auto", "marginRight": "auto", "borderRadius": "50%",
		"overflow": "hidden", "background": "#ffffff",
	})


def category_wheel(blocks: list, category_photos: dict, hub_image: str = "", data_rows: dict | None = None) -> int:
	"""The grid of category tiles, drawn as one circle cut into as many parts, each on its own
	photograph. The words and the links are kept, whether the page wrote the tiles one by one or
	clones one template over its data (repeater_rows). One grid per page — the one whose tiles are all
	named after a category, else the first that can be drawn. Returns 1 when one was turned."""
	names = {_plain(name): url for name, url in (category_photos or {}).items() if _plain(name)}
	candidates = []
	for grid in _walk(blocks):
		if not _is_grid(grid):
			continue
		tiles = [c for c in grid.get("children") or [] if isinstance(c, dict)]
		parts, named = None, False
		# one template cloned over the page's rows: the rows are the parts. The repeater may BE the
		# grid — unwrap_grid_wrappers hands it the columns so its clones are the items — or sit in it.
		holder = grid if _is_repeater(grid) else (tiles[0] if len(tiles) == 1 and tiles and _is_repeater(tiles[0]) else None)
		if holder is not None:
			rows = (data_rows or {}).get(str((holder.get("dataKey") or {}).get("key") or ""))
			template = tiles[0] if holder is grid and tiles else holder
			if rows and WHEEL_MIN <= len(rows) <= WHEEL_MAX:
				parts = _rows_parts(rows, names, template)
				named = True
		elif WHEEL_MIN <= len(tiles) <= WHEEL_MAX:
			parts = _wheel_parts(tiles, names)
			named = bool(names) and all(_tile_category(t, names) for t in tiles)
		if parts is None:
			continue
		candidates.append((named, grid, parts))
	if not candidates:
		return 0
	_named, grid, parts = next((c for c in candidates if c[0]), candidates[0])
	labels = {_plain(label) for label, _styles, _photo, _url in parts}
	grid["children"] = _wheel_children(parts, hub_image)
	_wheel_container(grid)
	_clear_around_the_wheel(blocks, grid, labels)
	return 1


def _decoration(block: dict) -> bool:
	"""A box drawn for the eye alone and as large as the circle: no words, no picture, no children."""
	if block.get("children") or _plain(block.get("innerHTML") or "") or _tile_photo(block):
		return False
	styles = block.get("baseStyles") or {}
	sizes = [str(styles.get(key) or "") for key in ("width", "height", "minHeight")]
	return any(re.match(r"^\s*([3-9]\d{2}|\d{4,})px", value) or re.match(r"^\s*([4-9]\d|100)v[wh]", value) for value in sizes)


def _clear_around_the_wheel(blocks: list, wheel: dict, labels: set) -> None:
	"""What the circle now says, said a second time beside it, goes.

	A page that composes the categories itself draws the same idea twice: a large empty circle
	behind, a ring of the category names around it, and the tiles this pass turns into the circle
	(2026-09-15). The names are on the parts, and the circle is the drawing: the decoration and the
	ring of names are removed from the section the wheel sits in."""
	parents = {}
	stack = [(b, None) for b in blocks if isinstance(b, dict)]
	while stack:
		node, parent = stack.pop()
		parents[id(node)] = parent
		for child in node.get("children") or []:
			if isinstance(child, dict):
				stack.append((child, node))
	section, node = None, wheel
	while node is not None:
		parent = parents.get(id(node))
		if parent is not None and str(parent.get("element") or "").lower() == "section":
			section = parent
			break
		node = parent
	section = section or parents.get(id(wheel))
	if section is None:
		return
	inside = {id(block) for block in _walk([wheel])}
	for parent in _walk([section]):
		# the parts of the circle carry the names: nothing is cleared inside it
		if id(parent) in inside:
			continue
		kept = []
		for child in parent.get("children") or []:
			if not isinstance(child, dict) or child is wheel or any(wheel is b for b in _walk([child])):
				kept.append(child)
				continue
			words = {_plain(t["innerHTML"]) for t in _texts(child)}
			ring = bool(words) and words <= labels and not _tile_photo(child)
			if _decoration(child) or ring:
				continue
			kept.append(child)
		parent["children"] = kept



# //// Neoffice ▼▼▼ — added (2026-09-15): one photograph, one place on a page.
def one_photo_once(blocks: list, photos: list[str]) -> list[str]:
    """A client photograph shown twice on the same page takes an unused one instead.

    The brief says each photograph is used at most once; a home opened on a skateboarder and
    showed the same skateboarder again, three sections down, beside its two-column statement
    (2026-09-15). Walked in reading order: the first showing keeps the picture, and a later one
    takes the first photograph of the page's own list that nothing shows yet. With none left the
    repeat stays — a duplicate reads better than an empty frame. Returns one line per swap."""
    spare = [url for url in (photos or []) if url]
    seen: set[str] = set()
    swaps: list[str] = []

    def replace(block: dict, old: str, new: str) -> None:
        if block.get("element") == "img":
            attributes = block.setdefault("attributes", {})
            if str(attributes.get("src") or "") == old:
                attributes["src"] = new
        styles = block.get("baseStyles") or {}
        background = str(styles.get("backgroundImage") or "")
        if old in background:
            styles["backgroundImage"] = background.replace(old, new)
            block["baseStyles"] = styles

    def walk(block) -> None:
        if not isinstance(block, dict):
            return
        for url in _photos_of(block):
            if url not in seen:
                seen.add(url)
                continue
            fresh = next((u for u in spare if u not in seen), None)
            if not fresh:
                continue
            replace(block, url, fresh)
            seen.add(fresh)
            swaps.append(f"a photograph shown twice replaced by {fresh.rsplit('/', 1)[-1]}")
        for child in block.get("children") or []:
            walk(child)

    for block in blocks or []:
        walk(block)
    return swaps


def _photos_of(block: dict) -> list[str]:
    """The photographs this block itself shows (not its children's)."""
    found = []
    if block.get("element") == "img":
        src = str((block.get("attributes") or {}).get("src") or "")
        if src and not src.startswith("data:"):
            found.append(src)
    m = URL_IN_BACKGROUND.search(str((block.get("baseStyles") or {}).get("backgroundImage") or ""))
    if m and not m.group(2).startswith("data:"):
        found.append(m.group(2))
    return found
# //// Neoffice ▲▲▲


# //// Neoffice ▼▼▼ — added (2026-09-15): the emblem is an ornament or it is nothing.
MARK_MIN_PX = 200


def drop_small_marks(blocks: list, mark: str) -> list[str]:
    """Removes the site's emblem where it was drawn small: a bullet, an icon beside a heading.

    The page brief offers the mark as a background layer, at least 280px across. Offered that,
    the model put a 30px copy of it in front of every section title, where it reads as a stray
    favicon (2026-09-15). A picture whose declared size is under MARK_MIN_PX, or which declares
    none at all, is not an ornament: it goes. One kept large enough stays. Returns one line per
    removal."""
    if not mark:
        return []
    removed: list[str] = []

    def size(block: dict) -> float:
        styles = {**(block.get("baseStyles") or {}), **(block.get("attributes") or {})}
        found = 0.0
        for key in ("width", "height", "maxWidth", "minWidth"):
            m = re.match(r"^\s*(\d+(?:\.\d+)?)\s*(px)?\s*$", str(styles.get(key) or ""))
            if m:
                found = max(found, float(m.group(1)))
        return found

    def walk(parent: dict) -> None:
        kids = [c for c in parent.get("children") or [] if isinstance(c, dict)]
        kept = []
        for child in kids:
            src = str((child.get("attributes") or {}).get("src") or "")
            if child.get("element") == "img" and src == mark and size(child) < MARK_MIN_PX:
                removed.append(f"the emblem drawn at {int(size(child)) or 'no'}px was removed")
                continue
            kept.append(child)
            walk(child)
        if len(kept) != len(kids):
            parent["children"] = kept

    for block in blocks or []:
        if isinstance(block, dict):
            walk(block)
    return removed


# //// Neoffice — a watermark that bleeds out of its section reads as a mistake, not a device.
# //// Measured on a live About page (2026-09-16): the model laid the site's logo as a 560px
# //// background layer at 8% opacity with right:-112px, so a fifth of the glyph was sliced off by
# //// the section's overflow:hidden and the rest lay across the column where the breadcrumb sits.
# //// The intent is right — a large, faint mark is a real editorial device — the placement is not.
# //// Pulling every negative offset back to 0 keeps the mark whole and inside its own section.
BLEED_SIDES = ("left", "right", "top", "bottom")


def settle_bleeding_marks(blocks: list, mark: str) -> list[str]:
    """Pulls a decorative copy of the site's mark back inside its section.

    Only touches an ABSOLUTELY positioned block whose background image is the mark: a photograph
    that bleeds on purpose, and anything the page positions in flow, are left alone. Returns one
    line per block moved."""
    if not mark:
        return []
    moved: list[str] = []

    def is_watermark(block: dict) -> bool:
        styles = block.get("baseStyles") or {}
        if str(styles.get("position") or "").strip().lower() != "absolute":
            return False
        return mark in str(styles.get("backgroundImage") or "")

    def walk(node) -> None:
        if isinstance(node, list):
            for child in node:
                walk(child)
            return
        if not isinstance(node, dict):
            return
        styles = node.get("baseStyles") or {}
        if is_watermark(node):
            pulled = []
            for side in BLEED_SIDES:
                found = re.match(r"^\s*(-\d+(?:\.\d+)?)\s*(px)?\s*$", str(styles.get(side) or ""))
                if found:
                    styles[side] = "0px"
                    pulled.append(f"{side} {found.group(1)}px")
            if pulled:
                node["baseStyles"] = styles
                moved.append("the emblem laid over the page was pulled back inside its section (" + ", ".join(pulled) + ")")
        for child in node.get("children") or []:
            walk(child)

    walk(blocks)
    return moved
# //// Neoffice ▲▲▲
