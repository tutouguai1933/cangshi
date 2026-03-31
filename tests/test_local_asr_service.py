from __future__ import annotations

import unittest
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from packages.core.models import AsrJobInput, AudioAssetInput, ItemInput, KnowledgeDocumentInput
from packages.knowledge.asr_service import AsrTranscriptResult, LocalAsrService
from packages.storage.db import Database
from packages.storage.item_repository import ItemRepository
from packages.storage.knowledge_repository import KnowledgeRepository
from packages.storage.media_repository import MediaRepository


class _FakeEngine:
    def transcribe(self, audio_path: Path) -> AsrTranscriptResult:
        return AsrTranscriptResult(
            transcript_text='这是本地 ASR 结果。第二句。',
            language_code='zh',
            provider='fake_local_asr',
            model_name='fake-small',
            raw_payload={'audio_path': str(audio_path)},
        )


class LocalAsrServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db_path = Path('tests') / f'local-asr-service-{uuid4().hex}.db'
        self.audio_path = Path('tests') / f'local-asr-audio-{uuid4().hex}.mp3'
        self.audio_path.write_bytes(b'fake-audio')
        self.db = Database(self.db_path)
        self.db.initialize()
        self.item_repo = ItemRepository(self.db)
        self.knowledge_repo = KnowledgeRepository(self.db)
        self.media_repo = MediaRepository(self.db)
        self.item = self.item_repo.create_item(
            ItemInput(
                source_type='bilibili_favorite_video',
                source_platform='bilibili',
                url='https://www.bilibili.com/video/BV1localasr',
                title='本地转写测试视频',
                author='作者A',
                content_text='旧摘要',
                summary='旧摘要',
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
                title=self.item.title,
                content_text='旧摘要',
                source_url=self.item.url,
                summary='旧摘要',
                status='queued',
            )
        )
        self.asset = self.media_repo.create_audio_asset(
            AudioAssetInput(
                item_id=self.item.id,
                source_platform='bilibili',
                source_url=self.item.url,
                asset_type='audio_stub',
                title=self.item.title,
                local_path=str(self.audio_path),
                status='downloaded',
            )
        )
        self.job = self.media_repo.create_asr_job(
            AsrJobInput(
                item_id=self.item.id,
                audio_asset_id=self.asset.id,
                provider='pending',
                model_name='pending',
                status='audio_ready',
            )
        )
        self.config = SimpleNamespace(asr_provider='faster_whisper', asr_model='small', asr_device='cpu')

    def tearDown(self) -> None:
        try:
            if self.db_path.exists():
                self.db_path.unlink()
            if self.audio_path.exists():
                self.audio_path.unlink()
        except PermissionError:
            pass

    def test_run_job_updates_job_item_and_knowledge(self) -> None:
        service = LocalAsrService(self.db, self.config, engine=_FakeEngine())

        result = service.run_job(self.job.id)

        refreshed_job = self.media_repo.get_asr_job(self.job.id)
        refreshed_item = self.item_repo.get_item(self.item.id)
        refreshed_document = self.knowledge_repo.find_document_for_item(self.item.id, 'primary_text')
        embedding_jobs = self.knowledge_repo.list_embedding_jobs(knowledge_document_id=refreshed_document.id)

        self.assertEqual(result['status'], 'completed')
        self.assertEqual(refreshed_job.status, 'completed')
        self.assertIn('本地 ASR 结果', refreshed_job.transcript_text)
        self.assertIn('本地 ASR 结果', refreshed_item.content_text)
        self.assertIn('本地 ASR 结果', refreshed_document.content_text)
        self.assertEqual(len(self.knowledge_repo.list_chunks(refreshed_document.id)) > 0, True)
        self.assertEqual(len(embedding_jobs), 1)
        self.assertEqual(embedding_jobs[0].status, 'queued')


if __name__ == '__main__':
    unittest.main()