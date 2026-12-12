"""S5: the DVC pipeline through the image entry point, without SCM."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from conftest import REPO

pytestmark = pytest.mark.slow


@pytest.fixture(scope="module")
def run(library, tmp_path_factory):
    """Return a function that runs the entry point on a fresh state."""
    lib, truth = library
    src = tmp_path_factory.mktemp("src")
    for name in ("dvc.yaml", "entrypoint.sh"):
        shutil.copy(REPO / name, src / name)
    for name in ("params", "scripts"):
        shutil.copytree(REPO / name, src / name)
    features = yaml.safe_load((src / "params" / "features.yaml").read_text())
    features["features"].update(embedder="thumb", previews=str(lib / "previews"))
    (src / "params" / "features.yaml").write_text(yaml.safe_dump(features))
    state = tmp_path_factory.mktemp("dvc-state")
    (state / "export").mkdir()
    shutil.copy(lib / "manifest.tsv", state / "export" / "manifest.tsv")
    params = yaml.safe_load((REPO / "params.yaml").read_text())
    params["years"] = truth["years"]
    params["books"]["book_years"] = truth["years"][:-1]
    params["trips"] = {"away_km": 77}
    (state / "params.yaml").write_text(yaml.safe_dump(params))
    env = {
        **os.environ,
        "PATH": f"{Path(sys.executable).parent}{os.pathsep}{os.environ['PATH']}",
        "PHOTOBOOK_SRC": str(src),
        "PHOTOBOOK_STATE": str(state),
        "DVC_NO_ANALYTICS": "1",
        "DVC_SITE_CACHE_DIR": str(state.parent / "dvc-site"),
    }

    def _run(target: str, check: bool = True) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["sh", str(src / "entrypoint.sh"), target],
            env=env, capture_output=True, text=True, check=check,
        )  # fmt: skip

    _run.state = state
    _run.truth = truth
    return _run


def _ran(proc) -> list[str]:
    return [
        line.split("'")[1]
        for line in proc.stdout.splitlines()
        if line.startswith("Running stage")
    ]


def test_select_writes_manifest_ids(run):
    """Select writes at most 500 ids, all from the manifest."""
    year = run.truth["years"][-1]
    run(f"select@{year}")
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


def test_rerun_computes_no_features(run):
    """A second run with the same inputs reruns only split and select."""
    year = run.truth["years"][-1]
    run(f"select@{year}")
    ran = _ran(run(f"select@{year}"))
    assert f"select@{year}" in ran
    assert all(stage.startswith(("split@", "select@")) for stage in ran)


def test_reordered_rows_keep_features(run):
    """Reordered manifest rows recompute no embedding or quality feature."""
    year = run.truth["years"][-1]
    run(f"select@{year}")
    manifest = run.state / "export" / "manifest.tsv"
    lines = manifest.read_text().splitlines(keepends=True)
    manifest.write_text("".join(reversed(lines)))
    ran = _ran(run(f"select@{year}"))
    assert ran
    assert all(stage.startswith(("split@", "select@")) for stage in ran)


def test_evaluate_group(run):
    """The evaluate target runs every variant; the planted taste passes."""
    proc = run("evaluate")
    assert "variant moment" in proc.stdout
    assert ": pass" in proc.stdout
    assert (run.state / "evaluate" / "topk.json").exists()
    assert "variant event" in (run.state / "evaluate" / "event.txt").read_text()
    event = json.loads((run.state / "evaluate" / "event.json").read_text())
    assert event["trips"]["away_km"] == 77
    assert "without preview" in (run.state / "evaluate" / "moment.txt").read_text()


def test_unknown_year_fails(run):
    """A year outside ``years`` is no stage."""
    proc = run("select@1999", check=False)
    assert proc.returncode != 0
    assert "not found" in proc.stderr
