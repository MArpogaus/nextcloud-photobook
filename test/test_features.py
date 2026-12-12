"""Tests of photobook.features."""

import numpy as np
import pandas as pd
import pytest
from PIL import Image, ImageFilter

from photobook import data, features


def _texture(seed: int = 0) -> Image.Image:
    rng = np.random.default_rng(seed)
    return Image.fromarray(rng.integers(0, 256, (96, 128, 3), dtype=np.uint8))


class TestDhash:
    """Difference hash and Hamming distance."""

    def test_same_image_same_hash(self):
        """Equal images give equal hashes."""
        assert features.dhash(_texture()) == features.dhash(_texture())

    def test_hamming(self):
        """Distance 0 to itself, large to noise, 64 for all bits."""
        a = np.array([features.dhash(_texture(0))], np.uint64)
        b = np.array([features.dhash(_texture(1))], np.uint64)
        ones = np.array([2**64 - 1], np.uint64)
        assert features.hamming(a, a)[0] == 0
        assert features.hamming(a, b)[0] > 10
        assert features.hamming(ones, np.zeros(1, np.uint64))[0] == 64


class TestQuality:
    """Sharpness and exposure features."""

    def test_blur_lowers_sharpness(self):
        """A blurred copy is less sharp."""
        img = _texture()
        blurred = img.filter(ImageFilter.GaussianBlur(3))
        assert (
            features.quality(blurred)["sharpness"]
            < features.quality(img)["sharpness"] - 1
        )

    def test_exposure(self):
        """A black image is all dark and colorless."""
        black = Image.new("RGB", (64, 48))
        q = features.quality(black)
        assert q["dark"] == 1.0
        assert q["bright"] == 0.0
        assert q["colorfulness"] == 0.0

    def test_unreadable_previews_fail(self, library, tmp_path):
        """A wrong preview mount must fail, not give an empty year."""
        lib, _ = library
        files = pd.read_csv(
            lib / "manifest.tsv", sep="\t", header=None, keep_default_na=False
        ).rename(columns={0: "fileid", 10: "preview"})[["fileid", "preview"]]
        with pytest.raises(RuntimeError, match="mounted"):
            features.quality_table(files, tmp_path)
        with pytest.raises(RuntimeError, match="mounted"):
            features.embed_table(files, tmp_path, features.ThumbEmbedder())


class TestEmbedders:
    """Embedders and their factory."""

    def test_thumb_is_normalized(self):
        """Thumb embeddings are unit rows of 192 floats."""
        emb = features.ThumbEmbedder()([_texture(0), _texture(1)])
        assert emb.shape == (2, 192)
        assert emb.dtype == np.float32
        np.testing.assert_allclose(np.linalg.norm(emb, axis=1), 1, rtol=1e-6)

    def test_year_without_previews(self, tmp_path):
        """A list without previews gives zero rows of the embedder's length."""
        files = pd.DataFrame({"fileid": [1, 2], "etag": ["a", "b"], "preview": ""})
        fileid, emb = features.embed_table(files, tmp_path, features.ThumbEmbedder())
        assert fileid.shape == (0,)
        assert emb.shape == (0, 192)

    def test_siglip_checks_sha256(self, tmp_path):
        """Weights with another hash are refused."""
        weights = tmp_path / "w.safetensors"
        weights.write_bytes(b"not the model")
        with pytest.raises(ValueError, match="sha256"):
            features.SiglipEmbedder(weights, "0" * 64)

    def test_unknown_embedder(self):
        """An unknown embedder name fails."""
        with pytest.raises(ValueError, match="unknown"):
            features.make_embedder("clip", None, "")

    @pytest.mark.slow
    def test_siglip_forward(self, tmp_path):
        """Random weights in the timm layout load strictly and give 768 dims."""
        import timm
        from safetensors.torch import save_file

        model = timm.create_model(features.SIGLIP_ARCH, pretrained=False, num_classes=0)
        weights = tmp_path / "w.safetensors"
        save_file(model.state_dict(), weights)
        embedder = features.SiglipEmbedder(weights, features.file_sha256(weights))
        emb = embedder([_texture(0), _texture(1).resize((300, 200))])
        assert emb.shape == (2, 768)
        assert embedder.dim == 768
        np.testing.assert_allclose(np.linalg.norm(emb, axis=1), 1, rtol=1e-5)


def test_embed_table_reports_progress(library, tmp_path):
    """Progress rises per forward pass and ends at the embedded count."""
    lib, truth = library
    year = truth["years"][0]
    data.split_year(data.read_manifest(lib / "manifest.tsv"), year, tmp_path)
    files = data.read_list(tmp_path / f"{year}.list.tsv")
    files.loc[files.index[0], "preview"] = ""
    calls = []
    fileid, _ = features.embed_table(
        files, lib / "previews", features.ThumbEmbedder(),
        lambda done, total: calls.append((done, total)),
    )  # fmt: skip
    assert len(calls) == -(-len(fileid) // features.BATCH_SIZE)
    assert calls[-1] == (len(fileid), len(files) - 1)
    assert [d for d, _ in calls] == sorted(d for d, _ in calls)


def test_progress_printer_throttles_and_estimates(capsys):
    """Lines come every 30 s and at the end, with rate and minutes left."""
    times = iter([0, 10, 30, 50, 55])
    report = features.progress_printer("y.tsv", clock=lambda: next(times))
    report(100, 7800)
    report(600, 7800)
    report(700, 7800)
    report(7800, 7800)
    lines = capsys.readouterr().out.splitlines()
    assert lines == [
        "embed y.tsv: 600/7800 photos, 20.0/s, about 6 min left",
        "embed y.tsv: 7800/7800 photos, 141.8/s, about 0 min left",
    ]
