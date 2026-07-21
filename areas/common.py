"""Shared helpers for area boundary extraction and export."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import geopandas as gpd
from shapely.geometry import box

CRS_ALBERS = "EPSG:3310"  # California Albers — metric projected CRS for HRU centroids
CRS_UTM = CRS_ALBERS  # alias used by grid generation
CRS_WGS84 = "EPSG:4326"


@dataclass
class AreaExport:
    layer_id: str
    name: str
    boundary: gpd.GeoDataFrame
    bbox: gpd.GeoDataFrame
    metadata: dict = field(default_factory=dict)


def bounds_dict(gdf: gpd.GeoDataFrame, label: str) -> dict:
    utm = gdf.total_bounds
    wgs = gdf.to_crs(CRS_WGS84).total_bounds
    return {
        "label": label,
        "crs_utm": CRS_UTM,
        "crs_wgs84": CRS_WGS84,
        "utm": {
            "min_easting": round(float(utm[0]), 3),
            "min_northing": round(float(utm[1]), 3),
            "max_easting": round(float(utm[2]), 3),
            "max_northing": round(float(utm[3]), 3),
        },
        "wgs84": {
            "west": round(float(wgs[0]), 6),
            "south": round(float(wgs[1]), 6),
            "east": round(float(wgs[2]), 6),
            "north": round(float(wgs[3]), 6),
        },
    }


def bbox_polygon(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    minx, miny, maxx, maxy = gdf.total_bounds
    return gpd.GeoDataFrame(
        {"name": ["bbox"]},
        geometry=[box(minx, miny, maxx, maxy)],
        crs=gdf.crs,
    )


def export_area(area: AreaExport, out_root: Path) -> Path:
    out_dir = out_root / area.layer_id
    out_dir.mkdir(parents=True, exist_ok=True)

    boundary = area.boundary.to_crs(CRS_WGS84)
    bbox = area.bbox.to_crs(CRS_WGS84)

    boundary.to_file(out_dir / "boundary.geojson", driver="GeoJSON")
    bbox.to_file(out_dir / "bbox.geojson", driver="GeoJSON")

    manifest = {
        "layer_id": area.layer_id,
        "name": area.name,
        "boundary_bounds": bounds_dict(area.boundary, "boundary"),
        "bbox_bounds": bounds_dict(area.bbox, "bbox"),
        **area.metadata,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")

    text = f"""# {area.name}
layer_id={area.layer_id}

## Boundary envelope
west={manifest['boundary_bounds']['wgs84']['west']}, south={manifest['boundary_bounds']['wgs84']['south']}, east={manifest['boundary_bounds']['wgs84']['east']}, north={manifest['boundary_bounds']['wgs84']['north']}

