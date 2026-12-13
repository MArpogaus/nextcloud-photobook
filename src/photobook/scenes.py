# %% Description
"""Scenes: runs of photos in time that share a cap of picks.

A scene is a run of photos of one year, sorted by capture time, with gaps
of at most ``select.scene_gap_s`` seconds. Its id is its smallest fileid.
At most ``select.per_scene`` picks may sit in one scene.
"""

# %% Imports
from collections import Counter

import numpy as np
import pandas as pd


# %% Public functions
def scene_ids(fileid: np.ndarray, epoch: np.ndarray, gap_s: float) -> np.ndarray:
    """Label each photo with the smallest fileid of its scene.

    Parameters
    ----------
    fileid : np.ndarray
        Fileids, rows sorted by ``epoch``.
    epoch : np.ndarray
        Capture time in seconds.
    gap_s : float
        Largest gap inside a scene in seconds; a gap of exactly this size
        joins.

    Returns
    -------
    np.ndarray
        The scene id per row.
    """
    if not len(fileid):
        return fileid
    starts = np.r_[0, np.flatnonzero(np.diff(epoch) > gap_s) + 1]
    run = np.repeat(np.arange(len(starts)), np.diff(np.r_[starts, len(fileid)]))
    return np.minimum.reduceat(fileid, starts)[run]


def scene_of(meta: pd.DataFrame, config: dict) -> tuple[np.ndarray | None, int | None]:
    """Return the scene ids and the cap of a variant config.

    Parameters
    ----------
    meta : pd.DataFrame
        Metadata with ``fileid`` and ``epoch``, rows sorted by ``epoch``.
    config : dict
        Variant config with the optional ``select.scene_gap_s`` and
        ``select.per_scene``.

    Returns
    -------
    tuple[np.ndarray | None, int | None]
        Both ``None`` without ``select.per_scene``.
    """
    select = config["select"]
    if "per_scene" not in select:
        return None, None
    scene = scene_ids(
        meta["fileid"].to_numpy(),
        meta["epoch"].to_numpy(),
        float(select["scene_gap_s"]),
    )
    return scene, int(select["per_scene"])


class SceneCap:
    """The picks per scene, with the cap.

    Parameters
    ----------
    scene : np.ndarray
        Scene id per row.
    per_scene : int
        Most picks per scene.
    mask : np.ndarray
        Rows that are picked already.
    """

    def __init__(self, scene: np.ndarray, per_scene: int, mask: np.ndarray):
        self.scene = scene
        self.per_scene = per_scene
        self.count = Counter(scene[mask].tolist())

    @classmethod
    def of(cls, scene, per_scene, mask) -> "SceneCap | None":
        """Return the cap, or ``None`` when ``per_scene`` is ``None``."""
        return None if per_scene is None else cls(scene, per_scene, mask)

    def full(self, i: int) -> bool:
        """Whether the scene of row ``i`` holds its most picks."""
        return self.count[self.scene[i]] >= self.per_scene

    def take(self, i: int) -> None:
        """Count a pick in the scene of row ``i``."""
        self.count[self.scene[i]] += 1
