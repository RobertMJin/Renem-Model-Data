"""Zip all files that make up an ESRI shapefile into one archive."""

from __future__ import annotations

import argparse
import zipfile
from pathlib import Path

# Required + common optional shapefile sidecars
SHAPEFILE_EXTENSIONS = (
    ".shp",
    ".shx",
    ".dbf",
    ".prj",
    ".cpg",
    ".sbn",
    ".sbx",
    ".xml",
    ".qix",
    ".fix",
)


def shapefile_components(shp_path: Path) -> list[Path]:
    """Return all existing files belonging to the same shapefile."""
    shp_path = shp_path.resolve()
    if shp_path.suffix.lower() != ".shp":
        raise ValueError(f"Expected a .shp file, got: {shp_path}")

    parent = shp_path.parent
    stem = shp_path.stem
    found: list[Path] = []

    for ext in SHAPEFILE_EXTENSIONS:
        candidate = parent / f"{stem}{ext}"
        if candidate.exists():
            found.append(candidate)

    # ArcGIS metadata: <name>.shp.xml
    shp_xml = parent / f"{stem}.shp.xml"
    if shp_xml.exists() and shp_xml not in found:
        found.append(shp_xml)

    if not any(p.suffix.lower() == ".shp" for p in found):
        raise FileNotFoundError(f"Shapefile not found: {shp_path}")

    return sorted(found)


def zip_shapefile(shp_path: Path, out_zip: Path | None = None) -> Path:
    """Bundle shapefile components into a zip archive."""
    files = shapefile_components(shp_path)
    if out_zip is None:
        out_zip = shp_path.with_suffix(".zip")
    else:
        out_zip = out_zip.resolve()

    out_zip.parent.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in files:
            zf.write(path, arcname=path.name)

    return out_zip


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "shp",
        type=Path,
        help="path to the .shp file (e.g. georef/exports/dwr_gsa_pajaro/grid_120m/grid_120m.shp)",
    )
    parser.add_argument(
        "--out",
        type=Path,
        help="output .zip path (default: same name as .shp with .zip extension)",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="list component files and exit without zipping",
    )
    args = parser.parse_args()

    files = shapefile_components(args.shp)

    if args.list:
        for path in files:
            print(path)
        return

    out_zip = zip_shapefile(args.shp, args.out)
    print(f"Zipped {len(files)} files -> {out_zip}")
    for path in files:
        print(f"  {path.name}")


if __name__ == "__main__":
    main()
