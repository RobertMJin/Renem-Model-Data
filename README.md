# Renem-Model-Data

Tools for extracting study-area boundaries, generating HRU grids, and viewing layers for the Pajaro Valley hydrologic modeling workflow. Based on the [USGS PVHM2024 data release](https://doi.org/10.5066/P9LWQX18).

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install geopandas matplotlib folium mapclassify numpy shapely "laspy[lazrs]" rasterio
```

## Typical workflow

```bash
python extract_areas.py                    # cache boundaries
python generate_grid.py --layer pvhm       # build 120 m HRU grid
python generate_hrus.py --layer pvhm       # HRU centroids
python assign_crops.py --layer pvhm        # DWR crop mapping per HRU
python process_lidar.py                    # clipped DWR GSA ground elevation
python assign_elevation.py                 # average elevation per DWR GSA HRU
python extract_soils.py                    # extract SSURGO hydrologic soil groups
python assign_soils.py                     # dominant soil group per DWR GSA HRU
python calculate_cn.py                     # TR-55 CN and retention per HRU
python view_areas.py --map                 # interactive HTML map
```

---

## Command-line scripts

### `extract_areas.py`

Extract and cache study-area boundaries from registered sources.
Source: https://www.sciencebase.gov/catalog/item/62c5c5b8d34eeb1417bafe03


# Check to make sure resulting graph is acyclic from elevation data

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

Grid is built in **EPSG:3310** (meters) and exported as WGS84 GeoJSON.

---

### `generate_hrus.py`

Convert a grid into HRUs with centroid coordinates.

```bash
python generate_hrus.py [OPTIONS]
```-

| Argument | Type | Default | Description |
|----------|------|---------|-------------|
| `--layer` | `str` | `pvhm` | Cached export layer id |
| `--grid` | `Path` | — | Path to grid GeoJSON/shapefile |
| `--cell-size` | `int` | `120` | Cell size when using `--layer` |
| `--exports` | `Path` | `georef/exports` | Root directory for cached exports |
| `--out` | `Path` | `.../<layer>/hru_<size>m/hru_<size>m` | Output stem (no extension) |

**Output per layer** (`georef/exports/<layer>/hru_<size>m/`):

- `hru_120m.csv` — `hru_id`, `centroid_x`, `centroid_y` (EPSG:3310), `centroid_lon`, `centroid_lat`
- `hru_120m.geojson` — HRU polygons + attributes

---

### `assign_crops.py`

Pull [DWR Statewide Crop Mapping](https://data.ca.gov/dataset/statewide-crop-mapping) land use and assign a dominant crop to each HRU by intersection area.

```bash
python assign_crops.py [OPTIONS]
```

| Argument | Type | Default | Description |
|----------|------|---------|-------------|
| `--layer` | `str` | `dwr_gsa_pajaro` | HRU export layer id |
| `--cell-size` | `int` | `120` | HRU cell size |
| `--year` | `int` | `2023` | Water year (WY2023 supported) |
| `--exports` | `Path` | `georef/exports` | Root directory for cached exports |
| `--crops` | `Path` | — | Use cached crop GeoJSON instead of downloading |
| `--out` | `Path` | `.../hru_<size>m_with_crops_<year>` | Output stem (no extension) |

**Examples**

```bash
python assign_crops.py --layer dwr_gsa_pajaro
python assign_crops.py --layer pvhm --year 2023
python assign_crops.py --layer dwr_gsa_pajaro --crops georef/exports/dwr_gsa_pajaro/crops_2023/crops_2023.geojson
```

**Output**

- `crops_<year>/crops_<year>.geojson` — cached crop polygons for the HRU extent
- `hru_<size>m_with_crops_<year>.csv` — HRU table with crop attributes
- `hru_<size>m_with_crops_<year>.geojson` — HRU polygons with crop attributes

**Crop fields added per HRU**

| Column | Description |
|--------|-------------|
| `crop_label` | Dominant land use (`CLASS1-SUBCLASS1`, e.g. `T-20`) |
| `crop_class1`, `crop_subclass1` | DWR legend codes |
| `crop_symb_class` | DWR symbol class (`T`=truck/nursery/berry, `G`=grain/hay, etc.) |
| `crop_area_m2` | Intersection area with dominant crop polygon |
| `crop_frac` | Fraction of HRU covered by dominant crop |
| `crop_water_year` | Water year of source data |

Crop codes follow the [DWR Standard Land Use Legend](https://data.ca.gov/dataset/statewide-crop-mapping);
the DWR-to-TR-55 crosswalk used by this project is documented under
`calculate_cn.py` below.

---

### `process_lidar.py`

Build a ground-elevation raster from local LAZ files and clip it to a study
area. Overlapping tiles are combined by averaging all class-2 ground points
within each output pixel.

```bash
python process_lidar.py [OPTIONS]
```

| Argument | Type | Default | Description |
|----------|------|---------|-------------|
| `--input` | `Path` | `georef/lidar` | Directory containing local `.laz` files |
| `--layer` | `str` | `dwr_gsa_pajaro` | Cached boundary used for clipping |
| `--resolution` | `float` | `10` | Output pixel size in meters |
| `--ground-class` | `int` | `2` | LAS classification used for terrain |
| `--z-unit` | choice | `auto` | Source elevation units (`auto`, `meters`, `feet`, `us-ft`) |
| `--out` | `Path` | `georef/exports/<layer>/elevation` | Output directory |
| `--dry-run` | flag | — | Report intersecting files without reading point data |

**Examples**

```bash
# Place selected LAZ files in georef/lidar, then inspect them
python process_lidar.py --dry-run

# Generate the clipped 10 m DWR GSA terrain raster and map
python process_lidar.py

# Generate a coarser 30 m product
python process_lidar.py --resolution 30
```

**Output**

- `ground_elevation_10m.tif` — mean class-2 ground elevation in meters,
  clipped to the DWR GSA polygon (EPSG:3310)
- `ground_point_count_10m.tif` — number of source ground points per pixel;
  values greater than the normal density help identify overlapping tiles
- `ground_elevation_10m.png` — rendered terrain overlay
- `elevation_map.html` — interactive elevation map with DWR GSA boundary
- `summary.json` — input files, processing settings, and elevation statistics

The older Central Coast files store State Plane coordinates and elevations in
US survey feet. The script recognizes `_Z3_` and `_Z4_` filenames, applies
EPSG:2227/EPSG:2228, and converts elevation to meters.

---

### `assign_elevation.py`

Average the processed elevation raster within each HRU. The calculation gives
equal weight to each covered 10 m raster cell, avoiding bias from overlapping
tiles or varying lidar point density.

```bash
python assign_elevation.py [OPTIONS]
```

Elevation is assigned only to base HRUs from `generate_hrus.py`. Crop attributes
are never mixed in; include both layers separately in `view_areas.py` when needed.

```bash
# Assign elevation statistics to DWR GSA HRUs
python assign_elevation.py --layer dwr_gsa_pajaro

# Elevation map
python view_areas.py \
  --layers dwr_gsa_pajaro,dwr_gsa_pajaro_hru_elevation \
  --map georef/exports/dwr_gsa_map.html

# Both crop and elevation as independent layers
python view_areas.py \
  --layers dwr_gsa_pajaro,dwr_gsa_pajaro_hru_crops,dwr_gsa_pajaro_hru_elevation \
  --map georef/exports/areas_map.html
```

**Output**

- `hru_120m_with_elevation.geojson` — HRU polygons with elevation attributes only
- `hru_120m_with_elevation.csv` — corresponding attribute table
- `hru_120m_with_elevation.summary.json` — coverage and elevation summary

Fields added are `elevation_mean_m`, `elevation_min_m`,
`elevation_max_m`, `elevation_pixel_count`, and `elevation_coverage`.

---

### `extract_soils.py`

Extract hydrologic soil groups from a Web Soil Survey SSURGO AOI export. The
script joins `spatial/soilmu_a_aoi.shp` to the thematic rating table by
`MUKEY`, clips polygons to the study boundary, and caches a standalone soil
layer.

```bash
python extract_soils.py \
  --source georef/soils/wss_aoi_2026-07-14_19-39-48 \
  --layer dwr_gsa_pajaro
```

**Output**

- `soils/hydrologic_soil_groups.geojson` — clipped polygons with `hydgrp`,
  `mukey`, `musym`, `areasymbol`, and source thematic color
- `soils/hydrologic_soil_groups.summary.json` — extraction metadata and counts

---

### `assign_soils.py`

Overlay extracted soils with base HRUs. Intersections are summed by hydrologic
group within each HRU, and the group occupying the largest area is assigned.

```bash
python assign_soils.py --layer dwr_gsa_pajaro

# Soil-only map
python view_areas.py \
  --layers dwr_gsa_pajaro,dwr_gsa_pajaro_hru_soils \
  --map georef/exports/dwr_gsa_soils_map.html

# Crops, elevation, and soils in one topmost HRU tooltip
python view_areas.py \
  --layers dwr_gsa_pajaro,dwr_gsa_pajaro_hru_crops,dwr_gsa_pajaro_hru_elevation,dwr_gsa_pajaro_hru_soils \
  --map georef/exports/areas_map.html
```

**Output**

- `hru_120m_with_soils.geojson` — HRUs with soil attributes only
- `hru_120m_with_soils.csv` — corresponding attribute table
- `hru_120m_with_soils.summary.json` — assignment and coverage summary

Fields added are `hydgrp`, `soil_area_m2`, `soil_frac`,
`soil_coverage_m2`, `soil_coverage_frac`, and `soil_group_count`.

---

### `calculate_cn.py`

Join the independently generated crop and soil HRU layers and calculate
TR-55 curve number and maximum retention. The source table is the
[HEC-HMS reproduction of SCS TR-55 tables 2-2a through 2-2d](https://www.hec.usace.army.mil/confluence/hmsdocs/hmstrm/cn-tables).

TR-55 does not publish an official crosswalk from DWR crop codes. This module
uses the following explicit representative-cover assumptions under average
antecedent runoff condition (ARC II, `Ia = 0.2S`):

| DWR code | DWR land use | Representative TR-55 cover | Table |
|----------|--------------|----------------------------|-------|
| `R` | Rice | Row crops; straight row; good condition (proxy) | 2-2b |
| `P` | Pasture | Pasture, grassland, or range; fair condition | 2-2c |
| `G` | Grain and hay crops | Small grain; straight row; good condition | 2-2b |
| `T` | Truck, nursery, and berry crops | Row crops; straight row; good condition | 2-2b |
| `F` | Field crops | Row crops; straight row; good condition | 2-2b |
| `C` | Citrus and subtropical | Woods-grass (orchard/tree farm); good condition | 2-2c |
| `D` | Deciduous fruits and nuts | Woods-grass (orchard/tree farm); good condition | 2-2c |
| `V` | Vineyard | Woods-grass (orchard/tree farm); good condition | 2-2c |
| `YP` | Young perennial | Woods-grass (orchard/tree farm); good condition | 2-2c |
| `I` | Idle | Fallow; crop residue cover; good condition | 2-2b |
| `U` | Urban unspecified | Residential, 1/4-acre lots, 38% impervious (proxy) | 2-2a |
| `UL` | Urban landscape | Open space; >75% grass cover; good condition | 2-2a |
| `X` | Unclassified | Unmapped; CN is left empty | — |

The exact HSG A/B/C/D values are stored in `TR55_COVERS` in
`calculate_cn.py` and copied into each output summary. Because `U`, `R`, and
several broad agricultural DWR classes do not carry the treatment, condition,
or imperviousness required by TR-55, their rows are modeling defaults rather
than uniquely determined conversions.

```bash
python calculate_cn.py --layer dwr_gsa_pajaro

# Robustness cases requested for an infiltration pool
python calculate_cn.py --cn-l-reduction 2
python calculate_cn.py --cn-l-reduction 10

# Use the first (drained) component of dual SSURGO groups such as C/D
python calculate_cn.py --dual-hsg drained

# Require every HRU to have both a mapped crop and a rated soil
python calculate_cn.py --strict
```

By default, dual hydrologic groups use the second, undrained group (for example,
`C/D` becomes `D`). Missing crops, `X`, and unrated soils remain null and are
reported in `cn_status`; `--strict` converts these cases to an error.

**Output**

- `hru_120m_with_cn.geojson` — crop HRU polygons with soil and CN attributes
- `hru_120m_with_cn.csv` — corresponding attribute table
- `hru_120m_with_cn.summary.json` — formulas, status counts, and full crosswalk

| Field | Meaning |
|-------|---------|
| `CN_s` | Curve number without infiltration facility |
| `S_s_inch` | `1000 / CN_s - 10` |
| `CN_l` | Infiltration-pool curve number; `CN_s - 5` by default |
| `S_l_inch` | `1000 / CN_l - 10`; checked to be greater than `S_s_inch` |
| `cn_cover`, `cn_source_table` | Applied TR-55 cover assumption and source table |
| `cn_hsg` | Resolved A/B/C/D hydrologic soil group |
| `cn_status` | Calculation, missing-input, or unmapped status |

---

### `view_areas.py`

View one or more cached area boundaries and grids on a map.

```bash
python view_areas.py [OPTIONS]
```

| Argument | Type | Default | Description |
|----------|------|---------|-------------|
| `--layers` | comma-separated `str` | `dwr_gsa_pajaro,dwr_gsa_pajaro_hru_crops` | Viewable layer keys (see table below) |
| `--out` | `Path` | `georef/exports` | Directory with cached exports |
| `--crop-year` | `int` | `2023` | Water year for HRU crop layers |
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
python view_areas.py --layers dwr_gsa_pajaro,dwr_gsa_pajaro_hru_crops --map
python view_areas.py --layers dwr_gsa_pajaro,dwr_gsa_pajaro_hru_elevation --map georef/exports/dwr_gsa_map.html
python view_areas.py --layers dwr_gsa_pajaro,dwr_gsa_pajaro_hru_soils --map georef/exports/dwr_gsa_soils_map.html
python view_areas.py --layers pvhm,dwr_gsa_pajaro_hru_crops --map --crop-year 2023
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
| `dwr_gsa_pajaro_grid` | `dwr_gsa_pajaro/grid_120m/grid_120m.geojson` | 120 m grid on GSA boundary |
| `pvhm_hru_crops` | `pvhm/hru_120m/hru_120m_with_crops_<year>.geojson` | HRUs colored by dominant crop |
| `dwr_gsa_pajaro_hru_crops` | `dwr_gsa_pajaro/hru_120m/hru_120m_with_crops_<year>.geojson` | HRUs colored by dominant crop |
| `dwr_gsa_pajaro_hru_elevation` | `dwr_gsa_pajaro/hru_120m/hru_120m_with_elevation.geojson` | HRUs colored by mean ground elevation |
| `dwr_gsa_pajaro_hru_soils` | `dwr_gsa_pajaro/hru_120m/hru_120m_with_soils.geojson` | HRUs colored by hydrologic soil group |

Layers are drawn in the order given to `--layers`. Put grid or HRU attribute
layers last to render on top. When multiple HRU modules for the same area are
requested (for example crops, elevation, and soils), their attributes are merged after
loading and the **topmost** HRU layer shows the combined tooltip/popup summary.

---

## Python API

### `areas.common`

| Function / constant | Arguments | Returns | Description |
|---------------------|-----------|---------|-------------|
| `CRS_UTM` | — | `"EPSG:3310"` | California Albers |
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
