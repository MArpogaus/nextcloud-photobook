# %% Description
"""Collections: named selections that read the index in different ways.

A collection is one entry of ``collections`` in ``params.yaml``: a name, a
filter, a size, a spread rule and an output name. The filter ``year`` takes
the photos of one year. The filter ``trip`` takes the photos of the trip
that holds one day. The spread rule ``variant`` picks the way the variant
of the run says. The rule ``days`` gives each day of the filter an equal
share of the size, one photo per moment or motive. Favorites of the filter
stay in the picks and count toward the size.
"""

# %% Imports
import re
from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd

from photosieve.data import YearData
from photosieve.models import (
    K_MAX,
    Ranked,
    choose_slots,
    plan,
    rank,
    select_events,
    trip_summary,
)
from photosieve.scenes import scene_of
from photosieve.transparency import photos_table
from photosieve.trips import TripRule, day_of, detect, trip_of

# %% Globals
FIELDS = ("name", "filter", "size", "spread", "output")
SPREADS = ("variant", "days")
NAME = re.compile(r"[a-z0-9_-]+")
DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


# %% Classes
@dataclass(frozen=True)
class Collection:
    """One entry of ``collections`` in ``params.yaml``.

    Attributes
    ----------
    name : str
        Name of the collection, the argument of the target ``collection``.
    year : int
        Year of the photos.
    trip : str | None
        A day ``YYYY-MM-DD`` of the trip to take, or ``None`` for the whole
        year.
    size : int
        Number of picks, kept favorites included. 0 takes the default K of
        the training years; only the whole year allows it.
    spread : str
        ``variant`` or ``days``.
    output : str
        Name of the output files ``select/<output>.*``.
    """

    name: str
    year: int
    trip: str | None
    size: int
    spread: str
    output: str


class FilterError(ValueError):
    """The filter of a collection does not fit the photos of its year."""


# %% Private helpers
def _filter(value: object, name: str) -> tuple[int, str | None]:
    if isinstance(value, dict) and len(value) == 1:
        (key, arg), *_ = value.items()
        if key == "year" and type(arg) is int and 1000 <= arg <= 9999:
            return arg, None
        if key == "trip" and DAY.fullmatch(str(arg)):
            try:
                return date.fromisoformat(str(arg)).year, str(arg)
            except ValueError:
                pass
    raise ValueError(
        f"filter of collection {name} must be year: YYYY or trip: YYYY-MM-DD"
    )


def _entry(entry: object) -> Collection:
    if not isinstance(entry, dict) or set(entry) != set(FIELDS):
        raise ValueError(f"a collection needs exactly the keys {', '.join(FIELDS)}")
    name = str(entry["name"])
    if not NAME.fullmatch(name):
        raise ValueError(f"bad collection name {name!r}")
    year, trip = _filter(entry["filter"], name)
    size, low = entry["size"], 0 if trip is None else 1
    if type(size) is not int or not low <= size <= K_MAX:
        raise ValueError(f"size of collection {name} must be in {low}..{K_MAX}")
    if entry["spread"] not in SPREADS:
        raise ValueError(f"spread of collection {name} must be variant or days")
    output = str(entry["output"])
    if not NAME.fullmatch(output):
        raise ValueError(f"bad output name {output!r} of collection {name}")
    return Collection(name, year, trip, size, entry["spread"], output)


def _rows(target: YearData, collection: Collection, config: dict) -> np.ndarray:
    if collection.trip is None:
        return np.ones(len(target.fileid), dtype=bool)
    found = detect(target.meta, TripRule.from_config(config))
    day = np.datetime64(collection.trip)
    hit = [
        i
        for i, (start, end) in enumerate(zip(found["start"], found["end"], strict=True))
        if np.datetime64(start) <= day <= np.datetime64(end)
    ]
    if not hit:
        raise FilterError(f"no trip of {collection.year} holds {collection.trip}")
    return trip_of(target.meta, found) == hit[0]


