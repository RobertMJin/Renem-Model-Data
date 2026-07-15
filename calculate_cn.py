"""Calculate TR-55 curve numbers from DWR crop codes and SSURGO soil groups."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import geopandas as gpd
import pandas as pd

from areas.common import hru_crops_path, hru_dir, hru_soils_path
from areas.registry import list_layers

ROOT = Path(__file__).resolve().parent
DEFAULT_EXPORTS = ROOT / "georef" / "exports"
DEFAULT_LAYER = "dwr_gsa_pajaro"
DEFAULT_CELL_SIZE = 120
DEFAULT_CROP_YEAR = 2023

# TR-55 average antecedent runoff condition (ARC II), Ia = 0.2S.
# Keys are local identifiers; descriptions retain the exact cover assumptions.
TR55_COVERS: dict[str, dict] = {
    "fallow_cr_good": {
        "table": "2-2b",
        "cover": "Fallow; crop residue cover; good condition",
        "cn": {"A": 74, "B": 83, "C": 88, "D": 90},
    },
    "row_crops_sr_good": {
        "table": "2-2b",
        "cover": "Row crops; straight row; good condition",
        "cn": {"A": 67, "B": 78, "C": 85, "D": 89},
    },
    "small_grain_sr_good": {
        "table": "2-2b",
        "cover": "Small grain; straight row; good condition",
        "cn": {"A": 63, "B": 75, "C": 83, "D": 87},
    },
    "pasture_fair": {
        "table": "2-2c",
        "cover": "Pasture, grassland, or range; fair condition",
        "cn": {"A": 49, "B": 69, "C": 79, "D": 84},
    },
    "woods_grass_good": {
        "table": "2-2c",
        "cover": "Woods-grass combination (orchard or tree farm); good condition",
        "cn": {"A": 32, "B": 58, "C": 72, "D": 79},
    },
    "open_space_good": {
        "table": "2-2a",
        "cover": "Open space; grass cover >75%; good condition",
        "cn": {"A": 39, "B": 61, "C": 74, "D": 80},
    },
    "residential_quarter_acre": {
        "table": "2-2a",
        "cover": "Residential district; 1/4-acre lots; 38% impervious",
        "cn": {"A": 61, "B": 75, "C": 83, "D": 87},
    },
}

# DWR Statewide Crop Mapping CLASS1/SYMB_CLASS to a representative TR-55 row.
# TR-55 has no official DWR crosswalk; these are documented cover assumptions.
DWR_CROP_TO_TR55: dict[str, str | None] = {
    "R": "row_crops_sr_good",       # Rice: agricultural row-crop proxy
    "P": "pasture_fair",            # Pasture
    "G": "small_grain_sr_good",     # Grain and hay crops
    "T": "row_crops_sr_good",       # Truck, nursery, and berry crops
    "F": "row_crops_sr_good",       # Field crops
    "C": "woods_grass_good",        # Citrus and subtropical
    "D": "woods_grass_good",        # Deciduous fruits and nuts
    "V": "woods_grass_good",        # Vineyard
    "YP": "woods_grass_good",       # Young perennial
    "I": "fallow_cr_good",          # Idle
    "U": "residential_quarter_acre",  # Urban unspecified: explicit default proxy
    "UL": "open_space_good",        # Urban landscape
    "X": None,                      # Unclassified: insufficient cover information
}

MISSING_VALUES = {"", "*", "**", "NAN", "NONE", "<NA>"}


def _clean_code(value: object) -> str | None:
    code = str(value).strip().upper()
    return None if code in MISSING_VALUES else code


def dwr_crop_code(row: pd.Series) -> str | None:
    """Resolve a DWR class from normalized or source crop fields."""
    for field in ("crop_class1", "crop_symb_class"):
        code = _clean_code(row.get(field))
        if code:
            return code
    label = _clean_code(row.get("crop_label"))
    return label.split("-", 1)[0] if label else None


def resolve_hsg(value: object, dual_hsg: str = "undrained") -> str | None:
    """Resolve A-D, using the first/second component of dual drained groups."""
    text = _clean_code(value)
    if not text:
        return None
    groups = [part.strip() for part in text.split("/")]
    if any(group not in {"A", "B", "C", "D"} for group in groups):
        return None
    if dual_hsg == "drained":
        return groups[0]
    if dual_hsg == "undrained":
        return groups[-1]
    raise ValueError("dual_hsg must be 'drained' or 'undrained'")


def calculate_curve_numbers(
    crops: gpd.GeoDataFrame,
    soils: gpd.GeoDataFrame,
    *,
    cn_l_reduction: int = 5,
    dual_hsg: str = "undrained",
    strict: bool = False,
) -> gpd.GeoDataFrame:
    """Join crop and soil HRUs and calculate CN and maximum retention."""
    if cn_l_reduction not in {2, 5, 10}:
        raise ValueError("cn_l_reduction must be 2, 5, or 10")
    for name, frame in (("crop", crops), ("soil", soils)):
        if "hru_id" not in frame.columns:
            raise ValueError(f"{name} layer must contain hru_id")
        if frame["hru_id"].duplicated().any():
            raise ValueError(f"{name} layer contains duplicate hru_id values")
    if "hydgrp" not in soils.columns:
        raise ValueError("soil layer must contain hydgrp")

    soil_groups = soils[["hru_id", "hydgrp"]]
    result = crops.merge(
        soil_groups,
        on="hru_id",
        how="left",
        validate="one_to_one",
        suffixes=("", "_soil"),
    )
    result = gpd.GeoDataFrame(result, geometry=crops.geometry.name, crs=crops.crs)

    result["dwr_crop_code"] = result.apply(dwr_crop_code, axis=1)
    result["cn_cover_id"] = result["dwr_crop_code"].map(DWR_CROP_TO_TR55)
    result["cn_hsg"] = result["hydgrp"].map(
        lambda value: resolve_hsg(value, dual_hsg)
    )
    result["cn_source_table"] = result["cn_cover_id"].map(
        lambda key: TR55_COVERS[key]["table"] if pd.notna(key) else None
    )
    result["cn_cover"] = result["cn_cover_id"].map(
        lambda key: TR55_COVERS[key]["cover"] if pd.notna(key) else None
    )

    def lookup_cn(row: pd.Series) -> float:
        cover_id = row["cn_cover_id"]
        hsg = row["cn_hsg"]
        if pd.isna(cover_id) or pd.isna(hsg):
            return float("nan")
        return float(TR55_COVERS[cover_id]["cn"][hsg])

    result["CN_s"] = result.apply(lookup_cn, axis=1)
    result["S_s_inch"] = (1000.0 / result["CN_s"] - 10.0).round(4)
    result["CN_l"] = (result["CN_s"] - cn_l_reduction).where(result["CN_s"].notna())
    result["S_l_inch"] = (1000.0 / result["CN_l"] - 10.0).round(4)

    result["cn_status"] = "calculated"
    result.loc[result["dwr_crop_code"].isna(), "cn_status"] = "missing crop"
    result.loc[
        result["dwr_crop_code"].notna() & result["cn_cover_id"].isna(),
        "cn_status",
    ] = "unmapped crop"
    result.loc[
        result["cn_cover_id"].notna() & result["cn_hsg"].isna(),
        "cn_status",
    ] = "missing or unrated soil"

    invalid_retention = (
        result["S_l_inch"].notna()
        & result["S_s_inch"].notna()
        & (result["S_l_inch"] <= result["S_s_inch"])
    )
    if invalid_retention.any():
        raise AssertionError("Expected S_l_inch > S_s_inch for every calculated HRU")

    if strict and result["CN_s"].isna().any():
        counts = result.loc[result["CN_s"].isna(), "cn_status"].value_counts()
        raise ValueError(f"Cannot calculate all HRUs:\n{counts.to_string()}")
    return result


def mapping_summary() -> dict:
    return {
        code: (
            None
            if cover_id is None
            else {
                "cover_id": cover_id,
                **TR55_COVERS[cover_id],
            }
        )
        for code, cover_id in DWR_CROP_TO_TR55.items()
    }


def export_cn(
    result: gpd.GeoDataFrame,
    out_path: Path,
    *,
    crop_path: Path,
    soil_path: Path,
    cn_l_reduction: int,
    dual_hsg: str,
) -> tuple[Path, Path, Path]:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    csv_path = out_path.with_suffix(".csv")
    summary_path = out_path.with_suffix(".summary.json")

    result.to_file(out_path, driver="GeoJSON")
    result.drop(columns="geometry").to_csv(csv_path, index=False)
    status_counts = {
        str(key): int(value)
        for key, value in result["cn_status"].value_counts(dropna=False).items()
    }
    summary = {
        "source_crops": str(crop_path),
        "source_soils": str(soil_path),
        "hru_count": len(result),
        "hru_count_calculated": int(result["CN_s"].notna().sum()),
        "cn_l_reduction": cn_l_reduction,
        "dual_hsg_policy": dual_hsg,
        "status": status_counts,
        "dwr_to_tr55_mapping": mapping_summary(),
        "formulae": {
            "S_s_inch": "1000 / CN_s - 10",
            "CN_l": f"CN_s - {cn_l_reduction}",
            "S_l_inch": "1000 / CN_l - 10",
        },
    }
    summary_path.write_text(json.dumps(summary, indent=2) + "\n")
    return out_path, csv_path, summary_path


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog=f"Cached layer ids: {', '.join(list_layers())}",
    )
    parser.add_argument("--layer", default=DEFAULT_LAYER)
    parser.add_argument("--cell-size", type=int, default=DEFAULT_CELL_SIZE)
    parser.add_argument("--year", type=int, default=DEFAULT_CROP_YEAR)
    parser.add_argument("--exports", type=Path, default=DEFAULT_EXPORTS)
    parser.add_argument("--crops", type=Path, help="HRU crop GeoJSON")
    parser.add_argument("--soils", type=Path, help="HRU soil GeoJSON")
    parser.add_argument("--out", type=Path, help="output CN GeoJSON")
    parser.add_argument(
        "--cn-l-reduction",
        type=int,
        choices=(2, 5, 10),
        default=5,
        help="subtract from CN_s for infiltration-pool CN_l (default: 5)",
    )
    parser.add_argument(
        "--dual-hsg",
        choices=("undrained", "drained"),
        default="undrained",
        help="component to use for dual groups such as C/D (default: undrained)",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="fail if any HRU lacks a mapped crop or rated soil",
    )
    args = parser.parse_args()

    crop_path = args.crops or hru_crops_path(
        args.exports, args.layer, args.cell_size, args.year
    )
    soil_path = args.soils or hru_soils_path(
        args.exports, args.layer, args.cell_size
    )
    out_path = args.out or (
        hru_dir(args.exports, args.layer, args.cell_size)
        / f"hru_{args.cell_size}m_with_cn.geojson"
    )

    crops = gpd.read_file(crop_path)
    soils = gpd.read_file(soil_path)
    result = calculate_curve_numbers(
        crops,
        soils,
        cn_l_reduction=args.cn_l_reduction,
        dual_hsg=args.dual_hsg,
        strict=args.strict,
    )
    geojson_path, csv_path, summary_path = export_cn(
        result,
        out_path,
        crop_path=crop_path,
        soil_path=soil_path,
        cn_l_reduction=args.cn_l_reduction,
        dual_hsg=args.dual_hsg,
    )

    print(f"HRUs with CN: {result['CN_s'].notna().sum():,}/{len(result):,}")
    print(result["cn_status"].value_counts(dropna=False).to_string())
    print(f"Wrote {geojson_path}")
    print(f"Wrote {csv_path}")
    print(f"Wrote {summary_path}")


if __name__ == "__main__":
    main()
