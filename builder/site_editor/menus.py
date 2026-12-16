# //// Neoffice — added file (no upstream equivalent): what the site editor's Menus screen asks and changes.
"""The menus of a site, for the editor. Every call checks who asks; an entry never leaves the menu it is named in."""

import frappe
from frappe import _

from builder.site_editor.permissions import only_for_editors
from builder.site_menu import MAX_DEPTH, changed, link_types, migrate, tree

CONFIG = "Website Header Footer Config"
VARIANT = "Website Header Footer Variant"
SHOWN = (("header_menu", "header"), ("footer_menu", "footer"))
WRITABLE = ("title", "enabled", "link_type", "link_value", "link_url", "open_in_new_tab", "with_branch")
# an app that shows a menu of the site elsewhere says where: {menu: the name of that place}
PLACES_HOOK = "site_menu_places"


@frappe.whitelist(methods=["POST"])
def overview(profile: str | None = None) -> dict:
	"""The sites, the menus of the one asked for and the two it shows. A site that still keeps flat lists gets its
	menus from them the first time it is opened here: the header and the footer stay what they were."""
	only_for_editors()
	# no site asked for: the one the editor's own visitor is looking at
	if profile is None:
		profile = shown_site()
	migrate.move_chrome(site_config(profile))
	config = site_config(profile)
	shown = {config.get(fieldname): place for fieldname, place in SHOWN if config.get(fieldname)}
	placed = places()
	own = "" if config.meta.issingle else config.name
	# where the main header and footer are seen nowhere (sites()), the menus of no site are the default site's too
	with_loose = bool(own) and own == default_site()
	menus = [
		menu
		for menu in frappe.get_all(
			"Site Menu",
			filters={"parent_site_menu": ("is", "not set")},
			fields=["name", "title", "website_profile"],
			order_by="lft",
		)
		if (menu.website_profile or "") == own
		or menu.name in placed
		or (with_loose and not menu.website_profile)
	]
	return {
		"sites": sites(),
		"site": own,
		"header_menu": config.get("header_menu"),
		"footer_menu": config.get("footer_menu"),
		"menus": [
			{
				"name": menu.name,
				"title": menu.title,
				"shown": shown.get(menu.name),
				"place": placed.get(menu.name, ""),
			}
			for menu in menus
		],
	}


def places() -> dict:
	"""{menu: where the site shows it beside its header and footer}, as the apps that do say it."""
	found = {}
	for method in frappe.get_hooks(PLACES_HOOK):
		for menu, label in (frappe.get_attr(method)() or {}).items():
			if menu:
				found[menu] = f"{found[menu]} · {label}" if menu in found else label
	return found


@frappe.whitelist()
def read(menu: str) -> dict:
	"""A menu as the editor draws it: every entry, the ones switched off too, with what it opens."""
	only_for_editors()
	title = own_menu(menu)
	rows = tree.entries(menu)
	addresses = link_types.addresses(rows)
	names = link_types.names(rows)
	kinds = link_types.kinds()
	hidden = link_types.hidden(rows)
	nodes = {
		row.name: {
			"name": row.name,
			"title": row.title,
			"enabled": row.enabled,
			# what it opens is switched off: the site leaves the entry out
			"hidden": row.name in hidden,
			"link_type": row.link_type or "",
			"link_value": row.link_value,
			"link_url": row.link_url,
			"open_in_new_tab": row.open_in_new_tab,
			"with_branch": row.with_branch,
			"branch_label": kinds.get(row.link_type, {}).get("branch_label", "") if row.with_branch else "",
			"kind_label": kinds.get(row.link_type, {}).get("label", ""),
			"link_label": names.get(row.name, ""),
			"url": addresses.get(row.name, ""),
			"children": [],
		}
		for row in rows
	}
	entries = []
	for row in rows:
		if row.parent_site_menu == menu:
			entries.append(nodes[row.name])
		elif row.parent_site_menu in nodes:
			nodes[row.parent_site_menu]["children"].append(nodes[row.name])
	return {"name": menu, "title": title, "levels": MAX_DEPTH, "entries": entries}


@frappe.whitelist(methods=["POST"])
def save_entry(menu: str, parent: str, values: dict | str, name: str | None = None) -> str:
	only_for_editors()
	own_menu(menu)
	within(menu, parent)
	values = frappe.parse_json(values)
	fields = {field: values.get(field) for field in WRITABLE if field in values}
	fields["title"] = (fields.get("title") or "").strip()
	if not fields["title"]:
		frappe.throw(_("Give this entry a name."))

	kind = fields.get("link_type") or None
	kinds = link_types.kinds()
	if kind and kind not in kinds:
		frappe.throw(_("This kind of link does not exist on this site."))
	if not kinds.get(kind, {}).get("branch"):
		fields["with_branch"] = 0
	fields["link_type"] = kind
	fields["link_url"] = fields.get("link_url") if kind == link_types.URL else None
	fields["link_value"] = fields.get("link_value") if kind and kind != link_types.URL else None

	if name:
		doc = entry_of(menu, name)
	else:
		doc = frappe.new_doc("Site Menu")
		doc.display_order = frappe.db.count("Site Menu", {"parent_site_menu": parent}) + 1
	doc.update(fields)
	doc.parent_site_menu = parent
	doc.save(ignore_permissions=True)
	return doc.name


