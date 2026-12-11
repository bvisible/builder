# //// Neoffice — added file (no upstream equivalent): our editor extension is shipped turned off, as every app plugin is.
"""Turn on our editor extension (`neoffice/editor`) on every site that has this app.

Upstream creates an app plugin's row turned off until a System Manager turns it on
(builder/plugins/app_plugins.py). Ours carries the Neoffice tools of the editor, so the
update turns it on, and `builder.site_ai.editor_extension.keep_on` keeps it on. A row
whose build is not on disk yet is created failed and keeps this setting until the build
comes. What it registers is still chosen by the key `builder_neoffice_plugin` (off).
"""

from builder.site_ai.editor_extension import turn_on


def execute():
	turn_on()
