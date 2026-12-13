# %% Description
"""Driver: split, embed and quality of every year, then select or evaluate.

``python -m photosieve.run <year>|evaluate`` runs in the state directory.
The embeddings and the quality features are cached for each photo, so a
rerun computes only new or changed photos.
"""

# %% Imports
import argparse
import functools
import json
import os
import re
import sys
import time
import zipfile
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from photosieve.copies import copies
from photosieve.data import (
    load_year,
    read_list,
    read_manifest,
    split_year,
    year_rows,
)
from photosieve.features import (
    QUALITY_COLUMNS,
    Embedder,
    check_unreadable,
    embed_table,
    make_embedder,
    progress_printer,
    quality_table,
)
from photosieve.metrics import (
    backtest,
    backtest_training,
    backtest_years,
    check_backtest,
    report,
)
from photosieve.models import check_target, check_training, plan, training_years
from photosieve.transparency import write_shown
from photosieve.trips import table, with_overrides

# %% Globals
COPY_COS = 0.98
KEYS = ["fileid", "etag", "preview"]
CHECKPOINT_SECONDS = 600
QUALITY_FILE = [*KEYS, "dhash", *QUALITY_COLUMNS, "features_version"]
TARGET = re.compile(r"evaluate|[0-9]{4}")
VARIANT = re.compile(r"[a-z0-9_-]+")
UNREADABLE = (OSError, EOFError, KeyError, ValueError, zipfile.BadZipFile)


# %% Private helpers
def _isin(rows: pd.DataFrame, other: pd.DataFrame) -> np.ndarray:
    return pd.MultiIndex.from_frame(rows[KEYS]).isin(
        pd.MultiIndex.from_frame(other[KEYS])
    )


def _todo(files: pd.DataFrame, kept: pd.DataFrame) -> pd.DataFrame:
    todo = files[~_isin(files, kept) & (files["preview"] != "")]
    return todo.reset_index(drop=True)


