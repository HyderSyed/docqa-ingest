"""Embed every markdown chunk once and save the vectors to disk.

    python embed_chunks.py            # uses OPENAI_API_KEY

Reads every *.md under CHUNK_ROOT (default: chunks/).
Output: embeddings/<model>.npz  with  vectors (N x D, L2-normalised), files (N,), texts (N,)
Chunks and queries MUST be embedded with the same model.
"""
import os
from pathlib import Path

import numpy as np
from openai import OpenAI

MODEL = os.environ.get("EMBED_MODEL", "text-embedding-3-large")
CHUNK_ROOT = Path(os.environ.get("CHUNK_ROOT", "chunks"))  # every *.md under here is one chunk
OUT = Path("embeddings") / f"{MODEL}.npz"
BATCH = 100


def load_chunks():
    files = [f.as_posix() for f in sorted(CHUNK_ROOT.rglob("*.md"))]
    return files, [Path(f).read_text(encoding="utf-8") for f in files]


def embed(client: OpenAI, texts: list[str]) -> np.ndarray:
    out = []
    for i in range(0, len(texts), BATCH):
        resp = client.embeddings.create(model=MODEL, input=texts[i:i + BATCH])
        out += [d.embedding for d in resp.data]
        print(f"embedded {min(i + BATCH, len(texts))}/{len(texts)}")
    v = np.array(out, dtype=np.float32)
    return v / np.linalg.norm(v, axis=1, keepdims=True)


if __name__ == "__main__":
    files, texts = load_chunks()
    if not files:
        raise SystemExit(f"No .md files under {CHUNK_ROOT}")
    vectors = embed(OpenAI(), texts)
    OUT.parent.mkdir(exist_ok=True)
    np.savez_compressed(OUT, vectors=vectors, files=np.array(files), texts=np.array(texts, dtype=object))
    print(f"saved {vectors.shape} -> {OUT} ({OUT.stat().st_size / 1e6:.1f} MB)")
