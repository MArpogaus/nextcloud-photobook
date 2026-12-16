"""Tests of photosieve.feed: the scopes, the scores, the views and the files."""

import json
import re
import shutil
import sqlite3
from contextlib import closing

import numpy as np
import pandas as pd
import pytest
import yaml
from conftest import MODEL, REPO, variant

from photosieve import data, feed, index, run
from photosieve.feed import Scope, User, read_scopes, read_user

YEAR = {"name": "year", "by": "year", "min_photos": 1, "size": 30, "spread": "top"}
FEED = yaml.safe_load((REPO / "params" / "feed.yaml").read_text())
TEMPLATE = yaml.safe_load((REPO / "scopes.yaml").read_text())


def _content(*entries):
    return {"scopes": list(entries)}


def _structure(target, config=None):
    score = feed.quality_score(target.meta)
    return feed.structure(target, score, "quality", config or variant("moment"), FEED)


@pytest.fixture
def home(state, library, tmp_path):
    """A copy of the session state, with params for all years of the library."""
    root = tmp_path / "state"
    shutil.copytree(state, root)
    years = library[1]["years"]
    params = {
        "years": list(years),
        "window": {},
        "books": {"book_years": list(years[:-1])},
        "assisted": {"assisted_years": []},
        "variant": "moment",
    }
    return root, params, years


def _scopes():
    return read_scopes(TEMPLATE)


def _make(root, params, years):
    config = variant("moment")
    return run.make_feed(root, params, config, FEED, list(years), MODEL, _scopes())


class TestReadScopes:
    """The scopes of a user are checked before any work."""

    def test_template_parses(self):
        """The template scopes.yaml of the repository holds 4 valid scopes."""
        found = read_scopes(yaml.safe_load((REPO / "scopes.yaml").read_text()))
        assert [s.by for s in found] == ["year", "trip", "month", "place"]

    def test_entry_parses(self):
        """An entry parses into its fields."""
        assert read_scopes(_content(YEAR)) == [Scope("year", "year", 1, 30, "top")]

    @pytest.mark.parametrize(
        ("change", "message"),
        [
            ({"by": "week"}, "by of scope year must be year, trip, month or place"),
            ({"by": None}, "by of scope year must be year, trip, month or place"),
            ({"size": 0}, r"size of scope year must be in 1\.\.500"),
            ({"size": 501}, r"size of scope year must be in 1\.\.500"),
            ({"size": True}, r"size of scope year must be in 1\.\.500"),
            ({"size": 2.0}, r"size of scope year must be in 1\.\.500"),
            ({"min_photos": 0}, r"min_photos of scope year must be in 1\.\.100000"),
            ({"spread": "variant"}, "spread of scope year must be top or days"),
            ({"name": "Year"}, "bad scope name 'Year'"),
            ({"name": "a:b"}, "bad scope name 'a:b'"),
        ],
    )
    def test_bad_entry_fails(self, change, message):
        """Each field is checked: name, by, min_photos, size and spread."""
        with pytest.raises(ValueError, match=message):
            read_scopes(_content({**YEAR, **change}))

    @pytest.mark.parametrize(
        ("entry", "has"),
        [
            ({**YEAR, "extra": 1}, "by, extra, min_photos, name, size, spread"),
            ({"name": "year"}, "name"),
            ("year", "none"),
        ],
    )
    def test_wrong_keys_fail(self, entry, has):
        """An entry needs exactly the 5 keys."""
        with pytest.raises(ValueError, match=f"it has {has}$"):
            read_scopes(_content(entry))

    @pytest.mark.parametrize(
        ("content", "message"),
        [
            (None, "scopes.yaml must hold exactly the key scopes"),
            ([YEAR], "scopes.yaml must hold exactly the key scopes"),
            ({"scopes": [YEAR], "x": 1}, "scopes.yaml must hold exactly the key"),
            ({"scopes": []}, "scopes must be a list of 1 to 50 entries"),
            ({"scopes": YEAR}, "scopes must be a list of 1 to 50 entries"),
            ({"scopes": [YEAR] * 51}, "scopes must be a list of 1 to 50 entries"),
            ({"scopes": [YEAR, YEAR]}, "two scopes have the name 'year'"),
        ],
    )
    def test_bad_file_fails(self, content, message):
        """The file holds one list of 1 to 50 entries with unique names."""
        with pytest.raises(ValueError, match=message):
            read_scopes(content)


