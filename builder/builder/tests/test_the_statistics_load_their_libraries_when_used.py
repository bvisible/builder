# //// Neoffice — added file (no upstream equivalent)
"""`builder.api` is loaded by every web worker; duckdb and pandas only serve the page of statistics (builder_analytics.py)."""

import subprocess
import sys
from unittest import TestCase

import frappe


class TestTheStatisticsLoadTheirLibrariesWhenUsed(TestCase):
	def test_the_api_loads_neither_duckdb_nor_pandas(self):
		code = "import sys, frappe, builder.api; print('LOADED', sorted({'duckdb', 'pandas', 'pyarrow'} & set(sys.modules)))"
		done = subprocess.run(
			[sys.executable, "-c", code],
			cwd=frappe.local.sites_path,
			capture_output=True,
			text=True,
			timeout=120,
		)
		self.assertIn("LOADED []", done.stdout, done.stderr[-800:])
