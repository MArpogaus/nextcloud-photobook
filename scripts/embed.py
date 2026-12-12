"""Stage embed: image embeddings of every preview of one year."""

import argparse
import time
from pathlib import Path

import numpy as np

from photobook.data import read_list
from photobook.features import embed_table, make_embedder


def main() -> None:
    """Parse arguments and embed one year."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", type=Path, required=True)
    parser.add_argument("--previews", type=Path, required=True)
    parser.add_argument("--embedder", required=True)
    parser.add_argument("--weights", type=Path)
    parser.add_argument("--model-sha256", default="")
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    start = time.monotonic()
    embedder = make_embedder(args.embedder, args.weights, args.model_sha256)
    fileid, emb = embed_table(
        read_list(args.list), args.previews, embedder, args.batch_size
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "wb") as fh:
        np.savez(fh, fileid=fileid, emb=emb)
    seconds = time.monotonic() - start
    print(f"embed {args.list.name}: {len(fileid)} photos in {seconds:.0f} s")


if __name__ == "__main__":
    main()