class TestReadUser:
    """The file of a user may leave out each key."""

    def test_empty_file_gives_the_template(self):
        """An empty file gives the template scopes and no years."""
        assert read_user(None, TEMPLATE) == User(read_scopes(TEMPLATE), None, None)

    def test_own_scopes_and_years(self):
        """Own scopes replace the template; the years come sorted."""
        content = {"scopes": [YEAR], "book_years": [2024, 2022], "assisted_years": []}
        assert read_user(content, TEMPLATE) == User(
            [Scope("year", "year", 1, 30, "top")], [2022, 2024], []
        )

    @pytest.mark.parametrize(
        ("content", "message"),
        [
            ([YEAR], "scopes.yaml must be a mapping with no other keys than scopes"),
            ({"scopez": [YEAR]}, "must be a mapping with no other keys than"),
            ({"scopes": []}, "scopes must be a list of 1 to 50 entries"),
            ({"book_years": 2024}, "book_years must be a list of at most 100"),
            ({"book_years": [2024, 2024]}, "book_years must be a list"),
            ({"book_years": [24]}, "book_years must be a list"),
            ({"book_years": [True]}, "book_years must be a list"),
            ({"assisted_years": ["2024"]}, "assisted_years must be a list"),
            ({"assisted_years": list(range(1900, 2001))}, "assisted_years must be"),
        ],
    )
    def test_bad_file_fails(self, content, message):
        """Unknown keys, bad scopes and bad years fail."""
        with pytest.raises(ValueError, match=message):
            read_user(content, TEMPLATE)


GOLDEN = json.loads((REPO / "test" / "golden" / "scopes.json").read_text())


class TestSharedRules:
    """The cases of test/golden/scopes.json; rueckschau checks the same cases."""

    def test_the_template_is_a_case(self):
        """The first case holds the template, so the app knows the defaults."""
        assert GOLDEN[0]["content"] == TEMPLATE

    @pytest.mark.parametrize("case", GOLDEN, ids=lambda case: case["case"])
    def test_case(self, case):
        """A case marked ok passes; each other case fails."""
        if case["ok"]:
            read_user(case["content"], TEMPLATE)
        else:
            with pytest.raises(ValueError, match=r"."):
                read_user(case["content"], TEMPLATE)


class TestUserParams:
    """The run reads the file of the user before the targets that use it."""

    def test_missing_file_gives_the_template(self, tmp_path):
        """Without scopes.yaml the user has the template scopes."""
        user = run._user(tmp_path, REPO)
        assert user == User(read_scopes(TEMPLATE), None, None)

    @pytest.mark.parametrize(
        ("text", "message"),
        [
            ("scopes: [", "scopes.yaml: while parsing"),
            ("scopes: []", "scopes.yaml: scopes must be a list"),
        ],
    )
    def test_broken_file_fails(self, tmp_path, text, message):
        """A broken file names scopes.yaml in the error."""
        (tmp_path / "scopes.yaml").write_text(text)
        with pytest.raises(ValueError, match=message):
            run._user(tmp_path, REPO)

    def test_years_of_the_user_replace_the_params(self):
        """Book and assisted years of the user replace those of params.yaml."""
        params = {
            "years": [2025],
            "books": {"book_years": [2020]},
            "assisted": {"assisted_years": [2020]},
        }
        user = User([], [2021, 2022], [2022])
        assert run._with_user(params, user) == {
            "years": [2021, 2022, 2025],
            "books": {"book_years": [2021, 2022]},
            "assisted": {"assisted_years": [2022]},
        }

    def test_no_years_keep_the_params(self):
        """A user without years keeps those of params.yaml."""
        params = {
            "years": [2025],
            "books": {"book_years": [2020]},
            "assisted": {"assisted_years": []},
        }
        assert run._with_user(params, User([], None, None)) == params


class TestQualityScore:
    """The quality score needs no favorites."""

    def test_sharp_face_and_exposure_count(self):
        """A sharper photo, a face and a good exposure each raise the score."""
        meta = pd.DataFrame(
            {
                "sharpness": [1.0, 2.0, 2.0, 2.0],
                "dark": [0.0, 0.0, 0.0, 0.9],
                "bright": [0.0, 0.0, 0.0, 0.0],
                "faces": [0, 0, 1, 1],
            }
        )
        score = feed.quality_score(meta)
        assert score[0] < score[1] < score[2]
        assert score[3] < score[2]
        assert ((score >= 0) & (score <= 1)).all()

    def test_empty_year(self):
        """A year without photos has no scores."""
        meta = pd.DataFrame({c: [] for c in ("sharpness", "dark", "bright", "faces")})
        assert feed.quality_score(meta).shape == (0,)


