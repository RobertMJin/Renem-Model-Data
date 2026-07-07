"""Extract DWR groundwater management boundaries from ArcGIS.

Pajaro Valley submitted a GSP Alternative, so it does not appear in the
i03_Groundwater_Sustainability_Plan_Areas layer. We use the GSA boundary
for CORRALITOS - PAJARO VALLEY (basin 3-002.01) instead.
"""

from urllib.parse import quote

import geopandas as gpd

from areas.common import AreaExport, bbox_polygon

GSA_FEATURE_URL = (
    "https://gis.water.ca.gov/arcgis/rest/services/Boundaries/"
    "i03_Groundwater_Sustainability_Agencies/FeatureServer/0"
)
GSP_FEATURE_URL = (
    "https://gis.water.ca.gov/arcgis/rest/services/Boundaries/"
    "i03_Groundwater_Sustainability_Plan_Areas/FeatureServer/0"
)

DEFAULT_GSA_WHERE = "Basin_Subbasin_Number = '3-002.01'"


def _query_url(base_url: str, where: str) -> str:
    params = f"where={quote(where)}&outFields=*&outSR=4326&f=geojson"
    return f"{base_url}/query?{params}"


def extract_dwr_gsa_pajaro(where: str = DEFAULT_GSA_WHERE) -> AreaExport:
    gdf = gpd.read_file(_query_url(GSA_FEATURE_URL, where))
    if gdf.empty:
        raise ValueError(f"No GSA features matched query: {where!r}")

    return AreaExport(
        layer_id="dwr_gsa_pajaro",
        name="DWR GSA - Corralitos Pajaro Valley",
        boundary=gdf,
        bbox=bbox_polygon(gdf),
        metadata={
            "source": GSA_FEATURE_URL,
            "where": where,
            "basin_subbasin_number": "3-002.01",
            "note": (
                "Pajaro Valley uses a GSP Alternative and is not in "
                "i03_Groundwater_Sustainability_Plan_Areas; this is the "
                "exclusive GSA boundary for PV Water."
            ),
            "gsp_areas_service": GSP_FEATURE_URL,
            "feature_count": len(gdf),
        },
    )
