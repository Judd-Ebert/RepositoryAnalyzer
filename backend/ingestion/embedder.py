"""
Judd Ebert 3/15/2026
Go from chunks to vectors using OpenAI embedding
"""

from tracemalloc import start

from dotenv import load_dotenv
from openai import OpenAI, RateLimitError
import os
from itertools import islice
from tenacity import retry, wait_exponential, retry_if_exception_type
from concurrent.futures import ThreadPoolExecutor, wait

from backend.config.config import OPENAI_URL, OLLAMA_URL, normalize_provider, build_client
from backend.models.schemas import ImportRequest

load_dotenv()

CHUNKS_PER_CALL = 100
MAX_CONCURRENT_BATCHES = 10
_EMBEDDING_EXECUTOR = ThreadPoolExecutor(
     max_workers=MAX_CONCURRENT_BATCHES
)

def embed_chunks(chunks: list[dict], request: ImportRequest) -> list[dict]:
    batch_count = (len(chunks) + CHUNKS_PER_CALL - 1) // CHUNKS_PER_CALL

    print(f"[INGEST][EMBED] Starting embedding for {len(chunks)} chunks in {batch_count} batches", flush=True)

    batches = (
        chunks[start : start + CHUNKS_PER_CALL]
        for start in range(0, len(chunks), CHUNKS_PER_CALL)
    )

    batch_iterator = iter(batches)
    pending = set()

    def submit_next_batch() -> bool:
        try:
              batch = next(batch_iterator)
        except:
             return False

        future = _EMBEDDING_EXECUTOR.submit(
            call_api_batch,
            batch,
            request.embedding_provider,
            request.embedding_model,
            request.embedding_key,
        )
        pending.add(future)
        return True

    for _ in range(min(MAX_CONCURRENT_BATCHES, batch_count)):
        submit_next_batch()

    completed = 0
    while pending:
        done, pending = wait(pending, return_when="FIRST_COMPLETED")

        # Propogate API failures to process_repo_task which marks job as failed
        for future in done:
            future.result()

        completed += len(done)
        print(
            f"[INGEST][EMBED] Completed {completed}/{batch_count} batches", flush=True
        )

        for _ in done:
            if not submit_next_batch():
                break

    embedded_count = sum("embedding" in chunk for chunk in chunks)
    if embedded_count != len(chunks):
        raise RuntimeError(
            f"[INGEST][EMBED] Embedding incomplete: {embedded_count}/{len(chunks)} chunks embedded"
        )

    print(
        f"[INGEST][EMBED] Embedding complete: {embedded_count}/{len(chunks)} chunks embedded",
        flush=True,
    )
    return chunks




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
            raise RuntimeError(
                f"[INGEST][EMBED] Embedding API returned {len(response.data)} results for {len(batch)} chunks"
            )
        
        return batch