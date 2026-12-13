"""Tests of photobook.run: the per-photo cache, the checkpoint and the split window."""

import re
import subprocess

import numpy as np
import pandas as pd
import pytest
import yaml
from conftest import REPO, variant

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


def _embed(stage_, embedder, keep=None, **kwargs):
    state, year, feats = stage_
    keep = _list(state, year) if keep is None else keep
    run.embed_year(year, state, feats, lambda: embedder, keep, **kwargs)
    with np.load(state / "embed" / f"{year}.npz") as npz:
        return {k: npz[k] for k in npz.files}


def _quality(stage_, keep=None, **changes):
    state, year, feats = stage_
    keep = _list(state, year) if keep is None else keep
    run.quality_year(year, state, {**feats, **changes}, keep)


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


def _window_list(state, year, n):
    """Cut the list to its first ``n`` photos; return the full list."""
    full = _list(state, year)
    _rewrite(state, year, full.iloc[:n])
    return full


def _n_previews(files):
    return int((files["preview"] != "").sum())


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
        assert len(out["fileid"]) == _n_previews(_list(state, year))

    def test_removed_photo_is_dropped(self, stage):
        """A photo that left the list leaves the file; the others keep their vectors."""
        state, year, _ = stage
        first = _embed(stage, Counting())
        files = _list(state, year)
        gone = files[files["preview"] != ""].iloc[0]
        _rewrite(state, year, files.drop(index=gone.name).iloc[::-1])
        again = Counting()
        out = _embed(stage, again)
        assert again.seen == 0
        assert gone["fileid"] not in out["fileid"]
        before = dict(zip(first["fileid"], first["emb"], strict=True))
        for fileid, vector in zip(out["fileid"], out["emb"], strict=True):
            np.testing.assert_array_equal(vector, before[fileid])

    @pytest.mark.parametrize(
        ("key", "old", "new"),
        [
            ("features_version", 1, 2),
            ("features_version", 2, 1),
            ("model_sha256", "", "x"),
            ("model_sha256", "x", ""),
        ],
    )
    def test_other_version_is_recomputed_in_full(self, stage, key, old, new):
        """An older or newer version or another model hash discards the file."""
        state, year, feats = stage
        _embed((state, year, {**feats, key: old}), Counting())
        again = Counting()
        out = _embed((state, year, {**feats, key: new}), again)
        assert again.seen == _n_previews(_list(state, year))
        assert out[key] == new

    def test_file_without_keys_is_recomputed(self, stage):
        """A file without the cache keys is recomputed in full."""
        state, year, _ = stage
        (state / "embed").mkdir()
        np.savez(
            (state / "embed" / f"{year}.npz"), fileid=np.arange(3), emb=np.zeros((3, 2))
        )
        again = Counting()
        _embed(stage, again)
        assert again.seen == _n_previews(_list(state, year))

    @pytest.mark.parametrize("keep", [0.5, 0.0, None])
    def test_unreadable_file_is_recomputed_with_a_warning(self, stage, capsys, keep):
        """A cut off, empty or foreign file is recomputed in full, not fatal."""
        state, year, _ = stage
        _embed(stage, Counting())
        _corrupt(state / "embed" / f"{year}.npz", keep)
        capsys.readouterr()
        again = Counting()
        _embed(stage, again)
        assert again.seen == _n_previews(_list(state, year))
        assert "cannot read" in capsys.readouterr().err

    @pytest.mark.parametrize("kind", ["pickled", "zlib", "short"])
    def test_other_damaged_files_are_recomputed(self, stage, capsys, kind):
        """A pickled object, a damaged member or short rows are recomputed."""
        state, year, _ = stage
        out = _embed(stage, Counting())
        path = state / "embed" / f"{year}.npz"
        if kind == "pickled":
            np.savez(path, **{**out, "emb": np.array([object()] * len(out["fileid"]))})
        elif kind == "zlib":
            np.savez_compressed(path, **out)
            raw = bytearray(path.read_bytes())
            raw[len(raw) // 2 : len(raw) // 2 + 64] = bytes(64)
            path.write_bytes(raw)
        else:
            np.savez(path, **{**out, "emb": out["emb"][:-1]})
        capsys.readouterr()
        again = Counting()
        _embed(stage, again)
        assert again.seen == _n_previews(_list(state, year))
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
        total = _n_previews(_list(state, year))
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
        assert len(out["fileid"]) == _n_previews(_list(state, year)) - 1

    def test_changed_preview_path_is_recomputed(self, stage):
        """A photo whose only change is its preview path is embedded again."""
        state, year, _ = stage
        _embed(stage, Counting())
        files = _list(state, year)
        first, second = files.index[files["preview"] != ""][:2]
        files.loc[first, "preview"] = files.loc[second, "preview"]
        _rewrite(state, year, files)
        again = Counting()
        _embed(stage, again)
        assert again.seen == 1

    def test_window_does_not_drop_the_cache(self, stage):
        """Rows outside a window stay in the file; the next full run reuses them."""
        state, year, _ = stage
        full = _list(state, year)
        _embed(stage, Counting(), keep=full)
        _window_list(state, year, 6)
        windowed = Counting()
        _embed(stage, windowed, keep=full)
        assert windowed.seen == 0
        _rewrite(state, year, full)
        again = Counting()
        out = _embed(stage, again, keep=full)
        assert again.seen == 0
        assert len(out["fileid"]) == _n_previews(_list(state, year))

    def test_full_run_after_a_window_embeds_the_rest(self, stage):
        """A run with a window and then without embeds only the other photos."""
        state, year, _ = stage
        full = _window_list(state, year, 6)
        inside = _n_previews(_list(state, year))
        _embed(stage, Counting(), keep=full)
        _rewrite(state, year, full)
        again = Counting()
        _embed(stage, again, keep=full)
        assert again.seen == _n_previews(_list(state, year)) - inside

    def test_year_without_previews_keeps_the_width(self, stage):
        """No embedding at all still has the width of the embedder."""
        state, year, _ = stage
        files = _list(state, year)
        _rewrite(state, year, files.assign(preview=""))
        out = _embed(stage, Counting())
        assert out["emb"].shape == (0, features.ThumbEmbedder.dim)

    def test_windowed_photos_alone_decide_the_preview_check(self, stage):
        """Cached rows outside the window do not hide a wrong preview root."""
        state, year, feats = stage
        full = _list(state, year)
        _rewrite(state, year, full.iloc[6:])
        _embed(stage, Counting(), keep=full)
        _rewrite(state, year, full.iloc[:6])
        assert 0 < _n_previews(full.iloc[:6]) < _n_previews(full.iloc[6:])
        feats = {**feats, "previews": state / "nowhere"}
        with pytest.raises(RuntimeError, match="mounted"):
            _embed((state, year, feats), Counting(), keep=full)

    def test_wrong_preview_root_fails(self, stage):
        """No readable preview of a year fails the run."""
        state, year, feats = stage
        feats = {**feats, "previews": state / "nowhere"}
        with pytest.raises(RuntimeError, match="mounted"):
            _embed((state, year, feats), Counting())


class TestSelectSeesTheWindow:
    """The cache holds more rows than the window; select uses only the window."""

    def test_load_year_returns_the_windowed_rows(self, stage, library):
        """After a full run, a windowed run loads only the photos of the window."""
        state, year, _ = stage
        manifest = data.read_manifest(library[0] / "manifest.tsv")
        full = _list(state, year)
        _embed(stage, Counting(), keep=full)
        _quality(stage, full)
        days = manifest.loc[manifest["year"] == year, "datetaken"]
        first, last = sorted(days.dt.strftime("%Y-%m-%d").unique())[1:3]
        data.split_year(manifest, year, state / "split", (first, last))
        windowed = _list(state, year)
        _embed(stage, Counting(), keep=full)
        _quality(stage, full)
        loaded = data.load_year(state, year)
        assert 0 < len(windowed) < len(full)
        assert set(loaded.fileid) == set(
            windowed.loc[windowed["preview"] != "", "fileid"]
        )
        with np.load(state / "embed" / f"{year}.npz") as npz:
            assert len(npz["fileid"]) == _n_previews(full)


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


class TestCheckpointWiring:
    """embed_year writes the checkpoint file through the throttle."""

    def test_frozen_clock_writes_once_at_the_end(self, stage, monkeypatch):
        """Over several batches, a clock that never advances saves only at the end."""
        monkeypatch.setattr(features, "BATCH_SIZE", 2)
        saves = []
        real = run._save_embed

        def counted(*args):
            saves.append(1)
            real(*args)

        monkeypatch.setattr(run, "_save_embed", counted)
        _embed(stage, Counting(), every=10, clock=lambda: 0.0)
        assert saves == [1]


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


class TestPreflight:
    """The check before the evaluate run covers every variant and test year."""

    @pytest.fixture
    def evaluate(self, library):
        """Return a function that checks an evaluate run of the library."""
        lib, truth = library
        manifest = data.read_manifest(lib / "manifest.tsv")
        years = truth["years"]
        params = {
            "years": years,
            "books": {"book_years": years[:-1]},
            "assisted": {"assisted_years": []},
            "window": {},
        }
        config = variant("moment")

        def check(configs, window=None):
            params["window"] = window or {}
            run._check_evaluate(manifest, params, configs)

        check.config, check.years, check.params = config, years, params
        return check

    def test_second_variant_is_checked(self, evaluate):
        """A variant after the first that cannot train exits 2."""
        config = evaluate.config
        short = {**config, "train": {**config["train"], "n_years": 1}}
        evaluate({"a": config})
        with pytest.raises(ValueError, match="need 2 book years"):
            evaluate({"a": config, "b": short})

    def test_second_test_year_is_checked(self, evaluate):
        """A test year after the first with too few favorites exits 2."""
        config = evaluate.config
        two = {**config, "train": {**config["train"], "n_years": 2}}
        evaluate({"a": two})
        blank = {evaluate.years[2]: ["2000-01-01", "2000-01-01"]}
        with pytest.raises(ValueError, match="need 2 years with favorites"):
            evaluate({"a": two}, blank)

    def test_later_assisted_years_leave_too_few_training_years(self, evaluate):
        """Assisted years after a test year do not train it, so the run exits 2."""
        config = evaluate.config
        two = {**config, "train": {**config["train"], "n_years": 2}}
        books = evaluate.params["books"]["book_years"]
        evaluate.params["assisted"]["assisted_years"] = books[2:]
        with pytest.raises(ValueError, match="need 2 book years"):
            evaluate({"a": two})


def test_evaluate_uses_book_years_after_a_test_year():
    """Only the evaluate target trains a test year on later book years."""
    params = {
        "books": {"book_years": [2022, 2023, 2024]},
        "assisted": {"assisted_years": []},
    }
    configs = {"a": {"train": {"n_years": 2}}}
    assert run._used(params, [2022], configs, "evaluate") == [2022, 2023, 2024]
    assert run._used(params, [2022], configs, "2022") == [2022]


class TestQualityCache:
    """The quality features are reused for each photo."""

    def test_second_run_computes_nothing(self, stage, monkeypatch, capsys):
        """Unchanged photos are reused and the file stays the same."""
        state, year, _ = stage
        _quality(stage)
        first = pd.read_feather(state / "quality" / f"{year}.feather")
        monkeypatch.setattr(features, "quality", pytest.fail)
        capsys.readouterr()
        _quality(stage)
        second = pd.read_feather(state / "quality" / f"{year}.feather")
        pd.testing.assert_frame_equal(first, second)
        assert f"quality {year}: {len(first)} reused, 0 to compute" in (
            capsys.readouterr().out
        )
        assert {"etag", "preview", "features_version"} <= set(first.columns)

    def test_changed_etag_and_removed_photo(self, stage):
        """A new etag recomputes one photo; a removed photo leaves the file."""
        state, year, _ = stage
        _quality(stage)
        files = _list(state, year)
        with_preview = files.index[files["preview"] != ""]
        files.loc[with_preview[0], "etag"] = "changed"
        _rewrite(state, year, files.drop(index=with_preview[1]))
        _quality(stage)
        out = pd.read_feather(state / "quality" / f"{year}.feather")
        assert files.loc[with_preview[1], "fileid"] not in set(out["fileid"])
        assert "changed" in set(out["etag"])
        assert len(out) == len(with_preview) - 1

    def test_one_broken_preview_does_not_fail_reruns(self, stage):
        """A broken preview gives no row and does not fail the reruns."""
        state, year, _ = stage
        _break_preview(state, year)
        for _ in range(2):
            _quality(stage)
        out = pd.read_feather(state / "quality" / f"{year}.feather")
        assert len(out) == _n_previews(_list(state, year)) - 1

    @pytest.mark.parametrize("keep", [0.5, 0.0, None])
    def test_unreadable_file_is_recomputed_with_a_warning(self, stage, capsys, keep):
        """A cut off, empty or foreign file is recomputed in full, not fatal."""
        state, year, _ = stage
        _quality(stage)
        _corrupt(state / "quality" / f"{year}.feather", keep)
        capsys.readouterr()
        _quality(stage)
        captured = capsys.readouterr()
        assert f"0 reused, {_n_previews(_list(state, year))} to compute" in captured.out
        assert "cannot read" in captured.err

    def test_check_unreadable_fails_a_wrong_preview_root(self, stage):
        """No readable preview of a year fails the run."""
        state, _year, _feats = stage
        with pytest.raises(RuntimeError, match="mounted"):
            _quality(stage, previews=state / "nowhere")

    def test_windowed_photos_alone_decide_the_preview_check(self, stage):
        """Cached rows outside the window do not hide a wrong preview root."""
        state, year, _ = stage
        full = _list(state, year)
        _rewrite(state, year, full.iloc[6:])
        _quality(stage, full)
        _rewrite(state, year, full.iloc[:6])
        with pytest.raises(RuntimeError, match="mounted"):
            _quality(stage, full, previews=state / "nowhere")

    def test_window_does_not_drop_the_cache(self, stage, monkeypatch):
        """Rows outside a window stay in the file and are reused by the next run."""
        state, year, _ = stage
        full = _list(state, year)
        _quality(stage, full)
        _window_list(state, year, 6)
        monkeypatch.setattr(features, "quality", pytest.fail)
        _quality(stage, full)
        _rewrite(state, year, full)
        _quality(stage, full)
        out = pd.read_feather(state / "quality" / f"{year}.feather")
        assert len(out) == _n_previews(_list(state, year))

    def test_file_without_columns_is_recomputed(self, stage, capsys):
        """A file that lacks a feature column is recomputed in full."""
        state, year, _ = stage
        _quality(stage)
        path = state / "quality" / f"{year}.feather"
        pd.read_feather(path).drop(columns=["dhash"]).to_feather(path)
        capsys.readouterr()
        _quality(stage)
        captured = capsys.readouterr()
        assert f"0 reused, {_n_previews(_list(state, year))} to compute" in captured.out
        assert "cannot read" in captured.err

    @pytest.mark.parametrize(("old", "new"), [(1, 2), (2, 1)])
    def test_other_version_is_recomputed(self, stage, old, new):
        """A file of an older or newer features version is recomputed in full."""
        state, year, _ = stage
        _quality(stage, features_version=old)
        _quality(stage, features_version=new)
        out = pd.read_feather(state / "quality" / f"{year}.feather")
        assert set(out["features_version"]) == {new}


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


@pytest.mark.parametrize(
    "name", ["moment", "a-b_2", "A", "a.b", ".", "", "a/b", "a b", "a\n", "\u00e4"]
)
def test_engine_and_bridge_accept_the_same_variant_names(name):
    """The engine pattern and the bridge pattern agree on each name."""
    bridge = (REPO / "host" / "photobook-bridge.sh").read_text()
    pattern = re.search(r"\[\[ \$variant =~ (\S+) \]\]", bridge)[1]
    in_bridge = subprocess.run(
        ["bash", "-c", "[[ $1 =~ $2 ]]", "_", name, pattern], check=False
    ).returncode == 0  # fmt: skip
    assert in_bridge == (run.VARIANT.fullmatch(name) is not None)