@frappe.whitelist(methods=["POST"])
def move_entry(menu: str, name: str, parent: str, index: int) -> None:
	"""Put an entry under ``parent`` at ``index`` among the entries already there."""
	only_for_editors()
	own_menu(menu)
	within(menu, parent)
	doc = entry_of(menu, name)
	doc.parent_site_menu = parent
	doc.save(ignore_permissions=True)

	siblings = frappe.get_all(
		"Site Menu",
		filters={"parent_site_menu": parent, "name": ("!=", name)},
		pluck="name",
		order_by="display_order asc, lft asc",
	)
	siblings.insert(max(0, int(index)), name)
	for order, sibling in enumerate(siblings, 1):
		frappe.db.set_value("Site Menu", sibling, "display_order", order, update_modified=False)
	changed(menu)


@frappe.whitelist(methods=["POST"])
def delete_entry(menu: str, name: str) -> None:
	"""Remove an entry and everything under it."""
	only_for_editors()
	own_menu(menu)
	entry_of(menu, name)
	remove(name)


@frappe.whitelist(methods=["POST"])
def create_menu(title: str, profile: str | None = None) -> str:
	only_for_editors()
	title = (title or "").strip()
	if not title:
		frappe.throw(_("Give this menu a name."))
	doc = frappe.get_doc({"doctype": "Site Menu", "title": title, "website_profile": profile or None})
	return doc.insert(ignore_permissions=True).name


@frappe.whitelist(methods=["POST"])
def delete_menu(menu: str) -> None:
	only_for_editors()
	own_menu(menu)
	if menu in shown_menus() or menu in places():
		frappe.throw(_("The site shows this menu. Choose another one first."))
	remove(menu)


@frappe.whitelist()
def link_choices(text: str = "", profile: str | None = None) -> list:
	"""What an entry can open: every kind of link the site knows, with what matches ``text`` in the ones that hold
	records."""
	only_for_editors()
	found = []
	for kind, declared in link_types.kinds().items():
		search = declared.get("search")
		found.append(
			{
				"kind": kind,
				"label": declared["label"],
				"branch_label": declared.get("branch_label", ""),
				"items": search((text or "").strip(), profile or None) if search else [],
			}
		)
	return found


def sites() -> list:
	kept = []
	if frappe.db.exists("DocType", VARIANT):
		kept = frappe.get_all(VARIANT, pluck="name", order_by="name")
	found = [{"name": name, "label": name} for name in kept]
	# where the default site keeps its own header and footer, the main ones are seen nowhere
	if shown_site() and default_site() in kept:
		return found
	return [{"name": "", "label": _("Main site")}, *found]


def shown_site() -> str:
	"""The site visitors of this address see, when it keeps its own header and footer; "" for the main ones."""
	profile = getattr(frappe.local, "website_profile", None)
	if profile and frappe.db.exists("DocType", VARIANT) and frappe.db.exists(VARIANT, profile):
		return profile
	return ""


def default_site() -> str | None:
	"""The profile an address of no site answers with."""
	if not frappe.db.exists("DocType", "Website Profile"):
		return None
	return frappe.db.get_value("Website Profile", {"is_default": 1, "enabled": 1})


def site_config(profile: str | None):
	"""The header and footer of a site: its own when it has one, else the main site's."""
	if profile and frappe.db.exists("DocType", VARIANT) and frappe.db.exists(VARIANT, profile):
		return frappe.get_doc(VARIANT, profile)
	return frappe.get_single(CONFIG)


def shown_menus() -> set:
	"""The menus a site shows, on any of the bench's sites."""
	configs = [frappe.get_single(CONFIG)]
	if frappe.db.exists("DocType", VARIANT):
		configs += [frappe.get_doc(VARIANT, name) for name in frappe.get_all(VARIANT, pluck="name")]
	return {
		config.get(fieldname) for config in configs for fieldname, _place in SHOWN if config.get(fieldname)
	}


def own_menu(menu: str) -> str:
	"""The title of ``menu``, which has to be a menu (a record at the top of a tree)."""
	found = frappe.db.get_value("Site Menu", menu, ["title", "parent_site_menu"], as_dict=True)
	if not found or found.parent_site_menu:
		frappe.throw(_("This menu does not exist."))
	return found.title


def within(menu: str, name: str) -> None:
	"""``name`` has to be the menu or one of its entries."""
	if name != menu and name not in [row.name for row in tree.entries(menu)]:
		frappe.throw(_("This entry is not in this menu."))


def entry_of(menu: str, name: str):
	if name == menu:
		frappe.throw(_("This entry is not in this menu."))
	within(menu, name)
	return frappe.get_doc("Site Menu", name)


def remove(name: str) -> None:
	"""A record and everything under it, the deepest first: a tree refuses to lose an entry that still has some."""
	for row in sorted(tree.entries(name), key=lambda row: row.lft, reverse=True):
		frappe.delete_doc("Site Menu", row.name, ignore_permissions=True)
	frappe.delete_doc("Site Menu", name, ignore_permissions=True)
