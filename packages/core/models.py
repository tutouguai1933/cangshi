"""领域模型与存储层共用的数据结构。"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List


def utc_now_iso() -> str:
    """返回当前 UTC 时间的 ISO 字符串。"""
    return datetime.now(timezone.utc).isoformat()


@dataclass
class ItemInput:
    source_type: str
    source_platform: str
    url: str
    title: str
    source_connection_id: int = 0
    source_collection_id: int = 0
    sync_job_id: int = 0
    author: str = ""
    saved_at: str = ""
    published_at: str = ""
    content_text: str = ""
    summary: str = ""
    tags: List[str] = field(default_factory=list)
    category_primary: str = ""
    category_secondary: str = ""
    scenes: List[str] = field(default_factory=list)
    raw_payload: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """把输入对象转成普通字典，便于写入和测试。"""
        return asdict(self)


@dataclass
class ItemRecord(ItemInput):
    id: int = 0
    import_job_id: int = 0
    status: str = "active"
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)


@dataclass
class ImportJobRecord:
    id: int
    job_type: str
    source_name: str
    source_path: str
    status: str
    item_count: int
    error_message: str
    created_at: str
    updated_at: str

    def to_dict(self) -> Dict[str, Any]:
        """把导入任务记录转成普通字典。"""
        return asdict(self)


@dataclass
class SourceConnectionInput:
    platform: str
    account_name: str = ""
    auth_mode: str = "qr_login"
    status: str = "pending"
    session_payload: Dict[str, Any] = field(default_factory=dict)
    profile_path: str = ""
    last_checked_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """把来源连接输入转成普通字典。"""
        return asdict(self)


@dataclass
class SourceConnectionRecord(SourceConnectionInput):
    id: int = 0
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)


@dataclass
class SourceCollectionInput:
    source_connection_id: int
    platform: str
    external_id: str
    name: str
    description: str = ""
    item_count: int = 0
    sync_status: str = "pending"
    last_synced_at: str = ""
    raw_payload: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """把收藏夹输入转成普通字典。"""
        return asdict(self)


@dataclass
class SourceCollectionRecord(SourceCollectionInput):
    id: int = 0
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)


@dataclass
class SyncJobInput:
    source_connection_id: int
    source_collection_id: int = 0
    job_type: str = ""
    status: str = "queued"
    cursor: str = ""
    total_count: int = 0
    processed_count: int = 0
    error_message: str = ""
    started_at: str = ""
    finished_at: str = ""
    raw_payload: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """把同步任务输入转成普通字典。"""
        return asdict(self)


@dataclass
class SyncJobRecord(SyncJobInput):
    id: int = 0
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)


@dataclass
class KnowledgeDocumentInput:
    item_id: int
    source_platform: str
    source_type: str
    title: str
    content_text: str
    source_connection_id: int = 0
    source_collection_id: int = 0
    sync_job_id: int = 0
    source_url: str = ''
    summary: str = ''
    document_type: str = 'primary_text'
    status: str = 'queued'
    raw_payload: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """把知识文档输入转成普通字典。"""
        return asdict(self)


@dataclass
class KnowledgeDocumentRecord(KnowledgeDocumentInput):
    id: int = 0
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)


@dataclass
class KnowledgeChunkInput:
    knowledge_document_id: int
    chunk_index: int
    text: str
    token_count: int = 0
    status: str = 'queued'
    embedding_status: str = 'pending'
    raw_payload: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """把知识切块输入转成普通字典。"""
        return asdict(self)


@dataclass
class KnowledgeChunkRecord(KnowledgeChunkInput):
    id: int = 0
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)


@dataclass
class EmbeddingJobInput:
    knowledge_document_id: int
    knowledge_chunk_id: int = 0
    provider: str = ''
    model_name: str = ''
    status: str = 'queued'
    error_message: str = ''
    vector_dimensions: int = 0
    raw_payload: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """把向量任务输入转成普通字典。"""
        return asdict(self)


@dataclass
class EmbeddingJobRecord(EmbeddingJobInput):
    id: int = 0
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)


@dataclass
class AudioAssetInput:
    item_id: int
    source_platform: str
    source_url: str = ''
    asset_type: str = 'audio_stub'
    title: str = ''
    local_path: str = ''
    status: str = 'queued'
    duration_seconds: int = 0
    error_message: str = ''
    raw_payload: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """把音频资产输入转成普通字典。"""
        return asdict(self)


@dataclass
class AudioAssetRecord(AudioAssetInput):
    id: int = 0
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)


@dataclass
class AsrJobInput:
    item_id: int
    audio_asset_id: int
    provider: str = ''
    model_name: str = ''
    status: str = 'queued'
    transcript_text: str = ''
    language_code: str = ''
    error_message: str = ''
    raw_payload: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """把转写任务输入转成普通字典。"""
        return asdict(self)


@dataclass
class AsrJobRecord(AsrJobInput):
    id: int = 0
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)


@dataclass
class ProcessingJobInput:
    job_type: str
    status: str = 'queued'
    total_count: int = 0
    processed_count: int = 0
    success_count: int = 0
    failed_count: int = 0
    paused: bool = False
    cancelled: bool = False
    filter_snapshot: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """把批量处理任务输入转成普通字典。"""
        return asdict(self)


@dataclass
class ProcessingJobRecord(ProcessingJobInput):
    id: int = 0
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)


@dataclass
class RagSessionInput:
    query_text: str
    answer_text: str = ''
    status: str = 'queued'
    raw_payload: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """把问答会话输入转成普通字典。"""
        return asdict(self)


@dataclass
class RagSessionRecord(RagSessionInput):
    id: int = 0
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)


@dataclass
class SearchResult:
    item_id: int
    title: str
    source_platform: str
    category_primary: str
    score: float
    snippet: str

    def to_dict(self) -> Dict[str, Any]:
        """把搜索结果转成普通字典。"""
        return asdict(self)
