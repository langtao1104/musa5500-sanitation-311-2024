# Philadelphia sanitation-related 311 requests, 2024

**Author: Lang Tao**  
MUSA 5500 individual final project. Revised December 3, 2026.

The project analyzes the complete Philadelphia local-calendar 2024 for three categories: Illegal Dumping, Rubbish/Recyclable Material Collection, and Sanitation Violation.

## Main files

- [Executed analysis notebook](analysis.ipynb)
- [Rendered multi-page website](docs/index.html)
- [Three-page report](report.pdf)
- [Ten-slide presentation with speaker notes](docs/presentation.html)
- [Current raw snapshot](data/raw_local_2024/source_metadata.json)
- [Reviewed fingerprints](reviewed_snapshot.json)
- [Offline presentation backup](results/figures/dashboard_backup.png)

## Main findings

The study includes 58,234 requests. Trash and recycling collection contributes 28,042 (48.2%), illegal dumping 22,170, and sanitation violations 8,022. July has the largest total, 6,425. Trash and recycling peaks in January; the other two categories peak in July.

Spatial analysis matches 58,203 requests to 408 tracts, retaining four zero-request tracts. Twenty-eight records lack coordinates and three points do not match a tract. Tract 161 leads in counts (900) and tract 11.01 in land-area density (1,948.2 per km²). Illegal dumping contributes 56.2% of tract 161's selected requests, versus 38.1% citywide.

## Time basis and provenance

The year is midnight January 1, 2024 through midnight January 1, 2025, exclusive, in America/New_York. The API window is 2024-01-01 05:00:00+00 through 2025-01-01 05:00:00+00. Pandas converts timestamps to local time before extracting months, including daylight saving time.

The earlier UTC-year snapshot remains unchanged in data/raw/. The current snapshot is in data/raw_local_2024/. The corrected window removes three locally-2023 records and adds twelve late-2024 records. Current findings use 58,234 records.

The supplied local-year snapshot was collected in a one-off step that reused the earlier Census boundary ZIP byte for byte. The original transient command was not retained as a script. Notebook section 3 is the maintained reconstruction of that documented procedure: it uses the recorded queries, reproduces the metadata fields, and verifies a reused boundary against the reviewed hash. A fresh-acquisition regression test writes a new snapshot in an isolated temporary directory and compares its metadata with the supplied record, except for the new import timestamp. Existing originals are never rewritten.

Downloads are checked against API category counts before and after collection. A reviewed manifest independently freezes file sizes and SHA-256 hashes. Removing the current raw folder does not authorize silently accepting changed upstream data: a different download stops before saving or generating findings. New upstream bytes require a deliberate review and a new versioned snapshot.

## Reproduce locally

The course default is /opt/anaconda3/envs/geoai/bin/python and its python3 Jupyter kernel. The notebook prints the actual interpreter and versions. Other environments receive an advisory instead of a machine-specific assertion; required libraries must already be available.

1. Open this directory in VS Code or JupyterLab.
2. Open analysis.ipynb, select the intended kernel, restart, and run all cells.
3. Render the website and run the checks from this directory.

    QUARTO_PYTHON=/opt/anaconda3/envs/geoai/bin/python /usr/local/bin/quarto render
    /opt/anaconda3/envs/geoai/bin/python verify_project.py
    /opt/anaconda3/envs/geoai/bin/python verify_snapshot_safety.py
    /opt/anaconda3/envs/geoai/bin/python verify_local_calendar.py

The PDF is a three-page browser print of docs/report.html using the supplied report.css. Copy an updated PDF to docs/report.pdf after printing. No new Python environment or dependencies were installed for this revision; mapclassify was already installed.

## Charts and offline use

The interaction aggregates every request into 36 category-month rows. Drag over whole monthly points to update the category totals. With no brush, all months contribute. A UTC display scale stabilizes the month markers across browsers; it does not determine how requests are grouped.

The separate dashboard uses three pinned JavaScript files under results/vendor/, with licenses and source hashes. It needs no external CDN. The presentation also includes dashboard_backup.png for a static fallback. Notebook renderers may handle their embedded rich Altair output differently; the separate dashboard and static backup are the supported offline presentation paths.

Count and density maps use five Quantiles classes and label each leader. Category-composition maps use a common 0–100% scale, coloring the 365 tracts with at least 30 selected requests. Thirty-nine tracts with 1–29 requests and four zero-request tracts appear grey. This display threshold flags small denominators; it is not a significance test. The tables retain every tract's original counts and shares, and the count and density maps use the full spatial sample.

For the live dashboard, hover before brushing, then select months, and double-click to reset before hovering again. The brush overlay can intercept tooltips. The notebook's embedded renderer and presentation MathJax may still use external CDNs; the self-contained dashboard and static backup are the supported offline paths.

## Course methods

The homepage and [interactive tract explorer](explore.qmd) use the same reviewed data and findings. Rebuild their derived assets with `/opt/anaconda3/envs/geoai/bin/python build_map_explorer.py`, then render Quarto. The explorer uses Week 4A Altair geoshapes, projected identity maps, and tooltips. HTML/JavaScript controls provide metric, tract, and display-threshold selection using the existing local Vega libraries; they do not run a new statistical model or alter original records. Category shares default to a minimum of 30 requests, with an adjustable display-only threshold. Existing figures, report, and presentation scripts remain unchanged. Run `verify_map_explorer.py` for the additional data/export checks.

Week 4A covers 311 spatial joins, grouping, area normalization, and Quantiles maps. Week 9A/9B covers APIs and Census boundaries. Week 2B2 covers interval selection and cross-filtering; Week 11B covers Quarto and GitHub Pages. Local-time conversion is an explicit methodological supplement; hashes and atomic saves protect files.

The selected individual-project requirements are API collection and spatial/data analysis. Category-composition maps and linked Altair charts extend the comparison without adding a new data source.

## Published project

Repository: [langtao1104/musa5500-sanitation-311-2024](https://github.com/langtao1104/musa5500-sanitation-311-2024).

Website: [Philadelphia sanitation-related 311 requests, 2024](https://langtao1104.github.io/musa5500-sanitation-311-2024/).

GitHub Pages serves the rendered site from main and /docs. The public homepage, figures, and whole-month dashboard brush/reset were verified on December 3, 2026. For Canvas, use the repository and website URLs above, plus any separately requested report or presentation files. Canvas submission and presentation rehearsal remain student tasks.

## Sources

- [City of Philadelphia: 311 Service and Information Requests](https://opendataphilly.org/datasets/311-service-and-information-requests/)
- [Census Bureau: 2024 Pennsylvania census tract boundaries](https://www2.census.gov/geo/tiger/GENZ2024/shp/cb_2024_42_tract_500k.zip)
- [Census Bureau: 2024 TIGER/Line technical documentation](https://www2.census.gov/geo/pdfs/maps-data/data/tiger/tgrshp2024/TGRSHP2024_TechDoc.pdf)
