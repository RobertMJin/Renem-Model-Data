"""Build stratified k-medoid rainfall patterns from PRISM event vectors.

Events are split by total volume into common / heavy / extreme strata, then
custom-distance k-medoids selects real historical storms as patterns within
each stratum. See ``rainfall-pattern.md`` for the scenario-reduction rationale.
"""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from rainfall_scenarios import (
    DEFAULT_COMMON_CLUSTERS,
    DEFAULT_COMMON_PCT,
    DEFAULT_EXTREME_CLUSTERS,
    DEFAULT_EXTREME_PCT,
    DEFAULT_HEAVY_CLUSTERS,
    DEFAULT_LOCALIZED_MIN_HRUS,
    DEFAULT_LOCALIZED_THRESHOLD_MM,
    DEFAULT_WEIGHT_COVERAGE,
    DEFAULT_WEIGHT_DURATION,
    DEFAULT_WEIGHT_SHAPE,
    DEFAULT_WEIGHT_VOLUME,
    DistanceWeights,
    build_stratified_medoid_tables,
    concat_feature_tables,
    extract_localized_events,
    load_basin_event_features,
    occupied_dates_from_events,
    period_years as scenario_period_years,
    validation_snapshot,
    write_medoid_summary,
)

# Choropleth layers for every profile can overwhelm Folium when there are many.
MAX_PATTERN_CHOROPLETHS = 20
EXPECTED_RAIN_FIELD = "rain_expected_mm_yr"


def period_years(start: date, end: date) -> float:
    """Inclusive calendar span in years for frequency normalization."""
    return scenario_period_years(start, end)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--rainfall-dir",
        type=Path,
        required=True,
        help="directory containing rainfall_events.csv and rainfall_event_vectors.csv",
    )
    parser.add_argument(
        "--common-clusters",
        type=int,
        default=DEFAULT_COMMON_CLUSTERS,
        help=(
            "k-medoids clusters in the common stratum "
            f"(default: {DEFAULT_COMMON_CLUSTERS})"
        ),
    )
    parser.add_argument(
        "--heavy-clusters",
        type=int,
        default=DEFAULT_HEAVY_CLUSTERS,
        help=(
            "k-medoids clusters in the heavy stratum "
            f"(default: {DEFAULT_HEAVY_CLUSTERS})"
        ),
    )
    parser.add_argument(
        "--extreme-clusters",
        type=int,
        default=DEFAULT_EXTREME_CLUSTERS,
        help=(
            "k-medoids clusters in the extreme stratum; 0 keeps every extreme "
            f"event (default: {DEFAULT_EXTREME_CLUSTERS})"
        ),
    )
    parser.add_argument(
        "--common-percentile",
        type=float,
        default=DEFAULT_COMMON_PCT,
        help=(
            "volume percentile below which events are common "
            f"(default: {DEFAULT_COMMON_PCT:g})"
        ),
    )
    parser.add_argument(
        "--extreme-percentile",
        type=float,
        default=DEFAULT_EXTREME_PCT,
        help=(
            "volume percentile at/above which events are extreme "
            f"(default: {DEFAULT_EXTREME_PCT:g})"
        ),
    )
    parser.add_argument(
        "--weight-shape",
        type=float,
        default=DEFAULT_WEIGHT_SHAPE,
        help=f"shape distance weight (default: {DEFAULT_WEIGHT_SHAPE:g})",
    )
    parser.add_argument(
        "--weight-volume",
        type=float,
        default=DEFAULT_WEIGHT_VOLUME,
        help=f"volume distance weight (default: {DEFAULT_WEIGHT_VOLUME:g})",
    )
    parser.add_argument(
        "--weight-duration",
        type=float,
        default=DEFAULT_WEIGHT_DURATION,
        help=f"duration distance weight (default: {DEFAULT_WEIGHT_DURATION:g})",
    )
    parser.add_argument(
        "--weight-coverage",
        type=float,
        default=DEFAULT_WEIGHT_COVERAGE,
        help=f"coverage distance weight (default: {DEFAULT_WEIGHT_COVERAGE:g})",
    )
    parser.add_argument(
        "--include-localized",
        action="store_true",
        help=(
            "also extract intense low-coverage storms from daily_precipitation.csv "
            "that are not already in basin-wide events"
        ),
    )
    parser.add_argument(
        "--localized-threshold-mm",
        type=float,
        default=DEFAULT_LOCALIZED_THRESHOLD_MM,
        help=(
            "per-HRU daily threshold for localized events "
            f"(default: {DEFAULT_LOCALIZED_THRESHOLD_MM:g})"
        ),
    )
    parser.add_argument(
        "--localized-min-hrus",
        type=int,
        default=DEFAULT_LOCALIZED_MIN_HRUS,
        help=(
            "minimum HRUs above the localized threshold "
            f"(default: {DEFAULT_LOCALIZED_MIN_HRUS})"
        ),
    )
    parser.add_argument(
        "--random-state",
        type=int,
        default=0,
        help="RNG seed for k-medoids (default: 0)",
    )
    parser.add_argument(
        "--start-date",
        type=date.fromisoformat,
        help="analysis start date for frequency (default: earliest event start)",
    )
    parser.add_argument(
        "--end-date",
        type=date.fromisoformat,
        help="analysis end date for frequency (default: latest event end)",
    )
    parser.add_argument(
        "--out",
        type=Path,
        help="output directory (default: <rainfall-dir>)",
    )
    return parser


