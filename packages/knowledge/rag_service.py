"""RAG 问答服务，负责把语义检索结果整理成带出处的回答。"""

from __future__ import annotations

from typing import Any

from packages.core.models import RagSessionInput
from packages.knowledge.vector_service import LocalVectorService
from packages.storage.rag_repository import RagRepository


class RagAnswerService:
    """协调语义检索、回答生成和问答会话保存。"""

    def __init__(self, db, vector_service=None, config=None) -> None:
        self._db = db
        self._vector_service = vector_service or LocalVectorService(db, config)
        self._rag_repo = RagRepository(db)

    def ask(self, query_text: str, limit: int = 5, platform: str = '', request_id: str = '') -> dict[str, Any]:
        """执行一次问答，返回带来源的结果。"""
        clean_query = str(query_text or '').strip()
        clean_request_id = str(request_id or '').strip()
        if not clean_query:
            raise RuntimeError('问题不能为空。')
        if clean_request_id:
            existing = self._rag_repo.find_session_by_request_id(clean_request_id)
            if existing is not None:
                return self._serialize_session(existing)
        sources = self._vector_service.semantic_search(clean_query, limit=limit, platform=platform)
        answer_text = self._build_answer(clean_query, sources)
        session = self._rag_repo.create_session(
            RagSessionInput(
                query_text=clean_query,
                answer_text=answer_text,
                status='completed',
                raw_payload={
                    'platform': platform,
                    'source_count': len(sources),
                    'sources': sources,
                    'request_id': clean_request_id,
                },
            )
        )
        return self._serialize_session(session)

    def list_sessions(self, limit: int = 10, status: str = '') -> list[dict[str, Any]]:
        """列出最近的问答会话。"""
        return [self._serialize_session(session) for session in self._rag_repo.list_sessions(limit=limit, status=status)]

    def _serialize_session(self, session) -> dict[str, Any]:
        """把问答会话转成页面和接口需要的字段。"""
        payload = dict(session.raw_payload or {})
        sources = list(payload.get('sources', []) or [])
        return {
            'id': session.id,
            'query_text': session.query_text,
            'answer_text': session.answer_text,
            'status': session.status,
            'platform': str(payload.get('platform', '') or ''),
            'request_id': str(payload.get('request_id', '') or ''),
            'source_count': int(payload.get('source_count', len(sources)) or 0),
            'sources': sources,
            'created_at': session.created_at,
            'updated_at': session.updated_at,
        }

    def _build_answer(self, query_text: str, sources: list[dict[str, Any]]) -> str:
        """把检索结果整理成一句可读回答。"""
        if not sources:
            return '暂时没找到直接相关的内容，你可以换个说法再试一次。'
        lines = ['根据已收录内容，当前最相关的信息如下：']
        for index, source in enumerate(sources[:3], start=1):
            title = str(source.get('title', '') or '未命名内容')
            snippet = str(source.get('snippet', '') or '').strip()
            compact = ' '.join(snippet.split())[:180] or '这条内容暂时还没有可用摘要。'
            lines.append(f'{index}.《{title}》提到：{compact}')
        lines.append('上面的内容都带有原始链接，可以继续打开核对。')
        return '\n'.join(lines)
