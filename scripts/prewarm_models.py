"""预热本地模型缓存，避免第一次执行时临时拉模型。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from packages.knowledge.asr_service import FasterWhisperEngine
from packages.knowledge.model_runtime import (
    get_sentence_transformers_cache_dir,
    get_whisper_download_root,
    prepare_model_runtime,
    resolve_sentence_transformers_model_source,
)
from services.api.config import load_config


def main() -> None:
    """预先拉取 ASR 和向量模型。"""
    config = load_config()
    runtime = prepare_model_runtime(config)

    asr_engine = FasterWhisperEngine(
        model_name=config.asr_model,
        device=config.asr_device,
        compute_type=config.asr_compute_type,
        download_root=get_whisper_download_root(config),
    )
    vector_engine = warm_sentence_transformer(config)

    print(
        json.dumps(
            {
                'status': 'ready',
                'hf_endpoint': runtime['hf_endpoint'],
                'asr_model': config.asr_model,
                'embedding_model': config.embedding_model,
                'whisper_download_root': runtime['whisper_download_root'],
                'sentence_transformers_home': runtime['sentence_transformers_home'],
                'asr_engine': type(asr_engine).__name__,
                'vector_engine': type(vector_engine).__name__,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def warm_sentence_transformer(config):
    """预热向量模型缓存，有本地快照就直接复用，没有才允许首次下载。"""
    from sentence_transformers import SentenceTransformer  # type: ignore

    model_name = str(getattr(config, 'embedding_model', 'paraphrase-multilingual-MiniLM-L12-v2') or 'paraphrase-multilingual-MiniLM-L12-v2')
    model_source = resolve_sentence_transformers_model_source(config, model_name)
    local_only = model_source != model_name
    return SentenceTransformer(
        model_source,
        cache_folder=str(get_sentence_transformers_cache_dir(config)),
        local_files_only=local_only,
    )


if __name__ == '__main__':
    main()