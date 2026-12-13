"""S5: the driver through the image entry point."""

import csv
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml
from conftest import REPO, variant

from photosieve import data, features, trips
from photosieve import run as driver
from photosieve.copies import COLUMNS

pytestmark = pytest.mark.slow


def _setup(root, library, **changes):
    """Return a function that runs the entry point on a fresh state."""
    lib, truth = library
    src = root / "src"
    src.mkdir()
    shutil.copy(REPO / "entrypoint.sh", src / "entrypoint.sh")
    shutil.copytree(REPO / "params", src / "params")
    conf = yaml.safe_load((src / "params" / "features.yaml").read_text())
    conf["features"].update(embedder="thumb", previews=str(lib / "previews"))
    (src / "params" / "features.yaml").write_text(yaml.safe_dump(conf))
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
        "PHOTOSIEVE_SRC": str(src),
        "PHOTOSIEVE_STATE": str(state),
    }

    def _run(*args: str, check: bool = True) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["sh", str(src / "entrypoint.sh"), *args],
            env=env, capture_output=True, text=True, check=check,
        )  # fmt: skip

    _run.src = src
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


def _counts(stdout, step, year):
    """Return the reused and the to-do count that a run printed for one step."""
    found = re.search(rf"{step} {year}: (\d+) reused, (\d+) to ", stdout)
    return int(found[1]), int(found[2])


def _select(state, year):
    return [
        (state / "select" / f"{year}{name}").read_bytes()
        for name in (".txt", ".json", ".trips.txt", ".photos.tsv")
    ]


def test_select_writes_manifest_ids(run):
    """Select writes at most 500 ids, all from the manifest."""
    year = run.truth["years"][-1]
    run(str(year))
    text = (run.state / "select" / f"{year}.txt").read_text()
    ids = text.split()
    assert text == "".join(f"{i}\n" for i in ids)
    manifest = (run.state / "export" / "manifest.tsv").read_text().splitlines()
    known = {line.split("\t")[0] for line in manifest}
    assert ids
    assert set(ids) <= known
    assert len(ids) <= 500
    trips = (run.state / "select" / f"{year}.trips.txt").read_text()
    assert trips.startswith(f"Trips of {year}: none found.")
    summary = json.loads((run.state / "select" / f"{year}.json").read_text())
    assert summary["trip_rule"]["away_km"] == 77


def test_select_writes_the_transparency_files(run):
    """Every picked id is in the shown file; the photos file holds the year."""
    year = run.truth["years"][-1]
    run(str(year))
    out = run.state / "select"
    ids = (out / f"{year}.txt").read_text().split()
    shown = pd.read_csv(out / f"{year}.shown.tsv", sep="\t")
    photos = pd.read_csv(out / f"{year}.photos.tsv", sep="\t")
    assert shown["fileid"].astype(str).tolist() == ids
    target = data.load_year(run.state, year)
    assert sorted(photos["fileid"]) == sorted([*target.fileid, *target.missing])
    picked = photos[photos["slot"] != "empty"]
    assert sorted(picked["fileid"].astype(str)) == sorted(ids)


def test_photos_file_holds_the_true_events(trip_library, tmp_path):
    """The event column of the photos file is the event of each photo."""
    run = _setup(tmp_path, trip_library, variant="event", k=40)
    year = run.truth["years"][-1]
    run(str(year))
    photos = pd.read_csv(run.state / "select" / f"{year}.photos.tsv", sep="\t")
    target = data.load_year(run.state, year)
    config = trips.with_overrides(variant("event"), {"trips": {"away_km": 77}})
    rule = trips.TripRule.from_config(config)
    want = trips.events(target.meta, trips.detect(target.meta, rule))
    assert want.max() > 0
    got = photos.set_index("fileid").loc[target.fileid, "event"]
    np.testing.assert_array_equal(got, want)


def test_rerun_reuses_every_row(run):
    """A second run computes no feature and gives the same select files."""
    year = run.truth["years"][-1]
    run(str(year))
    first = _select(run.state, year)
    shown = (run.state / "select" / f"{year}.shown.tsv").read_bytes()
    proc = run(str(year))
    assert set(_to_do(proc.stdout)) == {0}
    assert _select(run.state, year) == first
    assert (run.state / "select" / f"{year}.shown.tsv").read_bytes() == shown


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


