"""Stage select: suggest photos of one year with the chosen variant."""

import argparse
import json
from pathlib import Path

import yaml

from photobook.data import load_year
from photobook.models import suggest, training_years
from photobook.trips import table, with_overrides


def main() -> None:
    """Parse arguments, rank the year and write the suggestions."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--variant", required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--k", type=int, default=0)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--book_years", type=int, nargs="*", default=[])
    parser.add_argument("--outdir", type=Path, required=True)
    args = parser.parse_args()
    config = yaml.safe_load(args.config.read_text())
    params = args.state / "params.yaml"
    if params.exists():
        config = with_overrides(config, yaml.safe_load(params.read_text()))
    names = training_years(args.year, args.book_years, config["train"]["n_years"])
    years = {y: load_year(args.state, y) for y in {args.year, *names}}
    ids, summary = suggest(years, args.year, args.book_years, config, args.k)
    args.outdir.mkdir(parents=True, exist_ok=True)
    (args.outdir / f"{args.year}.txt").write_text("".join(f"{i}\n" for i in ids))
    summary = {"variant": args.variant, **summary}
    (args.outdir / f"{args.year}.json").write_text(json.dumps(summary, indent=1))
    trips = table(args.year, summary["trips"], summary["outside_trips"])
    (args.outdir / f"{args.year}.trips.txt").write_text(trips + "\n")
    print(
        f"select {args.year}: {summary['selected']} of {summary['ranked']} photos, "
        f"{summary['kept_favorites']} favorites kept, "
        f"{len(summary['missing'])} without preview, "
        f"{len(summary['trips'])} trips"
    )


if __name__ == "__main__":
    main()
