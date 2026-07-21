"""Download PRISM precipitation and build rainfall-event vectors for HRU subsets.

PRISM serves one full-CONUS grid per request. This script samples each grid at
the supplied HRU centroids, checkpoints the resulting daily vectors, and then
removes the large archive unless ``--keep-archives`` is requested.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Iterable

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio

from areas.common import CRS_ALBERS, CRS_WGS84

PRISM_BASE_URL = "https://services.nacse.org/prism/data/get/us/800m/ppt"
DEFAULT_START_DATE = date(2021, 1, 1)
DEFAULT_END_DATE = date(2025, 12, 31)
DEFAULT_RAIN_THRESHOLD_MM = 2.0
DEFAULT_HRU_FRACTION = 0.8
DEFAULT_BIN_WIDTH_MM = 5.0
DEFAULT_REQUEST_DELAY_SECONDS = 2.0
DEFAULT_MAX_RETRIES = 2
USER_AGENT = "Renem-Model-Data PRISM downloader"

EVENT_FIELDS = [
    "event_id",
    "start_date",
    "end_date",
    "qualifying_days",
    "mean_hru_precipitation_mm",
    "min_hru_precipitation_mm",
    "max_hru_precipitation_mm",
    "sum_hru_precipitation_mm",
]


def parse_date(value: str) -> date:
    """Parse an ISO date for argparse."""
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"invalid date {value!r}; expected YYYY-MM-DD"
        ) from exc


def iter_dates(start_date: date, end_date: date) -> Iterable[date]:
    """Yield every calendar date in an inclusive interval."""
    if end_date < start_date:
        raise ValueError("end date must be on or after start date")
    current = start_date
    while current <= end_date:
        yield current
        current += timedelta(days=1)


def prism_url(day: date) -> str:
    """Return the current PRISM 800 m daily precipitation endpoint."""
    return f"{PRISM_BASE_URL}/{day:%Y%m%d}"


def archive_name(day: date) -> str:
    return f"prism_ppt_us_30s_{day:%Y%m%d}.zip"


def hru_value_columns(hru_ids: Iterable[object]) -> list[str]:
    return [f"hru_{hru_id}" for hru_id in hru_ids]


def load_hru_centroids(path: Path) -> tuple[list[object], gpd.GeoDataFrame]:
    """Load HRUs and return their IDs and centroid points in WGS84."""
    if not path.exists():
        raise FileNotFoundError(f"Missing HRU subset: {path}")

    hrus = gpd.read_file(path)
    if hrus.empty:
        raise ValueError("HRU subset is empty")
    if hrus.crs is None:
        raise ValueError("HRU subset must define a CRS")
    if "hru_id" not in hrus.columns:
        raise ValueError("HRU subset must contain hru_id")
    if hrus["hru_id"].isna().any():
        raise ValueError("HRU subset contains missing hru_id values")
    if hrus["hru_id"].duplicated().any():
        raise ValueError("HRU subset contains duplicate hru_id values")

    hru_ids = hrus["hru_id"].tolist()
    if {"centroid_lon", "centroid_lat"}.issubset(hrus.columns):
        longitude = pd.to_numeric(hrus["centroid_lon"], errors="coerce")
        latitude = pd.to_numeric(hrus["centroid_lat"], errors="coerce")
        if longitude.isna().any() or latitude.isna().any():
            raise ValueError("HRU centroid_lon/centroid_lat values must be numeric")
        points = gpd.GeoDataFrame(
            {"hru_id": hru_ids},
            geometry=gpd.points_from_xy(longitude, latitude),
            crs=CRS_WGS84,
        )
    else:
        metric = hrus.to_crs(CRS_ALBERS)
        points = gpd.GeoDataFrame(
            {"hru_id": hru_ids},
            geometry=metric.geometry.centroid,
            crs=metric.crs,
        ).to_crs(CRS_WGS84)

    return hru_ids, points


def validate_archive(path: Path) -> str:
    """Validate a PRISM ZIP and return its sole GeoTIFF member name."""
    try:
        with zipfile.ZipFile(path) as archive:
            bad_member = archive.testzip()
            if bad_member is not None:
                raise ValueError(f"corrupt ZIP member: {bad_member}")
            tif_members = [
                name
                for name in archive.namelist()
                if name.lower().endswith((".tif", ".tiff"))
                and not name.endswith("/")
            ]
    except zipfile.BadZipFile as exc:
        raise ValueError(f"Invalid PRISM ZIP archive: {path}") from exc

    if len(tif_members) != 1:
        raise ValueError(
            f"Expected one GeoTIFF in {path}, found {len(tif_members)}"
        )
    return tif_members[0]


def download_archive(
    day: date,
    cache_dir: Path,
    *,
    max_retries: int = DEFAULT_MAX_RETRIES,
) -> tuple[Path, bool]:
    """Download one PRISM archive atomically, or reuse a valid cached copy."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    destination = cache_dir / archive_name(day)
    if destination.exists():
        validate_archive(destination)
        return destination, False

    partial = destination.with_suffix(destination.suffix + ".part")
    if partial.exists():
        raise RuntimeError(
            f"Incomplete prior download exists: {partial}. "
            "Remove it only after confirming no download is still running."
        )

    request = urllib.request.Request(prism_url(day), headers={"User-Agent": USER_AGENT})
    attempts = max_retries + 1
    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                with partial.open("wb") as output:
                    shutil.copyfileobj(response, output, length=1024 * 1024)
                    output.flush()
                    os.fsync(output.fileno())
        except urllib.error.HTTPError as exc:
            partial.unlink(missing_ok=True)
            detail = exc.read(500).decode("utf-8", errors="replace").strip()
            suffix = f": {detail}" if detail else ""
            raise RuntimeError(
                f"PRISM returned HTTP {exc.code} for {day}{suffix}"
            ) from exc
        except (OSError, urllib.error.URLError) as exc:
            partial.unlink(missing_ok=True)
            if attempt == attempts:
                raise RuntimeError(
                    f"Failed to download PRISM grid for {day} after {attempts} "
                    f"attempt(s): {exc}"
                ) from exc
            time.sleep(min(2**attempt, 10))
            continue

        try:
            validate_archive(partial)
        except ValueError as exc:
            preview = partial.read_bytes()[:500].decode(
                "utf-8",
                errors="replace",
            ).strip()
            suffix = f" Response begins: {preview!r}" if preview else ""
            raise RuntimeError(
                f"PRISM returned a non-ZIP response for {day}; it remains at "
                f"{partial}.{suffix}"
            ) from exc
        partial.replace(destination)
        return destination, True

    raise AssertionError("unreachable")


