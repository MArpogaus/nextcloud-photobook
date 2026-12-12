"""Tests of photobook.simulations: the frozen-data contract."""

from collections import Counter

from photobook import data, simulations


class TestWarmTaste:
    """The warm_taste generator."""

    def test_regenerates_bit_identically(self, library, tmp_path):
        """The same seed gives the same bytes."""
        lib, truth = library
        again = simulations.warm_taste(tmp_path, seed=truth["seed"])
        assert again == truth
        for name in ("manifest.tsv", "truth.json"):
            assert (tmp_path / name).read_bytes() == (lib / name).read_bytes()

    def test_one_favorite_per_liked_moment(self, library):
        """Each liked moment has one favorite, other moments none."""
        lib, truth = library
        manifest = data.read_manifest(lib / "manifest.tsv")
        favorites = manifest.loc[manifest["favorite"], "fileid"]
        per_moment = Counter(truth["moment_of"][str(i)] for i in favorites)
        assert set(per_moment) == set(truth["liked_moments"])
        assert set(per_moment.values()) == {1}
