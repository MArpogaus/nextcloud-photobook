# %% Description
"""Strict copies: photos of one year that show the same picture.

Two photos are linked when their cosine similarity is at least ``cos``,
their aspect ratios differ by at most 1 %, as stored, and their capture
times differ by at most 2 s: a rotated copy or another shot of the same
scene is no strict copy. The linked photos form a group. Its keeper is the
photo with the most pixels, then the smallest fileid. A member that
reaches the keeper only through a chain, with a cosine to the keeper below
``cos``, is left out.
"""

# %% Imports
import numpy as np
import pandas as pd
from scipy.sparse import coo_array
from scipy.sparse.csgraph import connected_components

from photosieve.motives import pairs

# %% Globals
COLUMNS = ("group", "fileid", "keeper", "cos", "w", "h")
ASPECT = 0.01
SAME_S = 2


# %% Public functions
def copies(meta: pd.DataFrame, emb: np.ndarray, cos: float) -> pd.DataFrame:
    """Return the members of the groups of strict copies of one year.

    Parameters
    ----------
    meta : pd.DataFrame
        Columns ``fileid``, ``epoch``, ``w`` and ``h``.
    emb : np.ndarray
        L2-normalized embeddings in the same row order.
    cos : float
        Smallest cosine similarity of two copies.

    Returns
    -------
    pd.DataFrame
        ``COLUMNS``, one row per member of a group of two or more photos whose
        ``cos`` to the keeper reaches ``cos`` and that have fewer pixels than
        the keeper. The group is the fileid of its keeper; the keeper comes
        first, then the members by falling ``cos`` to the keeper.
    """
    fileid = meta["fileid"].to_numpy()
    w, h = meta["w"].to_numpy(), meta["h"].to_numpy()
    epoch = meta["epoch"].to_numpy(dtype=float)
    ratio = np.where((w > 0) & (h > 0), w / np.maximum(h, 1), np.nan)

    def similar(rows: slice) -> np.ndarray:
        a, b = ratio[rows, None], ratio[None, :]
        same = np.abs(epoch[rows, None] - epoch[None, :]) <= SAME_S
        return same & (np.abs(a - b) <= ASPECT * np.maximum(a, b))

    src, dst = pairs(emb, cos - 1e-5, similar)
    graph = coo_array(
        (np.ones(len(src), dtype=np.int8), (src, dst)), shape=(len(fileid),) * 2
    )
    _, comp = connected_components(graph, directed=False)
    pix = w.astype(np.int64) * h
    order = np.lexsort((fileid, -pix))
    _, first = np.unique(comp[order], return_index=True)
    rows = np.flatnonzero(np.bincount(comp)[comp] > 1)
    top = order[first][comp[rows]]
    sim = np.einsum("ij,ij->i", emb[rows], emb[top]).astype(float)
    near = np.abs(epoch[rows] - epoch[top]) <= SAME_S
    kept = (rows == top) | ((sim >= cos - 1e-5) & (pix[rows] < pix[top]) & near)
    rows, top, sim = rows[kept], top[kept], sim[kept]
    alone = np.bincount(top, minlength=len(fileid))[top] < 2
    rows, top, sim = rows[~alone], top[~alone], sim[~alone]
    out = pd.DataFrame(
        {
            "group": fileid[top],
            "fileid": fileid[rows],
            "keeper": (rows == top).astype(int),
            "cos": sim.round(4),
            "w": w[rows],
            "h": h[rows],
        }
    )
    out = out.sort_values(
        ["group", "keeper", "cos", "fileid"], ascending=[True, False, False, True]
    )
    return out[list(COLUMNS)].reset_index(drop=True)
