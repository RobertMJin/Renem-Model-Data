# Renem-Model-Data

Tools for extracting study-area boundaries, generating HRU grids, and viewing layers for the Pajaro Valley hydrologic modeling workflow. Based on the [USGS PVHM2024 data release](https://doi.org/10.5066/P9LWQX18).

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install geopandas matplotlib folium mapclassify numpy shapely
```

## Typical workflow

```bash
python extract_areas.py                    # cache boundaries
python generate_grid.py --layer pvhm       # build 120 m HRU grid
python view_areas.py --map                 # interactive HTML map
```

---

## Command-line scripts

### `extract_areas.py`

Extract and cache study-area boundaries from registered sources.
Source: https://www.sciencebase.gov/catalog/item/62c5c5b8d34eeb1417bafe03


```bash
python extract_areas.py [LAYER ...] [OPTIONS]
```

| Argument | Type | Default | Description |
|----------|------|---------|-------------|
| `LAYER` | positional, 0+ | all registered layers | Layer id(s) to extract (`pvhm`, `dwr_gsa_pajaro`) |
| `--out` | `Path` | `georef/exports` | Output root directory |
| `--list` | flag | — | List available layer ids and exit |

**Examples**

```bash
python extract_areas.py --list
python extract_areas.py pvhm
python extract_areas.py pvhm dwr_gsa_pajaro
python extract_areas.py --out georef/exports
```

**Output per layer** (`georef/exports/<layer_id>/`):

- `boundary.geojson` — study polygon(s)
- `bbox.geojson` — rectangular envelope
- `manifest.json` — bounds and metadata
- `bounds.txt` — human-readable bounds

---

### `generate_grid.py`

Generate a regular square-cell grid clipped to a polygon boundary.

```bash
python generate_grid.py [OPTIONS]
```

| Argument | Type | Default | Description |
|----------|------|---------|-------------|
| `--layer` | `str` | `pvhm` (if `--shape` omitted) | Cached export layer id |
| `--shape` | `Path` | — | Path to boundary GeoJSON or shapefile (mutually exclusive with `--layer`) |
| `--cell-size` | `float` | `120` | Cell width/height in meters |
| `--exports` | `Path` | `georef/exports` | Root directory for cached area exports |
| `--out` | `Path` | `georef/exports/<layer>/grid_<size>m.geojson` | Output GeoJSON path |

**Examples**

```bash
python generate_grid.py
python generate_grid.py --layer pvhm
python generate_grid.py --layer dwr_gsa_pajaro --cell-size 120
python generate_grid.py --shape georef/exports/pvhm/boundary.geojson
python generate_grid.py --layer pvhm --out georef/exports/pvhm/hru_120m.geojson
```

**Output**

- `<out>.geojson` — grid cells with `cell_id`, `row`, `col`, `cell_size_m`
- `<out>.summary.json` — cell count, area, envelope stats

Grid is built in **EPSG:26910** (meters) and exported as WGS84 GeoJSON.

---

### `view_areas.py`

View one or more cached area boundaries and grids on a map.

```bash
python view_areas.py [OPTIONS]
```

| Argument | Type | Default | Description |
|----------|------|---------|-------------|
| `--layers` | comma-separated `str` | `pvhm,dwr_gsa_pajaro,pvhm_bbox,pvhm_grid` | Viewable layer keys (see table below) |
| `--out` | `Path` | `georef/exports` | Directory with cached exports |
| `--list` | flag | — | List viewable layer keys and exit |
| `--view` | flag | — | Show a matplotlib window |
| `--map` | `Path` (optional) | `georef/exports/areas_map.html` when flag present | Save interactive folium HTML map |

At least one of `--view` or `--map` is required (unless using `--list`).

**Examples**

```bash
python view_areas.py --list
python view_areas.py --map
python view_areas.py --map georef/exports/areas_map.html
python view_areas.py --view
python view_areas.py --layers pvhm,pvhm_grid --map
python view_areas.py --layers pvhm,dwr_gsa_pajaro,pvhm_bbox,pvhm_grid --view --map
```

**Viewable layer keys**

| Key | Source file | Description |
|-----|-------------|-------------|
| `pvhm` | `pvhm/boundary.geojson` | PVHM active onshore extent |
| `pvhm_inactive` | derived from `pvhm/boundary.geojson` | PVHM inactive cells (`ACTIVE_MOD = 0`) |
| `pvhm_bbox` | `pvhm/bbox.geojson` | PVHM full model rectangle |
| `pvhm_grid` | `pvhm/grid_120m.geojson` | 120 m HRU grid on PVHM boundary |
| `dwr_gsa_pajaro` | `dwr_gsa_pajaro/boundary.geojson` | DWR GSA Corralitos–Pajaro Valley |
| `dwr_gsa_pajaro_bbox` | `dwr_gsa_pajaro/bbox.geojson` | DWR GSA bounding box |
| `dwr_gsa_pajaro_grid` | `dwr_gsa_pajaro/grid_120m.geojson` | 120 m grid on GSA boundary |

Layers are drawn in the order given to `--layers`. Put grid keys last to render on top.

---

## Python API

### `areas.common`

| Function / constant | Arguments | Returns | Description |
|---------------------|-----------|---------|-------------|
| `CRS_UTM` | — | `"EPSG:26910"` | NAD83 UTM Zone 10N |
| `CRS_WGS84` | — | `"EPSG:4326"` | WGS84 lat/lon |
| `AreaExport` | `layer_id`, `name`, `boundary`, `bbox`, `metadata={}` | dataclass | Container for an extracted area |
| `bounds_dict(gdf, label)` | `gdf: GeoDataFrame`, `label: str` | `dict` | UTM and WGS84 bounds for a GeoDataFrame |
| `bbox_polygon(gdf)` | `gdf: GeoDataFrame` | `GeoDataFrame` | Rectangular envelope polygon |
| `export_area(area, out_root)` | `area: AreaExport`, `out_root: Path` | `Path` | Write GeoJSON, manifest, bounds.txt; returns output dir |
| `load_export(out_root, layer_id, artifact="boundary")` | `out_root: Path`, `layer_id: str`, `artifact: str` | `GeoDataFrame` | Load `boundary.geojson` or `bbox.geojson` |
| `grid_path(out_root, layer_id, cell_size=120)` | `out_root: Path`, `layer_id: str`, `cell_size: int` | `Path` | Path to `grid_<size>m.geojson` |
| `load_grid(out_root, layer_id, cell_size=120)` | `out_root: Path`, `layer_id: str`, `cell_size: int` | `GeoDataFrame` | Load cached grid GeoJSON |

### `areas.registry`

| Function | Arguments | Returns | Description |
|----------|-----------|---------|-------------|
| `list_layers()` | — | `list[str]` | Registered extractor ids (`pvhm`, `dwr_gsa_pajaro`) |
| `extract(layer_id)` | `layer_id: str` | `AreaExport` | Run extractor for a layer id |

### `areas.pvhm`

| Function | Arguments | Returns | Description |
|----------|-----------|---------|-------------|
| `extract_pvhm(shapefile=None)` | `shapefile: Path \| None` | `AreaExport` | PVHM onshore active boundary (`ACTIVE_MOD = 1`) from `georef/PVHM2024.shp` |

### `areas.dwr_gsp`

| Function | Arguments | Returns | Description |
|----------|-----------|---------|-------------|
| `extract_dwr_gsa_pajaro(where=...)` | `where: str` (default: `Basin_Subbasin_Number = '3-002.01'`) | `AreaExport` | DWR GSA boundary from ArcGIS FeatureServer |

### `generate_grid`

| Function | Arguments | Returns | Description |
|----------|-----------|---------|-------------|
| `load_shape(path, layer_id, exports_root)` | `path: Path \| None`, `layer_id: str \| None`, `exports_root: Path` | `GeoDataFrame` | Load boundary from file or cached export |
| `generate_grid(shape, cell_size=120, crs=CRS_UTM)` | `shape: GeoDataFrame`, `cell_size: float`, `crs: str` | `GeoDataFrame` | Build fishnet clipped to polygon |
| `grid_summary(grid, cell_size)` | `grid: GeoDataFrame`, `cell_size: float` | `dict` | Cell count, area, envelope metadata |

### `view_areas`

| Function | Arguments | Returns | Description |
|----------|-----------|---------|-------------|
| `registry_keys()` | — | `list[str]` | Sorted viewable layer keys |
| `resolve_layers(requested)` | `requested: list[str]` | `list[str]` | Return requested or default layer list |
| `load_layer(out_root, key)` | `out_root: Path`, `key: str` | `GeoDataFrame` | Load a viewable layer by registry key |
| `save_map(path, out_root, layer_keys)` | `path: Path`, `out_root: Path`, `layer_keys: list[str]` | `None` | Save folium HTML map |
| `show_plot(out_root, layer_keys)` | `out_root: Path`, `layer_keys: list[str]` | `None` | Show matplotlib map |

---

## Registered extractors

| Layer id | Source | Boundary meaning |
|----------|--------|------------------|
| `pvhm` | `georef/PVHM2024.shp` | USGS PVHM onshore active model cells | https://www.sciencebase.gov/catalog/item/62c5c5b8d34eeb1417bafe03
| `dwr_gsa_pajaro` | [DWR GSA FeatureServer](https://gis.water.ca.gov/arcgis/rest/services/Boundaries/i03_Groundwater_Sustainability_Agencies/FeatureServer/0) | Corralitos–Pajaro Valley GSA (basin 3-002.01) |

---

## Project layout

```
areas/
  common.py          # shared export/load helpers
  pvhm.py            # PVHM extractor
  dwr_gsp.py         # DWR GSA extractor
  registry.py        # extractor registry
extract_areas.py     # CLI: extract boundaries
generate_grid.py     # CLI: build HRU grid
view_areas.py        # CLI: view layers
georef/
  PVHM2024.shp       # USGS model extent shapefile
  exports/           # cached outputs (gitignored)
```
