from __future__ import annotations

from pathlib import Path

from packages.core.models import ItemInput, SourceCollectionInput, SourceConnectionInput, SyncJobInput
from packages.storage.db import Database
from packages.storage.item_repository import ItemRepository
from packages.storage.source_repository import SourceRepository
from packages.storage.sync_repository import SyncRepository


def test_source_and_sync_storage_round_trip(tmp_path: Path):
    db = Database(tmp_path / 'app.db')
    db.initialize()

    tables = {
        row['name']
        for row in db.fetch_all("SELECT name FROM sqlite_master WHERE type = 'table'")
    }
    assert 'source_connections' in tables
    assert 'source_collections' in tables
    assert 'sync_jobs' in tables

    source_repo = SourceRepository(db)
    item_repo = ItemRepository(db)
    connection = source_repo.create_connection(
        SourceConnectionInput(
            platform='bilibili',
            account_name='测试账号',
            auth_mode='qr_login',
            status='pending',
            session_payload={'cookie': 'abc'},
        )
    )
    assert connection is not None
    assert connection.id > 0
    assert connection.session_payload['cookie'] == 'abc'

    updated_connection = source_repo.update_connection(
        connection.id,
        status='connected',
        last_checked_at='2026-03-30T00:00:00+00:00',
    )
    assert updated_connection is not None
    assert updated_connection.status == 'connected'

    collection = source_repo.create_collection(
        SourceCollectionInput(
            source_connection_id=connection.id,
            platform='bilibili',
            external_id='fav-001',
            name='收藏夹A',
            item_count=3,
            raw_payload={'title': '收藏夹A'},
        )
    )
    assert collection is not None
    assert collection.id > 0
    assert collection.raw_payload['title'] == '收藏夹A'

    found_collection = source_repo.get_collection_by_external_id(connection.id, 'fav-001')
    assert found_collection is not None
    assert found_collection.id == collection.id

    updated_collection = source_repo.update_collection(
        collection.id,
        sync_status='synced',
        last_synced_at='2026-03-30T00:10:00+00:00',
    )
    assert updated_collection is not None
    assert updated_collection.sync_status == 'synced'

    connection_ids = [row.id for row in source_repo.list_connections(platform='bilibili')]
    collection_ids = [row.id for row in source_repo.list_collections(source_connection_id=connection.id)]
    assert connection.id in connection_ids
    assert collection.id in collection_ids

    first_item = item_repo.create_item(
        ItemInput(
            source_type='bilibili_favorite_video',
            source_platform='bilibili',
            url='https://www.bilibili.com/video/BV1test001',
            title='视频 1',
            author='UP主 1',
            summary='第一条视频',
            content_text='这是第一条视频内容',
            tags=['B站', '收藏夹'],
            category_primary='视频收藏',
            category_secondary='B站',
            raw_payload={'collection_id': collection.id},
        )
    )
    second_item = item_repo.create_item(
        ItemInput(
            source_type='bilibili_favorite_video',
            source_platform='bilibili',
            url='https://www.bilibili.com/video/BV1test002',
            title='视频 2',
            author='UP主 2',
            summary='第二条视频',
            content_text='这是第二条视频内容',
            tags=['B站', '收藏夹'],
            category_primary='视频收藏',
            category_secondary='B站',
            raw_payload={'collection_id': collection.id},
        )
    )
    recent_items = item_repo.list_recent_items(limit=1, platform='bilibili', source_type='bilibili_favorite_video')
    assert len(recent_items) == 1
    assert recent_items[0].id == second_item.id
    assert item_repo.find_item_by_platform_url('bilibili', second_item.url).id == second_item.id
    assert first_item.id < second_item.id

    sync_repo = SyncRepository(db)
    first_job = sync_repo.create_job(
        SyncJobInput(
            source_connection_id=connection.id,
            source_collection_id=collection.id,
            job_type='collection_sync',
            status='queued',
            total_count=3,
            raw_payload={'scope': 'bilibili'},
        )
    )
    assert first_job is not None
    assert first_job.id > 0

    running_job = sync_repo.mark_job_running(first_job.id, started_at='2026-03-30T00:20:00+00:00')
    assert running_job is not None
    assert running_job.status == 'running'

    completed_job = sync_repo.mark_job_completed(first_job.id, processed_count=3, total_count=3)
    assert completed_job is not None
    assert completed_job.status == 'completed'
    assert completed_job.processed_count == 3

    second_job = sync_repo.create_job(
        SyncJobInput(
            source_connection_id=connection.id,
            source_collection_id=collection.id,
            job_type='bilibili_collection_items_sync',
            status='queued',
            total_count=2,
            raw_payload={'scope': 'bilibili-items'},
        )
    )
    latest_job = sync_repo.get_latest_job(
        source_connection_id=connection.id,
        source_collection_id=collection.id,
    )
    assert latest_job is not None
    assert latest_job.id == second_job.id

    jobs = sync_repo.list_jobs(source_connection_id=connection.id, source_collection_id=collection.id)
    assert len(jobs) == 2
    assert jobs[0].id == second_job.id

    assert source_repo.delete_collection(collection.id) is True
    assert source_repo.delete_connection(connection.id) is True
    assert sync_repo.delete_job(first_job.id) is True
    assert sync_repo.delete_job(second_job.id) is True
