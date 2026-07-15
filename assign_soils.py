"""Assign dominant SSURGO hydrologic soil group to each HRU by area."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import geopandas as gpd
import numpy as np

from areas.common import (
    CRS_ALBERS,
    CRS_WGS84,
    hru_soils_path,
    load_hrus,
    load_soils,
)
from areas.registry import list_layers

ROOT = Path(__file__).resolve().parent
DEFAULT_EXPORTS = ROOT / "georef" / "exports"
DEFAULT_LAYER = "dwr_gsa_pajaro"
DEFAULT_CELL_SIZE = 120

BASE_HRU_FIELDS = [
    "hru_id",
    "centroid_x",
    "centroid_y",
    "centroid_lon",
    "centroid_lat",
    "cell_id",
    "row",
    "col",
    "cell_size_m",
]

SOIL_HRU_FIELDS = [
    "hydgrp",
    "soil_color",
    "soil_area_m2",
    "soil_frac",
    "soil_coverage_m2",
    "soil_coverage_frac",
    "soil_group_count",
]


def assign_soils_to_hrus(
    hrus: gpd.GeoDataFrame,
    soils: gpd.GeoDataFrame,
) -> gpd.GeoDataFrame:
    """Assign the hydrologic group occupying the largest area of each HRU."""
    if hrus.empty:
        raise ValueError("HRU layer is empty")
    if soils.empty:
        raise ValueError("Soil layer is empty")
    if "hru_id" not in hrus.columns:
        raise ValueError("HRU layer must contain hru_id")
    if "hydgrp" not in soils.columns:
        raise ValueError("Soil layer must contain hydgrp")

    hru_metric = hrus.to_crs(CRS_ALBERS)
    soil_metric = soils.to_crs(CRS_ALBERS)
    soil_cols = [c for c in ("hydgrp", "soil_color") if c in soil_metric.columns]

    joined = gpd.overlay(
        hru_metric[["hru_id", "geometry"]],
        soil_metric[soil_cols + ["geometry"]],
        how="intersection",
        keep_geom_type=True,
        make_valid=True,
    )
    if joined.empty:
        raise ValueError("No overlap between HRUs and soil polygons")

    joined["intersect_m2"] = joined.geometry.area
    joined = joined[joined["intersect_m2"] > 0].copy()
    joined["hydgrp"] = joined["hydgrp"].fillna("Not rated")
    if "soil_color" not in joined.columns:
        joined["soil_color"] = "#DCDCDC"
    joined["soil_color"] = joined["soil_color"].fillna("#DCDCDC")

    by_group = (
        joined.groupby(["hru_id", "hydgrp", "soil_color"], as_index=False)["intersect_m2"]
        .sum()
        .rename(columns={"intersect_m2": "soil_area_m2"})
    )
    dominant = (
        by_group.sort_values(
            ["hru_id", "soil_area_m2", "hydgrp"],
            ascending=[True, False, True],
        )
        .drop_duplicates("hru_id")
        .copy()
    )

    coverage = (
        by_group.groupby("hru_id", as_index=False)["soil_area_m2"]
        .sum()
        .rename(columns={"soil_area_m2": "soil_coverage_m2"})
    )
    group_counts = (
        by_group.groupby("hru_id")["hydgrp"]
        .nunique()
        .rename("soil_group_count")
        .reset_index()
    )
    assignments = dominant.merge(coverage, on="hru_id", how="left").merge(
        group_counts,
        on="hru_id",
        how="left",
    )

    hru_areas = hru_metric.set_index("hru_id").geometry.area
    assignments["soil_frac"] = (
        assignments["soil_area_m2"] / assignments["hru_id"].map(hru_areas)
    ).clip(upper=1.0)
    assignments["soil_coverage_frac"] = (
        assignments["soil_coverage_m2"] / assignments["hru_id"].map(hru_areas)
    ).clip(upper=1.0)
    for field in ("soil_area_m2", "soil_coverage_m2"):
        assignments[field] = assignments[field].round(3)
    for field in ("soil_frac", "soil_coverage_frac"):
        assignments[field] = assignments[field].round(4)

    keep = [c for c in BASE_HRU_FIELDS if c in hru_metric.columns]
    result = hru_metric[keep + ["geometry"]].merge(
        assignments[["hru_id", *SOIL_HRU_FIELDS]],
        on="hru_id",
        how="left",
    )
    result = gpd.GeoDataFrame(result, geometry="geometry", crs=CRS_ALBERS)
    result["soil_group_count"] = (
        result["soil_group_count"].fillna(0).astype(np.int16)
    )
    return result


def export_hru_soils(
    hrus_with_soils: gpd.GeoDataFrame,
    out_path: Path,
    *,
    soil_path: Path,
) -> tuple[Path, Path, Path]:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    csv_path = out_path.with_suffix(".csv")
    summary_path = out_path.with_suffix(".summary.json")

    export = hrus_with_soils.to_crs(CRS_WGS84)
    export.to_file(out_path, driver="GeoJSON")
    export.drop(columns="geometry").to_csv(csv_path, index=False)

    assigned = export["hydgrp"].notna()
    summary = {
        "source_soils": str(soil_path),
        "hru_count": len(export),
        "hru_count_with_soil": int(assigned.sum()),
        "hru_count_without_soil": int((~assigned).sum()),
        "mean_soil_coverage": float(export["soil_coverage_frac"].mean()),
        "hydrologic_groups": export["hydgrp"].value_counts(dropna=False).to_dict(),
        "assignment": "hydrologic group with greatest summed intersection area",
        "fields": SOIL_HRU_FIELDS,
    }
    summary_path.write_text(json.dumps(summary, indent=2) + "\n")
    return out_path, csv_path, summary_path


def main() -> None:
    available = list_layers()
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog=f"Cached layer ids: {', '.join(available)}",
    )
    parser.add_argument("--layer", default=DEFAULT_LAYER)
    parser.add_argument("--cell-size", type=int, default=DEFAULT_CELL_SIZE)
    parser.add_argument("--exports", type=Path, default=DEFAULT_EXPORTS)
    parser.add_argument(
        "--soils",
        type=Path,
        help="extracted soil GeoJSON (default: <exports>/<layer>/soils/hydrologic_soil_groups.geojson)",
    )
    parser.add_argument(
        "--out",
        type=Path,
        help="output GeoJSON (default: .../hru_120m/hru_120m_with_soils.geojson)",
    )
    args = parser.parse_args()

    hrus = load_hrus(args.exports, args.layer, args.cell_size)
    if args.soils:
        soil_path = args.soils
        soils = gpd.read_file(soil_path)
    else:
        soil_path = (
            args.exports
            / args.layer
            / "soils"
            / "hydrologic_soil_groups.geojson"
        )
        soils = load_soils(args.exports, args.layer)

    print(f"Assigning hydrologic soil groups to {len(hrus):,} HRUs...")
    result = assign_soils_to_hrus(hrus, soils)
    out_path = args.out or hru_soils_path(
        args.exports,
        args.layer,
        args.cell_size,
    )
    geojson_path, csv_path, summary_path = export_hru_soils(
        result,
        out_path,
        soil_path=soil_path,
    )

    assigned = result["hydgrp"].notna()
    print(f"HRUs with soil assignment: {assigned.sum():,}/{len(result):,}")
    print("Hydrologic groups:")
    print(result["hydgrp"].value_counts(dropna=False).to_string())
    print(f"Wrote {geojson_path}")
    print(f"Wrote {csv_path}")
    print(f"Wrote {summary_path}")


if __name__ == "__main__":
    main()
