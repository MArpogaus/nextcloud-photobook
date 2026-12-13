# %% Description
"""Surprise picks: sharp shots of groups that the taste model did not pick.

A group is a motive or a moment. Its best shot is the photo with the top
score. The draw does not depend on the scores: each group has a fixed key
from the seed, the year and the smallest fileid of the group.
"""

# %% Imports
import numpy as np

from photobook.motives import group_ids
from photobook.scenes import SceneCap


# %% Private helpers
def _best_shots(fileid: np.ndarray, score: np.ndarray, group: np.ndarray) -> np.ndarray:
    order = np.lexsort((fileid, -score))
    _, first = np.unique(group[order], return_index=True)
    return np.sort(order[first])


def _spread(key: np.ndarray, event: np.ndarray) -> np.ndarray:
    order = np.lexsort((key, event))
    starts = np.r_[0, np.flatnonzero(np.diff(event[order])) + 1]
    sizes = np.diff(np.r_[starts, len(order)])
    turn = np.empty(len(order), dtype=np.int64)
    turn[order] = np.arange(len(order)) - np.repeat(starts, sizes)
    return np.lexsort((key, turn))


# %% Public functions
def surprise(
    fileid: np.ndarray,
    score: np.ndarray,
    group: np.ndarray,
    event: np.ndarray,
    quality: np.ndarray,
    picked: np.ndarray,
    budget: int,
    seed: int,
    year: int,
    scene: np.ndarray | None = None,
    per_scene: int | None = None,
) -> np.ndarray:
    """Draw the best shots of groups that no pick covers.

    A candidate is a group without a pick whose best shot has a quality
    at or above the median quality of the year. Each candidate gets the key
    ``default_rng([seed, year, id]).random()`` with ``id`` the smallest
    fileid of the group. The draw goes round by round over the events, in
    each round the event with its smallest key first.

    Parameters
    ----------
    fileid : np.ndarray
        Fileids.
    score : np.ndarray
        Scores, higher is better.
    group : np.ndarray
        Group label per photo.
    event : np.ndarray
        Event label per photo.
    quality : np.ndarray
        Quality per photo, higher is better.
    picked : np.ndarray
        Fileids that are picked already.
    budget : int
        Most photos to draw.
    seed : int
        Random seed.
    year : int
        Year to rank.
    scene : np.ndarray, optional
        Scene id per photo (see :func:`photobook.scenes.scene_ids`).
    per_scene : int, optional
        Most picks per scene, ``picked`` included; no cap by default. A
        draw in a full scene is skipped, the next key takes its place.

    Returns
    -------
    np.ndarray
        Fileids of the drawn best shots, the first draw first.
    """
    if not len(fileid):
        return fileid
    best = _best_shots(fileid, score, group)
    covered = np.isin(group, group[np.isin(fileid, picked)])
    good = quality[best] >= np.median(quality)
    best = best[good & ~covered[best]]
    if not len(best):
        return fileid[:0]
    ids = group_ids(fileid, group)[best]
    key = np.array([np.random.default_rng([seed, year, int(i)]).random() for i in ids])
    drawn = best[_spread(key, event[best])]
    cap = SceneCap.of(scene, per_scene, np.isin(fileid, picked))
    if not cap:
        return fileid[drawn][:budget]
    out = []
    for i in drawn:
        if len(out) >= budget:
            break
        if not cap.full(i):
            cap.take(i)
            out.append(i)
    return fileid[out]