def _choose(
    ranked: Ranked,
    rows: np.ndarray,
    collection: Collection,
    k: int,
    keep: np.ndarray,
    config: dict,
) -> tuple[np.ndarray, np.ndarray]:
    meta = ranked.target.meta[rows].reset_index(drop=True)
    score, group = ranked.score[rows], ranked.group[rows]
    if collection.spread == "variant":
        _, event = np.unique(ranked.event[rows], return_inverse=True)
        return choose_slots(
            ranked.ranker, meta, score, group, event, k, config, keep, collection.year
        )
    _, day = np.unique(day_of(meta), return_inverse=True)
    ids = select_events(
        meta["fileid"].to_numpy(), score, group, day, k, 0.0, keep,
        *scene_of(meta, config),
    )  # fmt: skip
    return ids, np.asarray(["kept"] * len(keep) + ["exploit"] * (len(ids) - len(keep)))


def _per_day(meta: pd.DataFrame, ids: np.ndarray) -> dict[str, int]:
    picked = day_of(meta)[np.isin(meta["fileid"].to_numpy(), ids)]
    days, counts = np.unique(picked, return_counts=True)
    return {str(d): int(n) for d, n in zip(days, counts, strict=True)}


# %% Public functions
def find(params: dict, name: str) -> Collection:
    """Check the ``collections`` block of ``params.yaml`` and return one entry.

    Parameters
    ----------
    params : dict
        Content of ``params.yaml``.
    name : str
        Name of the collection.

    Returns
    -------
    Collection
        The entry named ``name``.

    Raises
    ------
    ValueError
        If the block is no list of entries, an entry is malformed, two
        entries share a name or an output name, or no entry has ``name``.
    """
    block = params.get("collections")
    if not isinstance(block, list) or not block:
        raise ValueError("collections must be a list of entries")
    found = [_entry(entry) for entry in block]
    for field in ("name", "output"):
        values = [getattr(c, field) for c in found]
        twice = sorted({v for v in values if values.count(v) > 1})
        if twice:
            raise ValueError(f"two collections have the {field} {twice[0]!r}")
    for collection in found:
        if collection.name == name:
            return collection
    known = ", ".join(c.name for c in found)
    raise ValueError(f"no collection {name!r}; the collections are {known}")


def pick(
    years: dict[int, YearData],
    collection: Collection,
    book_years: list[int],
    config: dict,
) -> tuple[np.ndarray, dict, pd.DataFrame]:
    """Pick the photos of one collection.

    The whole year with the spread ``variant`` is :func:`photosieve.models.plan`.
    Every other collection ranks the whole year the same way, then picks
    among the photos of its filter only.

    Parameters
    ----------
    years : dict[int, YearData]
        Loaded years; must hold the year of the collection and its training
        years.
    collection : Collection
        The collection.
    book_years : list[int]
        Years with a finished book.
    config : dict
        Variant config with the trip overrides.

    Returns
    -------
    tuple[np.ndarray, dict, pd.DataFrame]
        Fileids, the summary and the table of the photos of the filter (see
        :func:`photosieve.transparency.photos_table`).

    Raises
    ------
    FilterError
        If no trip holds the day of the filter or the filter holds more than
        ``K_MAX`` favorites.
    ValueError
        If a check of :func:`photosieve.models.rank` fails.
    """
    year = collection.year
    if collection.trip is None and collection.spread == "variant":
        return plan(years, year, book_years, config, collection.size)
    target = years[year]
    rows = _rows(target, collection, config)
    keep = target.fileid[rows & target.favorite]
    if len(keep) > K_MAX:
        raise FilterError(
            f"{len(keep)} favorites in collection {collection.name}, more than {K_MAX}"
        )
    ranked = rank(years, year, book_years, config)
    k = collection.size or ranked.k
    ids, slots = _choose(ranked, rows, collection, k, keep, config)
    whole = collection.trip is None
    summary = {
        "collection": collection.name,
        "year": year,
        "trip": collection.trip,
        "spread": collection.spread,
        "k": k,
        "selected": len(ids),
        "kept_favorites": len(keep),
        "ranked": int(rows.sum()),
        "missing": target.missing.tolist() if whole else [],
        "training_years": ranked.ranker.years,
        "alpha": ranked.ranker.alpha,
        "days": _per_day(target.meta, ids),
        **trip_summary(target.meta, ids, config),
    }
    meta = target.meta[rows].reset_index(drop=True)
    table = photos_table(
        meta,
        ranked.score[rows],
        ranked.moment[rows],
        ranked.group[rows],
        ranked.event[rows],
        trip_of(target.meta, ranked.trips)[rows],
        ids,
        slots,
        target.missing if whole else np.zeros(0, np.int64),
        ranked.ranker.tau is not None,
        *scene_of(meta, config),
    )
    return ids, summary, table
