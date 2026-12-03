import ast
import contextlib
from html.parser import HTMLParser
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

import geopandas as gpd
import nbformat
import pandas as pd
import requests


PROJECT = Path(__file__).resolve().parent
NOTEBOOK = nbformat.read(PROJECT / "analysis.ipynb", as_version=4)
CODE = [cell.source for cell in NOTEBOOK.cells if cell.cell_type == "code"]
REFERENCE_RAW = pd.read_csv(PROJECT / "data/raw/311_sanitation_2024.csv")
TRACTS = gpd.read_file(PROJECT / "data/raw/cb_2024_42_tract_500k.zip")
TRACTS = TRACTS.loc[TRACTS["COUNTYFP"] == "101"].copy()


class ScriptSources(HTMLParser):
    def __init__(self):
        super().__init__()
        self.sources = []

    def handle_starttag(self, tag, attributes):
        if tag == "script":
            self.sources.extend(value for name, value in attributes if name == "src")


class LocalCalendarTests(unittest.TestCase):
    def execute(self, source, scope):
        with contextlib.redirect_stdout(io.StringIO()):
            exec(compile(source, "notebook_cell", "exec"), scope)

    def run_cleaning(self, timestamps):
        row = REFERENCE_RAW.dropna(subset=["lat", "lon"]).iloc[0]
        sample = pd.DataFrame([row.to_dict() for _ in timestamps])
        sample["cartodb_id"] = [f"row-{index}" for index in range(len(sample))]
        sample["service_request_id"] = [f"request-{index}" for index in range(len(sample))]
        sample["requested_datetime"] = timestamps
        scope = {
            "Path": Path,
            "pd": pd,
            "gpd": gpd,
            "json": json,
            "requests_raw": sample,
            "tracts": TRACTS,
            "start_date": "2024-01-01",
            "end_date": "2025-01-01",
            "analysis_timezone": "America/New_York",
            "service_categories": list(sample["service_name"].unique()),
        }
        previous = Path.cwd()
        with tempfile.TemporaryDirectory(prefix="musa5500-calendar-") as temporary:
            try:
                os.chdir(temporary)
                self.execute(CODE[3], scope)
            finally:
                os.chdir(previous)
        return scope["requests_clean"]

    def test_query_covers_the_full_local_calendar_year(self):
        scope = {"Path": Path, "pd": pd, "gpd": gpd, "requests": requests}
        self.execute(CODE[1], scope)
        self.execute(CODE[2], scope)
        self.assertIn("2024-01-01 05:00:00+00", scope["data_query"])
        self.assertIn("2025-01-01 05:00:00+00", scope["data_query"])

    def test_months_are_assigned_after_local_time_conversion(self):
        result = self.run_cleaning([
            "2024-03-01 04:30:00+00",
            "2024-07-01 03:30:00+00",
            "2024-11-01 03:30:00+00",
        ])
        self.assertEqual(result["month"].tolist(), [2, 6, 10])

    def test_year_filter_includes_both_local_midnight_boundaries(self):
        result = self.run_cleaning([
            "2024-01-01 04:59:59+00",
            "2024-01-01 05:00:00+00",
            "2025-01-01 04:59:59+00",
            "2025-01-01 05:00:00+00",
        ])
        self.assertEqual(result["cartodb_id"].tolist(), ["row-1", "row-2"])

    def test_another_interpreter_prints_a_note_instead_of_aborting(self):
        with patch.object(sys, "executable", "/another/platform/python"):
            self.execute(CODE[0], {})

    def test_dashboard_dependencies_are_local_files(self):
        parser = ScriptSources()
        dashboard = PROJECT / "results/dashboard.html"
        parser.feed(dashboard.read_text())
        self.assertGreaterEqual(len(parser.sources), 3)
        for source in parser.sources:
            parsed = urlsplit(source)
            self.assertFalse(parsed.scheme or parsed.netloc, source)
            self.assertTrue((dashboard.parent / parsed.path).is_file(), source)

    def test_rendered_site_excludes_internal_backups(self):
        for name in ["archive", "validation", "delivery"]:
            self.assertFalse((PROJECT / "docs" / name).exists(), name)

    def test_tract_composition_retains_counts_and_undefined_zero_shares(self):
        path = PROJECT / "results/tract_category_summary.csv"
        self.assertTrue(path.is_file(), "Tract composition output is missing.")
        table = pd.read_csv(path)
        counts = ["trash_recycling_count", "illegal_dumping_count", "sanitation_violation_count"]
        shares = [name.replace("_count", "_share") for name in counts]
        self.assertEqual(len(table), 408)
        self.assertTrue(table[counts].sum(axis=1).eq(table["request_count"]).all())
        positive = table["request_count"].gt(0)
        self.assertTrue(table.loc[positive, shares].sum(axis=1).sub(1).abs().lt(1e-10).all())
        self.assertTrue(table.loc[~positive, shares].isna().all().all())

    def test_share_map_masks_small_denominators_without_changing_data(self):
        definition = next((node for node in ast.parse(CODE[7]).body if isinstance(node, ast.FunctionDef) and node.name == "composition_map_percentages"), None)
        self.assertIsNotNone(definition, "A shared display function must protect proportion maps from small denominators.")
        scope = {}
        exec(compile(ast.Module(body=[definition], type_ignores=[]), "map_display", "exec"), scope)
        values = pd.DataFrame({"request_count": [0, 1, 29, 30, 100], "category_share": [float("nan"), 1.0, 0.8, 0.4, 0.0]})
        original = values.copy(deep=True)
        result = scope["composition_map_percentages"](values, "category_share", 30)
        self.assertTrue(result.iloc[:3].isna().all())
        self.assertEqual(result.iloc[3:].tolist(), [40.0, 0.0])
        pd.testing.assert_frame_equal(values, original)
        actual = pd.read_csv(PROJECT / "results/tract_category_summary.csv", dtype={"GEOID": str})
        displayed = scope["composition_map_percentages"](actual, "sanitation_violation_share", 30)
        self.assertTrue(displayed.loc[actual["GEOID"].eq("42101980300")].isna().all())
        self.assertEqual(int(displayed.notna().sum()), 365)


if __name__ == "__main__":
    unittest.main(verbosity=2)
