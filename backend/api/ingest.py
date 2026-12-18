from fastapi import HTTPException, BackgroundTasks, APIRouter
import shutil
from typing import Optional
from backend.db.api_key_storage_helpers import create_api_key
from backend.db.db_helpers import create_job, set_preferences, update_job_status, upsert_repository
from backend.ingestion.cloner import clone_repo
from backend.ingestion.chunker import chunk_repository
from backend.ingestion.embedder import embed_chunks
from backend.ingestion.indexer import build_index
from backend.models.schemas import ImportRequest
from backend.config.config import OLLAMA_URL, build_client, normalize_provider, OLLAMA_CHAT_MODELS, OLLAMA_EMBEDDING_MODELS

from openai import OpenAI
import openai

import logging

import uuid

import httpx


# ** Helper Functions

def validate_embedding_access(api_key: Optional[str], model: str, provider: str,) -> None:
        #Dummy call to check if API key is valid and has access to the model
        provider = normalize_provider(provider)
        if provider not in ("OpenAI", "Ollama"):
            raise HTTPException(
                status_code=400,
                detail={
                    "code": "unsupported_provider",
                    "message": f"Unsupported embedding provider: {provider}",
                    "retryable": False,
                    "provider": provider,
                },
            )
        try:
            client = build_client(provider, api_key if api_key else None)
            client.embeddings.create(
                input=["test"],
                model=model,
            )
        except openai.AuthenticationError:
            raise HTTPException(
                status_code=401,
                detail={
                    "code": "invalid_api_key",
                    "message": f"Your {provider} API key is invalid.",
                    "retryable": False,
                    "provider": provider,
                },
            )

        except openai.PermissionDeniedError:
            raise HTTPException(
                status_code=403,
                detail={
                    "code": "model_access_denied",
                    "message": "API key is valid, but it does not have access to this model.",
                    "retryable": False,
                    "provider": provider,
                },
            )

        except openai.NotFoundError:
            raise HTTPException(
                status_code=400,
                detail={
                    "code": "model_not_found",
                    "message": f"The selected {provider} model does not exist.",
                    "retryable": False,
                    "provider": provider,
                },
            )

        except openai.RateLimitError:
            raise HTTPException(
                status_code=429,
                detail={
                    "code": "rate_limited_or_quota",
                    "message": f"{provider} rate limit or quota reached. Try again shortly.",
                    "retryable": True,
                    "provider": provider,
                },
            )

        except (openai.APIConnectionError, openai.APITimeoutError):
            raise HTTPException(
                status_code=503,
                detail={
                    "code": "provider_unreachable",
                    "message": f"Could not reach {provider}. Check network and try again.",
                    "retryable": True,
                    "provider": provider,
                },
            )
        
        except openai.APIStatusError as exc:
            raise HTTPException(
                status_code=502,
                detail={
                    "code": "provider_error",
                    "message": f"{provider} returned an unexpected error.",
                    "retryable": True,
                    "provider": provider,
                },
            )
        
