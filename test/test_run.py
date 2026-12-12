"""Tests of photobook.run: the per-photo cache, the checkpoint and the split window."""

import numpy as np
import pandas as pd
import pytest
import yaml
from conftest import variant

from photobook import data, features, models, run

FEATURES = {"model_sha256": "", "features_version": 1}


class Counting(features.ThumbEmbedder):
    """Thumb embedder that counts the images it embeds and can fail."""

    def __init__(self, fail_after: int | None = None):
        self.seen = 0
        self.fail_after = fail_after

    def __call__(self, images):
        """Embed images; raise once more than ``fail_after`` images were seen."""
        if self.fail_after is not None and self.seen >= self.fail_after:
            raise KeyboardInterrupt
        self.seen += len(images)
        return super().__call__(images)


@pytest.fixture
def stage(library, tmp_path):
    """Return a state with the split of one year, its year and its preview root."""
    lib, truth = library
    year = truth["years"][1]
    manifest = data.read_manifest(lib / "manifest.tsv")
    data.split_year(manifest, year, tmp_path / "split")
    features_ = {**FEATURES, "previews": lib / "previews"}
    return tmp_path, year, features_


def _list(state, year):
    return data.read_list(state / "split" / f"{year}.list.tsv")


def _rewrite(state, year, files):
    files.to_csv(state / "split" / f"{year}.list.tsv", sep="\t", index=False)


def _embed(stage_, embedder, **kwargs):
    state, year, feats = stage_
    run.embed_year(year, state, feats, lambda: embedder, **kwargs)
    with np.load(state / "embed" / f"{year}.npz") as npz:
        return {k: npz[k] for k in npz.files}


def _break_preview(state, year):
    files = _list(state, year)
    row = files.index[files["preview"] != ""][0]
    files.loc[row, "preview"] = files.loc[row, "preview"].replace(".jpg", ".png")
    _rewrite(state, year, files)


def _corrupt(path, keep):
    raw = path.read_bytes()
    path.write_bytes(
        b"not a cache file" if keep is None else raw[: int(len(raw) * keep)]
    )


def _n_previews(state, year):
    return int((_list(state, year)["preview"] != "").sum())


