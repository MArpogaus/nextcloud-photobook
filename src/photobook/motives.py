# %% Description
"""Motives: the photos of one event that show the same thing.

A motive is a complete-linkage cluster inside one event. Its photos have
a cosine similarity of at least ``tau`` to each other: a pair with exactly
``tau`` is one motive, with a tolerance of 1e-5 for float32 rounding. The
id of a motive is its smallest fileid, so it does not change when other
photos join.
"""

# %% Imports
import numpy as np
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import squareform


# %% Private helpers
def _trees(emb: np.ndarray, event: np.ndarray) -> list[tuple[np.ndarray, object]]:
    out = []
    for e in np.unique(event):
        rows = np.flatnonzero(event == e)
        tree = None
        if len(rows) > 1:
            dist = np.clip(1.0 - emb[rows] @ emb[rows].T, 0.0, None)
            tree = linkage(squareform(dist, checks=False), method="complete")
        out.append((rows, tree))
    return out


def _labels(fileid: np.ndarray, trees: list, tau: float) -> np.ndarray:
    out = np.zeros(len(fileid), dtype=np.int64)
    for rows, tree in trees:
        label = np.zeros(len(rows), dtype=np.int64)
        if tree is not None:
            label = fcluster(tree, t=1.0 - tau + 1e-5, criterion="distance")
        out[rows] = group_ids(fileid[rows], label)
    return out


# %% Public functions
def group_ids(fileid: np.ndarray, group: np.ndarray) -> np.ndarray:
    """Return the smallest fileid of the group of each photo."""
    unique, inverse = np.unique(group, return_inverse=True)
    low = np.full(len(unique), np.iinfo(np.int64).max, dtype=np.int64)
    np.minimum.at(low, inverse, fileid)
    return low[inverse]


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
        Smallest cosine similarity inside a motive; a pair with exactly
        ``tau`` merges.

    Returns
    -------
    np.ndarray
        Per row the smallest fileid of its motive.
    """
    return _labels(fileid, _trees(emb, event), tau)
