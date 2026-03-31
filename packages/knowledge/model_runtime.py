"""模型运行时辅助工具，统一管理镜像地址和本地缓存目录。"""

from __future__ import annotations

import os
from pathlib import Path


def prepare_model_runtime(config) -> dict[str, str]:
    """准备模型下载和缓存环境。"""
    model_cache_dir = Path(getattr(config, 'model_cache_dir')).expanduser().resolve()
    hf_home = model_cache_dir / 'huggingface'
    sentence_home = model_cache_dir / 'sentence-transformers'
    whisper_home = model_cache_dir / 'faster-whisper'
    transformers_home = hf_home / 'transformers'
    hub_home = hf_home / 'hub'

    for path in [model_cache_dir, hf_home, sentence_home, whisper_home, transformers_home, hub_home]:
        path.mkdir(parents=True, exist_ok=True)

    hf_endpoint = str(getattr(config, 'hf_endpoint', '') or 'https://hf-mirror.com')
    os.environ['HF_ENDPOINT'] = hf_endpoint
    os.environ['HF_HOME'] = str(hf_home)
    os.environ['HUGGINGFACE_HUB_CACHE'] = str(hub_home)
    os.environ['TRANSFORMERS_CACHE'] = str(transformers_home)
    os.environ['SENTENCE_TRANSFORMERS_HOME'] = str(sentence_home)

    return {
        'hf_endpoint': hf_endpoint,
        'model_cache_dir': str(model_cache_dir),
        'hf_home': str(hf_home),
        'hub_cache': str(hub_home),
        'transformers_cache': str(transformers_home),
        'sentence_transformers_home': str(sentence_home),
        'whisper_download_root': str(whisper_home),
    }


def get_whisper_download_root(config) -> Path:
    """返回 Whisper 模型缓存目录。"""
    runtime = prepare_model_runtime(config)
    return Path(runtime['whisper_download_root'])


def get_sentence_transformers_cache_dir(config) -> Path:
    """返回向量模型缓存目录。"""
    runtime = prepare_model_runtime(config)
    return Path(runtime['sentence_transformers_home'])


def resolve_sentence_transformers_model_source(config, model_name: str) -> str:
    """优先返回本地快照目录，避免向量模型再次访问远端。"""
    cache_dir = get_sentence_transformers_cache_dir(config)
    candidates = [str(model_name)]
    if '/' not in str(model_name):
        candidates.append(f'sentence-transformers/{model_name}')
    for candidate in candidates:
        cache_key = 'models--' + candidate.replace('/', '--')
        snapshots_dir = cache_dir / cache_key / 'snapshots'
        if not snapshots_dir.exists():
            continue
        snapshot_dirs = [path for path in snapshots_dir.iterdir() if path.is_dir()]
        if not snapshot_dirs:
            continue
        snapshot_dirs.sort(key=lambda item: item.stat().st_mtime, reverse=True)
        return str(snapshot_dirs[0])
    return str(model_name)


def enable_offline_model_runtime() -> None:
    """强制模型加载走本地缓存，不再探测远端。"""
    os.environ['HF_HUB_OFFLINE'] = '1'
    os.environ['TRANSFORMERS_OFFLINE'] = '1'