class TestStructure:
    """Bursts lie inside motives, and the views split each part."""

    def test_each_burst_lies_in_one_motive(self, years):
        """A burst never spans two motives."""
        s = _structure(years[max(years)])
        pairs = pd.DataFrame({"burst": s.burst, "motive": s.motive})
        assert (pairs.groupby("burst")["motive"].nunique() == 1).all()

    def test_views_split_the_part(self, years):
        """Each photo is a burst top, a favorite or a delete candidate."""
        target = years[max(years)]
        s = _structure(target)
        scope = Scope("year", "year", 1, 30, "top")
        found = feed.views(s, np.ones(len(target.fileid), dtype=bool), scope)
        delete = set(found["delete"].tolist())
        assert not delete & set(target.fileid[target.favorite].tolist())
        assert not delete & set(found["best"].tolist())
        tops = target.fileid[feed._top(np.arange(len(target.fileid)), s.burst, s)]
        assert delete | set(tops.tolist()) | set(
            target.fileid[target.favorite].tolist()
        ) == set(target.fileid.tolist())

    def test_best_is_one_per_motive_and_favorite_first(self, years):
        """Best holds one photo per motive; a liked motive shows a favorite."""
        target = years[max(years)]
        s = _structure(target)
        scope = Scope("year", "year", 1, 30, "top")
        found = feed.views(s, np.ones(len(target.fileid), dtype=bool), scope)
        row = pd.Series(np.arange(len(target.fileid)), index=target.fileid)
        rows = row.loc[found["best"]].to_numpy()
        assert len(np.unique(s.motive[rows])) == len(rows) == len(np.unique(s.motive))
        liked = np.unique(s.motive[target.favorite])
        shown = s.motive[rows][target.favorite[rows]]
        assert set(liked.tolist()) == set(shown.tolist())
        assert (np.diff(s.score[rows]) <= 0).all()

    def test_delete_is_worst_first(self, years):
        """The delete view starts with the lowest score."""
        target = years[max(years)]
        s = _structure(target)
        scope = Scope("year", "year", 1, 30, "top")
        found = feed.views(s, np.ones(len(target.fileid), dtype=bool), scope)
        score = pd.Series(s.score, index=target.fileid).loc[found["delete"]]
        assert (np.diff(score.to_numpy()) >= 0).all()

    @pytest.mark.parametrize("spread", ["top", "days"])
    def test_picks_keep_favorites_and_the_size(self, years, spread):
        """The picks hold the favorites first, at most the size."""
        target = years[max(years)]
        s = _structure(target)
        n_liked = int(target.favorite.sum())
        scope = Scope("year", "year", 1, n_liked + 5, spread)
        picks = feed.views(s, np.ones(len(target.fileid), dtype=bool), scope)["picks"]
        assert len(picks) <= scope.size
        liked = set(target.fileid[target.favorite].tolist())
        assert set(picks[:n_liked].tolist()) == liked


class TestParts:
    """A scope splits a year by its grouping."""

    def test_months_and_the_least_number(self, years):
        """Months are YYYY-MM; a part under min_photos makes no result."""
        target = years[max(years)]
        s = _structure(target)
        found = feed.parts(s, Scope("months", "month", 1, 10, "days"))
        assert all(re.fullmatch(rf"{target.year}-\d\d", k) for k, _, _ in found)
        assert sum(int(m.sum()) for _, m, _ in found) == len(target.fileid)
        sizes = sorted(int(m.sum()) for _, m, _ in found)
        cut = Scope("months", "month", sizes[-1], 10, "days")
        assert len(feed.parts(s, cut)) == sizes.count(sizes[-1])

    def test_trips_carry_the_start_and_the_place(self, trip_years):
        """A trip part has its start date as key and its place."""
        target = trip_years[max(trip_years)]
        s = _structure(target, variant("event"))
        found = feed.parts(s, Scope("trips", "trip", 1, 10, "days"))
        assert len(found) == len(s.trips) > 0
        for (key, mask, extra), row in zip(found, s.trips.itertuples(), strict=True):
            assert key == str(row.start)[:10]
            assert extra == {"place": str(row.place)}
            assert (s.trip[mask] >= 0).all()

    def test_places_have_a_hashed_key(self, trip_years):
        """A place part has the year and a hash of the name as key."""
        target = trip_years[max(trip_years)]
        s = _structure(target, variant("event"))
        found = feed.parts(s, Scope("places", "place", 1, 10, "top"))
        assert found
        for key, mask, extra in found:
            assert re.fullmatch(rf"{target.year}-[0-9a-f]{{12}}", key)
            assert set(target.meta["place"][mask]) == {extra["place"]}