## Bounding box
west={manifest['bbox_bounds']['wgs84']['west']}, south={manifest['bbox_bounds']['wgs84']['south']}, east={manifest['bbox_bounds']['wgs84']['east']}, north={manifest['bbox_bounds']['wgs84']['north']}
"""
    (out_dir / "bounds.txt").write_text(text)

    return out_dir


def load_export(out_root: Path, layer_id: str, artifact: str = "boundary") -> gpd.GeoDataFrame:
    path = out_root / layer_id / f"{artifact}.geojson"
    if not path.exists():
        raise FileNotFoundError(
            f"Missing {path}. Run: python extract_areas.py {layer_id}"
        )
    return gpd.read_file(path)


def grid_dir(out_root: Path, layer_id: str, cell_size: int = 120) -> Path:
    return out_root / layer_id / f"grid_{int(cell_size)}m"


def grid_path(out_root: Path, layer_id: str, cell_size: int = 120) -> Path:
    return grid_dir(out_root, layer_id, cell_size) / f"grid_{int(cell_size)}m.geojson"


def load_grid(out_root: Path, layer_id: str, cell_size: int = 120) -> gpd.GeoDataFrame:
    path = grid_path(out_root, layer_id, cell_size)
    if not path.exists():
        raise FileNotFoundError(
            f"Missing {path}. Run: python generate_grid.py --layer {layer_id} --cell-size {cell_size}"
        )
    return gpd.read_file(path)


def hru_dir(out_root: Path, layer_id: str, cell_size: int = 120) -> Path:
    return out_root / layer_id / f"hru_{int(cell_size)}m"


def hru_path(out_root: Path, layer_id: str, cell_size: int = 120) -> Path:
    return hru_dir(out_root, layer_id, cell_size) / f"hru_{int(cell_size)}m.geojson"


def load_hrus(out_root: Path, layer_id: str, cell_size: int = 120) -> gpd.GeoDataFrame:
    path = hru_path(out_root, layer_id, cell_size)
    if not path.exists():
        raise FileNotFoundError(
            f"Missing {path}. Run: python generate_hrus.py --layer {layer_id} --cell-size {cell_size}"
        )
    return gpd.read_file(path)


def hru_crops_path(
    out_root: Path,
    layer_id: str,
    cell_size: int = 120,
    year: int = 2023,
) -> Path:
    return (
        hru_dir(out_root, layer_id, cell_size)
        / f"hru_{int(cell_size)}m_with_crops_{year}.geojson"
    )


def load_hru_crops(
    out_root: Path,
    layer_id: str,
    cell_size: int = 120,
    year: int = 2023,
) -> gpd.GeoDataFrame:
    path = hru_crops_path(out_root, layer_id, cell_size, year)
    if not path.exists():
        raise FileNotFoundError(
            f"Missing {path}. Run: python assign_crops.py --layer {layer_id} --year {year}"
        )
    return gpd.read_file(path)


def hru_elevation_path(
    out_root: Path,
    layer_id: str,
    cell_size: int = 120,
) -> Path:
    return (
        hru_dir(out_root, layer_id, cell_size)
        / f"hru_{int(cell_size)}m_with_elevation.geojson"
    )


def load_hru_elevation(
    out_root: Path,
    layer_id: str,
    cell_size: int = 120,
) -> gpd.GeoDataFrame:
    path = hru_elevation_path(out_root, layer_id, cell_size)
    if not path.exists():
        raise FileNotFoundError(
            f"Missing {path}. Run: python assign_elevation.py --layer {layer_id}"
        )
    return gpd.read_file(path)


def soils_dir(out_root: Path, layer_id: str) -> Path:
    return out_root / layer_id / "soils"


def soils_path(out_root: Path, layer_id: str) -> Path:
    return soils_dir(out_root, layer_id) / "hydrologic_soil_groups.geojson"


def load_soils(out_root: Path, layer_id: str) -> gpd.GeoDataFrame:
    path = soils_path(out_root, layer_id)
    if not path.exists():
        raise FileNotFoundError(
            f"Missing {path}. Run: python extract_soils.py --layer {layer_id}"
        )
    return gpd.read_file(path)


def hru_soils_path(
    out_root: Path,
    layer_id: str,
    cell_size: int = 120,
) -> Path:
    return hru_dir(out_root, layer_id, cell_size) / f"hru_{int(cell_size)}m_with_soils.geojson"


def load_hru_soils(
    out_root: Path,
    layer_id: str,
    cell_size: int = 120,
) -> gpd.GeoDataFrame:
    path = hru_soils_path(out_root, layer_id, cell_size)
    if not path.exists():
        raise FileNotFoundError(
            f"Missing {path}. Run: python assign_soils.py --layer {layer_id}"
        )
    return gpd.read_file(path)


def hru_flow_path(
    out_root: Path,
    layer_id: str,
    cell_size: int = 120,
) -> Path:
    return hru_dir(out_root, layer_id, cell_size) / f"hru_{int(cell_size)}m_with_flow.geojson"


def load_hru_flow(
    out_root: Path,
    layer_id: str,
    cell_size: int = 120,
) -> gpd.GeoDataFrame:
    path = hru_flow_path(out_root, layer_id, cell_size)
    if not path.exists():
        raise FileNotFoundError(
            f"Missing {path}. Run: python flow_direction.py --layer {layer_id}"
        )
    return gpd.read_file(path)


def hru_cn_path(
    out_root: Path,
    layer_id: str,
    cell_size: int = 120,
) -> Path:
    return hru_dir(out_root, layer_id, cell_size) / f"hru_{int(cell_size)}m_with_cn.geojson"


def load_hru_cn(
    out_root: Path,
    layer_id: str,
    cell_size: int = 120,
) -> gpd.GeoDataFrame:
    path = hru_cn_path(out_root, layer_id, cell_size)
    if not path.exists():
        raise FileNotFoundError(
            f"Missing {path}. Run: python calculate_cn.py --layer {layer_id}"
        )
    return gpd.read_file(path)


def hru_crop_demand_path(
    out_root: Path,
    layer_id: str,
    cell_size: int = 120,
    year: int = 2025,
) -> Path:
    return (
        hru_dir(out_root, layer_id, cell_size)
        / f"hru_{int(cell_size)}m_with_crop_demand_{year}.geojson"
    )


def load_hru_crop_demand(
    out_root: Path,
    layer_id: str,
    cell_size: int = 120,
    year: int = 2025,
) -> gpd.GeoDataFrame:
    path = hru_crop_demand_path(out_root, layer_id, cell_size, year)
    if not path.exists():
        raise FileNotFoundError(
            f"Missing {path}. Run: python crop_demand.py --layer {layer_id} "
            f"--eto-year {year}"
        )
    return gpd.read_file(path)


def hru_crop_return_path(
    out_root: Path,
    layer_id: str,
    cell_size: int = 120,
    year: int = 2024,
) -> Path:
    return (
        hru_dir(out_root, layer_id, cell_size)
        / f"hru_{int(cell_size)}m_with_crop_return_{year}.geojson"
    )


def load_hru_crop_return(
    out_root: Path,
    layer_id: str,
    cell_size: int = 120,
    year: int = 2024,
) -> gpd.GeoDataFrame:
    path = hru_crop_return_path(out_root, layer_id, cell_size, year)
    if not path.exists():
        raise FileNotFoundError(
            f"Missing {path}. Run: python crop_return.py --layer {layer_id} "
            f"--report-year {year}"
        )
    return gpd.read_file(path)
