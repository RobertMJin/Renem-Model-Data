"""Export and view HRUs inside a polygon defined by corner HRU IDs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import geopandas as gpd
import pandas as pd
from shapely.geometry import MultiPoint

from areas.common import (
    CRS_ALBERS,
    CRS_WGS84,
    hru_crop_demand_path,
    hru_crop_return_path,
    hru_crops_path,
    hru_dir,
    hru_elevation_path,
    hru_flow_path,
    hru_path,
    hru_soils_path,
    load_hrus,
)
from crop_return import RETURN_MAPPINGS
from rainfall_patterns import load_rainfall_pattern_hru_table
from view_areas import (
    RENEM_TOOLTIP_FIELDS,
    add_renem_solution_layers,
    load_renem_hru_results,
    merge_renem_solution,
)

ROOT = Path(__file__).resolve().parent
DEFAULT_EXPORTS = ROOT / "georef" / "exports"
DEFAULT_LAYER = "dwr_gsa_pajaro"
DEFAULT_CELL_SIZE = 120
DEFAULT_CROP_YEAR = 2023
DEFAULT_ETO_YEAR = 2025
DEFAULT_CROP_RETURN_YEAR = 2024
DEFAULT_CORNER_IDS = [11840, 9545, 10746, 10910]

PREFERRED_TOOLTIP_FIELDS = [
    "hru_id",
    "row",
    "col",
    "cell_id",
    "centroid_x",
    "centroid_y",
    "elevation_mean_m",
    "crop_label",
    "crop_return_proxy",
    "eto_annual_mm",
    "eto_spatial_support",
    "eto_status",
    "kc",
    "etc_annual_mm",
    "crop_demand_acre_ft",
    "crop_demand_status",
    "crop_return_proxy",
    "gross_return_usd_per_acre",
    "gross_return_usd",
    "crop_area_acres",
    "pi_i_usd_per_acre",
    "pi_i_usd",
    "pi_i_basis",
    "crop_return_status",
    "rain_expected_mm_yr",
    "hydgrp",
    "CN_s",
    "CN_l",
    "flow_dir",
    "flow_code",
    "flow_to_hru_id",
    "flow_drop_m",
    "flow_from_hru_ids",
    "flow_from_count",
    "is_sink",
    "is_source",
]

D8_CODES = {
    "E": 1,
    "SE": 2,
    "S": 4,
    "SW": 8,
    "W": 16,
    "NW": 32,
    "N": 64,
    "NE": 128,
}

SUBSET_VISUAL_LAYERS = [
    ("Crop / land use", "crop_legend", "tab20", True),
    ("Annual crop water demand", "crop_demand_acre_ft", "Blues", False),
    ("Compensation π_i", "pi_i_usd", "YlOrBr", False),
    ("Gross crop value", "gross_return_usd", "YlGn", False),
    ("Mean elevation", "elevation_mean_m", "terrain", False),
    ("Hydrologic soil group", "hydgrp", "Set1", True),
    ("Curve number", "CN_s", "YlOrRd", False),
    ("D8 flow direction", "flow_legend", "twilight", True),
]

LEGEND_POSITION_CSS = """
<style>
/* Keep choropleth legends on the lower-left so they do not cover the map. */
.leaflet-bottom.leaflet-right .legend {
  margin-right: 0 !important;
}
.leaflet-control-container .leaflet-bottom.leaflet-right {
  right: auto !important;
  left: 10px !important;
  bottom: 24px !important;
}
.leaflet-control-container .leaflet-bottom.leaflet-right .leaflet-control-attribution {
  position: fixed;
  right: 0;
  bottom: 0;
  left: auto;
}
.legend {
  max-height: 45vh;
  overflow-y: auto;
  font-size: 12px;
}
</style>
"""


def crop_code_definition(code: str) -> str:
    """Human-readable name for a DWR crop code (e.g. T-20 → Strawberry)."""
    key = str(code).strip().upper()
    if not key or key in {"NAN", "NONE"}:
        return ""
    mapping = RETURN_MAPPINGS.get(key)
    if mapping is None and "-" in key:
        mapping = RETURN_MAPPINGS.get(key.split("-", 1)[0])
    if mapping is None:
        return ""
    return str(mapping.get("crop_proxy", "") or "")


def format_crop_legend(code: object, proxy: object = None) -> str:
    """Legend entry like ``T-20: Strawberry``."""
    if code is None or (isinstance(code, float) and pd.isna(code)):
        return "No crop classification"
    text = str(code).strip()
    if not text or text.lower() in {"nan", "none"}:
        return "No crop classification"
    definition = ""
    if proxy is not None and not (isinstance(proxy, float) and pd.isna(proxy)):
        definition = str(proxy).strip()
    if not definition or definition.lower() in {"nan", "none"}:
        definition = crop_code_definition(text)
    return f"{text}: {definition}" if definition else text


def format_flow_legend(flow_dir: object, flow_code: object = None) -> str:
    """Legend entry like ``E (1)`` or ``sink (0)``."""
    if flow_dir is None or (isinstance(flow_dir, float) and pd.isna(flow_dir)):
        direction = "sink"
    else:
        direction = str(flow_dir).strip() or "sink"
    if flow_code is None or (isinstance(flow_code, float) and pd.isna(flow_code)):
        code = D8_CODES.get(direction, 0)
    else:
        code = int(flow_code)
    return f"{direction} ({code})"


def parse_hru_ids(value: str) -> list[int]:
    ids = [int(part.strip()) for part in value.split(",") if part.strip()]
    if len(ids) < 3:
        raise argparse.ArgumentTypeError("provide at least three comma-separated HRU IDs")
    if len(ids) != len(set(ids)):
        raise argparse.ArgumentTypeError("corner HRU IDs must be unique")
    return ids


def attribute_paths(
    exports_root: Path,
    layer_id: str,
    cell_size: int,
    crop_year: int,
    eto_year: int,
    crop_return_year: int,
) -> list[tuple[str, Path]]:
    directory = hru_dir(exports_root, layer_id, cell_size)
    return [
        ("crops", hru_crops_path(exports_root, layer_id, cell_size, crop_year)),
        (
            "crop demand",
            hru_crop_demand_path(exports_root, layer_id, cell_size, eto_year),
        ),
        (
            "crop return",
            hru_crop_return_path(
                exports_root, layer_id, cell_size, crop_return_year
            ),
        ),
        ("elevation", hru_elevation_path(exports_root, layer_id, cell_size)),
        ("soils", hru_soils_path(exports_root, layer_id, cell_size)),
        ("curve numbers", directory / f"hru_{cell_size}m_with_cn.geojson"),
        ("flow", hru_flow_path(exports_root, layer_id, cell_size)),
    ]


def merge_available_attributes(
    hrus: gpd.GeoDataFrame,
    paths: list[tuple[str, Path]],
) -> tuple[gpd.GeoDataFrame, list[str]]:
    """Merge non-geometry fields from available HRU module outputs."""
    result = hrus.copy()
    loaded: list[str] = []
    for label, path in paths:
        if not path.exists():
            continue
        module = gpd.read_file(path)
        if "hru_id" not in module.columns:
            continue
        if module["hru_id"].duplicated().any():
            module = module.drop_duplicates("hru_id")
        new_fields = [
            column
            for column in module.columns
            if column not in {"geometry", "hru_id"} and column not in result.columns
        ]
        if new_fields:
            result = result.merge(
                module[["hru_id", *new_fields]],
                on="hru_id",
                how="left",
                validate="one_to_one",
            )
        loaded.append(label)
    return gpd.GeoDataFrame(result, geometry="geometry", crs=hrus.crs), loaded


def select_hru_polygon(
    hrus: gpd.GeoDataFrame,
    corner_ids: list[int],
) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame, gpd.GeoDataFrame]:
    """Select HRUs whose centroids fall in the corner-ID convex hull."""
    if "hru_id" not in hrus.columns:
        raise ValueError("HRU layer must contain hru_id")

    metric = hrus.to_crs(CRS_ALBERS)
    corners = metric[metric["hru_id"].isin(corner_ids)].copy()
    found = set(corners["hru_id"].astype(int))
    missing = sorted(set(corner_ids) - found)
    if missing:
        raise ValueError(f"Unknown corner HRU ID(s): {', '.join(map(str, missing))}")

    points = [geometry.centroid for geometry in corners.geometry]
    hull = MultiPoint(points).convex_hull
    if hull.geom_type != "Polygon" or hull.area == 0:
        raise ValueError("Corner HRUs do not define a polygon with nonzero area")

    centroids = metric.geometry.centroid
    selected = metric[hull.covers(centroids)].copy()
    boundary = gpd.GeoDataFrame(
        {"name": ["HRU selection polygon"]},
        geometry=[hull],
        crs=CRS_ALBERS,
    )
    return selected, corners, boundary


def resolve_rainfall_dir(
    out_dir: Path,
    rainfall_dir: Path | None,
) -> Path | None:
    """Prefer an explicit rainfall dir; otherwise look under the subset."""
    if rainfall_dir is not None:
        return rainfall_dir
    candidates = [
        out_dir / "prism_rainfall",
        out_dir / "prism_rainfall" / "patterns_stratified_medoids",
    ]
    for candidate in candidates:
        if (candidate / "rainfall_pattern_vectors.csv").exists():
            return candidate
    return None


def merge_rainfall_patterns(
    hrus: gpd.GeoDataFrame,
    rainfall_dir: Path,
) -> tuple[gpd.GeoDataFrame, list[tuple[str, str]], list[str]]:
    """Join rainfall pattern centroid depths onto HRU polygons."""
    attrs, visual_layers, tooltip_fields = load_rainfall_pattern_hru_table(
        rainfall_dir
    )
    if "hru_id" not in hrus.columns:
        raise ValueError("HRU layer must contain hru_id")
    drop_cols = [c for c in attrs.columns if c != "hru_id" and c in hrus.columns]
    base = hrus.drop(columns=drop_cols, errors="ignore")
    merged = base.merge(attrs, on="hru_id", how="left", validate="one_to_one")
    return (
        gpd.GeoDataFrame(merged, geometry="geometry", crs=hrus.crs),
        visual_layers,
        tooltip_fields,
    )


def export_subset(
    selected: gpd.GeoDataFrame,
    corners: gpd.GeoDataFrame,
    boundary: gpd.GeoDataFrame,
    out_dir: Path,
    *,
    corner_ids: list[int],
    loaded_attributes: list[str],
    rainfall_visuals: list[tuple[str, str]] | None = None,
    rainfall_tooltip_fields: list[str] | None = None,
) -> tuple[Path, Path, Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    geojson_path = out_dir / "hru_subset.geojson"
    csv_path = out_dir / "hru_subset.csv"
    summary_path = out_dir / "hru_subset.summary.json"
    map_path = out_dir / "hru_subset_map.html"

    export = selected.to_crs(CRS_WGS84)
    if "flow_dir" in export.columns:
        export["flow_code"] = (
            export["flow_dir"].map(D8_CODES).fillna(0).astype("int16")
        )
    export.to_file(geojson_path, driver="GeoJSON")
    export.drop(columns="geometry").to_csv(csv_path, index=False)

    tooltip = [field for field in PREFERRED_TOOLTIP_FIELDS if field in export.columns]
    if rainfall_tooltip_fields:
        for field in rainfall_tooltip_fields:
            if field in export.columns and field not in tooltip:
                tooltip.append(field)
    for field in RENEM_TOOLTIP_FIELDS:
        if field in export.columns and field not in tooltip:
            tooltip.append(field)

    map_data = export.copy()
    if "flow_dir" in map_data.columns:
        map_data["flow_dir"] = map_data["flow_dir"].fillna("sink")
    if "crop_label" in map_data.columns:
        proxy = (
            map_data["crop_return_proxy"]
            if "crop_return_proxy" in map_data.columns
            else None
        )
        map_data["crop_legend"] = [
            format_crop_legend(code, prox)
            for code, prox in zip(
                map_data["crop_label"],
                proxy if proxy is not None else [None] * len(map_data),
            )
        ]
    if "flow_dir" in map_data.columns:
        codes = (
            map_data["flow_code"]
            if "flow_code" in map_data.columns
            else [None] * len(map_data)
        )
        map_data["flow_legend"] = [
            format_flow_legend(direction, code)
            for direction, code in zip(map_data["flow_dir"], codes)
        ]

    available_visuals = [
        (name, field, cmap, categorical)
        for name, field, cmap, categorical in SUBSET_VISUAL_LAYERS
        if field in map_data.columns
    ]
    rainfall_visuals = rainfall_visuals or []
    for name, field in rainfall_visuals:
        if field in map_data.columns:
            available_visuals.append((name, field, "PuBu", False))

    if not available_visuals:
        available_visuals = [("Grid row", "row", "viridis", False)]

    map_view = None
    for name, field, cmap, categorical in available_visuals:
        legend_kwds = {"caption": name}
        map_view = map_data.explore(
            m=map_view,
            name=name,
            column=field,
            cmap=cmap,
            categorical=categorical,
            legend=True,
            legend_kwds=legend_kwds,
            tooltip=tooltip,
            popup=tooltip,
            style_kwds={"fillOpacity": 0.75, "weight": 0.5},
        )

    boundary.to_crs(CRS_WGS84).boundary.explore(
        m=map_view,
        name="Selection boundary",
        color="red",
        style_kwds={"weight": 4},
    )
    corners.to_crs(CRS_WGS84).explore(
        m=map_view,
        name="Corner HRUs",
        color="#FF0000",
        tooltip=["hru_id", "row", "col"],
        style_kwds={"fillOpacity": 0.15, "weight": 3},
    )
    map_view = add_renem_solution_layers(map_view, map_data, tooltip)
    import folium
    from branca.element import Element

    map_view.get_root().header.add_child(Element(LEGEND_POSITION_CSS))
    folium.LayerControl(collapsed=False).add_to(map_view)
    map_view.fit_bounds(map_view.get_bounds())
    map_view.save(map_path)

    summary = {
        "selection": "centroids covered by convex hull of corner HRU centroids",
        "corner_hru_ids": corner_ids,
        "corner_grid_coordinates": [
            {
                "hru_id": int(row.hru_id),
                "row": int(row.row),
                "col": int(row.col),
            }
            for row in corners.sort_values("hru_id").itertuples()
        ],
        "selected_hru_count": len(selected),
        "attribute_modules_loaded": loaded_attributes,
        "toggleable_layers": [name for name, *_rest in available_visuals],
        "tooltip_fields": tooltip,
    }
    summary_path.write_text(json.dumps(summary, indent=2) + "\n")
    return geojson_path, csv_path, summary_path, map_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--layer", default=DEFAULT_LAYER)
    parser.add_argument("--cell-size", type=int, default=DEFAULT_CELL_SIZE)
    parser.add_argument("--crop-year", type=int, default=DEFAULT_CROP_YEAR)
    parser.add_argument("--eto-year", type=int, default=DEFAULT_ETO_YEAR)
    parser.add_argument(
        "--crop-return-year",
        type=int,
        default=DEFAULT_CROP_RETURN_YEAR,
    )
    parser.add_argument("--exports", type=Path, default=DEFAULT_EXPORTS)
    parser.add_argument(
        "--hru-ids",
        type=parse_hru_ids,
        default=DEFAULT_CORNER_IDS,
        help=(
            "comma-separated corner HRU IDs "
            f"(default: {','.join(map(str, DEFAULT_CORNER_IDS))})"
        ),
    )
    parser.add_argument(
        "--out",
        type=Path,
        help="output directory (default: .../hru_<size>m/subsets/<corner ids>)",
    )
    parser.add_argument(
        "--rainfall-dir",
        type=Path,
        help=(
            "directory with rainfall_patterns.csv and rainfall_pattern_vectors.csv "
            "(default: <out>/prism_rainfall if present)"
        ),
    )
    parser.add_argument(
        "--renem-solution-dir",
        type=Path,
        help=(
            "directory with renem_hru_results.csv from renem_optimize.py; "
            "highlights selected infiltration HRUs on the subset map"
        ),
    )
    args = parser.parse_args()

    source_path = hru_path(args.exports, args.layer, args.cell_size)
    hrus = load_hrus(args.exports, args.layer, args.cell_size)
    selected, corners, boundary = select_hru_polygon(hrus, args.hru_ids)

    selected, loaded = merge_available_attributes(
        selected,
        attribute_paths(
            args.exports,
            args.layer,
            args.cell_size,
            args.crop_year,
            args.eto_year,
            args.crop_return_year,
        ),
    )
    corner_key = "_".join(map(str, args.hru_ids))
    out_dir = args.out or (
        hru_dir(args.exports, args.layer, args.cell_size)
        / "subsets"
        / corner_key
    )

    rainfall_visuals: list[tuple[str, str]] = []
    rainfall_tooltip_fields: list[str] = []
    rainfall_dir = resolve_rainfall_dir(out_dir, args.rainfall_dir)
    if rainfall_dir is not None:
        selected, rainfall_visuals, rainfall_tooltip_fields = merge_rainfall_patterns(
            selected,
            rainfall_dir,
        )
        loaded = [*loaded, f"rainfall patterns ({rainfall_dir})"]

    renem_solution_dir = args.renem_solution_dir
    if renem_solution_dir is not None:
        renem_results = load_renem_hru_results(renem_solution_dir)
        selected = merge_renem_solution(selected, renem_results)
        loaded = [*loaded, f"ReNeM solution ({renem_solution_dir})"]

    outputs = export_subset(
        selected,
        corners,
        boundary,
        out_dir,
        corner_ids=args.hru_ids,
        loaded_attributes=loaded,
        rainfall_visuals=rainfall_visuals,
        rainfall_tooltip_fields=rainfall_tooltip_fields,
    )

    print(f"Source HRUs: {source_path}")
    print(f"Corner HRUs: {', '.join(map(str, args.hru_ids))}")
    print(f"Selected HRUs: {len(selected):,}")
    print(f"Attributes merged: {', '.join(loaded) if loaded else 'none'}")
    for output in outputs:
        print(f"Wrote {output}")


if __name__ == "__main__":
    main()
