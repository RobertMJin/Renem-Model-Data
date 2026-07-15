"""Generate a regular square-cell grid clipped to a polygon boundary."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import geopandas as gpd
import numpy as np
from shapely.geometry import box

from areas.common import CRS_UTM, CRS_WGS84, grid_dir, load_export
from areas.registry import list_layers

ROOT = Path(__file__).resolve().parent
DEFAULT_EXPORTS = ROOT / "georef" / "exports"
DEFAULT_CELL_SIZE = 120  # meters


def load_shape(path: Path | None, layer_id: str | None, exports_root: Path) -> gpd.GeoDataFrame:
    if path is not None:
        if not path.exists():
            raise FileNotFoundError(f"Shape not found: {path}")
        return gpd.read_file(path)

    if layer_id is None:
        raise ValueError("Provide --shape PATH or --layer LAYER_ID")

    return load_export(exports_root, layer_id, artifact="boundary")


def generate_grid(
    shape: gpd.GeoDataFrame,
    cell_size: float = DEFAULT_CELL_SIZE,
    crs: str = CRS_UTM,
) -> gpd.GeoDataFrame:
    """Build a fishnet of square cells covering shape's bounds, clipped to the polygon."""
    if cell_size <= 0:
        raise ValueError("cell_size must be positive")

    boundary = shape.to_crs(crs)
    if boundary.empty:
        raise ValueError("Input shape is empty")

    if len(boundary) > 1:
        boundary = boundary.dissolve()

    region = boundary.geometry.union_all()
    minx, miny, maxx, maxy = boundary.total_bounds

    # Snap envelope to cell edges so cells align on a fixed metric grid.
    grid_minx = np.floor(minx / cell_size) * cell_size
    grid_miny = np.floor(miny / cell_size) * cell_size
    grid_maxx = np.ceil(maxx / cell_size) * cell_size
    grid_maxy = np.ceil(maxy / cell_size) * cell_size

    xs = np.arange(grid_minx, grid_maxx, cell_size)
    ys = np.arange(grid_miny, grid_maxy, cell_size)
    ncols = len(xs)
    nrows = len(ys)

    geometries = []
    rows = []
    cols = []
    cell_ids = []

    for row_idx, y in enumerate(ys):
        for col_idx, x in enumerate(xs):
            cell = box(x, y, x + cell_size, y + cell_size)
            if cell.intersects(region):
                geometries.append(cell)
                rows.append(row_idx)
                cols.append(col_idx)
                cell_ids.append(row_idx * ncols + col_idx)

    grid = gpd.GeoDataFrame(
        {
            "cell_id": cell_ids,
            "row": rows,
            "col": cols,
            "cell_size_m": cell_size,
        },
        geometry=geometries,
        crs=crs,
    )

    grid = gpd.clip(grid, boundary)

    # Drop numerical slivers from polygon clipping.
    min_area = cell_size**2 * 0.001
    grid = grid[grid.geometry.area >= min_area].copy()
    grid.reset_index(drop=True, inplace=True)

    return grid


def grid_summary(grid: gpd.GeoDataFrame, cell_size: float) -> dict:
    minx, miny, maxx, maxy = grid.total_bounds
    width_m = maxx - minx
    height_m = maxy - miny
    area_m2 = float(grid.geometry.area.sum())
    return {
        "cell_size_m": cell_size,
        "cell_count": len(grid),
        "crs": str(grid.crs),
        "envelope_m": {
            "min_easting": round(minx, 3),
            "min_northing": round(miny, 3),
            "max_easting": round(maxx, 3),
            "max_northing": round(maxy, 3),
            "width": round(width_m, 3),
            "height": round(height_m, 3),
        },
        "total_area_km2": round(area_m2 / 1e6, 3),
        "nominal_cell_area_m2": cell_size**2,
    }


def main() -> None:
    available = list_layers()
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog=f"Cached layer ids: {', '.join(available)}",
    )
    parser.add_argument(
        "--layer",
        metavar="LAYER_ID",
        help="cached export layer id (e.g. pvhm, dwr_gsa_pajaro)",
    )
    parser.add_argument(
        "--shape",
        type=Path,
        metavar="PATH",
        help="path to boundary GeoJSON or shapefile",
    )
    parser.add_argument(
        "--cell-size",
        type=float,
        default=DEFAULT_CELL_SIZE,
        help=f"cell width/height in meters (default: {DEFAULT_CELL_SIZE})",
    )
    parser.add_argument(
        "--exports",
        type=Path,
        default=DEFAULT_EXPORTS,
        help=f"root directory for cached area exports (default: {DEFAULT_EXPORTS})",
    )
    parser.add_argument(
        "--out",
        type=Path,
        help="output GeoJSON path (default: georef/exports/<layer>/grid_<size>m/grid_<size>m.geojson)",
    )
    args = parser.parse_args()

    if args.shape and args.layer:
        parser.error("use only one of --shape or --layer")
    if not args.shape and not args.layer:
        args.layer = "pvhm"

    shape = load_shape(args.shape, args.layer, args.exports)
    grid = generate_grid(shape, cell_size=args.cell_size)
    summary = grid_summary(grid, args.cell_size)

    if args.out:
        out_path = args.out
    elif args.layer:
        out_dir = grid_dir(args.exports, args.layer, args.cell_size)
        out_path = out_dir / f"grid_{int(args.cell_size)}m.geojson"
    else:
        stem = args.shape.stem if args.shape else "grid"
        out_path = args.exports / f"{stem}_grid_{int(args.cell_size)}m" / f"{stem}_grid_{int(args.cell_size)}m.geojson"

    out_path.parent.mkdir(parents=True, exist_ok=True)
    grid.to_crs(CRS_WGS84).to_file(out_path, driver="GeoJSON")

    summary_path = out_path.with_suffix(".summary.json")
    summary_path.write_text(json.dumps(summary, indent=2) + "\n")

    print(f"Grid: {summary['cell_count']:,} cells @ {summary['cell_size_m']} m")
    print(f"CRS:  {summary['crs']}")
    print(f"Area: {summary['total_area_km2']} km²")
    print(f"Envelope: {summary['envelope_m']['width']:.0f} m × {summary['envelope_m']['height']:.0f} m")
    print(f"Wrote {out_path}")
    print(f"Wrote {summary_path}")


if __name__ == "__main__":
    main()
