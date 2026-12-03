import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

import geopandas as gpd
import nbformat
import pandas as pd


PROJECT = Path(__file__).resolve().parent
NOTEBOOK = nbformat.read(PROJECT / "analysis.ipynb", as_version=4)
CODE = [cell.source for cell in NOTEBOOK.cells if cell.cell_type == "code"]
METADATA = json.loads((PROJECT / "data/raw_local_2024/source_metadata.json").read_text())
RAW = pd.read_csv(
    PROJECT / "data/raw_local_2024/311_sanitation_2024.csv",
    dtype={"cartodb_id": str, "service_request_id": str},
)
BOUNDARY_BYTES = (PROJECT / "data/raw_local_2024/cb_2024_42_tract_500k.zip").read_bytes()
TRACTS = gpd.read_file(PROJECT / "data/raw_local_2024/cb_2024_42_tract_500k.zip")
TRACTS = TRACTS.loc[TRACTS["COUNTYFP"] == "101"].copy()


class Response:
    def __init__(self, content=b"", rows=None):
        self.content = content
        self.rows = rows

    def raise_for_status(self):
        pass

    def json(self):
        return {"rows": self.rows}


class SnapshotSafetyTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="musa5500-safety-")
        self.addCleanup(self.temporary.cleanup)
        self.previous_directory = Path.cwd()
        os.chdir(self.temporary.name)
        self.addCleanup(os.chdir, self.previous_directory)
        Path("reviewed_snapshot.json").write_text(
            json.dumps({"files": METADATA["files"]})
        )

    def scope(self):
        return {
            "Path": Path,
            "pd": pd,
            "gpd": gpd,
            "json": json,
            "data_directory": Path("data"),
            "carto_endpoint": METADATA["carto_endpoint"],
            "boundary_url": METADATA["boundary_source"],
            "service_categories": list(RAW["service_name"].unique()),
            "start_date": "2024-01-01",
            "end_date": "2025-01-01",
            "analysis_timezone": "America/New_York",
            "tracts": TRACTS,
        }

    def execute(self, source, scope):
        with contextlib.redirect_stdout(io.StringIO()):
            exec(compile(source, "analysis.ipynb", "exec"), scope)

    def test_reviewed_local_snapshot_is_accepted(self):
        Path("data/raw_local_2024").mkdir(parents=True)
        for name in [item["file"] for item in METADATA["files"]] + ["source_metadata.json"]:
            Path("data/raw_local_2024", name).write_bytes((PROJECT / "data/raw_local_2024" / name).read_bytes())
        scope = self.scope()
        self.execute(CODE[2], scope)
        self.assertEqual(len(scope["requests_raw"]), 58234)

    def test_stable_but_changed_download_stops_before_saving(self):
        changed = RAW.copy()
        changed.loc[0, "lat"] = float(changed.loc[0, "lat"]) + 0.00001
        csv_bytes = changed.to_csv(index=False).encode()

        def get(url, params=None, timeout=None):
            if url == METADATA["boundary_source"]:
                return Response(content=BOUNDARY_BYTES)
            if params.get("format") == "csv":
                return Response(content=csv_bytes)
            return Response(rows=METADATA["counts_before_download"])

        scope = self.scope()
        scope["requests"] = SimpleNamespace(get=get)
        with self.assertRaisesRegex(ValueError, "reviewed snapshot"):
            self.execute(CODE[2], scope)
        self.assertFalse(Path("data/raw_local_2024").exists())
        self.assertFalse(Path("results").exists())

    def test_duplicate_identifiers_report_specific_counts(self):
        scope = self.scope()
        scope["requests_raw"] = pd.concat([RAW.iloc[:1], RAW.iloc[:1]], ignore_index=True)
        with self.assertRaisesRegex(ValueError, '"duplicate_source_row_ids": 1') as caught:
            self.execute(CODE[3], scope)
        self.assertIn('"duplicate_request_ids": 1', str(caught.exception))

    def test_multiple_tract_matches_report_affected_points(self):
        scope = self.scope()
        sample = RAW.dropna(subset=["lat", "lon"]).iloc[:3].copy()
        scope["requests_raw"] = sample
        scope["service_categories"] = list(sample["service_name"].unique())

        def duplicate_match(points, polygons, how, predicate):
            joined = points.copy()
            joined["GEOID"] = "42101000100"
            joined["NAME"] = "1"
            return pd.concat([joined, joined.iloc[:1]])

        scope["gpd"] = SimpleNamespace(
            GeoDataFrame=gpd.GeoDataFrame,
            points_from_xy=gpd.points_from_xy,
            sjoin=duplicate_match,
        )
        with self.assertRaisesRegex(ValueError, "1 request point"):
            self.execute(CODE[3], scope)


if __name__ == "__main__":
    unittest.main(verbosity=2)
