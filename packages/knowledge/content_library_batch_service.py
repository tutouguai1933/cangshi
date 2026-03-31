"""内容库批量处理服务，负责批量检索、批量语音分析和任务状态流转。"""

from __future__ import annotations

import threading
from typing import Any

from packages.connectors.bilibili.media_pipeline import BilibiliMediaPipeline
from packages.core.models import (
    AsrJobInput,
    AudioAssetInput,
    EmbeddingJobInput,
    KnowledgeChunkInput,
    KnowledgeDocumentInput,
    ProcessingJobInput,
)
from packages.knowledge.asr_service import LocalAsrService
from packages.knowledge.vector_service import LocalVectorService
from packages.storage.item_repository import ItemRepository
from packages.storage.knowledge_repository import KnowledgeRepository
from packages.storage.media_repository import MediaRepository
from packages.storage.processing_repository import ProcessingRepository
from packages.storage.source_repository import SourceRepository


class ContentLibraryBatchService:
    """协调内容库的批量检索和批量语音分析。"""

    INDEX_JOB_TYPE = 'content_index'
    VIDEO_ASR_JOB_TYPE = 'video_asr'

    def __init__(self, db, config, *, processing_repo=None, item_repo=None, source_repo=None, knowledge_repo=None, media_repo=None, asr_service=None, vector_service=None) -> None:
        self._db = db
        self._config = config
        self._processing_repo = processing_repo or ProcessingRepository(db)
        self._item_repo = item_repo or ItemRepository(db)
        self._source_repo = source_repo or SourceRepository(db)
        self._knowledge_repo = knowledge_repo or KnowledgeRepository(db)
        self._media_repo = media_repo or MediaRepository(db)
        self._asr_service = asr_service or LocalAsrService(db, config)
        self._vector_service = vector_service or LocalVectorService(db, config)
        self._threads: dict[int, threading.Thread] = {}
        self._lock = threading.Lock()

    def list_jobs(self, limit: int = 10, job_type: str = '') -> list[dict[str, Any]]:
        """读取最近的批量任务。"""
        return [self._serialize_job(job) for job in self._processing_repo.list_recent_jobs(limit=limit, job_type=job_type)]

    def get_job(self, job_id: int) -> dict[str, Any] | None:
        """按 ID 读取批量任务。"""
        job = self._processing_repo.get_job(job_id)
        if job is None:
            return None
        return self._serialize_job(job)

    def start_index_job(self, filters: dict[str, Any], *, start_immediately: bool = True) -> dict[str, Any]:
        """创建一条批量检索任务。"""
        state = str(filters.get('state', '') or '')
        if not state:
            state = 'unindexed'
        item_ids = self._item_repo.list_item_ids_for_processing(
            platform=str(filters.get('platform', '') or ''),
            category=str(filters.get('category', '') or ''),
            source_type=str(filters.get('source_type', '') or ''),
            tag=str(filters.get('tag', '') or ''),
            query=str(filters.get('query', '') or ''),
            state=state,
        )
        job = self._processing_repo.create_job(
            ProcessingJobInput(
                job_type=self.INDEX_JOB_TYPE,
                status='queued',
                total_count=len(item_ids),
                processed_count=0,
                success_count=0,
                failed_count=0,
                filter_snapshot={
                    'platform': str(filters.get('platform', '') or ''),
                    'category': str(filters.get('category', '') or ''),
                    'source_type': str(filters.get('source_type', '') or ''),
                    'tag': str(filters.get('tag', '') or ''),
                    'query': str(filters.get('query', '') or ''),
                    'state': state,
                    'action': 'index',
                    'item_ids': item_ids,
                    'label': '批量进入检索',
                },
            )
        )
        if start_immediately:
            self._start_background(job.id)
        return self._serialize_job(job)

    def start_video_asr_job(self, filters: dict[str, Any], *, start_immediately: bool = True) -> dict[str, Any]:
        """创建一条批量视频语音分析任务。"""
        state = str(filters.get('state', '') or '')
        if not state:
            state = 'video_pending_asr'
        item_ids = self._item_repo.list_item_ids_for_processing(
            platform=str(filters.get('platform', '') or ''),
            category=str(filters.get('category', '') or ''),
            source_type=str(filters.get('source_type', '') or ''),
            tag=str(filters.get('tag', '') or ''),
            query=str(filters.get('query', '') or ''),
            state=state,
            only_video=True,
        )
        job = self._processing_repo.create_job(
            ProcessingJobInput(
                job_type=self.VIDEO_ASR_JOB_TYPE,
                status='queued',
                total_count=len(item_ids),
                processed_count=0,
                success_count=0,
                failed_count=0,
                filter_snapshot={
                    'platform': str(filters.get('platform', '') or ''),
                    'category': str(filters.get('category', '') or ''),
                    'source_type': str(filters.get('source_type', '') or ''),
                    'tag': str(filters.get('tag', '') or ''),
                    'query': str(filters.get('query', '') or ''),
                    'state': state,
                    'action': 'video_asr',
                    'item_ids': item_ids,
                    'label': '批量视频语音分析',
                },
            )
        )
        if start_immediately:
            self._start_background(job.id)
        return self._serialize_job(job)

    def pause_job(self, job_id: int) -> dict[str, Any] | None:
        """暂停任务。"""
        job = self._processing_repo.pause_job(job_id)
        return self._serialize_job(job) if job else None

    def resume_job(self, job_id: int) -> dict[str, Any] | None:
        """恢复任务。"""
        job = self._processing_repo.resume_job(job_id)
        if job is None:
            return None
        self._start_background(job_id)
        return self._serialize_job(job)

    def cancel_job(self, job_id: int) -> dict[str, Any] | None:
        """取消任务。"""
        job = self._processing_repo.cancel_job(job_id)
        return self._serialize_job(job) if job else None

    def run_job_inline(self, job_id: int) -> dict[str, Any] | None:
        """同步执行一条任务，主要用于测试。"""
        self._run_job(job_id)
        return self.get_job(job_id)

    def _start_background(self, job_id: int) -> None:
        """在后台线程中启动任务。"""
        with self._lock:
            existing = self._threads.get(job_id)
            if existing is not None and existing.is_alive():
                return
            thread = threading.Thread(target=self._run_job, args=(job_id,), daemon=True, name=f'content-library-job-{job_id}')
            self._threads[job_id] = thread
            thread.start()

    def _run_job(self, job_id: int) -> None:
        """执行任务主循环。"""
        job = self._processing_repo.get_job(job_id)
        if job is None:
            return
        item_ids = [int(value) for value in list((job.filter_snapshot or {}).get('item_ids', []) or []) if int(value) > 0]
        total = len(item_ids)
        if total <= 0:
            self._processing_repo.complete_job(job_id, total_count=0, processed_count=0, success_count=0, failed_count=0)
            return
        processed = int(job.processed_count or 0)
        success = int(job.success_count or 0)
        failed = int(job.failed_count or 0)
        self._processing_repo.update_progress(job_id, total_count=total, processed_count=processed, success_count=success, failed_count=failed)
        while processed < total:
            latest = self._processing_repo.get_job(job_id)
            if latest is None:
                return
            if latest.cancelled:
                return
            if latest.paused:
                return
            item_id = item_ids[processed]
            try:
                if latest.job_type == self.INDEX_JOB_TYPE:
                    self._index_item(item_id)
                elif latest.job_type == self.VIDEO_ASR_JOB_TYPE:
                    self._run_video_asr(item_id)
                else:
                    raise RuntimeError(f'不支持的批量任务类型: {latest.job_type}')
                success += 1
            except Exception:
                failed += 1
            processed += 1
            self._processing_repo.update_progress(
                job_id,
                total_count=total,
                processed_count=processed,
                success_count=success,
                failed_count=failed,
            )
        final_job = self._processing_repo.get_job(job_id)
        if final_job is None or final_job.cancelled:
            return
        if final_job.paused:
            return
        self._processing_repo.complete_job(
            job_id,
            total_count=total,
            processed_count=processed,
            success_count=success,
            failed_count=failed,
        )

    def _index_item(self, item_id: int) -> None:
        """把一条内容送进知识检索。"""
        item = self._item_repo.get_item(item_id)
        if item is None:
            raise RuntimeError('内容不存在。')
        existing_document = self._knowledge_repo.find_document_for_item(item.id, 'primary_text')
        if existing_document is not None:
            existing_jobs = self._knowledge_repo.list_embedding_jobs(knowledge_document_id=existing_document.id, limit=20)
            if any(str(job.status or '') == 'completed' for job in existing_jobs):
                return
        source_text = str(item.content_text or '').strip() or str(item.summary or '').strip() or str(item.title or '').strip()
        if not source_text:
            raise RuntimeError('当前内容没有可进入检索的文本。')
        summary = self._build_summary(source_text, str(item.summary or '').strip())
        document = self._knowledge_repo.find_document_for_item(item.id, 'primary_text')
        if document is None:
            document = self._knowledge_repo.create_document(
                KnowledgeDocumentInput(
                    item_id=item.id,
                    source_platform=item.source_platform,
                    source_type=item.source_type,
                    title=item.title,
                    content_text=source_text,
                    source_connection_id=int(item.source_connection_id or 0),
                    source_collection_id=int(item.source_collection_id or 0),
                    sync_job_id=int(item.sync_job_id or 0),
                    source_url=item.url,
                    summary=summary,
                    document_type='primary_text',
                    status='completed',
                    raw_payload={'source': 'content_library_batch'},
                )
            )
        else:
            document = self._knowledge_repo.update_document_content(
                document.id,
                content_text=source_text,
                summary=summary,
                status='completed',
                raw_payload={'source': 'content_library_batch'},
            )
        chunks = self._knowledge_repo.replace_chunks(
            document.id,
            [
                KnowledgeChunkInput(
                    knowledge_document_id=document.id,
                    chunk_index=index,
                    text=chunk_text,
                    token_count=len(chunk_text),
                    status='queued',
                    embedding_status='pending',
                )
                for index, chunk_text in enumerate(self._chunk_text(source_text, item.title))
            ],
        )
        embedding_job = self._knowledge_repo.create_embedding_job(
            EmbeddingJobInput(
                knowledge_document_id=document.id,
                provider='pending',
                model_name='pending',
                status='queued',
                raw_payload={'item_id': item.id, 'chunk_count': len(chunks), 'source': 'content_library_batch'},
            )
        )
        self._vector_service.run_job(embedding_job.id)

    def _run_video_asr(self, item_id: int) -> None:
        """执行一条视频内容的语音分析。"""
        item = self._item_repo.get_item(item_id)
        if item is None:
            raise RuntimeError('内容不存在。')
        if str(item.source_platform or '') != 'bilibili':
            raise RuntimeError('当前批量语音分析暂时只支持 B 站视频。')
        audio_asset = self._ensure_bilibili_audio_asset(item)
        asr_job = self._ensure_bilibili_asr_job(item, audio_asset)
        if str(asr_job.status or '') == 'completed':
            return
        connection = self._source_repo.get_connection(int(item.source_connection_id or 0)) if int(item.source_connection_id or 0) > 0 else None
        cookies = {}
        if connection is not None:
            payload = dict(connection.session_payload or {})
            cookies = payload.get('cookies') or {}
        self._media_repo.update_audio_asset(audio_asset.id, status='running', error_message='')
        self._media_repo.update_asr_job(asr_job.id, status='running', error_message='')
        try:
            pipeline = BilibiliMediaPipeline(
                self._config.processed_dir,
                preview_seconds=int(getattr(self._config, 'bilibili_preview_seconds', 60) or 60),
            )
            result = pipeline.process(
                item_id=item.id,
                video_url=str(item.url or ''),
                bvid=self._extract_bilibili_bvid(item),
                title=str(item.title or ''),
                cookies=cookies,
            )
            transcript_text = str(result.get('transcript_text', '') or '').strip()
            audio_path = str(result.get('audio_path', '') or '')
            provider = str(result.get('provider', '') or '')
            model_name = str(result.get('model_name', '') or '')
            language_code = str(result.get('language_code', '') or '')
            audio_status = 'downloaded' if audio_path else ('completed' if transcript_text else 'queued')
            updated_asset = self._media_repo.update_audio_asset(
                audio_asset.id,
                local_path=audio_path,
                status=audio_status,
                duration_seconds=int(result.get('duration_seconds', 0) or 0),
                error_message='',
                raw_payload=dict(result.get('raw_payload', {}) or {}),
            )
            if transcript_text:
                self._apply_transcript_to_knowledge(item, transcript_text, provider or 'bilibili_subtitle', model_name or 'subtitle_fallback')
                self._media_repo.update_asr_job(
                    asr_job.id,
                    provider=provider or 'bilibili_subtitle',
                    model_name=model_name or 'subtitle_fallback',
                    status='completed',
                    transcript_text=transcript_text,
                    language_code=language_code or 'zh-CN',
                    error_message='',
                    raw_payload={'process_status': result.get('status', ''), 'source': 'content_library_batch'},
                )
                if updated_asset is not None and str(updated_asset.status or '') != 'completed':
                    self._media_repo.update_audio_asset(updated_asset.id, status='completed', error_message='')
                return
            ready_job = self._media_repo.update_asr_job(
                asr_job.id,
                provider=provider or 'faster_whisper',
                model_name=model_name or str(getattr(self._config, 'asr_model', 'tiny') or 'tiny'),
                status='audio_ready',
                language_code=language_code,
                error_message='',
                raw_payload={'process_status': result.get('status', ''), 'source': 'content_library_batch'},
            )
            if ready_job is None:
                raise RuntimeError('无法更新语音分析任务状态。')
            self._asr_service.run_job(ready_job.id)
        except Exception as exc:
            message = str(exc) or '视频语音分析失败。'
            self._media_repo.update_audio_asset(audio_asset.id, status='failed', error_message=message)
            self._media_repo.update_asr_job(asr_job.id, status='failed', error_message=message)
            raise RuntimeError(message) from exc

    def _ensure_bilibili_audio_asset(self, item):
        """确保 B 站内容存在音频资产占位。"""
        existing = self._media_repo.find_audio_asset_by_item(item.id)
        if existing is not None:
            return existing
        return self._media_repo.create_audio_asset(
            AudioAssetInput(
                item_id=item.id,
                source_platform=item.source_platform,
                source_url=item.url,
                asset_type='audio_stub',
                title=item.title,
                status='queued',
                raw_payload={'source_type': item.source_type, 'author': item.author, 'source': 'content_library_batch'},
            )
        )

    def _ensure_bilibili_asr_job(self, item, audio_asset):
        """确保 B 站内容存在 ASR 任务占位。"""
        existing = self._media_repo.find_latest_asr_job_for_item(item.id)
        if existing is not None:
            return existing
        return self._media_repo.create_asr_job(
            AsrJobInput(
                item_id=item.id,
                audio_asset_id=audio_asset.id,
                provider='pending',
                model_name='pending',
                status='queued',
                raw_payload={'source_url': item.url, 'title': item.title, 'source': 'content_library_batch'},
            )
        )

    def _apply_transcript_to_knowledge(self, item, transcript_text: str, provider: str, model_name: str) -> None:
        """把转写结果回写到内容和知识文档。"""
        summary = self._build_summary(transcript_text, str(item.summary or '').strip())
        self._item_repo.update_item_text(item.id, transcript_text, summary)
        document = self._knowledge_repo.find_document_for_item(item.id, 'primary_text')
        if document is None:
            document = self._knowledge_repo.create_document(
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
            document = self._knowledge_repo.update_document_content(
                document.id,
                content_text=transcript_text,
                summary=summary,
                status='completed',
                raw_payload={'transcript_provider': provider, 'transcript_model': model_name},
            )
        chunks = self._knowledge_repo.replace_chunks(
            document.id,
            [
                KnowledgeChunkInput(
                    knowledge_document_id=document.id,
                    chunk_index=index,
                    text=chunk_text,
                    token_count=len(chunk_text),
                    status='queued',
                    embedding_status='pending',
                )
                for index, chunk_text in enumerate(self._chunk_text(transcript_text, item.title))
            ],
        )
        self._knowledge_repo.create_embedding_job(
            EmbeddingJobInput(
                knowledge_document_id=document.id,
                provider='pending',
                model_name='pending',
                status='queued',
                raw_payload={'item_id': item.id, 'chunk_count': len(chunks), 'source': 'content_library_batch_asr'},
            )
        )

    def _chunk_text(self, text: str, title: str = '') -> list[str]:
        """把文本切成适合检索的小片段。"""
        source = str(text or '').strip() or str(title or '').strip()
        if not source:
            return []
        normalized = source.replace('。', '。\n').replace('！', '！\n').replace('？', '？\n')
        parts = [part.strip() for part in normalized.splitlines() if part.strip()]
        if not parts:
            parts = [source]
        chunks: list[str] = []
        current = ''
        for part in parts:
            candidate = f'{current}\n{part}'.strip() if current else part
            if len(candidate) <= 420:
                current = candidate
                continue
            if current:
                chunks.append(current)
            current = part
        if current:
            chunks.append(current)
        return chunks or [source[:420]]

    def _build_summary(self, transcript_text: str, fallback_summary: str = '') -> str:
        """生成简短摘要。"""
        text = str(transcript_text or '').strip()
        if not text:
            return str(fallback_summary or '').strip()
        compact = ' '.join(text.split())
        return compact[:220]

    def _extract_bilibili_bvid(self, item) -> str:
        """从内容记录里提取 BV 号。"""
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

    def _serialize_job(self, job) -> dict[str, Any]:
        """把任务转成前端可直接读取的结构。"""
        if job is None:
            return {}
        total = int(job.total_count or 0)
        processed = int(job.processed_count or 0)
        percent = 0
        if total > 0:
            percent = min(100, max(0, int(round((processed / total) * 100))))
        return {
            'id': job.id,
            'job_type': job.job_type,
            'status': job.status,
            'total_count': total,
            'processed_count': processed,
            'success_count': int(job.success_count or 0),
            'failed_count': int(job.failed_count or 0),
            'paused': bool(job.paused),
            'cancelled': bool(job.cancelled),
            'progress_percent': percent,
            'filter_snapshot': dict(job.filter_snapshot or {}),
            'created_at': job.created_at,
            'updated_at': job.updated_at,
        }
