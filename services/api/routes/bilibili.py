"""B 站登录、收藏夹同步和向导页接口。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

from fastapi import Header, HTTPException
from fastapi.responses import FileResponse, HTMLResponse

from packages.connectors.bilibili import BilibiliAPIError, BilibiliMediaPipeline, BilibiliService
from packages.core.models import (
    AsrJobInput,
    AudioAssetInput,
    EmbeddingJobInput,
    ItemInput,
    KnowledgeChunkInput,
    KnowledgeDocumentInput,
    SourceConnectionInput,
    SourceCollectionInput,
    SyncJobInput,
    utc_now_iso,
)
from packages.enrichment.rules import enrich_item
from packages.storage.item_repository import ItemRepository
from packages.storage.knowledge_repository import KnowledgeRepository
from packages.storage.media_repository import MediaRepository
from packages.storage.source_repository import SourceRepository
from packages.storage.sync_repository import SyncRepository
from services.api.config import load_config
from services.api.routes.bilibili_ui import render_bilibili_wizard_page


BILIBILI_ITEM_SOURCE_TYPE = 'bilibili_favorite_video'
PREVIEW_VIDEO_LIMIT = 12


def _safe_connection_payload(connection) -> Dict[str, Any]:
    """隐藏敏感 Cookie，只保留展示需要的字段。"""
    data = connection.to_dict()
    payload = dict(data.get('session_payload', {}) or {})
    if payload.get('cookies'):
        payload['cookies'] = {'masked': True}
    data['session_payload'] = payload
    return data


def _build_item_from_video(collection, video: Dict[str, Any], sync_job_id: int = 0) -> ItemInput:
    """把 B 站视频记录转成现有内容项。"""
    item = ItemInput(
        source_type=BILIBILI_ITEM_SOURCE_TYPE,
        source_platform='bilibili',
        url=(_build_bilibili_lookup_urls(video)[0] if _build_bilibili_lookup_urls(video) else str(video.get('url', '') or '')),
        title=str(video.get('title', '') or str(video.get('bvid', '') or 'Bilibili Video')),
        source_connection_id=int(collection.source_connection_id or 0),
        source_collection_id=int(collection.id or 0),
        sync_job_id=sync_job_id,
        author=str(video.get('author', '') or ''),
        saved_at=str(video.get('saved_at', '') or ''),
        published_at=str(video.get('published_at', '') or ''),
        content_text=str(video.get('content_text', '') or ''),
        summary=str(video.get('summary', '') or ''),
        tags=['B站', '收藏夹'],
        category_primary='视频收藏',
        category_secondary='B站',
        scenes=[str(collection.name), 'bilibili', 'favorite'],
        raw_payload={
            'collection': collection.to_dict(),
            'video': video,
        },
    )
    return enrich_item(item)


def _serialize_item_summary(item) -> Dict[str, Any]:
    """把内容记录压缩成页面展示需要的字段。"""
    return {
        'id': item.id,
        'title': item.title,
        'url': item.url,
        'author': item.author,
        'source_platform': item.source_platform,
        'source_type': item.source_type,
        'detail_url': f'/items/{item.id}',
    }


def _serialize_preview_video(video: Dict[str, Any]) -> Dict[str, Any]:
    """????????????"""
    return {
        'bvid': str(video.get('bvid', '') or ''),
        'title': str(video.get('title', '') or ''),
        'url': str(video.get('url', '') or ''),
        'author': str(video.get('author', '') or ''),
        'summary': str(video.get('summary', '') or ''),
        'saved_at': str(video.get('saved_at', '') or ''),
        'published_at': str(video.get('published_at', '') or ''),
    }


def _build_bilibili_lookup_urls(video: Dict[str, Any]) -> List[str]:
    """? B ????????????????"""
    urls: List[str] = []
    url = str(video.get('url', '') or '').strip()
    if url:
        urls.append(url.split('?', 1)[0].rstrip('/'))
    bvid = str(video.get('bvid', '') or '').strip()
    if bvid:
        urls.append(f'https://www.bilibili.com/video/{bvid}')
    unique_urls: List[str] = []
    for item in urls:
        if item and item not in unique_urls:
            unique_urls.append(item)
    return unique_urls


def _build_job_sync_summary(job) -> Dict[str, Any]:
    """?????????????????????"""
    if job is None:
        return {}
    payload = dict(job.raw_payload or {})
    videos_seen = int(payload.get('videos_seen', job.total_count or 0) or 0)
    items_created = int(payload.get('items_created', job.processed_count or 0) or 0)
    items_skipped = int(payload.get('items_skipped', max(videos_seen - items_created, 0)) or 0)
    return {
        'status': job.status,
        'videos_seen': videos_seen,
        'items_created': items_created,
        'items_skipped': items_skipped,
        'processed_count': int(job.processed_count or 0),
        'total_count': int(job.total_count or 0),
    }


def _sort_bilibili_collections(collections: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """????????????????? ID ???"""
    return sorted(
        collections,
        key=lambda item: (
            0 if bool((item.get('raw_payload') or {}).get('is_default')) else 1,
            str(item.get('name', '') or ''),
            int(item.get('id') or 0),
        ),
    )


def _serialize_collection_with_job(sync_repo: SyncRepository, connection_id: int, collection) -> Dict[str, Any]:
    """??????????????????????"""
    payload = collection.to_dict()
    latest_job = sync_repo.get_latest_job(
        source_connection_id=connection_id,
        source_collection_id=collection.id,
        job_type='bilibili_collection_items_sync',
    )
    payload['latest_job'] = latest_job.to_dict() if latest_job else None
    payload['sync_summary'] = _build_job_sync_summary(latest_job)
    return payload



def _chunk_text_for_knowledge(text: str, title: str = '') -> List[str]:
    """把正文切成最小知识块。"""
    source = str(text or '').strip()
    if not source:
        source = str(title or '').strip()
    if not source:
        return []
    normalized = source.replace('。', '。\n').replace('！', '！\n').replace('？', '？\n')
    parts = [part.strip() for part in normalized.splitlines() if part.strip()]
    if not parts:
        return [source]
    chunks: List[str] = []
    buffer = ''
    for part in parts:
        candidate = f'{buffer}{part}' if buffer else part
        if len(candidate) <= 220:
            buffer = candidate
            continue
        if buffer:
            chunks.append(buffer)
        buffer = part
    if buffer:
        chunks.append(buffer)
    return chunks or [source]


def _enqueue_item_knowledge_documents(knowledge_repo: KnowledgeRepository, item, collection, sync_job_id: int) -> Dict[str, int]:
    """为内容项创建知识文档、切块和向量任务占位。"""
    content_text = str(item.content_text or item.summary or item.title or '').strip()
    summary = str(item.summary or item.title or '').strip()
    document = knowledge_repo.create_document(
        KnowledgeDocumentInput(
            item_id=item.id,
            source_platform=item.source_platform,
            source_type=item.source_type,
            title=item.title,
            content_text=content_text,
            source_connection_id=int(collection.source_connection_id or 0),
            source_collection_id=int(collection.id or 0),
            sync_job_id=sync_job_id,
            source_url=item.url,
            summary=summary,
            document_type='primary_text',
            status='queued',
            raw_payload={'collection': collection.to_dict(), 'item_id': item.id},
        )
    )
    chunk_inputs = [
        KnowledgeChunkInput(
            knowledge_document_id=document.id,
            chunk_index=index,
            text=chunk_text,
            token_count=len(chunk_text),
            status='queued',
            embedding_status='pending',
        )
        for index, chunk_text in enumerate(_chunk_text_for_knowledge(content_text, item.title))
    ]
    chunks = knowledge_repo.replace_chunks(document.id, chunk_inputs)
    knowledge_repo.create_embedding_job(
        EmbeddingJobInput(
            knowledge_document_id=document.id,
            provider='pending',
            model_name='pending',
            status='queued',
            raw_payload={'item_id': item.id, 'chunk_count': len(chunks)},
        )
    )
    return {'documents_created': 1, 'chunks_created': len(chunks)}


def _enqueue_existing_bilibili_item_knowledge(knowledge_repo: KnowledgeRepository, item, collection, sync_job_id: int = 0) -> Dict[str, int | str]:
    """????? B ??????????????????"""
    existing_documents = knowledge_repo.list_documents_for_item(item.id)
    if not existing_documents:
        counts = _enqueue_item_knowledge_documents(knowledge_repo, item, collection, sync_job_id)
        return {
            'status': 'created',
            'documents_created': counts['documents_created'],
            'chunks_created': counts['chunks_created'],
            'documents_total': counts['documents_created'],
            'chunks_total': counts['chunks_created'],
        }

    chunks_created = 0
    repaired = False
    for document in existing_documents:
        if knowledge_repo.count_chunks(document.id) <= 0:
            chunk_inputs = [
                KnowledgeChunkInput(
                    knowledge_document_id=document.id,
                    chunk_index=index,
                    text=chunk_text,
                    token_count=len(chunk_text),
                    status='queued',
                    embedding_status='pending',
                )
                for index, chunk_text in enumerate(
                    _chunk_text_for_knowledge(document.content_text or item.content_text, document.title or item.title)
                )
            ]
            chunks = knowledge_repo.replace_chunks(document.id, chunk_inputs)
            chunks_created += len(chunks)
            repaired = repaired or bool(chunks)
        if not knowledge_repo.list_embedding_jobs(knowledge_document_id=document.id, limit=1):
            knowledge_repo.create_embedding_job(
                EmbeddingJobInput(
                    knowledge_document_id=document.id,
                    provider='pending',
                    model_name='pending',
                    status='queued',
                    raw_payload={'item_id': item.id, 'source': 'repair'},
                )
            )
            repaired = True
    chunk_total = sum(knowledge_repo.count_chunks(document.id) for document in existing_documents)
    return {
        'status': 'repaired' if repaired else 'already_enqueued',
        'documents_created': 0,
        'chunks_created': chunks_created,
        'documents_total': len(existing_documents),
        'chunks_total': chunk_total,
    }


def _enqueue_bilibili_item_asr_stub(media_repo: MediaRepository, item) -> Dict[str, Any]:
    """为 B 站内容创建音频和转写任务占位，重复调用时直接复用。"""
    existing_asset = media_repo.find_audio_asset_by_item(item.id)
    existing_job = media_repo.find_latest_asr_job_for_item(item.id)
    if existing_asset is not None and existing_job is not None:
        return {
            'status': 'already_enqueued',
            'audio_asset': existing_asset.to_dict(),
            'asr_job': existing_job.to_dict(),
        }
    audio_asset = existing_asset or media_repo.create_audio_asset(
        AudioAssetInput(
            item_id=item.id,
            source_platform=item.source_platform,
            source_url=item.url,
            asset_type='audio_stub',
            title=item.title,
            status='queued',
            raw_payload={
                'source_type': item.source_type,
                'author': item.author,
                'note': '真实音频下载尚未接入，这里先创建占位任务。',
            },
        )
    )
    asr_job = existing_job or media_repo.create_asr_job(
        AsrJobInput(
            item_id=item.id,
            audio_asset_id=audio_asset.id,
            provider='pending',
            model_name='pending',
            status='queued',
            raw_payload={
                'source_url': item.url,
                'title': item.title,
                'note': '真实 ASR 执行器尚未接入，这里先创建排队记录。',
            },
        )
    )
    return {
        'status': 'created',
        'audio_asset': audio_asset.to_dict(),
        'asr_job': asr_job.to_dict(),
    }


def _extract_bilibili_bvid(item) -> str:
    """????????? B ? BV ??"""
    raw_payload = dict(item.raw_payload or {})
    video = raw_payload.get('video') or {}
    bvid = str(video.get('bvid', '') or '').strip()
    if bvid:
        return bvid
    url = str(item.url or '')
    marker = '/video/'
    if marker in url:
        tail = url.split(marker, 1)[1]
        return tail.split('?', 1)[0].split('/', 1)[0].strip()
    return ''


def _build_transcript_summary(transcript_text: str, fallback_summary: str = '') -> str:
    """???????????"""
    text = str(transcript_text or '').strip()
    if not text:
        return str(fallback_summary or '').strip()
    compact = ' '.join(text.split())
    return compact[:220]


def _apply_bilibili_transcript_to_knowledge(knowledge_repo: KnowledgeRepository, item_repo: ItemRepository, item, transcript_text: str, provider: str, model_name: str) -> Dict[str, int]:
    """?????????????????"""
    summary = _build_transcript_summary(transcript_text, item.summary)
    item_repo.update_item_text(item.id, transcript_text, summary)
    document = knowledge_repo.find_document_for_item(item.id, 'primary_text')
    if document is None:
        document = knowledge_repo.create_document(
            KnowledgeDocumentInput(
                item_id=item.id,
                source_platform=item.source_platform,
                source_type=item.source_type,
                title=item.title,
                content_text=transcript_text,
                source_connection_id=int(item.source_connection_id or 0),
                source_collection_id=int(item.source_collection_id or 0),
                sync_job_id=int(item.sync_job_id or 0),
                source_url=item.url,
                summary=summary,
                document_type='primary_text',
                status='completed',
                raw_payload={'transcript_provider': provider, 'transcript_model': model_name},
            )
        )
    else:
        document = knowledge_repo.update_document_content(
            document.id,
            content_text=transcript_text,
            summary=summary,
            status='completed',
            raw_payload={'transcript_provider': provider, 'transcript_model': model_name},
        )
    chunk_inputs = [
        KnowledgeChunkInput(
            knowledge_document_id=document.id,
            chunk_index=index,
            text=chunk_text,
            token_count=len(chunk_text),
            status='queued',
            embedding_status='pending',
        )
        for index, chunk_text in enumerate(_chunk_text_for_knowledge(transcript_text, item.title))
    ]
    chunks = knowledge_repo.replace_chunks(document.id, chunk_inputs)
    knowledge_repo.create_embedding_job(
        EmbeddingJobInput(
            knowledge_document_id=document.id,
            provider='pending',
            model_name='pending',
            status='queued',
            raw_payload={'item_id': item.id, 'chunk_count': len(chunks), 'source': 'transcript_refresh'},
        )
    )
    return {'documents_total': 1, 'chunks_total': len(chunks)}


def _process_bilibili_item_asr(config, source_repo: SourceRepository, item_repo: ItemRepository, knowledge_repo: KnowledgeRepository, media_repo: MediaRepository, item) -> Dict[str, Any]:
    """执行一次真实媒体处理，并把失败状态同步回数据库。"""
    stub = _enqueue_bilibili_item_asr_stub(media_repo, item)
    audio_asset = media_repo.get_audio_asset(int(stub['audio_asset']['id']))
    asr_job = media_repo.get_asr_job(int(stub['asr_job']['id']))
    if asr_job is None or audio_asset is None:
        raise RuntimeError('找不到对应的音频资产或转写任务。')
    if str(asr_job.status or '') == 'completed':
        return {'status': 'already_completed', 'audio_asset': audio_asset.to_dict(), 'asr_job': asr_job.to_dict()}
    connection = source_repo.get_connection(int(item.source_connection_id or 0)) if int(item.source_connection_id or 0) > 0 else None
    cookies = {}
    if connection is not None:
        payload = dict(connection.session_payload or {})
        cookies = payload.get('cookies') or {}
    media_repo.update_audio_asset(audio_asset.id, status='running', error_message='')
    media_repo.update_asr_job(asr_job.id, status='running', error_message='')
    pipeline = BilibiliMediaPipeline(config.processed_dir, preview_seconds=int(getattr(config, 'bilibili_preview_seconds', 60) or 60))
    try:
        process_result = pipeline.process(
            item_id=item.id,
            video_url=str(item.url or ''),
            bvid=_extract_bilibili_bvid(item),
            title=str(item.title or ''),
            cookies=cookies,
        )
        transcript_text = str(process_result.get('transcript_text', '') or '').strip()
        audio_path = str(process_result.get('audio_path', '') or '')
        provider = str(process_result.get('provider', '') or '')
        model_name = str(process_result.get('model_name', '') or '')
        language_code = str(process_result.get('language_code', '') or '')
        audio_status = 'downloaded' if audio_path else ('completed' if transcript_text else 'queued')
        audio_asset = media_repo.update_audio_asset(
            audio_asset.id,
            local_path=audio_path,
            status=audio_status,
            duration_seconds=int(process_result.get('duration_seconds', 0) or 0),
            error_message='',
            raw_payload=dict(process_result.get('raw_payload', {}) or {}),
        )
        if transcript_text:
            knowledge_stats = _apply_bilibili_transcript_to_knowledge(knowledge_repo, item_repo, item, transcript_text, provider, model_name)
            asr_job = media_repo.update_asr_job(
                asr_job.id,
                provider=provider or 'bilibili_subtitle',
                model_name=model_name or 'subtitle_fallback',
                status='completed',
                transcript_text=transcript_text,
                language_code=language_code or 'zh-CN',
                error_message='',
                raw_payload={'knowledge_stats': knowledge_stats, 'process_status': process_result.get('status', '')},
            )
            if audio_asset is not None and str(audio_asset.status or '') != 'completed':
                audio_asset = media_repo.update_audio_asset(audio_asset.id, status='completed', error_message='')
            return {'status': 'completed', 'audio_asset': audio_asset.to_dict(), 'asr_job': asr_job.to_dict()}
        asr_job = media_repo.update_asr_job(
            asr_job.id,
            provider=provider or 'pending',
            model_name=model_name or 'pending',
            status='audio_ready',
            language_code=language_code,
            error_message='音频已准备好，等待接入真正的 ASR 模型。',
            raw_payload={'process_status': process_result.get('status', '')},
        )
        return {'status': 'audio_ready', 'audio_asset': audio_asset.to_dict(), 'asr_job': asr_job.to_dict()}
    except Exception as exc:  # noqa: BLE001
        message = str(exc) or 'B 站媒体处理失败。'
        audio_asset = media_repo.update_audio_asset(
            audio_asset.id,
            status='failed',
            error_message=message,
            raw_payload={'stage': 'media_pipeline'},
        ) or audio_asset
        asr_job = media_repo.update_asr_job(
            asr_job.id,
            status='failed',
            error_message=message,
            raw_payload={'stage': 'media_pipeline'},
        ) or asr_job
        raise RuntimeError(message) from exc


def _sync_bilibili_collection_items(source_repo: SourceRepository, sync_repo: SyncRepository, item_repo: ItemRepository, knowledge_repo: KnowledgeRepository, connection, collection) -> Dict[str, Any]:
    """同步单个 B 站收藏夹内容，并创建知识处理任务。"""
    payload = dict(connection.session_payload or {})
    cookies = payload.get('cookies') or {}
    job = sync_repo.create_job(
        SyncJobInput(
            source_connection_id=connection.id,
            source_collection_id=collection.id,
            job_type='bilibili_collection_items_sync',
            status='queued',
            raw_payload={'platform': 'bilibili', 'collection_id': collection.id},
        )
    )
    sync_repo.mark_job_running(job.id)
    try:
        service = BilibiliService(cookies)
        videos = service.get_all_favorite_videos(collection.external_id)
        items_created = 0
        items_skipped = 0
        documents_created = 0
        chunks_created = 0
        recent_items = []
        for video in videos:
            existing_item = None
            for lookup_url in _build_bilibili_lookup_urls(video):
                existing_item = item_repo.find_item_by_platform_url('bilibili', lookup_url)
                if existing_item is not None:
                    break
            if existing_item is not None:
                items_skipped += 1
                repair_counts = _enqueue_existing_bilibili_item_knowledge(knowledge_repo, existing_item, collection, job.id)
                documents_created += int(repair_counts.get('documents_created', 0) or 0)
                chunks_created += int(repair_counts.get('chunks_created', 0) or 0)
                continue
            item = item_repo.create_item(_build_item_from_video(collection, video, sync_job_id=job.id))
            if int(item.sync_job_id or 0) != int(job.id) or int(item.source_collection_id or 0) != int(collection.id):
                items_skipped += 1
                repair_counts = _enqueue_existing_bilibili_item_knowledge(knowledge_repo, item, collection, job.id)
                documents_created += int(repair_counts.get('documents_created', 0) or 0)
                chunks_created += int(repair_counts.get('chunks_created', 0) or 0)
                continue
            items_created += 1
            knowledge_counts = _enqueue_item_knowledge_documents(knowledge_repo, item, collection, job.id)
            documents_created += knowledge_counts['documents_created']
            chunks_created += knowledge_counts['chunks_created']
            recent_items.append(_serialize_item_summary(item))

        now = utc_now_iso()
        source_repo.update_collection(
            collection.id,
            item_count=max(int(collection.item_count or 0), len(videos)),
            sync_status='synced',
            last_synced_at=now,
        )
        updated_job = sync_repo.update_job(
            job.id,
            status='completed',
            processed_count=items_created,
            total_count=len(videos),
            finished_at=now,
            error_message='',
            raw_payload={
                'videos_seen': len(videos),
                'items_created': items_created,
                'items_skipped': items_skipped,
                'documents_created': documents_created,
                'chunks_created': chunks_created,
            },
        )
        sync_summary = _build_job_sync_summary(updated_job)
        sync_summary['documents_created'] = documents_created
        sync_summary['chunks_created'] = chunks_created
        return {
            'job': updated_job.to_dict() if updated_job else None,
            'collection': collection.to_dict(),
            'items_created': items_created,
            'items_skipped': items_skipped,
            'videos_seen': len(videos),
            'videos_total': len(videos),
            'documents_created': documents_created,
            'chunks_created': chunks_created,
            'recent_items': recent_items[:10],
            'items_page_url': '/items?platform=bilibili&source_type=bilibili_favorite_video',
            'items_overview_url': '/items',
            'knowledge_page_url': '/knowledge?platform=bilibili',
            'sync_summary': sync_summary,
        }
    except BilibiliAPIError as exc:
        sync_repo.mark_job_failed(job.id, str(exc))
        raise


def register_bilibili_routes(app, config=None, db=None) -> None:
    """注册 B 站相关页面和接口。"""
    runtime_config = config or load_config()
    source_repo = SourceRepository(db)
    sync_repo = SyncRepository(db)
    item_repo = ItemRepository(db)
    knowledge_repo = KnowledgeRepository(db)
    media_repo = MediaRepository(db)

    @app.get('/bilibili', response_class=HTMLResponse)
    def bilibili_page() -> HTMLResponse:
        return HTMLResponse(render_bilibili_wizard_page())

    @app.get('/assets/qrcode-generator.js')
    def bilibili_qrcode_asset() -> FileResponse:
        asset_path = Path(__file__).resolve().parents[1] / 'assets' / 'qrcode-generator.js'
        return FileResponse(asset_path, media_type='application/javascript')

    @app.get('/api/bilibili/qrcode')
    def generate_qrcode() -> Dict[str, Any]:
        try:
            return BilibiliService().generate_login_qrcode()
        except BilibiliAPIError as exc:
            raise _handle_error(exc) from exc

    @app.get('/api/bilibili/qrcode/{qrcode_key}/poll')
    def poll_qrcode_status(qrcode_key: str) -> Dict[str, Any]:
        try:
            return BilibiliService().poll_qrcode_status(qrcode_key)
        except BilibiliAPIError as exc:
            raise _handle_error(exc) from exc

    @app.get('/api/bilibili/me')
    def get_current_user_info(x_bilibili_cookie: str | None = Header(default=None, alias='X-Bilibili-Cookie')) -> Dict[str, Any]:
        if not x_bilibili_cookie:
            raise HTTPException(status_code=400, detail='请先提供 X-Bilibili-Cookie')
        try:
            return {'user': BilibiliService(x_bilibili_cookie).get_current_user_info()}
        except BilibiliAPIError as exc:
            raise _handle_error(exc) from exc

    @app.post('/api/bilibili/connections')
    def create_connection(payload: Dict[str, Any]) -> Dict[str, Any]:
        cookie_text = str(payload.get('cookie', '') or '').strip()
        if not cookie_text:
            raise HTTPException(status_code=400, detail='请先提供 Cookie')
        try:
            service = BilibiliService(cookie_text)
            user_info = service.get_current_user_info()
        except BilibiliAPIError as exc:
            raise _handle_error(exc) from exc

        connection = source_repo.create_connection(
            SourceConnectionInput(
                platform='bilibili',
                account_name=str(user_info.get('uname', '') or ''),
                auth_mode='qr_login',
                status='connected',
                session_payload={
                    'cookies': {
                        'SESSDATA': service._cookies.sessdata,
                        'bili_jct': service._cookies.bili_jct,
                        'DedeUserID': service._cookies.dedeuserid,
                    },
                    'user': user_info,
                },
                last_checked_at=utc_now_iso(),
            )
        )
        return {'connection': _safe_connection_payload(connection), 'user': user_info}

    @app.get('/api/bilibili/connections')
    def list_connections() -> Dict[str, Any]:
        connections = [_safe_connection_payload(item) for item in source_repo.list_connections(platform='bilibili')]
        return {'connections': connections, 'count': len(connections)}

    @app.get('/api/bilibili/connections/{connection_id}/favorites')
    def get_connection_favorites(connection_id: int) -> Dict[str, Any]:
        connection = source_repo.get_connection(connection_id)
        if connection is None:
            raise HTTPException(status_code=404, detail='连接不存在')
        payload = dict(connection.session_payload or {})
        cookies = payload.get('cookies') or {}
        try:
            service = BilibiliService(cookies)
            user = payload.get('user') or service.get_current_user_info()
            folders = service.get_favorite_folders(mid=user.get('mid'))
            return {'connection': _safe_connection_payload(connection), 'user': user, 'folders': folders, 'count': len(folders)}
        except BilibiliAPIError as exc:
            raise _handle_error(exc) from exc

    @app.post('/api/bilibili/connections/{connection_id}/sync')
    def sync_connection_favorites(connection_id: int) -> Dict[str, Any]:
        connection = source_repo.get_connection(connection_id)
        if connection is None:
            raise HTTPException(status_code=404, detail='连接不存在')

        job = sync_repo.create_job(
            SyncJobInput(
                source_connection_id=connection_id,
                job_type='bilibili_favorites_sync',
                status='queued',
                raw_payload={'platform': 'bilibili'},
            )
        )
        sync_repo.mark_job_running(job.id)

        payload = dict(connection.session_payload or {})
        cookies = payload.get('cookies') or {}
        try:
            service = BilibiliService(cookies)
            user = payload.get('user') or service.get_current_user_info()
            folders = service.get_favorite_folders(mid=user.get('mid'))
            now = utc_now_iso()
            for folder in folders:
                external_id = str(folder.get('media_id') or '')
                if not external_id:
                    continue
                existing = source_repo.get_collection_by_external_id(connection_id, external_id)
                if existing is None:
                    source_repo.create_collection(
                        SourceCollectionInput(
                            source_connection_id=connection_id,
                            platform='bilibili',
                            external_id=external_id,
                            name=str(folder.get('title', '') or ''),
                            description='B 站收藏夹',
                            item_count=int(folder.get('media_count') or 0),
                            sync_status='synced',
                            last_synced_at=now,
                            raw_payload=folder,
                        )
                    )
                else:
                    source_repo.update_collection(
                        existing.id,
                        name=str(folder.get('title', '') or ''),
                        item_count=int(folder.get('media_count') or 0),
                        sync_status='synced',
                        last_synced_at=now,
                        raw_payload=folder,
                    )

            source_repo.update_connection(connection_id, last_checked_at=now, status='connected')
            collections = _sort_bilibili_collections([
                _serialize_collection_with_job(sync_repo, connection_id, item)
                for item in source_repo.list_collections(source_connection_id=connection_id, platform='bilibili')
            ])
            sync_repo.mark_job_completed(job.id, processed_count=len(collections), total_count=len(collections))
            final_job = sync_repo.get_job(job.id)
            refreshed_connection = source_repo.get_connection(connection_id)
            return {
                'connection': _safe_connection_payload(refreshed_connection or connection),
                'job': final_job.to_dict() if final_job else None,
                'recent_job': final_job.to_dict() if final_job else None,
                'collections': collections,
                'count': len(collections),
                'total_collections': len(collections),
            }
        except BilibiliAPIError as exc:
            sync_repo.mark_job_failed(job.id, str(exc))
            raise _handle_error(exc) from exc

    @app.get('/api/bilibili/connections/{connection_id}/collections')
    def list_local_collections(connection_id: int) -> Dict[str, Any]:
        connection = source_repo.get_connection(connection_id)
        if connection is None:
            raise HTTPException(status_code=404, detail='连接不存在')
        collections = _sort_bilibili_collections([
            _serialize_collection_with_job(sync_repo, connection_id, item)
            for item in source_repo.list_collections(source_connection_id=connection_id, platform='bilibili')
        ])
        return {'connection': _safe_connection_payload(connection), 'collections': collections, 'count': len(collections)}

    @app.get('/api/bilibili/collections/{collection_id}/preview-videos')
    def preview_collection_videos(collection_id: int, limit: int = PREVIEW_VIDEO_LIMIT) -> Dict[str, Any]:
        collection = source_repo.get_collection(collection_id)
        if collection is None:
            raise HTTPException(status_code=404, detail='收藏夹不存在')
        connection = source_repo.get_connection(collection.source_connection_id)
        if connection is None:
            raise HTTPException(status_code=404, detail='连接不存在')

        payload = dict(connection.session_payload or {})
        cookies = payload.get('cookies') or {}
        try:
            service = BilibiliService(cookies)
            preview = service.get_favorite_content(collection.external_id, pn=1, ps=min(max(limit, 1), PREVIEW_VIDEO_LIMIT))
            videos = [_serialize_preview_video(item) for item in preview.get('medias', [])[:PREVIEW_VIDEO_LIMIT]]
            return {
                'collection': collection.to_dict(),
                'videos': videos,
                'count': len(videos),
                'limit': PREVIEW_VIDEO_LIMIT,
            }
        except BilibiliAPIError as exc:
            raise _handle_error(exc) from exc

    @app.post('/api/bilibili/items/{item_id}/enqueue-rag')
    def enqueue_bilibili_item_rag(item_id: int) -> Dict[str, Any]:
        item = item_repo.get_item(item_id)
        if item is None:
            raise HTTPException(status_code=404, detail='内容不存在')
        if str(item.source_platform or '') != 'bilibili':
            raise HTTPException(status_code=400, detail='当前只支持 B 站内容补录知识处理')
        if int(item.source_collection_id or 0) <= 0:
            raise HTTPException(status_code=400, detail='这条内容没有关联收藏夹，暂时无法补录')
        collection = source_repo.get_collection(int(item.source_collection_id or 0))
        if collection is None:
            raise HTTPException(status_code=404, detail='关联收藏夹不存在')

        result = _enqueue_existing_bilibili_item_knowledge(
            knowledge_repo,
            item,
            collection,
            sync_job_id=int(item.sync_job_id or 0),
        )
        documents = [document.to_dict() for document in knowledge_repo.list_documents_for_item(item.id)]
        return {
            'status': result['status'],
            'item': item.to_dict(),
            'collection': collection.to_dict(),
            'documents_created': result['documents_created'],
            'chunks_created': result['chunks_created'],
            'documents_total': result['documents_total'],
            'chunks_total': result['chunks_total'],
            'documents': documents,
            'knowledge_page_url': '/knowledge?platform=bilibili',
        }


    @app.post('/api/bilibili/items/{item_id}/enqueue-asr')
    def enqueue_bilibili_item_asr(item_id: int) -> Dict[str, Any]:
        item = item_repo.get_item(item_id)
        if item is None:
            raise HTTPException(status_code=404, detail='?????')
        if str(item.source_platform or '') != 'bilibili':
            raise HTTPException(status_code=400, detail='????? B ?????????')
        try:
            result = _process_bilibili_item_asr(runtime_config, source_repo, item_repo, knowledge_repo, media_repo, item)
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        refreshed_item = item_repo.get_item(item.id) or item
        return {
            'status': result['status'],
            'item': refreshed_item.to_dict(),
            'audio_asset': result['audio_asset'],
            'asr_job': result['asr_job'],
            'knowledge_page_url': '/knowledge?platform=bilibili',
        }

    @app.post('/api/bilibili/collections/{collection_id}/sync-items')
    def sync_collection_items(collection_id: int) -> Dict[str, Any]:
        collection = source_repo.get_collection(collection_id)
        if collection is None:
            raise HTTPException(status_code=404, detail='??????')
        connection = source_repo.get_connection(collection.source_connection_id)
        if connection is None:
            raise HTTPException(status_code=404, detail='?????')
        try:
            return _sync_bilibili_collection_items(source_repo, sync_repo, item_repo, knowledge_repo, connection, collection)
        except BilibiliAPIError as exc:
            raise _handle_error(exc) from exc

    @app.post('/api/bilibili/connections/{connection_id}/sync-selected-items')
    def sync_selected_collection_items(connection_id: int, payload: Dict[str, Any] | None = None) -> Dict[str, Any]:
        connection = source_repo.get_connection(connection_id)
        if connection is None:
            raise HTTPException(status_code=404, detail='?????')
        body = payload or {}
        selected_ids = []
        for value in body.get('collection_ids', []):
            try:
                selected_id = int(value)
            except (TypeError, ValueError):
                continue
            if selected_id > 0 and selected_id not in selected_ids:
                selected_ids.append(selected_id)
        if not selected_ids:
            raise HTTPException(status_code=400, detail='???????????')

        local_collections = {item.id: item for item in source_repo.list_collections(source_connection_id=connection_id, platform='bilibili')}
        selected_collections = [local_collections[item_id] for item_id in selected_ids if item_id in local_collections]
        if not selected_collections:
            raise HTTPException(status_code=404, detail='???????????')

        collection_results = []
        recent_items = []
        total_created = 0
        total_skipped = 0
        total_videos = 0
        try:
            for collection in selected_collections:
                result = _sync_bilibili_collection_items(source_repo, sync_repo, item_repo, knowledge_repo, connection, collection)
                collection_results.append({
                    'collection_id': collection.id,
                    'collection_name': collection.name,
                    'items_created': result['items_created'],
                    'items_skipped': result['items_skipped'],
                    'videos_total': result['videos_total'],
                    'sync_summary': result.get('sync_summary', {}),
                'knowledge_page_url': result.get('knowledge_page_url', '/knowledge?platform=bilibili'),
                })
                total_created += int(result.get('items_created', 0) or 0)
                total_skipped += int(result.get('items_skipped', 0) or 0)
                total_videos += int(result.get('videos_total', 0) or 0)
                recent_items.extend(result.get('recent_items', []))

            refreshed_collections = _sort_bilibili_collections([
                _serialize_collection_with_job(sync_repo, connection_id, item)
                for item in source_repo.list_collections(source_connection_id=connection_id, platform='bilibili')
            ])
            return {
                'connection': _safe_connection_payload(connection),
                'collections': refreshed_collections,
                'collection_results': collection_results,
                'collections_processed': len(selected_collections),
                'items_created': total_created,
                'items_skipped': total_skipped,
                'videos_seen': total_videos,
                'videos_total': total_videos,
                'recent_items': recent_items[:10],
                'items_page_url': '/items?platform=bilibili&source_type=bilibili_favorite_video',
                'items_overview_url': '/items',
                'knowledge_page_url': '/knowledge?platform=bilibili',
            }
        except BilibiliAPIError as exc:
            raise _handle_error(exc) from exc

    @app.get('/api/bilibili/sync-jobs')
    def list_sync_jobs(connection_id: int = 0, collection_id: int = 0) -> Dict[str, Any]:
        jobs = [item.to_dict() for item in sync_repo.list_jobs(source_connection_id=connection_id, source_collection_id=collection_id)]
        return {'jobs': jobs, 'count': len(jobs), 'connection_id': connection_id, 'collection_id': collection_id}



