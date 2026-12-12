# %% Description
"""Synthetic photo libraries with a planted taste, for tests.

The generator uses numpy only; Pillow encodes the JPEG files. It does not
import the model under test.

``warm_taste``: photos come in moments (bursts of near-duplicates, seconds
apart; moments are hours apart). The user likes a moment when its scene is
warm (hue near red-orange) with probability ``p_like_warm``, else with
``p_like_other``. In a liked moment the favorite is the sharpest photo.
"""

# %% Imports
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from PIL import Image

# %% Globals
PREVIEW_W, PREVIEW_H = 96, 72
UTC_OFFSET_S = 3600
BLUR_LEVELS = (0, 1, 2, 3)


# %% Private helpers
def _hsv_to_rgb(h: float, s: float, v: float) -> np.ndarray:
    k = (np.array([5.0, 3.0, 1.0]) + h * 6) % 6
    return v - v * s * np.clip(np.minimum(k, 4 - k), 0, 1)


def _upsample(small: np.ndarray, h: int, w: int) -> np.ndarray:
    rows = np.linspace(0, small.shape[0] - 1, h)
    cols = np.linspace(0, small.shape[1] - 1, w)
    r0, c0 = np.floor(rows).astype(int), np.floor(cols).astype(int)
    r1 = np.minimum(r0 + 1, small.shape[0] - 1)
    c1 = np.minimum(c0 + 1, small.shape[1] - 1)
    fr, fc = (rows - r0)[:, None, None], (cols - c0)[None, :, None]
    top = small[r0][:, c0] * (1 - fc) + small[r0][:, c1] * fc
    bottom = small[r1][:, c0] * (1 - fc) + small[r1][:, c1] * fc
    return top * (1 - fr) + bottom * fr


def _box_blur(img: np.ndarray, radius: int) -> np.ndarray:
    if radius == 0:
        return img
    size = 2 * radius + 1
    kernel = np.ones(size) / size
    pad = np.pad(img, ((radius, radius), (radius, radius), (0, 0)), mode="edge")
    rows = np.apply_along_axis(np.convolve, 0, pad, kernel, mode="valid")
    return np.apply_along_axis(np.convolve, 1, rows, kernel, mode="valid")


def _hue_distance(a: float, b: float) -> float:
    d = abs(a - b) % 1.0
    return min(d, 1.0 - d)


def _preview_rel(fileid: int) -> str:
    digest = hashlib.md5(str(fileid).encode()).hexdigest()[:7]
    return "/".join([*digest, str(fileid), "1024-768.jpg"])


# %% Public functions
def warm_taste(
    outdir: Path,
    seed: int = 0,
    years: tuple[int, ...] = (2019, 2020, 2021, 2022, 2023, 2024),
    moments_per_year: int = 60,
    p_like_warm: float = 0.85,
    p_like_other: float = 0.04,
    missing_share: float = 0.01,
) -> dict:
    """Write a manifest, previews and ``truth.json`` with a planted taste.

    Parameters
    ----------
    outdir : Path
        Gets ``manifest.tsv``, ``previews/`` and ``truth.json``.
    seed : int, optional
        Random seed, by default 0.
    years : tuple[int, ...], optional
        Calendar years, by default 2019 to 2024.
    moments_per_year : int, optional
        Moments per year, by default 60.
    p_like_warm : float, optional
        Probability to like a warm moment, by default 0.85.
    p_like_other : float, optional
        Probability to like any other moment, by default 0.04.
    missing_share : float, optional
        Share of photos without a preview, by default 0.01.

    Returns
    -------
    dict
        The content of ``truth.json``.
    """
    rng = np.random.default_rng(seed)
    hue_center, hue_halfwidth = 0.05, 0.12
    previews = outdir / "previews"
    rows, moment_of, liked = [], {}, []
    fileid, moment_id = 100, 0
    for year in years:
        start = datetime(year, 1, 1, tzinfo=UTC).timestamp() + 86400
        spacing = (365 - 2) * 86400 / moments_per_year
        for m in range(moments_per_year):
            t = start + m * spacing + rng.uniform(0, spacing / 2)
            hue = rng.uniform()
            warm = _hue_distance(hue, hue_center) <= hue_halfwidth
            is_liked = rng.uniform() < (p_like_warm if warm else p_like_other)
            size = int(min(rng.geometric(0.4), 6))
            base = _hsv_to_rgb(hue, rng.uniform(0.5, 0.9), rng.uniform(0.5, 0.9))
            smooth = _upsample(rng.uniform(-1, 1, (6, 8, 3)), PREVIEW_H, PREVIEW_W)
            fine = rng.uniform(-1, 1, (PREVIEW_H, PREVIEW_W, 1))
            scene = base + 0.15 * smooth + 0.2 * fine
            blurs = rng.choice(BLUR_LEVELS, size=size)
            favorite_index = int(np.argmin(blurs)) if is_liked else -1
            if is_liked:
                liked.append(moment_id)
            for i in range(size):
                t += rng.uniform(1, 8)
                img = _box_blur(scene, int(blurs[i]))
                img = img + rng.normal(0, 0.01, img.shape)
                pixels = (np.clip(img, 0, 1) * 255).round().astype(np.uint8)
                has_preview = rng.uniform() >= missing_share
                rel = _preview_rel(fileid) if has_preview else ""
                if has_preview:
                    (previews / rel).parent.mkdir(parents=True, exist_ok=True)
                    Image.fromarray(pixels).save(previews / rel, quality=95)
                epoch = int(t)
                local = datetime.fromtimestamp(epoch + UTC_OFFSET_S, tz=UTC)
                rows.append([
                    fileid,
                    hashlib.md5(f"{seed}:{fileid}".encode()).hexdigest(),
                    local.year,
                    local.strftime("%Y-%m-%d %H:%M:%S"),
                    epoch, 4000, 3000, "", "",
                    "t" if i == favorite_index else "f",
                    rel, 0, 0,
                ])  # fmt: skip
                moment_of[fileid] = moment_id
                fileid += 1
            moment_id += 1
    rows.sort(key=lambda r: r[0])
    outdir.mkdir(parents=True, exist_ok=True)
    with open(outdir / "manifest.tsv", "w") as fh:
        for row in rows:
            fh.write("\t".join(str(v) for v in row) + "\n")
    truth = {
        "generator": "warm_taste",
        "seed": seed,
        "years": list(years),
        "hue_center": hue_center,
        "hue_halfwidth": hue_halfwidth,
        "p_like_warm": p_like_warm,
        "p_like_other": p_like_other,
        "favorite_rule": "sharpest photo of a liked moment",
        "moment_of": {str(k): v for k, v in moment_of.items()},
        "liked_moments": liked,
    }
    (outdir / "truth.json").write_text(json.dumps(truth, indent=1))
    return truth
