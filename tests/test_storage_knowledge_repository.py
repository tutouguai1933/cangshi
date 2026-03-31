from __future__ import annotations

import unittest
from pathlib import Path
from uuid import uuid4

from packages.core.models import EmbeddingJobInput, KnowledgeChunkInput, KnowledgeDocumentInput
from packages.storage.db import Database
from packages.storage.knowledge_repository import KnowledgeRepository


class KnowledgeRepositoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db_path = Path('tests') / f'knowledge-{uuid4().hex}.db'
        self.db = Database(self.db_path)
        self.db.initialize()
        self.repo = KnowledgeRepository(self.db)

    def tearDown(self) -> None:
        try:
            if self.db_path.exists():
                self.db_path.unlink()
        except PermissionError:
            pass

    def test_create_document_and_chunks(self) -> None:
        document = self.repo.create_document(
            KnowledgeDocumentInput(
                item_id=1,
                source_platform='bilibili',
                source_type='bilibili_favorite_video',
                title='测试视频',
                content_text='第一段。第二段。',
                status='queued',
            )
        )

        self.repo.replace_chunks(
            document.id,
            [
                KnowledgeChunkInput(
                    knowledge_document_id=document.id,
                    chunk_index=0,
                    text='第一段。',
                    token_count=4,
                    status='queued',
                ),
                KnowledgeChunkInput(
                    knowledge_document_id=document.id,
                    chunk_index=1,
                    text='第二段。',
                    token_count=4,
                    status='queued',
                ),
            ],
        )

        fetched = self.repo.get_document(document.id)
        chunks = self.repo.list_chunks(document.id)

        self.assertIsNotNone(fetched)
        self.assertEqual(fetched.item_id, 1)
        self.assertEqual(len(chunks), 2)

    def test_create_embedding_job(self) -> None:
        document = self.repo.create_document(
            KnowledgeDocumentInput(
                item_id=2,
                source_platform='bilibili',
                source_type='bilibili_favorite_video',
                title='另一个测试视频',
                content_text='只有一段。',
                status='queued',
            )
        )

        job = self.repo.create_embedding_job(
            EmbeddingJobInput(
                knowledge_document_id=document.id,
                status='queued',
                provider='pending',
                model_name='pending',
            )
        )

        self.assertEqual(job.status, 'queued')
        self.assertEqual(job.knowledge_document_id, document.id)

    def test_create_embedding_job_requeues_completed_record(self) -> None:
        document = self.repo.create_document(
            KnowledgeDocumentInput(
                item_id=22,
                source_platform='bilibili',
                source_type='bilibili_favorite_video',
                title='向量重排测试',
                content_text='只有一段。',
                status='completed',
            )
        )
        first = self.repo.create_embedding_job(
            EmbeddingJobInput(
                knowledge_document_id=document.id,
                status='completed',
                provider='pending',
                model_name='pending',
                raw_payload={'source': 'old'},
            )
        )

        second = self.repo.create_embedding_job(
            EmbeddingJobInput(
                knowledge_document_id=document.id,
                status='queued',
                provider='pending',
                model_name='pending',
                raw_payload={'source': 'refresh'},
            )
        )

        self.assertEqual(first.id, second.id)
        self.assertEqual(second.status, 'queued')
        self.assertEqual(second.error_message, '')
        self.assertEqual(second.raw_payload.get('source'), 'refresh')

    def test_create_document_reuses_existing_primary_text_for_same_item(self) -> None:
        first = self.repo.create_document(
            KnowledgeDocumentInput(
                item_id=3,
                source_platform='bilibili',
                source_type='bilibili_favorite_video',
                title='重复文档',
                content_text='重复文档',
                document_type='primary_text',
                status='queued',
            )
        )

        second = self.repo.create_document(
            KnowledgeDocumentInput(
                item_id=3,
                source_platform='bilibili',
                source_type='bilibili_favorite_video',
                title='重复文档',
                content_text='重复文档',
                document_type='primary_text',
                status='queued',
            )
        )

        self.assertEqual(first.id, second.id)
        self.assertEqual(len(self.repo.list_documents_for_item(3)), 1)


if __name__ == '__main__':
    unittest.main()