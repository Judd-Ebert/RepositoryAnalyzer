"""
Judd Ebert 3/15/2026
Clones a github repository from a link
"""

from git import Repo
import tempfile

def clone_repo(url: str):
    print(f"[INGEST][CLONE] Starting clone for {url}", flush=True)
    temp_dir = tempfile.mkdtemp()
    print(f"[INGEST][CLONE] Created temporary directory: {temp_dir}", flush=True)
    try:
        Repo.clone_from(url, temp_dir)
    except Exception as exc:
        print(f"[INGEST][CLONE] Clone failed for {url}: {exc}", flush=True)
        raise
    print(f"[INGEST][CLONE] Clone complete: {temp_dir}", flush=True)
    return temp_dir