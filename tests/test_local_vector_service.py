from __future__ import annotations

import unittest
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from packages.core.models import EmbeddingJobInput, ItemInput, KnowledgeChunkInput, KnowledgeDocumentInput
from packages.knowledge.vector_service import LocalVectorService
from packages.storage.db import Database
from packages.storage.item_repository import ItemRepository
from packages.storage.knowledge_repository import KnowledgeRepository


@dataclass(frozen=True)
class _FakeConfig:
    vector_store_dir: Path
    embedding_provider: str = 'sentence_transformers'
    embedding_model: str = 'fake-model'


class _FakeEmbedder:
    def encode(self, texts: list[str]) -> list[list[float]]:
        return [[float(len(text)), 0.5] for text in texts]


class _FakeCollection:
    def __init__(self) -> None:
        self._rows: dict[str, dict] = {}

    @property
    def ids(self) -> list[str]:
        return list(self._rows.keys())

    @property
    def metadatas(self) -> list[dict]:
        return [row['metadata'] for row in self._rows.values()]

    def upsert(self, ids, embeddings, metadatas, documents) -> None:
        for index, row_id in enumerate(ids):
            self._rows[str(row_id)] = {
                'embedding': embeddings[index],
                'metadata': metadatas[index],
                'document': documents[index],
            }

    def get(self, where=None, include=None):
        rows = self._filter_rows(where)
        return {
            'ids': list(rows.keys()),
            'documents': [row['document'] for row in rows.values()],
            'metadatas': [row['metadata'] for row in rows.values()],
        }

    def delete(self, ids=None, where=None):
        if ids:
            for row_id in ids:
                self._rows.pop(str(row_id), None)
            return
        for row_id in list(self._filter_rows(where).keys()):
            self._rows.pop(row_id, None)

    def query(self, query_embeddings, n_results, include, where=None):
        rows = list(self._filter_rows(where).items())
        ids = [row_id for row_id, _ in rows][:n_results]
        documents = [row['document'] for _, row in rows][:n_results]
        metadatas = [row['metadata'] for _, row in rows][:n_results]
        distances = [0.05 for _ in ids]
        return {
            'ids': [ids],
            'documents': [documents],
            'metadatas': [metadatas],
            'distances': [distances],
        }

    def _filter_rows(self, where=None) -> dict[str, dict]:
        if not where:
            return dict(self._rows)
        result: dict[str, dict] = {}
        for row_id, row in self._rows.items():
            metadata = row['metadata']
            matched = True
            for key, value in dict(where).items():
                if metadata.get(key) != value:
                    matched = False
                    break
            if matched:
                result[row_id] = row
        return result


class _FakeClient:
    def __init__(self, collection: _FakeCollection) -> None:
        self._collection = collection

    def get_or_create_collection(self, name: str):
        return self._collection


class LocalVectorServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db_path = Path('tests') / f'local-vector-service-{uuid4().hex}.db'
        self.db = Database(self.db_path)
        self.db.initialize()
        self.item_repo = ItemRepository(self.db)
        self.knowledge_repo = KnowledgeRepository(self.db)
        self.item = self.item_repo.create_item(
            ItemInput(
                source_type='bilibili_favorite_video',
                source_platform='bilibili',
                url='https://www.bilibili.com/video/BV1test',
                title='向量测试视频',
                author='作者A',
                content_text='第一段文本。第二段文本。',
                summary='第一段文本。第二段文本。',
                category_primary='视频收藏',
                category_secondary='B站',
                tags=['B站'],
                scenes=['bilibili'],
            )
        )
        self.document = self.knowledge_repo.create_document(
            KnowledgeDocumentInput(
                item_id=self.item.id,
                source_platform='bilibili',
                source_type='bilibili_favorite_video',
                title='向量测试视频',
                content_text='第一段文本。第二段文本。',
                source_url=self.item.url,
                summary='第一段文本。第二段文本。',
                status='completed',
            )
        )
        self.knowledge_repo.replace_chunks(
            self.document.id,
            [
                KnowledgeChunkInput(
                    knowledge_document_id=self.document.id,
                    chunk_index=0,
                    text='第一段文本',
                    token_count=5,
                    status='completed',
                    embedding_status='pending',
                ),
                KnowledgeChunkInput(
                    knowledge_document_id=self.document.id,
                    chunk_index=1,
                    text='第二段文本',
                    token_count=5,
                    status='completed',
                    embedding_status='pending',
                ),
            ],
        )
        self.embedding_job = self.knowledge_repo.create_embedding_job(
            EmbeddingJobInput(
                knowledge_document_id=self.document.id,
                provider='pending',
                model_name='pending',
                status='queued',
                raw_payload={'item_id': self.item.id},
            )
        )
        self.collection = _FakeCollection()
        self.service = LocalVectorService(
            self.db,
            _FakeConfig(vector_store_dir=Path('tests') / 'fake-chroma'),
            embedder=_FakeEmbedder(),
            client=_FakeClient(self.collection),
        )

    def tearDown(self) -> None:
        try:
            if self.db_path.exists():
                self.db_path.unlink()
        except PermissionError:
            pass

    def test_run_job_indexes_chunks_and_marks_job_completed(self) -> None:
        result = self.service.run_job(self.embedding_job.id)

        updated = self.knowledge_repo.get_embedding_job(self.embedding_job.id)
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(result['knowledge_document_id'], self.document.id)
        self.assertEqual(updated.status, 'completed')
        self.assertEqual(updated.provider, 'sentence_transformers')
        self.assertEqual(updated.model_name, 'fake-model')
        self.assertEqual(updated.vector_dimensions, 2)
        self.assertEqual(len(self.collection.ids), 2)
        self.assertEqual(self.collection.metadatas[0]['item_id'], self.item.id)

    def test_run_job_removes_stale_vectors_when_document_chunks_change(self) -> None:
        self.service.run_job(self.embedding_job.id)
        old_ids = set(self.collection.ids)

        self.knowledge_repo.replace_chunks(
            self.document.id,
            [
                KnowledgeChunkInput(
                    knowledge_document_id=self.document.id,
                    chunk_index=0,
                    text='更新后的唯一片段',
                    token_count=8,
                    status='completed',
                    embedding_status='pending',
                )
            ],
        )
        self.knowledge_repo.update_embedding_job(
            self.embedding_job.id,
            provider='pending',
            model_name='pending',
            status='queued',
            vector_dimensions=0,
        )

        self.service.run_job(self.embedding_job.id)

        self.assertEqual(len(self.collection.ids), 1)
        self.assertNotEqual(set(self.collection.ids), old_ids)

    def test_semantic_search_returns_chunk_level_results(self) -> None:
        self.service.run_job(self.embedding_job.id)

        results = self.service.semantic_search('第二段', limit=5, platform='bilibili')

        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]['title'], '向量测试视频')
        self.assertEqual(results[0]['source_platform'], 'bilibili')
        self.assertTrue(results[0]['detail_url'].startswith('/items/'))

    def test_semantic_search_applies_platform_filter_before_limiting_results(self) -> None:
        self.collection.upsert(
            ids=['xhs-1', 'bili-1'],
            embeddings=[[1.0, 0.5], [2.0, 0.5]],
            metadatas=[
                {
                    'knowledge_document_id': 999,
                    'knowledge_chunk_id': 1,
                    'item_id': 999,
                    'title': '小红书内容',
                    'source_platform': 'xiaohongshu',
                    'source_type': 'xiaohongshu_note',
                    'source_url': 'https://www.xiaohongshu.com/explore/1',
                    'chunk_index': 0,
                },
                {
                    'knowledge_document_id': self.document.id,
                    'knowledge_chunk_id': 2,
                    'item_id': self.item.id,
                    'title': '向量测试视频',
                    'source_platform': 'bilibili',
                    'source_type': 'bilibili_favorite_video',
                    'source_url': self.item.url,
                    'chunk_index': 0,
                },
            ],
            documents=['小红书片段', 'B站片段'],
        )

        results = self.service.semantic_search('测试', limit=1, platform='bilibili')

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]['source_platform'], 'bilibili')
        self.assertEqual(results[0]['title'], '向量测试视频')

    def test_list_jobs_includes_document_context(self) -> None:
        jobs = self.service.list_jobs(limit=10, status='queued', platform='bilibili')

        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]['id'], self.embedding_job.id)
        self.assertEqual(jobs[0]['title'], '向量测试视频')
        self.assertEqual(jobs[0]['source_platform'], 'bilibili')


if __name__ == '__main__':
    unittest.main()