def sample_archive(
    archive_path: Path,
    centroids_wgs84: gpd.GeoDataFrame,
    work_dir: Path,
) -> np.ndarray:
    """Sample one PRISM archive at HRU centroids in input order."""
    tif_member = validate_archive(archive_path)
    with tempfile.TemporaryDirectory(prefix="prism_", dir=work_dir) as temp_name:
        raster_path = Path(temp_name) / Path(tif_member).name
        with zipfile.ZipFile(archive_path) as archive:
            with archive.open(tif_member) as source, raster_path.open("wb") as target:
                shutil.copyfileobj(source, target, length=1024 * 1024)

        with rasterio.open(raster_path) as source:
            points = centroids_wgs84.to_crs(source.crs)
            coordinates = [(point.x, point.y) for point in points.geometry]
            sampled = list(source.sample(coordinates, indexes=1, masked=True))
            values = np.asarray(
                [
                    np.nan
                    if np.ma.is_masked(value[0])
                    else float(value[0])
                    for value in sampled
                ],
                dtype=np.float64,
            )
            if source.nodata is not None:
                values[np.isclose(values, source.nodata)] = np.nan

    if not np.isfinite(values).all():
        missing = int((~np.isfinite(values)).sum())
        raise ValueError(
            f"{archive_path.name} has NoData outside values for {missing} HRU(s)"
        )
    if (values < 0).any():
        raise ValueError(f"{archive_path.name} contains negative precipitation")
    return values


