"""
Judd Ebert 3/15/2026
Go from chunks to vectors using OpenAI embedding
"""

from dotenv import load_dotenv
from openai import OpenAI, RateLimitError
import os
from itertools import islice
from tenacity import retry, wait_exponential, retry_if_exception_type

from backend.config.config import OPENAI_URL, OLLAMA_URL, normalize_provider, build_client
from backend.models.schemas import ImportRequest

load_dotenv()

CHUNKS_PER_CALL = 100

def embed_chunks(chunks: list[dict], request: ImportRequest) -> list[dict]:
    print(f"[INGEST][EMBED] Starting embedding for {len(chunks)} chunks", flush=True)
    iterator = iter(chunks)
    sliced_chunks = [list(islice(iterator, CHUNKS_PER_CALL)) for _ in range((len(chunks) + CHUNKS_PER_CALL - 1) // CHUNKS_PER_CALL)] # range logic ensures incomplete chunks will be included
    print(f"[INGEST][EMBED] Split chunks into {len(sliced_chunks)} batches of up to {CHUNKS_PER_CALL}", flush=True)
    for batch_number, batch in enumerate(sliced_chunks, start=1):
        print(f"[INGEST][EMBED] Embedding batch {batch_number}/{len(sliced_chunks)} ({len(batch)} chunks)", flush=True)
        call_api_batch(batch, request.embedding_provider, request.embedding_model, request.embedding_key)
    embedded_count = sum(1 for chunk in chunks if "embedding" in chunk)
    print(f"[INGEST][EMBED] Embedding complete: {embedded_count}/{len(chunks)} chunks embedded", flush=True)
    return chunks
    

@retry(
        # Tenacity to retry if function hits rate-limiting
        wait=wait_exponential(multiplier = 1, min = 4, max = 30),
        retry=retry_if_exception_type(RateLimitError),
        )
def call_api_batch(batch: list[dict], embedding_provider: str, embedding_model: str, embedding_api_key: str):
        texts = [chunk["text"] for chunk in batch]
        provider = normalize_provider(embedding_provider)
        if provider not in ("OpenAI", "Ollama"):
            raise ValueError(f"Unsupported embedding provider: {embedding_provider}")
        print(f"[INGEST][EMBED] Calling {provider} embeddings API (model={embedding_model}, texts={len(texts)})", flush=True)
        client = build_client(provider, embedding_api_key) #? Should the API key be accessed through the database here?
        try:
            response = client.embeddings.create(
                input=texts,
                model = embedding_model,
            )
        except Exception as exc:
            print(f"[INGEST][EMBED] Embeddings API call failed (model={embedding_model}): {exc}", flush=True)
            raise
        print(f"[INGEST][EMBED] Received {len(response.data)} embedding results", flush=True)
        for chunk, embedding_obj in zip(batch, response.data):
             chunk["embedding"] = embedding_obj.embedding
        if response.data:
            print(f"[INGEST][EMBED] First embedding dimension: {len(response.data[0].embedding)}", flush=True)
        if len(response.data) != len(batch):
            print(f"[INGEST][EMBED] Warning: received {len(response.data)} embeddings for {len(batch)} chunks", flush=True)
        return batch