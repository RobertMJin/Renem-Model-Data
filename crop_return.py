"""Estimate gross crop production value for each HRU from Monterey County data.

The 2024 Monterey County Crop & Livestock Report publishes countywide acreage
and gross production value, not profit. This layer converts those figures to a
representative gross value per acre and extrapolates it over 100 percent of each
classified HRU. Detailed DWR classes use the closest report crop grouping;
broad classes use transparent category proxies.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

from areas.common import (
    CRS_ALBERS,
    CRS_WGS84,
    hru_crop_return_path,
    hru_crops_path,
    load_hru_crops,
)
from areas.registry import list_layers

ROOT = Path(__file__).resolve().parent
DEFAULT_EXPORTS = ROOT / "georef" / "exports"
DEFAULT_LAYER = "dwr_gsa_pajaro"
DEFAULT_CELL_SIZE = 120
DEFAULT_CROP_YEAR = 2023
DEFAULT_REPORT_YEAR = 2024
M2_PER_ACRE = 4046.8564224
REPORT_URL = (
    "https://www.countyofmonterey.gov/home/"
    "showpublisheddocument/146824/639185832863130000"
)


def _rate(value_usd: float, acreage: float) -> float:
    return value_usd / acreage


# More-specific labels are checked before broad DWR classes.
# Figures are 2024 gross production value divided by reported planted/bearing
# acreage. T-4 combines broccoli, Brussels sprouts, cabbage, and cauliflower.
# T-30 combines lettuce and spinach because the remote-sensing legend groups
# lettuce/leafy greens. Broad-class proxies are clearly identified.
RETURN_MAPPINGS: dict[str, dict[str, object]] = {
    "NO_CROP": {
        "crop_proxy": "No crop classification",
        "usd_per_acre": 0.0,
        "basis": "unclassified HRU; zero crop value",
    },
    "X": {
        "crop_proxy": "Unclassified / no crop",
        "usd_per_acre": 0.0,
        "basis": "DWR unclassified class; zero crop value",
    },
    "T-4": {
        "crop_proxy": "Cole crops",
        "usd_per_acre": _rate(
            578_870_000 + 112_530_000 + 83_414_000 + 228_112_000,
            49_100 + 6_750 + 5_140 + 17_800,
        ),
        "basis": "weighted report crops",
    },
    "T-18": {
        "crop_proxy": "Miscellaneous vegetables",
        "usd_per_acre": _rate(88_206_000, 20_300),
        "basis": "report crop",
    },
    "T-19": {
        "crop_proxy": "Raspberry",
        "usd_per_acre": _rate(37_006_000, 475),
        "basis": "report proxy for bush berries",
    },
    "T-20": {
        "crop_proxy": "Strawberry",
        "usd_per_acre": _rate(1_039_220_000, 11_100),
        "basis": "report crop",
    },
    "T-30": {
        "crop_proxy": "Lettuce and spinach",
        "usd_per_acre": _rate(
            1_530_509_000 + 154_300_000,
            107_200 + 17_340,
        ),
        "basis": "weighted report crops",
    },
    "T": {
        "crop_proxy": "All vegetable crops",
        "usd_per_acre": _rate(3_454_347_000, 267_244),
        "basis": "report category proxy",
    },
    "V": {
        "crop_proxy": "Wine grapes",
        "usd_per_acre": _rate(152_251_000, 39_600),
        "basis": "report crop",
    },
    "G": {
        "crop_proxy": "Grain and hay crops",
        "usd_per_acre": _rate(
            541_000 + 954_000 + 839_000 + 129_000,
            2_790 + 1_400 + 3_310 + 630,
        ),
        "basis": "weighted report crops",
    },
    "F": {
        "crop_proxy": "Non-rangeland field crops",
        "usd_per_acre": _rate(
            34_645_000 - 28_041_000,
            1_447_330 - 1_438_000,
        ),
        "basis": "derived report category proxy",
    },
    "P": {
        "crop_proxy": "Alfalfa hay",
        "usd_per_acre": _rate(954_000, 1_400),
        "basis": "report proxy for pasture",
    },
    "C": {
        "crop_proxy": "Lemon",
        "usd_per_acre": _rate(29_261_000, 2_030),
        "basis": "report proxy for citrus and subtropical",
    },
    "D": {
        "crop_proxy": "Miscellaneous fruit and nuts",
        "usd_per_acre": _rate(2_164_000, 542),
        "basis": "report category proxy",
    },
    "YP": {
        "crop_proxy": "Young perennial",
        "usd_per_acre": _rate(2_164_000, 542) * 0.5,
        "basis": "50 percent of deciduous proxy; screening assumption",
    },
    "I": {
        "crop_proxy": "Idle land",
        "usd_per_acre": 0.0,
        "basis": "non-producing land assumption",
    },
    "U": {
        "crop_proxy": "Urban",
        "usd_per_acre": 0.0,
        "basis": "non-agricultural land assumption",
    },
    "UL": {
        "crop_proxy": "Urban landscape",
        "usd_per_acre": 0.0,
        "basis": "non-agricultural land assumption",
    },
}

OUTPUT_FIELDS = [
    "hru_area_acres",
    "crop_return_report_year",
    "crop_return_proxy",
    "gross_return_usd_per_acre",
    "gross_return_usd",
    "crop_return_basis",
    "crop_return_status",
]


def _clean(value: object) -> str | None:
    if value is None or pd.isna(value):
        return None
    text = str(value).strip().upper()
    if not text or text in {"NAN", "NONE", "**"}:
        return None
    return text


def mapping_key(row: pd.Series) -> str | None:
    """Resolve the most specific available DWR key in RETURN_MAPPINGS."""
    label = _clean(row.get("crop_label"))
    if label in RETURN_MAPPINGS:
        return label
    crop_class = _clean(row.get("crop_class1"))
    if crop_class in RETURN_MAPPINGS:
        return crop_class
    symbol = _clean(row.get("crop_symb_class"))
    if symbol in RETURN_MAPPINGS:
        return symbol
    if label:
        broad = label.split("-", 1)[0]
        if broad in RETURN_MAPPINGS:
            return broad
    return None


def calculate_crop_return(
    crops: gpd.GeoDataFrame,
    *,
    report_year: int = DEFAULT_REPORT_YEAR,
) -> gpd.GeoDataFrame:
    """Extrapolate representative county gross value over each full HRU."""
    if "hru_id" not in crops.columns:
        raise ValueError("Crop HRU layer must contain hru_id")
    if crops["hru_id"].duplicated().any():
        raise ValueError("Crop HRU layer contains duplicate hru_id values")

    metric = crops.to_crs(CRS_ALBERS)
    area_acres = metric.geometry.area.to_numpy(dtype=np.float64) / M2_PER_ACRE
    keys = crops.apply(mapping_key, axis=1)
    classified_series = crops.apply(
        lambda row: any(
            _clean(row.get(field))
            for field in ("crop_label", "crop_class1", "crop_symb_class")
        ),
        axis=1,
    )
    keys = keys.astype(object)
    keys.loc[~classified_series] = "NO_CROP"

    proxy = keys.map(
        lambda key: (
            RETURN_MAPPINGS[key]["crop_proxy"]
            if isinstance(key, str) and key in RETURN_MAPPINGS
            else None
        )
    )
    basis = keys.map(
        lambda key: (
            RETURN_MAPPINGS[key]["basis"]
            if isinstance(key, str) and key in RETURN_MAPPINGS
            else None
        )
    )
    rates = pd.to_numeric(
        keys.map(
            lambda key: (
                RETURN_MAPPINGS[key]["usd_per_acre"]
                if isinstance(key, str) and key in RETURN_MAPPINGS
                else np.nan
            )
        ),
        errors="coerce",
    ).to_numpy()
    gross = area_acres * rates

    no_crop = keys.isin({"NO_CROP", "X"}).to_numpy()
    status = np.full(len(crops), "calculated", dtype=object)
    status[no_crop] = "no crop; zero return"
    status[(~no_crop) & np.isnan(rates)] = "no report mapping"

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
    result["crop_return_mapping_key"] = keys
    result["hru_area_acres"] = np.round(area_acres, 6)
    result["crop_return_report_year"] = report_year
    result["crop_return_proxy"] = proxy
    result["gross_return_usd_per_acre"] = np.round(rates, 2)
    result["gross_return_usd"] = np.round(gross, 2)
    result["crop_return_basis"] = basis
    result["crop_return_status"] = status
    return gpd.GeoDataFrame(result, geometry="geometry", crs=crops.crs)


def export_crop_return(
    result: gpd.GeoDataFrame,
    out_path: Path,
    *,
    crop_path: Path,
) -> tuple[Path, Path, Path]:
    """Write GeoJSON, CSV, and source/assumption summary."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    csv_path = out_path.with_suffix(".csv")
    summary_path = out_path.with_suffix(".summary.json")
    export = result.to_crs(CRS_WGS84)
    export.to_file(out_path, driver="GeoJSON")
    export.drop(columns="geometry").to_csv(csv_path, index=False)

    calculated = export["crop_return_status"].eq("calculated")
    crop_type_summary = []
    for raw_key, group in export.groupby(
        "crop_return_mapping_key",
        dropna=False,
    ):
        crop_type_summary.append(
            {
                "crop_type": (
                    str(raw_key) if pd.notna(raw_key) else "unmapped"
                ),
                "crop_proxy": (
                    str(group["crop_return_proxy"].dropna().iloc[0])
                    if group["crop_return_proxy"].notna().any()
                    else None
                ),
                "hru_count": int(len(group)),
                "gross_return_usd_per_acre": (
                    float(group["gross_return_usd_per_acre"].dropna().iloc[0])
                    if group["gross_return_usd_per_acre"].notna().any()
                    else None
                ),
                "total_gross_return_usd": float(
                    group["gross_return_usd"].fillna(0).sum()
                ),
            }
        )
    crop_type_summary.sort(
        key=lambda item: item["total_gross_return_usd"],
        reverse=True,
    )
    summary = {
        "source_crop_hrus": str(crop_path),
        "source_crop_report": REPORT_URL,
        "report_year": int(export["crop_return_report_year"].iloc[0]),
        "metric": "gross production value; not revenue net of grower costs or profit",
        "area_assumption": "100 percent of full HRU area uses assigned dominant crop",
        "method": (
            "county gross value divided by reported acreage, then multiplied "
            "by full HRU acres"
        ),
        "mapping_definitions": RETURN_MAPPINGS,
        "hru_count": len(export),
        "hru_count_with_calculated_return": int(calculated.sum()),
        "hru_count_with_numeric_return": int(
            export["gross_return_usd"].notna().sum()
        ),
        "status_counts": {
            str(key): int(value)
            for key, value in export["crop_return_status"].value_counts().items()
        },
        "total_gross_return_usd": float(
            export["gross_return_usd"].sum()
        ),
        "crop_type_summary": crop_type_summary,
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
    parser.add_argument("--report-year", type=int, default=DEFAULT_REPORT_YEAR)
    parser.add_argument("--exports", type=Path, default=DEFAULT_EXPORTS)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()

    crop_path = hru_crops_path(
        args.exports, args.layer, args.cell_size, args.crop_year
    )
    crops = load_hru_crops(
        args.exports, args.layer, args.cell_size, args.crop_year
    )
    out_path = args.out or hru_crop_return_path(
        args.exports, args.layer, args.cell_size, args.report_year
    )
    result = calculate_crop_return(crops, report_year=args.report_year)
    outputs = export_crop_return(result, out_path, crop_path=crop_path)
    print(result["crop_return_status"].value_counts().to_string())
    for output in outputs:
        print(f"Wrote {output}")


if __name__ == "__main__":
    main()