def process_repo_task(github_url: str, job_id: str, request: ImportRequest):
    """Clones, chunks, embeds, and indexes a repo URL"""
    local_path = None
    print(f"[INGEST][JOB] Starting job {job_id} for {github_url}", flush=True)

    try:
        #Status = Importing
        update_job_status(job_id, status="running", stage="importing")
        print(f"[INGEST][JOB] Job {job_id} stage=importing", flush=True)
        local_path = clone_repo(github_url)
        
        #Status = Chunking
        update_job_status(job_id, status="running", stage="chunking")
        print(f"[INGEST][JOB] Job {job_id} stage=chunking", flush=True)
        chunks = chunk_repository(local_path)
        if not chunks:
            update_job_status(job_id, status="running", stage="failed", error_message="No text chunks were created from the repository.")
            logging.error("Text chunks not found")
            print(f"[INGEST][JOB] Job {job_id} failed: no text chunks created", flush=True)
            return
        print(f"[INGEST][JOB] Job {job_id} created {len(chunks)} chunks", flush=True)
        
        #Status = Embedding
        update_job_status(job_id, status="running", stage="embedding")
        print(f"[INGEST][JOB] Job {job_id} stage=embedding", flush=True)
        chunks = embed_chunks(chunks, request)

        #Status = Indexing
        update_job_status(job_id, status="running", stage="indexing")
        print(f"[INGEST][JOB] Job {job_id} stage=indexing", flush=True)
        repo_id = build_index(chunks, github_url)
        print(f"[INGEST][JOB] Job {job_id} created repo_id={repo_id}", flush=True)
        
    except Exception as e:
        logging.error(f"Failed to ingest {github_url}: {e}")
        update_job_status(job_id, status="failed", stage="failed", error_message=str(e))  # Update job status on failure
        print(f"[INGEST][JOB] Job {job_id} failed: {type(e).__name__}: {e}", flush=True)
        return
    finally:
        if local_path:
            print(f"[INGEST][JOB] Cleaning temporary clone: {local_path}", flush=True)
            shutil.rmtree(local_path, ignore_errors=True) #Deletes copied files
            print(f"[INGEST][JOB] Temporary clone removed: {local_path}", flush=True)
    
    #Status = Completed
    update_job_status(job_id, status="completed", stage="completed")
    print(f"[INGEST][JOB] Job {job_id} completed", flush=True)


# ** Routes


router = APIRouter()


@router.post("/ingest")
async def ingest(request: ImportRequest, background_tasks: BackgroundTasks):
    #Validate Keys
    if request.embedding_provider.lower() == "openai" or request.embedding_provider.lower() == "ollama":
        validate_embedding_access( request.embedding_key if request.embedding_key else None, request.embedding_model, request.embedding_provider)

    """Creates background task to ingest and sends back message"""
    github_url = request.github_url
    
    if "github.com" not in github_url:
        raise HTTPException(status_code=400, detail="Invalid GitHub URL")
    
    #Create Keys
    chat_model_username = f"chat-{request.chat_provider}-{request.chat_model}"
    embedding_model_username = f"embedding-{request.embedding_provider}-{request.embedding_model}"

    if request.embedding_provider.lower() != "ollama":
        create_api_key(embedding_model_username, request.embedding_key if request.embedding_key else None)
    if request.chat_provider.lower() != "ollama":
        create_api_key(chat_model_username, request.chat_key if request.chat_key else None)
    
    set_preferences(
        embedding_provider=request.embedding_provider,
        embedding_model=request.embedding_model,
        chat_provider=request.chat_provider,
        chat_model=request.chat_model,
        embedding_api_key_username=embedding_model_username,
        chat_api_key_username=chat_model_username,
    )
    upsert_repository(github_url)
    
    job_id = str(uuid.uuid4())
    create_job(job_id, github_url, "queued")
    
    background_tasks.add_task(process_repo_task, github_url, job_id, request)
    print("[INGEST][JOB] Background task added for job_id:", job_id, flush=True)
    return {"message": "Ingestion started", "url": github_url, "job_id": job_id} 



@router.get("/ollama_Status")
async def ollama_status():
    OLLAMA_STATUS_URL = "http://localhost:11434/api/tags"
    async with httpx.AsyncClient() as client:
        try:
            response = await client.get(OLLAMA_STATUS_URL)
            
            chat_models = []
            embedding_models = []
            other_models = []
            if response:
                print(response.json(), "\n")
                for model in response.json().get("models", []):
                    if model["name"] in OLLAMA_CHAT_MODELS:
                        chat_models.append(model)
                    elif model["name"] in OLLAMA_EMBEDDING_MODELS:
                        embedding_models.append(model)
                    else:
                        other_models.append(model)
                return {
                    "chat_models": chat_models,
                    "embedding_models": embedding_models,
                    "other_models": other_models
                }
        except httpx.RequestError as exc:
            raise HTTPException(status_code=503, detail=f"Could not reach Ollama: {exc}")
        except httpx.HTTPStatusError as exc:
            raise HTTPException(status_code=502, detail=f"Ollama returned an error: {exc}")

