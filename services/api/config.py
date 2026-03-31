from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import os


@dataclass(frozen=True)
class AppConfig:
    project_root: Path
    data_dir: Path
    raw_dir: Path
    processed_dir: Path
    profiles_dir: Path
    database_path: Path
    vector_store_dir: Path
    model_cache_dir: Path
    debug: bool
    asr_provider: str
    asr_model: str
    asr_device: str
    asr_compute_type: str
    embedding_provider: str
    embedding_model: str
    bilibili_preview_seconds: int
    hf_endpoint: str


def load_config() -> AppConfig:
    project_root = Path(__file__).resolve().parents[2]
    data_dir = Path(os.getenv("CANGSHI_DATA_DIR", project_root / "data"))
    raw_dir = data_dir / "raw"
    processed_dir = data_dir / "processed"
    profiles_dir = data_dir / "profiles"
    database_path = Path(os.getenv("CANGSHI_DB_PATH", data_dir / "app.db"))
    vector_store_dir = Path(os.getenv("CANGSHI_VECTOR_DIR", processed_dir / "chroma"))
    model_cache_dir = Path(os.getenv("CANGSHI_MODEL_CACHE_DIR", processed_dir / "models"))
    debug = os.getenv("CANGSHI_DEBUG", "0") == "1"
    asr_provider = os.getenv("CANGSHI_ASR_PROVIDER", "faster_whisper")
    asr_model = os.getenv("CANGSHI_ASR_MODEL", "tiny")
    asr_device = os.getenv("CANGSHI_ASR_DEVICE", "auto")
    asr_compute_type = os.getenv("CANGSHI_ASR_COMPUTE_TYPE", "int8")
    embedding_provider = os.getenv("CANGSHI_EMBEDDING_PROVIDER", "sentence_transformers")
    embedding_model = os.getenv("CANGSHI_EMBEDDING_MODEL", "paraphrase-multilingual-MiniLM-L12-v2")
    bilibili_preview_seconds = max(int(os.getenv("CANGSHI_BILIBILI_PREVIEW_SECONDS", "60") or 60), 0)
    hf_endpoint = str(os.getenv("CANGSHI_HF_ENDPOINT", os.getenv("HF_ENDPOINT", "https://hf-mirror.com")) or "https://hf-mirror.com")

    return AppConfig(
        project_root=project_root,
        data_dir=data_dir,
        raw_dir=raw_dir,
        processed_dir=processed_dir,
        profiles_dir=profiles_dir,
        database_path=database_path,
        vector_store_dir=vector_store_dir,
        model_cache_dir=model_cache_dir,
        debug=debug,
        asr_provider=asr_provider,
        asr_model=asr_model,
        asr_device=asr_device,
        asr_compute_type=asr_compute_type,
        embedding_provider=embedding_provider,
        embedding_model=embedding_model,
        bilibili_preview_seconds=bilibili_preview_seconds,
        hf_endpoint=hf_endpoint,
    )