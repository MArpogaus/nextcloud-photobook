"""Tests of photobook.motives and the motive variant."""

import numpy as np
import pandas as pd
import pytest
from conftest import variant
from sklearn.cluster import AgglomerativeClustering

from photobook import models, motives
from photobook.data import YearData
from photobook.trips import TripRule, detect, events


def _unit(degrees):
    rad = np.radians(np.asarray(degrees, dtype=np.float64))
    return np.stack([np.cos(rad), np.sin(rad)], axis=1).astype(np.float32)


def _year(degrees, favorite, fileid=None):
    n = len(degrees)
    meta = pd.DataFrame(
        {
            "fileid": np.arange(1, n + 1) if fileid is None else fileid,
            "datetaken": pd.Timestamp("2020-05-01 10:00")
            + pd.to_timedelta(np.arange(n), unit="min"),
            "lat": np.nan,
            "lon": np.nan,
            "place": "",
        }
    )
    empty = np.zeros(0, dtype=np.int64)
    return YearData(2020, meta, _unit(degrees), np.asarray(favorite), empty, empty)


def _config(grid, share=0.05):
    return {"motives": {"max_fav_share": share, "grid": {"tau": grid}}}


class TestMotives:
    """Complete-linkage clusters inside an event."""

    def test_complete_linkage_splits_a_chain(self):
        """A chain A-B-C with A and C far apart is no single motive.

        A-B and B-C have a cosine of 0.94, A-C of 0.77. Single linkage joins
        all three at tau 0.9. Complete linkage keeps A and C apart.
        """
        emb = _unit([0, 20, 40])
        label = motives.motives(np.array([1, 2, 3]), emb, np.zeros(3, int), 0.9)
        assert len(set(label)) == 2
        assert label[0] != label[2]

    def test_id_is_the_smallest_fileid(self):
        """Every row carries the smallest fileid of its motive."""
        emb = _unit([0, 1, 90, 91])
        label = motives.motives(np.array([9, 4, 7, 2]), emb, np.zeros(4, int), 0.9)
        np.testing.assert_array_equal(label, [4, 4, 2, 2])

    def test_motives_stay_inside_events(self):
        """Identical photos of two events are two motives."""
        emb = _unit([0, 0])
        label = motives.motives(np.array([1, 2]), emb, np.array([0, 1]), 0.9)
        np.testing.assert_array_equal(label, [1, 2])

    def test_no_merge_keeps_every_photo_apart(self):
        """At ``NO_MERGE`` each photo is its own motive, even very alike ones."""
        emb = _unit([0, 1, 2, 3])
        fileid = np.array([5, 6, 7, 8])
        label = motives.motives(fileid, emb, np.zeros(4, int), motives.NO_MERGE)
        np.testing.assert_array_equal(label, fileid)

    def test_float32_copies_merge_at_no_merge(self):
        """Copies of one float32 vector are one motive, also at ``NO_MERGE``."""
        rng = np.random.default_rng(0)
        fileid, event = np.array([4, 5, 6]), np.zeros(3, int)
        for _ in range(200):
            v = rng.normal(size=64).astype(np.float32)
            emb = np.tile(v / np.linalg.norm(v), (3, 1))
            label = motives.motives(fileid, emb, event, motives.NO_MERGE)
            np.testing.assert_array_equal(label, [4, 4, 4])

    def test_two_unlike_photos_stay_apart(self):
        """Two photos with a low cosine are two motives; alike ones are one."""
        fileid = np.array([3, 8])
        event = np.zeros(2, int)
        apart = motives.motives(fileid, _unit([0, 90]), event, 0.9)
        np.testing.assert_array_equal(apart, [3, 8])
        joined = motives.motives(fileid, _unit([0, 1]), event, 0.9)
        np.testing.assert_array_equal(joined, [3, 3])

    def test_cosine_equal_to_tau_merges(self):
        """The threshold is inclusive: a pair with cosine tau is one motive."""
        emb = np.array([[1.0, 0.0], [0.5, 0.5]], dtype=np.float32)
        fileid, event = np.array([1, 2]), np.zeros(2, int)
        np.testing.assert_array_equal(motives.motives(fileid, emb, event, 0.5), [1, 1])
        np.testing.assert_array_equal(motives.motives(fileid, emb, event, 0.51), [1, 2])

    def test_labels_equal_sklearn_on_the_library(self, years, library):
        """Every grid tau gives the partition of sklearn's complete linkage."""
        _, truth = library
        config = variant("motive")
        rule = TripRule.from_config(config)
        for tau in config["motives"]["grid"]["tau"]:
            for name in truth["years"]:
                y = years[name]
                event = events(y.meta, detect(y.meta, rule))
                got = motives.motives(y.fileid, y.emb, event, tau)
                assert (got == _reference(y, event, tau)).all()