class TestEmbedCache:
    """The embeddings are reused for each photo."""

    def test_second_run_computes_nothing(self, stage, capsys):
        """Unchanged photos are reused and the file keeps its bytes."""
        year = stage[1]
        first = _embed(stage, Counting())
        capsys.readouterr()
        again = Counting()
        second = _embed(stage, again)
        assert again.seen == 0
        assert f"embed {year}: {len(first['fileid'])} reused, 0 to embed" in (
            capsys.readouterr().out
        )
        for key in first:
            np.testing.assert_array_equal(first[key], second[key])

    def test_changed_etag_is_recomputed(self, stage):
        """A photo with a new etag is embedded again, the others are not."""
        state, year, _ = stage
        _embed(stage, Counting())
        files = _list(state, year)
        row = files.index[files["preview"] != ""][0]
        files.loc[row, "etag"] = "changed"
        _rewrite(state, year, files)
        again = Counting()
        out = _embed(stage, again)
        assert again.seen == 1
        assert len(out["fileid"]) == _n_previews(state, year)

    def test_removed_photo_is_dropped(self, stage):
        """A photo that left the list leaves the file, the order follows the list."""
        state, year, _ = stage
        _embed(stage, Counting())
        files = _list(state, year)
        gone = files[files["preview"] != ""].iloc[0]
        _rewrite(state, year, files.drop(index=gone.name).iloc[::-1])
        again = Counting()
        out = _embed(stage, again)
        assert again.seen == 0
        assert gone["fileid"] not in out["fileid"]
        assert list(out["fileid"]) == [
            f for f in _list(state, year)["fileid"] if f in set(out["fileid"])
        ]

    @pytest.mark.parametrize("change", ["version", "model"])
    def test_other_version_is_recomputed_in_full(self, stage, change):
        """Another features version or model hash discards the whole file."""
        state, year, feats = stage
        _embed(stage, Counting())
        feats = {**feats, "features_version": 2} if change == "version" else {
            **feats, "model_sha256": "x"
        }  # fmt: skip
        again = Counting()
        _embed((state, year, feats), again)
        assert again.seen == _n_previews(state, year)

    def test_file_without_keys_is_recomputed(self, stage):
        """A file of the old format has no etag and is recomputed in full."""
        state, year, _ = stage
        (state / "embed").mkdir()
        np.savez(
            (state / "embed" / f"{year}.npz"), fileid=np.arange(3), emb=np.zeros((3, 2))
        )
        again = Counting()
        _embed(stage, again)
        assert again.seen == _n_previews(state, year)

    @pytest.mark.parametrize("keep", [0.5, 0.0, None])
    def test_unreadable_file_is_recomputed_with_a_warning(self, stage, capsys, keep):
        """A cut off, empty or foreign file is recomputed in full, not fatal."""
        state, year, _ = stage
        _embed(stage, Counting())
        _corrupt(state / "embed" / f"{year}.npz", keep)
        capsys.readouterr()
        again = Counting()
        _embed(stage, again)
        assert again.seen == _n_previews(state, year)
        assert "cannot read" in capsys.readouterr().err

    def test_partial_file_is_reused(self, stage, monkeypatch):
        """A run that dies keeps its progress; the next run computes the rest."""
        state, year, _ = stage
        monkeypatch.setattr(features, "BATCH_SIZE", 4)
        ticks = iter(range(0, 1000, 5))
        with pytest.raises(KeyboardInterrupt):
            _embed(stage, Counting(fail_after=8), every=1, clock=lambda: next(ticks))
        assert not list((state / "embed").glob("*.tmp"))
        again = Counting()
        out = _embed(stage, again)
        total = _n_previews(state, year)
        assert 0 < total - again.seen < total
        assert len(out["fileid"]) == total

    def test_one_broken_preview_does_not_fail_reruns(self, stage):
        """A broken preview is never cached; the share is judged on the year."""
        state, year, _ = stage
        _break_preview(state, year)
        for _ in range(2):
            again = Counting()
            out = _embed(stage, again)
        assert again.seen == 0
        assert len(out["fileid"]) == _n_previews(state, year) - 1

    def test_year_without_previews_keeps_the_width(self, stage):
        """No embedding at all still has the width of the embedder."""
        state, year, _ = stage
        files = _list(state, year)
        _rewrite(state, year, files.assign(preview=""))
        out = _embed(stage, Counting())
        assert out["emb"].shape == (0, features.ThumbEmbedder.dim)

    def test_wrong_preview_root_fails(self, stage):
        """No readable preview of a year fails the run."""
        state, year, feats = stage
        feats = {**feats, "previews": state / "nowhere"}
        with pytest.raises(RuntimeError, match="mounted"):
            _embed((state, year, feats), Counting())


class TestWrites:
    """Files are replaced whole and checkpoints keep their interval."""

    def test_failed_write_keeps_the_old_file(self, tmp_path):
        """A writer that dies halfway leaves the old file as it was."""
        path = tmp_path / "sub" / "out.txt"
        run._replace(path, lambda tmp: tmp.write_text("old"))

        def broken(tmp):
            tmp.write_text("new")
            raise OSError("disk full")

        with pytest.raises(OSError, match="disk full"):
            run._replace(path, broken)
        assert path.read_text() == "old"

    def test_checkpoint_waits_for_the_interval(self):
        """A clock that does not advance writes once, not on every call."""
        now = [0.0]
        saved = []
        checkpoint = run._throttled(
            lambda ids, chunks: saved.append(ids), 10, lambda: now[0]
        )
        checkpoint([1], [])
        assert saved == []
        now[0] = 10.0
        checkpoint([1, 2], [])
        checkpoint([1, 2, 3], [])
        assert saved == [[1, 2]]
        now[0] = 20.0
        checkpoint([1, 2, 3, 4], [])
        assert saved == [[1, 2], [1, 2, 3, 4]]


class TestChecks:
    """The checks of the driver before any work."""

    @pytest.fixture
    def checked(self, library):
        """Return manifest, params, variant config and the year to rank."""
        lib, truth = library
        years = truth["years"]
        manifest = data.read_manifest(lib / "manifest.tsv")
        params = {
            "years": years,
            "books": {"book_years": years[:-1]},
            "window": {},
            "k": 0,
        }
        return manifest, params, variant("moment"), years[-1]

    def test_favorites_of_the_year_are_limited(self, checked, monkeypatch):
        """More favorites than K_MAX stop the run; exactly K_MAX does not."""
        manifest, params, config, year = checked
        n = run._favorites(manifest, params, year)
        assert n > 1
        monkeypatch.setattr(models, "K_MAX", n)
        run._check_year(manifest, params, year, config)
        monkeypatch.setattr(models, "K_MAX", n - 1)
        with pytest.raises(ValueError, match=f"{n} favorites in {year}, more than"):
            run._check_year(manifest, params, year, config)

    def test_favorites_count_inside_the_window(self, checked):
        """Favorites outside the window of a training year do not count."""
        manifest, params, config, year = checked
        run._check_year(manifest, params, year, config)
        empty = ["2000-01-01", "2000-01-01"]
        params["window"] = dict.fromkeys(params["books"]["book_years"], empty)
        with pytest.raises(ValueError, match="need 2 years with favorites"):
            run._check_year(manifest, params, year, config)


