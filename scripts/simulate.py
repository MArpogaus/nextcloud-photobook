"""Write a synthetic library (manifest, previews, truth.json) from a seed."""

import argparse
from pathlib import Path

from photobook import simulations


def main() -> None:
    """Parse arguments and run one generator."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generator", default="warm_taste")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--outdir", type=Path, required=True)
    args = parser.parse_args()
    getattr(simulations, args.generator)(args.outdir, seed=args.seed)


if __name__ == "__main__":
    main()