def test_k_reaches_select(library, tmp_path):
    """The k of the params file is the number of ids that select writes."""
    run = _setup(tmp_path, library, k=20)
    year = run.truth["years"][-1]
    run(str(year))
    assert len((run.state / "select" / f"{year}.txt").read_text().split()) == 20


def test_assisted_years_reach_the_backtest(library, tmp_path):
    """An assisted year is not a test year of the evaluate run."""
    years = library[1]["years"]
    run = _setup(tmp_path, library, assisted={"assisted_years": [years[3]]})
    run("evaluate")
    out = json.loads((run.state / "evaluate" / "moment.json").read_text())
    assert out["test_years"] == [y for y in years[:-1] if y != years[3]]


@pytest.mark.parametrize(
    ("target", "changes", "message"),
    [
        ("1999", {}, "[1999] must be in years"),
        ("select@2024", {}, "target must be"),
        ("20245", {}, "target must be"),
        ("٢٠٢٤", {}, "target must be"),
        ("2024", {"variant": "../x"}, "bad variant name '../x'"),
        ("evaluate", {"variants": ["moment", "../x"]}, "bad variant name '../x'"),
        ("2024", {"variant": "moment/../x"}, "bad variant name 'moment/../x'"),
        ("2024", {"variant": "moment\n"}, "bad variant name 'moment\\n'"),
        ("2024", {"variant": "moment x"}, "bad variant name 'moment x'"),
        ("2024", {"variant": ""}, "bad variant name ''"),
        ("2024", {"variant": "A"}, "bad variant name 'A'"),
        ("2024", {"variant": "a.b"}, "bad variant name 'a.b'"),
        ("2024", {"variant": "."}, "bad variant name '.'"),
        ("2020", {}, "need 2 book years, have [2019]"),
        ("2024", {"k": 501}, "k must be in 1..500"),
        (
            "evaluate",
            {"assisted": {"assisted_years": [2020, 2021, 2022, 2023]}},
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


def test_variant_name_with_dash_and_digits_runs(library, tmp_path):
    """A variant named a-b_2 is accepted and ranks."""
    run = _setup(tmp_path, library, variant="a-b_2")
    shutil.copy(run.src / "params" / "moment.yaml", run.src / "params" / "a-b_2.yaml")
    year = run.truth["years"][-1]
    run(str(year))
    assert (run.state / "select" / f"{year}.txt").read_text().split()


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
    """The state is writable; its yaml.py and photosieve/ must not be imported."""
    run = _setup(tmp_path, library)
    marker = run.state / "planted"
    code = f"open({str(marker)!r}, 'a').close()\n"
    (run.state / "yaml.py").write_text(code)
    (run.state / "photosieve").mkdir()
    (run.state / "photosieve" / "__init__.py").write_text(code)
    proc = run(str(run.truth["years"][-1]), check=False)
    assert proc.returncode == 0
    assert not marker.exists()


def test_missing_target_is_a_usage_error(library, tmp_path):
    """No target exits 2 with the usage of the driver."""
    run = _setup(tmp_path, library)
    proc = run(check=False)
    assert proc.returncode == 2
    assert "usage: photosieve.run" in proc.stderr


def _with_window(state, year, window):
    path = state / "params.yaml"
    params = yaml.safe_load(path.read_text())
    params["window"] = {year: window} if window else {}
    path.write_text(yaml.safe_dump(params))


def test_window_run_then_full_run(library, tmp_path):
    """A window cuts select and the to-do; the cache keeps the whole year."""
    lib, truth = library
    year = truth["years"][-1]
    manifest = data.read_manifest(lib / "manifest.tsv")
    rows = data.year_rows(manifest, year)
    days = sorted(rows["datetaken"].dt.strftime("%Y-%m-%d").unique())
    window = [days[20], days[30]]
    inside = data.year_rows(manifest, year, tuple(window))
    run = _setup(tmp_path, library, window={year: window})
    n_all, n_in = len(rows), len(inside)
    cut = (rows["preview"] != "").sum(), (inside["preview"] != "").sum()
    previews = rows.loc[rows["preview"] != "", "fileid"].tolist()
    assert 0 < n_in < n_all
    assert 0 < cut[1] < cut[0]

    def cached():
        with np.load(run.state / "embed" / f"{year}.npz") as npz:
            embedded = npz["fileid"].tolist()
        saved = pd.read_feather(run.state / "quality" / f"{year}.feather")
        return set(embedded), set(saved["fileid"])

    out = run(str(year)).stdout
    assert f"split {year}: {n_in} photos from {window[0]} to {window[1]}\n" in out
    assert _counts(out, "embed", year) == (0, cut[1])
    assert _counts(out, "quality", year) == (0, cut[1])
    ids = (run.state / "select" / f"{year}.txt").read_text().split()
    assert ids
    assert {int(i) for i in ids} <= set(inside["fileid"])
    windowed = _select(run.state, year)

    _with_window(run.state, year, None)
    out = run(str(year)).stdout
    assert f"split {year}: {n_all} photos\n" in out
    assert _counts(out, "embed", year) == (cut[1], cut[0] - cut[1])
    assert _counts(out, "quality", year) == (cut[1], cut[0] - cut[1])
    assert sum(_to_do(out)) == 2 * (cut[0] - cut[1])
    assert cached() == (set(previews),) * 2

    _with_window(run.state, year, window)
    out = run(str(year)).stdout
    assert _counts(out, "embed", year) == (cut[0], 0)
    assert _counts(out, "quality", year) == (cut[0], 0)
    assert cached() == (set(previews),) * 2
    assert _select(run.state, year) == windowed


def test_empty_window_runs_like_no_window(library, tmp_path):
    """A window key without entries is the same as no window."""
    run = _setup(tmp_path, library, window=None)
    year = run.truth["years"][-1]
    run(str(year))
    assert (run.state / "select" / f"{year}.txt").read_text().split()


def test_two_used_years_build_the_embedder_once(library, tmp_path, monkeypatch):
    """The embedder is built once for all years of a run, as the factory caches."""
    run = _setup(tmp_path, library)
    built = []

    def make(*args):
        built.append(args)
        return features.ThumbEmbedder()

    monkeypatch.setattr(driver, "make_embedder", make)
    year = run.truth["years"][-1]
    driver.run(str(year), run.src, run.state)
    assert len(list((run.state / "embed").glob("*.npz"))) > 1
    assert len(built) == 1


def test_embed_years_are_prepared_after_the_target(library, tmp_path):
    """A listed year that the target does not use gets embed and quality files."""
    years = library[1]["years"]
    run = _setup(tmp_path, library, embed=[years[0]])
    out = run(str(years[-1])).stdout
    assert (run.state / "embed" / f"{years[0]}.npz").exists()
    assert (run.state / "quality" / f"{years[0]}.feather").exists()
    assert out.index(f"select {years[-1]}:") < out.index(f"embed {years[0]}:")


def test_select_output_exists_before_a_backfill_year_fails(library, tmp_path):
    """A failing backfill year fails the run after select wrote its files."""
    years = library[1]["years"]
    run = _setup(tmp_path, library, embed=[years[0]])

    def edit(table):
        rows = table["year"] == str(years[0])
        table.loc[rows, "preview"] = table.loc[rows, "preview"].str.replace(
            r"/[0-9]+-[0-9]+\.", "/1-1.", regex=True
        )

    _edit_manifest(run.state, edit)
    proc = run(str(years[-1]), check=False)
    assert proc.returncode != 0
    assert "mounted" in proc.stderr
    assert (run.state / "select" / f"{years[-1]}.txt").read_text().split()


def test_embed_year_that_the_target_used_runs_once(library, tmp_path):
    """A listed year that the target used, or a repeated one, is not done twice."""
    years = library[1]["years"]
    listed = [years[-1], years[-2], years[0], years[0]]
    run = _setup(tmp_path, library, embed=listed)
    out = run(str(years[-1])).stdout
    for year in (years[-1], years[-2], years[0]):
        assert len(re.findall(rf"embed {year}: \d+ reused", out)) == 1


def test_embed_year_without_manifest_rows_stops_the_run(library, tmp_path):
    """A listed year that has no rows in the manifest exits 2 before any split."""
    run = _setup(tmp_path, library, embed=[1999])
    proc = run(str(run.truth["years"][-1]), check=False)
    assert proc.returncode == 2
    assert "[1999] have no rows" in proc.stderr
    assert not (run.state / "split").exists()


@pytest.mark.parametrize(
    "embed", [["abc"], 2022, [None], [2022, None], [20225], [True]]
)
def test_embed_that_is_no_list_of_years_stops_the_run(library, tmp_path, embed):
    """An embed value that is no list of 4-digit years exits 2 before any split."""
    run = _setup(tmp_path, library, embed=embed)
    proc = run(str(run.truth["years"][-1]), check=False)
    assert proc.returncode == 2
    assert "embed must be a list of 4-digit years" in proc.stderr
    assert "Traceback" not in proc.stderr
    assert not (run.state / "split").exists()


@pytest.mark.parametrize("share", [1.5, -0.1, "x", None, True, [0.2]])
def test_surprise_outside_zero_to_one_stops_the_run(library, tmp_path, share):
    """A select.surprise that is no number in 0..1 exits 2 before any split."""
    run = _setup(tmp_path, library)
    path = run.src / "params" / "moment.yaml"
    config = yaml.safe_load(path.read_text())
    config["select"]["surprise"] = share
    path.write_text(yaml.safe_dump(config))
    proc = run(str(run.truth["years"][-1]), check=False)
    assert proc.returncode == 2
    assert "select.surprise of moment must be a number in 0..1" in proc.stderr
    assert "Traceback" not in proc.stderr
    assert not (run.state / "split").exists()


@pytest.mark.parametrize("tau", [0, 1.5, -0.2, "x", None, True, [0.9]])
def test_tau_outside_zero_to_one_stops_the_run(library, tmp_path, tau):
    """A motives.tau that is no number in (0, 1] exits 2 before any split."""
    run = _setup(tmp_path, library, variant="motive")
    path = run.src / "params" / "motive.yaml"
    config = yaml.safe_load(path.read_text())
    config["motives"]["tau"] = tau
    path.write_text(yaml.safe_dump(config))
    proc = run(str(run.truth["years"][-1]), check=False)
    assert proc.returncode == 2
    assert "motives.tau of motive must be a number in (0, 1]" in proc.stderr
    assert "Traceback" not in proc.stderr
    assert not (run.state / "split").exists()


@pytest.mark.parametrize("tau", [1, 1.0, 0.01, 0.9])
def test_tau_in_zero_to_one_passes_the_check(tau):
    """The check accepts every number above 0 up to and including 1."""
    driver._check_tau({"motive": {"motives": {"tau": tau, "copy": 0.95}}, "moment": {}})


@pytest.mark.parametrize("copy", [0, 1.5, -0.2, "x", None, True, [0.9]])
def test_copy_outside_zero_to_one_stops_the_run(library, tmp_path, copy):
    """A motives.copy that is no number in (0, 1] exits 2 before any split."""
    run = _setup(tmp_path, library, variant="motive")
    path = run.src / "params" / "motive.yaml"
    config = yaml.safe_load(path.read_text())
    config["motives"]["copy"] = copy
    path.write_text(yaml.safe_dump(config))
    proc = run(str(run.truth["years"][-1]), check=False)
    assert proc.returncode == 2
    assert "motives.copy of motive must be a number in (0, 1]" in proc.stderr
    assert "Traceback" not in proc.stderr
    assert not (run.state / "split").exists()


@pytest.mark.parametrize("copy", [1, 1.0, 0.01, 0.95])
def test_copy_in_zero_to_one_passes_the_check(copy):
    """The check accepts every number above 0 up to and including 1."""
    motives = {"tau": 0.9, "copy": copy}
    driver._check_tau({"motive": {"motives": motives}, "moment": {}})


@pytest.mark.parametrize(
    ("key", "value", "message"),
    [
        ("scene_gap_s", 0, "select.scene_gap_s of motive must be a positive number"),
        ("scene_gap_s", -5, "select.scene_gap_s of motive must be a positive number"),
        ("scene_gap_s", "x", "select.scene_gap_s of motive must be a positive number"),
        ("scene_gap_s", None, "select.scene_gap_s of motive must be a positive number"),
        ("scene_gap_s", True, "select.scene_gap_s of motive must be a positive number"),
        ("per_scene", 0, "select.per_scene of motive must be a positive integer"),
        ("per_scene", 1.5, "select.per_scene of motive must be a positive integer"),
        ("per_scene", -1, "select.per_scene of motive must be a positive integer"),
        ("per_scene", "2", "select.per_scene of motive must be a positive integer"),
        ("per_scene", None, "select.per_scene of motive must be a positive integer"),
        ("per_scene", True, "select.per_scene of motive must be a positive integer"),
    ],
)
def test_bad_scene_keys_stop_the_run(library, tmp_path, key, value, message):
    """A scene key that is no positive number or integer exits 2 before any split."""
    run = _setup(tmp_path, library, variant="motive")
    path = run.src / "params" / "motive.yaml"
    config = yaml.safe_load(path.read_text())
    config["select"][key] = value
    path.write_text(yaml.safe_dump(config))
    proc = run(str(run.truth["years"][-1]), check=False)
    assert proc.returncode == 2
    assert message in proc.stderr
    assert "Traceback" not in proc.stderr
    assert not (run.state / "split").exists()


@pytest.mark.parametrize("other", ["scene_gap_s", "per_scene"])
def test_one_scene_key_alone_stops_the_run(other):
    """The cap needs both keys: a missing one fails the check."""
    values = {"scene_gap_s": 600, "per_scene": 2}
    select = {k: v for k, v in values.items() if k != other}
    with pytest.raises(ValueError, match=f"select.{other} of motive"):
        driver._check_scene({"motive": {"select": select}})


@pytest.mark.parametrize(("gap", "cap"), [(1, 1), (0.5, 3), (600, 2), (86400.0, 10)])
def test_scene_keys_pass_the_check(gap, cap):
    """The check accepts a positive number and a positive integer; no keys pass too."""
    select = {"scene_gap_s": gap, "per_scene": cap}
    driver._check_scene({"motive": {"select": select}, "moment": {"select": {}}})


@pytest.mark.parametrize("cos", [0, 1.5, -0.2, "x", None, True, [0.9]])
def test_bad_cos_stops_the_run(library, tmp_path, cos):
    """A copies.cos that is no number in (0, 1] exits 2 before any split."""
    run = _setup(tmp_path, library, copies={"cos": cos})
    proc = run(str(run.truth["years"][-1]), check=False)
    assert proc.returncode == 2
    assert "copies.cos of params must be a number in (0, 1]" in proc.stderr


@pytest.mark.parametrize(
    "params", [{}, {"copies": None}, {"copies": {}}, {"copies": 0.98}, {"copies": [1]}]
)
def test_missing_cos_fails_the_check(params):
    """copies.cos has no default in the code: params.yaml must set it."""
    with pytest.raises(ValueError, match=r"copies\.cos of params must be a number"):
        driver._check_copies(params)


@pytest.mark.parametrize("cos", [1, 1.0, 0.01, 0.98])
def test_good_cos_passes_the_check(cos):
    """The check accepts every number above 0 up to and including 1."""
    driver._check_copies({"copies": {"cos": cos}})


def test_yearly_run_writes_the_file_and_evaluate_does_not(library, tmp_path):
    """A yearly run writes select/<year>.copies.tsv; evaluate writes none."""
    runner = _setup(tmp_path, library)
    runner("evaluate")
    assert not list(runner.state.glob("select/*"))
    year = runner.truth["years"][-1]
    runner(str(year))
    table = pd.read_csv(runner.state / "select" / f"{year}.copies.tsv", sep="\t")
    assert list(table.columns) == list(COLUMNS)


def test_cos_param_reaches_the_file(library, tmp_path):
    """A copies.cos of 1.0 gives fewer rows than 0.98."""
    year = library[1]["years"][-1]
    sizes = {}
    for cos in (0.98, 1.0):
        (tmp_path / str(cos)).mkdir()
        runner = _setup(tmp_path / str(cos), library, copies={"cos": cos})
        manifest = runner.state / "export" / "manifest.tsv"
        rows = [ln.split("\t") for ln in manifest.read_text().splitlines()]
        for row in rows:
            row[5] = str(int(row[5]) + int(row[0]) % 7)
        manifest.write_text("".join("\t".join(r) + "\n" for r in rows))
        runner(str(year))
        sizes[cos] = len(
            pd.read_csv(runner.state / "select" / f"{year}.copies.tsv", sep="\t")
        )
    assert sizes[1.0] < sizes[0.98]
