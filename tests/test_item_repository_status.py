import unittest
from pathlib import Path
from uuid import uuid4

from packages.core.models import AsrJobInput, AudioAssetInput, EmbeddingJobInput, ItemInput, KnowledgeChunkInput, KnowledgeDocumentInput
from packages.storage.db import Database
from packages.storage.item_repository import ItemRepository
from packages.storage.knowledge_repository import KnowledgeRepository
from packages.storage.media_repository import MediaRepository


class ItemRepositoryStatusTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db_path = Path('tests') / f'item-status-{uuid4().hex}.db'
        self.db = Database(self.db_path)
        self.db.initialize()
        self.item_repo = ItemRepository(self.db)
        self.knowledge_repo = KnowledgeRepository(self.db)
        self.media_repo = MediaRepository(self.db)

    def tearDown(self) -> None:
        try:
            if self.db_path.exists():
                self.db_path.unlink()
        except PermissionError:
            pass

    def test_library_rows_include_processing_statuses(self) -> None:
        bilibili_item = self.item_repo.create_item(
            ItemInput(
                source_type='bilibili_favorite_video',
                source_platform='bilibili',
                url='https://www.bilibili.com/video/BV1status',
                title='雅思视频',
                tags=[],
                category_primary='',
                category_secondary='',
                content_text='这是一段视频内容',
                summary='摘要',
            )
        )
        self.item_repo.create_item(
            ItemInput(
                source_type='douyin_favorite_video',
                source_platform='douyin',
                url='https://www.douyin.com/video/123',
                title='抖音视频',
                tags=[],
                category_primary='',
                category_secondary='',
                content_text='抖音内容',
                summary='抖音摘要',
            )
        )

        doc = self.knowledge_repo.create_document(
            KnowledgeDocumentInput(
                item_id=bilibili_item.id,
                source_platform='bilibili',
                source_type='bilibili_favorite_video',
                title=bilibili_item.title,
                content_text='文档正文',
                source_url=bilibili_item.url,
                summary='文档摘要',
                status='completed',
            )
        )
        self.knowledge_repo.replace_chunks(doc.id, [
            KnowledgeChunkInput(knowledge_document_id=doc.id, chunk_index=0, text='第一段', token_count=3),
        ])
        self.knowledge_repo.create_embedding_job(
            EmbeddingJobInput(
                knowledge_document_id=doc.id,
                provider='sentence_transformers',
                model_name='mini',
                status='completed',
                vector_dimensions=384,
            )
        )
        asset = self.media_repo.create_audio_asset(
            AudioAssetInput(
                item_id=bilibili_item.id,
                source_platform='bilibili',
                source_url=bilibili_item.url,
                asset_type='audio_stub',
                title='音频',
                local_path='tests/fake.mp3',
                status='downloaded',
            )
        )
        self.media_repo.create_asr_job(
            AsrJobInput(
                item_id=bilibili_item.id,
                audio_asset_id=asset.id,
                provider='faster_whisper',
                model_name='tiny',
                status='completed',
                transcript_text='转写完成',
            )
        )

        rows = self.item_repo.list_item_library_rows(limit=10)
        rows_by_platform = {row['item'].source_platform: row for row in rows}

        self.assertEqual(rows_by_platform['bilibili']['retrieval_status'], '已检索')
        self.assertEqual(rows_by_platform['bilibili']['asr_status'], '已语音识别')
        self.assertTrue(rows_by_platform['bilibili']['effective_tags'])
        self.assertEqual(rows_by_platform['douyin']['asr_status'], '暂未支持')

    def test_platform_and_state_filters_work_together(self) -> None:
        bilibili_item = self.item_repo.create_item(
            ItemInput(
                source_type='bilibili_favorite_video',
                source_platform='bilibili',
                url='https://www.bilibili.com/video/BV1filter',
                title='B站过滤测试',
                content_text='内容',
            )
        )
        self.item_repo.create_item(
            ItemInput(
                source_type='xiaohongshu_page_item',
                source_platform='xiaohongshu',
                url='https://www.xiaohongshu.com/explore/filter',
                title='小红书过滤测试',
                content_text='内容',
            )
        )
        doc = self.knowledge_repo.create_document(
            KnowledgeDocumentInput(
                item_id=bilibili_item.id,
                source_platform='bilibili',
                source_type='bilibili_favorite_video',
                title=bilibili_item.title,
                content_text='文档正文',
                source_url=bilibili_item.url,
                summary='文档摘要',
                status='completed',
            )
        )
        self.knowledge_repo.create_embedding_job(
            EmbeddingJobInput(
                knowledge_document_id=doc.id,
                provider='sentence_transformers',
                model_name='mini',
                status='completed',
                vector_dimensions=384,
            )
        )

        rows = self.item_repo.list_item_library_rows(limit=10, platform='bilibili', state='indexed')

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['item'].id, bilibili_item.id)
        self.assertEqual(rows[0]['item'].source_platform, 'bilibili')
        self.assertEqual(self.item_repo.count_items(platform='bilibili', state='indexed'), 1)
        self.assertEqual(self.item_repo.count_items(platform='xiaohongshu', state='indexed'), 0)


if __name__ == '__main__':
    unittest.main()
