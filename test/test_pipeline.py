"""S5: the driver through the image entry point."""

import csv
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest
import yaml
from conftest import REPO

from photobook import data

pytestmark = pytest.mark.slow


def _setup(root, library, **changes):
    """Return a function that runs the entry point on a fresh state."""
    lib, truth = library
    src = root / "src"
    src.mkdir()
    shutil.copy(REPO / "entrypoint.sh", src / "entrypoint.sh")
    shutil.copytree(REPO / "params", src / "params")
    features = yaml.safe_load((src / "params" / "features.yaml").read_text())
    features["features"].update(embedder="thumb", previews=str(lib / "previews"))
    (src / "params" / "features.yaml").write_text(yaml.safe_dump(features))
    state = root / "state"
    (state / "export").mkdir(parents=True)
    shutil.copy(lib / "manifest.tsv", state / "export" / "manifest.tsv")
    params = yaml.safe_load((REPO / "params.yaml").read_text())
    params["years"] = truth["years"]
    params["books"]["book_years"] = truth["years"][:-1]
    params["trips"] = {"away_km": 77}
    params.update(changes)
    (state / "params.yaml").write_text(yaml.safe_dump(params))
    env = {
        **os.environ,
        "PATH": f"{Path(sys.executable).parent}{os.pathsep}{os.environ['PATH']}",
        "PHOTOBOOK_SRC": str(src),
        "PHOTOBOOK_STATE": str(state),
    }

    def _run(*args: str, check: bool = True) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["sh", str(src / "entrypoint.sh"), *args],
            env=env, capture_output=True, text=True, check=check,
        )  # fmt: skip

    _run.state = state
    _run.truth = truth
    return _run


@pytest.fixture(scope="module")
def run(library, tmp_path_factory):
    """Return a function that runs the entry point on a fresh state."""
    return _setup(tmp_path_factory.mktemp("pipeline"), library)


def _edit_manifest(state, edit):
    """Apply ``edit`` to the manifest of a state, one string column each."""
    path = state / "export" / "manifest.tsv"
    table = pd.read_csv(
        path, sep="\t", header=None, names=data.MANIFEST_COLUMNS, dtype=str,
        keep_default_na=False, quoting=csv.QUOTE_NONE,
    )  # fmt: skip
    edit(table)
    table.to_csv(path, sep="\t", header=False, index=False, quoting=csv.QUOTE_NONE)


def _to_do(stdout):
    """Return the counts of photos that a run embedded or computed."""
    return [int(n) for n in re.findall(r"(\d+) to (?:embed|compute)", stdout)]


def _select(state, year):
    return [
        (state / "select" / f"{year}{name}").read_bytes()
        for name in (".txt", ".json", ".trips.txt")
    ]


def test_select_writes_manifest_ids(run):
    """Select writes at most 500 ids, all from the manifest."""
    year = run.truth["years"][-1]
    run(str(year))
    ids = (run.state / "select" / f"{year}.txt").read_text().split()
    manifest = (run.state / "export" / "manifest.tsv").read_text().splitlines()
    known = {line.split("\t")[0] for line in manifest}
    assert ids
    assert set(ids) <= known
    assert len(ids) <= 500
    trips = (run.state / "select" / f"{year}.trips.txt").read_text()
    assert trips.startswith(f"Trips of {year}: none found.")
    summary = json.loads((run.state / "select" / f"{year}.json").read_text())
    assert summary["trip_rule"]["away_km"] == 77


def test_rerun_reuses_every_row(run):
    """A second run computes no feature and gives the same select files."""
    year = run.truth["years"][-1]
    run(str(year))
    first = _select(run.state, year)
    proc = run(str(year))
    assert set(_to_do(proc.stdout)) == {0}
    assert _select(run.state, year) == first


def test_reordered_rows_keep_features(run):
    """Reordered manifest rows recompute no embedding or quality feature."""
    year = run.truth["years"][-1]
    run(str(year))
    manifest = run.state / "export" / "manifest.tsv"
    lines = manifest.read_text().splitlines(keepends=True)
    manifest.write_text("".join(reversed(lines)))
    proc = run(str(year))
    assert set(_to_do(proc.stdout)) == {0}


