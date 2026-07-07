"""Extract and cache study area boundaries from registered sources."""

import argparse
from pathlib import Path

from areas.common import export_area
from areas.registry import extract, list_layers

ROOT = Path(__file__).resolve().parent
DEFAULT_OUT = ROOT / "georef" / "exports"


def main() -> None:
    available = list_layers()
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog=f"Available layers: {', '.join(available)}",
    )
    parser.add_argument(
        "layers",
        nargs="*",
        metavar="LAYER",
        help="layer id(s) to extract (default: all)",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT,
        help=f"output root directory (default: {DEFAULT_OUT})",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="list available layer ids and exit",
    )
    args = parser.parse_args()

    if args.list:
        for layer_id in available:
            print(layer_id)
        return

    selected = args.layers or available
    unknown = [layer for layer in selected if layer not in available]
    if unknown:
        parser.error(f"unknown layer(s): {', '.join(unknown)}")

    args.out.mkdir(parents=True, exist_ok=True)

    for layer_id in selected:
        print(f"Extracting {layer_id}...")
        area = extract(layer_id)
        out_dir = export_area(area, args.out)
        print(f"  -> {out_dir}")

    print()
    print("Done. View with:")
    print(f"  python view_areas.py --layers {','.join(selected)} --map")


if __name__ == "__main__":
    main()
