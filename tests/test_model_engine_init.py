from __future__ import annotations

import sys
import types
import unittest
from pathlib import Path

from packages.knowledge.asr_service import FasterWhisperEngine
from packages.knowledge.vector_service import SentenceTransformerEmbeddingEngine


class ModelEngineInitTests(unittest.TestCase):
    def test_faster_whisper_engine_passes_download_root(self) -> None:
        captured: dict[str, object] = {}
        fake_module = types.ModuleType('faster_whisper')

        class FakeWhisperModel:
            def __init__(self, model_name, **kwargs):
                captured['model_name'] = model_name
                captured['kwargs'] = kwargs

        fake_module.WhisperModel = FakeWhisperModel
        previous = sys.modules.get('faster_whisper')
        sys.modules['faster_whisper'] = fake_module
        try:
            FasterWhisperEngine(
                model_name='tiny',
                device='cpu',
                compute_type='int8',
                download_root=Path('tests') / 'tmp-model-cache' / 'fw',
            )
        finally:
            if previous is not None:
                sys.modules['faster_whisper'] = previous
            else:
                sys.modules.pop('faster_whisper', None)

        self.assertEqual(captured['model_name'], 'tiny')
        self.assertEqual(captured['kwargs']['device'], 'cpu')
        self.assertEqual(captured['kwargs']['compute_type'], 'int8')
        self.assertTrue(str(captured['kwargs']['download_root']).endswith('fw'))

    def test_sentence_transformer_engine_passes_cache_folder(self) -> None:
        captured: dict[str, object] = {}
        fake_module = types.ModuleType('sentence_transformers')

        class FakeSentenceTransformer:
            def __init__(self, model_name, **kwargs):
                captured['model_name'] = model_name
                captured['kwargs'] = kwargs

        fake_module.SentenceTransformer = FakeSentenceTransformer
        previous = sys.modules.get('sentence_transformers')
        sys.modules['sentence_transformers'] = fake_module
        try:
            SentenceTransformerEmbeddingEngine(
                model_name='paraphrase-multilingual-MiniLM-L12-v2',
                cache_folder='D:/tmp/model-cache',
            )
        finally:
            if previous is not None:
                sys.modules['sentence_transformers'] = previous
            else:
                sys.modules.pop('sentence_transformers', None)

        self.assertEqual(captured['model_name'], 'paraphrase-multilingual-MiniLM-L12-v2')
        self.assertEqual(captured['kwargs']['cache_folder'], 'D:/tmp/model-cache')
        self.assertEqual(captured['kwargs']['local_files_only'], True)


class TestModelEngineValueConversion(unittest.TestCase):
    def test_sentence_transformer_engine_encode_returns_python_float(self) -> None:
        fake_module = types.ModuleType('sentence_transformers')

        class FakeSentenceTransformer:
            def __init__(self, model_name, **kwargs):
                self.model_name = model_name
                self.kwargs = kwargs

            def encode(self, texts, normalize_embeddings=True):
                import numpy as np
                return [np.array([np.float32(1.5), np.float32(2.5)]) for _ in texts]

        previous = sys.modules.get('sentence_transformers')
        fake_module.SentenceTransformer = FakeSentenceTransformer
        sys.modules['sentence_transformers'] = fake_module
        try:
            engine = SentenceTransformerEmbeddingEngine(
                model_name='paraphrase-multilingual-MiniLM-L12-v2',
                cache_folder='D:/tmp/model-cache',
            )
            vectors = engine.encode(['hello'])
        finally:
            if previous is not None:
                sys.modules['sentence_transformers'] = previous
            else:
                sys.modules.pop('sentence_transformers', None)

        self.assertEqual(vectors, [[1.5, 2.5]])
        self.assertIsInstance(vectors[0][0], float)


if __name__ == '__main__':
    unittest.main()