def test_evaluate(run):
    """The evaluate target runs every variant; the planted taste passes."""
    proc = run("evaluate")
    assert "variant moment" in proc.stdout
    assert ": pass" in proc.stdout
    assert (run.state / "evaluate" / "topk.json").exists()
    assert "variant event" in (run.state / "evaluate" / "event.txt").read_text()
    event = json.loads((run.state / "evaluate" / "event.json").read_text())
    assert event["trips"]["away_km"] == 77
    assert "without preview" in (run.state / "evaluate" / "moment.txt").read_text()


@pytest.mark.parametrize(
    ("target", "changes", "message"),
    [
        ("1999", {}, "[1999] must be in years"),
        ("select@2024", {}, "target must be"),
        ("2020", {}, "need 2 book years, have [2019]"),
        ("2024", {"k": 501}, "k must be in 1..500"),
        (
            "evaluate",
            {"assisted": {"assisted_years": [2021, 2022, 2023]}},
            "test years",
        ),
    ],
)
def test_bad_config_stops_before_any_work(library, tmp_path, target, changes, message):
    """A config that does not fit the target exits 2 before split or embed."""
    run = _setup(tmp_path, library, **changes)
    proc = run(target, check=False)
    assert proc.returncode == 2
    assert message in proc.stderr
    assert not (run.state / "split").exists()


def test_years_without_favorites_stop_the_run(library, tmp_path):
    """Book years without favorites in the manifest exit 2 before any split."""
    run = _setup(tmp_path, library)

    def edit(table):
        table["favorite"] = "f"

    _edit_manifest(run.state, edit)
    proc = run("2024", check=False)
    assert proc.returncode == 2
    assert "need 2 years with favorites, have []" in proc.stderr
    assert not (run.state / "split").exists()


def test_training_year_without_previews(library, tmp_path):
    """A training year with no preview gives an empty year; the run goes on."""
    run = _setup(tmp_path, library)
    blank = str(run.truth["years"][-3])

    def edit(table):
        table.loc[table["year"] == blank, "preview"] = ""

    _edit_manifest(run.state, edit)
    year = run.truth["years"][-1]
    run(str(year))
    assert (run.state / "select" / f"{year}.txt").read_text().split()


def test_favorites_without_previews_stop_the_run(library, tmp_path):
    """Training years whose favorites all lack previews exit 2 before any split."""
    run = _setup(tmp_path, library)
    target = str(run.truth["years"][-1])

    def edit(table):
        table.loc[table["favorite"] == "t", "preview"] = ""

    _edit_manifest(run.state, edit)
    proc = run(target, check=False)
    assert proc.returncode == 2
    assert "need 2 years with favorites, have []" in proc.stderr
    assert not (run.state / "split").exists()


@pytest.mark.parametrize("target", ["evaluate", "2021"])
def test_book_year_outside_years_stops_the_run(library, tmp_path, target):
    """A training year that is not in years exits 2 before any split."""
    years = library[1]["years"]
    run = _setup(tmp_path, library, years=years[1:], books={"book_years": years[:-1]})
    proc = run(target, check=False)
    assert proc.returncode == 2
    assert f"[{years[0]}] must be in years" in proc.stderr
    assert not (run.state / "split").exists()


@pytest.mark.parametrize(("target", "unused"), [("evaluate", -1), ("2024", 0)])
def test_only_the_years_a_target_needs_are_embedded(library, tmp_path, target, unused):
    """Evaluate skips a year that is no book year; a year run skips an old year."""
    run = _setup(tmp_path, library)
    run(target)
    names = {p.stem for p in (run.state / "embed").glob("*.npz")}
    assert str(run.truth["years"][unused]) not in names
    assert len(names) == len(run.truth["years"]) - 1


def test_planted_modules_in_the_state_do_not_run(library, tmp_path):
    """The state is writable; its yaml.py and photobook/ must not be imported."""
    run = _setup(tmp_path, library)
    marker = run.state / "planted"
    code = f"open({str(marker)!r}, 'a').close()\n"
    (run.state / "yaml.py").write_text(code)
    (run.state / "photobook").mkdir()
    (run.state / "photobook" / "__init__.py").write_text(code)
    run(str(run.truth["years"][-1]), check=False)
    assert not marker.exists()


def test_missing_target_is_a_usage_error(library, tmp_path):
    """No target exits 2 with the usage of the driver."""
    run = _setup(tmp_path, library)
    proc = run(check=False)
    assert proc.returncode == 2
    assert "usage: photobook.run" in proc.stderr
