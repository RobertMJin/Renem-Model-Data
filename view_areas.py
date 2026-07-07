"""View one or more cached area boundaries on a map."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

import geopandas as gpd

from areas.common import CRS_WGS84, load_export, load_grid
from areas.registry import list_layers

ROOT = Path(__file__).resolve().parent
DEFAULT_OUT = ROOT / "georef" / "exports"
DEFAULT_MAP = DEFAULT_OUT / "areas_map.html"

DEFAULT_LAYERS = ["pvhm", "dwr_gsa_pajaro", "pvhm_bbox", "pvhm_grid"]
DEFAULT_GRID_CELL_SIZE = 120


@dataclass
class LayerSpec:
    layer_id: str
    artifact: str = "boundary"
    display_name: str | None = None
    kind: str = "polygon"
    grid_cell_size: int | None = None
    explore_kwargs: dict | None = None
    plot_kwargs: dict | None = None


def _pvhm_inactive(out_root: Path) -> gpd.GeoDataFrame:
    pvhm = load_export(out_root, "pvhm", "boundary")
    if "ACTIVE_MOD" not in pvhm.columns:
        return gpd.GeoDataFrame(geometry=[], crs=pvhm.crs)
    return pvhm[pvhm["ACTIVE_MOD"] == 0]


LAYER_REGISTRY: dict[str, LayerSpec] = {
    "pvhm": LayerSpec(
        layer_id="pvhm",
        display_name="PVHM active",
        kind="polygon",
        explore_kwargs={"column": "ACTIVE_MOD", "cmap": "Set2"},
        plot_kwargs={"column": "ACTIVE_MOD", "cmap": "Set2", "edgecolor": "black", "legend": True},
    ),
    "pvhm_inactive": LayerSpec(
        layer_id="pvhm",
        display_name="PVHM inactive",
        kind="polygon",
        explore_kwargs={"color": "lightgray", "style_kwds": {"fillOpacity": 0.25}},
        plot_kwargs={"color": "lightgray", "edgecolor": "gray"},
    ),
    "pvhm_bbox": LayerSpec(
        layer_id="pvhm",
        artifact="bbox",
        display_name="PVHM model bbox",
        kind="outline",
        explore_kwargs={"color": "red", "style_kwds": {"fillOpacity": 0.05}},
        plot_kwargs={"facecolor": "none", "edgecolor": "red", "linewidth": 2},
    ),
    "dwr_gsa_pajaro": LayerSpec(
        layer_id="dwr_gsa_pajaro",
        display_name="DWR GSA Pajaro",
        kind="outline",
        explore_kwargs={"color": "blue", "style_kwds": {"fillOpacity": 0.08}},
        plot_kwargs={"facecolor": "none", "edgecolor": "blue", "linewidth": 2},
    ),
    "dwr_gsa_pajaro_bbox": LayerSpec(
        layer_id="dwr_gsa_pajaro",
        artifact="bbox",
        display_name="DWR GSA bbox",
        kind="outline",
        explore_kwargs={"color": "navy", "style_kwds": {"fillOpacity": 0.0}},
        plot_kwargs={"facecolor": "none", "edgecolor": "navy", "linewidth": 1.5, "linestyle": "--"},
    ),
    "pvhm_grid": LayerSpec(
        layer_id="pvhm",
        artifact="grid",
        grid_cell_size=DEFAULT_GRID_CELL_SIZE,
        display_name="PVHM 120m grid",
        kind="grid",
        explore_kwargs={"color": "#333333", "style_kwds": {"fillOpacity": 0.05, "weight": 0.4}},
        plot_kwargs={"facecolor": "none", "edgecolor": "black", "linewidth": 0.15, "alpha": 0.6},
    ),
    "dwr_gsa_pajaro_grid": LayerSpec(
        layer_id="dwr_gsa_pajaro",
        artifact="grid",
        grid_cell_size=DEFAULT_GRID_CELL_SIZE,
        display_name="DWR GSA 120m grid",
        kind="grid",
        explore_kwargs={"color": "#333333", "style_kwds": {"fillOpacity": 0.05, "weight": 0.4}},
        plot_kwargs={"facecolor": "none", "edgecolor": "black", "linewidth": 0.15, "alpha": 0.6},
    ),
}


def registry_keys() -> list[str]:
    return sorted(LAYER_REGISTRY)


def resolve_layers(requested: list[str]) -> list[str]:
    if not requested:
        return DEFAULT_LAYERS.copy()
    return requested


def load_layer(out_root: Path, key: str) -> gpd.GeoDataFrame:
    spec = LAYER_REGISTRY[key]
    if key == "pvhm_inactive":
        return _pvhm_inactive(out_root).to_crs(CRS_WGS84)
    if spec.artifact == "grid":
        cell_size = spec.grid_cell_size or DEFAULT_GRID_CELL_SIZE
        return load_grid(out_root, spec.layer_id, cell_size).to_crs(CRS_WGS84)
    return load_export(out_root, spec.layer_id, spec.artifact).to_crs(CRS_WGS84)


def save_map(path: Path, out_root: Path, layer_keys: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    m = None

    for key in layer_keys:
        spec = LAYER_REGISTRY[key]
        gdf = load_layer(out_root, key)
        if gdf.empty:
            print(f"Skipping empty layer: {key}")
            continue

        kwargs = {"name": spec.display_name or key, **(spec.explore_kwargs or {})}
        if spec.kind == "outline":
            gdf = gdf.copy()
            gdf["geometry"] = gdf.geometry.boundary
        elif spec.kind == "grid":
            print(f"Adding grid layer {key}: {len(gdf):,} cells")
        m = gdf.explore(m=m, **kwargs)

    if m is None:
        raise RuntimeError("No layers to display. Run extract_areas.py first.")

    m.save(path)
    print(f"Saved interactive map to {path}")


def show_plot(out_root: Path, layer_keys: list[str]) -> None:
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(9, 9))

    for key in layer_keys:
        spec = LAYER_REGISTRY[key]
        gdf = load_layer(out_root, key)
        if gdf.empty:
            print(f"Skipping empty layer: {key}")
            continue

        label = spec.display_name or key
        kwargs = {"ax": ax, "label": label, **(spec.plot_kwargs or {})}
        if spec.kind == "outline":
            gdf.boundary.plot(**kwargs)
        elif spec.kind == "grid":
            print(f"Plotting grid layer {key}: {len(gdf):,} cells")
            gdf.plot(**kwargs)
        else:
            gdf.plot(**kwargs)

    ax.set_title("Study area layers")
    ax.legend()
    plt.tight_layout()
    plt.show()


def main() -> None:
    available_extract = list_layers()
    available_view = registry_keys()

    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog=(
            f"Extractable sources: {', '.join(available_extract)}\n"
            f"Viewable layers: {', '.join(available_view)}"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--layers",
        default=",".join(DEFAULT_LAYERS),
        help=f"comma-separated layer keys (default: {','.join(DEFAULT_LAYERS)})",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="list viewable layer keys and exit",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT,
        help=f"directory with cached exports (default: {DEFAULT_OUT})",
    )
    parser.add_argument(
        "--view",
        action="store_true",
        help="show a matplotlib map",
    )
    parser.add_argument(
        "--map",
        nargs="?",
        const=DEFAULT_MAP,
        default=None,
        type=Path,
        metavar="FILE",
        help=f"save an interactive folium HTML map (default: {DEFAULT_MAP})",
    )
    args = parser.parse_args()

    if args.list:
        for key in available_view:
            spec = LAYER_REGISTRY[key]
            source = f"{spec.layer_id}/{spec.artifact}"
            if spec.artifact == "grid":
                source = f"{spec.layer_id}/grid_{spec.grid_cell_size or DEFAULT_GRID_CELL_SIZE}m.geojson"
            print(f"{key:22}  ({source})  {spec.display_name or key}")
        return

    layer_keys = [k.strip() for k in args.layers.split(",") if k.strip()]
    unknown = [k for k in layer_keys if k not in LAYER_REGISTRY]
    if unknown:
        parser.error(f"unknown layer key(s): {', '.join(unknown)}")

    if not args.view and args.map is None:
        parser.error("pass --view and/or --map")

    if args.view:
        show_plot(args.out, layer_keys)
    if args.map is not None:
        save_map(args.map, args.out, layer_keys)


if __name__ == "__main__":
    main()