def run(args: argparse.Namespace) -> None:
    rainfall_dir = args.rainfall_dir
    out_dir = args.out or rainfall_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    events_path = rainfall_dir / "rainfall_events.csv"
    vectors_path = rainfall_dir / "rainfall_event_vectors.csv"
    daily_path = rainfall_dir / "daily_precipitation.csv"
    if not events_path.exists():
        raise FileNotFoundError(f"Missing {events_path}")
    if not vectors_path.exists():
        raise FileNotFoundError(f"Missing {vectors_path}")

    events = pd.read_csv(events_path)
    event_vectors = pd.read_csv(vectors_path)
    if events.empty:
        raise ValueError("rainfall_events.csv contains no events")

    daily: pd.DataFrame | None = None
    if daily_path.exists():
        daily = pd.read_csv(daily_path)
    elif args.include_localized:
        raise FileNotFoundError(f"--include-localized requires {daily_path}")

    features = load_basin_event_features(events, event_vectors, daily=daily)
    localized_count = 0
    if args.include_localized:
        assert daily is not None
        localized = extract_localized_events(
            daily,
            basin_occupied_dates=occupied_dates_from_events(events),
            threshold_mm=args.localized_threshold_mm,
            min_hrus=args.localized_min_hrus,
            next_event_id=int(features.event_ids.max()) + 1,
        )
        if localized is not None and len(localized):
            localized_count = len(localized)
            features = concat_feature_tables([features, localized])

    start = args.start_date or date.fromisoformat(str(features.start_dates.min()))
    end = args.end_date or date.fromisoformat(str(features.end_dates.max()))
    years = period_years(start, end)
    weights = DistanceWeights(
        shape=args.weight_shape,
        volume=args.weight_volume,
        duration=args.weight_duration,
        coverage=args.weight_coverage,
    )
    assignments, catalog, centroids, scenario_meta = build_stratified_medoid_tables(
        features,
        years=years,
        common_percentile=args.common_percentile,
        extreme_percentile=args.extreme_percentile,
        common_clusters=args.common_clusters,
        heavy_clusters=args.heavy_clusters,
        extreme_clusters=args.extreme_clusters,
        weights=weights,
        random_state=args.random_state,
    )
    validation = validation_snapshot(features, catalog, centroids)

    assignments_path = out_dir / "rainfall_pattern_assignment.csv"
    catalog_path = out_dir / "rainfall_patterns.csv"
    vectors_out = out_dir / "rainfall_pattern_vectors.csv"
    summary_path = out_dir / "rainfall_pattern_summary.txt"
    meta_path = out_dir / "rainfall_patterns.summary.json"

    assignments.to_csv(assignments_path, index=False)
    catalog.to_csv(catalog_path, index=False)
    centroids.to_csv(vectors_out, index=False)
    write_medoid_summary(
        catalog,
        summary_path,
        start_date=start,
        end_date=end,
        years=years,
        event_count=len(features),
    )
    meta_path.write_text(
        json.dumps(
            {
                "source_events": str(events_path),
                "source_event_vectors": str(vectors_path),
                "source_daily": str(daily_path) if daily is not None else None,
                "start_date": start.isoformat(),
                "end_date": end.isoformat(),
                "years": years,
                "event_count": len(features),
                "basin_event_count": len(events),
                "localized_event_count": localized_count,
                "include_localized": bool(args.include_localized),
                "localized_threshold_mm": args.localized_threshold_mm,
                "localized_min_hrus": args.localized_min_hrus,
                "profile_count": len(catalog),
                "validation": validation,
                "outputs": {
                    "assignment": assignments_path.name,
                    "catalog": catalog_path.name,
                    "centroid_vectors": vectors_out.name,
                    "summary": summary_path.name,
                },
                **scenario_meta,
            },
            indent=2,
        )
        + "\n"
    )

    print(f"Events: {len(features):,} (basin={len(events):,}, localized={localized_count:,})")
    print(f"Profiles: {len(catalog):,} (stratified k-medoids)")
    print(f"Period years: {years:.4f}")
    for stratum, count in scenario_meta["stratum_counts"].items():
        print(f"  stratum {stratum}: {count} events")
    for row in catalog.itertuples():
        print(
            f"  profile {int(row.profile_id)} {row.label}: "
            f"{int(row.event_count)} events "
            f"(p={row.probability:.4f}, {row.frequency_per_year:.3f}/year)"
        )
    print(
        "Validation: HRU mean abs error "
        f"{validation['hru_mean_abs_error_mm']:.3f} mm, "
        f"prob sum={validation['probability_sum']:.6f}"
    )
    print(f"Wrote {assignments_path}")
    print(f"Wrote {catalog_path}")
    print(f"Wrote {vectors_out}")
    print(f"Wrote {summary_path}")


