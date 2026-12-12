# %% Description
"""Motives: the photos of one event that show the same thing.

A motive is a complete-linkage cluster inside one event. Its photos have
a cosine similarity of at least ``tau`` to each other. The id of a motive
is its smallest fileid, so it does not change when other photos join.
"""

# %% Imports
import numpy as np
from sklearn.cluster import AgglomerativeClustering

from photobook.data import YearData
from photobook.trips import TripRule, detect, events

# %% Globals
NO_MERGE = 1.0


# %% Private helpers
def _cluster(emb: np.ndarray, tau: float) -> np.ndarray:
    if len(emb) < 2:
        return np.zeros(len(emb), dtype=np.int64)
    dist = np.clip(1.0 - emb @ emb.T, 0.0, None)
    model = AgglomerativeClustering(
        n_clusters=None,
        metric="precomputed",
        linkage="complete",
        distance_threshold=1.0 - tau,
    )
    return model.fit_predict(dist)


def _smallest(fileid: np.ndarray, label: np.ndarray) -> np.ndarray:
    low = np.full(int(label.max()) + 1, np.iinfo(np.int64).max, dtype=np.int64)
    np.minimum.at(low, label, fileid)
    return low[label]


def _crowded(motive: np.ndarray, favorite: np.ndarray) -> tuple[int, int]:
    _, inverse = np.unique(motive[favorite], return_inverse=True)
    counts = np.bincount(inverse)
    return int((counts > 1).sum()), len(counts)


# %% Public functions
def motives(
    fileid: np.ndarray, emb: np.ndarray, event: np.ndarray, tau: float
) -> np.ndarray:
    """Label the motives of one year.

    Parameters
    ----------
    fileid : np.ndarray
        Fileids.
    emb : np.ndarray
        L2-normalized embeddings in the same row order.
    event : np.ndarray
        Event label per row.
    tau : float
        Smallest cosine similarity inside a motive.

    Returns
    -------
    np.ndarray
        Per row the smallest fileid of its motive.
    """
    out = np.zeros(len(fileid), dtype=np.int64)
    for e in np.unique(event):
        rows = np.flatnonzero(event == e)
        label = _cluster(emb[rows], tau)
        out[rows] = _smallest(fileid[rows], label)
    return out


def fit_tau(train: list[YearData], config: dict) -> float:
    """Pick the loosest tau that keeps favorites in separate motives.

    A tau is allowed when at most ``max_fav_share`` of the motives with a
    favorite hold 2 or more favorites in the training years.

    Parameters
    ----------
    train : list[YearData]
        Training years.
    config : dict
        Variant config: ``motives.max_fav_share``, ``motives.grid.tau`` and
        the ``trips`` block.

    Returns
    -------
    float
        The smallest allowed grid value, or ``NO_MERGE`` when none is
        allowed.
    """
    rule = TripRule.from_config(config)
    grid = config["motives"]["grid"]["tau"]
    limit = float(config["motives"]["max_fav_share"])
    pre = [(y, events(y.meta, detect(y.meta, rule))) for y in train if len(y.meta)]
    for tau in sorted(float(t) for t in grid):
        crowded = total = 0
        for y, event in pre:
            label = motives(y.fileid, y.emb, event, tau)
            if y.favorite.any():
                more, n = _crowded(label, y.favorite)
                crowded, total = crowded + more, total + n
        if total and crowded / total <= limit:
            return tau
    return NO_MERGE
