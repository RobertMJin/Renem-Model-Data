"""View one or more cached area boundaries on a map."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

import geopandas as gpd
import pandas as pd

from areas.common import (
    CRS_WGS84,
    load_export,
    load_grid,
    load_hru_cn,
    load_hru_crop_demand,
    load_hru_crop_return,
    load_hru_crops,
    load_hru_elevation,
    load_hru_flow,
    load_hru_soils,
)
from areas.registry import list_layers
from rainfall_patterns import load_rainfall_pattern_hru_table

ROOT = Path(__file__).resolve().parent
DEFAULT_OUT = ROOT / "georef" / "exports"
DEFAULT_MAP = DEFAULT_OUT / "areas_map.html"

DEFAULT_LAYERS = ["dwr_gsa_pajaro", "dwr_gsa_pajaro_hru_crops"]
DEFAULT_GRID_CELL_SIZE = 120
DEFAULT_CROP_YEAR = 2023
DEFAULT_ETO_YEAR = 2025
DEFAULT_CROP_RETURN_YEAR = 2024

HRU_COMMON_FIELDS = [
    "hru_id",
    "centroid_x",
    "centroid_y",
    "centroid_lon",
    "centroid_lat",
]

HRU_CROP_FIELDS = HRU_COMMON_FIELDS + ["dominant_crop"]

HRU_ELEVATION_FIELDS = HRU_COMMON_FIELDS + [
    "elevation_mean_m",
    "elevation_min_m",
    "elevation_max_m",
    "elevation_pixel_count",
    "elevation_coverage",
]

HRU_SOIL_FIELDS = HRU_COMMON_FIELDS + [
    "hydgrp",
    "soil_area_m2",
    "soil_frac",
    "soil_coverage_m2",
    "soil_coverage_frac",
    "soil_group_count",
]

HRU_FLOW_FIELDS = HRU_COMMON_FIELDS + [
    "flow_dir",
    "flow_to_hru_id",
    "flow_drop_m",
    "flow_from_hru_ids",
    "flow_from_count",
    "is_sink",
    "is_source",
]

HRU_CN_FIELDS = HRU_COMMON_FIELDS + [
    "dwr_crop_code",
    "cn_cover",
    "cn_source_table",
    "cn_hsg",
    "CN_s",
    "S_s_inch",
    "CN_l",
    "S_l_inch",
    "cn_status",
]

HRU_CROP_DEMAND_FIELDS = HRU_COMMON_FIELDS + [
    "crop_label",
    "dwr_crop_code",
    "hru_area_m2",
    "eto_year",
    "eto_annual_mm",
    "eto_valid_days",
    "eto_spatial_support",
    "eto_status",
    "kc",
    "etc_annual_mm",
    "crop_demand_m3",
    "crop_demand_acre_ft",
    "crop_demand_status",
]

RENEM_RESULTS_CSV = "renem_hru_results.csv"
RENEM_SUMMARY_JSON = "renem_solution_summary.json"
RENEM_TOOLTIP_FIELDS = [
    "renem_selected",
    "renem_eligible",
    "renem_demand_af",
    "renem_opportunity_usd",
    "renem_annual_recharge_af",
    "renem_annual_rebate_af",
    "renem_rebate_usd",
]

HRU_CROP_RETURN_FIELDS = HRU_COMMON_FIELDS + [
    "crop_label",
    "crop_return_proxy",
    "crop_return_report_year",
    "gross_return_usd_per_acre",
    "gross_return_usd",
    "crop_area_acres",
    "land_rent_usd_per_acre",
    "gross_share",
    "pi_i_usd_per_acre",
    "pi_i_usd",
    "pi_i_basis",
    "crop_return_basis",
    "crop_return_status",
]


@dataclass
class LayerSpec:
    layer_id: str
    artifact: str = "boundary"
    display_name: str | None = None
    kind: str = "polygon"
    grid_cell_size: int | None = None
    crop_year: int | None = None
    data_year: int | None = None
    explore_kwargs: dict | None = None
    plot_kwargs: dict | None = None


def _pvhm_inactive(out_root: Path) -> gpd.GeoDataFrame:
    pvhm = load_export(out_root, "pvhm", "boundary")
    if "ACTIVE_MOD" not in pvhm.columns:
        return gpd.GeoDataFrame(geometry=[], crs=pvhm.crs)
    return pvhm[pvhm["ACTIVE_MOD"] == 0]


LAYER_REGISTRY: dict[str, LayerSpec] = {
    "pvhm": LayerSpec(
        layer_id="pvhm",
        display_name="PVHM active",
        kind="polygon",
        explore_kwargs={"column": "ACTIVE_MOD", "cmap": "Set2"},
        plot_kwargs={"column": "ACTIVE_MOD", "cmap": "Set2", "edgecolor": "black", "legend": True},
    ),
    "pvhm_inactive": LayerSpec(
        layer_id="pvhm",
        display_name="PVHM inactive",
        kind="polygon",
        explore_kwargs={"color": "lightgray", "style_kwds": {"fillOpacity": 0.25}},
        plot_kwargs={"color": "lightgray", "edgecolor": "gray"},
    ),
    "pvhm_bbox": LayerSpec(
        layer_id="pvhm",
        artifact="bbox",
        display_name="PVHM model bbox",
        kind="outline",
        explore_kwargs={"color": "red", "style_kwds": {"fillOpacity": 0.05}},
        plot_kwargs={"facecolor": "none", "edgecolor": "red", "linewidth": 2},
    ),
    "dwr_gsa_pajaro": LayerSpec(
        layer_id="dwr_gsa_pajaro",
        display_name="DWR GSA Pajaro",
        kind="outline",
        explore_kwargs={"color": "blue", "style_kwds": {"fillOpacity": 0.08}},
        plot_kwargs={"facecolor": "none", "edgecolor": "blue", "linewidth": 2},
    ),
    "dwr_gsa_pajaro_bbox": LayerSpec(
        layer_id="dwr_gsa_pajaro",
        artifact="bbox",
        display_name="DWR GSA bbox",
        kind="outline",
        explore_kwargs={"color": "navy", "style_kwds": {"fillOpacity": 0.0}},
        plot_kwargs={"facecolor": "none", "edgecolor": "navy", "linewidth": 1.5, "linestyle": "--"},
    ),
    "pvhm_grid": LayerSpec(
        layer_id="pvhm",
        artifact="grid",
        grid_cell_size=DEFAULT_GRID_CELL_SIZE,
        display_name="PVHM 120m grid",
        kind="grid",
        explore_kwargs={"color": "#333333", "style_kwds": {"fillOpacity": 0.05, "weight": 0.4}},
        plot_kwargs={"facecolor": "none", "edgecolor": "black", "linewidth": 0.15, "alpha": 0.6},
    ),
    "dwr_gsa_pajaro_grid": LayerSpec(
        layer_id="dwr_gsa_pajaro",
        artifact="grid",
        grid_cell_size=DEFAULT_GRID_CELL_SIZE,
        display_name="DWR GSA 120m grid",
        kind="grid",
        explore_kwargs={"color": "#333333", "style_kwds": {"fillOpacity": 0.05, "weight": 0.4}},
        plot_kwargs={"facecolor": "none", "edgecolor": "black", "linewidth": 0.15, "alpha": 0.6},
    ),
    "pvhm_hru_crops": LayerSpec(
        layer_id="pvhm",
        artifact="hru_crops",
        grid_cell_size=DEFAULT_GRID_CELL_SIZE,
        crop_year=DEFAULT_CROP_YEAR,
        display_name="PVHM HRU crops",
        kind="hru_crops",
        explore_kwargs={"column": "dominant_crop", "cmap": "tab20", "legend": False},
        plot_kwargs={"column": "dominant_crop", "cmap": "tab20", "edgecolor": "none", "legend": False},
    ),
    "dwr_gsa_pajaro_hru_crops": LayerSpec(
        layer_id="dwr_gsa_pajaro",
        artifact="hru_crops",
        grid_cell_size=DEFAULT_GRID_CELL_SIZE,
        crop_year=DEFAULT_CROP_YEAR,
        display_name="DWR GSA HRU crops",
        kind="hru_crops",
        explore_kwargs={"column": "dominant_crop", "cmap": "tab20", "legend": False},
        plot_kwargs={"column": "dominant_crop", "cmap": "tab20", "edgecolor": "none", "legend": False},
    ),
    "dwr_gsa_pajaro_hru_elevation": LayerSpec(
        layer_id="dwr_gsa_pajaro",
        artifact="hru_elevation",
        grid_cell_size=DEFAULT_GRID_CELL_SIZE,
        display_name="DWR GSA HRU mean elevation (m)",
        kind="hru_elevation",
        explore_kwargs={
            "column": "elevation_mean_m",
            "cmap": "terrain",
            "legend": True,
            "style_kwds": {"fillOpacity": 0.8, "weight": 0.15},
        },
        plot_kwargs={
            "column": "elevation_mean_m",
            "cmap": "terrain",
            "edgecolor": "none",
            "legend": True,
        },
    ),
    "dwr_gsa_pajaro_hru_soils": LayerSpec(
        layer_id="dwr_gsa_pajaro",
        artifact="hru_soils",
        grid_cell_size=DEFAULT_GRID_CELL_SIZE,
        display_name="DWR GSA HRU hydrologic soil group",
        kind="hru_soils",
        explore_kwargs={
            "column": "hydgrp",
            "cmap": "Set1",
            "categorical": True,
            "legend": True,
            "style_kwds": {"fillOpacity": 0.8, "weight": 0.15},
        },
        plot_kwargs={
            "column": "hydgrp",
            "cmap": "Set1",
            "categorical": True,
            "edgecolor": "none",
            "legend": True,
        },
    ),
    "dwr_gsa_pajaro_hru_flow": LayerSpec(
        layer_id="dwr_gsa_pajaro",
        artifact="hru_flow",
        grid_cell_size=DEFAULT_GRID_CELL_SIZE,
        display_name="DWR GSA HRU D8 flow direction",
        kind="hru_flow",
        explore_kwargs={
            "column": "flow_dir",
            "cmap": "twilight",
            "categorical": True,
            "legend": True,
            "style_kwds": {"fillOpacity": 0.8, "weight": 0.15},
        },
        plot_kwargs={
            "column": "flow_dir",
            "cmap": "twilight",
            "categorical": True,
            "edgecolor": "none",
            "legend": True,
        },
    ),
    "dwr_gsa_pajaro_hru_cn": LayerSpec(
        layer_id="dwr_gsa_pajaro",
        artifact="hru_cn",
        grid_cell_size=DEFAULT_GRID_CELL_SIZE,
        display_name="DWR GSA HRU curve number",
        kind="hru_cn",
        explore_kwargs={
            "column": "CN_s",
            "cmap": "YlOrRd",
            "legend": True,
            "style_kwds": {"fillOpacity": 0.8, "weight": 0.15},
        },
        plot_kwargs={
            "column": "CN_s",
            "cmap": "YlOrRd",
            "edgecolor": "none",
            "legend": True,
        },
    ),
    "dwr_gsa_pajaro_hru_crop_demand": LayerSpec(
        layer_id="dwr_gsa_pajaro",
        artifact="hru_crop_demand",
        grid_cell_size=DEFAULT_GRID_CELL_SIZE,
        data_year=DEFAULT_ETO_YEAR,
        display_name="DWR GSA HRU annual crop water demand (acre-ft)",
        kind="hru_crop_demand",
        explore_kwargs={
            "column": "crop_demand_acre_ft",
            "cmap": "Blues",
            "legend": True,
            "style_kwds": {"fillOpacity": 0.8, "weight": 0.15},
        },
        plot_kwargs={
            "column": "crop_demand_acre_ft",
            "cmap": "Blues",
            "edgecolor": "none",
            "legend": True,
        },
    ),
    "dwr_gsa_pajaro_hru_crop_return": LayerSpec(
        layer_id="dwr_gsa_pajaro",
        artifact="hru_crop_return",
        grid_cell_size=DEFAULT_GRID_CELL_SIZE,
        data_year=DEFAULT_CROP_RETURN_YEAR,
        display_name="DWR GSA HRU compensation π_i (USD/year)",
        kind="hru_crop_return",
        explore_kwargs={
            "column": "pi_i_usd",
            "cmap": "YlOrBr",
            "legend": True,
            "style_kwds": {"fillOpacity": 0.8, "weight": 0.15},
        },
        plot_kwargs={
            "column": "pi_i_usd",
            "cmap": "YlOrBr",
            "edgecolor": "none",
            "legend": True,
        },
    ),
}


HRU_ATTR_KINDS = frozenset(
    {
        "hru_crops",
        "hru_elevation",
        "hru_soils",
        "hru_flow",
        "hru_cn",
        "hru_crop_demand",
        "hru_crop_return",
    }
)


def registry_keys() -> list[str]:
    return sorted(LAYER_REGISTRY)


def resolve_layers(requested: list[str]) -> list[str]:
    if not requested:
        return DEFAULT_LAYERS.copy()
    return requested


def _prepare_hru_crops(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Crop module only: always expose dominant_crop for map tooltips."""
    gdf = gdf.copy()
    if "crop_label" in gdf.columns:
        gdf["dominant_crop"] = gdf["crop_label"].fillna("none")
    elif "dominant_crop" in gdf.columns:
        gdf["dominant_crop"] = gdf["dominant_crop"].fillna("none")
    else:
        gdf["dominant_crop"] = "none"
    keep = [c for c in HRU_CROP_FIELDS if c in gdf.columns] + ["geometry"]
    return gdf[keep]


