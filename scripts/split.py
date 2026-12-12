"""Stage split: write the list, meta and label files of one year."""

import argparse
from pathlib import Path

from photobook.data import read_manifest, split_year


def main() -> None:
    """Parse arguments and split one year."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--outdir", type=Path, required=True)
    args = parser.parse_args()
    n = split_year(read_manifest(args.manifest), args.year, args.outdir)
    print(f"split {args.year}: {n} photos")


if __name__ == "__main__":
    main()
