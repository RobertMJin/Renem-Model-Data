"""Stratified custom-distance k-medoids rainfall scenario reduction.

Implements the pipeline in ``rainfall-pattern.md``:

  event features → severity stratification → composite distance →
  k-medoids per stratum → empirical probabilities → medoid HRU vectors

Each retained pattern is a real historical event (medoid), not an artificial
average. Extreme strata can keep every event so rare storms remain explicit.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

STRATUM_COMMON = "common"
STRATUM_HEAVY = "heavy"
STRATUM_EXTREME = "extreme"
STRATUM_ORDER = (STRATUM_COMMON, STRATUM_HEAVY, STRATUM_EXTREME)

DEFAULT_COMMON_PCT = 80.0
DEFAULT_EXTREME_PCT = 95.0
DEFAULT_COMMON_CLUSTERS = 4
DEFAULT_HEAVY_CLUSTERS = 2
DEFAULT_EXTREME_CLUSTERS = 0  # 0 = keep every extreme event
DEFAULT_COVERAGE_THRESHOLD_MM = 2.0
DEFAULT_WEIGHT_SHAPE = 1.0
DEFAULT_WEIGHT_VOLUME = 1.0
DEFAULT_WEIGHT_DURATION = 0.5
DEFAULT_WEIGHT_COVERAGE = 0.5
DEFAULT_LOCALIZED_THRESHOLD_MM = 25.0
DEFAULT_LOCALIZED_MIN_HRUS = 1

MEDOID_CATALOG_FIELDS = [
    "profile_id",
    "label",
    "stratum",
    "medoid_event_id",
    "event_type",
    "lower_bound_mm",
    "upper_bound_mm",
    "event_count",
    "probability",
    "frequency_per_year",
    "mean_event_mm",
    "median_event_mm",
    "min_event_mm",
    "max_event_mm",
    "mean_qualifying_days",
    "medoid_mean_mm",
    "medoid_volume_mm",
    "medoid_duration_days",
    "medoid_coverage",
    "medoid_peak_daily_mm",
]


@dataclass(frozen=True)
class DistanceWeights:
    shape: float = DEFAULT_WEIGHT_SHAPE
    volume: float = DEFAULT_WEIGHT_VOLUME
    duration: float = DEFAULT_WEIGHT_DURATION
    coverage: float = DEFAULT_WEIGHT_COVERAGE


@dataclass
class EventFeatureTable:
    """Feature matrix for one set of rainfall events."""

    event_ids: np.ndarray
    start_dates: np.ndarray
    end_dates: np.ndarray
    durations: np.ndarray
    amounts: np.ndarray  # mean HRU accumulation (mm)
    volumes: np.ndarray  # sum across HRUs (mm)
    footprints: np.ndarray  # (n_events, n_hru), rows sum to 1
    vectors: np.ndarray  # (n_events, n_hru) accumulated rainfall
    coverage: np.ndarray
    max_hru: np.ndarray
    peak_daily: np.ndarray
    event_types: np.ndarray
    hru_columns: list[str]

    def __len__(self) -> int:
        return int(self.event_ids.shape[0])


def period_years(start: date, end: date) -> float:
    days = (end - start).days + 1
    if days <= 0:
        raise ValueError("analysis period must contain at least one day")
    return days / 365.25


def _hru_columns(frame: pd.DataFrame) -> list[str]:
    columns = [column for column in frame.columns if column.startswith("hru_")]
    if not columns:
        raise ValueError("no hru_* columns found")
    return columns


def load_basin_event_features(
    events: pd.DataFrame,
    event_vectors: pd.DataFrame,
    *,
    daily: pd.DataFrame | None = None,
    coverage_threshold_mm: float = DEFAULT_COVERAGE_THRESHOLD_MM,
) -> EventFeatureTable:
    """Build features for basin-wide events already extracted by prism_rainfall."""
    required = {
        "event_id",
        "start_date",
        "end_date",
        "qualifying_days",
        "mean_hru_precipitation_mm",
        "sum_hru_precipitation_mm",
        "max_hru_precipitation_mm",
    }
    missing = required - set(events.columns)
    if missing:
        raise ValueError(f"rainfall_events.csv missing columns: {sorted(missing)}")
    if "event_id" not in event_vectors.columns:
        raise ValueError("rainfall_event_vectors.csv must contain event_id")

    hru_columns = _hru_columns(event_vectors)
    merged = events.merge(
        event_vectors[["event_id", *hru_columns]],
        on="event_id",
        how="inner",
        validate="one_to_one",
    )
    if len(merged) != len(events):
        raise ValueError("event statistics and event vectors do not align on event_id")
    merged = merged.sort_values("event_id").reset_index(drop=True)

    vectors = merged[hru_columns].to_numpy(dtype=np.float64)
    volumes = vectors.sum(axis=1)
    if (volumes <= 0).any():
        raise ValueError("found events with non-positive total rainfall volume")
    footprints = vectors / volumes[:, None]
    coverage = (vectors > coverage_threshold_mm).mean(axis=1)
    peak_daily = _peak_daily_for_events(
        merged["start_date"].astype(str).to_numpy(),
        merged["end_date"].astype(str).to_numpy(),
        hru_columns,
        daily,
        fallback_max=merged["max_hru_precipitation_mm"].to_numpy(dtype=np.float64),
    )
    return EventFeatureTable(
        event_ids=merged["event_id"].to_numpy(dtype=int),
        start_dates=merged["start_date"].astype(str).to_numpy(),
        end_dates=merged["end_date"].astype(str).to_numpy(),
        durations=merged["qualifying_days"].to_numpy(dtype=np.float64),
        amounts=merged["mean_hru_precipitation_mm"].to_numpy(dtype=np.float64),
        volumes=volumes,
        footprints=footprints,
        vectors=vectors,
        coverage=coverage,
        max_hru=vectors.max(axis=1),
        peak_daily=peak_daily,
        event_types=np.full(len(merged), "basin", dtype=object),
        hru_columns=hru_columns,
    )


def _peak_daily_for_events(
    starts: np.ndarray,
    ends: np.ndarray,
    hru_columns: list[str],
    daily: pd.DataFrame | None,
    *,
    fallback_max: np.ndarray,
) -> np.ndarray:
    """Max daily rainfall across HRUs and days in each event window."""
    if daily is None or daily.empty:
        return np.asarray(fallback_max, dtype=np.float64)

    value_columns = _hru_columns(daily)
    if value_columns != hru_columns:
        raise ValueError(
            "daily_precipitation.csv HRU columns do not match event vectors"
        )
    by_date = {
        str(row.date): np.asarray(
            [getattr(row, column) for column in hru_columns],
            dtype=np.float64,
        )
        for row in daily.itertuples(index=False)
    }
    peaks = np.empty(len(starts), dtype=np.float64)
    for index, (start, end) in enumerate(zip(starts, ends)):
        days = pd.date_range(start, end, freq="D")
        day_peaks: list[float] = []
        for day in days:
            key = day.strftime("%Y-%m-%d")
            if key in by_date:
                day_peaks.append(float(by_date[key].max()))
        peaks[index] = max(day_peaks) if day_peaks else float(fallback_max[index])
    return peaks


def extract_localized_events(
    daily: pd.DataFrame,
    *,
    basin_occupied_dates: set[str],
    threshold_mm: float = DEFAULT_LOCALIZED_THRESHOLD_MM,
    min_hrus: int = DEFAULT_LOCALIZED_MIN_HRUS,
    coverage_threshold_mm: float = DEFAULT_COVERAGE_THRESHOLD_MM,
    next_event_id: int = 1,
) -> EventFeatureTable | None:
    """Group consecutive intense low-coverage days not already in basin events.

    A day qualifies when at least ``min_hrus`` HRUs exceed ``threshold_mm`` and
    the date is not part of a basin-wide qualifying event.
    """
    if daily.empty:
        return None
    hru_columns = _hru_columns(daily)
    values = daily[hru_columns].to_numpy(dtype=np.float64)
    dates = pd.to_datetime(daily["date"]).dt.strftime("%Y-%m-%d").to_numpy()
    intense = (values >= threshold_mm).sum(axis=1) >= min_hrus
    free = np.asarray([day not in basin_occupied_dates for day in dates])
    qualifying = intense & free
    if not qualifying.any():
        return None

    event_rows: list[dict[str, object]] = []
    vectors: list[np.ndarray] = []
    peaks: list[float] = []
    current: list[int] = []

    def finish() -> None:
        if not current:
            return
        vector = values[current].sum(axis=0)
        peak = float(values[current].max())
        event_id = next_event_id + len(vectors)
        vectors.append(vector)
        peaks.append(peak)
        event_rows.append(
            {
                "event_id": event_id,
                "start_date": dates[current[0]],
                "end_date": dates[current[-1]],
                "qualifying_days": len(current),
                "mean_hru_precipitation_mm": float(vector.mean()),
                "sum_hru_precipitation_mm": float(vector.sum()),
                "max_hru_precipitation_mm": float(vector.max()),
            }
        )
        current.clear()

    previous: int | None = None
    for index in np.flatnonzero(qualifying):
        if previous is not None and index != previous + 1:
            finish()
        current.append(int(index))
        previous = int(index)
    finish()

    if not vectors:
        return None

    matrix = np.vstack(vectors)
    volumes = matrix.sum(axis=1)
    footprints = matrix / volumes[:, None]
    coverage = (matrix > coverage_threshold_mm).mean(axis=1)
    frame = pd.DataFrame(event_rows)
    return EventFeatureTable(
        event_ids=frame["event_id"].to_numpy(dtype=int),
        start_dates=frame["start_date"].astype(str).to_numpy(),
        end_dates=frame["end_date"].astype(str).to_numpy(),
        durations=frame["qualifying_days"].to_numpy(dtype=np.float64),
        amounts=frame["mean_hru_precipitation_mm"].to_numpy(dtype=np.float64),
        volumes=volumes,
        footprints=footprints,
        vectors=matrix,
        coverage=coverage,
        max_hru=matrix.max(axis=1),
        peak_daily=np.asarray(peaks, dtype=np.float64),
        event_types=np.full(len(frame), "localized", dtype=object),
        hru_columns=hru_columns,
    )


def concat_feature_tables(
    tables: list[EventFeatureTable],
) -> EventFeatureTable:
    if not tables:
        raise ValueError("no event feature tables to concatenate")
    hru_columns = tables[0].hru_columns
    for table in tables[1:]:
        if table.hru_columns != hru_columns:
            raise ValueError("HRU columns differ across event feature tables")
    return EventFeatureTable(
        event_ids=np.concatenate([table.event_ids for table in tables]),
        start_dates=np.concatenate([table.start_dates for table in tables]),
        end_dates=np.concatenate([table.end_dates for table in tables]),
        durations=np.concatenate([table.durations for table in tables]),
        amounts=np.concatenate([table.amounts for table in tables]),
        volumes=np.concatenate([table.volumes for table in tables]),
        footprints=np.vstack([table.footprints for table in tables]),
        vectors=np.vstack([table.vectors for table in tables]),
        coverage=np.concatenate([table.coverage for table in tables]),
        max_hru=np.concatenate([table.max_hru for table in tables]),
        peak_daily=np.concatenate([table.peak_daily for table in tables]),
        event_types=np.concatenate([table.event_types for table in tables]),
        hru_columns=hru_columns,
    )


def occupied_dates_from_events(events: pd.DataFrame) -> set[str]:
    occupied: set[str] = set()
    for row in events.itertuples(index=False):
        for day in pd.date_range(str(row.start_date), str(row.end_date), freq="D"):
            occupied.add(day.strftime("%Y-%m-%d"))
    return occupied


def stratify_by_volume(
    volumes: np.ndarray,
    *,
    common_percentile: float = DEFAULT_COMMON_PCT,
    extreme_percentile: float = DEFAULT_EXTREME_PCT,
) -> tuple[np.ndarray, dict[str, float]]:
    """Assign severity strata from total-event volume percentiles."""
    if not 0 < common_percentile < extreme_percentile < 100:
        raise ValueError(
            "need 0 < common_percentile < extreme_percentile < 100"
        )
    volumes = np.asarray(volumes, dtype=np.float64)
    if volumes.size == 0:
        raise ValueError("cannot stratify an empty event set")
    common_cut = float(np.percentile(volumes, common_percentile))
    extreme_cut = float(np.percentile(volumes, extreme_percentile))
    labels = np.empty(volumes.shape[0], dtype=object)
    labels[volumes < common_cut] = STRATUM_COMMON
    labels[(volumes >= common_cut) & (volumes < extreme_cut)] = STRATUM_HEAVY
    labels[volumes >= extreme_cut] = STRATUM_EXTREME
    # Guarantee nonempty heavy/extreme when ties sit on the cut.
    if not (labels == STRATUM_EXTREME).any():
        labels[int(np.argmax(volumes))] = STRATUM_EXTREME
    if not (labels == STRATUM_HEAVY).any():
        candidates = np.flatnonzero(labels == STRATUM_COMMON)
        if candidates.size:
            best = candidates[int(np.argmax(volumes[candidates]))]
            labels[best] = STRATUM_HEAVY
    cuts = {
        "common_max_volume_mm": common_cut,
        "extreme_min_volume_mm": extreme_cut,
        "common_percentile": common_percentile,
        "extreme_percentile": extreme_percentile,
    }
    return labels, cuts


def pairwise_event_distance(
    features: EventFeatureTable,
    indices: np.ndarray,
    weights: DistanceWeights,
) -> np.ndarray:
    """Composite distance matrix over a subset of events."""
    idx = np.asarray(indices, dtype=int)
    n = idx.size
    if n == 0:
        return np.empty((0, 0), dtype=np.float64)

    footprints = features.footprints[idx]
    volumes = features.volumes[idx]
    durations = features.durations[idx]
    coverage = features.coverage[idx]

    log_v = np.log1p(volumes)
    sigma_v = float(np.std(log_v, ddof=0)) or 1.0
    sigma_t = float(np.std(durations, ddof=0)) or 1.0
    sigma_c = float(np.std(coverage, ddof=0)) or 1.0

    # Shape: 1 - Pearson correlation of spatial footprints.
    centered = footprints - footprints.mean(axis=1, keepdims=True)
    norms = np.linalg.norm(centered, axis=1, keepdims=True)
    norms = np.maximum(norms, 1e-12)
    normalized = centered / norms
    corr = normalized @ normalized.T
    corr = np.clip(corr, -1.0, 1.0)
    d_shape = 1.0 - corr
    np.fill_diagonal(d_shape, 0.0)

    d_volume = np.abs(log_v[:, None] - log_v[None, :]) / sigma_v
    d_duration = np.abs(durations[:, None] - durations[None, :]) / sigma_t
    d_coverage = np.abs(coverage[:, None] - coverage[None, :]) / sigma_c

    distance = (
        weights.shape * d_shape
        + weights.volume * d_volume
        + weights.duration * d_duration
        + weights.coverage * d_coverage
    )
    np.fill_diagonal(distance, 0.0)
    return distance


def k_medoids(
    distance: np.ndarray,
    n_clusters: int,
    *,
    random_state: int = 0,
    max_iter: int = 100,
) -> tuple[np.ndarray, np.ndarray]:
    """PAM-style k-medoids on a precomputed distance matrix.

    Returns
    -------
    labels
        Cluster id in ``0 .. n_clusters-1`` for each row.
    medoid_positions
        Row indices (into the distance matrix) of the selected medoids.
    """
    d = np.asarray(distance, dtype=np.float64)
    if d.ndim != 2 or d.shape[0] != d.shape[1]:
        raise ValueError("distance must be a square matrix")
    n = d.shape[0]
    if n_clusters < 1:
        raise ValueError("n_clusters must be >= 1")
    if n_clusters > n:
        raise ValueError(f"n_clusters ({n_clusters}) cannot exceed n ({n})")
    if n_clusters == n:
        return np.arange(n, dtype=int), np.arange(n, dtype=int)

    rng = np.random.default_rng(random_state)
    medoids = np.sort(rng.choice(n, size=n_clusters, replace=False))

    def assign(medoid_ids: np.ndarray) -> np.ndarray:
        return d[:, medoid_ids].argmin(axis=1)

    def total_cost(medoid_ids: np.ndarray, labels: np.ndarray) -> float:
        return float(sum(d[i, medoid_ids[labels[i]]] for i in range(n)))

    labels = assign(medoids)
    best_cost = total_cost(medoids, labels)

    for _ in range(max_iter):
        improved = False
        for m_pos, medoid in enumerate(medoids):
            members = np.flatnonzero(labels == m_pos)
            non_medoids = [i for i in members if i != medoid]
            if not non_medoids:
                non_medoids = [i for i in range(n) if i not in set(medoids)]
            for candidate in non_medoids:
                trial = medoids.copy()
                trial[m_pos] = candidate
                trial_labels = assign(trial)
                trial_cost = total_cost(trial, trial_labels)
                if trial_cost + 1e-12 < best_cost:
                    medoids = trial
                    labels = trial_labels
                    best_cost = trial_cost
                    improved = True
                    break
            if improved:
                break
        if not improved:
            break

    # Relabel so cluster ids follow increasing medoid index order.
    order = np.argsort(medoids)
    remap = {old: new for new, old in enumerate(order)}
    labels = np.asarray([remap[int(label)] for label in labels], dtype=int)
    medoids = medoids[order]
    return labels, medoids


def _clusters_for_stratum(
    stratum: str,
    n_events: int,
    *,
    common_clusters: int,
    heavy_clusters: int,
    extreme_clusters: int,
) -> int:
    if n_events <= 0:
        return 0
    if stratum == STRATUM_COMMON:
        requested = common_clusters
    elif stratum == STRATUM_HEAVY:
        requested = heavy_clusters
    elif stratum == STRATUM_EXTREME:
        requested = extreme_clusters if extreme_clusters > 0 else n_events
    else:
        raise ValueError(f"unknown stratum {stratum!r}")
    return max(1, min(int(requested), n_events))


def build_stratified_medoid_tables(
    features: EventFeatureTable,
    *,
    years: float,
    common_percentile: float = DEFAULT_COMMON_PCT,
    extreme_percentile: float = DEFAULT_EXTREME_PCT,
    common_clusters: int = DEFAULT_COMMON_CLUSTERS,
    heavy_clusters: int = DEFAULT_HEAVY_CLUSTERS,
    extreme_clusters: int = DEFAULT_EXTREME_CLUSTERS,
    weights: DistanceWeights | None = None,
    random_state: int = 0,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, object]]:
    """Run stratified k-medoids and return assignment, catalog, vectors, meta."""
    if years <= 0:
        raise ValueError("years must be positive")
    if len(features) == 0:
        raise ValueError("no events available for scenario reduction")
    weights = weights or DistanceWeights()

    strata, cuts = stratify_by_volume(
        features.volumes,
        common_percentile=common_percentile,
        extreme_percentile=extreme_percentile,
    )

    n_events = len(features)
    cluster_local = np.full(n_events, -1, dtype=int)
    medoid_mask = np.zeros(n_events, dtype=bool)
    profile_for_event = np.full(n_events, -1, dtype=int)
    profile_rows: list[dict[str, object]] = []
    vector_rows: list[dict[str, object]] = []
    next_profile_id = 1
    seed = random_state

    for stratum in STRATUM_ORDER:
        members = np.flatnonzero(strata == stratum)
        if members.size == 0:
            continue
        k = _clusters_for_stratum(
            stratum,
            members.size,
            common_clusters=common_clusters,
            heavy_clusters=heavy_clusters,
            extreme_clusters=extreme_clusters,
        )
        distance = pairwise_event_distance(features, members, weights)
        local_labels, local_medoids = k_medoids(
            distance, k, random_state=seed
        )
        seed += 1
        cluster_local[members] = local_labels

        # Stable profile order within stratum: increasing medoid volume.
        medoid_global = members[local_medoids]
        order = np.argsort(features.volumes[medoid_global])
        for new_local, old_local in enumerate(order):
            member_mask = local_labels == old_local
            member_indices = members[member_mask]
            medoid_index = int(members[local_medoids[old_local]])
            medoid_mask[medoid_index] = True
            profile_id = next_profile_id
            next_profile_id += 1
            profile_for_event[member_indices] = profile_id

            count = int(member_indices.size)
            member_amounts = features.amounts[member_indices]
            medoid_amount = float(features.amounts[medoid_index])
            medoid_volume = float(features.volumes[medoid_index])
            medoid_duration = float(features.durations[medoid_index])
            medoid_coverage = float(features.coverage[medoid_index])
            medoid_peak = float(features.peak_daily[medoid_index])
            event_type = str(features.event_types[medoid_index])
            label = (
                f"{stratum}-{new_local + 1} "
                f"(event {int(features.event_ids[medoid_index])}, "
                f"≈{medoid_amount:.1f} mm)"
            )
            profile_rows.append(
                {
                    "profile_id": profile_id,
                    "label": label,
                    "stratum": stratum,
                    "medoid_event_id": int(features.event_ids[medoid_index]),
                    "event_type": event_type,
                    "lower_bound_mm": float(member_amounts.min()),
                    "upper_bound_mm": float(member_amounts.max()),
                    "event_count": count,
                    "probability": count / n_events,
                    "frequency_per_year": count / years,
                    "mean_event_mm": float(member_amounts.mean()),
                    "median_event_mm": float(np.median(member_amounts)),
                    "min_event_mm": float(member_amounts.min()),
                    "max_event_mm": float(member_amounts.max()),
                    "mean_qualifying_days": float(
                        features.durations[member_indices].mean()
                    ),
                    "medoid_mean_mm": medoid_amount,
                    "medoid_volume_mm": medoid_volume,
                    "medoid_duration_days": medoid_duration,
                    "medoid_coverage": medoid_coverage,
                    "medoid_peak_daily_mm": medoid_peak,
                }
            )
            vector_rows.append(
                {
                    "profile_id": profile_id,
                    "label": label,
                    "event_count": count,
                    "medoid_event_id": int(features.event_ids[medoid_index]),
                    **{
                        column: float(value)
                        for column, value in zip(
                            features.hru_columns,
                            features.vectors[medoid_index],
                        )
                    },
                }
            )

    if (profile_for_event < 0).any():
        raise RuntimeError("internal error: unassigned events after clustering")

    assignments = pd.DataFrame(
        {
            "event_id": features.event_ids,
            "start_date": features.start_dates,
            "end_date": features.end_dates,
            "qualifying_days": features.durations.astype(int),
            "mean_hru_precipitation_mm": features.amounts,
            "sum_hru_precipitation_mm": features.volumes,
            "coverage": features.coverage,
            "peak_daily_mm": features.peak_daily,
            "event_type": features.event_types,
            "stratum": strata,
            "profile_id": profile_for_event,
            "is_medoid": medoid_mask,
        }
    )
    label_map = {
        int(row["profile_id"]): str(row["label"]) for row in profile_rows
    }
    assignments["profile_label"] = assignments["profile_id"].map(label_map)

    catalog = pd.DataFrame(profile_rows, columns=MEDOID_CATALOG_FIELDS)
    vectors = pd.DataFrame(vector_rows)
    meta = {
        "mode": "stratified_medoids",
        "n_events": n_events,
        "n_patterns": len(catalog),
        "stratum_cuts": cuts,
        "stratum_counts": {
            stratum: int((strata == stratum).sum()) for stratum in STRATUM_ORDER
        },
        "clusters_requested": {
            "common": common_clusters,
            "heavy": heavy_clusters,
            "extreme": extreme_clusters,
        },
        "distance_weights": {
            "shape": weights.shape,
            "volume": weights.volume,
            "duration": weights.duration,
            "coverage": weights.coverage,
        },
        "probability_definition": "event_count / total_events",
        "frequency_definition": "event_count / inclusive_period_years",
        "pattern_definition": (
            "medoid historical event HRU accumulation vector (mm), not a mean"
        ),
        "random_state": random_state,
    }
    return assignments, catalog, vectors, meta


def write_medoid_summary(
    catalog: pd.DataFrame,
    path: Path,
    *,
    start_date: date,
    end_date: date,
    years: float,
    event_count: int,
) -> None:
    lines = [
        f"Period: {start_date.isoformat()} through {end_date.isoformat()}",
        f"Years (inclusive span / 365.25): {years:.4f}",
        f"Rainfall Events: {event_count}",
        "Profile mode: stratified_medoids",
        "Precipitation Profiles:",
    ]
    for row in catalog.itertuples():
        lines.append(
            f"[profile {int(row.profile_id)} | {row.stratum} | {row.label} | "
            f"medoid_event={int(row.medoid_event_id)} | "
            f"count={int(row.event_count)} | "
            f"p={row.probability:.4f} | "
            f"{row.frequency_per_year:.3f}/year]"
        )
    path.write_text("\n".join(lines) + "\n")


def validation_snapshot(
    features: EventFeatureTable,
    catalog: pd.DataFrame,
    vectors: pd.DataFrame,
) -> dict[str, object]:
    """Compare empirical vs probability-weighted reduced-scenario moments."""
    hru_columns = features.hru_columns
    full = features.vectors
    probs = catalog["probability"].to_numpy(dtype=np.float64)
    reduced = vectors[hru_columns].to_numpy(dtype=np.float64)

    def quantile_row(matrix: np.ndarray, q: float) -> np.ndarray:
        return np.quantile(matrix, q, axis=0)

    weighted_mean = probs @ reduced
    full_mean = full.mean(axis=0)
    return {
        "full_mean_event_mm": float(features.amounts.mean()),
        "reduced_mean_event_mm": float(
            (probs * catalog["medoid_mean_mm"].to_numpy(dtype=np.float64)).sum()
        ),
        "full_mean_volume_mm": float(features.volumes.mean()),
        "reduced_mean_volume_mm": float(
            (probs * catalog["medoid_volume_mm"].to_numpy(dtype=np.float64)).sum()
        ),
        "hru_mean_abs_error_mm": float(np.mean(np.abs(weighted_mean - full_mean))),
        "hru_mean_rel_error": float(
            np.mean(
                np.abs(weighted_mean - full_mean)
                / np.maximum(full_mean, 1e-9)
            )
        ),
        "full_p95_mean_mm": float(np.mean(quantile_row(full, 0.95))),
        "reduced_max_medoid_mean_mm": float(catalog["medoid_mean_mm"].max()),
        "probability_sum": float(probs.sum()),
    }