def _prepare_hru_elevation(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Elevation module only: no crop attributes."""
    keep = [c for c in HRU_ELEVATION_FIELDS if c in gdf.columns] + ["geometry"]
    return gdf[keep]


def _prepare_hru_soils(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Soil module only: hydrologic group and overlay statistics."""
    keep = [c for c in HRU_SOIL_FIELDS if c in gdf.columns] + ["geometry"]
    return gdf[keep]


def _prepare_hru_flow(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Flow module only: D8 child, parents, and sink/source flags."""
    gdf = gdf.copy()
    if "flow_dir" in gdf.columns:
        gdf["flow_dir"] = gdf["flow_dir"].fillna("sink")
    keep = [c for c in HRU_FLOW_FIELDS if c in gdf.columns] + ["geometry"]
    return gdf[keep]


def _prepare_hru_cn(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Curve-number module only: CN, retention, and mapping metadata."""
    keep = [c for c in HRU_CN_FIELDS if c in gdf.columns] + ["geometry"]
    return gdf[keep]


def _prepare_hru_crop_demand(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Crop-demand module: annual ETo, Kc, ETc, and volume."""
    keep = [c for c in HRU_CROP_DEMAND_FIELDS if c in gdf.columns] + ["geometry"]
    return gdf[keep]


def _prepare_hru_crop_return(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Crop-return module: county gross-value proxy and HRU extrapolation."""
    keep = [c for c in HRU_CROP_RETURN_FIELDS if c in gdf.columns] + ["geometry"]
    return gdf[keep]


def _module_attr_columns(kind: str, gdf: gpd.GeoDataFrame) -> list[str]:
    if kind == "hru_crops":
        wanted = ["dominant_crop"]
    elif kind == "hru_elevation":
        wanted = [c for c in HRU_ELEVATION_FIELDS if c not in HRU_COMMON_FIELDS]
    elif kind == "hru_soils":
        wanted = [c for c in HRU_SOIL_FIELDS if c not in HRU_COMMON_FIELDS]
    elif kind == "hru_flow":
        wanted = [c for c in HRU_FLOW_FIELDS if c not in HRU_COMMON_FIELDS]
    elif kind == "hru_cn":
        wanted = [c for c in HRU_CN_FIELDS if c not in HRU_COMMON_FIELDS]
    elif kind == "hru_crop_demand":
        wanted = [
            c for c in HRU_CROP_DEMAND_FIELDS if c not in HRU_COMMON_FIELDS
        ]
    elif kind == "hru_crop_return":
        wanted = [
            c for c in HRU_CROP_RETURN_FIELDS if c not in HRU_COMMON_FIELDS
        ]
    else:
        return []
    return [c for c in wanted if c in gdf.columns]


def compose_hru_display(
    hru_layers: list[tuple[str, LayerSpec, gpd.GeoDataFrame]],
) -> tuple[gpd.GeoDataFrame, list[str], LayerSpec, str]:
    """Merge module attributes onto the topmost HRU layer for a shared tooltip."""
    if not hru_layers:
        raise ValueError("hru_layers must not be empty")

    top_key, top_spec, top_gdf = hru_layers[-1]
    keep = [c for c in HRU_COMMON_FIELDS if c in top_gdf.columns] + ["geometry"]
    merged = top_gdf[keep].copy()
    tooltip_fields = [c for c in HRU_COMMON_FIELDS if c in merged.columns]

    for _key, spec, gdf in hru_layers:
        cols = _module_attr_columns(spec.kind, gdf)
        if not cols or "hru_id" not in gdf.columns:
            continue
        attrs = gdf[["hru_id", *cols]].drop_duplicates(subset="hru_id")
        merged = merged.drop(columns=[c for c in cols if c in merged.columns], errors="ignore")
        merged = merged.merge(attrs, on="hru_id", how="left")
        for col in cols:
            if col not in tooltip_fields:
                tooltip_fields.append(col)

    return merged, tooltip_fields, top_spec, top_key


def load_layer(out_root: Path, key: str, crop_year: int = DEFAULT_CROP_YEAR) -> gpd.GeoDataFrame:
    spec = LAYER_REGISTRY[key]
    if key == "pvhm_inactive":
        return _pvhm_inactive(out_root).to_crs(CRS_WGS84)
    if spec.artifact == "grid":
        cell_size = spec.grid_cell_size or DEFAULT_GRID_CELL_SIZE
        return load_grid(out_root, spec.layer_id, cell_size).to_crs(CRS_WGS84)
    if spec.artifact == "hru_crops":
        cell_size = spec.grid_cell_size or DEFAULT_GRID_CELL_SIZE
        year = spec.crop_year or crop_year
        return _prepare_hru_crops(
            load_hru_crops(out_root, spec.layer_id, cell_size, year)
        ).to_crs(CRS_WGS84)
    if spec.artifact == "hru_elevation":
        cell_size = spec.grid_cell_size or DEFAULT_GRID_CELL_SIZE
        return _prepare_hru_elevation(
            load_hru_elevation(out_root, spec.layer_id, cell_size)
        ).to_crs(CRS_WGS84)
    if spec.artifact == "hru_soils":
        cell_size = spec.grid_cell_size or DEFAULT_GRID_CELL_SIZE
        return _prepare_hru_soils(
            load_hru_soils(out_root, spec.layer_id, cell_size)
        ).to_crs(CRS_WGS84)
    if spec.artifact == "hru_flow":
        cell_size = spec.grid_cell_size or DEFAULT_GRID_CELL_SIZE
        return _prepare_hru_flow(
            load_hru_flow(out_root, spec.layer_id, cell_size)
        ).to_crs(CRS_WGS84)
    if spec.artifact == "hru_cn":
        cell_size = spec.grid_cell_size or DEFAULT_GRID_CELL_SIZE
        return _prepare_hru_cn(
            load_hru_cn(out_root, spec.layer_id, cell_size)
        ).to_crs(CRS_WGS84)
    if spec.artifact == "hru_crop_demand":
        cell_size = spec.grid_cell_size or DEFAULT_GRID_CELL_SIZE
        year = spec.data_year or DEFAULT_ETO_YEAR
        return _prepare_hru_crop_demand(
            load_hru_crop_demand(out_root, spec.layer_id, cell_size, year)
        ).to_crs(CRS_WGS84)
    if spec.artifact == "hru_crop_return":
        cell_size = spec.grid_cell_size or DEFAULT_GRID_CELL_SIZE
        year = spec.data_year or DEFAULT_CROP_RETURN_YEAR
        return _prepare_hru_crop_return(
            load_hru_crop_return(out_root, spec.layer_id, cell_size, year)
        ).to_crs(CRS_WGS84)
    return load_export(out_root, spec.layer_id, spec.artifact).to_crs(CRS_WGS84)


def _load_requested_layers(
    out_root: Path,
    layer_keys: list[str],
    crop_year: int,
) -> list[tuple[str, LayerSpec, gpd.GeoDataFrame]]:
    loaded: list[tuple[str, LayerSpec, gpd.GeoDataFrame]] = []
    for key in layer_keys:
        spec = LAYER_REGISTRY[key]
        gdf = load_layer(out_root, key, crop_year=crop_year)
        if gdf.empty:
            print(f"Skipping empty layer: {key}")
            continue
        loaded.append((key, spec, gdf))
    return loaded


def _hru_top_display(
    loaded: list[tuple[str, LayerSpec, gpd.GeoDataFrame]],
) -> dict[str, tuple[gpd.GeoDataFrame, list[str], LayerSpec, str]]:
    """Per study-area layer_id, merge HRU modules and keep the topmost for display."""
    groups: dict[str, list[tuple[str, LayerSpec, gpd.GeoDataFrame]]] = {}
    for key, spec, gdf in loaded:
        if spec.kind not in HRU_ATTR_KINDS:
            continue
        groups.setdefault(spec.layer_id, []).append((key, spec, gdf))

    composed: dict[str, tuple[gpd.GeoDataFrame, list[str], LayerSpec, str]] = {}
    for layer_id, hru_layers in groups.items():
        display = compose_hru_display(hru_layers)
        modules = ", ".join(spec.kind.replace("hru_", "") for _, spec, _ in hru_layers)
        print(
            f"Composed HRU display for {layer_id} "
            f"({len(hru_layers)} module(s): {modules}; top={display[3]})"
        )
        composed[layer_id] = display
    return composed


def load_renem_hru_results(solution_dir: Path) -> pd.DataFrame:
    """Load per-HRU optimization outputs from a renem_optimize.py run directory."""
    path = solution_dir / RENEM_RESULTS_CSV
    if not path.exists():
        raise FileNotFoundError(f"Missing {path}")
    results = pd.read_csv(path)
    if "hru_id" not in results.columns:
        raise ValueError(f"{path} must contain hru_id")
    rename = {
        column: f"renem_{column}" if column != "hru_id" else column
        for column in results.columns
    }
    return results.rename(columns=rename)


def load_renem_solution_summary(solution_dir: Path) -> dict | None:
    """Return run summary metadata when renem_solution_summary.json exists."""
    path = solution_dir / RENEM_SUMMARY_JSON
    if not path.exists():
        return None
    return json.loads(path.read_text())


def merge_renem_solution(
    gdf: gpd.GeoDataFrame,
    results: pd.DataFrame,
) -> gpd.GeoDataFrame:
    """Join ReNeM HRU results onto an HRU GeoDataFrame."""
    if "hru_id" not in gdf.columns:
        raise ValueError("ReNeM results require an HRU layer with hru_id")
    drop_cols = [column for column in results.columns if column != "hru_id" and column in gdf.columns]
    base = gdf.drop(columns=drop_cols, errors="ignore")
    merged = base.merge(results, on="hru_id", how="left", validate="one_to_one")
    return gpd.GeoDataFrame(merged, geometry="geometry", crs=gdf.crs)


def add_renem_solution_layers(
    map_view,
    gdf: gpd.GeoDataFrame,
    tooltip_fields: list[str],
):
    """Highlight selected infiltration HRUs on a folium map."""
    if "renem_selected" not in gdf.columns:
        return map_view

    tooltip = [field for field in tooltip_fields if field in gdf.columns]
    modeled = gdf[gdf["renem_selected"].notna()].copy()
    if not modeled.empty:
        print(
            f"Adding ReNeM modeled HRUs layer: {len(modeled):,} HRU(s), "
            f"{int((modeled['renem_selected'] == 1).sum())} selected"
        )
        map_view = modeled.explore(
            m=map_view,
            name="ReNeM modeled HRUs (selected vs not)",
            column="renem_selected",
            cmap=["#bdbdbd", "#d62728"],
            categorical=True,
            legend=True,
            legend_kwds={"caption": "Selected for infiltration"},
            tooltip=tooltip,
            popup=tooltip,
            style_kwds={"fillOpacity": 0.65, "weight": 0.5},
        )

    selected = gdf[gdf["renem_selected"] == 1].copy()
    if not selected.empty:
        print(f"Adding ReNeM selected sites overlay: {len(selected):,} HRU(s)")
        map_view = selected.explore(
            m=map_view,
            name="ReNeM selected infiltration sites",
            color="#d62728",
            tooltip=tooltip,
            popup=tooltip,
            style_kwds={"fillOpacity": 0.9, "weight": 3.0, "color": "#1a1a1a"},
        )
    return map_view


def _attach_rainfall_patterns(
    gdf: gpd.GeoDataFrame,
    rainfall_dir: Path,
) -> tuple[gpd.GeoDataFrame, list[tuple[str, str]], list[str]]:
    """Join rainfall pattern depths onto an HRU GeoDataFrame."""
    if "hru_id" not in gdf.columns:
        raise ValueError("Rainfall patterns require an HRU layer with hru_id")
    attrs, visual_layers, tooltip_fields = load_rainfall_pattern_hru_table(
        rainfall_dir
    )
    drop_cols = [c for c in attrs.columns if c != "hru_id" and c in gdf.columns]
    base = gdf.drop(columns=drop_cols, errors="ignore")
    merged = base.merge(attrs, on="hru_id", how="left")
    return (
        gpd.GeoDataFrame(merged, geometry="geometry", crs=gdf.crs),
        visual_layers,
        tooltip_fields,
    )


def save_map(
    path: Path,
    out_root: Path,
    layer_keys: list[str],
    crop_year: int,
    rainfall_dir: Path | None = None,
    renem_solution_dir: Path | None = None,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    loaded = _load_requested_layers(out_root, layer_keys, crop_year)
    hru_display = _hru_top_display(loaded)
    rainfall_visuals: list[tuple[str, str]] = []
    rainfall_tooltip_fields: list[str] = []

    if rainfall_dir is not None:
        if not hru_display:
            raise RuntimeError(
                "--rainfall-dir requires at least one HRU attribute layer"
            )
        # Attach rainfall onto every study-area HRU display so toggles share fields.
        # Keep only HRUs present in the rainfall vectors so basin layers match the
        # rainfall study extent.
        updated: dict[str, tuple[gpd.GeoDataFrame, list[str], LayerSpec, str]] = {}
        for layer_id, (display_gdf, tooltip_fields, top_spec, top_key) in hru_display.items():
            enriched, rainfall_visuals, rainfall_tooltip_fields = (
                _attach_rainfall_patterns(display_gdf, rainfall_dir)
            )
            rain_ids = set(
                enriched.loc[enriched["rain_expected_mm_yr"].notna(), "hru_id"]
                .astype(int)
            )
            if rain_ids:
                before = len(enriched)
                enriched = enriched[enriched["hru_id"].isin(rain_ids)].copy()
                print(
                    f"Filtered {layer_id} HRUs to rainfall extent: "
                    f"{before:,} → {len(enriched):,}"
                )
            for field in rainfall_tooltip_fields:
                if field not in tooltip_fields:
                    tooltip_fields.append(field)
            updated[layer_id] = (enriched, tooltip_fields, top_spec, top_key)
            print(
                f"Attached {len(rainfall_visuals)} rainfall layer(s) from {rainfall_dir} "
                f"onto {layer_id}"
            )
        hru_display = updated

    renem_results: pd.DataFrame | None = None
    renem_summary: dict | None = None
    if renem_solution_dir is not None:
        if not hru_display:
            raise RuntimeError(
                "--renem-solution-dir requires at least one HRU attribute layer"
            )
        renem_results = load_renem_hru_results(renem_solution_dir)
        renem_summary = load_renem_solution_summary(renem_solution_dir)
        updated: dict[str, tuple[gpd.GeoDataFrame, list[str], LayerSpec, str]] = {}
        for layer_id, (display_gdf, tooltip_fields, top_spec, top_key) in hru_display.items():
            enriched = merge_renem_solution(display_gdf, renem_results)
            for field in RENEM_TOOLTIP_FIELDS:
                if field in enriched.columns and field not in tooltip_fields:
                    tooltip_fields.append(field)
            updated[layer_id] = (enriched, tooltip_fields, top_spec, top_key)
            print(
                f"Attached ReNeM solution from {renem_solution_dir} onto {layer_id} "
                f"({int(enriched['renem_selected'].notna().sum()):,} modeled HRUs, "
                f"{int((enriched['renem_selected'] == 1).sum()):,} selected)"
            )
        hru_display = updated
        if renem_summary is not None:
            print(
                "ReNeM summary: "
                f"objective={renem_summary.get('objective')}, "
                f"z={renem_summary.get('z')}, "
                f"recharge_af={renem_summary.get('annual_recharge_af')}"
            )

    m = None
    rainfall_geometry: gpd.GeoDataFrame | None = None
    rainfall_tooltips: list[str] = []

    for key, spec, gdf in loaded:
        if spec.kind in HRU_ATTR_KINDS:
            display_gdf, tooltip_fields, _top_spec, _top_key = hru_display[spec.layer_id]
            gdf = display_gdf
            rainfall_geometry = display_gdf
            rainfall_tooltips = tooltip_fields
            kwargs = {
                "name": spec.display_name or key,
                **(spec.explore_kwargs or {}),
            }
            print(
                f"Adding toggleable HRU layer {key}: {len(gdf):,} HRUs "
                f"(tooltips: {', '.join(tooltip_fields)})"
            )
            kwargs["tooltip"] = tooltip_fields
            kwargs["popup"] = tooltip_fields
        else:
            kwargs = {"name": spec.display_name or key, **(spec.explore_kwargs or {})}
            if spec.kind == "outline":
                gdf = gdf.copy()
                gdf["geometry"] = gdf.geometry.boundary
            elif spec.kind == "grid":
                print(f"Adding grid layer {key}: {len(gdf):,} cells")

        m = gdf.explore(m=m, **kwargs)

    if rainfall_geometry is not None and rainfall_visuals:
        for name, field in rainfall_visuals:
            if field not in rainfall_geometry.columns:
                continue
            print(f"Adding rainfall layer: {name}")
            m = rainfall_geometry.explore(
                m=m,
                name=name,
                column=field,
                cmap="PuBu",
                legend=True,
                tooltip=rainfall_tooltips,
                popup=rainfall_tooltips,
                style_kwds={"fillOpacity": 0.75, "weight": 0.15},
            )

    if renem_results is not None and rainfall_geometry is not None:
        m = add_renem_solution_layers(m, rainfall_geometry, rainfall_tooltips)
    elif renem_results is not None and hru_display:
        # No rainfall clip: use the first composed HRU display for overlay geometry.
        display_gdf, tooltip_fields, _top_spec, _top_key = next(iter(hru_display.values()))
        m = add_renem_solution_layers(m, display_gdf, tooltip_fields)

    if m is None:
        raise RuntimeError("No layers to display. Run extract_areas.py first.")

    import folium

    folium.LayerControl(collapsed=False).add_to(m)
    m.save(path)
    print(f"Saved interactive map to {path}")


def show_plot(out_root: Path, layer_keys: list[str], crop_year: int) -> None:
    import matplotlib.pyplot as plt

    loaded = _load_requested_layers(out_root, layer_keys, crop_year)
    hru_display = _hru_top_display(loaded)
    fig, ax = plt.subplots(figsize=(9, 9))

    for key, spec, gdf in loaded:
        if spec.kind in HRU_ATTR_KINDS:
            display_gdf, _tooltip_fields, top_spec, top_key = hru_display[spec.layer_id]
            if key != top_key:
                continue
            gdf = display_gdf
            label = top_spec.display_name or top_key
            kwargs = {"ax": ax, "label": label, **(top_spec.plot_kwargs or {})}
            print(f"Plotting HRU summary layer {top_key}: {len(gdf):,} HRUs")
            gdf.plot(**kwargs)
            continue

        label = spec.display_name or key
        kwargs = {"ax": ax, "label": label, **(spec.plot_kwargs or {})}
        if spec.kind == "outline":
            gdf.boundary.plot(**kwargs)
        elif spec.kind == "grid":
            print(f"Plotting grid layer {key}: {len(gdf):,} cells")
            gdf.plot(**kwargs)
        else:
            gdf.plot(**kwargs)

    ax.set_title("Study area layers")
    ax.legend()
    plt.tight_layout()
    plt.show()


def main() -> None:
    available_extract = list_layers()
    available_view = registry_keys()

    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog=(
            f"Extractable sources: {', '.join(available_extract)}\n"
            f"Viewable layers: {', '.join(available_view)}"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--layers",
        default=",".join(DEFAULT_LAYERS),
        help=f"comma-separated layer keys (default: {','.join(DEFAULT_LAYERS)})",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="list viewable layer keys and exit",
    )
    parser.add_argument(
        "--crop-year",
        type=int,
        default=DEFAULT_CROP_YEAR,
        help=f"water year for HRU crop layers (default: {DEFAULT_CROP_YEAR})",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT,
        help=f"directory with cached exports (default: {DEFAULT_OUT})",
    )
    parser.add_argument(
        "--view",
        action="store_true",
        help="show a matplotlib map",
    )
    parser.add_argument(
        "--map",
        nargs="?",
        const=DEFAULT_MAP,
        default=None,
        type=Path,
        metavar="FILE",
        help=f"save an interactive folium HTML map (default: {DEFAULT_MAP})",
    )
    parser.add_argument(
        "--rainfall-dir",
        type=Path,
        default=None,
        help=(
            "optional directory with rainfall_patterns.csv and "
            "rainfall_pattern_vectors.csv; adds rainfall choropleths onto HRU layers"
        ),
    )
    parser.add_argument(
        "--renem-solution-dir",
        type=Path,
        default=None,
        help=(
            "optional directory with renem_hru_results.csv from renem_optimize.py; "
            "highlights selected infiltration HRUs on the interactive map"
        ),
    )
    args = parser.parse_args()

    if args.list:
        for key in available_view:
            spec = LAYER_REGISTRY[key]
            source = f"{spec.layer_id}/{spec.artifact}"
            if spec.artifact == "grid":
                source = f"{spec.layer_id}/grid_{spec.grid_cell_size or DEFAULT_GRID_CELL_SIZE}m/grid_{spec.grid_cell_size or DEFAULT_GRID_CELL_SIZE}m.geojson"
            elif spec.artifact == "hru_crops":
                year = spec.crop_year or DEFAULT_CROP_YEAR
                size = spec.grid_cell_size or DEFAULT_GRID_CELL_SIZE
                source = f"{spec.layer_id}/hru_{size}m/hru_{size}m_with_crops_{year}.geojson"
            elif spec.artifact == "hru_elevation":
                size = spec.grid_cell_size or DEFAULT_GRID_CELL_SIZE
                source = f"{spec.layer_id}/hru_{size}m/hru_{size}m_with_elevation.geojson"
            elif spec.artifact == "hru_soils":
                size = spec.grid_cell_size or DEFAULT_GRID_CELL_SIZE
                source = f"{spec.layer_id}/hru_{size}m/hru_{size}m_with_soils.geojson"
            elif spec.artifact == "hru_flow":
                size = spec.grid_cell_size or DEFAULT_GRID_CELL_SIZE
                source = f"{spec.layer_id}/hru_{size}m/hru_{size}m_with_flow.geojson"
            elif spec.artifact == "hru_cn":
                size = spec.grid_cell_size or DEFAULT_GRID_CELL_SIZE
                source = f"{spec.layer_id}/hru_{size}m/hru_{size}m_with_cn.geojson"
            elif spec.artifact == "hru_crop_demand":
                size = spec.grid_cell_size or DEFAULT_GRID_CELL_SIZE
                year = spec.data_year or DEFAULT_ETO_YEAR
                source = f"{spec.layer_id}/hru_{size}m/hru_{size}m_with_crop_demand_{year}.geojson"
            elif spec.artifact == "hru_crop_return":
                size = spec.grid_cell_size or DEFAULT_GRID_CELL_SIZE
                year = spec.data_year or DEFAULT_CROP_RETURN_YEAR
                source = f"{spec.layer_id}/hru_{size}m/hru_{size}m_with_crop_return_{year}.geojson"
            print(f"{key:28}  ({source})  {spec.display_name or key}")
        return

    layer_keys = [k.strip() for k in args.layers.split(",") if k.strip()]
    unknown = [k for k in layer_keys if k not in LAYER_REGISTRY]
    if unknown:
        parser.error(f"unknown layer key(s): {', '.join(unknown)}")

    if not args.view and args.map is None:
        parser.error("pass --view and/or --map")

    if args.rainfall_dir is not None and args.view and args.map is None:
        print(
            "Note: --rainfall-dir is applied to interactive --map output; "
            "matplotlib --view uses the top HRU module only."
        )
    if args.renem_solution_dir is not None and args.view and args.map is None:
        print(
            "Note: --renem-solution-dir is applied to interactive --map output only."
        )

    if args.view:
        show_plot(args.out, layer_keys, crop_year=args.crop_year)
    if args.map is not None:
        save_map(
            args.map,
            args.out,
            layer_keys,
            crop_year=args.crop_year,
            rainfall_dir=args.rainfall_dir,
            renem_solution_dir=args.renem_solution_dir,
        )


if __name__ == "__main__":
    main()
