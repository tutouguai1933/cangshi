from __future__ import annotations

import unittest
from pathlib import Path
from uuid import uuid4

from packages.core.models import AsrJobInput, AudioAssetInput
from packages.storage.db import Database
from packages.storage.media_repository import MediaRepository


class MediaRepositoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db_path = Path('tests') / f'media-{uuid4().hex}.db'
        self.db = Database(self.db_path)
        self.db.initialize()
        self.repo = MediaRepository(self.db)

    def tearDown(self) -> None:
        try:
            if self.db_path.exists():
                self.db_path.unlink()
        except PermissionError:
            pass

    def test_create_audio_asset_and_asr_job(self) -> None:
        asset = self.repo.create_audio_asset(
            AudioAssetInput(
                item_id=1,
                source_platform='bilibili',
                source_url='https://www.bilibili.com/video/BV1abc123',
                asset_type='audio_stub',
                status='queued',
                title='测试音频',
            )
        )
        job = self.repo.create_asr_job(
            AsrJobInput(
                item_id=1,
                audio_asset_id=asset.id,
                provider='pending',
                model_name='pending',
                status='queued',
            )
        )

        self.assertEqual(asset.item_id, 1)
        self.assertEqual(job.audio_asset_id, asset.id)
        self.assertEqual(self.repo.count_audio_assets(platform='bilibili'), 1)
        self.assertEqual(self.repo.count_asr_jobs(status='queued', platform='bilibili'), 1)

    def test_find_audio_asset_by_item(self) -> None:
        asset = self.repo.create_audio_asset(
            AudioAssetInput(
                item_id=9,
                source_platform='bilibili',
                source_url='https://www.bilibili.com/video/BV9xyz000',
                asset_type='audio_stub',
                status='queued',
                title='已有音频',
            )
        )

        fetched = self.repo.find_audio_asset_by_item(9)

        self.assertIsNotNone(fetched)
        self.assertEqual(fetched.id, asset.id)

    def test_duplicate_stub_requests_reuse_existing_records(self) -> None:
        first_asset = self.repo.create_audio_asset(
            AudioAssetInput(
                item_id=11,
                source_platform='bilibili',
                source_url='https://www.bilibili.com/video/BV11dup',
                asset_type='audio_stub',
                status='queued',
                title='????',
            )
        )
        second_asset = self.repo.create_audio_asset(
            AudioAssetInput(
                item_id=11,
                source_platform='bilibili',
                source_url='https://www.bilibili.com/video/BV11dup',
                asset_type='audio_stub',
                status='queued',
                title='????',
            )
        )
        first_job = self.repo.create_asr_job(
            AsrJobInput(
                item_id=11,
                audio_asset_id=first_asset.id,
                provider='pending',
                model_name='pending',
                status='queued',
            )
        )
        second_job = self.repo.create_asr_job(
            AsrJobInput(
                item_id=11,
                audio_asset_id=second_asset.id,
                provider='pending',
                model_name='pending',
                status='queued',
            )
        )

        self.assertEqual(first_asset.id, second_asset.id)
        self.assertEqual(first_job.id, second_job.id)
        self.assertEqual(self.repo.count_audio_assets(platform='bilibili'), 1)
        self.assertEqual(self.repo.count_asr_jobs(status='queued', platform='bilibili'), 1)


if __name__ == '__main__':
    unittest.main()