def _replace(path: Path, write: Callable[[Path], None]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    write(tmp)
    tmp.replace(path)


def _keys_of(files: pd.DataFrame, ids: list[int]) -> pd.DataFrame:
    return files.set_index("fileid").loc[ids].reset_index()[KEYS]


def _read_cache(path: Path, read: Callable[[Path], Any], empty: Any) -> Any:
    if not path.exists():
        return empty
    try:
        return read(path)
    except UNREADABLE as err:
        print(
            f"photosieve: cannot read {path}: {err!r}; computing in full",
            file=sys.stderr,
        )
        return empty


def _load_embed(
    path: Path, sha256: str, version: int
) -> tuple[pd.DataFrame, np.ndarray]:
    empty = pd.DataFrame({k: [] for k in KEYS}), np.zeros((0, 0), np.float32)

    def read(path: Path) -> tuple[pd.DataFrame, np.ndarray]:
        with np.load(path) as npz:
            if (
                str(npz["model_sha256"]) != sha256
                or int(npz["features_version"]) != version
            ):
                return empty
            keys, emb = pd.DataFrame({k: npz[k] for k in KEYS}), npz["emb"]
        if len(keys) != len(emb):
            raise ValueError(f"{len(keys)} keys but {len(emb)} embeddings")
        return keys, emb

    return _read_cache(path, read, empty)


def _save_embed(
    path: Path, sha256: str, version: int, keys: pd.DataFrame, emb: np.ndarray
) -> None:
    def write(tmp: Path) -> None:
        with tmp.open("wb") as fh:
            np.savez(
                fh,
                fileid=keys["fileid"].to_numpy(np.int64),
                etag=keys["etag"].to_numpy(str),
                preview=keys["preview"].to_numpy(str),
                emb=emb,
                model_sha256=np.str_(sha256),
                features_version=np.int64(version),
            )

    _replace(path, write)


def _throttled(
    save: Callable[[list[int], list[np.ndarray]], None],
    every: float,
    clock: Callable[[], float],
) -> Callable[[list[int], list[np.ndarray]], None]:
    last = clock()

    def checkpoint(ids: list[int], chunks: list[np.ndarray]) -> None:
        nonlocal last
        if clock() - last >= every:
            last = clock()
            save(ids, chunks)

    return checkpoint


def _load_quality(path: Path, version: int) -> pd.DataFrame:
    empty = pd.DataFrame({c: [] for c in QUALITY_FILE})

    def read(path: Path) -> pd.DataFrame:
        cached = pd.read_feather(path)
        missing = [c for c in QUALITY_FILE if c not in cached.columns]
        if missing:
            raise ValueError(f"lacks the columns {missing}")
        return cached if (cached["features_version"] == version).all() else empty

    return _read_cache(path, read, empty)


def _names(params: dict, year: int, config: dict, target: str = "") -> list[int]:
    books = params["books"]["book_years"]
    n_years = int(config["train"]["n_years"])
    if target == "evaluate":
        return backtest_training(
            year, books, params["assisted"]["assisted_years"], n_years
        )
    return training_years(year, books, n_years)


def _window(windows: dict, year: int) -> tuple[str, str] | None:
    window = windows.get(year)
    return None if window is None else (str(window[0]), str(window[1]))


def _targets(params: dict, target: str) -> list[int]:
    if target == "evaluate":
        return backtest_years(
            params["books"]["book_years"], params["assisted"]["assisted_years"]
        )
    return [int(target)]


def _used(params: dict, targets: list[int], configs: dict) -> list[int]:
    names = (_names(params, t, c) for t in targets for c in configs.values())
    return sorted({*targets, *(n for group in names for n in group)})


def _favorites(manifest: pd.DataFrame, params: dict, year: int) -> int:
    rows = year_rows(manifest, year, _window(params["window"], year))
    return int((rows["favorite"] & (rows["preview"] != "")).sum())


def _embed_years(manifest: pd.DataFrame, params: dict) -> list[int]:
    listed = params.get("embed")
    if listed is None:
        listed = []
    if not isinstance(listed, list) or not all(
        re.fullmatch(r"[0-9]{4}", str(y)) for y in listed
    ):
        raise ValueError(f"embed must be a list of 4-digit years, not {listed!r}")
    years = list(dict.fromkeys(int(y) for y in listed))
    empty = [y for y in years if not (manifest["year"] == y).any()]
    if empty:
        raise ValueError(f"embed years {empty} have no rows in the manifest")
    return years


def _check_number(
    value: object, name: str, key: str, ok: Callable[[float], bool], what: str
) -> None:
    if isinstance(value, bool) or not isinstance(value, int | float) or not ok(value):
        raise ValueError(f"{key} of {name} must be {what}")


def _check_surprise(configs: dict) -> None:
    for name, config in configs.items():
        share = config["select"].get("surprise", 0)
        _check_number(
            share, name, "select.surprise", lambda v: 0 <= v <= 1, "a number in 0..1"
        )


def _check_scene(configs: dict) -> None:
    for name, config in configs.items():
        select = config["select"]
        if "scene_gap_s" not in select and "per_scene" not in select:
            continue
        gap = select.get("scene_gap_s")
        _check_number(
            gap, name, "select.scene_gap_s", lambda v: v > 0, "a positive number"
        )
        cap = select.get("per_scene")
        _check_number(
            cap,
            name,
            "select.per_scene",
            lambda v: isinstance(v, int) and v > 0,
            "a positive integer",
        )


def _check_tau(configs: dict) -> None:
    for name, config in configs.items():
        if "motives" not in config:
            continue
        for key in ("tau", "copy"):
            _check_number(
                config["motives"].get(key),
                name,
                f"motives.{key}",
                lambda v: 0 < v <= 1,
                "a number in (0, 1]",
            )


def _check_copies(params: dict) -> None:
    _check_number(
        params.get("copies", {}).get("cos", COPY_COS),
        "params",
        "copies.cos",
        lambda v: 0 < v <= 1,
        "a number in (0, 1]",
    )


def _check_names(names: list) -> None:
    bad = [n for n in names if not VARIANT.fullmatch(str(n))]
    if bad:
        raise ValueError(f"bad variant name {bad[0]!r}")


def _check_training(
    manifest: pd.DataFrame, params: dict, year: int, config: dict, target: str = ""
) -> None:
    names = _names(params, year, config, target)
    missing = [y for y in (year, *names) if y not in params["years"]]
    if missing:
        raise ValueError(f"{missing} must be in years {params['years']}")
    labeled = [n for n in names if _favorites(manifest, params, n)]
    check_training(names, labeled)


def _check_year(manifest: pd.DataFrame, params: dict, year: int, config: dict) -> None:
    _check_training(manifest, params, year, config)
    check_target(year, int(params["k"]), _favorites(manifest, params, year))


def _check_evaluate(manifest: pd.DataFrame, params: dict, configs: dict) -> None:
    books = params["books"]["book_years"]
    tests = check_backtest(books, params["assisted"]["assisted_years"])
    for config in configs.values():
        for year in tests:
            _check_training(manifest, params, year, config, "evaluate")


def _write_select(
    state: Path,
    year: int,
    ids: np.ndarray,
    summary: dict,
    photos: pd.DataFrame,
    same: pd.DataFrame,
) -> None:
    outdir = state / "select"
    outdir.mkdir(parents=True, exist_ok=True)
    (outdir / f"{year}.txt").write_text("".join(f"{i}\n" for i in ids))
    (outdir / f"{year}.json").write_text(json.dumps(summary, indent=1))
    trips = table(year, summary["trips"], summary["outside_trips"])
    (outdir / f"{year}.trips.txt").write_text(trips + "\n")
    photos.to_csv(outdir / f"{year}.photos.tsv", sep="\t", index=False)
    same.to_csv(outdir / f"{year}.copies.tsv", sep="\t", index=False)
    slot = photos.set_index("fileid")["slot"]
    write_shown(
        outdir / f"{year}.shown.tsv",
        ids,
        slot.loc[ids].to_numpy(),
        datetime.now(UTC).date().isoformat(),
    )


# %% Public functions
def split(
    manifest: pd.DataFrame, year: int, state: Path, window: tuple[str, str] | None
) -> None:
    """Write the list, meta and label files of one year and print a line.

    Parameters
    ----------
    manifest : pd.DataFrame
        Output of :func:`photosieve.data.read_manifest`.
    year : int
        Calendar year.
    state : Path
        State directory; the files go to ``split/``.
    window : tuple[str, str] | None
        First and last day to keep, or ``None`` for the whole year.
    """
    n = split_year(manifest, year, state / "split", window)
    extent = f" from {window[0]} to {window[1]}" if window else ""
    print(f"split {year}: {n} photos{extent}")


def embed_year(
    year: int,
    state: Path,
    features: dict,
    get_embedder: Callable[[], Embedder],
    keep: pd.DataFrame,
    every: float = CHECKPOINT_SECONDS,
    clock: Callable[[], float] = time.monotonic,
) -> None:
    """Embed the photos of one year that the cache does not hold.

    The cache is ``embed/<year>.npz``. A row is reused when its fileid,
    etag and preview path match and the file holds the same model hash and
    features version. A file that cannot be read is recomputed in full with
    a warning on stderr. Examples are a file that lacks a key or is cut off.
    The file is written again at most every ``every`` seconds while the
    embedding runs, and at the end. After that write, the run fails when more
    than half of the previews of the list have no embedding. The file keeps the
    rows that were reused, then the new rows.

    Parameters
    ----------
    year : int
        Calendar year.
    state : Path
        State directory with ``split/<year>.list.tsv``.
    features : dict
        ``previews``, ``model_sha256`` and ``features_version``.
    get_embedder : Callable[[], Embedder]
        Builds the embedder. It is called once, only when a photo needs an
        embedding or when no photo has one, for the width of the result.
    keep : pd.DataFrame
        Keys of all photos of the year in the manifest. The file keeps their
        rows, also when a window has cut them from the list.
    every : float, optional
        Seconds between two checkpoints. By default ``CHECKPOINT_SECONDS``.
    clock : Callable[[], float], optional
        Source of the time in seconds. By default ``time.monotonic``.
    """
    files = read_list(state / "split" / f"{year}.list.tsv")
    out = state / "embed" / f"{year}.npz"
    sha256, version = features["model_sha256"], int(features["features_version"])
    cached, cached_emb = _load_embed(out, sha256, version)
    hit = _isin(cached, keep)
    kept, kept_emb = cached[hit].reset_index(drop=True), cached_emb[hit]
    todo = _todo(files, kept)
    print(f"embed {year}: {len(kept)} reused, {len(todo)} to embed", flush=True)

    def save(ids: list[int], chunks: list[np.ndarray]) -> None:
        keys = pd.concat([kept, _keys_of(todo, ids)], ignore_index=True)
        parts = [e for e in (kept_emb, *chunks) if len(e)]
        emb = (
            np.concatenate(parts)
            if parts
            else np.zeros((0, get_embedder().dim), np.float32)
        )
        _save_embed(out, sha256, version, keys, emb)

    if not len(todo):
        save([], [])
        return
    start = clock()
    embedder = get_embedder()
    ids, emb = embed_table(
        todo,
        Path(features["previews"]),
        embedder,
        progress_printer(str(year)),
        _throttled(save, every, clock),
    )
    save(ids.tolist(), [emb])
    print(f"embed {year}: {len(ids)} photos in {clock() - start:.0f} s")
    check_unreadable(files, int(_isin(kept, files).sum()) + len(ids))


def quality_year(year: int, state: Path, features: dict, keep: pd.DataFrame) -> None:
    """Compute the quality features of the photos that the cache does not hold.

    The cache is ``quality/<year>.feather``. It follows :func:`embed_year`, with
    ``features_version`` as its only version. The run fails when more than half
    of the previews have no features.

    Parameters
    ----------
    year : int
        Calendar year.
    state : Path
        State directory with ``split/<year>.list.tsv``.
    features : dict
        ``previews`` and ``features_version``.
    keep : pd.DataFrame
        Keys of all photos of the year in the manifest.
    """
    files = read_list(state / "split" / f"{year}.list.tsv")
    out = state / "quality" / f"{year}.feather"
    version = int(features["features_version"])
    cached = _load_quality(out, version)
    kept = cached[_isin(cached, keep)]
    todo = _todo(files, kept)
    print(f"quality {year}: {len(kept)} reused, {len(todo)} to compute", flush=True)
    computed = quality_table(todo, Path(features["previews"]))
    computed = computed.merge(todo[KEYS], on="fileid").assign(features_version=version)
    parts = [p for p in (kept, computed) if len(p)]
    result = pd.concat(parts or [computed], ignore_index=True)
    _replace(out, lambda tmp: result[QUALITY_FILE].to_feather(tmp))
    check_unreadable(files, int(_isin(result, files).sum()))


def select_year(year: int, state: Path, params: dict, config: dict) -> None:
    """Rank one year and write ``select/<year>.*``.

    The files are ``txt``, ``json``, ``trips.txt``, ``photos.tsv``,
    ``shown.tsv`` (see :mod:`photosieve.transparency`) and ``copies.tsv``
    (see :mod:`photosieve.copies`).

    Parameters
    ----------
    year : int
        Year to rank.
    state : Path
        State directory with the split, embed and quality files.
    params : dict
        Content of ``params.yaml``: ``books``, ``variant``, ``k`` and the
        optional ``copies.cos``.
    config : dict
        Variant config with the trip overrides.
    """
    books = params["books"]["book_years"]
    names = _names(params, year, config)
    years = {y: load_year(state, y) for y in {year, *names}}
    ids, summary, photos = plan(years, year, books, config, int(params["k"]))
    summary = {"variant": params["variant"], **summary}
    target = years[year]
    cos = params.get("copies", {}).get("cos", COPY_COS)
    _write_select(
        state, year, ids, summary, photos, copies(target.meta, target.emb, cos)
    )
    print(
        f"select {year}: {summary['selected']} of {summary['ranked']} photos, "
        f"{summary['kept_favorites']} favorites kept, "
        f"{len(summary['missing'])} without preview, "
        f"{len(summary['trips'])} trips"
    )


def evaluate_variants(
    state: Path, params: dict, configs: dict, used: list[int]
) -> None:
    """Run the backtest of each variant and write ``evaluate/<variant>.{json,txt}``.

    Parameters
    ----------
    state : Path
        State directory with the split, embed and quality files.
    params : dict
        Content of ``params.yaml``: ``books`` and ``assisted``.
    configs : dict
        Variant name to variant config with the trip overrides.
    used : list[int]
        Years to load: the test years and their training years.
    """
    books = params["books"]["book_years"]
    assisted = params["assisted"]["assisted_years"]
    years = {y: load_year(state, y) for y in used}
    outdir = state / "evaluate"
    outdir.mkdir(parents=True, exist_ok=True)
    for name, config in configs.items():
        result = backtest(years, books, assisted, config)
        summary = {"variant": name, "trips": config.get("trips"), **result}
        (outdir / f"{name}.json").write_text(json.dumps(summary, indent=1))
        text = report(name, result)
        (outdir / f"{name}.txt").write_text(text + "\n")
        print(text)


def run(target: str, src: Path, state: Path) -> int:
    """Run the pipeline for one target.

    After the target, the years of the optional ``embed`` list that the
    target did not use get split, embed and quality.

    Parameters
    ----------
    target : str
        A year or ``evaluate``.
    src : Path
        Image directory with ``params/``.
    state : Path
        State directory with ``params.yaml`` and ``export/manifest.tsv``.

    Returns
    -------
    int
        0 on success, 2 when a variant name or the config does not fit the target.
    """
    params = yaml.safe_load((state / "params.yaml").read_text())
    params["window"] = params.get("window") or {}
    features = yaml.safe_load((src / "params" / "features.yaml").read_text())[
        "features"
    ]
    names = params["variants"] if target == "evaluate" else [params["variant"]]
    manifest = read_manifest(state / "export" / "manifest.tsv")
    try:
        _check_names(names)
        embed = _embed_years(manifest, params)
        configs = {
            n: with_overrides(
                yaml.safe_load((src / "params" / f"{n}.yaml").read_text()), params
            )
            for n in names
        }
        _check_copies(params)
        _check_surprise(configs)
        _check_tau(configs)
        _check_scene(configs)
        if target == "evaluate":
            _check_evaluate(manifest, params, configs)
        else:
            _check_year(manifest, params, int(target), configs[params["variant"]])
    except ValueError as err:
        print(f"photosieve: {err}", file=sys.stderr)
        return 2
    get_embedder = functools.cache(
        lambda: make_embedder(
            features["embedder"], Path(features["weights"]), features["model_sha256"]
        )
    )
    used = _used(params, _targets(params, target), configs)

    def prepare(year: int) -> None:
        split(manifest, year, state, _window(params["window"], year))
        keep = year_rows(manifest, year)[KEYS]
        embed_year(year, state, features, get_embedder, keep=keep)
        quality_year(year, state, features, keep)

    for year in used:
        prepare(year)
    if target == "evaluate":
        evaluate_variants(state, params, configs, used)
    else:
        select_year(int(target), state, params, configs[params["variant"]])
    for year in embed:
        if year not in used:
            prepare(year)
    return 0


def main(argv: list[str] | None = None) -> int:
    """Parse the target and run it in the current directory.

    Parameters
    ----------
    argv : list[str] or None, optional
        Arguments; ``None`` reads ``sys.argv``. By default ``None``.

    Returns
    -------
    int
        Exit code.
    """
    parser = argparse.ArgumentParser(prog="photosieve.run", description=__doc__)
    parser.add_argument("target", help="<year> or evaluate")
    target = parser.parse_args(argv).target
    if not TARGET.fullmatch(target):
        parser.error("target must be <year> or evaluate")
    src = Path(os.environ.get("PHOTOSIEVE_SRC", "/opt/photosieve"))
    return run(target, src, Path.cwd())


if __name__ == "__main__":
    sys.exit(main())
