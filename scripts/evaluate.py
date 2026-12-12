"""Stage evaluate: forward-chaining backtest of one variant."""

import argparse
import json
from pathlib import Path

import yaml

from photobook.data import load_year
from photobook.metrics import backtest, report
from photobook.trips import with_overrides


def main() -> None:
    """Parse arguments, run the backtest, then write and print its table."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--variant", required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--book_years", type=int, nargs="*", default=[])
    parser.add_argument("--assisted_years", type=int, nargs="*", default=[])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    config = yaml.safe_load(args.config.read_text())
    params = args.state / "params.yaml"
    if params.exists():
        config = with_overrides(config, yaml.safe_load(params.read_text()))
    years = {y: load_year(args.state, y) for y in sorted(set(args.book_years))}
    result = backtest(years, args.book_years, args.assisted_years, config)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    summary = {"variant": args.variant, "trips": config.get("trips"), **result}
    args.out.write_text(json.dumps(summary, indent=1))
    text = report(args.variant, result)
    args.report.write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
