from pathlib import Path
import hashlib
from bisect import bisect_right
import importlib.util
import json
import shutil
import tempfile
import unittest

import pandas as pd


ROOT = Path(__file__).resolve().parent
BUILDER = ROOT / "build_map_explorer.py"


class MapExplorerTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(BUILDER.is_file(), "The interactive map builder is not implemented.")
        spec = importlib.util.spec_from_file_location("map_builder", BUILDER)
        self.builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.builder)

    def test_spatial_sample_and_leaders_are_preserved(self):
        frame = self.builder.load_map_data(ROOT)
        self.assertEqual(len(frame), 408)
        self.assertEqual(int(frame["request_count"].sum()), 58203)
        self.assertEqual(int(frame["request_count"].eq(0).sum()), 4)
        self.assertEqual(frame.crs.to_epsg(), 26918)
        count_leader = frame.loc[frame["request_count"].idxmax()]
        density_leader = frame.loc[frame["requests_per_km2"].idxmax()]
        self.assertEqual((count_leader["NAME"], count_leader["request_count"]), ("161", 900))
        self.assertEqual((density_leader["NAME"], density_leader["request_count"]), ("11.01", 339))
        self.assertAlmostEqual(density_leader["requests_per_km2"], 1948.1527, places=3)

    def test_category_values_use_each_tract_denominator(self):
        frame = self.builder.load_map_data(ROOT).set_index("NAME")
        self.assertEqual(frame.loc["161", "illegal_dumping_count"], 506)
        self.assertAlmostEqual(frame.loc["161", "illegal_dumping_share"], 506 / 900)
        self.assertEqual(frame.loc["11.01", "illegal_dumping_count"], 205)
        self.assertAlmostEqual(frame.loc["11.01", "illegal_dumping_share"], 205 / 339)
        self.assertAlmostEqual(frame.loc["9803", "sanitation_violation_share"], 1)

    def test_exact_quantile_boundary_keeps_the_static_map_class(self):
        specs = self.builder.create_map_specs(self.builder.load_map_data(ROOT))
        thresholds = specs["count"]["encoding"]["color"]["scale"]["domain"]
        self.assertEqual(bisect_right(thresholds, 97), 1)

    def test_small_denominators_and_zero_tracts_are_retained(self):
        frame = self.builder.load_map_data(ROOT)
        self.assertEqual(int(frame["share_eligible"].sum()), 365)
        self.assertEqual(int(frame["request_count"].between(1, 29).sum()), 39)
        self.assertFalse(frame.loc[frame["request_count"].eq(29), "share_eligible"].any())
        self.assertTrue(frame.loc[frame["request_count"].eq(30), "share_eligible"].all())
        share_columns = ["trash_recycling_share", "illegal_dumping_share", "sanitation_violation_share"]
        self.assertTrue(frame.loc[frame["request_count"].eq(0), share_columns].isna().all().all())

    def test_duplicate_course_data_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            fixture = Path(temporary)
            (fixture / "results").mkdir()
            for name in ["tract_requests.geojson", "tract_category_summary.csv"]:
                shutil.copy2(ROOT / "results" / name, fixture / "results" / name)
            path = fixture / "results/tract_category_summary.csv"
            frame = pd.read_csv(path, dtype={"GEOID": str, "NAME": str})
            pd.concat([frame, frame.iloc[[0]]], ignore_index=True).to_csv(path, index=False)
            with self.assertRaises(ValueError):
                self.builder.load_map_data(fixture)

    def test_export_keeps_all_tracts_and_missing_shares(self):
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary)
            self.builder.build_map_assets(ROOT, destination)
            data = json.loads((destination / "map-data.json").read_text())
            self.assertEqual(len(data["features"]), 408)
            self.assertEqual(sum(item["properties"]["request_count"] for item in data["features"]), 58203)
            zeros = [item for item in data["features"] if item["properties"]["request_count"] == 0]
            self.assertEqual(len(zeros), 4)
            self.assertTrue(all(item["properties"]["illegal_dumping_share"] is None for item in zeros))
            self.assertGreater((destination / "overview-map.svg").stat().st_size, 10000)

    def test_export_has_five_distinct_map_modes_and_correct_rankings(self):
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary)
            self.builder.build_map_assets(ROOT, destination)
            specs = json.loads((destination / "map-specs.json").read_text())
            metadata = json.loads((destination / "map-metadata.json").read_text())
            self.assertEqual(set(specs), {"count", "density", "trash_recycling", "illegal_dumping", "sanitation_violation"})
            self.assertEqual(metadata["rankings"]["count"][0]["name"], "161")
            self.assertEqual(metadata["rankings"]["density"][0]["name"], "11.01")
            self.assertEqual(metadata["matched_requests"], 58203)
            for mode in ["trash_recycling", "illegal_dumping", "sanitation_violation"]:
                self.assertTrue(all(row["request_count"] >= 30 for row in metadata["rankings"][mode]))
                self.assertEqual(specs[mode]["encoding"]["color"]["condition"]["scale"]["domain"], [0, 1])

    def test_builder_does_not_rewrite_existing_results(self):
        sources = [ROOT / "results" / name for name in ["tract_requests.geojson", "tract_category_summary.csv", "tract_summary.csv"]]
        before = [hashlib.sha256(path.read_bytes()).hexdigest() for path in sources]
        with tempfile.TemporaryDirectory() as temporary:
            self.builder.build_map_assets(ROOT, Path(temporary))
        self.assertEqual(before, [hashlib.sha256(path.read_bytes()).hexdigest() for path in sources])


if __name__ == "__main__":
    unittest.main(verbosity=2)
