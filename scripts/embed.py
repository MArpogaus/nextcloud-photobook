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
    parser.add_argument("--model_sha256", default="")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    start = time.monotonic()
    last = start
    name = args.list.name

    def report(done: int, total: int) -> None:
        nonlocal last
        now = time.monotonic()
        if now - last < 30 and done < total:
            return
        last = now
        rate = done / max(now - start, 1e-9)
        left = (total - done) / rate / 60 if rate else 0
        print(f"embed {name}: {done}/{total} photos, {rate:.1f}/s, "
              f"about {left:.0f} min left", flush=True)  # fmt: skip

    embedder = make_embedder(args.embedder, args.weights, args.model_sha256)
    fileid, emb = embed_table(read_list(args.list), args.previews, embedder, report)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "wb") as fh:
        np.savez(fh, fileid=fileid, emb=emb)
    seconds = time.monotonic() - start
    print(f"embed {args.list.name}: {len(fileid)} photos in {seconds:.0f} s")


if __name__ == "__main__":
    main()
