"""Extract PVHM model domain boundaries from local georef shapefile."""

from pathlib import Path

import geopandas as gpd

from areas.common import AreaExport, bbox_polygon

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SHAPEFILE = ROOT / "georef" / "PVHM2024.shp"

MODELGEOREF_CORNERS = {
    "upper_left": {"lat": 36.885699, "lon": -122.107332, "easting": 579546.298, "northing": 4082564.419},
    "upper_right": {"lat": 37.110744, "lon": -121.792905, "easting": 607248.777, "northing": 4107839.360},
    "lower_right": {"lat": 36.857869, "lon": -121.513379, "easting": 604821.240, "northing": 4054861.940},
    "lower_left": {"lat": 36.633548, "lon": -121.827543, "easting": 632523.719, "northing": 4080136.882},
}


def extract_pvhm(shapefile: Path | None = None) -> AreaExport:
    path = shapefile or DEFAULT_SHAPEFILE
    if not path.exists():
        raise FileNotFoundError(f"PVHM shapefile not found: {path}")

    grid = gpd.read_file(path)
    active = grid[grid["ACTIVE_MOD"] == 1]
    full = grid.dissolve()

    return AreaExport(
        layer_id="pvhm",
        name="PVHM model extent",
        boundary=active,
        bbox=bbox_polygon(full),
        metadata={
            "source": str(path),
            "data_release": "https://doi.org/10.5066/P9LWQX18",
            "notes": {
                "boundary": "Active onshore model cells only (ACTIVE_MOD = 1).",
                "bbox": "Full rectangular MODFLOW grid including inactive padding.",
            },
            "modelgeoref_corners": MODELGEOREF_CORNERS,
            "active_field": "ACTIVE_MOD",
        },
    )
