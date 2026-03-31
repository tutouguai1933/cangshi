from __future__ import annotations

import os
import shutil
import unittest
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from packages.knowledge.model_runtime import (
    enable_offline_model_runtime,
    get_sentence_transformers_cache_dir,
    get_whisper_download_root,
    prepare_model_runtime,
    resolve_sentence_transformers_model_source,
)


class ModelRuntimeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.model_root = Path('tests') / f'model-runtime-{uuid4().hex}'

    def tearDown(self) -> None:
        shutil.rmtree(self.model_root, ignore_errors=True)

    def test_prepare_model_runtime_sets_project_local_cache_paths(self) -> None:
        config = SimpleNamespace(
            model_cache_dir=self.model_root,
            hf_endpoint='https://hf-mirror.com',
        )

        runtime = prepare_model_runtime(config)

        self.assertEqual(runtime['hf_endpoint'], 'https://hf-mirror.com')
        self.assertTrue(Path(runtime['whisper_download_root']).exists())
        self.assertTrue(Path(runtime['sentence_transformers_home']).exists())
        self.assertEqual(os.environ['HF_ENDPOINT'], 'https://hf-mirror.com')
        self.assertIn('huggingface', os.environ['HF_HOME'])
        self.assertIn('sentence-transformers', os.environ['SENTENCE_TRANSFORMERS_HOME'])

    def test_enable_offline_model_runtime_sets_offline_flags(self) -> None:
        enable_offline_model_runtime()

        self.assertEqual(os.environ['HF_HUB_OFFLINE'], '1')
        self.assertEqual(os.environ['TRANSFORMERS_OFFLINE'], '1')

    def test_helpers_return_stable_subdirectories(self) -> None:
        config = SimpleNamespace(
            model_cache_dir=self.model_root,
            hf_endpoint='https://hf-mirror.com',
        )

        whisper_root = get_whisper_download_root(config)
        sentence_root = get_sentence_transformers_cache_dir(config)

        self.assertEqual(whisper_root.name, 'faster-whisper')
        self.assertEqual(sentence_root.name, 'sentence-transformers')
        self.assertTrue(whisper_root.exists())
        self.assertTrue(sentence_root.exists())

    def test_resolve_sentence_transformers_model_source_prefers_local_snapshot(self) -> None:
        config = SimpleNamespace(
            model_cache_dir=self.model_root,
            hf_endpoint='https://hf-mirror.com',
        )
        snapshot_dir = get_sentence_transformers_cache_dir(config) / 'models--sentence-transformers--paraphrase-multilingual-MiniLM-L12-v2' / 'snapshots' / 'abc123'
        snapshot_dir.mkdir(parents=True, exist_ok=True)

        resolved = resolve_sentence_transformers_model_source(config, 'paraphrase-multilingual-MiniLM-L12-v2')

        self.assertEqual(Path(resolved), snapshot_dir)


if __name__ == '__main__':
    unittest.main()