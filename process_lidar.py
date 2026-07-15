"""Build and map a clipped elevation raster from local LAZ tiles.

The default workflow reads every ``*.laz`` file in ``georef/lidar``, keeps
classified ground points, combines overlapping tiles by mean elevation,
clips the result to the DWR Pajaro GSA boundary, and writes a GeoTIFF plus an
interactive HTML map.
"""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path

import folium
import geopandas as gpd
import laspy
import matplotlib
import numpy as np
import rasterio
from matplotlib import pyplot as plt
from pyproj import CRS, Transformer
from rasterio.features import geometry_mask
from rasterio.transform import from_origin
from rasterio.warp import transform_bounds

from areas.common import CRS_ALBERS, CRS_WGS84, load_export

matplotlib.use("Agg")

ROOT = Path(__file__).resolve().parent
DEFAULT_INPUT = ROOT / "georef" / "lidar"
DEFAULT_EXPORTS = ROOT / "georef" / "exports"
DEFAULT_LAYER = "dwr_gsa_pajaro"
DEFAULT_RESOLUTION = 10.0
NODATA = -9999.0
US_SURVEY_FOOT_TO_METER = 1200.0 / 3937.0


@dataclass(frozen=True)
class TileInfo:
    path: Path
    source_crs: CRS
    z_to_meters: float
    point_count: int
    bounds: tuple[float, float, float, float]


def infer_source_crs(path: Path, header: laspy.LasHeader) -> CRS:
    """Infer horizontal CRS, correcting known Central Coast unit metadata."""
    name = path.name.upper()
    zone_match = re.search(r"(?:^|_)Z([34])(?:_|$)", name)
    if zone_match:
        return CRS.from_epsg(2227 if zone_match.group(1) == "3" else 2228)

    parsed = header.parse_crs()
    if parsed is None:
        raise ValueError(
            f"{path.name}: missing CRS; include _Z3_/_Z4_ in the filename "
            "or provide LAZ files with CRS metadata"
        )

    # These 2010 Central Coast files advertise meter variants while storing
    # State Plane coordinates in US survey feet.
    epsg = parsed.to_epsg()
    if header.mins[0] > 4_000_000 and epsg in {26943, 26944}:
        return CRS.from_epsg(2227 if epsg == 26943 else 2228)
    return parsed


def vertical_factor(source_crs: CRS, z_unit: str) -> float:
    if z_unit == "meters":
        return 1.0
    if z_unit == "feet":
        return 0.3048
    if z_unit == "us-ft":
        return US_SURVEY_FOOT_TO_METER

    axis = source_crs.axis_info
    if axis and axis[0].unit_name.lower() in {"foot", "us survey foot"}:
        return float(axis[0].unit_conversion_factor)
    return 1.0


def inspect_tiles(input_dir: Path, z_unit: str) -> list[TileInfo]:
    paths = sorted(input_dir.glob("*.laz"))
    if not paths:
        raise FileNotFoundError(f"No .laz files found in {input_dir}")

    tiles: list[TileInfo] = []
    for path in paths:
        with laspy.open(path) as reader:
            header = reader.header
            source_crs = infer_source_crs(path, header)
            tiles.append(
                TileInfo(
                    path=path,
                    source_crs=source_crs,
                    z_to_meters=vertical_factor(source_crs, z_unit),
                    point_count=int(header.point_count),
                    bounds=(
                        float(header.mins[0]),
                        float(header.mins[1]),
                        float(header.maxs[0]),
                        float(header.maxs[1]),
                    ),
                )
            )
    return tiles


def tile_intersects_boundary(tile: TileInfo, boundary: gpd.GeoDataFrame) -> bool:
    tile_boundary = boundary.to_crs(tile.source_crs)
    minx, miny, maxx, maxy = tile.bounds
    bminx, bminy, bmaxx, bmaxy = tile_boundary.total_bounds
    return not (maxx < bminx or minx > bmaxx or maxy < bminy or miny > bmaxy)


def raster_layout(
    boundary: gpd.GeoDataFrame, resolution: float
) -> tuple[rasterio.Affine, int, int]:
    minx, miny, maxx, maxy = boundary.total_bounds
    minx = np.floor(minx / resolution) * resolution
    miny = np.floor(miny / resolution) * resolution
    maxx = np.ceil(maxx / resolution) * resolution
    maxy = np.ceil(maxy / resolution) * resolution
    width = int(round((maxx - minx) / resolution))
    height = int(round((maxy - miny) / resolution))
    return from_origin(minx, maxy, resolution, resolution), width, height


