"""Assign annual reference ET and screening-level crop water demand to HRUs.

The ETo input is expected to contain one daily band per day in the requested
year. Annual ETo is interpolated bilinearly at each HRU centroid. Crop demand
uses the full HRU area, matching the current assumption that the dominant crop
occupies 100 percent of each classified HRU.

The bundled Kc values are explicit screening assumptions, not irrigation
schedules. CIMIS Kc varies by crop, growth stage, planting date, canopy, and
soil wetness. Supply ``--kc-config`` to replace the defaults for calibrated
work.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.windows import Window

from areas.common import (
    CRS_ALBERS,
    CRS_WGS84,
    hru_crop_demand_path,
    hru_crops_path,
    load_hru_crops,
)
from areas.registry import list_layers

ROOT = Path(__file__).resolve().parent
DEFAULT_EXPORTS = ROOT / "georef" / "exports"
DEFAULT_ETO_RASTER = (
    ROOT / "georef" / "evapotranpiration" / "eto_20250101_20251231_v1.tif"
)
DEFAULT_LAYER = "dwr_gsa_pajaro"
DEFAULT_CELL_SIZE = 120
DEFAULT_CROP_YEAR = 2023
DEFAULT_ETO_YEAR = 2025
M3_PER_ACRE_FOOT = 1233.48184

CIMIS_AGRONOMIC_URL = (
    "https://cimis-legacy.water.ca.gov/Content/PDF/"
    "21427-KcAgronomicGrassandVeg.pdf"
)
CIMIS_TREES_URL = (
    "https://cimis-legacy.water.ca.gov/Content/PDF/"
    "21428-KcTreesandVines.pdf"
)

# Representative constant Kc scenario requested for the first-pass analysis.
# These broad classes cannot reproduce the crop- and growth-stage-specific
# curves in the CIMIS leaflets. Keep the assumptions in output provenance and
# permit complete replacement through --kc-config.
DEFAULT_KC: dict[str, float | None] = {
    "R": 1.05,
    "P": 0.95,
    "G": 0.85,
    "T": 0.85,
    "F": 0.85,
    "C": 0.65,
    "D": 0.75,
    "V": 0.55,
    "YP": 0.40,
    "I": 0.20,
    "UL": 0.80,
    "U": 0.30,
    "X": 0.0,
}

OUTPUT_FIELDS = [
    "hru_area_m2",
    "eto_year",
    "eto_annual_mm",
    "eto_valid_days",
    "eto_spatial_support",
    "eto_status",
    "kc",
    "kc_basis",
    "etc_annual_mm",
    "crop_demand_m3",
    "crop_demand_acre_ft",
    "crop_demand_status",
]


def _clean_code(value: object) -> str | None:
    if value is None or pd.isna(value):
        return None
    code = str(value).strip().upper()
    if not code or code in {"NAN", "NONE", "**"}:
        return None
    return code


def dwr_crop_code(row: pd.Series) -> str | None:
    """Resolve the broad DWR crop class used by the Kc scenario."""
    for field in ("crop_class1", "crop_symb_class"):
        code = _clean_code(row.get(field))
        if code:
            return code
    label = _clean_code(row.get("crop_label"))
    return label.split("-", 1)[0] if label else None


def load_kc_config(path: Path | None) -> tuple[dict[str, float | None], str]:
    """Load an optional JSON object mapping DWR class codes to Kc values."""
    if path is None:
        return DEFAULT_KC.copy(), "screening default; replace with --kc-config"
    data = json.loads(path.read_text())
    if not isinstance(data, dict):
        raise ValueError("Kc config must be a JSON object mapping crop code to Kc")

    result: dict[str, float | None] = {}
    for raw_code, raw_value in data.items():
        code = str(raw_code).strip().upper()
        if not code:
            raise ValueError("Kc config contains an empty crop code")
        if raw_value is None:
            result[code] = None
            continue
        value = float(raw_value)
        if not np.isfinite(value) or value < 0:
            raise ValueError(f"Kc for {code} must be a finite nonnegative number")
        result[code] = value
    return result, f"custom config: {path}"


def _annual_eto_grid(
    src: rasterio.io.DatasetReader,
    window: Window,
) -> tuple[np.ndarray, np.ndarray]:
    """Sum valid daily ETo bands and count valid days at each raster cell."""
    shape = (int(window.height), int(window.width))
    annual = np.zeros(shape, dtype=np.float64)
    valid_days = np.zeros(shape, dtype=np.int16)
    for band in range(1, src.count + 1):
        daily = src.read(band, window=window, masked=True)
        valid = ~np.ma.getmaskarray(daily)
        annual[valid] += np.asarray(daily.data, dtype=np.float64)[valid]
        valid_days[valid] += 1
    return annual, valid_days


def _bilinear_values(
    grid: np.ndarray,
    transform: rasterio.Affine,
    x: np.ndarray,
    y: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Interpolate a raster grid at coordinates using valid neighboring cells."""
    inverse = ~transform
    corner_col, corner_row = inverse * (x, y)
    col = np.asarray(corner_col, dtype=np.float64) - 0.5
    row = np.asarray(corner_row, dtype=np.float64) - 0.5

    col0 = np.floor(col).astype(np.int64)
    row0 = np.floor(row).astype(np.int64)
    dc = col - col0
    dr = row - row0

    values = np.zeros(len(x), dtype=np.float64)
    weights = np.zeros(len(x), dtype=np.float64)
    inside_any = np.zeros(len(x), dtype=bool)
    for row_offset, col_offset, weight in (
        (0, 0, (1 - dr) * (1 - dc)),
        (0, 1, (1 - dr) * dc),
        (1, 0, dr * (1 - dc)),
        (1, 1, dr * dc),
    ):
        rr = row0 + row_offset
        cc = col0 + col_offset
        inside = (
            (rr >= 0)
            & (rr < grid.shape[0])
            & (cc >= 0)
            & (cc < grid.shape[1])
        )
        sampled = np.full(len(x), np.nan, dtype=np.float64)
        sampled[inside] = grid[rr[inside], cc[inside]]
        valid = inside & np.isfinite(sampled) & (weight > 0)
        values[valid] += sampled[valid] * weight[valid]
        weights[valid] += weight[valid]
        inside_any |= inside

    result = np.full(len(x), np.nan, dtype=np.float64)
    np.divide(values, weights, out=result, where=weights > 0)
    return result, inside_any, weights


