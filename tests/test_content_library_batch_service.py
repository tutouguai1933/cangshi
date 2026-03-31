"""批量内容处理服务的单元测试。"""

from __future__ import annotations

import shutil
import unittest
from unittest import mock
from pathlib import Path
from uuid import uuid4

from packages.core.models import EmbeddingJobInput, ItemInput, KnowledgeChunkInput, KnowledgeDocumentInput
from packages.knowledge.content_library_batch_service import ContentLibraryBatchService
from packages.storage.db import Database
from packages.storage.item_repository import ItemRepository
from packages.storage.knowledge_repository import KnowledgeRepository
from packages.storage.media_repository import MediaRepository


class _FakeVectorService:
    def __init__(self, knowledge_repo: KnowledgeRepository) -> None:
        self._knowledge_repo = knowledge_repo
        self.called_job_ids: list[int] = []

    def run_job(self, job_id: int) -> dict:
        self.called_job_ids.append(job_id)
        job = self._knowledge_repo.update_embedding_job(
            job_id,
            provider='sentence_transformers',
            model_name='fake-mini',
            status='completed',
            vector_dimensions=4,
        )
        return {'id': job.id, 'status': job.status}


class _FakeConfig:
    def __init__(self, workdir: Path) -> None:
        self.processed_dir = workdir / 'processed'
        self.bilibili_preview_seconds = 60
        self.asr_model = 'tiny'


class ContentLibraryBatchServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.workdir = Path('tests') / f'content-library-batch-{uuid4().hex}'
        self.workdir.mkdir(parents=True, exist_ok=True)
        self.db = Database(self.workdir / 'app.db')
        self.db.initialize()
        self.item_repo = ItemRepository(self.db)
        self.knowledge_repo = KnowledgeRepository(self.db)
        self.media_repo = MediaRepository(self.db)
        self.config = _FakeConfig(self.workdir)

    def tearDown(self) -> None:
        shutil.rmtree(self.workdir, ignore_errors=True)

    def test_index_job_creates_document_and_completes(self) -> None:
        item = self.item_repo.create_item(
            ItemInput(
                source_type='bilibili_favorite_video',
                source_platform='bilibili',
                url='https://www.bilibili.com/video/BV1abc123',
                title='番茄工作法拆解',
                content_text='先设定目标，再切成专注时间块。',
                summary='先设定目标，再切成专注时间块。',
                tags=[],
                category_primary='',
                category_secondary='',
            )
        )
        fake_vector = _FakeVectorService(self.knowledge_repo)
        service = ContentLibraryBatchService(self.db, self.config, vector_service=fake_vector)

        created = service.start_index_job({'platform': 'bilibili'}, start_immediately=False)
        self.assertEqual(created['total_count'], 1)

        finished = service.run_job_inline(created['id'])
        self.assertEqual(finished['status'], 'completed')
        self.assertEqual(finished['success_count'], 1)
        document = self.knowledge_repo.find_document_for_item(item.id)
        self.assertIsNotNone(document)
        self.assertGreater(self.knowledge_repo.count_chunks(document.id), 0)
        self.assertEqual(len(fake_vector.called_job_ids), 1)
        row = self.item_repo.list_item_library_rows(limit=5, platform='bilibili')[0]
        self.assertEqual(row['retrieval_status'], '已检索')

    def test_video_asr_job_marks_unsupported_platform_as_failed(self) -> None:
        self.item_repo.create_item(
            ItemInput(
                source_type='douyin_favorite_video',
                source_platform='douyin',
                url='https://www.douyin.com/video/123',
                title='抖音视频',
                content_text='视频摘要',
                summary='视频摘要',
                tags=[],
                category_primary='',
                category_secondary='',
            )
        )
        service = ContentLibraryBatchService(self.db, self.config, vector_service=_FakeVectorService(self.knowledge_repo))

        created = service.start_video_asr_job({}, start_immediately=False)
        self.assertEqual(created['total_count'], 1)

        finished = service.run_job_inline(created['id'])
        self.assertEqual(finished['status'], 'completed')
        self.assertEqual(finished['failed_count'], 1)
        self.assertEqual(finished['success_count'], 0)



    def test_index_job_defaults_to_unindexed_scope(self) -> None:
        item = self.item_repo.create_item(
            ItemInput(
                source_type='bilibili_favorite_video',
                source_platform='bilibili',
                url='https://www.bilibili.com/video/BV1done123',
                title='已处理内容',
                content_text='已经做过检索。',
                summary='已经做过检索。',
                tags=[],
                category_primary='',
                category_secondary='',
            )
        )
        document = self.knowledge_repo.create_document(
            KnowledgeDocumentInput(
                item_id=item.id,
                source_platform='bilibili',
                source_type=item.source_type,
                title=item.title,
                content_text=item.content_text,
                source_url=item.url,
                summary=item.summary,
                status='completed',
            )
        )
        self.knowledge_repo.replace_chunks(
            document.id,
            [KnowledgeChunkInput(knowledge_document_id=document.id, chunk_index=0, text='已经做过检索。', token_count=8, status='queued')],
        )
        self.knowledge_repo.create_embedding_job(
            EmbeddingJobInput(
                knowledge_document_id=document.id,
                provider='sentence_transformers',
                model_name='mini',
                status='completed',
                vector_dimensions=4,
            )
        )
        service = ContentLibraryBatchService(self.db, self.config, vector_service=_FakeVectorService(self.knowledge_repo))

        created = service.start_index_job({'platform': 'bilibili'}, start_immediately=False)

        self.assertEqual(created['total_count'], 0)

    def test_video_asr_failure_marks_asset_and_job_failed(self) -> None:
        item = self.item_repo.create_item(
            ItemInput(
                source_type='bilibili_favorite_video',
                source_platform='bilibili',
                url='https://www.bilibili.com/video/BV1fail123',
                title='会失败的视频',
                content_text='等待语音分析',
                summary='等待语音分析',
                tags=[],
                category_primary='',
                category_secondary='',
            )
        )
        service = ContentLibraryBatchService(self.db, self.config, vector_service=_FakeVectorService(self.knowledge_repo))

        class _BrokenPipeline:
            def __init__(self, *args, **kwargs) -> None:
                pass

            def process(self, **kwargs):
                raise RuntimeError('模拟下载失败')

        created = service.start_video_asr_job({'platform': 'bilibili'}, start_immediately=False)
        with mock.patch('packages.knowledge.content_library_batch_service.BilibiliMediaPipeline', _BrokenPipeline):
            finished = service.run_job_inline(created['id'])

        self.assertEqual(finished['failed_count'], 1)
        asr_job = self.media_repo.find_latest_asr_job_for_item(item.id)
        asset = self.media_repo.find_audio_asset_by_item(item.id)
        self.assertIsNotNone(asr_job)
        self.assertIsNotNone(asset)
        self.assertEqual(asr_job.status, 'failed')
        self.assertEqual(asset.status, 'failed')

if __name__ == '__main__':
    unittest.main()
