"""本地向量服务，负责向量入库和语义检索。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from packages.knowledge.model_runtime import (
    enable_offline_model_runtime,
    get_sentence_transformers_cache_dir,
    resolve_sentence_transformers_model_source,
)
from packages.storage.item_repository import ItemRepository
from packages.storage.knowledge_repository import KnowledgeRepository


@dataclass
class SemanticSearchResult:
    knowledge_document_id: int
    item_id: int
    title: str
    source_platform: str
    source_type: str
    source_url: str
    snippet: str
    score: float
    detail_url: str


class SentenceTransformerEmbeddingEngine:
    """使用 sentence-transformers 生成向量。"""

    def __init__(self, model_name: str, cache_folder: str = '') -> None:
        self._model_name = model_name
        self._cache_folder = str(cache_folder or '')
        try:
            from sentence_transformers import SentenceTransformer  # type: ignore
        except ImportError as exc:  # noqa: BLE001
            raise RuntimeError('未安装 sentence-transformers，暂时无法执行向量入库。') from exc
        enable_offline_model_runtime()
        kwargs: dict[str, Any] = {}
        if self._cache_folder:
            kwargs['cache_folder'] = self._cache_folder
        kwargs['local_files_only'] = True
        self._model = SentenceTransformer(model_name, **kwargs)

    def encode(self, texts: list[str]) -> list[list[float]]:
        """把文本列表编码成向量。"""
        vectors = self._model.encode(texts, normalize_embeddings=True)
        return [[float(value) for value in vector] for vector in vectors]


class LocalVectorService:
    """协调向量任务执行和语义检索。"""

    def __init__(self, db, config, embedder=None, client=None) -> None:
        self._db = db
        self._config = config
        self._knowledge_repo = KnowledgeRepository(db)
        self._item_repo = ItemRepository(db)
        self._embedder = embedder
        self._client = client
        self._collection = None

    def _get_embedder(self):
        if self._embedder is None:
            provider = str(getattr(self._config, 'embedding_provider', 'sentence_transformers') or 'sentence_transformers')
            if provider != 'sentence_transformers':
                raise RuntimeError(f'暂不支持的向量提供者: {provider}')
            model_name = str(getattr(self._config, 'embedding_model', 'paraphrase-multilingual-MiniLM-L12-v2') or 'paraphrase-multilingual-MiniLM-L12-v2')
            model_source = resolve_sentence_transformers_model_source(self._config, model_name)
            self._embedder = SentenceTransformerEmbeddingEngine(
                model_source,
                cache_folder=str(get_sentence_transformers_cache_dir(self._config)),
            )
        return self._embedder

    def _get_collection(self):
        if self._collection is not None:
            return self._collection
        if self._client is None:
            try:
                import chromadb  # type: ignore
            except ImportError as exc:  # noqa: BLE001
                raise RuntimeError('未安装 chromadb，暂时无法执行向量入库。') from exc
            self._config.vector_store_dir.mkdir(parents=True, exist_ok=True)
            self._client = chromadb.PersistentClient(path=str(self._config.vector_store_dir))
        self._collection = self._client.get_or_create_collection(name='knowledge_chunks')
        return self._collection

    def list_jobs(self, limit: int = 20, status: str = '', platform: str = '') -> list[dict[str, Any]]:
        """列出最近的向量任务。"""
        jobs = self._knowledge_repo.list_embedding_jobs(limit=limit, status=status, platform=platform)
        results: list[dict[str, Any]] = []
        for job in jobs:
            document = self._knowledge_repo.get_document(int(job.knowledge_document_id or 0))
            item = self._item_repo.get_item(int(document.item_id or 0)) if document is not None else None
            results.append(
                {
                    'id': job.id,
                    'knowledge_document_id': job.knowledge_document_id,
                    'status': job.status,
                    'provider': job.provider,
                    'model_name': job.model_name,
                    'error_message': job.error_message,
                    'vector_dimensions': job.vector_dimensions,
                    'title': getattr(document, 'title', ''),
                    'source_platform': getattr(document, 'source_platform', ''),
                    'source_type': getattr(document, 'source_type', ''),
                    'detail_url': f"/items/{getattr(item, 'id', 0)}" if item is not None else '',
                    'knowledge_url': f"/knowledge?q={getattr(document, 'title', '')}" if document is not None else '/knowledge',
                    'created_at': job.created_at,
                    'updated_at': job.updated_at,
                }
            )
        return results

    def run_job(self, job_id: int) -> dict[str, Any]:
        """执行单个向量任务。"""
        job = self._knowledge_repo.get_embedding_job(job_id)
        if job is None:
            raise RuntimeError('找不到对应的向量任务。')
        document = self._knowledge_repo.get_document(int(job.knowledge_document_id or 0))
        if document is None:
            self._knowledge_repo.update_embedding_job(job.id, status='failed', error_message='关联知识文档不存在。')
            raise RuntimeError('关联知识文档不存在。')
        chunks = self._knowledge_repo.list_chunks(document.id)
        if not chunks:
            self._knowledge_repo.update_embedding_job(job.id, status='failed', error_message='当前文档没有可入库的切块。')
            raise RuntimeError('当前文档没有可入库的切块。')

        self._knowledge_repo.update_embedding_job(job.id, status='running', error_message='')
        try:
            embedder = self._get_embedder()
            collection = self._get_collection()
            texts = [chunk.text for chunk in chunks]
            vectors = embedder.encode(texts)
            ids = [f'doc-{document.id}-chunk-{chunk.id}' for chunk in chunks]
            metadatas = [
                {
                    'knowledge_document_id': document.id,
                    'knowledge_chunk_id': chunk.id,
                    'item_id': document.item_id,
                    'title': document.title,
                    'source_platform': document.source_platform,
                    'source_type': document.source_type,
                    'source_url': document.source_url,
                    'chunk_index': chunk.chunk_index,
                }
                for chunk in chunks
            ]
            existing = collection.get(where={'knowledge_document_id': document.id}, include=['metadatas'])
            stale_ids = [row_id for row_id in list(existing.get('ids', []) or []) if row_id not in ids]
            if stale_ids:
                collection.delete(ids=stale_ids)
            collection.upsert(ids=ids, embeddings=vectors, metadatas=metadatas, documents=texts)
            updated = self._knowledge_repo.update_embedding_job(
                job.id,
                provider='sentence_transformers',
                model_name=str(getattr(self._config, 'embedding_model', '') or ''),
                status='completed',
                error_message='',
                vector_dimensions=len(vectors[0]) if vectors else 0,
                raw_payload={'chunk_count': len(chunks)},
            )
            return {
                'id': updated.id,
                'status': updated.status,
                'knowledge_document_id': updated.knowledge_document_id,
                'vector_dimensions': updated.vector_dimensions,
                'title': document.title,
                'source_platform': document.source_platform,
                'detail_url': f'/items/{int(document.item_id or 0)}' if int(document.item_id or 0) else '',
            }
        except Exception as exc:  # noqa: BLE001
            message = str(exc) or '向量入库失败。'
            self._knowledge_repo.update_embedding_job(job.id, status='failed', error_message=message)
            raise RuntimeError(message) from exc

    def semantic_search(self, query: str, limit: int = 10, platform: str = '') -> list[dict[str, Any]]:
        """执行语义搜索。"""
        clean_query = str(query or '').strip()
        if not clean_query:
            return []
        embedder = self._get_embedder()
        collection = self._get_collection()
        query_vector = embedder.encode([clean_query])[0]
        query_kwargs = {
            'query_embeddings': [query_vector],
            'n_results': max(limit * 3, limit),
            'include': ['documents', 'metadatas', 'distances'],
        }
        if platform:
            query_kwargs['where'] = {'source_platform': platform}
        raw = collection.query(**query_kwargs)
        results: list[dict[str, Any]] = []
        ids = raw.get('ids', [[]])[0]
        documents = raw.get('documents', [[]])[0]
        metadatas = raw.get('metadatas', [[]])[0]
        distances = raw.get('distances', [[]])[0]
        for index, _chunk_id in enumerate(ids):
            metadata = metadatas[index] if index < len(metadatas) else {}
            item_id = int(metadata.get('item_id', 0) or 0)
            results.append(
                {
                    'knowledge_document_id': int(metadata.get('knowledge_document_id', 0) or 0),
                    'knowledge_chunk_id': int(metadata.get('knowledge_chunk_id', 0) or 0),
                    'item_id': item_id,
                    'title': str(metadata.get('title', '') or ''),
                    'source_platform': str(metadata.get('source_platform', '') or ''),
                    'source_type': str(metadata.get('source_type', '') or ''),
                    'source_url': str(metadata.get('source_url', '') or ''),
                    'snippet': str(documents[index] if index < len(documents) else ''),
                    'score': float(1.0 - (distances[index] if index < len(distances) else 0.0)),
                    'detail_url': f'/items/{item_id}' if item_id else '',
                }
            )
            if len(results) >= limit:
                break
        return results