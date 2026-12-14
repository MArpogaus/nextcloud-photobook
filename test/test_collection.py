"""Tests of photosieve.collection: the entries of params.yaml and the picks."""

from dataclasses import replace

import numpy as np
import pytest
import yaml
from conftest import REPO, variant

from photosieve import collection as module
from photosieve import models, trips
from photosieve.collection import Collection, FilterError, find, pick

BOOK = {
    "name": "book",
    "filter": {"year": 2024},
    "size": 0,
    "spread": "variant",
    "output": "2024",
}
TRIP = {
    "name": "trip",
    "filter": {"trip": "2024-03-02"},
    "size": 12,
    "spread": "days",
    "output": "trip-2024",
}


def _params(*entries):
    return {"collections": list(entries)}


class TestFind:
    """The collections block is checked before any work."""

    def test_template_holds_book_and_trip(self):
        """The params.yaml template holds the yearly book and one trip."""
        params = yaml.safe_load((REPO / "params.yaml").read_text())
        assert find(params, "book") == Collection(
            "book", 2026, None, 0, "variant", "2026"
        )
        assert find(params, "trip") == Collection(
            "trip", 2026, "2026-11-06", 40, "days", "trip-2026-11-06"
        )

    def test_entries_parse(self):
        """Both template kinds parse into their fields."""
        params = _params(BOOK, TRIP)
        assert find(params, "book") == Collection(
            "book", 2024, None, 0, "variant", "2024"
        )
        assert find(params, "trip") == Collection(
            "trip", 2024, "2024-03-02", 12, "days", "trip-2024"
        )

    def test_unquoted_date_and_number_parse(self):
        """YAML dates and numbers are read like the quoted strings."""
        import yaml

        params = yaml.safe_load(
            "collections:\n"
            "- {name: t, filter: {trip: 2024-03-02}, size: 3, spread: days,"
            " output: 2024}\n"
        )
        assert find(params, "t") == Collection(
            "t", 2024, "2024-03-02", 3, "days", "2024"
        )

    @pytest.mark.parametrize(
        ("change", "message"),
        [
            ({"filter": {"year": "2024"}}, "filter of collection book must be"),
            ({"filter": {"year": True}}, "filter of collection book must be"),
            ({"filter": {"year": 24}}, "filter of collection book must be"),
            ({"filter": {"trip": "2024-02-30"}}, "filter of collection book must be"),
            ({"filter": {"trip": "20240302"}}, "filter of collection book must be"),
            ({"filter": {"year": 2024, "trip": "2024-03-02"}}, "must be year"),
            ({"filter": {"place": "x"}}, "filter of collection book must be"),
            ({"filter": 2024}, "filter of collection book must be"),
            ({"size": 501}, "size of collection book must be in 0..500"),
            ({"size": -1}, "size of collection book must be in 0..500"),
            ({"size": 1.5}, "size of collection book must be in 0..500"),
            ({"size": True}, "size of collection book must be in 0..500"),
            ({"spread": "even"}, "spread of collection book must be variant or days"),
            ({"output": "../x"}, "bad output name '../x' of collection book"),
            ({"output": ""}, "bad output name '' of collection book"),
            ({"name": "Book"}, "bad collection name 'Book'"),
        ],
    )
    def test_bad_entry_fails(self, change, message):
        """Each field is checked: filter, size, spread and both names."""
        with pytest.raises(ValueError, match=message):
            find(_params({**BOOK, **change}), BOOK.get("name"))

    def test_trip_needs_a_size(self):
        """A trip has no default size."""
        with pytest.raises(
            ValueError, match=r"size of collection trip must be in 1\.\.500"
        ):
            find(_params({**TRIP, "size": 0}), "trip")

    @pytest.mark.parametrize("entry", [{**BOOK, "extra": 1}, {"name": "book"}, "book"])
    def test_entry_needs_exactly_the_fields(self, entry):
        """An entry with a missing or an unknown key fails."""
        with pytest.raises(ValueError, match="needs exactly the keys"):
            find(_params(entry), "book")

    @pytest.mark.parametrize("block", [None, [], {"book": BOOK}])
    def test_block_must_be_a_list(self, block):
        """No list of entries fails."""
        with pytest.raises(ValueError, match="collections must be a list"):
            find({"collections": block}, "book")

    @pytest.mark.parametrize(
        ("other", "field"),
        [({**TRIP, "name": "book"}, "name"), ({**TRIP, "output": "2024"}, "output")],
    )
    def test_names_and_outputs_are_unique(self, other, field):
        """Two entries may share neither a name nor an output name."""
        with pytest.raises(ValueError, match=f"two collections have the {field}"):
            find(_params(BOOK, other), "book")

    def test_unknown_name_lists_the_known_ones(self):
        """A name that no entry has fails with the names of the entries."""
        with pytest.raises(ValueError, match="no collection 'x'; the collections are"):
            find(_params(BOOK, TRIP), "x")


