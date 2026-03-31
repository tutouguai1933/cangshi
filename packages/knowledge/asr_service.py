"""本地 ASR 任务服务，负责把音频转成知识文本。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from packages.core.models import EmbeddingJobInput, KnowledgeChunkInput
from packages.knowledge.model_runtime import get_whisper_download_root
from packages.storage.item_repository import ItemRepository
from packages.storage.knowledge_repository import KnowledgeRepository
from packages.storage.media_repository import MediaRepository


@dataclass
class AsrTranscriptResult:
    transcript_text: str
    language_code: str = 'zh'
    provider: str = 'local_asr'
    model_name: str = ''
    raw_payload: dict[str, Any] | None = None


class FasterWhisperEngine:
    """使用 faster-whisper 执行本地转写。"""

    def __init__(self, model_name: str, device: str = 'auto', compute_type: str = 'int8', download_root: Path | None = None) -> None:
        self._model_name = model_name
        self._device = device
        self._compute_type = compute_type
        self._download_root = Path(download_root).expanduser().resolve() if download_root is not None else None
        try:
            from faster_whisper import WhisperModel  # type: ignore
        except ImportError as exc:  # noqa: BLE001
            raise RuntimeError('未安装 faster-whisper，暂时无法执行本地 ASR。') from exc
        actual_device = 'cpu' if device == 'auto' else device
        actual_compute_type = compute_type or ('int8' if actual_device == 'cpu' else 'default')
        kwargs: dict[str, Any] = {
            'device': actual_device,
            'compute_type': actual_compute_type,
        }
        if self._download_root is not None:
            self._download_root.mkdir(parents=True, exist_ok=True)
            kwargs['download_root'] = str(self._download_root)
        self._model = WhisperModel(model_name, **kwargs)

    def transcribe(self, audio_path: Path) -> AsrTranscriptResult:
        """执行一次本地转写。"""
        segments, info = self._model.transcribe(str(audio_path), vad_filter=True)
        texts = [segment.text.strip() for segment in segments if str(segment.text or '').strip()]
        transcript_text = '\n'.join(texts).strip()
        if not transcript_text:
            raise RuntimeError('本地 ASR 没有识别出有效文本。')
        return AsrTranscriptResult(
            transcript_text=transcript_text,
            language_code=str(getattr(info, 'language', '') or 'zh'),
            provider='faster_whisper',
            model_name=self._model_name,
            raw_payload={
                'language_probability': float(getattr(info, 'language_probability', 0.0) or 0.0),
                'compute_type': self._compute_type,
            },
        )


class LocalAsrService:
    """协调 ASR 任务执行和知识文档回写。"""

    def __init__(self, db, config, engine=None) -> None:
        self._db = db
        self._config = config
        self._item_repo = ItemRepository(db)
        self._knowledge_repo = KnowledgeRepository(db)
        self._media_repo = MediaRepository(db)
        self._engine = engine

    def _build_default_engine(self):
        provider = str(getattr(self._config, 'asr_provider', 'faster_whisper') or 'faster_whisper')
        model_name = str(getattr(self._config, 'asr_model', 'tiny') or 'tiny')
        device = str(getattr(self._config, 'asr_device', 'auto') or 'auto')
        compute_type = str(getattr(self._config, 'asr_compute_type', 'int8') or 'int8')
        if provider == 'faster_whisper':
            return FasterWhisperEngine(
                model_name=model_name,
                device=device,
                compute_type=compute_type,
                download_root=get_whisper_download_root(self._config),
            )
        raise RuntimeError(f'暂不支持的 ASR 提供者: {provider}')

    def list_jobs(self, limit: int = 20, status: str = '', platform: str = '') -> list[dict[str, Any]]:
        """列出最近的 ASR 任务。"""
        jobs = self._media_repo.list_asr_jobs(limit=limit, status=status, platform=platform)
        results: list[dict[str, Any]] = []
        for job in jobs:
            asset = self._media_repo.get_audio_asset(int(job.audio_asset_id or 0))
            item = self._item_repo.get_item(int(job.item_id or 0))
            results.append(self._serialize_job(job, asset, item))
        return results

    def run_job(self, job_id: int) -> dict[str, Any]:
        """执行单个本地 ASR 任务。"""
        job = self._media_repo.get_asr_job(job_id)
        if job is None:
            raise RuntimeError('找不到对应的 ASR 任务。')
        asset = self._media_repo.get_audio_asset(int(job.audio_asset_id or 0))
        if asset is None:
            raise RuntimeError('找不到对应的音频资产。')
        item = self._item_repo.get_item(int(job.item_id or 0))
        if item is None:
            raise RuntimeError('找不到对应的内容项。')
        audio_path = Path(str(asset.local_path or '')).expanduser()
        if not str(audio_path):
            self._media_repo.update_asr_job(job.id, status='failed', error_message='当前任务还没有可用音频文件。')
            raise RuntimeError('当前任务还没有可用音频文件。')
        if not audio_path.exists():
            self._media_repo.update_asr_job(job.id, status='failed', error_message='音频文件不存在，请先重新下载。')
            raise RuntimeError('音频文件不存在，请先重新下载。')

        self._media_repo.update_asr_job(job.id, status='running', error_message='')
        try:
            engine = self._engine or self._build_default_engine()
            if self._engine is None:
                self._engine = engine
            transcript = engine.transcribe(audio_path)
            knowledge_stats = self._apply_transcript_to_knowledge(item, transcript)
            updated_job = self._media_repo.update_asr_job(
                job.id,
                provider=transcript.provider,
                model_name=transcript.model_name,
                status='completed',
                transcript_text=transcript.transcript_text,
                language_code=transcript.language_code,
                error_message='',
                raw_payload={
                    'knowledge_stats': knowledge_stats,
                    'transcript_raw': dict(transcript.raw_payload or {}),
                },
            )
            updated_asset = self._media_repo.update_audio_asset(asset.id, status='completed', error_message='')
            return self._serialize_job(updated_job or job, updated_asset or asset, self._item_repo.get_item(item.id) or item)
        except Exception as exc:  # noqa: BLE001
            message = str(exc) or '本地 ASR 执行失败。'
            self._media_repo.update_asr_job(job.id, status='failed', error_message=message)
            self._media_repo.update_audio_asset(asset.id, status='downloaded', error_message='')
            raise RuntimeError(message) from exc

    def _apply_transcript_to_knowledge(self, item, transcript: AsrTranscriptResult) -> dict[str, int]:
        """把转写结果回写到内容项和知识文档。"""
        summary = self._build_summary(transcript.transcript_text, str(item.summary or ''))
        self._item_repo.update_item_text(item.id, transcript.transcript_text, summary)
        document = self._knowledge_repo.find_document_for_item(item.id, 'primary_text')
        if document is None:
            from packages.core.models import KnowledgeDocumentInput

            document = self._knowledge_repo.create_document(
                KnowledgeDocumentInput(
                    item_id=item.id,
                    source_platform=item.source_platform,
                    source_type=item.source_type,
                    title=item.title,
                    content_text=transcript.transcript_text,
                    source_connection_id=int(item.source_connection_id or 0),
                    source_collection_id=int(item.source_collection_id or 0),
                    sync_job_id=int(item.sync_job_id or 0),
                    source_url=item.url,
                    summary=summary,
                    document_type='primary_text',
                    status='completed',
                    raw_payload={
                        'transcript_provider': transcript.provider,
                        'transcript_model': transcript.model_name,
                    },
                )
            )
        else:
            document = self._knowledge_repo.update_document_content(
                document.id,
                content_text=transcript.transcript_text,
                summary=summary,
                status='completed',
                raw_payload={
                    'transcript_provider': transcript.provider,
                    'transcript_model': transcript.model_name,
                },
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
                for index, chunk_text in enumerate(self._chunk_text(transcript.transcript_text, item.title))
            ],
        )
        self._knowledge_repo.create_embedding_job(
            EmbeddingJobInput(
                knowledge_document_id=document.id,
                provider='pending',
                model_name='pending',
                status='queued',
                raw_payload={'item_id': item.id, 'chunk_count': len(chunks), 'source': 'local_asr_refresh'},
            )
        )
        return {'documents_total': 1, 'chunks_total': len(chunks)}

    def _chunk_text(self, text: str, title: str = '') -> list[str]:
        """把长文本切成较小片段。"""
        source = str(text or '').strip() or str(title or '').strip()
        if not source:
            return []
        normalized = source.replace('。', '。\n').replace('！', '！\n').replace('？', '？\n')
        parts = [part.strip() for part in normalized.splitlines() if part.strip()]
        if not parts:
            return [source]
        chunks: list[str] = []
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

    def _build_summary(self, transcript_text: str, fallback_summary: str = '') -> str:
        """生成简短摘要。"""
        text = str(transcript_text or '').strip()
        if not text:
            return str(fallback_summary or '').strip()
        compact = ' '.join(text.split())
        return compact[:220]

    def _serialize_job(self, job, asset, item) -> dict[str, Any]:
        """把任务压缩成页面和接口需要的字段。"""
        return {
            'id': job.id,
            'item_id': job.item_id,
            'audio_asset_id': job.audio_asset_id,
            'status': job.status,
            'provider': job.provider,
            'model_name': job.model_name,
            'language_code': job.language_code,
            'error_message': job.error_message,
            'transcript_preview': str(job.transcript_text or '')[:160],
            'audio_status': getattr(asset, 'status', ''),
            'audio_path': getattr(asset, 'local_path', ''),
            'title': getattr(item, 'title', ''),
            'source_platform': getattr(item, 'source_platform', ''),
            'detail_url': f'/items/{item.id}' if item is not None else '',
            'knowledge_url': f"/knowledge?q={getattr(item, 'title', '')}" if item is not None else '/knowledge',
            'created_at': job.created_at,
            'updated_at': job.updated_at,
        }