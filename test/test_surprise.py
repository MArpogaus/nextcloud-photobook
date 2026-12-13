"""Tests of the surprise picks in photobook.models.choose_slots."""

import numpy as np
import pandas as pd

from photobook.models import Ranker, choose, choose_slots, select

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


def _config(share):
    return {"select": {"per_moment": True, "surprise": share}, "train": {"seed": 3}}


def test_surprise_zero_is_the_plain_selection():
    """Surprise 0 and a missing key give the picks of select, in the same order."""
    meta, score, group = _year()
    plain = select(meta["fileid"].to_numpy(), score, group, 7, True)
    config = _config(0)
    np.testing.assert_array_equal(choose(EXPLOIT, meta, score, group, 7, config), plain)
    del config["select"]["surprise"]
    np.testing.assert_array_equal(choose(EXPLOIT, meta, score, group, 7, config), plain)


def test_budget_comes_from_the_remainder():
    """With 2 kept photos, K 10 and s 0.5 the budget is 4, not 5."""
    meta, score, _ = _year()
    group = meta["fileid"].to_numpy()
    keep = np.array([17, 18])
    ids, slots = choose_slots(EXPLOIT, meta, score, group, 10, _config(0.5), keep, 2024)
    assert (slots == "kept").sum() == 2
    assert (slots == "surprise").sum() == 4
    assert (slots == "exploit").sum() == 4
    assert len(ids) == 10


def test_more_kept_than_k_draws_nothing():
    """Kept photos above K leave no place: the budget is 0, not negative."""
    meta, score, group = _year()
    group = meta["fileid"].to_numpy()
    keep = np.arange(1, 13)
    ids, slots = choose_slots(EXPLOIT, meta, score, group, 10, _config(0.5), keep, 2024)
    np.testing.assert_array_equal(np.sort(ids), keep)
    assert set(slots) == {"kept"}


def test_picks_cover_distinct_groups():
    """A surprise pick never shares its group with another pick."""
    meta, score, group = _year()
    ids, _ = choose_slots(EXPLOIT, meta, score, group, 6, _config(0.5), None, 2024)
    label = dict(zip(meta["fileid"], group, strict=True))
    groups = [label[i] for i in ids]
    assert len(groups) == len(set(groups))


def test_quality_floor():
    """Only best shots at or above the median sharpness are drawn."""
    meta, score, group = _year()
    group = meta["fileid"].to_numpy()
    ids, slots = choose_slots(EXPLOIT, meta, score, group, 10, _config(0.6), None, 2024)
    drawn = ids[slots == "surprise"]
    assert len(drawn) == 6
    assert all(SHARP[i] >= np.median(list(SHARP.values())) for i in drawn)


def test_key_stability():
    """A kept photo on a new, earlier day leaves the other surprise picks alone."""
    meta, score, group = _year()
    group = meta["fileid"].to_numpy()
    ids, slots = choose_slots(EXPLOIT, meta, score, group, 10, _config(0.5), None, 2024)
    sharp = {**SHARP, 100: 10.0}
    fileids = [100, *meta["fileid"]]
    days = [-1, *((f - 1) // 6 for f in meta["fileid"])]
    more = _meta(fileids, days, sharp)
    more_score = np.r_[0.0, score]
    more_group = np.r_[100, group]
    keep = np.array([100])
    got, got_slots = choose_slots(
        EXPLOIT, more, more_score, more_group, 11, _config(0.5), keep, 2024
    )
    np.testing.assert_array_equal(
        got[got_slots == "surprise"], ids[slots == "surprise"]
    )
