import argparse
import calendar
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
from urllib.parse import unquote, urlsplit

import nbformat
import numpy as np
import pandas as pd
from pypdf import PdfReader


class HTMLReferences(HTMLParser):
    def __init__(self):
        super().__init__()
        self.references = []

    def handle_starttag(self, tag, attributes):
        for name, value in attributes:
            if name in {"src", "href"} and value:
                self.references.append(value)


def verify_project(project, dashboard_path=None, report_path=None):
    metadata = json.loads(
        (project / "data/raw_local_2024/source_metadata.json").read_text()
    )
    reviewed = json.loads((project / "reviewed_snapshot.json").read_text())
    assert metadata["files"] == reviewed["files"]
    assert metadata["downloaded_records"] == reviewed["downloaded_records"]
    assert metadata["counts_before_download"] == reviewed["counts_by_category"]
    for item in metadata["files"]:
        body = (project / "data/raw_local_2024" / item["file"]).read_bytes()
        assert len(body) == item["bytes"], item["file"]
        assert hashlib.sha256(body).hexdigest() == item["sha256"], item["file"]
    assert metadata["analysis_timezone"] == reviewed["analysis_timezone"] == "America/New_York"
    assert "2024-01-01 05:00:00+00" in metadata["data_query"]
    assert "2025-01-01 05:00:00+00" in metadata["data_query"]
    assert metadata["row_limit_used"] is False
    assert "LIMIT" not in metadata["data_query"].upper()
    raw = pd.read_csv(
        project / "data/raw_local_2024/311_sanitation_2024.csv",
        dtype={"cartodb_id": str, "service_request_id": str},
    )
    assert len(raw) == metadata["downloaded_records"] == 58234
    assert raw["cartodb_id"].is_unique
    assert raw["service_request_id"].is_unique
    counts = (
        raw.groupby("service_name").size().reset_index(name="records")
        .sort_values("service_name").to_dict("records")
    )
    assert counts == metadata["counts_before_download"]
    assert counts == metadata["counts_after_download"]

    dates = pd.to_datetime(raw["requested_datetime"], utc=True).dt.tz_convert("America/New_York")
    assert dates.ge(pd.Timestamp("2024-01-01", tz="America/New_York")).all()
    assert dates.lt(pd.Timestamp("2025-01-01", tz="America/New_York")).all()
    expected_monthly = (
        raw.assign(month=dates.dt.month)
        .groupby(["month", "service_name"]).size()
        .reset_index(name="request_count")
        .sort_values(["month", "service_name"]).reset_index(drop=True)
    )
    monthly = pd.read_csv(project / "results/monthly_requests.csv")
    actual_monthly = (
        monthly[["month", "service_name", "request_count"]]
        .sort_values(["month", "service_name"]).reset_index(drop=True)
    )
    expected_monthly["month"] = expected_monthly["month"].astype("int64")
    pd.testing.assert_frame_equal(actual_monthly, expected_monthly)
    assert monthly["request_count"].sum() == len(raw)

    quality = json.loads((project / "results/data_quality.json").read_text())
    assert quality["raw_records"] == quality["temporal_records"] == len(raw)
    assert quality["matched_spatial_records"] == 58203
    assert quality["missing_coordinate_records"] == 28
    assert quality["out_of_range_coordinate_records"] == 0
    assert quality["excluded_coordinate_records"] == 28
    assert quality["analysis_timezone"] == "America/New_York"
    assert quality["unmatched_spatial_records"] == 3
    assert quality["multiple_tract_match_points"] == 0
    assert 58203 + 28 + 3 == len(raw)
    tracts = pd.read_csv(
        project / "results/tract_summary.csv",
        dtype={"GEOID": str, "NAME": str},
    )
    assert len(tracts) == 408 and tracts["GEOID"].is_unique
    assert tracts["GEOID"].str.startswith("42101").all()
    assert tracts["request_count"].sum() == quality["matched_spatial_records"]
    assert tracts["request_count"].eq(0).sum() == 4
    assert tracts["land_area_km2"].gt(0).all()
    np.testing.assert_allclose(
        tracts["requests_per_km2"],
        tracts["request_count"] / (tracts["ALAND"] / 1_000_000),
    )
    summary = json.loads((project / "results/summary.json").read_text())
    assert summary["raw_requests"] == len(raw)
    assert summary["spatial_requests"] == quality["matched_spatial_records"]
    assert summary["highest_count_tract"]["GEOID"] == "42101016100"
    assert summary["highest_density_tract"]["GEOID"] == "42101001101"
    assert summary["peak_month_count"] == 6425
    assert summary["lowest_month_count"] == 3463

    notebook = nbformat.read(project / "analysis.ipynb", as_version=4)
    nbformat.validate(notebook)
    code_cells = [cell for cell in notebook.cells if cell.cell_type == "code"]
    assert len(code_cells) == 10
    assert [cell.execution_count for cell in code_cells] == list(range(1, 11))
    assert all(cell.source.isascii() for cell in code_cells)
    assert not any(
        output.output_type == "error"
        for cell in code_cells for output in cell.outputs
    )
    environment_output = "".join(
        output.get("text", "") for output in code_cells[0].outputs
    )
    assert "Python executable:" in environment_output

    selected_dashboard = dashboard_path or project / "results/dashboard.vl.json"
    spec = json.loads(selected_dashboard.read_text())
    x_encoding = spec["vconcat"][0]["encoding"]["x"]
    assert x_encoding.get("scale", {}).get("type") == "utc", "The date axis must use UTC."
    assert any(
        value.get("field") == "month_name"
        for value in spec["vconcat"][0]["encoding"]["tooltip"]
    ), "Tooltip months must be independent of the browser timezone."
    assert spec["vconcat"][1]["transform"][0]["filter"]["param"] == "month_brush"
    assert spec["vconcat"][1]["encoding"]["x"]["aggregate"] == "sum"
    assert spec["vconcat"][1]["encoding"]["x"]["title"] == "Requests in selected months", (
        "The brush must be labeled as whole-month aggregation."
    )
    rows = next(iter(spec["datasets"].values()))
    assert len(rows) == 36
    assert sum(row["request_count"] for row in rows) == len(raw)
    assert all(
        row["month_name"] == calendar.month_name[row["month"]]
        for row in rows
    )

    selected_report = report_path or project / "report.pdf"
    pdf = PdfReader(selected_report)
    assert len(pdf.pages) == 3, "The final report must contain three pages."
    assert all(page.extract_text().strip() for page in pdf.pages)
    report_text = "\n".join(page.extract_text() for page in pdf.pages)
    for phrase in ["Introduction", "Methodology", "Results", "Conclusion", "58,234", "58,203", "Lang Tao", "Philadelphia local"]:
        assert phrase in report_text, phrase

    site = project / "docs"
    pages = [
        "index.html", "explore.html", "methods.html", "results.html", "conclusion.html",
        "analysis.html", "report.html", "presentation.html",
    ]
    assert not any((site / name).exists() for name in ["archive", "validation", "delivery"])
    checked_links = 0
    for name in pages:
        page = site / name
        assert page.is_file(), name
        parser = HTMLReferences()
        parser.feed(page.read_text())
        for reference in parser.references:
            parts = urlsplit(reference)
            if parts.scheme or parts.netloc or not parts.path:
                continue
            relative = unquote(parts.path)
            target = (
                site / relative.lstrip("/")
                if relative.startswith("/")
                else page.parent / relative
            )
            assert target.exists(), (name, reference)
            checked_links += 1
    assert (site / "analysis.ipynb").read_bytes() == (project / "analysis.ipynb").read_bytes()
    assert (site / "reviewed_snapshot.json").read_bytes() == (project / "reviewed_snapshot.json").read_bytes()
    assert (site / "report.pdf").read_bytes() == (project / "report.pdf").read_bytes()
    assert (site / "results/dashboard.vl.json").read_bytes() == (
        project / "results/dashboard.vl.json"
    ).read_bytes()
    return {
        "status": "PASS",
        "raw_records": len(raw),
        "spatial_records": quality["matched_spatial_records"],
        "tracts": len(tracts),
        "executed_notebook_cells": len(code_cells),
        "report_pages": len(pdf.pages),
        "website_pages": len(pages),
        "local_resource_links_checked": checked_links,
        "utc_chart_axis": True,
        "raw_hashes_verified": True,
        "analysis_timezone": "America/New_York",
        "local_calendar_year_verified": True,
        "reviewed_snapshot_verified": True,
        "whole_month_brush_labels": True,
        "monthly_counts_recomputed_from_raw": True,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dashboard", type=Path)
    parser.add_argument("--report", type=Path)
    arguments = parser.parse_args()
    result = verify_project(
        Path(__file__).resolve().parent,
        dashboard_path=arguments.dashboard,
        report_path=arguments.report,
    )
    print(json.dumps(result, indent=2))