def read_daily_checkpoint(
    path: Path,
    value_columns: list[str],
) -> pd.DataFrame:
    """Read and validate an existing daily-vector checkpoint."""
    expected_columns = ["date", *value_columns]
    if not path.exists():
        return pd.DataFrame(columns=expected_columns)

    daily = pd.read_csv(path, dtype={"date": str})
    if daily.columns.tolist() != expected_columns:
        raise ValueError(
            f"Existing checkpoint columns do not match this HRU subset: {path}"
        )
    try:
        parsed_dates = pd.to_datetime(daily["date"], format="%Y-%m-%d")
    except ValueError as exc:
        raise ValueError(f"Invalid date in checkpoint: {path}") from exc
    if parsed_dates.duplicated().any():
        raise ValueError(f"Duplicate dates in checkpoint: {path}")

    values = daily[value_columns].apply(pd.to_numeric, errors="coerce")
    if not np.isfinite(values.to_numpy(dtype=float)).all():
        raise ValueError(f"Missing or nonnumeric precipitation in checkpoint: {path}")
    daily[value_columns] = values
    daily["date"] = parsed_dates.dt.strftime("%Y-%m-%d")
    return daily.sort_values("date").reset_index(drop=True)


def write_csv_atomic(frame: pd.DataFrame, path: Path) -> None:
    """Replace a CSV only after its complete temporary file is durable."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    frame.to_csv(temporary, index=False)
    with temporary.open("rb") as handle:
        os.fsync(handle.fileno())
    temporary.replace(path)


def checkpoint_daily_vector(
    daily: pd.DataFrame,
    day: date,
    values: np.ndarray,
    path: Path,
) -> pd.DataFrame:
    """Add one date to the in-memory matrix and atomically checkpoint it."""
    if len(values) != len(daily.columns) - 1:
        raise ValueError("daily vector length does not match HRU column count")
    day_text = day.isoformat()
    if day_text in set(daily["date"]):
        return daily

    row = pd.DataFrame([[day_text, *values]], columns=daily.columns)
    updated = (
        pd.concat([daily, row], ignore_index=True)
        .sort_values("date")
        .reset_index(drop=True)
    )
    write_csv_atomic(updated, path)
    return updated


def fetch_daily_vectors(
    dates: list[date],
    centroids_wgs84: gpd.GeoDataFrame,
    hru_ids: list[object],
    out_dir: Path,
    *,
    request_delay: float = DEFAULT_REQUEST_DELAY_SECONDS,
    max_retries: int = DEFAULT_MAX_RETRIES,
    keep_archives: bool = False,
) -> pd.DataFrame:
    """Download missing dates and return daily precipitation vectors."""
    if request_delay < 0:
        raise ValueError("request delay cannot be negative")
    if max_retries < 0:
        raise ValueError("max retries cannot be negative")

    checkpoint_path = out_dir / "daily_precipitation.csv"
    cache_dir = out_dir / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    columns = hru_value_columns(hru_ids)
    daily = read_daily_checkpoint(checkpoint_path, columns)
    completed = set(daily["date"])
    last_request_started: float | None = None

    for index, day in enumerate(dates, start=1):
        if day.isoformat() in completed:
            continue

        archive_path = cache_dir / archive_name(day)
        if not archive_path.exists() and last_request_started is not None:
            elapsed = time.monotonic() - last_request_started
            if elapsed < request_delay:
                time.sleep(request_delay - elapsed)

        print(f"[{index:,}/{len(dates):,}] PRISM {day}")
        if not archive_path.exists():
            last_request_started = time.monotonic()
        archive_path, downloaded = download_archive(
            day,
            cache_dir,
            max_retries=max_retries,
        )
        if downloaded:
            print(f"  Downloaded {archive_path.name}")
        else:
            print(f"  Using cached {archive_path.name}")

        values = sample_archive(archive_path, centroids_wgs84, cache_dir)
        daily = checkpoint_daily_vector(daily, day, values, checkpoint_path)
        completed.add(day.isoformat())
        if not keep_archives:
            archive_path.unlink()

    requested = {day.isoformat() for day in dates}
    return daily[daily["date"].isin(requested)].sort_values("date").reset_index(
        drop=True
    )


def qualifying_day_mask(
    precipitation: np.ndarray,
    *,
    threshold_mm: float = DEFAULT_RAIN_THRESHOLD_MM,
    hru_fraction: float = DEFAULT_HRU_FRACTION,
) -> tuple[np.ndarray, np.ndarray]:
    """Return qualifying-day flags and the wet-HRU fraction for every day."""
    values = np.asarray(precipitation, dtype=np.float64)
    if values.ndim != 2 or values.shape[1] == 0:
        raise ValueError("precipitation must be a nonempty day-by-HRU matrix")
    if not np.isfinite(values).all():
        raise ValueError("precipitation matrix contains missing values")
    if threshold_mm < 0:
        raise ValueError("rain threshold cannot be negative")
    if not 0 < hru_fraction <= 1:
        raise ValueError("HRU fraction must be in (0, 1]")

    wet_fraction = (values > threshold_mm).mean(axis=1)
    return wet_fraction >= hru_fraction, wet_fraction


def group_rainfall_events(
    dates: Iterable[date | datetime | str | pd.Timestamp],
    precipitation: np.ndarray,
    *,
    threshold_mm: float = DEFAULT_RAIN_THRESHOLD_MM,
    hru_fraction: float = DEFAULT_HRU_FRACTION,
) -> tuple[pd.DataFrame, np.ndarray, pd.DataFrame]:
    """Group consecutive qualifying days and sum their HRU vectors."""
    parsed_dates = pd.DatetimeIndex(pd.to_datetime(list(dates))).normalize()
    values = np.asarray(precipitation, dtype=np.float64)
    if len(parsed_dates) != values.shape[0]:
        raise ValueError("date count does not match precipitation row count")
    if parsed_dates.duplicated().any():
        raise ValueError("dates must be unique")
    if not parsed_dates.is_monotonic_increasing:
        raise ValueError("dates must be sorted")

    qualifying, wet_fraction = qualifying_day_mask(
        values,
        threshold_mm=threshold_mm,
        hru_fraction=hru_fraction,
    )
    daily_status = pd.DataFrame(
        {
            "date": parsed_dates.strftime("%Y-%m-%d"),
            "wet_hru_fraction": wet_fraction,
            "qualifying_rainfall_day": qualifying,
        }
    )

    event_rows: list[dict[str, object]] = []
    event_vectors: list[np.ndarray] = []
    current_indices: list[int] = []

    def finish_event() -> None:
        if not current_indices:
            return
        vector = values[current_indices].sum(axis=0)
        event_id = len(event_vectors) + 1
        event_vectors.append(vector)
        event_rows.append(
            {
                "event_id": event_id,
                "start_date": parsed_dates[current_indices[0]].strftime("%Y-%m-%d"),
                "end_date": parsed_dates[current_indices[-1]].strftime("%Y-%m-%d"),
                "qualifying_days": len(current_indices),
                "mean_hru_precipitation_mm": float(vector.mean()),
                "min_hru_precipitation_mm": float(vector.min()),
                "max_hru_precipitation_mm": float(vector.max()),
                "sum_hru_precipitation_mm": float(vector.sum()),
            }
        )
        current_indices.clear()

    previous_index: int | None = None
    for index in np.flatnonzero(qualifying):
        if (
            previous_index is not None
            and parsed_dates[index] - parsed_dates[previous_index] != pd.Timedelta(days=1)
        ):
            finish_event()
        current_indices.append(int(index))
        previous_index = int(index)
    finish_event()

    events = pd.DataFrame(event_rows, columns=EVENT_FIELDS)
    vectors = (
        np.vstack(event_vectors)
        if event_vectors
        else np.empty((0, values.shape[1]), dtype=np.float64)
    )
    return events, vectors, daily_status


def precipitation_levels(
    event_amounts_mm: Iterable[float],
    *,
    bin_width_mm: float = DEFAULT_BIN_WIDTH_MM,
) -> pd.DataFrame:
    """Count event mean precipitation values in fixed-width levels."""
    if bin_width_mm <= 0:
        raise ValueError("precipitation bin width must be positive")
    amounts = np.asarray(list(event_amounts_mm), dtype=np.float64)
    if not np.isfinite(amounts).all():
        raise ValueError("event precipitation amounts must be finite")
    if (amounts < 0).any():
        raise ValueError("event precipitation amounts cannot be negative")

    columns = [
        "precipitation_level",
        "lower_bound_mm",
        "upper_bound_mm",
        "frequency",
    ]
    if amounts.size == 0:
        return pd.DataFrame(columns=columns)

    lower_bounds = np.floor(amounts / bin_width_mm) * bin_width_mm
    counts = pd.Series(lower_bounds).value_counts().sort_index()
    rows = []
    for lower_bound, frequency in counts.items():
        upper_bound = float(lower_bound + bin_width_mm)
        rows.append(
            {
                "precipitation_level": (
                    f"[{float(lower_bound):g}, {upper_bound:g}) mm"
                ),
                "lower_bound_mm": float(lower_bound),
                "upper_bound_mm": upper_bound,
                "frequency": int(frequency),
            }
        )
    return pd.DataFrame(rows, columns=columns)


def write_profile_summary(
    levels: pd.DataFrame,
    path: Path,
    *,
    start_date: date,
    end_date: date,
    event_count: int,
) -> None:
    """Write the concise summary used for manual profile assignment."""
    lines = [
        f"Period: {start_date.isoformat()} through {end_date.isoformat()}",
        f"Rainfall Events: {event_count}",
        "Precipitation Levels:",
    ]
    if levels.empty:
        lines.append("[none, 0]")
    else:
        lines.extend(
            f"[{row.precipitation_level}, {int(row.frequency)}]"
            for row in levels.itertuples()
        )
    path.write_text("\n".join(lines) + "\n")


def analyze_and_export(
    daily: pd.DataFrame,
    hru_ids: list[object],
    out_dir: Path,
    *,
    start_date: date,
    end_date: date,
    threshold_mm: float,
    hru_fraction: float,
    bin_width_mm: float,
    source_hrus: Path,
    keep_archives: bool,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Build event vectors and write all analysis outputs."""
    value_columns = hru_value_columns(hru_ids)
    values = daily[value_columns].to_numpy(dtype=np.float64)
    events, vectors, daily_status = group_rainfall_events(
        daily["date"],
        values,
        threshold_mm=threshold_mm,
        hru_fraction=hru_fraction,
    )
    levels = precipitation_levels(
        events["mean_hru_precipitation_mm"],
        bin_width_mm=bin_width_mm,
    )

    event_vector_frame = pd.concat(
        [
            events[["event_id", "start_date", "end_date", "qualifying_days"]],
            pd.DataFrame(vectors, columns=value_columns),
        ],
        axis=1,
    )
    write_csv_atomic(daily_status, out_dir / "daily_rainfall_status.csv")
    write_csv_atomic(events, out_dir / "rainfall_events.csv")
    write_csv_atomic(event_vector_frame, out_dir / "rainfall_event_vectors.csv")
    write_csv_atomic(levels, out_dir / "precipitation_levels.csv")
    write_profile_summary(
        levels,
        out_dir / "rainfall_profile_summary.txt",
        start_date=start_date,
        end_date=end_date,
        event_count=len(events),
    )

    metadata = {
        "source_hrus": str(source_hrus),
        "prism_dataset": {
            "region": "us",
            "resolution": "800m (30 arc-second)",
            "element": "ppt",
            "dataset": "AN",
            "units": "millimeters",
            "base_url": PRISM_BASE_URL,
            "day_definition": "24 hours ending at 12:00 UTC on the labeled date",
            "terms_of_use": "https://prism.oregonstate.edu/documents/PRISM_terms_of_use.pdf",
        },
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "daily_grid_count": len(daily),
        "hru_count": len(hru_ids),
        "hru_vector_order": hru_ids,
        "spatial_assignment": "PRISM grid cell containing each HRU centroid",
        "rainfall_day_definition": {
            "strictly_greater_than_mm": threshold_mm,
            "minimum_hru_fraction": hru_fraction,
        },
        "event_definition": (
            "consecutive qualifying calendar days, continuous across month "
            "and year boundaries"
        ),
        "event_count": len(events),
        "event_profile_amount": "mean event-total precipitation across HRUs",
        "precipitation_level_bin_width_mm": bin_width_mm,
        "archives_retained": keep_archives,
        "outputs": {
            "daily_vectors": "daily_precipitation.csv",
            "daily_status": "daily_rainfall_status.csv",
            "event_statistics": "rainfall_events.csv",
            "event_vectors": "rainfall_event_vectors.csv",
            "precipitation_levels": "precipitation_levels.csv",
            "manual_summary": "rainfall_profile_summary.txt",
        },
    }
    (out_dir / "prism_rainfall.summary.json").write_text(
        json.dumps(metadata, indent=2) + "\n"
    )
    return events, levels


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--hrus",
        type=Path,
        required=True,
        help="HRU subset GeoJSON; intentionally required to avoid accidental full runs",
    )
    parser.add_argument("--start-date", type=parse_date, default=DEFAULT_START_DATE)
    parser.add_argument("--end-date", type=parse_date, default=DEFAULT_END_DATE)
    parser.add_argument(
        "--rain-threshold-mm",
        type=float,
        default=DEFAULT_RAIN_THRESHOLD_MM,
        help="strict per-HRU daily threshold (default: 2)",
    )
    parser.add_argument(
        "--hru-fraction",
        type=float,
        default=DEFAULT_HRU_FRACTION,
        help="minimum fraction of HRUs over the threshold (default: 0.8)",
    )
    parser.add_argument(
        "--precip-bin-mm",
        type=float,
        default=DEFAULT_BIN_WIDTH_MM,
        help="event-mean precipitation level width (default: 5)",
    )
    parser.add_argument(
        "--request-delay",
        type=float,
        default=DEFAULT_REQUEST_DELAY_SECONDS,
        help="minimum seconds between new PRISM requests (default: 2)",
    )
    parser.add_argument(
        "--max-retries",
        type=int,
        default=DEFAULT_MAX_RETRIES,
        help="retries after a failed request (default: 2)",
    )
    parser.add_argument(
        "--keep-archives",
        action="store_true",
        help="retain full-CONUS PRISM ZIP files after successful sampling",
    )
    parser.add_argument(
        "--out",
        type=Path,
        help="output directory (default: <HRU subset directory>/prism_rainfall)",
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    dates = list(iter_dates(args.start_date, args.end_date))
    if args.rain_threshold_mm < 0:
        raise ValueError("--rain-threshold-mm cannot be negative")
    if not 0 < args.hru_fraction <= 1:
        raise ValueError("--hru-fraction must be in (0, 1]")
    if args.precip_bin_mm <= 0:
        raise ValueError("--precip-bin-mm must be positive")

    hru_ids, centroids = load_hru_centroids(args.hrus)
    out_dir = args.out or args.hrus.resolve().parent / "prism_rainfall"
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"HRUs: {len(hru_ids):,} from {args.hrus}")
    print(
        f"PRISM dates: {args.start_date.isoformat()} through "
        f"{args.end_date.isoformat()} ({len(dates):,} grids)"
    )
    print(f"Output: {out_dir}")
    daily = fetch_daily_vectors(
        dates,
        centroids,
        hru_ids,
        out_dir,
        request_delay=args.request_delay,
        max_retries=args.max_retries,
        keep_archives=args.keep_archives,
    )
    events, levels = analyze_and_export(
        daily,
        hru_ids,
        out_dir,
        start_date=args.start_date,
        end_date=args.end_date,
        threshold_mm=args.rain_threshold_mm,
        hru_fraction=args.hru_fraction,
        bin_width_mm=args.precip_bin_mm,
        source_hrus=args.hrus,
        keep_archives=args.keep_archives,
    )
    print(f"Rainfall events: {len(events):,}")
    print(f"Precipitation levels: {len(levels):,}")
    print(f"Wrote outputs under {out_dir}")


if __name__ == "__main__":
    main()
