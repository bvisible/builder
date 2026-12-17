# //// Neoffice — added file (no upstream equivalent): every site's flat header and footer lists become its menus.
"""Give each site its menus at update time, so that opening the site editor never has to write them."""

from builder.site_menu import migrate


def execute():
	migrate.move_all()