def pattern_field_name(profile_id: int) -> str:
    return f"rain_p{int(profile_id)}_mm"


def load_rainfall_pattern_hru_table(
    rainfall_dir: Path,
    *,
    max_choropleths: int = MAX_PATTERN_CHOROPLETHS,
) -> tuple[pd.DataFrame, list[tuple[str, str]], list[str]]:
    """Load pattern centroid vectors as one row per HRU.

    Returns
    -------
    attrs
        DataFrame with ``hru_id``, per-profile ``rain_p{{id}}_mm`` columns,
        and ``rain_expected_mm_yr`` (frequency-weighted annual depth).
    visual_layers
        ``(display_name, field)`` choropleth specs. Always includes expected
        annual rainfall; includes individual profiles when count is within
        ``max_choropleths``.
    tooltip_fields
        All rainfall attribute columns suitable for map tooltips.
    """
    rainfall_dir = Path(rainfall_dir)
    vectors_path = rainfall_dir / "rainfall_pattern_vectors.csv"
    patterns_path = rainfall_dir / "rainfall_patterns.csv"
    if not vectors_path.exists():
        raise FileNotFoundError(f"Missing {vectors_path}")
    if not patterns_path.exists():
        raise FileNotFoundError(f"Missing {patterns_path}")

    vectors = pd.read_csv(vectors_path)
    patterns = pd.read_csv(patterns_path)
    hru_cols = [column for column in vectors.columns if column.startswith("hru_")]
    if not hru_cols:
        raise ValueError(f"{vectors_path} has no hru_* columns")
    hru_ids = [int(column.split("_", 1)[1]) for column in hru_cols]

    freq_by_id = {
        int(row.profile_id): float(row.frequency_per_year)
        for row in patterns.itertuples(index=False)
    }
    label_by_id = {
        int(row.profile_id): str(row.label) for row in patterns.itertuples(index=False)
    }

    data: dict[str, object] = {"hru_id": hru_ids}
    expected = np.zeros(len(hru_ids), dtype=np.float64)
    profile_layers: list[tuple[str, str]] = []

    for row in vectors.itertuples(index=False):
        profile_id = int(row.profile_id)
        field = pattern_field_name(profile_id)
        values = np.asarray(
            [getattr(row, column) for column in hru_cols],
            dtype=np.float64,
        )
        data[field] = values
        label = label_by_id.get(profile_id, getattr(row, "label", f"profile {profile_id}"))
        profile_layers.append((f"Rainfall {label}", field))
        expected += freq_by_id.get(profile_id, 0.0) * values

    data[EXPECTED_RAIN_FIELD] = expected
    attrs = pd.DataFrame(data)
    tooltip_fields = [
        column for column in attrs.columns if column != "hru_id"
    ]
    visual_layers: list[tuple[str, str]] = [
        ("Expected annual rainfall (mm/yr)", EXPECTED_RAIN_FIELD),
    ]
    if len(profile_layers) <= max_choropleths:
        visual_layers.extend(profile_layers)
    return attrs, visual_layers, tooltip_fields


def main() -> None:
    run(build_parser().parse_args())


if __name__ == "__main__":
    main()