def _reference(y, event, tau):
    out = np.zeros(len(y.fileid), dtype=np.int64)
    for e in np.unique(event):
        rows = np.flatnonzero(event == e)
        emb = y.emb[rows]
        label = np.zeros(len(rows), dtype=np.int64)
        if len(rows) > 1:
            model = AgglomerativeClustering(
                n_clusters=None,
                metric="precomputed",
                linkage="complete",
                distance_threshold=1.0 - tau,
            )
            label = model.fit_predict(np.clip(1.0 - emb @ emb.T, 0.0, None))
        for c in np.unique(label):
            mine = rows[label == c]
            out[mine] = y.fileid[mine].min()
    return out


GRID = [0.95, 0.9, 0.5]


class TestFitTau:
    """The loosest tau that keeps favorites apart."""

    def _train(self):
        return [_year([0, 45, 120, 165], [True, True, False, False])]

    def test_smallest_allowed_tau(self):
        """Taus 0.95 and 0.9 are allowed; 0.5 puts both favorites together.

        The loosest allowed value is the smallest one, 0.9.
        """
        assert motives.fit_tau(self._train(), _config(GRID)) == 0.9

    def test_grid_order_does_not_matter(self):
        """The result does not depend on the order of the grid."""
        grid = sorted(GRID)[::-1]
        assert motives.fit_tau(self._train(), _config(grid)) == 0.9

    def test_none_allowed(self):
        """When every tau merges the favorites, no photos merge."""
        got = motives.fit_tau(self._train(), _config([0.5]))
        assert got == motives.NO_MERGE


class TestVariant:
    """The motive variant on the synthetic library."""

    def test_differs_from_event_by_the_motives_block(self):
        """Motive is the event variant plus a motives block and surprise."""
        motive, event = variant("motive"), variant("event")
        assert "motives" in motive
        assert motive["select"] == {**event["select"], "surprise": 0.2}
        drop = {"motives": None, "select": None}
        assert {**motive, **drop} == {**event, **drop}

    def test_picks_use_motives(self, years, library):
        """The fit stores tau and the picks hold one photo per motive."""
        _, truth = library
        year, books = truth["years"][-1], truth["years"][:-1]
        ids, info, _ = models.plan(years, year, books, variant("motive"), 40)
        target = years[year]
        assert info["tau"] is not None
        assert info["motives"] > 0
        keep = target.fileid[target.favorite]
        label = dict(zip(target.fileid, _group(years, year, books), strict=True))
        picked = [label[i] for i in ids if i not in set(keep)]
        assert len(picked) == len(set(picked))
        assert not {label[i] for i in keep} & set(picked)


def _group(years, year, books):
    config = variant("motive")
    names = models.training_years(year, books, int(config["train"]["n_years"]))
    ranker = models.fit([years[n] for n in names], config)
    target = years[year]
    moment, _ = ranker.score(target.meta, target.emb)
    event = events(target.meta, detect(target.meta, TripRule.from_config(config)))
    return models.groups(ranker, target.fileid, target.emb, moment, event)


@pytest.mark.parametrize("name", ["moment", "event", "topk"])
def test_other_variants_have_no_tau(years, library, name):
    """Variants without a motives block report no tau."""
    _, truth = library
    year, books = truth["years"][-1], truth["years"][:-1]
    _, info, _ = models.plan(years, year, books, variant(name), 40)
    assert "tau" not in info
