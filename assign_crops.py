"""Assign DWR Statewide Crop Mapping land use to HRUs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

import geopandas as gpd
import pandas as pd

from areas.common import CRS_ALBERS, CRS_WGS84, hru_dir, load_hrus
from areas.registry import list_layers

ROOT = Path(__file__).resolve().parent
DEFAULT_EXPORTS = ROOT / "georef" / "exports"
DEFAULT_CELL_SIZE = 120

# https://data.ca.gov/dataset/statewide-crop-mapping
CROP_SERVICES: dict[int, str] = {
    2023: (
        "https://utility.arcgis.com/usrsvcs/servers/d94e891e00364e49a2ed9e9e2e27837d"
        "/rest/services/Planning/i15_Crop_Mapping_2023/MapServer/0"
    ),
}

CROP_FIELDS = [
    "CLASS1",
    "SUBCLASS1",
    "SPECOND1",
    "SYMB_CLASS",
    "MULTIUSE",
    "PCNT1",
    "CLASS2",
    "SUBCLASS2",
    "PCNT2",
    "UniqueID",
]

CROP_DATASET_URL = "https://data.ca.gov/dataset/statewide-crop-mapping"


def crops_dir(exports_root: Path, layer_id: str, year: int) -> Path:
    return exports_root / layer_id / f"crops_{year}"


def hru_bbox_wgs84(hrus: gpd.GeoDataFrame) -> tuple[float, float, float, float]:
    wgs = hrus.to_crs(CRS_WGS84)
    minx, miny, maxx, maxy = wgs.total_bounds
    return float(minx), float(miny), float(maxx), float(maxy)


def fetch_crops(
    bbox: tuple[float, float, float, float],
    year: int = 2023,
    page_size: int = 2000,
) -> gpd.GeoDataFrame:
    """Download crop polygons from the DWR map service for a WGS84 envelope."""
    if year not in CROP_SERVICES:
        known = ", ".join(str(y) for y in sorted(CROP_SERVICES))
        raise ValueError(f"Unsupported water year {year}. Available: {known}")

    service = CROP_SERVICES[year]
    minx, miny, maxx, maxy = bbox
    features: list[dict] = []
    offset = 0

    while True:
        params = {
            "where": "1=1",
            "geometry": f"{minx},{miny},{maxx},{maxy}",
            "geometryType": "esriGeometryEnvelope",
            "inSR": 4326,
            "spatialRel": "esriSpatialRelIntersects",
            "outFields": ",".join(CROP_FIELDS),
            "outSR": 4326,
            "f": "geojson",
            "resultOffset": offset,
            "resultRecordCount": page_size,
        }
        url = f"{service}/query?{urlencode(params)}"
        with urlopen(url, timeout=120) as response:
            data = json.load(response)

        if "error" in data:
            raise RuntimeError(data["error"])

        batch = data.get("features", [])
        if not batch:
            break

        features.extend(batch)
        print(f"  fetched {len(batch):,} crop polygons (total {len(features):,})")

        if len(batch) < page_size:
            break
        offset += page_size

    if not features:
        raise ValueError("No crop features returned for HRU extent")

    return gpd.GeoDataFrame.from_features(features, crs=CRS_WGS84)


def crop_label(row: pd.Series) -> str:
    c1 = str(row.get("CLASS1", "")).strip()
    s1 = str(row.get("SUBCLASS1", "")).strip()
    if c1 in ("", "None", "nan", "**"):
        return str(row.get("SYMB_CLASS", "unknown"))
    if s1 in ("", "None", "nan", "**"):
        return c1
    return f"{c1}-{s1}"


def assign_crops_to_hrus(hrus: gpd.GeoDataFrame, crops: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Intersect crops with HRUs and assign the dominant land use by area."""
    hru_metric = hrus.to_crs(CRS_ALBERS)
    crop_metric = crops.to_crs(CRS_ALBERS)

    crop_cols = [c for c in CROP_FIELDS if c in crop_metric.columns]
    joined = gpd.overlay(
        hru_metric[["hru_id", "geometry"]],
        crop_metric[crop_cols + ["geometry"]],
        how="intersection",
    )
    if joined.empty:
        raise ValueError("No overlap between HRUs and crop polygons")

    joined["intersect_m2"] = joined.geometry.area
    joined["crop_label"] = joined.apply(crop_label, axis=1)

    dominant = (
        joined.sort_values("intersect_m2", ascending=False)
        .groupby("hru_id", as_index=False)
        .first()
    )

    hru_areas = hru_metric.set_index("hru_id").geometry.area
    dominant["crop_area_m2"] = dominant["intersect_m2"]
    dominant["crop_frac"] = (dominant["intersect_m2"] / dominant["hru_id"].map(hru_areas)).round(4)

    assign_cols = [
        "hru_id",
        "crop_label",
        "CLASS1",
        "SUBCLASS1",
        "SPECOND1",
        "SYMB_CLASS",
        "MULTIUSE",
        "PCNT1",
        "crop_area_m2",
        "crop_frac",
        "UniqueID",
    ]
    assign_cols = [c for c in assign_cols if c in dominant.columns]
    assignments = dominant[assign_cols].rename(
        columns={
            "CLASS1": "crop_class1",
            "SUBCLASS1": "crop_subclass1",
            "SPECOND1": "crop_specialty1",
            "SYMB_CLASS": "crop_symb_class",
            "MULTIUSE": "crop_multiuse",
            "PCNT1": "crop_field_pct1",
            "UniqueID": "crop_unique_id",
        }
    )

    result = hru_metric.drop(columns="geometry").merge(assignments, on="hru_id", how="left")
    result = hru_metric[["hru_id", "geometry"]].merge(result, on="hru_id")
    result = gpd.GeoDataFrame(result, geometry="geometry", crs=CRS_ALBERS)

    # HRUs with no crop overlap
    missing = result["crop_label"].isna().sum()
    if missing:
        print(f"  {missing:,} HRU(s) have no crop polygon overlap")

    return result


