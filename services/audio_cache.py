import os
import json
import hashlib
import logging
from typing import Optional, Dict, Any

logger = logging.getLogger(__name__)

CACHE_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "job_results", ".audio_cache.json")
JOB_RESULTS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "job_results")
RECORDINGS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "recordings")

def compute_file_hash(file_path: str) -> str:
    """Compute MD5 hash of a file."""
    hasher = hashlib.md5()
    with open(file_path, "rb") as f:
        while chunk := f.read(65536):
            hasher.update(chunk)
    return hasher.hexdigest()

def compute_bytes_hash(content: bytes) -> str:
    """Compute MD5 hash of raw bytes."""
    return hashlib.md5(content).hexdigest()

def _load_cache() -> Dict[str, str]:
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, "r") as f:
                return json.load(f)
        except Exception as e:
            logger.warning(f"Failed to read audio cache: {e}")
    return {}

def _save_cache(cache: Dict[str, str]):
    try:
        os.makedirs(os.path.dirname(CACHE_FILE), exist_ok=True)
        with open(CACHE_FILE, "w") as f:
            json.dump(cache, f, indent=2)
    except Exception as e:
        logger.warning(f"Failed to save audio cache: {e}")

def get_cached_job_id(audio_hash: str) -> Optional[str]:
    """Check if an audio hash has an existing completed job result."""
    cache = _load_cache()
    cached_job_id = cache.get(audio_hash)
    if cached_job_id:
        result_path = os.path.join(JOB_RESULTS_DIR, f"{cached_job_id}.json")
        if os.path.exists(result_path):
            return cached_job_id
            
    # Fallback: scan recordings dir to populate cache if missing
    if os.path.exists(RECORDINGS_DIR):
        for fname in os.listdir(RECORDINGS_DIR):
            if fname.endswith(".wav"):
                fpath = os.path.join(RECORDINGS_DIR, fname)
                try:
                    fhash = compute_file_hash(fpath)
                    base_id = fname.replace(".wav", "")
                    res_path = os.path.join(JOB_RESULTS_DIR, f"{base_id}.json")
                    if os.path.exists(res_path):
                        cache[fhash] = base_id
                        if fhash == audio_hash:
                            _save_cache(cache)
                            return base_id
                except Exception:
                    continue
        _save_cache(cache)

    return None

def register_cached_audio(audio_hash: str, job_id: str):
    """Store audio hash mapping to job id."""
    cache = _load_cache()
    cache[audio_hash] = job_id
    _save_cache(cache)
