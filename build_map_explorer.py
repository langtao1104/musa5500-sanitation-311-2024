from pathlib import Path
import json
import math

import altair as alt
import geopandas as gpd
import mapclassify
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
import pandas as pd


PALETTE = ["#e4f1ee", "#badbd5", "#80b9b5", "#3b8e92", "#0d5c65"]
CATEGORIES = {
    "trash_recycling": "Trash and recycling",
    "illegal_dumping": "Illegal dumping",
    "sanitation_violation": "Sanitation violations",
}


def load_map_data(project_dir):
    project_dir = Path(project_dir)
    tracts = gpd.read_file(project_dir / "results/tract_requests.geojson")
    categories = pd.read_csv(
        project_dir / "results/tract_category_summary.csv",
        dtype={"GEOID": str, "NAME": str},
    )
    if not tracts["GEOID"].is_unique or not categories["GEOID"].is_unique:
        raise ValueError("Tract identifiers must be unique in both existing result files.")
    comparison = tracts[["GEOID", "request_count"]].merge(
        categories[["GEOID", "request_count"]],
        on="GEOID", how="outer", validate="one_to_one", indicator=True,
    )
    if not comparison["_merge"].eq("both").all():
        raise ValueError("Existing tract and category results do not cover the same identifiers.")
    if not comparison["request_count_x"].eq(comparison["request_count_y"]).all():
        raise ValueError("Existing tract and category counts disagree.")
    frame = tracts.merge(
        categories.drop(columns=["NAME", "request_count"]),
        on="GEOID", how="left", validate="one_to_one",
    ).to_crs(epsg=26918)
    if len(frame) != 408 or int(frame["request_count"].sum()) != 58203:
        raise ValueError("The map must retain the reviewed 408-tract, 58,203-request spatial sample.")
    count_columns = [name + "_count" for name in CATEGORIES]
    if not frame[count_columns].sum(axis=1).eq(frame["request_count"]).all():
        raise ValueError("Category counts do not sum to each tract's total.")
    frame["share_eligible"] = frame["request_count"].ge(30)
    frame["share_note"] = frame["share_eligible"].map({
        True: "Share colored: at least 30 requests.",
        False: "Share not colored: fewer than 30 requests.",
    })
    for name in CATEGORIES:
        frame[name + "_share"] = frame[name + "_share"].where(frame["request_count"].gt(0))
    return frame


def create_map_specs(frame):
    specs = {}
    for mode in ["count", "density", *CATEGORIES]:
        field = {"count": "request_count", "density": "requests_per_km2"}.get(mode, mode + "_share")
        tooltip = [
            alt.Tooltip("properties.NAME:N", title="Census tract"),
            alt.Tooltip("properties.request_count:Q", title="Total requests", format=","),
            alt.Tooltip("properties.requests_per_km2:Q", title="Requests per km² of land", format=",.1f"),
        ]
        if mode in CATEGORIES:
            tooltip += [
                alt.Tooltip("properties." + mode + "_count:Q", title=CATEGORIES[mode] + " requests", format=","),
                alt.Tooltip("properties." + field + ":Q", title=CATEGORIES[mode] + " share", format=".1%"),
                alt.Tooltip("properties.share_note:N", title="Small-sample rule"),
            ]
            color = alt.condition(
                "datum.properties.share_eligible",
                alt.Color("properties." + field + ":Q", scale=alt.Scale(domain=[0, 1], range=PALETTE), legend=None),
                alt.value("#dfe5e4"),
            )
        else:
            bins = [math.nextafter(float(value), math.inf) for value in mapclassify.Quantiles(frame[field], k=5).bins[:-1]]
            color = alt.Color(
                "properties." + field + ":Q",
                scale=alt.Scale(type="threshold", domain=bins, range=PALETTE), legend=None,
            )
        chart = (
            alt.Chart(alt.Data(name="tracts"))
            .mark_geoshape(stroke="white", strokeWidth=0.5)
            .encode(color=color, tooltip=tooltip)
            .project(type="identity", reflectY=True)
            .properties(width=720, height=580, description="Philadelphia sanitation requests by census tract, 2024")
            .configure_view(stroke=None)
        )
        specs[mode] = chart.to_dict()
    return specs


def build_map_assets(project_dir, output_dir):
    frame = load_map_data(project_dir)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    data = json.loads(frame.to_json(drop_id=True, na="null"))
    specs = create_map_specs(frame)
    metadata = {
        "matched_requests": 58203,
        "tract_count": 408,
        "share_eligible": int(frame["share_eligible"].sum()),
        "small_count_tracts": int(frame["request_count"].between(1, 29).sum()),
        "zero_count_tracts": int(frame["request_count"].eq(0).sum()),
        "palette": PALETTE,
        "rankings": {},
        "bounds": {},
    }
    for mode in specs:
        field = {"count": "request_count", "density": "requests_per_km2"}.get(mode, mode + "_share")
        eligible = frame if mode in {"count", "density"} else frame.loc[frame["share_eligible"]]
        leaders = eligible.sort_values([field, "GEOID"], ascending=[False, True]).head(5)
        metadata["rankings"][mode] = [
            {"geoid": row["GEOID"], "name": row["NAME"], "value": float(row[field]), "request_count": int(row["request_count"])}
            for _, row in leaders.iterrows()
        ]
        metadata["bounds"][mode] = (
            [float(frame[field].min()), *[float(value) for value in mapclassify.Quantiles(frame[field], k=5).bins]]
            if mode in {"count", "density"} else [0, 1]
        )
    for name, content in [("map-data.json", data), ("map-specs.json", specs), ("map-metadata.json", metadata)]:
        (output_dir / name).write_text(json.dumps(content, separators=(",", ":"), allow_nan=False) + "\n")
    with plt.rc_context({"svg.hashsalt": "musa5500-sanitation-2024", "font.family": "DejaVu Sans"}):
        figure, axis = plt.subplots(figsize=(6.6, 5.4), facecolor="#edf5f4")
        frame.plot(column="request_count", scheme="Quantiles", k=5, cmap=ListedColormap(PALETTE), linewidth=0.22, edgecolor="white", ax=axis)
        frame.loc[frame["NAME"].eq("161")].boundary.plot(ax=axis, color="#b95a3e", linewidth=1.3)
        axis.set_axis_off()
        axis.set_aspect("equal")
        figure.subplots_adjust(left=0.025, right=0.975, bottom=0.025, top=0.975)
        figure.savefig(output_dir / "overview-map.svg", transparent=True, metadata={"Date": None, "Description": "Actual tract totals; five Quantiles classes; tract 161 outlined."})
        plt.close(figure)
    return metadata


if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    result = build_map_assets(root, root / "results/explorer")
    print(json.dumps({"status": "PASS", "tracts": result["tract_count"], "matched_requests": result["matched_requests"], "map_modes": 5, "share_eligible": result["share_eligible"]}, indent=2))