def sample_annual_eto(
    hrus: gpd.GeoDataFrame,
    raster_path: Path,
    *,
    expected_days: int | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return annual ETo, valid days, and bilinear spatial support per HRU."""
    if not raster_path.exists():
        raise FileNotFoundError(f"Missing ETo raster: {raster_path}")
    if hrus.empty:
        raise ValueError("HRU layer is empty")
    if hrus.crs is None:
        raise ValueError("HRU layer must define a CRS")

    with rasterio.open(raster_path) as src:
        if src.crs is None:
            raise ValueError("ETo raster must define a CRS")
        if expected_days is not None and src.count != expected_days:
            raise ValueError(
                f"Expected {expected_days} daily ETo bands, found {src.count}"
            )

        projected = hrus.to_crs(src.crs)
        centroids = projected.geometry.centroid
        x = centroids.x.to_numpy(dtype=np.float64)
        y = centroids.y.to_numpy(dtype=np.float64)
        inverse = ~src.transform
        corner_cols, corner_rows = inverse * (x, y)
        base_cols = np.floor(np.asarray(corner_cols) - 0.5).astype(np.int64)
        base_rows = np.floor(np.asarray(corner_rows) - 0.5).astype(np.int64)
        col_start = max(0, int(base_cols.min()))
        row_start = max(0, int(base_rows.min()))
        col_stop = min(src.width, int(base_cols.max()) + 2)
        row_stop = min(src.height, int(base_rows.max()) + 2)
        if col_stop <= col_start or row_stop <= row_start:
            return (
                np.full(len(hrus), np.nan, dtype=np.float64),
                np.zeros(len(hrus), dtype=np.int16),
                np.zeros(len(hrus), dtype=np.float64),
            )
        window = Window(
            col_start,
            row_start,
            col_stop - col_start,
            row_stop - row_start,
        )
        window_transform = src.window_transform(window)
        annual_grid, valid_grid = _annual_eto_grid(src, window)
        annual_grid[valid_grid == 0] = np.nan
        annual, inside, spatial_support = _bilinear_values(
            annual_grid, window_transform, x, y
        )
        valid_day_grid = np.where(valid_grid > 0, valid_grid, np.nan)
        interpolated_days, _, _ = _bilinear_values(
            valid_day_grid.astype(np.float64),
            window_transform,
            x,
            y,
        )
        valid_days = np.rint(
            np.nan_to_num(interpolated_days, nan=0.0)
        ).astype(np.int16)
        annual[~inside] = np.nan
    return annual, valid_days, spatial_support


def calculate_crop_demand(
    crops: gpd.GeoDataFrame,
    raster_path: Path,
    *,
    eto_year: int,
    kc_by_code: dict[str, float | None],
    kc_basis: str,
) -> gpd.GeoDataFrame:
    """Calculate annual crop ET depth and full-HRU demand volume."""
    if "hru_id" not in crops.columns:
        raise ValueError("Crop HRU layer must contain hru_id")
    if crops["hru_id"].duplicated().any():
        raise ValueError("Crop HRU layer contains duplicate hru_id values")

    expected_days = 366 if eto_year % 4 == 0 and (
        eto_year % 100 != 0 or eto_year % 400 == 0
    ) else 365
    annual_eto, valid_days, spatial_support = sample_annual_eto(
        crops, raster_path, expected_days=expected_days
    )
    metric = crops.to_crs(CRS_ALBERS)
    area_m2 = metric.geometry.area.to_numpy(dtype=np.float64)
    codes = crops.apply(dwr_crop_code, axis=1)
    kc = pd.to_numeric(
        codes.map(kc_by_code),
        errors="coerce",
    ).to_numpy(copy=True)
    no_crop = codes.isna().to_numpy() | codes.eq("X").to_numpy()
    kc[no_crop] = 0.0

    etc_mm = annual_eto * kc
    demand_m3 = area_m2 * etc_mm / 1000.0
    status = np.full(len(crops), "calculated", dtype=object)
    status[no_crop] = "no crop; zero demand"
    status[(~no_crop) & np.isnan(kc)] = "missing Kc"
    status[np.isnan(annual_eto)] = "missing ETo"
    eto_status = np.full(len(crops), "full bilinear support", dtype=object)
    eto_status[(spatial_support > 0) & (spatial_support < 0.999999)] = (
        "partial bilinear support"
    )
    eto_status[spatial_support <= 0] = "missing ETo"

    keep = [
        c
        for c in (
            "hru_id",
            "centroid_x",
            "centroid_y",
            "centroid_lon",
            "centroid_lat",
            "cell_id",
            "row",
            "col",
            "cell_size_m",
            "crop_label",
            "crop_class1",
            "crop_subclass1",
            "crop_symb_class",
            "crop_water_year",
        )
        if c in crops.columns
    ] + ["geometry"]
    result = crops[keep].copy()
    result["dwr_crop_code"] = codes
    result["hru_area_m2"] = np.round(area_m2, 3)
    result["eto_year"] = eto_year
    result["eto_annual_mm"] = np.round(annual_eto, 3)
    result["eto_valid_days"] = valid_days
    result["eto_spatial_support"] = np.round(spatial_support, 4)
    result["eto_status"] = eto_status
    result["kc"] = np.round(kc, 4)
    result["kc_basis"] = kc_basis
    result["etc_annual_mm"] = np.round(etc_mm, 3)
    result["crop_demand_m3"] = np.round(demand_m3, 3)
    result["crop_demand_acre_ft"] = np.round(demand_m3 / M3_PER_ACRE_FOOT, 6)
    result["crop_demand_status"] = status
    return gpd.GeoDataFrame(result, geometry="geometry", crs=crops.crs)


def export_crop_demand(
    result: gpd.GeoDataFrame,
    out_path: Path,
    *,
    raster_path: Path,
    crop_path: Path,
    kc_by_code: dict[str, float | None],
    kc_basis: str,
) -> tuple[Path, Path, Path]:
    """Write GeoJSON, CSV, and provenance summary."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    csv_path = out_path.with_suffix(".csv")
    summary_path = out_path.with_suffix(".summary.json")
    export = result.to_crs(CRS_WGS84)
    export.to_file(out_path, driver="GeoJSON")
    export.drop(columns="geometry").to_csv(csv_path, index=False)

    calculated = export["crop_demand_status"].eq("calculated")
    eto_covered = export["eto_annual_mm"].notna()
    summary = {
        "source_crop_hrus": str(crop_path),
        "source_eto_raster": str(raster_path),
        "eto_sampling": "bilinear interpolation at HRU polygon centroid",
        "area_assumption": "100 percent of full HRU area uses assigned dominant crop",
        "kc_basis": kc_basis,
        "kc_by_dwr_crop_code": kc_by_code,
        "kc_references": [CIMIS_AGRONOMIC_URL, CIMIS_TREES_URL],
        "warning": (
            "Constant broad-class Kc values are a screening scenario. "
            "Use crop- and growth-stage-specific Kc curves for irrigation design."
        ),
        "hru_count": len(export),
        "hru_count_with_eto": int(eto_covered.sum()),
        "hru_count_with_numeric_demand": int(
            export["crop_demand_m3"].notna().sum()
        ),
        "eto_status_counts": {
            str(key): int(value)
            for key, value in export["eto_status"].value_counts().items()
        },
        "hru_count_with_calculated_demand": int(calculated.sum()),
        "status_counts": {
            str(key): int(value)
            for key, value in export["crop_demand_status"].value_counts().items()
        },
        "eto_annual_range_mm": (
            [
                float(export.loc[eto_covered, "eto_annual_mm"].min()),
                float(export.loc[eto_covered, "eto_annual_mm"].max()),
            ]
            if eto_covered.any()
            else None
        ),
        "total_crop_demand_m3": float(
            export.loc[calculated, "crop_demand_m3"].sum()
        ),
        "total_crop_demand_acre_ft": float(
            export.loc[calculated, "crop_demand_acre_ft"].sum()
        ),
        "fields": OUTPUT_FIELDS,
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
    parser.add_argument("--crop-year", type=int, default=DEFAULT_CROP_YEAR)
    parser.add_argument("--eto-year", type=int, default=DEFAULT_ETO_YEAR)
    parser.add_argument("--exports", type=Path, default=DEFAULT_EXPORTS)
    parser.add_argument("--raster", type=Path, default=DEFAULT_ETO_RASTER)
    parser.add_argument(
        "--kc-config",
        type=Path,
        help="JSON object mapping broad DWR crop codes to constant Kc values",
    )
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()

    crop_path = hru_crops_path(
        args.exports, args.layer, args.cell_size, args.crop_year
    )
    crops = load_hru_crops(
        args.exports, args.layer, args.cell_size, args.crop_year
    )
    kc_by_code, kc_basis = load_kc_config(args.kc_config)
    out_path = args.out or hru_crop_demand_path(
        args.exports, args.layer, args.cell_size, args.eto_year
    )

    print(f"Sampling {args.raster} for {len(crops):,} HRUs...")
    result = calculate_crop_demand(
        crops,
        args.raster,
        eto_year=args.eto_year,
        kc_by_code=kc_by_code,
        kc_basis=kc_basis,
    )
    outputs = export_crop_demand(
        result,
        out_path,
        raster_path=args.raster,
        crop_path=crop_path,
        kc_by_code=kc_by_code,
        kc_basis=kc_basis,
    )
    print(result["crop_demand_status"].value_counts().to_string())
    for output in outputs:
        print(f"Wrote {output}")


if __name__ == "__main__":
    main()
