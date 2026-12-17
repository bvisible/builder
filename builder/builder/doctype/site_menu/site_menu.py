# //// Neoffice — added file (no upstream equivalent): the menus of the site, one tree for every site of the bench.
# //// Taken from the shop's Commera Menu, so that a site has its menus with or without a shop.
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils.nestedset import NestedSet, get_ancestors_of

from builder.site_menu import MAX_DEPTH, changed, link_types, plain_text


class SiteMenu(NestedSet):
	"""A menu is a record without a parent; its entries are under it, ``MAX_DEPTH`` levels at most.

	The names are random and never change: the translations of a label are kept under the name of its entry.
	"""

	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		display_order: DF.Int
		enabled: DF.Check
		icon: DF.Data | None
		is_group: DF.Check
		lft: DF.Int
		link_type: DF.Data | None
		link_url: DF.Data | None
		link_value: DF.Data | None
		old_parent: DF.Link | None
		open_in_new_tab: DF.Check
		parent_site_menu: DF.Link | None
		rgt: DF.Int
		title: DF.Data
		website_profile: DF.Link | None
		with_branch: DF.Check
	# end: auto-generated types

	nsm_parent_field = "parent_site_menu"

	def validate(self):
		# every record of a menu may hold others: the tree refuses to save a "leaf" that has entries under it
		self.is_group = 1
		# //// Neoffice — a title is plain text: the templates print it as stored, so no markup may be kept in it
		self.title = plain_text(self.title)
		if not self.title:
			frappe.throw(_("Give this entry a name."))
		if not self.parent_site_menu:
			# a menu links nowhere by itself
			self.link_type = self.link_value = self.link_url = None
			return
		self.website_profile = None
		if self.link_url and not link_types.safe_address(self.link_url):
			frappe.throw(_("This address cannot be used for a link."))
		self.check_depth()

	def check_depth(self):
		above = len(get_ancestors_of("Site Menu", self.parent_site_menu)) + 1
		below = 0 if self.is_new() else height(self.name)
		if above + below > MAX_DEPTH:
			frappe.throw(_("A menu holds {0} levels of entries.").format(MAX_DEPTH))

	def on_update(self):
		super().on_update()
		changed(self.name)

	def on_trash(self):
		super().on_trash()
		changed(self.name)


def height(name: str) -> int:
	"""How many levels of entries stand under this one."""
	levels, parents = 0, [name]
	while parents := frappe.get_all("Site Menu", filters={"parent_site_menu": ("in", parents)}, pluck="name"):
		levels += 1
	return levels