def export_hru_crops(hrus_with_crops: gpd.GeoDataFrame, out_stem: Path, year: int) -> tuple[Path, Path]:
    out_stem.parent.mkdir(parents=True, exist_ok=True)
    geojson_path = out_stem.with_suffix(".geojson")
    csv_path = out_stem.with_suffix(".csv")

    export = hrus_with_crops.to_crs(CRS_WGS84)
    export["crop_water_year"] = year
    export.to_file(geojson_path, driver="GeoJSON")

    table = export.drop(columns="geometry")
    table.to_csv(csv_path, index=False)

    return geojson_path, csv_path


def main() -> None:
    available = list_layers()
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog=f"HRU layers: {', '.join(available)}",
    )
    parser.add_argument("--layer", default="dwr_gsa_pajaro", help="HRU export layer id")
    parser.add_argument("--cell-size", type=int, default=DEFAULT_CELL_SIZE)
    parser.add_argument("--year", type=int, default=2023, choices=sorted(CROP_SERVICES))
    parser.add_argument("--exports", type=Path, default=DEFAULT_EXPORTS)
    parser.add_argument(
        "--crops",
        type=Path,
        help="use existing crop GeoJSON instead of downloading",
    )
    parser.add_argument("--out", type=Path, help="output stem (default: .../hru_<size>m_with_crops_<year>)")
    args = parser.parse_args()

    hrus = load_hrus(args.exports, args.layer, args.cell_size)
    bbox = hru_bbox_wgs84(hrus)

    if args.crops:
        print(f"Loading crops from {args.crops}")
        crops = gpd.read_file(args.crops)
    else:
        print(f"Fetching WY{args.year} crop mapping for HRU extent...")
        print(f"  bbox (WGS84): {bbox}")
        crops = fetch_crops(bbox, year=args.year)

        cache_dir = crops_dir(args.exports, args.layer, args.year)
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_path = cache_dir / f"crops_{args.year}.geojson"
        crops.to_file(cache_path, driver="GeoJSON")
        print(f"  cached {len(crops):,} crop polygons -> {cache_path}")

    print("Assigning dominant crop per HRU...")
    hrus_with_crops = assign_crops_to_hrus(hrus, crops)

    if args.out:
        out_stem = args.out
    else:
        out_stem = (
            hru_dir(args.exports, args.layer, args.cell_size)
            / f"hru_{args.cell_size}m_with_crops_{args.year}"
        )

    geojson_path, csv_path = export_hru_crops(hrus_with_crops, out_stem, args.year)

    with_crop = hrus_with_crops["crop_label"].notna().sum()
    print(f"HRUs with crop assignment: {with_crop:,} / {len(hrus_with_crops):,}")
    print(f"Top crops:")
    print(hrus_with_crops["crop_label"].value_counts().head(10).to_string())
    print(f"Wrote {csv_path}")
    print(f"Wrote {geojson_path}")


if __name__ == "__main__":
    main()
