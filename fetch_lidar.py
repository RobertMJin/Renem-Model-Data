"""Discover and download USGS 3DEP lidar for a study-area shapefile.

Uses the 3DEP STAC catalog to find Entwine Point Tile (EPT) projects that
overlap the AOI, then selects individual source LAZ tiles whose footprints
intersect the boundary. Raw LAZ files are pulled from the AWS Open Data
mirror (requester-pays on s3://usgs-lidar).

Discovery only (no AWS charges):

    python fetch_lidar.py --layer pvhm --dry-run

Download intersecting tiles:

    python fetch_lidar.py --shape georef/PVHM2024.shp --out georef/lidar

Clip the public EPT cloud to the AOI (requires PDAL on PATH):

    python fetch_lidar.py --layer pvhm --format ept --out georef/lidar

Data source: https://registry.opendata.aws/usgs-lidar/
STAC catalog: https://stac-api.d2s.org/collections/3dep
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

import geopandas as gpd
from shapely.geometry import box, mapping
from shapely.ops import unary_union

from areas.common import CRS_WGS84, bounds_dict
from areas.registry import list_layers
from generate_grid import load_shape

ROOT = Path(__file__).resolve().parent
DEFAULT_EXPORTS = ROOT / "georef" / "exports"

STAC_ITEMS_URL = "https://stac-api.d2s.org/api/v1/collections/3dep/items"
S3_PUBLIC_BUCKET = "usgs-lidar-public"
S3_RAW_BUCKET = "usgs-lidar"
S3_PUBLIC_HTTPS = f"https://s3-us-west-2.amazonaws.com/{S3_PUBLIC_BUCKET}"
AWS_NO_SIGN = ["aws", "s3", "--no-sign-request"]
AWS_REQUESTER = ["aws", "s3", "--request-payer", "requester"]


@dataclass
class LidarProject:
    project_id: str
    ept_url: str
    stac_bbox: tuple[float, float, float, float]
    pc_count: int | None = None


@dataclass
class LidarTile:
    project_id: str
    name: str
    laz_s3_uri: str
    bounds_3857: tuple[float, float, float, float]
    point_count: int | None = None


def wgs84_bbox(gdf: gpd.GeoDataFrame) -> tuple[float, float, float, float]:
    wgs = gdf.to_crs(CRS_WGS84)
    minx, miny, maxx, maxy = wgs.total_bounds
    return float(minx), float(miny), float(maxx), float(maxy)


def aoi_geometry_3857(gdf: gpd.GeoDataFrame, use_bbox: bool) -> gpd.GeoDataFrame:
    wgs = gdf.to_crs(CRS_WGS84)
    if use_bbox:
        minx, miny, maxx, maxy = wgs.total_bounds
        geom = box(minx, miny, maxx, maxy)
    else:
        geom = unary_union(wgs.geometry)
    return gpd.GeoDataFrame(geometry=[geom], crs=CRS_WGS84).to_crs("EPSG:3857")


def fetch_stac_projects(bbox: tuple[float, float, float, float]) -> list[LidarProject]:
    """Return 3DEP EPT projects whose catalog envelope intersects bbox."""
    minx, miny, maxx, maxy = bbox
    params = {
        "bbox": f"{minx},{miny},{maxx},{maxy}",
        "limit": 100,
    }
    url = f"{STAC_ITEMS_URL}?{urlencode(params)}"
    projects: list[LidarProject] = []

    while url:
        with urlopen(url, timeout=120) as resp:
            payload = json.load(resp)

        for feature in payload.get("features", []):
            assets = feature.get("assets", {})
            ept = assets.get("ept.json")
            if not ept:
                continue
            props = feature.get("properties", {})
            stac_bbox = tuple(float(v) for v in feature["bbox"])
            projects.append(
                LidarProject(
                    project_id=feature["id"],
                    ept_url=ept["href"],
                    stac_bbox=stac_bbox,
                    pc_count=props.get("pc:count"),
                )
            )

        next_link = next(
            (link["href"] for link in payload.get("links", []) if link.get("rel") == "next"),
            None,
        )
        url = next_link

    return projects


def _aws_ls(prefix: str, requester_pays: bool = False) -> list[str]:
    cmd = (AWS_REQUESTER if requester_pays else AWS_NO_SIGN) + ["ls", prefix]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or proc.stdout.strip() or "aws s3 ls failed")
    keys: list[str] = []
    for line in proc.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 4:
            keys.append(parts[-1])
    return keys


def _aws_cp(s3_uri: str, dest: Path, requester_pays: bool) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    cmd = (AWS_REQUESTER if requester_pays else AWS_NO_SIGN) + ["cp", s3_uri, str(dest)]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or proc.stdout.strip() or f"aws s3 cp failed: {s3_uri}")


def _fetch_json_public(project_id: str, key: str, retries: int = 4) -> dict | list:
    url = f"{S3_PUBLIC_HTTPS}/{project_id}/ept-sources/{key}"
    delay = 1.0
    for attempt in range(retries):
        try:
            with urlopen(url, timeout=60) as resp:
                return json.load(resp)
        except HTTPError as exc:
            if exc.code in {429, 500, 503} and attempt + 1 < retries:
                time.sleep(delay)
                delay *= 2
                continue
            raise
        except URLError:
            if attempt + 1 < retries:
                time.sleep(delay)
                delay *= 2
                continue
            raise
    raise RuntimeError(f"failed to fetch {url}")


def project_prefix(project_id: str) -> str:
    return f"s3://{S3_PUBLIC_BUCKET}/{project_id}/"


def _tile_from_source(meta: dict | list, project_id: str) -> LidarTile | None:
    if isinstance(meta, list):
        return None
    bounds = meta.get("bounds")
    laz_path = meta.get("path")
    if not bounds or len(bounds) != 6 or not laz_path:
        return None
    return LidarTile(
        project_id=project_id,
        name=Path(laz_path).name,
        laz_s3_uri=laz_path,
        bounds_3857=(bounds[0], bounds[1], bounds[3], bounds[4]),
        point_count=meta.get("points"),
    )


def list_project_tiles(
    project_id: str,
    aoi_3857: gpd.GeoDataFrame,
    *,
    max_workers: int = 24,
) -> list[LidarTile]:
    """List source LAZ tiles in a project that intersect the AOI."""
    prefix = project_prefix(project_id) + "ept-sources/"
    keys = [k for k in _aws_ls(prefix) if k.endswith(".json")]
    aoi_geom = aoi_3857.geometry.iloc[0]
    tiles: list[LidarTile] = []

    def load_tile(key: str) -> LidarTile | None:
        meta = _fetch_json_public(project_id, key)
        return _tile_from_source(meta, project_id)

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {pool.submit(load_tile, key): key for key in keys}
        for future in as_completed(futures):
            tile = future.result()
            if tile is None:
                continue
            tile_box = box(*tile.bounds_3857)
            if aoi_geom.intersects(tile_box):
                tiles.append(tile)

    tiles.sort(key=lambda t: t.name)
    return tiles


def bbox_area(bbox: tuple[float, float, float, float]) -> float:
    minx, miny, maxx, maxy = bbox
    return max(0.0, maxx - minx) * max(0.0, maxy - miny)


def select_projects(
    projects: list[LidarProject],
    project_filter: list[str] | None,
    aoi_bbox: tuple[float, float, float, float],
    *,
    include_broad: bool,
    broad_factor: float,
) -> list[LidarProject]:
    if project_filter:
        wanted = set(project_filter)
        selected = [p for p in projects if p.project_id in wanted]
        missing = wanted - {p.project_id for p in selected}
        if missing:
            raise ValueError(f"Unknown project id(s): {', '.join(sorted(missing))}")
        return selected

    if include_broad:
        return projects

    aoi_area = bbox_area(aoi_bbox)
    kept: list[LidarProject] = []
    skipped: list[str] = []
    for project in projects:
        if bbox_area(project.stac_bbox) <= broad_factor * aoi_area:
            kept.append(project)
        else:
            skipped.append(project.project_id)

    if skipped:
        print(
            "Skipping broad regional project(s) "
            f"(>{broad_factor:g}x AOI area; use --all-projects to include):"
        )
        for project_id in skipped:
            print(f"  {project_id}")
        print()

    return kept or projects


def write_manifest(
    out_dir: Path,
    boundary: gpd.GeoDataFrame,
    projects: list[LidarProject],
    tiles: list[LidarTile],
    *,
    use_bbox: bool,
) -> None:
    manifest = {
        "source": "USGS 3DEP LiDAR (AWS Open Data)",
        "stac_catalog": STAC_ITEMS_URL,
        "aoi_bounds": bounds_dict(boundary, "boundary"),
        "clip_mode": "bbox" if use_bbox else "boundary",
        "projects": [
            {
                "project_id": p.project_id,
                "ept_url": p.ept_url,
                "stac_bbox": p.stac_bbox,
                "pc_count": p.pc_count,
            }
            for p in projects
        ],
        "tiles": [
            {
                "project_id": t.project_id,
                "name": t.name,
                "laz_s3_uri": t.laz_s3_uri,
                "bounds_3857": t.bounds_3857,
                "point_count": t.point_count,
            }
            for t in tiles
        ],
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


def download_laz_tiles(tiles: list[LidarTile], out_dir: Path) -> None:
    for tile in tiles:
        dest = out_dir / tile.project_id / tile.name
        if dest.exists():
            print(f"  skip (exists) {dest.relative_to(out_dir)}")
            continue
        print(f"  download {tile.name}")
        _aws_cp(tile.laz_s3_uri, dest, requester_pays=True)


def clip_ept_projects(
    projects: list[LidarProject],
    boundary: gpd.GeoDataFrame,
    out_dir: Path,
    *,
    use_bbox: bool,
) -> None:
    if shutil.which("pdal") is None:
        raise RuntimeError(
            "PDAL is required for --format ept. Install PDAL or use --format laz."
        )

    wgs = boundary.to_crs(CRS_WGS84)
    if use_bbox:
        minx, miny, maxx, maxy = wgs.total_bounds
        bounds = f"([{minx}, {maxx}], [{miny}, {maxy}])"
        polygon = None
    else:
        geom = unary_union(wgs.geometry)
        bounds = None
        polygon = json.dumps(mapping(geom))

    for project in projects:
        dest = out_dir / project.project_id / f"{project.project_id}.laz"
        if dest.exists():
            print(f"  skip (exists) {dest.relative_to(out_dir)}")
            continue

        reader: dict = {
            "type": "readers.ept",
            "filename": project.ept_url,
        }
        if bounds is not None:
            reader["bounds"] = bounds
        else:
            reader["polygon"] = polygon

        pipeline = {
            "pipeline": [
                reader,
                {"type": "writers.las", "filename": str(dest), "minor_version": 4},
            ]
        }
        pipeline_path = out_dir / project.project_id / "pipeline.json"
        pipeline_path.parent.mkdir(parents=True, exist_ok=True)
        pipeline_path.write_text(json.dumps(pipeline, indent=2) + "\n")

        print(f"  clip EPT -> {dest.relative_to(out_dir)}")
        proc = subprocess.run(["pdal", "pipeline", str(pipeline_path)], check=False)
        if proc.returncode != 0:
            raise RuntimeError(f"PDAL failed for {project.project_id}")


def main() -> None:
    available = list_layers()
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--layer", help=f"cached export layer id ({', '.join(available)})")
    parser.add_argument("--shape", type=Path, help="boundary GeoJSON or shapefile")
    parser.add_argument("--exports", type=Path, default=DEFAULT_EXPORTS)
    parser.add_argument(
        "--out",
        type=Path,
        default=ROOT / "georef" / "lidar",
        help="output directory (default: georef/lidar)",
    )
    parser.add_argument(
        "--format",
        choices=("laz", "ept"),
        default="ept",
        help="ept: PDAL clip from public EPT (default); laz: raw tiles from s3://usgs-lidar (requester pays)",
    )
    parser.add_argument(
        "--all-projects",
        action="store_true",
        help="include very large regional projects (e.g. statewide mosaics)",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=12,
        help="parallel workers when scanning LAZ tile metadata (default: 12)",
    )
    parser.add_argument(
        "--project",
        action="append",
        dest="projects",
        metavar="ID",
        help="limit to specific 3DEP project id(s); repeatable",
    )
    parser.add_argument(
        "--bbox-only",
        action="store_true",
        help="clip/match using the rectangular envelope instead of the full boundary polygon",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="discover projects/tiles and write manifest.json without downloading",
    )
    args = parser.parse_args()

    if not args.layer and not args.shape:
        parser.error("Provide --shape PATH or --layer LAYER_ID")

    boundary = load_shape(args.shape, args.layer, args.exports)
    bbox = wgs84_bbox(boundary)
    aoi_3857 = aoi_geometry_3857(boundary, use_bbox=args.bbox_only)

    print("AOI WGS84 envelope:")
    print(
        f"  west={bbox[0]:.6f}, south={bbox[1]:.6f}, "
        f"east={bbox[2]:.6f}, north={bbox[3]:.6f}"
    )
    print(f"Clip mode: {'bbox' if args.bbox_only else 'boundary'}")
    print()

    print("Searching 3DEP STAC catalog...", flush=True)
    projects = fetch_stac_projects(bbox)
    projects = select_projects(
        projects,
        args.projects,
        bbox,
        include_broad=args.all_projects,
        broad_factor=8.0,
    )
    if not projects:
        print("No 3DEP EPT projects overlap this extent.")
        sys.exit(1)

    print(f"Found {len(projects)} project(s):")
    for project in projects:
        count = f"{project.pc_count:,} pts" if project.pc_count else "unknown size"
        print(f"  {project.project_id} ({count})")
    print()

    tiles: list[LidarTile] = []
    if args.format == "laz":
        print("Matching source LAZ tiles...", flush=True)
        for project in projects:
            print(f"  scanning {project.project_id}...", flush=True)
            matched = list_project_tiles(
                project.project_id,
                aoi_3857,
                max_workers=max(1, args.workers),
            )
            print(f"  {project.project_id}: {len(matched)} tile(s)", flush=True)
            tiles.extend(matched)
        print()
        if not tiles:
            print("No LAZ tiles intersect the AOI.")
            sys.exit(1)
        print(f"Total tiles selected: {len(tiles)}")
    print()

    args.out.mkdir(parents=True, exist_ok=True)
    write_manifest(args.out, boundary, projects, tiles, use_bbox=args.bbox_only)

    if args.dry_run:
        print(f"Dry run complete. Manifest -> {args.out / 'manifest.json'}")
        return

    if args.format == "laz":
        print("Downloading LAZ tiles (s3://usgs-lidar, requester pays)...")
        download_laz_tiles(tiles, args.out)
    else:
        print("Clipping public EPT with PDAL...")
        clip_ept_projects(projects, boundary, args.out, use_bbox=args.bbox_only)

    print()
    print(f"Done -> {args.out}")


if __name__ == "__main__":
    main()
