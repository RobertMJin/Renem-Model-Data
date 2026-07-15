"""Convert grid cells into HRUs with centroid coordinates."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import geopandas as gpd

from areas.common import CRS_ALBERS, CRS_WGS84, hru_dir, load_grid
from areas.registry import list_layers

ROOT = Path(__file__).resolve().parent
DEFAULT_EXPORTS = ROOT / "georef" / "exports"
DEFAULT_CELL_SIZE = 120


def load_grid_input(
    grid_path: Path | None,
    layer_id: str | None,
    exports_root: Path,
    cell_size: int,
) -> gpd.GeoDataFrame:
    if grid_path is not None:
        if not grid_path.exists():
            raise FileNotFoundError(f"Grid not found: {grid_path}")
        return gpd.read_file(grid_path)

    if layer_id is None:
        raise ValueError("Provide --grid PATH or --layer LAYER_ID")

    return load_grid(exports_root, layer_id, cell_size)


def grid_to_hrus(grid: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Assign HRU ids and centroid coordinates to each grid cell."""
    if grid.empty:
        raise ValueError("Input grid is empty")

    cells = grid.copy()
    if len(cells) > 1 and cells.geometry.geom_type.str.contains("Multi").any():
        cells = cells.explode(index_parts=False)

    cells = cells.to_crs(CRS_ALBERS)
    centroids = cells.geometry.centroid
    centroids_gdf = gpd.GeoDataFrame(geometry=centroids, crs=CRS_ALBERS)
    centroids_wgs = centroids_gdf.to_crs(CRS_WGS84)

    hrus = gpd.GeoDataFrame(
        {
            "hru_id": range(1, len(cells) + 1),
            "centroid_x": centroids.x.round(3),
            "centroid_y": centroids.y.round(3),
            "centroid_lon": centroids_wgs.geometry.x.round(6),
            "centroid_lat": centroids_wgs.geometry.y.round(6),
        },
        geometry=cells.geometry,
        crs=CRS_ALBERS,
    )

    for col in ("cell_id", "row", "col", "cell_size_m"):
        if col in cells.columns:
            hrus[col] = cells[col].values

    return hrus


def hru_summary(hrus: gpd.GeoDataFrame) -> dict:
    return {
        "hru_count": len(hrus),
        "crs_geometry": str(hrus.crs),
        "crs_centroid_xy": CRS_ALBERS,
        "crs_centroid_lonlat": CRS_WGS84,
        "columns": list(hrus.columns),
        "centroid_x_range": [
            float(hrus["centroid_x"].min()),
            float(hrus["centroid_x"].max()),
        ],
        "centroid_y_range": [
            float(hrus["centroid_y"].min()),
            float(hrus["centroid_y"].max()),
        ],
    }


def export_hrus(hrus: gpd.GeoDataFrame, out_stem: Path) -> tuple[Path, Path]:
    """Write HRU polygons (GeoJSON) and attribute table (CSV)."""
    out_stem.parent.mkdir(parents=True, exist_ok=True)

    geojson_path = out_stem.with_suffix(".geojson")
    csv_path = out_stem.with_suffix(".csv")

    hrus.to_file(geojson_path, driver="GeoJSON")

    table = hrus.drop(columns="geometry").copy()
    table.to_csv(csv_path, index=False)

    return geojson_path, csv_path


def main() -> None:
    available = list_layers()
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog=f"Cached layer ids: {', '.join(available)}",
    )
    parser.add_argument(
        "--layer",
        metavar="LAYER_ID",
        help="cached export layer id (loads grid_<size>m.geojson)",
    )
    parser.add_argument(
        "--grid",
        type=Path,
        metavar="PATH",
        help="path to grid GeoJSON or shapefile",
    )
    parser.add_argument(
        "--cell-size",
        type=int,
        default=DEFAULT_CELL_SIZE,
        help=f"grid cell size in meters when using --layer (default: {DEFAULT_CELL_SIZE})",
    )
    parser.add_argument(
        "--exports",
        type=Path,
        default=DEFAULT_EXPORTS,
        help=f"root directory for cached exports (default: {DEFAULT_EXPORTS})",
    )
    parser.add_argument(
        "--out",
        type=Path,
        help="output path stem without extension (default: .../<layer>/hru_<size>m)",
    )
    args = parser.parse_args()

    if args.grid and args.layer:
        parser.error("use only one of --grid or --layer")
    if not args.grid and not args.layer:
        args.layer = "pvhm"

    grid = load_grid_input(args.grid, args.layer, args.exports, args.cell_size)
    hrus = grid_to_hrus(grid)
    summary = hru_summary(hrus)

    if args.out:
        out_stem = args.out
    elif args.layer:
        out_stem = hru_dir(args.exports, args.layer, args.cell_size) / f"hru_{args.cell_size}m"
    else:
        out_stem = args.grid.parent / f"hru_{args.cell_size}m" / f"hru_{args.cell_size}m"

    geojson_path, csv_path = export_hrus(hrus, out_stem)
    summary_path = out_stem.with_suffix(".summary.json")
    summary_path.write_text(json.dumps(summary, indent=2) + "\n")

    print(f"HRUs: {summary['hru_count']:,}")
    print(f"centroid_x/y CRS: {CRS_ALBERS}")
    print(f"centroid_lon/lat CRS: {CRS_WGS84}")
    print(f"Wrote {geojson_path}")
    print(f"Wrote {csv_path}")
    print(f"Wrote {summary_path}")


if __name__ == "__main__":
    main()
