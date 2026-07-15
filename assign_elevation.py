"""Assign mean lidar ground elevation to each HRU.

Uses base HRUs only (``hru_<size>m.geojson``). Crop attributes are never
read or written — crops stay in the separate ``assign_crops.py`` outputs.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.features import rasterize

from areas.common import (
    CRS_WGS84,
    hru_elevation_path,
    hru_path,
    load_hrus,
)
from areas.registry import list_layers

ROOT = Path(__file__).resolve().parent
DEFAULT_EXPORTS = ROOT / "georef" / "exports"
DEFAULT_LAYER = "dwr_gsa_pajaro"
DEFAULT_CELL_SIZE = 120
DEFAULT_RASTER_RESOLUTION = 10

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

ELEVATION_FIELDS = [
    "elevation_mean_m",
    "elevation_min_m",
    "elevation_max_m",
    "elevation_pixel_count",
    "elevation_coverage",
]


def default_raster_path(
    exports_root: Path,
    layer_id: str,
    resolution: float = DEFAULT_RASTER_RESOLUTION,
) -> Path:
    return (
        exports_root
        / layer_id
        / "elevation"
        / f"ground_elevation_{resolution:g}m.tif"
    )


def elevation_zonal_stats(
    hrus: gpd.GeoDataFrame,
    raster_path: Path,
) -> gpd.GeoDataFrame:
    """Calculate per-HRU elevation statistics using raster-cell centers."""
    if hrus.empty:
        raise ValueError("HRU layer is empty")
    if "hru_id" not in hrus.columns:
        raise ValueError("HRU layer must contain hru_id")
    if not raster_path.exists():
        raise FileNotFoundError(
            f"Missing elevation raster: {raster_path}. Run: python process_lidar.py"
        )

    with rasterio.open(raster_path) as src:
        metric = hrus.to_crs(src.crs)
        labels = rasterize(
            (
                (geometry, index)
                for index, geometry in enumerate(metric.geometry, start=1)
                if geometry is not None and not geometry.is_empty
            ),
            out_shape=(src.height, src.width),
            transform=src.transform,
            fill=0,
            dtype="int32",
        )
        elevation = src.read(1, masked=True)

    hru_count = len(metric)
    label_values = labels.ravel()
    expected = np.bincount(label_values, minlength=hru_count + 1)

    valid = (~np.ma.getmaskarray(elevation)).ravel() & (label_values > 0)
    valid_labels = label_values[valid]
    valid_values = np.asarray(elevation.data, dtype=np.float64).ravel()[valid]

    counts = np.bincount(valid_labels, minlength=hru_count + 1)
    sums = np.bincount(
        valid_labels,
        weights=valid_values,
        minlength=hru_count + 1,
    )
    minimums = np.full(hru_count + 1, np.inf, dtype=np.float64)
    maximums = np.full(hru_count + 1, -np.inf, dtype=np.float64)
    np.minimum.at(minimums, valid_labels, valid_values)
    np.maximum.at(maximums, valid_labels, valid_values)

    means = np.full(hru_count + 1, np.nan, dtype=np.float64)
    np.divide(sums, counts, out=means, where=counts > 0)
    coverage = np.zeros(hru_count + 1, dtype=np.float64)
    np.divide(counts, expected, out=coverage, where=expected > 0)
    minimums[counts == 0] = np.nan
    maximums[counts == 0] = np.nan

    keep = [c for c in BASE_HRU_FIELDS if c in hrus.columns] + ["geometry"]
    result = hrus[keep].copy()
    result["elevation_mean_m"] = np.round(means[1:], 3)
    result["elevation_min_m"] = np.round(minimums[1:], 3)
    result["elevation_max_m"] = np.round(maximums[1:], 3)
    result["elevation_pixel_count"] = counts[1:].astype(np.int32)
    result["elevation_coverage"] = np.round(coverage[1:], 4)
    return result


def export_hru_elevation(
    hrus: gpd.GeoDataFrame,
    out_path: Path,
    *,
    raster_path: Path,
    source_hru_path: Path,
) -> tuple[Path, Path, Path]:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    csv_path = out_path.with_suffix(".csv")
    summary_path = out_path.with_suffix(".summary.json")

    export = hrus.to_crs(CRS_WGS84)
    export.to_file(out_path, driver="GeoJSON")
    export.drop(columns="geometry").to_csv(csv_path, index=False)

    covered = export["elevation_mean_m"].notna()
    summary = {
        "source_hrus": str(source_hru_path),
        "source_elevation_raster": str(raster_path),
        "hru_count": len(export),
        "hru_count_with_elevation": int(covered.sum()),
        "hru_count_without_elevation": int((~covered).sum()),
        "mean_coverage": float(export["elevation_coverage"].mean()),
        "elevation_mean_range_m": [
            float(export.loc[covered, "elevation_mean_m"].min()),
            float(export.loc[covered, "elevation_mean_m"].max()),
        ],
        "fields": ELEVATION_FIELDS,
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
        "--raster",
        type=Path,
        help="elevation GeoTIFF (default: <exports>/<layer>/elevation/ground_elevation_10m.tif)",
    )
    parser.add_argument(
        "--raster-resolution",
        type=float,
        default=DEFAULT_RASTER_RESOLUTION,
        help="resolution used to locate the default raster (default: 10)",
    )
    parser.add_argument(
        "--out",
        type=Path,
        help="output GeoJSON (default: .../hru_120m/hru_120m_with_elevation.geojson)",
    )
    args = parser.parse_args()

    source_hru_path = hru_path(args.exports, args.layer, args.cell_size)
    hrus = load_hrus(args.exports, args.layer, args.cell_size)
    raster_path = args.raster or default_raster_path(
        args.exports,
        args.layer,
        args.raster_resolution,
    )
    out_path = args.out or hru_elevation_path(
        args.exports,
        args.layer,
        args.cell_size,
    )

    print(f"Calculating elevation statistics for {len(hrus):,} HRUs...")
    result = elevation_zonal_stats(hrus, raster_path)
    geojson_path, csv_path, summary_path = export_hru_elevation(
        result,
        out_path,
        raster_path=raster_path,
        source_hru_path=source_hru_path,
    )
    covered = result["elevation_mean_m"].notna()
    print(f"HRUs with elevation: {covered.sum():,}/{len(result):,}")
    print(f"Wrote {geojson_path}")
    print(f"Wrote {csv_path}")
    print(f"Wrote {summary_path}")


if __name__ == "__main__":
    main()
