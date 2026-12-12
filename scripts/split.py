"""Stage split: write the list, meta and label files of one year."""

import argparse
from pathlib import Path

import yaml

from photobook.data import read_manifest, split_year


def main() -> None:
    """Parse arguments and split one year."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--outdir", type=Path, required=True)
    parser.add_argument("--params", type=Path, required=True)
    args = parser.parse_args()
    windows = yaml.safe_load(args.params.read_text()).get("window") or {}
    window = windows.get(args.year)
    if window is not None:
        window = (str(window[0]), str(window[1]))
    n = split_year(read_manifest(args.manifest), args.year, args.outdir, window)
    extent = f" from {window[0]} to {window[1]}" if window else ""
    print(f"split {args.year}: {n} photos{extent}")


if __name__ == "__main__":
    main()