class TestQualityCache:
    """The quality features are reused for each photo."""

    def test_second_run_computes_nothing(self, stage, monkeypatch, capsys):
        """Unchanged photos are reused; the table is sorted by fileid."""
        state, year, feats = stage
        run.quality_year(year, state, feats)
        first = pd.read_feather(state / "quality" / f"{year}.feather")
        monkeypatch.setattr(features, "quality", pytest.fail)
        capsys.readouterr()
        run.quality_year(year, state, feats)
        second = pd.read_feather(state / "quality" / f"{year}.feather")
        pd.testing.assert_frame_equal(first, second)
        assert f"quality {year}: {len(first)} reused, 0 to compute" in (
            capsys.readouterr().out
        )
        assert first["fileid"].is_monotonic_increasing
        assert {"etag", "preview", "features_version"} <= set(first.columns)

    def test_changed_etag_and_removed_photo(self, stage):
        """A new etag recomputes one photo; a removed photo leaves the file."""
        state, year, feats = stage
        run.quality_year(year, state, feats)
        files = _list(state, year)
        with_preview = files.index[files["preview"] != ""]
        files.loc[with_preview[0], "etag"] = "changed"
        _rewrite(state, year, files.drop(index=with_preview[1]))
        run.quality_year(year, state, feats)
        out = pd.read_feather(state / "quality" / f"{year}.feather")
        assert files.loc[with_preview[1], "fileid"] not in set(out["fileid"])
        assert "changed" in set(out["etag"])
        assert out["fileid"].is_monotonic_increasing
        assert len(out) == len(with_preview) - 1

    def test_one_broken_preview_does_not_fail_reruns(self, stage):
        """A broken preview gives no row and does not fail the reruns."""
        state, year, feats = stage
        _break_preview(state, year)
        for _ in range(2):
            run.quality_year(year, state, feats)
        out = pd.read_feather(state / "quality" / f"{year}.feather")
        assert len(out) == _n_previews(state, year) - 1

    @pytest.mark.parametrize("keep", [0.5, 0.0, None])
    def test_unreadable_file_is_recomputed_with_a_warning(self, stage, capsys, keep):
        """A cut off, empty or foreign file is recomputed in full, not fatal."""
        state, year, feats = stage
        run.quality_year(year, state, feats)
        _corrupt(state / "quality" / f"{year}.feather", keep)
        capsys.readouterr()
        run.quality_year(year, state, feats)
        captured = capsys.readouterr()
        assert f"0 reused, {_n_previews(state, year)} to compute" in captured.out
        assert "cannot read" in captured.err

    def test_other_version_is_recomputed(self, stage):
        """A file of another features version is recomputed in full."""
        state, year, feats = stage
        run.quality_year(year, state, feats)
        run.quality_year(year, state, {**feats, "features_version": 2})
        out = pd.read_feather(state / "quality" / f"{year}.feather")
        assert set(out["features_version"]) == {2}


class TestSplit:
    """The split step with the window of the params file."""

    def test_window_from_params(self, library, tmp_path, capsys):
        """A window of the year in the params file limits the split."""
        lib, truth = library
        manifest = data.read_manifest(lib / "manifest.tsv")
        year = truth["years"][1]
        days = manifest.loc[manifest["year"] == year, "datetaken"].dt.strftime(
            "%Y-%m-%d"
        )
        first, last = sorted(days.unique())[1:3]
        params = yaml.safe_load(f"window:\n  {year}: [{first}, {last}]\n")
        window = run._window(params["window"], year)
        assert window == (first, last)
        assert run._window(params["window"], year + 1) is None
        run.split(manifest, year, tmp_path, window)
        n = int(((days >= first) & (days <= last)).sum())
        assert 0 < n < len(days)
        assert (
            capsys.readouterr().out
            == f"split {year}: {n} photos from {first} to {last}\n"
        )
        assert len(_list(tmp_path, year)) == n
