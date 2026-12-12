"""Stage quality: dHash, sharpness and exposure of every preview of one year."""

import argparse
from pathlib import Path

from photobook.data import read_list
from photobook.features import quality_table


def main() -> None:
    """Parse arguments and compute the quality table."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", type=Path, required=True)
    parser.add_argument("--previews", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    table = quality_table(read_list(args.list), args.previews)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    table.to_feather(args.out)
    print(f"quality {args.list.name}: {len(table)} photos")


if __name__ == "__main__":
    main()
