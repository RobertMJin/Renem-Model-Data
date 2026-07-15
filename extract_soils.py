"""Extract SSURGO hydrologic soil group polygons for a cached study area."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import geopandas as gpd
import pandas as pd

from areas.common import CRS_ALBERS, CRS_WGS84, load_export, soils_path
from areas.registry import list_layers

ROOT = Path(__file__).resolve().parent
DEFAULT_EXPORTS = ROOT / "georef" / "exports"
DEFAULT_SSURGO = ROOT / "georef" / "soils" / "wss_aoi_2026-07-14_19-39-48"
DEFAULT_LAYER = "dwr_gsa_pajaro"

SOIL_POLYGON_RELATIVE = Path("spatial/soilmu_a_aoi.shp")
SOIL_RATING_RELATIVE = Path("thematic/rating16523399.csv")
SOIL_FIELDS = ["areasymbol", "musym", "mukey", "hydgrp", "soil_color"]


def read_hydrologic_group_ratings(path: Path) -> pd.DataFrame:
    """Read the Web Soil Survey thematic rating table keyed by MUKEY."""
    if not path.exists():
        raise FileNotFoundError(f"Missing thematic rating table: {path}")

    ratings = pd.read_csv(
        path,
        dtype={"MapUnitKey": "string"},
        na_filter=False,
    )
    required = {"MapUnitKey", "RatingStr", "RgbString"}
    missing = required - set(ratings.columns)
    if missing:
        raise ValueError(f"Rating table is missing columns: {', '.join(sorted(missing))}")

    # Web Soil Survey CSV exports include a dummy type-description row.
    ratings = ratings[ratings["MapUnitKey"].str.fullmatch(r"\d+", na=False)].copy()
    ratings["mukey"] = ratings["MapUnitKey"].str.strip()
    ratings["hydgrp"] = ratings["RatingStr"].str.strip().replace("", "Not rated")
    ratings["soil_color"] = ratings["RgbString"].str.strip().replace("", "#DCDCDC")
    return ratings[["mukey", "hydgrp", "soil_color"]].drop_duplicates("mukey")


def extract_soil_polygons(
    ssurgo_root: Path,
    boundary: gpd.GeoDataFrame,
) -> gpd.GeoDataFrame:
    """Join map-unit polygons to hydrologic-group ratings and clip to boundary."""
    polygon_path = ssurgo_root / SOIL_POLYGON_RELATIVE
    rating_path = ssurgo_root / SOIL_RATING_RELATIVE
    if not polygon_path.exists():
        raise FileNotFoundError(f"Missing SSURGO map-unit polygons: {polygon_path}")

    polygons = gpd.read_file(polygon_path)
    if polygons.empty:
        raise ValueError(f"No map-unit polygons found in {polygon_path}")
    required = {"AREASYMBOL", "MUSYM", "MUKEY"}
    missing = required - set(polygons.columns)
    if missing:
        raise ValueError(f"Soil polygons are missing fields: {', '.join(sorted(missing))}")

    polygons = polygons.rename(
        columns={
            "AREASYMBOL": "areasymbol",
            "MUSYM": "musym",
            "MUKEY": "mukey",
        }
    )
    polygons["mukey"] = polygons["mukey"].astype(str).str.strip()
    ratings = read_hydrologic_group_ratings(rating_path)
    joined = polygons.merge(ratings, on="mukey", how="left", validate="many_to_one")
    joined["hydgrp"] = joined["hydgrp"].fillna("Not rated")
    joined["soil_color"] = joined["soil_color"].fillna("#DCDCDC")

    metric = joined[SOIL_FIELDS + ["geometry"]].to_crs(CRS_ALBERS)
    clip_shape = boundary.to_crs(CRS_ALBERS).geometry.union_all()
    clipped = gpd.clip(metric, clip_shape)
    if clipped.empty:
        raise ValueError("No overlap between SSURGO polygons and study-area boundary")

    clipped = clipped[~clipped.geometry.is_empty].copy()
    clipped["soil_polygon_m2"] = clipped.geometry.area.round(3)
    return clipped


def export_soils(
    soils: gpd.GeoDataFrame,
    out_path: Path,
    *,
    ssurgo_root: Path,
    layer_id: str,
) -> tuple[Path, Path]:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path = out_path.with_suffix(".summary.json")
    soils.to_crs(CRS_WGS84).to_file(out_path, driver="GeoJSON")

    summary = {
        "source_export": str(ssurgo_root),
        "source_polygons": str(ssurgo_root / SOIL_POLYGON_RELATIVE),
        "source_ratings": str(ssurgo_root / SOIL_RATING_RELATIVE),
        "rating": "Hydrologic Soil Group",
        "aggregation_method": "Dominant Component",
        "layer_id": layer_id,
        "polygon_count": len(soils),
        "mapunit_count": int(soils["mukey"].nunique()),
        "hydrologic_groups": soils["hydgrp"].value_counts(dropna=False).to_dict(),
        "crs_export": CRS_WGS84,
    }
    summary_path.write_text(json.dumps(summary, indent=2) + "\n")
    return out_path, summary_path


def main() -> None:
    available = list_layers()
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog=f"Cached layer ids: {', '.join(available)}",
    )
    parser.add_argument("--source", type=Path, default=DEFAULT_SSURGO)
    parser.add_argument("--layer", default=DEFAULT_LAYER)
    parser.add_argument("--exports", type=Path, default=DEFAULT_EXPORTS)
    parser.add_argument(
        "--out",
        type=Path,
        help="output GeoJSON (default: <exports>/<layer>/soils/hydrologic_soil_groups.geojson)",
    )
    args = parser.parse_args()

    boundary = load_export(args.exports, args.layer, "boundary")
    print(f"Extracting hydrologic soil groups from {args.source}...")
    soils = extract_soil_polygons(args.source, boundary)
    out_path = args.out or soils_path(args.exports, args.layer)
    geojson_path, summary_path = export_soils(
        soils,
        out_path,
        ssurgo_root=args.source,
        layer_id=args.layer,
    )

    print(f"Soil polygons: {len(soils):,}")
    print("Hydrologic groups:")
    print(soils["hydgrp"].value_counts(dropna=False).to_string())
    print(f"Wrote {geojson_path}")
    print(f"Wrote {summary_path}")


if __name__ == "__main__":
    main()