def accumulate_tile(
    tile: TileInfo,
    boundary: gpd.GeoDataFrame,
    transform: rasterio.Affine,
    width: int,
    height: int,
    sums: np.ndarray,
    counts: np.ndarray,
    *,
    ground_class: int,
    chunk_size: int,
) -> int:
    """Add one tile's classified ground points to raster sum/count arrays."""
    native_boundary = boundary.to_crs(tile.source_crs)
    bminx, bminy, bmaxx, bmaxy = native_boundary.total_bounds
    transformer = Transformer.from_crs(tile.source_crs, boundary.crs, always_xy=True)
    accepted = 0

    with laspy.open(tile.path) as reader:
        for points in reader.chunk_iterator(chunk_size):
            classification = np.asarray(points.classification)
            x = np.asarray(points.x)
            y = np.asarray(points.y)
            keep = (
                (classification == ground_class)
                & (x >= bminx)
                & (x <= bmaxx)
                & (y >= bminy)
                & (y <= bmaxy)
            )
            if not np.any(keep):
                continue

            out_x, out_y = transformer.transform(x[keep], y[keep])
            z = np.asarray(points.z)[keep] * tile.z_to_meters
            cols = np.floor((out_x - transform.c) / transform.a).astype(np.int64)
            rows = np.floor((transform.f - out_y) / -transform.e).astype(np.int64)
            valid = (
                np.isfinite(z)
                & (rows >= 0)
                & (rows < height)
                & (cols >= 0)
                & (cols < width)
            )
            if not np.any(valid):
                continue

            flat = rows[valid] * width + cols[valid]
            np.add.at(sums.ravel(), flat, z[valid])
            np.add.at(counts.ravel(), flat, 1)
            accepted += int(np.count_nonzero(valid))
    return accepted


def write_rasters(
    elevation_path: Path,
    count_path: Path,
    sums: np.ndarray,
    counts: np.ndarray,
    boundary: gpd.GeoDataFrame,
    transform: rasterio.Affine,
) -> tuple[np.ndarray, np.ndarray]:
    inside = geometry_mask(
        boundary.geometry,
        out_shape=sums.shape,
        transform=transform,
        invert=True,
    )
    valid = inside & (counts > 0)
    elevation = np.full(sums.shape, NODATA, dtype=np.float32)
    elevation[valid] = (sums[valid] / counts[valid]).astype(np.float32)
    clipped_counts = np.where(inside, counts, 0).astype(np.uint32)

    profile = {
        "driver": "GTiff",
        "height": elevation.shape[0],
        "width": elevation.shape[1],
        "count": 1,
        "crs": boundary.crs,
        "transform": transform,
        "compress": "deflate",
        "tiled": True,
    }
    with rasterio.open(
        elevation_path, "w", dtype="float32", nodata=NODATA, **profile
    ) as dst:
        dst.write(elevation, 1)
        dst.set_band_description(1, "Mean ground elevation (meters)")
        dst.update_tags(
            units="meters",
            aggregation="mean of classified ground points",
        )

    with rasterio.open(
        count_path, "w", dtype="uint32", nodata=0, **profile
    ) as dst:
        dst.write(clipped_counts, 1)
        dst.set_band_description(1, "Ground point count")

    return elevation, valid


