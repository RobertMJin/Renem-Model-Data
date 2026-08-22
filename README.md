# Renem-Model-Data

Tools for extracting study-area boundaries, generating HRU grids, and viewing layers for the Pajaro Valley hydrologic modeling workflow. Based on the [USGS PVHM2024 data release](https://doi.org/10.5066/P9LWQX18).

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install geopandas matplotlib folium mapclassify numpy pandas shapely "laspy[lazrs]" rasterio
```

## Typical workflow

```bash
python extract_areas.py                    # cache boundaries
python generate_grid.py --layer pvhm       # build 120 m HRU grid
python generate_hrus.py --layer pvhm       # HRU centroids
python assign_crops.py --layer pvhm        # DWR crop mapping per HRU
python crop_demand.py                      # annual ETo × Kc crop demand
python crop_return.py                      # gross value + π_i opportunity return
python process_lidar.py                    # clipped DWR GSA ground elevation
python assign_elevation.py                 # average elevation per DWR GSA HRU
python extract_soils.py                    # extract SSURGO hydrologic soil groups
python assign_soils.py                     # dominant soil group per DWR GSA HRU
python calculate_cn.py                     # TR-55 CN and retention per HRU
python flow_direction.py                   # D8 flow child/parents per HRU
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

R | RICE
P | PASTURE	P | PASTURE
G | GRAIN AND HAY CROP	G | GRAIN AND HAY CROP
T | TRUCK NURSERY AND BERRY CROPS	T | TRUCK NURSERY AND BERRY CROPS
F | FIELD CROPS	F | FIELD CROPS
C | CITRUS AND SUBTROPICAL	C | CITRUS AND SUBTROPICAL
D | DECIDUOUS FRUITS AND NUTS	D | DECIDUOUS FRUITS AND NUTS
V | VINEYARD	V | VINEYARD
YP | YOUNG PERENNIAL	YP | YOUNG PERENNIAL
I | IDLE	I | IDLE
U | URBAN UNSPECIFIED	U | URBAN UNSPECIFIED
UL | URBAN LANDSCAPE	UL | URBAN LANDSCAPE
X | UNCLASSIFIED	X | UNCLASSIFIED

---

### `crop_demand.py`

Sample the 365-band 2025 daily ETo raster at every HRU centroid, sum annual ETo,
apply a broad DWR crop-class coefficient, and convert the resulting ETc depth
to a full-HRU volume:

`crop_demand_m3 = hru_area_m2 × Kc × eto_annual_mm / 1000`

```bash
python crop_demand.py

# Replace the screening coefficients with a calibrated JSON mapping
python crop_demand.py --kc-config kc_by_dwr_class.json
```

The ETo raster is 2 km while HRUs are 120 m, so annual ETo is bilinearly
interpolated at HRU polygon centroids. The default coefficients are explicitly
screening-level, constant Kc assumptions for the broad DWR classes. The cited
CIMIS leaflets define crop- and growth-stage-specific coefficients; calibrated
water-demand work should replace the defaults through `--kc-config`.

Output files are
`hru_120m_with_crop_demand_2025.{geojson,csv}` and a provenance
`summary.json`. Important fields include `eto_annual_mm`, `kc`,
`etc_annual_mm`, `crop_demand_m3`, `crop_demand_acre_ft`, and
`crop_demand_status`. ETo is retained for every covered HRU. HRUs with no crop
assignment or DWR class `X` receive `Kc = 0`, `ETc = 0`, and zero crop demand;
other crop classes without a configured Kc remain null.

Sources:
[CIMIS agronomic/grass/vegetable Kc](https://cimis-legacy.water.ca.gov/Content/PDF/21427-KcAgronomicGrassandVeg.pdf)
and
[CIMIS trees/vines Kc](https://cimis-legacy.water.ca.gov/Content/PDF/21428-KcTreesandVines.pdf).

---

### `crop_return.py`

Extrapolate 2024 Monterey County gross production values to HRUs and build the
opportunity-return / compensation benchmark π_i:

```text
gross_return_usd = hru_area_acres × gross_return_usd_per_acre
π_i = max(land_rent, gross_share × gross_usd_per_acre) × crop_area_acres
```

Defaults: `land_rent = $2,700/acre/year` (UC Davis Central Coast cost studies)
and `gross_share = 0.10`. Crop area is the dominant-crop intersection
(`crop_area_m2`) when available.

```bash
python crop_return.py
python crop_return.py --land-rent 2700 --gross-share 0.10
```

Detailed remote-sensing classes use the closest report grouping: `T-4` cole
crops, `T-18` miscellaneous vegetables, `T-19` raspberry as a bush-berry
proxy, `T-20` strawberry, and `T-30` combined lettuce and spinach. Broader DWR
classes use documented county category proxies. `crop_return_basis` records the
gross mapping; `pi_i_basis` records whether land rent or the gross-share floor
binds. Missing crop assignments and class `X` receive zero π_i.

Gross value is **production value, not profit**; π_i is the screening
compensation benchmark used by `renem_optimize.py`. Output files are
`hru_120m_with_crop_return_2024.{geojson,csv}` plus a provenance summary.
Sources: [2024 Monterey County Crop & Livestock Report](https://www.countyofmonterey.gov/home/showpublisheddocument/146824/639185832863130000);
[UC Davis strawberry cost study](https://coststudyfiles.ucdavis.edu/uploads/pub/2022/01/04/strawberrycentralcoastfinaldraft-121321.pdf);
[UC Davis iceberg lettuce cost study](https://coststudyfiles.ucdavis.edu/uploads/cs_public/52/c9/52c99335-fcc8-44fe-9ce0-6a0bd5fbe006/2017headlettuce-final_-_5-25-2017.pdf).

Both products are available as toggleable map layers. Add rainfall patterns from
a subset PRISM directory with `--rainfall-dir` (HRUs are clipped to that
rainfall extent):

```bash
python view_areas.py \
  --layers dwr_gsa_pajaro,dwr_gsa_pajaro_hru_crop_demand,dwr_gsa_pajaro_hru_crop_return \
  --rainfall-dir georef/exports/dwr_gsa_pajaro/hru_120m/subsets/11840_9545_10746_10910/prism_rainfall \
  --map georef/exports/dwr_gsa_demand_return_rainfall_map.html
```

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

# Crops, elevation, and soils as toggleable layers with merged tooltips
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

### `flow_direction.py`

Route surface flow across HRUs with the D8 algorithm. This module is fully
standalone: it reads only the elevation HRU layer
(`hru_<size>m_with_elevation.geojson`) and writes its own flow layer, without
touching crop, soil, or curve-number attributes.

The grid `row`/`col` indices form a sparse 2D matrix (`row` increases north,
`col` increases east). The routing runs in two passes:

1. **Children** — one scan over the whole matrix (`O(rows × cols)`). Each HRU
   inspects its eight neighbours and drains to the single lowest neighbour that
   is *strictly* lower than itself (steepest descent; ties favor orthogonal
   neighbours). Requiring a strictly lower child means every edge points
   downhill, so the child graph is guaranteed acyclic. An HRU whose neighbours
   are all higher or missing is a **sink** with no child.
2. **Parents** — a second pass inverts the child links so each HRU lists every
   HRU that drains into it. An HRU with no parents is a **source**.

```bash
python flow_direction.py --layer dwr_gsa_pajaro

# Route on a different elevation statistic
python flow_direction.py --elevation-field elevation_min_m

# Combine flow with elevation in one HRU tooltip
python view_areas.py \
  --layers dwr_gsa_pajaro,dwr_gsa_pajaro_hru_elevation,dwr_gsa_pajaro_hru_flow \
  --map georef/exports/dwr_gsa_flow_map.html
```

**Output**

- `hru_120m_with_flow.geojson` — HRU polygons with flow attributes only
- `hru_120m_with_flow.csv` — corresponding attribute table
- `hru_120m_with_flow.summary.json` — routing counts and settings

| Field | Meaning |
|-------|---------|
| `flow_to_hru_id` | Downstream child HRU (null for sinks) |
| `flow_dir` | D8 direction to the child (`N`, `NE`, …; null for sinks) |
| `flow_drop_m` | Elevation drop from this HRU to its child |
| `flow_from_hru_ids` | Comma-separated list of upstream parent HRU ids |
| `flow_from_count` | Number of parents draining into this HRU |
| `is_sink` | `True` when the HRU has no downstream child |
| `is_source` | `True` when no HRU drains into this one |

Duplicate `(row, col)` cells (from exploded multipolygons) are resolved by
keeping the HRU with the lowest valid elevation; the count is reported in the
summary. The child graph is verified acyclic before writing.

---

### `view_hru_subset.py`

Create a focused interactive map and dataset from a polygon defined by three or
more corner HRU IDs. HRUs are included when their centroids fall inside the
convex hull of the corner-cell centroids. Available crop, crop-demand,
crop-return (including compensation π_i), elevation, soil, CN, and flow outputs
are merged into the subset automatically. When
`<out>/prism_rainfall/rainfall_pattern_vectors.csv` exists (or
`--rainfall-dir` is set), rainfall pattern depths are joined as well.

```bash
# Current four-corner selection
python view_hru_subset.py

# Another selection
python view_hru_subset.py --hru-ids 11840,9545,10746,10910

# Explicit rainfall pattern directory
python view_hru_subset.py \
  --rainfall-dir georef/exports/dwr_gsa_pajaro/hru_120m/subsets/11840_9545_10746_10910/prism_rainfall
```

The default selection contains 161 HRUs because these four IDs do not define
the expected ~50-cell area. They span rows 53–67 and columns 60–76; the full
axis-aligned grid rectangle would contain 255 HRUs.

Outputs are written below
`hru_120m/subsets/<corner_ids>/`: `hru_subset.geojson`, `hru_subset.csv`,
`hru_subset.summary.json`, and `hru_subset_map.html`. Corner HRUs and the
selection boundary are highlighted on the map. The HTML layer control toggles
crop, annual water demand, compensation π_i, rainfall patterns (when present),
elevation, soil, CN, and flow-direction coloring. Every visual layer carries
the complete merged tooltip so HRU information remains available when other
layers are hidden. Crop and flow legends use descriptive entries
(`T-20: Strawberry`, `E (1)`) and are placed on the lower-left of the map.
ESRI D8 direction codes in the flow legend: `E=1`, `SE=2`, `S=4`, `SW=8`,
`W=16`, `NW=32`, `N=64`, `NE=128`, and `0` for sinks.

---

### `prism_rainfall.py`

Download daily PRISM AN precipitation at 800 m and build rainfall-event vectors
for an HRU subset. `--hrus` is required intentionally so a run cannot silently
fall back to all ~20,000 HRUs.

```bash
python prism_rainfall.py \
  --hrus georef/exports/dwr_gsa_pajaro/hru_120m/subsets/11840_9545_10746_10910/hru_subset.geojson
```

The defaults cover the latest five stable complete calendar years,
2021-01-01 through 2025-12-31. For every day, the value in the PRISM cell
containing each HRU centroid is stored in input `hru_id` order. A rainfall day
is one where strictly more than 2 mm occurs at 80% or more of the HRUs.
Qualifying days on consecutive calendar dates form one event, including across
month and year boundaries. Each event vector is the element-wise sum of its
daily HRU vectors. Its profile amount is the mean of that event vector across
the selected HRUs.

Important PRISM constraints:

- The web service has no bounding-box option. It returns one full-CONUS ZIP per
  date, so the default period requires 1,826 requests even for a small subset.
- The script waits at least two seconds between new requests. It checkpoints
  each sampled day and resumes from `daily_precipitation.csv`.
- A completed archive is deleted after sampling unless `--keep-archives` is
  supplied. An interrupted archive remains in `cache/` for recovery.
- A PRISM day is the 24 hours ending at 12:00 UTC on the labeled date, and
  precipitation is in millimeters.
- PRISM prohibits downloading the same file more than twice in 24 hours and
  may block excessive activity. Review and cite the
  [PRISM terms of use](https://prism.oregonstate.edu/documents/PRISM_terms_of_use.pdf).

Useful options:

| Argument | Default | Description |
|----------|---------|-------------|
| `--start-date`, `--end-date` | `2021-01-01`, `2025-12-31` | Inclusive ISO date range |
| `--rain-threshold-mm` | `2` | Strict per-HRU daily threshold |
| `--hru-fraction` | `0.8` | Required wet-HRU fraction |
| `--precip-bin-mm` | `2` | Width of event-mean precipitation levels |
| `--request-delay` | `2` | Minimum seconds between new requests |
| `--max-retries` | `2` | Retries after a failed request |
| `--keep-archives` | off | Keep full-CONUS ZIP archives |
| `--out` | `<subset dir>/prism_rainfall` | Output directory |

Outputs:

- `daily_precipitation.csv` — one date and one precipitation value per HRU;
  every row after `date` is a vector of size `number of HRUs`.
- `daily_rainfall_status.csv` — wet-HRU fraction and qualifying-day flag.
- `rainfall_event_vectors.csv` — one summed HRU vector per continuous event.
- `rainfall_events.csv` — event dates, duration, and cross-HRU statistics.
- `precipitation_levels.csv` — event-mean amount ranges and frequencies.
- `rainfall_profile_summary.txt` — concise `Precipitation Levels:
  [amount range, frequency]` output for manual profile assignment.
- `prism_rainfall.summary.json` — parameters, provenance, and HRU vector order.

PRISM service documentation:
[Gridded Dataset Downloads via Web Service](https://prism.oregonstate.edu/documents/PRISM_downloads_web_service.pdf).

---

### `rainfall_patterns.py`

Build stratified k-medoid rainfall patterns from PRISM event vectors. Use
this after `prism_rainfall.py`. See `rainfall-pattern.md` for the
scenario-reduction rationale.

Events are split by total volume into common / heavy / extreme strata
(defaults: below 80th, 80–95th, at/above 95th percentile). Within each stratum,
custom-distance k-medoids selects real historical events as patterns. Extreme
events are kept individually by default (`--extreme-clusters 0`). Optional
`--include-localized` adds intense low-coverage storms from
`daily_precipitation.csv` that are not already basin-wide events.

```bash
python rainfall_patterns.py \
  --rainfall-dir georef/exports/dwr_gsa_pajaro/hru_120m/prism_rainfall \
  --include-localized \
  --start-date 2021-01-01 \
  --end-date 2025-12-31

# Subset with separate output directory
python rainfall_patterns.py \
  --rainfall-dir georef/exports/dwr_gsa_pajaro/hru_120m/subsets/11840_9545_10746_10910/prism_rainfall \
  --include-localized \
  --start-date 2021-01-01 \
  --end-date 2025-12-31 \
  --out georef/exports/dwr_gsa_pajaro/hru_120m/subsets/11840_9545_10746_10910/prism_rainfall/patterns
```

| Argument | Default | Description |
|----------|---------|-------------|
| `--rainfall-dir` | required | Directory with `rainfall_events.csv` and `rainfall_event_vectors.csv` |
| `--common-clusters` | `4` | k-medoids in the common volume stratum |
| `--heavy-clusters` | `2` | k-medoids in the heavy volume stratum |
| `--extreme-clusters` | `0` | k-medoids in the extreme stratum; `0` keeps every extreme event |
| `--common-percentile` | `80` | Volume percentile cut below which events are common |
| `--extreme-percentile` | `95` | Volume percentile at/above which events are extreme |
| `--weight-shape` / `--weight-volume` / `--weight-duration` / `--weight-coverage` | `1,1,0.5,0.5` | Composite distance weights |
| `--include-localized` | off | Add intense low-coverage storms from daily grids |
| `--localized-threshold-mm` | `25` | Per-HRU daily threshold for localized events |
| `--localized-min-hrus` | `1` | Minimum HRUs above the localized threshold |
| `--random-state` | `0` | RNG seed for k-medoids |
| `--start-date`, `--end-date` | event span | Inclusive period used for events/year |
| `--out` | `<rainfall-dir>` | Output directory |

Outputs:

- `rainfall_patterns.csv` — profile catalog with `stratum`, `medoid_event_id`,
  `probability`, and events/year.
- `rainfall_pattern_assignment.csv` — each event mapped to a profile id.
- `rainfall_pattern_vectors.csv` — HRU vector per profile (medoid historical event).
- `rainfall_pattern_summary.txt` — concise profile frequency summary.
- `rainfall_patterns.summary.json` — provenance, validation snapshot, and parameters.

Frequency is `event_count / inclusive_period_years`, where period years are
`(end_date - start_date + 1) / 365.25`. Probability is
`event_count / total_events`.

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
| `--rainfall-dir` | `Path` | — | Optional rainfall pattern directory; adds rainfall choropleths and clips HRUs to that extent |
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
python view_areas.py --layers dwr_gsa_pajaro,dwr_gsa_pajaro_hru_cn --map georef/exports/dwr_gsa_cn_map.html
python view_areas.py --layers dwr_gsa_pajaro,dwr_gsa_pajaro_hru_flow --map georef/exports/dwr_gsa_flow_map.html
python view_areas.py --layers dwr_gsa_pajaro,dwr_gsa_pajaro_hru_crop_demand --map georef/exports/dwr_gsa_crop_demand_map.html
python view_areas.py --layers dwr_gsa_pajaro,dwr_gsa_pajaro_hru_crop_return --map georef/exports/dwr_gsa_crop_return_map.html
python view_areas.py \
  --layers dwr_gsa_pajaro,dwr_gsa_pajaro_hru_crop_demand,dwr_gsa_pajaro_hru_crop_return \
  --rainfall-dir georef/exports/dwr_gsa_pajaro/hru_120m/subsets/11840_9545_10746_10910/prism_rainfall \
  --map georef/exports/dwr_gsa_demand_return_rainfall_map.html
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
| `dwr_gsa_pajaro_hru_cn` | `dwr_gsa_pajaro/hru_120m/hru_120m_with_cn.geojson` | HRUs colored by `CN_s` |
| `dwr_gsa_pajaro_hru_flow` | `dwr_gsa_pajaro/hru_120m/hru_120m_with_flow.geojson` | HRUs colored by D8 flow direction |
| `dwr_gsa_pajaro_hru_crop_demand` | `dwr_gsa_pajaro/hru_120m/hru_120m_with_crop_demand_2025.geojson` | HRUs colored by annual crop demand (acre-ft) |
| `dwr_gsa_pajaro_hru_crop_return` | `dwr_gsa_pajaro/hru_120m/hru_120m_with_crop_return_2024.geojson` | HRUs colored by compensation π_i (USD/year) |

With `--rainfall-dir`, expected annual rainfall and each amount profile (when
there are at most 20 profiles) are added as toggleable choropleths on the same
HRU geometries.

Interactive maps include an expanded layer control. Requested HRU modules are
independently toggleable and drawn in the order given to `--layers`. With one
HRU module, its tooltip contains only that module's information. With multiple
modules, their attributes are merged onto every requested HRU visual layer, so
the currently topmost visible layer always exposes the complete information.
This deliberately keeps all requested tooltip information available instead
of injecting custom JavaScript to recalculate fields after every toggle.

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



# Future Granular Version

% of HRU with crops * return per crop * total area
vs

# Current
total area of HRU  * return per crop

# Rainfall Data:
Over a day, if the rainfall is over x number (assume 2mm+) for now, identify that as a rainfall event. Then for each year, count the number of rainfall events and total precipitation volume per HRU for each rainfall event

Maybe utilize NASA LIS Framework or LDT framework later for finer resolution (100m-800m)

Sum over multiple days if consecutive rainfall -> define rainfall event as less than x% of HRUs with rainfall more than 0.02mm
Each rainfall profile would be the center of the cluster
-> naively: count # of times the rainfall occurs in a year/total number of years

set CN gap to be infeasible for those that cannot be converted to inflitration lands -> all calibratible ok, all non calibratable no


Data Science: Determine which characteristics drive z to be higher/lower based on the normal gurobi model
Preferred rainfall scenarios: stratified custom-distance k-medoids
(`rainfall_patterns.py`; see rainfall-pattern.md).

Include urban demand for water cost as well as non-crop fields – find source

1. Data
Daily PRISM precipitation (2021–2025) at 161 HRU centroids in the study subset.

2. Event definition
A “wet day” is when ≥80% of HRUs get >2 mm. Consecutive wet days form one rainfall event. That gave 102 events. Each event is an HRU vector of total storm rainfall (mm).

3. Severity strata (so extremes aren’t lost)
Events ranked by total volume across HRUs:

Common — below 80th percentile (~81 events) → clustered into 4 patterns
Heavy — 80th–95th (~15 events) → 2 patterns
Extreme — at/above 95th (~6 events) → kept all 6 as separate scenarios
4. Clustering method
Within each stratum (except extremes kept individually), k-medoids with a custom distance that mixes:

spatial footprint (where rain fell)
log-transformed storm volume (how much)
duration
spatial coverage
Medoid = an actual observed storm, not a mean of several storms.