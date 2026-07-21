"""D8 flow routing over the HRU grid.

Standalone module: it reads only the elevation HRU layer
(``hru_<size>m_with_elevation.geojson``) and writes its own flow layer. No
crop, soil, or curve-number attributes are read or written here.

The grid ``row``/``col`` indices form a sparse 2D matrix. ``row`` increases
northward and ``col`` increases eastward. Each HRU inspects its eight
neighbours (D8) and drains to the single lowest neighbour that is strictly
lower than itself (steepest descent, ties broken toward orthogonal
neighbours). Because every flow edge points from a higher to a strictly lower
cell, the resulting child graph is guaranteed acyclic. Cells whose neighbours
are all higher (or missing) are sinks with no child. A second pass inverts the
child links to list the parents that drain into each HRU.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

from areas.common import (
    CRS_WGS84,
    hru_elevation_path,
    hru_flow_path,
    load_hru_elevation,
)
from areas.registry import list_layers

ROOT = Path(__file__).resolve().parent
DEFAULT_EXPORTS = ROOT / "georef" / "exports"
DEFAULT_LAYER = "dwr_gsa_pajaro"
DEFAULT_CELL_SIZE = 120

# (label, d_row, d_col). row+ is north, col+ is east.
D8_DIRECTIONS: list[tuple[str, int, int]] = [
    ("N", 1, 0),
    ("NE", 1, 1),
    ("E", 0, 1),
    ("SE", -1, 1),
    ("S", -1, 0),
    ("SW", -1, -1),
    ("W", 0, -1),
    ("NW", 1, -1),
]

FLOW_FIELDS = [
    "elevation_mean_m",
    "flow_dir",
    "flow_to_hru_id",
    "flow_drop_m",
    "flow_from_hru_ids",
    "flow_from_count",
    "is_sink",
    "is_source",
]


def _build_matrices(
    hrus: gpd.GeoDataFrame,
    elevation_field: str,
) -> tuple[np.ndarray, np.ndarray, int]:
    """Place hru_id and elevation into dense (row, col) matrices.

    Returns ``(id_grid, elev_grid, collisions)``. Empty cells hold ``-1`` in
    ``id_grid`` and ``NaN`` in ``elev_grid``. When several HRUs share a cell
    (exploded multipolygons), the one with the lowest valid elevation wins.
    """
    for field in ("row", "col", "hru_id", elevation_field):
        if field not in hrus.columns:
            raise ValueError(f"HRU layer must contain '{field}'")

    rows = hrus["row"].to_numpy(dtype=np.int64)
    cols = hrus["col"].to_numpy(dtype=np.int64)
    n_rows = int(rows.max()) + 1
    n_cols = int(cols.max()) + 1

    id_grid = np.full((n_rows, n_cols), -1, dtype=np.int64)
    elev_grid = np.full((n_rows, n_cols), np.nan, dtype=np.float64)

    ids = hrus["hru_id"].to_numpy(dtype=np.int64)
    elev = pd.to_numeric(hrus[elevation_field], errors="coerce").to_numpy(dtype=np.float64)

    collisions = 0
    for r, c, hru_id, z in zip(rows, cols, ids, elev):
        existing = elev_grid[r, c]
        if id_grid[r, c] != -1:
            collisions += 1
            # Prefer a valid, lower elevation for the occupied cell.
            keep_existing = not np.isnan(existing) and (np.isnan(z) or existing <= z)
            if keep_existing:
                continue
        id_grid[r, c] = hru_id
        elev_grid[r, c] = z

    return id_grid, elev_grid, collisions


def compute_d8_flow(
    hrus: gpd.GeoDataFrame,
    *,
    elevation_field: str = "elevation_mean_m",
) -> gpd.GeoDataFrame:
    """Assign each HRU a single downstream child and its list of parents."""
    if hrus.empty:
        raise ValueError("HRU layer is empty")

    id_grid, elev_grid, collisions = _build_matrices(hrus, elevation_field)
    n_rows, n_cols = elev_grid.shape

    # child_of[hru_id] -> (child_hru_id, direction, drop_m)
    child_of: dict[int, tuple[int, str, float]] = {}

    # O(rows * cols): scan the whole matrix, inspect 8 neighbours per cell.
    for r in range(n_rows):
        for c in range(n_cols):
            hru_id = id_grid[r, c]
            if hru_id == -1:
                continue
            here = elev_grid[r, c]
            if np.isnan(here):
                continue

            best_child = -1
            best_dir = ""
            best_elev = here  # child must be strictly lower than this
            best_diagonal = True  # prefer orthogonal on ties
            for label, dr, dc in D8_DIRECTIONS:
                nr, nc = r + dr, c + dc
                if not (0 <= nr < n_rows and 0 <= nc < n_cols):
                    continue
                neighbor_id = id_grid[nr, nc]
                if neighbor_id == -1:
                    continue
                nz = elev_grid[nr, nc]
                if np.isnan(nz) or nz >= here:
                    continue
                diagonal = dr != 0 and dc != 0
                lower = nz < best_elev - 1e-9
                tie = abs(nz - best_elev) <= 1e-9
                if best_child == -1 or lower or (tie and best_diagonal and not diagonal):
                    best_child = int(neighbor_id)
                    best_dir = label
                    best_elev = nz
                    best_diagonal = diagonal

            if best_child != -1:
                child_of[int(hru_id)] = (best_child, best_dir, round(here - best_elev, 3))

    # Second pass: invert child links to collect parents per HRU.
    parents_of: dict[int, list[int]] = {}
    for parent_id, (child_id, _dir, _drop) in child_of.items():
        parents_of.setdefault(child_id, []).append(parent_id)

    result = hrus.copy()
    ids = result["hru_id"].to_numpy(dtype=np.int64)

    flow_to = np.array([child_of.get(int(i), (None,))[0] for i in ids], dtype=object)
    flow_dir = np.array(
        [child_of[int(i)][1] if int(i) in child_of else None for i in ids],
        dtype=object,
    )
    flow_drop = np.array(
        [child_of[int(i)][2] if int(i) in child_of else np.nan for i in ids],
        dtype=np.float64,
    )
    parent_lists = [sorted(parents_of.get(int(i), [])) for i in ids]

    result["flow_to_hru_id"] = pd.array(flow_to, dtype="Int64")
    result["flow_dir"] = flow_dir
    result["flow_drop_m"] = np.round(flow_drop, 3)
    result["flow_from_hru_ids"] = [",".join(str(p) for p in plist) for plist in parent_lists]
    result["flow_from_count"] = [len(plist) for plist in parent_lists]
    result["is_sink"] = result["flow_to_hru_id"].isna()
    result["is_source"] = result["flow_from_count"] == 0

    result.attrs["d8_collisions"] = collisions
    return result


def _assert_acyclic(result: gpd.GeoDataFrame) -> None:
    """Confirm the child graph has no cycle (walk each chain to a sink)."""
    child = {
        int(row.hru_id): int(row.flow_to_hru_id)
        for row in result.itertuples()
        if not pd.isna(row.flow_to_hru_id)
    }
    state: dict[int, int] = {}  # 0 = visiting, 1 = done
    for start in child:
        if state.get(start) == 1:
            continue
        path: list[int] = []
        node = start
        while node in child and state.get(node) is None:
            state[node] = 0
            path.append(node)
            node = child[node]
            if state.get(node) == 0:
                raise AssertionError(f"Flow graph contains a cycle at HRU {node}")
        for visited in path:
            state[visited] = 1


def export_flow(
    result: gpd.GeoDataFrame,
    out_path: Path,
    *,
    source_hru_path: Path,
    elevation_field: str,
) -> tuple[Path, Path, Path]:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    csv_path = out_path.with_suffix(".csv")
    summary_path = out_path.with_suffix(".summary.json")

    export = result.to_crs(CRS_WGS84)
    export.to_file(out_path, driver="GeoJSON")
    export.drop(columns="geometry").to_csv(csv_path, index=False)

    has_elev = pd.to_numeric(result[elevation_field], errors="coerce").notna()
    routed = result["flow_to_hru_id"].notna()
    summary = {
        "source_hrus": str(source_hru_path),
        "elevation_field": elevation_field,
        "hru_count": len(result),
        "hru_count_with_elevation": int(has_elev.sum()),
        "hru_count_routed": int(routed.sum()),
        "sink_count": int((~routed).sum()),
        "source_count": int(result["is_source"].sum()),
        "max_parents": int(result["flow_from_count"].max()),
        "duplicate_cell_hrus": int(result.attrs.get("d8_collisions", 0)),
        "neighbourhood": "D8 (8 directions), steepest strictly-downhill descent",
        "acyclic": True,
        "fields": FLOW_FIELDS,
    }
    summary_path.write_text(json.dumps(summary, indent=2) + "\n")
    return out_path, csv_path, summary_path


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog=f"Cached layer ids: {', '.join(list_layers())}",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--layer", default=DEFAULT_LAYER)
    parser.add_argument("--cell-size", type=int, default=DEFAULT_CELL_SIZE)
    parser.add_argument("--exports", type=Path, default=DEFAULT_EXPORTS)
    parser.add_argument(
        "--elevation-field",
        default="elevation_mean_m",
        help="elevation column used for routing (default: elevation_mean_m)",
    )
    parser.add_argument(
        "--hrus",
        type=Path,
        help="HRU elevation GeoJSON (default: .../hru_<size>m_with_elevation.geojson)",
    )
    parser.add_argument(
        "--out",
        type=Path,
        help="output GeoJSON (default: .../hru_<size>m_with_flow.geojson)",
    )
    args = parser.parse_args()

    source_hru_path = args.hrus or hru_elevation_path(
        args.exports, args.layer, args.cell_size
    )
    if args.hrus:
        hrus = gpd.read_file(source_hru_path)
    else:
        hrus = load_hru_elevation(args.exports, args.layer, args.cell_size)

    out_path = args.out or hru_flow_path(args.exports, args.layer, args.cell_size)

    print(f"Routing D8 flow across {len(hrus):,} HRUs...")
    result = compute_d8_flow(hrus, elevation_field=args.elevation_field)
    _assert_acyclic(result)

    geojson_path, csv_path, summary_path = export_flow(
        result,
        out_path,
        source_hru_path=source_hru_path,
        elevation_field=args.elevation_field,
    )

    routed = result["flow_to_hru_id"].notna().sum()
    print(f"HRUs routed to a child: {routed:,}/{len(result):,}")
    print(f"Sinks (no child): {(~result['flow_to_hru_id'].notna()).sum():,}")
    print(f"Sources (no parents): {result['is_source'].sum():,}")
    print(f"Max parents on a single HRU: {result['flow_from_count'].max()}")
    print(f"Wrote {geojson_path}")
    print(f"Wrote {csv_path}")
    print(f"Wrote {summary_path}")


if __name__ == "__main__":
    main()
