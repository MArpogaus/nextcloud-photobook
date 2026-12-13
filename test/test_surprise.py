"""Tests of the surprise picks in photosieve.models.choose_slots."""

import numpy as np
import pandas as pd

from photosieve.models import Ranker, choose, choose_slots, select
from photosieve.surprise import surprise
from photosieve.trips import TripRule, detect, events

EXPLOIT = Ranker(rule=None, pipeline=None, years=[])
SHARP = {fileid: 1.0 if fileid % 2 == 0 else 10.0 for fileid in range(1, 19)}


def _meta(fileids, days, sharp):
    taken = [
        pd.Timestamp("2024-01-01") + pd.Timedelta(days=d, hours=10, minutes=i)
        for i, d in enumerate(days)
    ]
    return pd.DataFrame(
        {
            "fileid": fileids,
            "datetaken": taken,
            "lat": np.nan,
            "lon": np.nan,
            "place": "",
            "sharpness": [sharp[f] for f in fileids],
        }
    )


def _year():
    fileids = list(range(1, 19))
    days = [(f - 1) // 6 for f in fileids]
    meta = _meta(fileids, days, SHARP)
    score = 20.0 - meta["fileid"].to_numpy()
    return meta, score, meta["fileid"].to_numpy() // 2


def _event(meta):
    return events(meta, detect(meta, TripRule()))


def _config(share):
    return {"select": {"per_moment": True, "surprise": share}, "train": {"seed": 3}}


def test_surprise_zero_is_the_plain_selection():
    """Surprise 0 and a missing key give the picks of select, in the same order."""
    meta, score, group = _year()
    plain = select(meta["fileid"].to_numpy(), score, group, 7, True)
    config = _config(0)
    event = _event(meta)
    got = choose(EXPLOIT, meta, score, group, event, 7, config)
    np.testing.assert_array_equal(got, plain)
    del config["select"]["surprise"]
    got = choose(EXPLOIT, meta, score, group, event, 7, config)
    np.testing.assert_array_equal(got, plain)


def test_budget_comes_from_the_remainder():
    """With 2 kept photos, K 10 and s 0.5 the budget is 4, not 5."""
    meta, score, _ = _year()
    group = meta["fileid"].to_numpy()
    keep = np.array([17, 18])
    ids, slots = choose_slots(
        EXPLOIT, meta, score, group, _event(meta), 10, _config(0.5), keep, 2024
    )
    assert (slots == "kept").sum() == 2
    assert (slots == "surprise").sum() == 4
    assert (slots == "exploit").sum() == 4
    assert len(ids) == 10


def test_more_kept_than_k_draws_nothing():
    """Kept photos above K leave no place: the budget is 0, not negative."""
    meta, score, group = _year()
    group = meta["fileid"].to_numpy()
    keep = np.arange(1, 13)
    ids, slots = choose_slots(
        EXPLOIT, meta, score, group, _event(meta), 10, _config(0.5), keep, 2024
    )
    np.testing.assert_array_equal(np.sort(ids), keep)
    assert set(slots) == {"kept"}


def test_picks_cover_distinct_groups():
    """A surprise pick never shares its group with another pick."""
    meta, score, group = _year()
    ids, _ = choose_slots(
        EXPLOIT, meta, score, group, _event(meta), 6, _config(0.5), None, 2024
    )
    label = dict(zip(meta["fileid"], group, strict=True))
    groups = [label[i] for i in ids]
    assert len(groups) == len(set(groups))


def test_quality_floor():
    """Only best shots at or above the median sharpness are drawn."""
    meta, score, group = _year()
    group = meta["fileid"].to_numpy()
    ids, slots = choose_slots(
        EXPLOIT, meta, score, group, _event(meta), 10, _config(0.6), None, 2024
    )
    drawn = ids[slots == "surprise"]
    assert len(drawn) == 6
    assert all(SHARP[i] >= np.median(list(SHARP.values())) for i in drawn)


def test_key_stability():
    """A kept photo on a new, earlier day leaves the other surprise picks alone."""
    meta, score, group = _year()
    group = meta["fileid"].to_numpy()
    ids, slots = choose_slots(
        EXPLOIT, meta, score, group, _event(meta), 10, _config(0.5), None, 2024
    )
    sharp = {**SHARP, 100: 10.0}
    fileids = [100, *meta["fileid"]]
    days = [-1, *((f - 1) // 6 for f in meta["fileid"])]
    more = _meta(fileids, days, sharp)
    more_score = np.r_[0.0, score]
    more_group = np.r_[100, group]
    keep = np.array([100])
    got, got_slots = choose_slots(
        EXPLOIT,
        more,
        more_score,
        more_group,
        _event(more),
        11,
        _config(0.5),
        keep,
        2024,
    )
    np.testing.assert_array_equal(
        got[got_slots == "surprise"], ids[slots == "surprise"]
    )


def _draw(fileid, score, group, event, quality, budget, seed=3, year=2024):
    none = np.zeros(0, dtype=np.int64)
    return surprise(fileid, score, group, event, quality, none, budget, seed, year)


def test_best_shot_is_the_top_score():
    """The photo with the top score stands for its group, not the lowest."""
    fileid = np.array([1, 2, 3, 4, 5])
    group = np.array([7, 7, 3, 4, 5])
    score = np.array([1.0, 9.0, 1.0, 1.0, 1.0])
    quality = np.array([10.0, 0.0, 5.0, 5.0, 5.0])
    got = _draw(fileid, score, group, np.zeros(5, int), quality, 5)
    assert 1 not in got
    assert 2 not in got
    score = np.array([9.0, 1.0, 1.0, 1.0, 1.0])
    got = _draw(fileid, score, group, np.zeros(5, int), quality, 5)
    assert 1 in got
    assert 2 not in got


def test_floor_is_the_median_not_the_mean():
    """Photos at the median qualify when a few sharp ones lift the mean."""
    fileid = np.arange(1, 6)
    quality = np.array([1.0, 1.0, 1.0, 1.0, 100.0])
    got = _draw(fileid, np.zeros(5), fileid, np.zeros(5, int), quality, 5)
    assert sorted(got) == [1, 2, 3, 4, 5]


def _reference(fileid, score, group, event, budget, seed, year):
    best = {}
    for g in np.unique(group):
        rows = np.flatnonzero(group == g)
        top = rows[np.lexsort((fileid[rows], -score[rows]))[0]]
        key = np.random.default_rng([seed, year, int(fileid[rows].min())]).random()
        best[g] = (key, event[top], fileid[top])
    rounds = {}
    for key, e, f in sorted(best.values()):
        rounds.setdefault(e, []).append((key, f))
    turns = sorted(
        (turn, key, f)
        for picks in rounds.values()
        for turn, (key, f) in enumerate(picks)
    )
    return [f for _, _, f in turns][:budget]


def test_draw_goes_round_by_round_over_the_events():
    """The draw takes the smallest key of each event, then the next ones."""
    fileid = np.arange(1, 25)
    group = (fileid - 1) // 2
    event = np.array([2, 0, 1, 0, 0, 2, 0, 1, 0, 0, 1, 0])[group]
    score = np.sin(fileid * 1.7)
    quality = np.ones(24)
    for seed in (3, 4):
        want = _reference(fileid, score, group, event, 12, seed, 2024)
        for budget in (12, 5):
            got = _draw(fileid, score, group, event, quality, budget, seed)
            assert list(got) == want[:budget]