def save_map(
    map_path: Path,
    image_path: Path,
    elevation: np.ndarray,
    valid: np.ndarray,
    boundary: gpd.GeoDataFrame,
    transform: rasterio.Affine,
    *,
    opacity: float,
) -> tuple[float, float]:
    values = elevation[valid]
    low, high = np.percentile(values, [2, 98])
    rendered = np.ma.masked_where(~valid, elevation)
    plt.imsave(
        image_path,
        rendered,
        cmap="terrain",
        vmin=float(low),
        vmax=float(high),
    )

    west, south, east, north = transform_bounds(
        boundary.crs,
        CRS_WGS84,
        transform.c,
        transform.f + transform.e * elevation.shape[0],
        transform.c + transform.a * elevation.shape[1],
        transform.f,
        densify_pts=21,
    )
    wgs = boundary.to_crs(CRS_WGS84)
    center = wgs.geometry.union_all().centroid
    m = folium.Map(location=[center.y, center.x], zoom_start=11, tiles="CartoDB positron")
    folium.raster_layers.ImageOverlay(
        image=str(image_path),
        bounds=[[south, west], [north, east]],
        opacity=opacity,
        name="Ground elevation",
        interactive=True,
        cross_origin=False,
        zindex=1,
    ).add_to(m)
    folium.GeoJson(
        wgs.__geo_interface__,
        name="DWR GSA boundary",
        style_function=lambda _: {
            "color": "#0057b8",
            "weight": 3,
            "fillOpacity": 0,
        },
    ).add_to(m)
    folium.LayerControl().add_to(m)
    m.save(map_path)
    return float(low), float(high)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--layer", default=DEFAULT_LAYER)
    parser.add_argument("--exports", type=Path, default=DEFAULT_EXPORTS)
    parser.add_argument("--resolution", type=float, default=DEFAULT_RESOLUTION)
    parser.add_argument("--ground-class", type=int, default=2)
    parser.add_argument("--chunk-size", type=int, default=2_000_000)
    parser.add_argument(
        "--z-unit",
        choices=("auto", "meters", "feet", "us-ft"),
        default="auto",
        help="source elevation unit; auto uses the inferred horizontal CRS",
    )
    parser.add_argument(
        "--out",
        type=Path,
        help="output directory (default: georef/exports/<layer>/elevation)",
    )
    parser.add_argument("--opacity", type=float, default=0.75)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="inspect files and report intersecting tiles without reading points",
    )
    args = parser.parse_args()

    if args.resolution <= 0:
        parser.error("--resolution must be positive")
    if args.chunk_size <= 0:
        parser.error("--chunk-size must be positive")
    if not 0 <= args.opacity <= 1:
        parser.error("--opacity must be between 0 and 1")

    boundary = load_export(args.exports, args.layer, "boundary").to_crs(CRS_ALBERS)
    tiles = inspect_tiles(args.input, args.z_unit)
    selected = [tile for tile in tiles if tile_intersects_boundary(tile, boundary)]

    print(f"Found {len(tiles)} LAZ file(s); {len(selected)} intersect the {args.layer} boundary.")
    for tile in selected:
        epsg = tile.source_crs.to_epsg() or tile.source_crs.name
        print(
            f"  {tile.path.name}: {tile.point_count:,} points, "
            f"CRS={epsg}, z->m={tile.z_to_meters:.9f}"
        )
    if not selected:
        raise RuntimeError("No LAZ tiles intersect the clipping boundary")
    if args.dry_run:
        return

    out_dir = args.out or args.exports / args.layer / "elevation"
    out_dir.mkdir(parents=True, exist_ok=True)
    elevation_path = out_dir / f"ground_elevation_{args.resolution:g}m.tif"
    count_path = out_dir / f"ground_point_count_{args.resolution:g}m.tif"
    image_path = out_dir / f"ground_elevation_{args.resolution:g}m.png"
    map_path = out_dir / "elevation_map.html"
    summary_path = out_dir / "summary.json"

    transform, width, height = raster_layout(boundary, args.resolution)
    sums = np.zeros((height, width), dtype=np.float64)
    counts = np.zeros((height, width), dtype=np.uint32)
    accepted_total = 0

    for index, tile in enumerate(selected, start=1):
        print(f"[{index}/{len(selected)}] Processing {tile.path.name}...", flush=True)
        accepted = accumulate_tile(
            tile,
            boundary,
            transform,
            width,
            height,
            sums,
            counts,
            ground_class=args.ground_class,
            chunk_size=args.chunk_size,
        )
        accepted_total += accepted
        print(f"  accumulated {accepted:,} ground points")

    elevation, valid = write_rasters(
        elevation_path,
        count_path,
        sums,
        counts,
        boundary,
        transform,
    )
    if not np.any(valid):
        raise RuntimeError(
            f"No class {args.ground_class} points fell inside the boundary"
        )
    display_low, display_high = save_map(
        map_path,
        image_path,
        elevation,
        valid,
        boundary,
        transform,
        opacity=args.opacity,
    )

    values = elevation[valid]
    summary = {
        "input_directory": str(args.input),
        "boundary_layer": args.layer,
        "input_file_count": len(tiles),
        "intersecting_file_count": len(selected),
        "ground_class": args.ground_class,
        "accepted_ground_points": accepted_total,
        "aggregation": "mean",
        "horizontal_crs": CRS_ALBERS,
        "vertical_units": "meters",
        "resolution_m": args.resolution,
        "covered_cell_count": int(np.count_nonzero(valid)),
        "elevation_min_m": float(values.min()),
        "elevation_mean_m": float(values.mean()),
        "elevation_max_m": float(values.max()),
        "map_display_percentiles_m": [display_low, display_high],
        "elevation_raster": str(elevation_path),
        "point_count_raster": str(count_path),
        "map": str(map_path),
        "input_files": [tile.path.name for tile in selected],
    }
    summary_path.write_text(json.dumps(summary, indent=2) + "\n")

    print(f"Saved elevation raster: {elevation_path}")
    print(f"Saved overlap count raster: {count_path}")
    print(f"Saved interactive map: {map_path}")


if __name__ == "__main__":
    main()
