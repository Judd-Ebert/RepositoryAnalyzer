from usearch.index import Index
import json
import numpy as np
from backend.config.config import build_client, FLOATS_PER_CHUNK, STORAGE_DIR
from backend.db.db_helpers import get_preferences
from backend.db.api_key_storage_helpers import get_api_key




def retrieve(repo_id: str, question: str, top_k: int = 8) -> list[dict]:
    index, metadata =load_data(repo_id)
    question_vector = np.array(
        call_api_question_chunks(question), dtype=np.float32).reshape(FLOATS_PER_CHUNK)
    matches = index.search(question_vector, top_k)
    responses = []

    for match in matches:
        position = int(match.key)
        responses.append({
            **metadata[position],
            "score": float(1.0 - match.distance),
        })

    


def load_data(repo_id: str):
    index = Index.restore(f"{STORAGE_DIR}/{repo_id}.usearch")

    with open(f"{STORAGE_DIR}/{repo_id}.json") as f:
        metadata = json.load(f)
    if not metadata:
        raise ValueError(f"Metadata for repo '{repo_id}' not found.") 
    return index, metadata


def call_api_question_chunks(question: str):
    prefs = get_preferences()
    if not prefs:
        raise ValueError("No saved preferences found. Run ingest first.")
    provider = prefs.get("embedding_provider")
    model = prefs.get("embedding_model")
    api_key = get_api_key(prefs.get("embedding_username"))

    if not provider or not api_key or not model:
        raise ValueError("Missing required embedding preferences")

    client = build_client(provider, api_key)
    response = client.embeddings.create(
        input=question,
        model=model,
    )
    return response.data[0].embedding