class TestMakeFeed:
    """The target feed writes results.json and photos.tsv."""

    def test_quality_without_a_backtest(self, home, capsys):
        """Without a passed backtest every year has the quality score."""
        root, params, years = home
        assert _make(root, params, years) == 0
        summary = json.loads((root / "feed" / "results.json").read_text())
        assert summary["taste"] is False
        assert summary["scopes"] == TEMPLATE["scopes"]
        results = summary["results"]
        assert {r["score"] for r in results} == {"quality"}
        ids = [r["id"] for r in results]
        assert len(ids) == len(set(ids))
        assert {f"year:{y}" for y in years} <= set(ids)
        photos = pd.read_csv(root / "feed" / "photos.tsv", sep="\t")
        assert list(photos.columns) == list(feed.PHOTO_COLUMNS)
        for result in results:
            rows = photos[photos["result"] == result["id"]]
            for name in feed.VIEWS:
                ranks = rows[rows["view"] == name]["rank"].tolist()
                assert ranks == list(range(1, result["views"][name] + 1))
            picks = rows[rows["view"] == "picks"]
            if len(picks):
                assert result["cover"] == int(picks.iloc[0]["fileid"])
        assert re.fullmatch(
            r"feed: \d+ results in \d+ years, score quality",
            capsys.readouterr().out.strip(),
        )

    def test_taste_after_a_passed_backtest(self, home):
        """A passed backtest gives the taste score to years with a model."""
        root, params, years = home
        (root / "evaluate").mkdir(exist_ok=True)
        verdict = {"decision": {"pass": True}}
        (root / "evaluate" / "moment.json").write_text(json.dumps(verdict))
        assert _make(root, params, years) == 0
        results = json.loads((root / "feed" / "results.json").read_text())["results"]
        assert {r["score"] for r in results} == {"taste"}

    def test_failed_backtest_keeps_quality(self, home):
        """A failed backtest leaves the quality score."""
        root, params, years = home
        (root / "evaluate").mkdir(exist_ok=True)
        verdict = {"decision": {"pass": False}}
        (root / "evaluate" / "moment.json").write_text(json.dumps(verdict))
        assert _make(root, params, years) == 0
        summary = json.loads((root / "feed" / "results.json").read_text())
        assert {r["score"] for r in summary["results"]} == {"quality"}

    def test_ids_stay_across_runs(self, home):
        """Two runs on the same data give the same result ids."""
        root, params, years = home
        _make(root, params, years)
        first = (root / "feed" / "results.json").read_text()
        _make(root, params, years)
        assert (root / "feed" / "results.json").read_text() == first

    def test_driver_splits_and_checks_the_index(self, home, library):
        """The driver step splits the years with photos, then makes the feed."""
        root, params, years = home
        manifest = data.read_manifest(library[0] / "manifest.tsv")
        params = {**params, "years": [years[-1]]}
        assert run._feed(manifest, params, REPO, root, MODEL, _scopes()) == 0
        summary = json.loads((root / "feed" / "results.json").read_text())
        assert {r["year"] for r in summary["results"]} == set(years)

    def test_year_without_index_rows_waits(self, home, library, capsys):
        """A year with photos that have no index row makes no results yet."""
        root, params, years = home
        manifest = data.read_manifest(library[0] / "manifest.tsv")
        rows = manifest[(manifest["year"] == years[0]) & (manifest["preview"] != "")]
        first = rows["fileid"].tolist()
        with closing(sqlite3.connect(root / index.FILE)) as con:
            con.execute(f"DELETE FROM photo WHERE fileid = {int(first[0])}")
            con.commit()
        assert run._feed(manifest, params, REPO, root, MODEL, _scopes()) == 0
        assert f"feed: {years[0]} waits for the index; 1 photos have no row" in (
            capsys.readouterr().out
        )
        summary = json.loads((root / "feed" / "results.json").read_text())
        assert {r["year"] for r in summary["results"]} == set(years[1:])

    def test_index_in_another_directory(self, home, library, tmp_path, monkeypatch):
        """PHOTOSIEVE_INDEX_DIR moves the index out of the state directory."""
        root, params, years = home
        shared = tmp_path / "shared"
        shared.mkdir()
        (root / index.FILE).rename(shared / index.FILE)
        monkeypatch.setenv("PHOTOSIEVE_INDEX_DIR", str(shared))
        manifest = data.read_manifest(library[0] / "manifest.tsv")
        assert run._feed(manifest, params, REPO, root, MODEL, _scopes()) == 0
        assert not (root / index.FILE).exists()
        summary = json.loads((root / "feed" / "results.json").read_text())
        assert {r["year"] for r in summary["results"]} == set(years)

    def test_driver_rejects_a_bad_variant(self, home, library, capsys):
        """A variant name outside the name rule stops the target."""
        root, params, _ = home
        manifest = data.read_manifest(library[0] / "manifest.tsv")
        params = {**params, "variant": "../x"}
        assert run._feed(manifest, params, REPO, root, MODEL, _scopes()) == 2
        assert "bad variant name" in capsys.readouterr().err
