"""
Judd Ebert 3/15/2026
Go from vectors to searchable index
"""

from backend.config.config import FLOATS_PER_CHUNK, STORAGE_DIR

import faiss
import hashlib
import numpy as np
import json
import os
def build_index(chunks: list[dict], github_url:str):
    print(f"[INGEST][INDEX] Starting index build for {len(chunks)} chunks", flush=True)
    chunks_array = np.zeros((len(chunks), FLOATS_PER_CHUNK), dtype=np.float32)
    for i, chunk in enumerate(chunks):
        try:
            chunks_array[i] = chunk["embedding"]
        except KeyError:
            print(f"[INGEST][INDEX] Chunk {i} is missing its embedding", flush=True)
            raise
        except ValueError as exc:
            print(f"[INGEST][INDEX] Chunk {i} has an invalid embedding shape: {exc}", flush=True)
            raise
    
    faiss.normalize_L2(chunks_array) #Normalizes all arrays for cosine similarity
    print(f"[INGEST][INDEX] Normalized {len(chunks)} vectors with {FLOATS_PER_CHUNK} dimensions", flush=True)

    index = faiss.IndexFlatIP(FLOATS_PER_CHUNK) #Index for searching
    index.add(chunks_array)
    print(f"[INGEST][INDEX] FAISS index contains {index.ntotal} vectors", flush=True)

    repo_id = hashlib.md5(github_url.encode()).hexdigest()[:12]
    os.makedirs(STORAGE_DIR, exist_ok=True)

    index_path = f"{STORAGE_DIR}/{repo_id}.index"
    metadata_path = f"{STORAGE_DIR}/{repo_id}.json"
    faiss.write_index(index, index_path)
    print(f"[INGEST][INDEX] Wrote FAISS index: {index_path}", flush=True)

    metadata = [
        {k: v for k, v in chunk.items() if k!= "embedding"}
        for chunk in chunks
    ]
    with open(metadata_path, "w") as f:
        json.dump(metadata, f)
    print(f"[INGEST][INDEX] Wrote metadata for {len(metadata)} chunks: {metadata_path}", flush=True)
    print(f"[INGEST][INDEX] Index build complete: repo_id={repo_id}", flush=True)

    return repo_id