@pytest.fixture(scope="module")
def setting(trip_years, trip_library):
    """Return the years with trips, the book years, the config and the first trip."""
    truth = trip_library[1]
    books, year = truth["years"][:-1], truth["years"][-1]
    config = variant("moment")
    target = trip_years[year]
    found = trips.detect(target.meta, trips.TripRule.from_config(config))
    assert len(found) > 0
    return trip_years, books, config, found.iloc[0]


def _trip(found, size, spread="days"):
    return Collection("t", int(found["start"][:4]), found["end"], size, spread, "t")


class TestPick:
    """A collection ranks the whole year and picks among its filter."""

    def test_book_is_the_plan(self, setting):
        """The whole year with the spread variant is the yearly plan."""
        years, books, config, _ = setting
        year = max(years)
        ids, summary, table = pick(
            years, Collection("b", year, None, 30, "variant", "b"), books, config
        )
        want, info, photos = models.plan(years, year, books, config, 30)
        np.testing.assert_array_equal(ids, want)
        assert summary == info
        assert table.equals(photos)

    def test_trip_picks_only_its_days(self, setting):
        """Every pick of a trip lies on its days; the table holds the trip only."""
        years, books, config, found = setting
        year = int(found["start"][:4])
        ids, summary, table = pick(years, _trip(found, 10), books, config)
        meta = years[year].meta.set_index("fileid").loc[ids].reset_index()
        assert 0 < len(ids) <= 10
        assert all(found["start"] <= d <= found["end"] for d in trips.day_of(meta))
        assert summary["trip"] == found["end"]
        assert sum(summary["days"].values()) == len(ids) == summary["selected"]
        assert len(table) == found["photos"]
        assert set(table.loc[table["slot"] != "empty", "fileid"]) == set(ids)

    def test_each_day_gets_its_share(self, setting):
        """With one place per day and no favorites, every day gets one pick."""
        years, books, config, found = setting
        year = int(found["start"][:4])
        target = years[year]
        blank = {**years, year: replace(target, favorite=target.favorite & False)}
        day = trips.day_of(target.meta)
        shot = sorted(set(day[(day >= found["start"]) & (day <= found["end"])]))
        _, summary, _ = pick(blank, _trip(found, len(shot)), books, config)
        assert summary["days"] == dict.fromkeys(shot, 1)

    def test_favorites_of_the_trip_stay(self, setting):
        """Favorites inside the trip are kept and count toward the size."""
        years, books, config, found = setting
        year = int(found["start"][:4])
        target = years[year]
        day = trips.day_of(target.meta)
        inside = (day >= found["start"]) & (day <= found["end"])
        favorite = target.fileid[inside & target.favorite]
        ids, summary, _ = pick(years, _trip(found, 10), books, config)
        assert summary["kept_favorites"] == len(favorite)
        assert set(favorite) <= set(ids)

    @pytest.mark.parametrize("spread", ["variant", "days"])
    def test_other_combinations_pick(self, setting, spread):
        """A trip with the variant spread and a year with the days spread work too."""
        years, books, config, found = setting
        year = int(found["start"][:4])
        trip = _trip(found, 8, "variant")
        whole = Collection("y", year, None, 40, "days", "y")
        ids, summary, _ = pick(
            years, trip if spread == "variant" else whole, books, config
        )
        assert len(ids) == summary["selected"]
        assert 0 < len(ids) <= (8 if spread == "variant" else 40)

    def test_day_outside_trips_fails(self, setting):
        """A day that no trip holds stops the pick before the fit."""
        years, books, config, found = setting
        year = int(found["start"][:4])
        day = f"{year}-12-31"
        collection = Collection("t", year, day, 5, "days", "t")
        with pytest.raises(FilterError, match=f"no trip of {year} holds {day}"):
            pick(years, collection, books, config)

    def test_too_many_favorites_fail(self, setting, monkeypatch):
        """More favorites in the filter than K_MAX stop the pick."""
        years, books, config, found = setting
        target = years[int(found["start"][:4])]
        day = trips.day_of(target.meta)
        inside = (day >= found["start"]) & (day <= found["end"])
        n = int((target.favorite & inside).sum())
        assert n > 0
        monkeypatch.setattr(module, "K_MAX", n - 1)
        message = f"{n} favorites in collection t, more than {n - 1}"
        with pytest.raises(FilterError, match=message):
            pick(years, _trip(found, 5), books, config)
